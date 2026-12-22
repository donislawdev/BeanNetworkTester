"""Threaded engine: capture + delayed re-injection around ``BeanCore``.

Works with real WinDivert (``pydivert``) or any injected object exposing
``recv()`` / ``send()`` / ``close()`` (fakes in tests, ``SyntheticDivert``
in ``--simulate`` mode). Also keeps live statistics, the event log and the
connection log used by the GUI, CLI and reproduction reports.

Note on layering: ``i18n.T`` is used here only to format live log lines in
the UI language (a deliberate leaf dependency); persisted data - event kinds,
event descriptions, reports - is stored as keys/English and translated by the
presentation layer. Scenario orchestration lives in ``scenario_runner``.

Fail-safe (why the watchdog exists)
-----------------------------------
A dead process is harmless: Windows closes the WinDivert handle and traffic
returns to normal. The dangerous state is a process that is still ALIVE with an
open divert but no working capture thread - WinDivert keeps diverting packets
into a queue nobody drains, so the user silently loses connectivity while the
UI still says "running". ``_watchdog_loop`` therefore stops the engine (which
closes the divert = fail-open) as soon as a worker thread dies, and an
``atexit`` hook guarantees the handle is released even on an abrupt shutdown.
The same watchdog enforces the session deadline (``duration``).

The log is the caller's code, so it can block (a console paused by a text
selection, a pipe nobody reads) or raise. Nothing that reaches it may stand
between noticing a stop condition and closing the divert: every stop path
closes first and SAYS why afterwards (``_stop_locked``'s ``say``), and
``log`` never lets the sink's exception out.

What this actually sustains (the one place that number lives)
-------------------------------------------------------------
"150 000 packets a second" appears in several cost arguments around this
package. It is a SYNTHETIC-path figure: benchmarks against ``SyntheticDivert``,
where a "packet" costs no syscall and no ``pydivert`` parsing. Treating it as
what a real session sustains was wrong by an order of magnitude.

MEASURED 2026-07-28 (Win11, elevated, real WinDivert, ``--filter loopback``,
64 B UDP flood, NO impairment configured - so this is the cost of capture plus
re-injection alone):

    offered 138k/s  ->  the tool moved ~13.8k/s, 91.75% destroyed by the driver
    offered 316k/s  ->  ~15.2k/s
    offered 442k/s  ->  ~15.6k/s

The ceiling is FLAT: three times the offered load moved the throughput by 13%,
which is what a saturated service rate looks like. That flatness is also the
control for the obvious objection - the load generators share this machine, so
CPU contention is a confound, but if it were the binding one then MORE senders
would push the tool's rate DOWN, and it went slightly up. What is NOT measured:
the same figure on an idle machine, on a real NIC, or with full-size frames
(14k packets/s is ~7 Mbit/s at 64 B but ~170 Mbit/s at 1500 B - the limit is
packets, not bits).

🔴 **HOW MUCH OF THIS TO TRUST, and it is less than the digits suggest.** The
figures above are internally consistent - three loads inside ONE run - and that
is the only kind of comparison this rig supports. Absolute throughput on it is
NOT reproducible: a bare ``recv``+``send`` loop over the same loopback flood was
re-measured three times on this machine and gave **14 488, then 30 189, then
15 004 packets/s**. Same code, same machine, a factor of two apart, unexplained.
Ratios are not safe either - the batched-versus-unbatched ratio moved between
1.23x and 3.65x across those runs.

MEASURED SINCE, and deliberately NOT folded into the figures above: two changes
moved this by paired ratios - a shorter interpreter thread-switch interval
(median 1.33-1.36x, 24 pairs of 24) and skipping the checksum recomputation for
packets this tool did not edit (1.122x, 8 pairs of 8). The absolute numbers here
have NOT been re-taken, because on this rig they cannot be re-taken in a way that
would mean anything; multiplying them by those ratios would produce a figure that
looks measured and is not.

So: **a number from this rig is evidence only against another number taken in
the SAME run.** Do not quote the absolutes as the tool's ceiling, do not derive
a budget breakdown by dividing one run's figure by another's, and do not tune
anything on a difference smaller than the spread above. What survives is what
was DIRECTLY OBSERVED rather than timed - a loss percentage against a control
that lost 0.00%, a queue depth, a packets-per-call count.

An earlier version of this section did exactly what that paragraph forbids: it
divided a sniff-only reader's 92 944 packets/s by the engine's ~14k, concluded
"five sixths of the budget is spent after the read", and named the inject side
as the suspect. Those two numbers come from different runs, so the arithmetic
was never sound. What is still on solid ground is the release heap growing under
ZERO configured delay (``peak_queue`` 4080 -> 7020 within one run), which says
the inject side trails the capture side - a direction, not a proportion.

Batched driver I/O was REJECTED as the lever on the RECEIVE side (2026-07-28),
and the reason that survives is a direct observation, not a timing: a raw
``WinDivertRecvEx`` asking for 64 packets per call gets **1.4 packets per call**
even under a saturating flood against a full queue. The driver simply does not
fill a batch, so there is nothing there to amortise. (The accompanying 1.29x /
1.40x timings came from this rig and carry the caveat above.) The SEND side is
different in kind - there WE assemble the batch - and batching there was the
fastest strategy in every run and on every path, though by anything from 1.2x to
3.6x. Direction: real. Size: not established.
"""
import atexit
import heapq
import itertools
import random
import sys
import threading
import time
import weakref

from . import capture_backend
from . import filters
from . import portmap
from . import winenv
from .connlog import ConnectionLog
from .core import FLAP_HOLD_MAX, BeanCore
from .damage import DROP_BY_REASON, RST_BY_REASON
from .i18n import T
from .matchers import Matcher
from .scenario_runner import ScenarioRunner
from .target_resolver import TargetResolver
from . import crashlog
from . import driverwait

WATCHDOG_TICK_S = 0.2      # how often the deadline / worker health is checked

# The event kinds after which the session impairs differently (``session_mark``): it
# started, its settings were applied (the GUI's "Apply changes"), a scenario stepped,
# it stopped. Not RESET - a cut of two seconds, then the same settings again, so what
# it lost belongs to the part it happened in - nor BUG or WARN, which change nothing.
MARK_KINDS = frozenset({"START", "CHANGE", "SCENARIO", "STOP"})

# What pydivert's Packet must keep in __slots__ for the capture loop to drop its
# header cache (`packet.__dict__.clear()`): the fields send() and the checksum
# helper read, and the __dict__ that holds nothing but cached headers. Measured on
# pydivert 3.1.3 and pinned by tests/test_packet_header_cache.py; a version laid out
# any other way is simply left alone - slower, never broken - whatever installed it.
# 🔴 pydivert 4.0.0 moved the bytes from a `raw` slot to `_raw` behind a `raw`
# property, and that alone switched the clear OFF without a sound (CI caught it on
# the bump). The clear is still safe there: every other field is a slot too, and
# pydivert's own `raw` setter empties `__dict__` the same way.
PYDIVERT_SLOTS = frozenset({"_raw", "_wd_addr", "_direction", "__dict__"})

# Every running engine, so the interpreter can never exit with an open divert
# (a leaked handle keeps the WinDivert driver - and its .sys file - loaded).
_LIVE_ENGINES: weakref.WeakSet = weakref.WeakSet()


def deadline_reached(deadline, now):
    """Pure helper: has the session deadline passed? (``None`` = no limit)."""
    return deadline is not None and now >= deadline


def _stop_live_engines():
    for engine in list(_LIVE_ENGINES):
        try:
            engine.stop(reason="exit")
        except Exception as _exc:
            crashlog.note(_exc, "engine")


atexit.register(_stop_live_engines)


class _EventLog(list):
    """A session's event log, and how many events were cut off its front once it
    grew past 5000 - what ``events_after`` needs to number each event from START."""
    cut = 0


class _Session:
    """One START..STOP: the flag its workers loop on and the handle they read.

    Handed to each worker as an ARGUMENT, never read back from the engine. A join
    that times out - a worker stuck in our own code, a driver that stopped
    answering - leaves that thread running after STOP, and the workers used to
    read ``self._running`` and ``self._divert`` live. After the next START an old
    capture thread read the NEW session's handle with the old session's random
    generator, unwatched, and an old watchdog judged the new session's
    not-yet-started threads dead and recorded a fault against a healthy session
    (external review P2-12, both reproduced). ``live`` goes down once and never up
    again, so a worker that outlives its session can only end; and a stop or a
    fault it reports is ignored unless its session is the current one (see
    ``_stop_locked``). The one thing it can still do is finish the packet it was
    holding, which then lands in the next session: an extra check per packet on
    the capture thread was judged too high a price for that one packet.

    ``busy`` - when the inject thread took the packet it is still putting back on
    the wire (``None`` between packets). The watchdog's view of the injector, as
    ``_cap_beat_at`` is its view of the capture thread (external review P3-9).
    ``woken`` - set by STOP, so the watchdog ends at once instead of finishing
    the tick it is sleeping through. ``stuck`` - the workers STOP could not join,
    this session's and any earlier one's still alive at its START, so the next
    START can say so (``_start_locked``). ``guard`` - held by the watchdog's read
    of the driver's counters and by STOP's close of this handle, so the two never
    meet in the driver library (``driverwait.watch_overflow``, ``close_after_read``).
    """
    __slots__ = ("live", "divert", "busy", "woken", "stuck", "guard")

    def __init__(self, divert, stuck=()):
        self.live, self.divert, self.busy, self.woken, self.stuck = (
            True, divert, None, threading.Event(), stuck)
        self.guard = threading.Lock()

    def close_after_read(self, wait_s):
        """Close the handle after a counter read in flight, never during it. That read
        is ~0.1 ms; one that hangs in the driver must not hold the user's packets, so
        after ``wait_s`` the handle is closed anyway. So it is when the wait itself is
        interrupted: a Ctrl+C lands in it as an exception, which goes on afterwards."""
        guarded = False
        try:
            guarded = self.guard.acquire(timeout=wait_s)
        finally:
            try:
                self.divert.close()
            except Exception as _exc:
                crashlog.note(_exc, "engine")
            finally:
                if guarded:
                    self.guard.release()


class BeanEngine:
    def __init__(self, log_fn=lambda *_: None):
        self._log_fn = log_fn
        self.core = BeanCore()
        self._divert = None
        self._running = False
        self._session = None        # the running (or last) session's _Session
        self._heap = []
        self._cv = threading.Condition()
        self.max_queue = 20000
        self._slock = threading.Lock()
        # The session's flow rows, their lock and their cap policy (connlog.py).
        # The two resolvers are passed as bound methods rather than moved in with
        # the rows: they read _ports and _socketwatch, which this class swaps at
        # start and stop, so a second reference kept over there would be a new way
        # for the two to disagree.
        self._conns_log = ConnectionLog(self._process_for, self._pid_for)
        # Whether a flow has carried STUN, for the call scope (decide() step 2): the
        # ICE labels live with these rows. Once per engine, because neither the core,
        # the log nor its dict is ever replaced; every start empties the dict in place.
        self.core.read_call_flows_from(self._conns_log.rows.get)
        self._overflow_warned = 0.0     # rate-limit for the queue-overflow warning
        self._send_warned = 0.0         # rate-limit for the failed-injection warning
        self._rst_warned = 0.0          # rate-limit for the failed-reset warning
        self._seed = None           # None => random; int => reproducible
        self._rng = random
        self._effective_seed = None  # actually used seed (always concrete after start)
        self._start_wall = None
        self._start_mono = None
        self._filter = ""
        self._events = _EventLog()  # event log: (elapsed, iso, kind, text)
        self._elock = threading.Lock()
        self._mark = None           # session_mark(): the last event that changed the impairing
        self._scenario_runner = None
        self._t_cap = None          # capture thread (joined on stop)
        self._t_inj = None          # inject thread (joined on stop)
        self._t_wd = None           # watchdog thread (deadline + worker health)
        # The capture thread's pulse, read by the watchdog. Two values, because one
        # cannot answer the question: a thread that has not moved is either blocked
        # in `recv()` on a quiet link, which is normal and may last all session, or
        # stuck in our own code, which is the failure. `_cap_waiting` says which.
        self._cap_waiting = False
        self._cap_beat_at = None
        self._stop_lock = threading.RLock()
        self._deadline = None       # monotonic time to stop at (None = no limit)
        self._duration = 0.0        # the requested session length, for reports
        self._stop_mono = None      # session clock, frozen at STOP (see now_ref)
        self._stop_wall = None
        self._conns_settled = True  # see connections_settled
        self._targeting = None      # live ProcessTargeting, when a target is set
        self._target_lock = threading.Lock()
        # Resolves the targeted port set OFF the capture thread (see
        # target_resolver.py). One per engine, retargeted rather than restarted.
        self._resolver = TargetResolver()
        self._ports = portmap.default_table()   # local port -> process (capture time)
        # Live local_port -> pid map from WinDivert SOCKET events. Created in
        # start() only on the real-WinDivert path (or when a source is injected);
        # None on the synthetic/simulate path, where targeting falls back to the
        # poller. See _start_socketwatch. Targeting resolves against it whenever a
        # session has one - the choice is made in _targeting_table().
        self._socketwatch = None
        self._driver_queue = None   # WinDivert's queue settings, read at start()
        # Set at start(); an explicit attribute so session_info() can report it
        # before the first session as well as after one. False, or what the driver's
        # filter took: filters.BY_ADDRESS, or BY_PORT once the ports are in it.
        self._narrowed = False
        # How the session RAN, as only the engine knows it, for the command that
        # repeats it (repro.session_command): on a stand-in for the driver
        # (--simulate, tests) or not, and with which scenario file and loop. Set
        # when a session starts and kept after it ends - a report is written after
        # STOP, and it has to describe the session that just ended.
        self._simulated = False
        self._scenario_file = None
        self._scenario_loop = False
        # How long packets waited in WinDivert's queue before this one: its QPC
        # seams, sample clock, warning and peak (driverwait.py). Before
        # reset_stats() below, which resets it with the counters.
        self._driver_wait = driverwait.DriverWait(self.log, self.log_event)
        # True while this session holds a fine Windows timer tick (see start()).
        # Tracked rather than released blindly: the OS refcounts the requests per
        # process, so releasing one we were never granted unbalances the count.
        self._fine_timers = False
        # True while this session holds a shortened interpreter thread-switch
        # interval (see start()). Tracked for the same reason as the tick above:
        # the give-back is refcounted in winenv, and releasing one we never took
        # would let another session's stop restore the wrong value.
        self._fast_switch = False
        self.stop_reason = None     # "user" | "duration" | "fault" | "exit"
        self.fault = None           # last fatal worker error, if any
        self.fault_rights_missing = False   # that error is a right the system refused
        self.reset_stats()

    def set_seed(self, seed):
        self._seed = None if seed in (None, "", -1) else int(seed)

    def effective_seed(self):
        return self._effective_seed

    def log(self, msg):
        """Hand one line to the log the owner passed in - which may raise.

        The sink is foreign code and it is called from the worker threads and
        from every stop. MEASURED 2026-09-28: a sink that raised on the deadline
        line killed the watchdog, and the session then never stopped at all, with
        nothing left watching it. Whatever the sink raises is recorded and ends
        here. A sink that BLOCKS cannot be fixed from this side, which is why the
        stop paths close the divert before they say anything (``_stop_locked``).
        """
        try:
            self._log_fn(msg)
        except Exception as _exc:
            crashlog.note(_exc, "engine.log")

    def _say(self, lines):
        for line in lines:
            self.log(line)

    def log_event(self, kind, text):
        now = time.monotonic()
        elapsed = (now - self._start_mono) if self._start_mono else 0.0
        with self._elock:
            self._events.append((round(elapsed, 2),
                                 time.strftime("%Y-%m-%d %H:%M:%S"), kind, text))
            if len(self._events) > 5000:
                self._events.cut += len(self._events) - 4000
                del self._events[:-4000]
            if kind in MARK_KINDS:
                self._mark = ((self._mark[0] + 1) if self._mark else 1, kind, text)

    def events_snapshot(self):
        with self._elock:
            return list(self._events)

    def events_after(self, since, limit):
        """``(events, newest)``: up to ``limit`` events numbered after ``since``, as
        ``(number, event)``, and the number of the newest one.

        Numbered from 1 at START and never renumbered, so a reader that comes back
        for what is new (an AI assistant, through the window) gets each event once
        even after the log is cut at 5000 - its position in the list would shift
        by the thousand cut off its front."""
        with self._elock:
            first = self._events.cut + 1
            skip = max(0, since + 1 - first)
            return ([(first + i, event) for i, event
                     in enumerate(self._events[skip:skip + limit], skip)],
                    self._events.cut + len(self._events))

    def session_mark(self):
        """``(number, kind, text)`` of the last event that changed what the session does
        to traffic (``MARK_KINDS``), or None before the first one - for a reader that
        splits what it measured at those moments (the Tools tab's Ping).

        The number counts every such event for the life of this engine: the event log
        itself is emptied at START and cut at 5000 entries, and its times are whole
        seconds, so neither its length nor a time tells two moments apart."""
        with self._elock:
            return self._mark

    def now_ref(self):
        """The session clock's "now": frozen at STOP.

        Everything the UI derives from a timestamp (a connection's idle time, the
        session duration) must stop moving when the session does - a stopped
        tester that keeps counting seconds is simply lying.
        """
        return self._stop_mono if self._stop_mono is not None else time.monotonic()

    def session_info(self):
        elapsed = (self.now_ref() - self._start_mono) if self._start_mono else 0.0
        stamp = lambda w: (time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(w))
                           if w else None)
        return dict(seed=self._effective_seed, filter=self._filter,
                    start=stamp(self._start_wall), start_wall=self._start_wall,
                    stop=stamp(self._stop_wall), stop_wall=self._stop_wall,
                    running=self._running, elapsed=round(elapsed, 1),
                    duration=self._duration, stop_reason=self.stop_reason,
                    # None on the simulate path, which has no driver queue
                    driver_queue=self._driver_queue,
                    # True when the destination expressions were folded into the
                    # handle's filter. It has to be REPORTED, not just done: with it
                    # on, `filter` above is not the filter the user chose and `seen`
                    # no longer counts every packet on the machine. A report from a
                    # machine you do not have in front of you must say which of the
                    # two worlds produced its numbers.
                    narrowed=bool(getattr(self, "_narrowed", False)),
                    # What the command that repeats this session needs and the
                    # settings do not carry (see __init__). Additive keys.
                    simulated=self._simulated, scenario=self._scenario_file,
                    scenario_loop=self._scenario_loop)

    def capture_narrowed(self):
        """Did this session's driver filter get the destination folded into it?

        The same fact ``session_info()["narrowed"]`` reports, as a plain bool.
        Separate because the callers are different: ``session_info`` is the
        REPORTING surface (the repro report, the NDJSON summary) and builds a
        dict with two ``strftime`` calls, while the GUI asks this question on
        every 700 ms tick, on the UI thread, from more than one page.

        A START-time fact, and deliberately NOT cleared by ``stop()``: after a
        session ends its counters stay on screen, so the sentence describing what
        they cover has to keep describing the session that produced them.
        """
        return bool(self._narrowed)

    def capture_narrowed_to_port(self):
        """Does the driver hand over the targeted PORTS only? ``capture_narrowed``'s
        fact about one half of the destination, kept as long."""
        return self._narrowed == filters.BY_PORT

    # WinDivert's own queue, the one BEFORE ours. Nothing in this program used to
    # read it, so a session's numbers could not be interpreted: with QUEUE_TIME at
    # its default the driver may hold a packet for up to two seconds, and that
    # delay is added by this tool while being invisible to it. Measured on the
    # owner's machine (2026-07-28, elevated): LEN 4096, TIME 2000 ms, SIZE 4 MiB -
    # and note SIZE binds first for full frames, 4 MiB / 1500 B = 2796 packets, not
    # 4096. Reading them costs one call each, once per session.
    # The WinDivert ABI numbers, spelled out rather than imported from
    # ``pydivert.consts.Param``. The import is the problem: pydivert is a win32-only
    # dependency, so on the Linux half of the CI matrix it is absent, and reaching
    # for it here would make this return None on that runner while passing on
    # Windows. They cannot drift silently -
    # ``tests/test_engine.py::test_the_driver_queue_param_numbers_match_pydivert``
    # compares them with the real enum wherever pydivert IS importable.
    DRIVER_QUEUE_PARAMS = (("queue_len", 0), ("queue_time", 1), ("queue_size", 2))

    def _read_driver_queue(self):
        """The driver's queue settings, or ``None`` when there is nothing to ask.

        Only a real WinDivert handle answers this. ``SyntheticDivert`` and the test
        doubles have no ``get_param``, and that is not a failure - it is the
        simulate path, which has no driver queue to describe. ``None`` says exactly
        that; zeroes would read as "a queue of nothing", a different and false claim.
        """
        divert = self._divert
        if not hasattr(divert, "get_param"):
            return None
        with crashlog.quiet("engine.driver_queue"):
            return {name: divert.get_param(number)
                    for name, number in self.DRIVER_QUEUE_PARAMS}
        return None

    def time_left(self, now=None):
        """Seconds until the deadline (``None`` when the session has no limit)."""
        if self._deadline is None:
            return None
        return max(0.0, self._deadline - (time.monotonic() if now is None else now))

    # -- thin delegates to the decision core -------------------------------- #
    #
    # They are the surface the engine is DRIVEN through: `settings.apply_settings`
    # uses all fifteen, and so do ten test modules and one CI script - 67 call
    # sites, which is why they are a facade rather than dead weight.
    #
    # 🔴 Each one repeats its core signature instead of forwarding `*a`, and that
    # is the whole point of them being written out. `*a` erases the signature, so
    # a wrong argument count on THIS seam - the one between the decision core and
    # the threads that feed it - could only ever fail at runtime, and mypy had
    # nothing to check here no matter how many modules around it were annotated.
    # `tests/test_engine.py::test_every_core_setter_has_a_forwarder_that_matches_it`
    # keeps the two sides identical, which also closes the other half of the cost:
    # a new impairment field needs a forwarder, and nothing used to say so until
    # the AttributeError arrived.
    def set_params(self, loss_pct, corrupt_pct, dup_pct,
                   latency_ms, jitter_ms, down_kbps, up_kbps):
        self.core.set_params(loss_pct, corrupt_pct, dup_pct,
                             latency_ms, jitter_ms, down_kbps, up_kbps)

    def set_buffer(self, buffer_ms):
        self.core.set_buffer(buffer_ms)

    def set_loss_burst(self, mean_packets):
        self.core.set_loss_burst(mean_packets)

    def set_asymmetry(self, enabled, loss_pct, corrupt_pct, dup_pct,
                      latency_ms, jitter_ms, spike_prob_pct, spike_ms):
        self.core.set_asymmetry(enabled, loss_pct, corrupt_pct, dup_pct,
                                latency_ms, jitter_ms, spike_prob_pct, spike_ms)

    def set_target(self, active, ports=None):
        """Point the engine at a set of local ports (or a live port container).

        This is the ONE place the resolver is pointed at a target, whichever entry
        point got here: ``self._targeting`` used to be assigned only by
        ``target_for``, so installing a live targeting directly left the engine
        believing it had none while the core happily tested against it.

        Retarget only - the thread itself lives exactly as long as a SESSION does
        (started in ``start()``, joined in ``stop()``). A configured-but-not-started
        target must not have something scanning the socket table in the background.
        """
        if not active:
            with self._target_lock:
                self._targeting = None
            self._resolver.retarget(None)
        elif hasattr(ports, "on_miss"):          # a live ProcessTargeting
            with self._target_lock:
                self._targeting = ports
            self._resolver.retarget(ports)
        else:                                    # a plain set: nothing to refresh
            with self._target_lock:
                self._targeting = None
            self._resolver.retarget(None)
        # EVERY branch, including the two that clear the target: a live socket map
        # left pointing at a targeting nobody reads any more is the same dangling
        # callback that retarget() is careful to undo one line above.
        self._bind_socket_listener()
        self.core.set_target(active, ports)

    def _bind_socket_listener(self):
        """Let the live socket map tell targeting about a new socket as it happens.

        Called from both places that can change either end of that pair: installing
        a target (``set_target``) and creating the map (``start``). Whichever comes
        second wires them together, and a target removed mid-session detaches the
        listener rather than leaving the watcher calling into an orphan.

        The watcher may not exist at all (``--simulate``, or the SOCKET handle could
        not open), and then this is a no-op: targeting falls back to what it always
        did, the resolver's own tick.
        """
        watcher = self._socketwatch      # read ONCE: stop() clears it concurrently
        if watcher is None:
            return
        targeting = self._targeting
        watcher.on_socket(targeting.note_socket if targeting is not None else None)

    def targeting(self):
        """The live ``ProcessTargeting`` in use, if any."""
        return self._targeting

    def resolver(self):
        """The background resolver that keeps the port set fresh."""
        return self._resolver

    def _targeting_table(self):
        """The socket table targeting resolves against: the live SOCKET-event map
        when this session has one, else the polling port table (no real WinDivert,
        or the SOCKET handle could not open). Both expose the same read surface, so
        this is the single place the choice is made."""
        return self._socketwatch if self._socketwatch is not None else self._ports

    def target_for(self, matcher):
        """Live targeting for a compiled matcher (reused while the expression holds).

        Rebuilding it on every apply would throw away the port cache and the
        process-info cache several times a second for nothing.

        No rebuild happens here. Resolving costs syscalls and a psutil walk, and
        this is called from whichever thread applied the settings - the UI thread
        among them. The resolver does it (see ``target_resolver``); ``start()``
        forces one synchronous pass so the very first packet already has a port
        set to test against.
        """
        from .targeting import ProcessTargeting
        # Locked: a GUI apply and a scenario step can both land here, and two
        # threads racing to build a ProcessTargeting would leave the resolver
        # pointed at an orphan while the core tested against the other one.
        with self._target_lock:
            current = self._targeting
            if current is None or current.expression != getattr(matcher, "raw", str(matcher)):
                # Resolve against the live socket-event map when this session has one,
                # the poller otherwise (2c). If targeting is built before start(), the
                # watcher does not exist yet -> poller now, rebound to the watcher in
                # _start_locked.
                current = ProcessTargeting(matcher, table=self._targeting_table())
                self._targeting = current
        # Pointing the RESOLVER at it is set_target's job (one place, one
        # responsibility) and start() reconciles the two either way.
        return current

    def set_flap(self, enabled: bool, period_s: float, down_pct: float,
                 hold: bool = False) -> None:
        self.core.set_flap(enabled, period_s, down_pct, hold=hold)

    def set_dest(self, active, ip=None, port=None):
        self.core.set_dest(active, ip=ip, port=port)

    def targeting_active(self):
        """True when process or destination targeting is narrowing traffic."""
        return self.core.targeting_active()

    def process_target_active(self):
        """True when a PROCESS target is narrowing what gets impaired.

        The process half of ``targeting_active()`` on its own. It is the half a
        narrowed capture cannot express - ``processId`` is a bad token on the
        NETWORK layer, so the driver hands over the destination's traffic from
        every process and ``decide()`` step 1 does the rest. That difference is
        the whole reason the coverage verdict has a state for it
        (``gui/scope.py``).
        """
        return self.core.process_target_active()

    def call_parts_met(self):
        """``None`` with no call scope armed; otherwise whether a packet of a ticked
        part of a call has been in scope since the parts were set or the session
        started (``BeanCore.call_met``).

        For the GUI's tick, on the UI thread: two attribute reads and no lock. Each
        is one store on the capture thread, and a reader that catches the parts
        changing between the two is put right by the next tick.
        """
        core = self.core
        if not core.call_parts:
            return None
        return core.call_met

    def set_ip_family(self, ipv4_only=False, ipv6_only=False):
        self.core.set_ip_family(ipv4_only=ipv4_only, ipv6_only=ipv6_only)

    def set_call_parts(self, checks=False, turn_control=False, media=False):
        self.core.set_call_parts(checks=checks, turn_control=turn_control, media=media)

    def set_payload(self, udp: "str | Matcher | None" = None,
                    tcp: "str | Matcher | None" = None) -> None:
        self.core.set_payload(udp=udp, tcp=tcp)

    def set_lan(self, enabled):
        self.core.set_lan(enabled)

    def set_internet_only(self, enabled):
        self.core.set_internet_only(enabled)

    def set_block(self, active, ip=None, port=None, reject=False):
        self.core.set_block(active, ip=ip, port=port, reject=reject)

    def set_advanced(self, syn_drop_pct, max_size):
        self.core.set_advanced(syn_drop_pct, max_size)

    def set_spike(self, prob_pct, spike_ms):
        self.core.set_spike(prob_pct, spike_ms)

    def set_nat(self, timeout_s):
        self.core.set_nat(timeout_s)

    def set_nat_filter(self, on, any_port=False):
        self.core.set_nat_filter(on, any_port)

    def set_rst(self, prob_pct, cooldown_s):
        self.core.set_rst(prob_pct, cooldown_s)

    def set_schedule(self, steps_kbps):
        self.core.set_schedule(steps_kbps)

    def reset_now(self, duration_s=2.0, now=None):
        self.core.reset_now(duration_s, now=now)
        self.log_event("RESET", "events.manual_reset")

    # -- scenario ------------------------------------------------------------ #
    def is_running(self):
        return self._running

    def start_scenario(self, scenario, base_settings, log=lambda *_: None):
        """Start a background runner that applies scenario steps over time.

        Any previous runner is stopped FIRST. Overwriting the attribute without
        stopping it left the old thread alive and unreachable: ``stop_scenario``
        only ever knew about the current object, so the orphan kept applying its
        own steps to the same engine, and two scenarios fought over the settings
        with nothing on screen to say why. Today's callers start once per session
        (GUI and CLI both), so this was found by reading, NOT reproduced in the
        running program - the guard is here because "nobody calls it twice today"
        is not a property of the engine.
        """
        self.stop_scenario()
        self._scenario_runner = ScenarioRunner(self)
        self._scenario_runner.start(scenario, base_settings, log)
        # After the runner took it, so a scenario that never ran is not reported.
        # The loop is read now: both callers set it on the object just before.
        self._scenario_file = getattr(scenario, "source", None)
        self._scenario_loop = bool(scenario.loop)

    def stop_scenario(self):
        if self._scenario_runner is not None:
            self._scenario_runner.stop()

    def worker_failed(self, error):
        """A worker thread this engine does not OWN has died. Same answer as ours.

        The scenario runner lives above the engine (it is a separate module for a
        dependency reason), so the watchdog's dead-thread check cannot see it: that
        one walks ``_t_cap`` and ``_t_inj``. This is the same door for the thread
        the engine cannot watch, and it exists so there is only one answer to "a
        worker died" rather than a second, quieter one for the scenario.

        ``blocking=False`` for the reason the watchdog uses it (F2): the caller is
        a worker thread of its own, and an external ``stop()`` must never be left
        waiting on a lock this call is blocked on.
        """
        self._fail_stop(error, blocking=False)

    def scenario_finished(self):
        """True once a non-looping scenario has played its whole timeline.

        The end of a timeline is the runner's fact (it owns the tail past the
        last step), so callers ask instead of recomputing it from
        ``Scenario.duration`` - a second reader of the same value drifts on the
        first edit. False when there is no scenario, when it loops, and when the
        runner ended for any other reason (``stop()``, or this engine going
        down): those are endings, but not a scenario that completed.
        """
        runner = self._scenario_runner
        return bool(runner is not None and runner.finished)

    def rebase_scenario(self, base, log=lambda *_: None):
        """"Apply changes" while a scenario plays: the runner applies ``base`` and
        lays every later step over it (``ScenarioRunner.rebase``, owner decision
        D-6). False when no scenario is playing - then nothing was applied here,
        and the caller applies ``base`` itself.

        The runner does the applying, not the caller, because only the runner can
        keep a step from landing between the two: see ``ScenarioRunner.__init__``.
        """
        runner = self._scenario_runner
        return bool(runner is not None and runner.rebase(base, log))

    # -- statistics / connection log ----------------------------------------- #
    def reset_stats(self):
        with self._slock:
            # scoped_seen sits next to seen because it is the same measurement
            # narrowed to the traffic the tool was asked to impair - and because
            # the stats CSV takes its column order from this dict.
            self.st = dict(seen=0, scoped_seen=0,
                           # Sits next to drop_loss because it describes the SAME
                           # loss: how many runs it arrived in. Zeroed here for
                           # the CSV column order (this dict is where it comes
                           # from); the value itself is the core's, and
                           # stats_snapshot merges it - the core zeroes it in
                           # reset_buckets, which start() calls in the same breath.
                           loss_bursts=0,
                           drop_loss=0, drop_overflow=0, corrupted=0,
                           duplicated=0,
                           # Packets the injector sent AFTER one that arrived
                           # later than they did - see _inject_loop for what this
                           # can and cannot say. It sits beside `duplicated`
                           # because both describe what the tool DID to a packet
                           # rather than a packet it dropped, and nothing else in
                           # here describes the ordering effect of latency,
                           # jitter and the latency spike.
                           reordered=0,
                           drop_syn=0, drop_mtu=0, drop_nat=0, drop_nat_filter=0,
                           drop_rst=0, drop_lan=0, drop_internet_only=0,
                           drop_block=0, drop_flap=0,
                           # Packets an outage HELD instead of dropping, so the
                           # mirror of drop_flap beside it. Zeroed here for the CSV
                           # column order, like loss_bursts; the value is the
                           # core's, merged by stats_snapshot.
                           flap_held=0,
                           drop_rate=0, drop_shutdown=0, drop_send=0,
                           # rst_reset counts CONNECTIONS torn down; drop_rst counts
                           # the packets each one then swallows for its cooldown, and
                           # rst_sent the RSTs that actually reached the stack. Three
                           # different questions - the repro report used to answer the
                           # first one with the second one's number.
                           rst_reset=0, rst_sent=0,
                           # A FOURTH question, and it sits beside rst_sent rather
                           # than inside rst_reset: how many blocked connections were
                           # refused rather than dropped in silence. 🔴 It reaches
                           # the stats CSV as `connections_refused` whether or not
                           # anybody adds it to a map - that file carries EVERY key
                           # in here, and the rename map only makes the names
                           # readable. This comment said the opposite for one commit,
                           # until the GUI smoke printed the header.
                           block_rejected=0,
                           bytes_in=0, bytes_out=0,
                           bytes_in_total=0, bytes_out_total=0,
                           # The same DELIVERED bytes as bytes_in/bytes_out, but
                           # counting only flows that passed the targeting gate.
                           # They exist so a view can answer "how much of this was
                           # MINE?" without walking the connection table, which is
                           # up to 200k rows. Written by the INJECT thread only -
                           # see _log_delivered for why that is safe without a lock.
                           bytes_in_scoped=0, bytes_out_scoped=0,
                           queue=0, peak_queue=0,
                           # The worst wait a packet had ALREADY served inside
                           # WinDivert before this tool even saw it. Milliseconds,
                           # not a count - the only float in here, and the only
                           # number that describes the queue in front of ours.
                           # Zeroed here for the CSV column order, like
                           # loss_bursts; the value is the measurement's
                           # (driverwait.py), merged by stats_snapshot.
                           driver_wait_peak_ms=0.0)
        # counters back to zero means the warning should be able to fire again:
        # a fresh measurement window that overflows must say so afresh
        # Arrival numbering, and the high-water mark it is judged against for the
        # `reordered` counter above. ONE fact in two variables, so they are reset
        # in one place: the mark only means anything against numbers from the same
        # numbering, and a session that inherited one without the other would judge
        # its first packets against a stranger. `stop()` clears the heap, so no
        # entry from the previous session can collide with a reused number - which
        # matters, because the number is also the heap's tie-breaker and two equal
        # keys would push it into comparing packet objects.
        #
        # Both are touched ONLY by the inject thread while a session runs, and this
        # method runs before that thread exists (from __init__ and from start(),
        # both before the workers are spawned).
        self._counter = itertools.count()
        self._last_sent = {True: -1, False: -1}
        self._overflow_warned = 0.0
        self._send_warned = 0.0
        self._rst_warned = 0.0
        self._driver_wait.reset()
        self._conns_log.clear()

    def connections_snapshot(self, limit=200):
        """Rows of the connection log - see ``connlog.ConnectionLog.snapshot``.

        Kept on the engine because it is the PUBLIC surface: `cli`, `gui`, the CSV
        export and the repro report all ask the engine for its connections.
        """
        return self._conns_log.snapshot(limit)

    def flow_scope(self, key):
        """Whether the connection log's flow ``key`` was impaired: True / False, or
        None when this session never captured it - ``connlog.ConnectionLog.scope_of``.
        A ping is the row ``("ICMP", remote address)``."""
        return self._conns_log.scope_of(key)

    def connections_settled(self):
        """True when the connection log cannot change before the next START.

        What a reader of the log needs in order to stop re-reading it: the
        Connections page rebuilt a 200 000-row table every second after STOP for
        nothing (performance review W-C1). ``is_running()`` is not that answer -
        it goes False at the START of a stop, and the stop writes to the log at
        its END: the packets still queued for delayed delivery are charged to
        their rows as dropped once the workers are joined, up to ``JOIN_S``
        later. A table read in between and never again would say "dropped 0" for
        flows that lost thousands. So this is False from the moment a session
        runs until its stop has finished, and True otherwise - including after a
        START that failed before running, which leaves the log as it was.

        The one thing it cannot speak for is a worker that outlived the join; the
        next START reports those (``_Session.stuck``). A plain attribute, read
        without a lock: it is written by one stop or start at a time, under
        ``_stop_lock``, after everything it vouches for.
        """
        return self._conns_settled

    def _log_delivered(self, key, size, is_out, scoped=False):
        """Credit delivered bytes to the session, to their flow's row, and to the
        scoped totals.

        ``scoped`` is THIS packet's verdict from ``decide()``, carried through the
        delay queue - not the row's flag, which only says that some packet of the
        flow was in scope. A call scope splits one flow, so the flag put all of a
        call's media into the targeted totals while only its checks were in scope;
        the per-packet verdict also makes these the delivered half of exactly the
        packets ``scoped_seen`` counts.

        The row half lives in ``connlog`` and takes no lock (its docstring carries
        the measurement); the session totals live here, because the stats dict is
        this class's. Written WITHOUT ``_slock`` for the same reason and the same
        trade: this thread is the only writer (``reset_stats`` zeroes them before
        any worker exists), readers only read, and an int rebind is atomic - a
        reader sees the old value or the new one, never a torn one. Taking _slock
        here would put the per-packet inject path in the queue behind stats
        readers, which is the 5% regression measured for the sibling counters.
        ``bytes_in``/``bytes_out`` went through ``_bump`` and its lock until the
        performance review of 2026-09-26 (W-A6) pointed at exactly this argument.
        """
        st = self.st
        total = "bytes_out" if is_out else "bytes_in"
        st[total] = st[total] + size
        self._conns_log.credit_delivered(key, size, is_out)
        if not scoped:
            return
        if is_out:
            st["bytes_out_scoped"] = st["bytes_out_scoped"] + size
        else:
            st["bytes_in_scoped"] = st["bytes_in_scoped"] + size

    def _process_for(self, local_port):
        """Process name owning ``local_port`` right now ("" when unknown).

        Resolved HERE, at capture time, and stored in the connection record: the
        GUI used to look the port up when it *displayed* the row, seconds later,
        by which time the socket was long closed - which is why the process
        column was mostly "?" even when running as Administrator.
        """
        try:
            # NOTHING here may reach the OS - this is the capture thread. The pid comes
            # from _pid_for (live socket map first, poller second) and the NAME comes
            # from the cache with cheap=True: never a refresh, never a psutil call.
            # process_for_port() used to be called instead, and its allow_refresh=False
            # was load-bearing for the same reason - left on, it would call
            # refresh_if_stale(miss=True) for every unknown port, i.e. four iphlpapi
            # calls (sometimes a psutil walk) in the packet path, measured at ~16 a
            # second against synthetic traffic. The watchdog keeps the table fresh and
            # warms the names instead, exactly as it already does eviction and rotation.
            #
            # A brand-new pid can therefore reach the row BEFORE its name does: the
            # watcher supplies the pid instantly, while the name waits for the
            # watchdog's warm_names. That is the honest split - a PID with no name yet
            # is still an answer, and _log_conn keeps retrying the name while packets
            # arrive, so the row fills itself in rather than staying "?" for ever.
            pid = self._live_pid(local_port)
            if pid is None:
                return ""
            return self._ports.name_of(pid, cheap=True)
        except Exception as _exc:
            # once(), not note(): this is the capture thread. A port table that
            # started failing turns every row's process into "?" - worth one
            # traceback, not one per packet.
            crashlog.once("engine.ports", _exc)
            return ""

    def _pid_for(self, local_port):
        """PID owning ``local_port`` right now (None when unknown).

        Resolved at capture time and stored, because the socket is usually gone by the
        time the row is displayed - and asked of the LIVE socket-event map first, the
        poller second. That order is the point: the poller is a snapshot taken a few
        times a second, so a flow that opens AND finishes inside one refresh interval
        left a row with no owner at all, and short-lived connections are exactly what
        this tool gets pointed at. The watcher is told the owner BEFORE the SYN reaches
        the NETWORK layer - measured 2026-07-28 at 0.018-0.027 ms ahead, 10 runs out of
        10 - so the row can usually be stamped from its first packet. "Usually": that
        margin is the gap at the DRIVER, and whether the watcher's own handling fits
        inside a few tens of microseconds is not measured (see socketwatch.py).

        Neither path may touch the OS from here - this is the capture thread. The
        watcher lookup is a lock-free dict read (see ``SocketWatcher.pid_for``) and the
        poller's is a plain ``get`` on an already-cached map. Guarded by
        ``tests/test_hot_path.py``.
        """
        try:
            return self._live_pid(local_port)
        except Exception as _exc:
            crashlog.once("engine.ports.pid", _exc)
            return None

    def _live_pid(self, local_port):
        """The owning pid: live socket map first, poller second. MAY RAISE.

        Deliberately without a handler of its own, because its two callers are two
        different FAILURE DOMAINS and each has to be able to report for itself: a
        broken pid lookup is ``engine.ports.pid``, a broken name lookup is
        ``engine.ports``. Wrapping it here collapsed both into one record and
        ``tests/test_processes.py::test_engine_records_a_broken_port_table_instead_of_going_quiet``
        caught exactly that - a port table that broke would have reported half of what
        it does now.
        """
        watcher = self._socketwatch      # read ONCE: stop() clears it concurrently
        if watcher is not None:
            pid = watcher.pid_for(local_port)
            if pid is not None:
                return pid
        return self._ports.pid_for(local_port)

    def stats_snapshot(self):
        with self._slock:
            s = dict(self.st)
        with self._cv:
            s["queue"] = len(self._heap)
        # Counted by the DECISION core, not by this loop: only ``decide()`` can
        # see a run of losses begin. Read without ``core._lock`` on purpose and
        # for the same reason ``SocketWatcher.pid_for`` takes none - it is one
        # int, the capture thread holds that lock for every packet, and a snapshot
        # is allowed to be a moment old. (A free-threaded build would have to
        # revisit this, along with the other lock-free reads - backlog B-2.)
        s["loss_bursts"] = self.core.loss_bursts
        s["flap_held"] = self.core.flap_held
        # The same bargain for the driver-wait peak (see driverwait.DriverWait).
        s["driver_wait_peak_ms"] = self._driver_wait.peak_ms
        # And for what an overloaded driver did, where the platform's driver counts
        # it (Linux): written by the watchdog's tick, since the last stats reset.
        # Absent on Windows, so its snapshot - CSV columns, JSON counters - is what
        # it was. MEASURED on Linux: a session told to drop everything said 100%
        # while a third of the traffic went around this tool.
        if capture_backend.current().counts_overload:
            bypassed, dropped = capture_backend.OVERLOAD_STATS
            s[bypassed] = self._driver_wait.bypassed
            s[dropped] = self._driver_wait.dropped
        return s

    def _bump(self, key, n=1):
        with self._slock:
            self.st[key] += n

    # -- lifecycle ------------------------------------------------------------ #
    def start(self, filt, divert=None, duration=0, socket_source=None, narrow=False,
              admit=None):
        """Start a session. Returns False when ``admit`` turned it down.

        ``divert``        - optional object with recv()/send()/close() (tests, --simulate),
        ``duration``      - seconds after which the engine stops itself (0 = no limit),
        ``socket_source`` - optional injected event source (or factory) for the
                            SocketWatcher (tests); on the real path it is opened from
                            WinDivert. See ``_start_socketwatch``.
        ``narrow``        - fold the destination expressions into the DRIVER's filter
                            when that can be proven safe, so traffic that could never
                            be impaired is not handed to this process at all. Start-only
                            for the same reason ``filter`` is: the handle's filter is
                            fixed when it opens.
        ``admit``         - "is this session still wanted?", asked under the lock
                            STOP takes, before anything opens. For a caller that can
                            be told to go away while it prepares the start: the GUI
                            window closing while START resolves its target (external
                            review P2-14). Asked before the lock, a close could land
                            between the answer and the start - its stop found nothing
                            running and its driver release nothing loaded, and the
                            start then loaded a driver that nothing unloaded. Under
                            the lock, a close either comes first and is told "no"
                            here, or waits in stop() until this start is over.
        """
        # Held for the whole start: a worker can fail (and call stop()) before the
        # remaining threads are even spawned - stop() would then null out the
        # thread handles under our feet.
        with self._stop_lock:
            if admit is not None and not admit():
                return False
            return self._start_locked(filt, divert, duration, socket_source, narrow)

    def _start_locked(self, filt, divert, duration, socket_source=None, narrow=False):
        if self._running:
            # Internal/developer error: the GUI and CLI both guard against
            # this, but a second start would spawn duplicate worker threads
            # sharing one divert (double-processed packets, corrupt stats).
            raise RuntimeError("BeanEngine.start() called while already running")
        # A worker STOP gave up on can still be running - spinning in a pattern on a
        # core, or stuck in a driver call. It is kept out of this session (_Session
        # says what the one packet it holds can still do), but the user should know
        # why the processor may be busy, so it is said once per
        # START while it lives. Here, before the handle opens: a log that blocks now
        # holds nothing. Only the ones still alive travel on to the next session.
        previous = self._session
        stuck = tuple(t for t in previous.stuck if t.is_alive()) if previous else ()
        if stuck:
            self.log(T("log.previous_session_stuck"))
        # "Real WinDivert" == the engine is about to create the divert itself; only
        # then can a second (SOCKET-layer) handle be opened. Captured before the line
        # below reassigns ``divert``.
        real_windivert = divert is None
        # Only on the real path: an injected divert (tests, --simulate) never reads
        # this string, so narrowing it would change a number in the report without
        # changing a single packet - the kind of cosmetic lie this project hunts.
        self._narrowed = False
        if real_windivert and narrow and self.core.dst_active:
            port = filters.narrowing_port(self.core.dst_port_matcher, self.core.nat_filter,
                                          not self.core.nat_filter_port)
            filt, narrowed = filters.narrowed_filter(filt, self.core.dst_ip_matcher, port)
            if narrowed:
                self._narrowed = (filters.BY_PORT if filters.can_narrow(port)
                                  else filters.BY_ADDRESS)
        if divert is None:
            # The platform's capture driver, built where the choice is made once
            # (capture_backend.py) - on Windows, pydivert.WinDivert plus the
            # driver-used marker, exactly as this block used to do itself.
            divert = capture_backend.current().open_network(filt)
            # ...and this is the ONLY moment a native (segfault) crash becomes
            # possible - the kernel driver is now in play - so arm native crash
            # capture now, not at launch (keeps crashes/ from appearing until it
            # can actually be needed). No-op under --simulate/tests (no real driver).
            # It also builds the crash report's fixed context HERE, before the
            # handle opens: the first fault on the capture thread used to build it
            # there, and `platform.platform()` alone is 58-151 ms of WMI on Windows
            # - the capture thread standing still while the driver queues the
            # user's packets (performance review W-D3; see crashlog.arm_for_capture).
            crashlog.arm_for_capture()
        self._divert = divert
        # EVERYTHING SLOW HAPPENS BEFORE THE HANDLE OPENS (external review P1-5).
        # From the open on, WinDivert diverts every packet the filter matches into a
        # queue nothing reads until the capture thread starts: the user's traffic
        # waits there (and past the queue's limits is dropped), there is no watchdog
        # yet, and a STOP waits for this lock. The socket watcher and the first
        # target resolve used to run in that gap. MEASURED 2026-09-30 (elevated,
        # cold, with a target): 35.7-56.1 ms from the open to the first recv(),
        # 30-36 ms of it the target resolve, and 2 starts in 6 crossed the 50 ms
        # driver-wait threshold - a false "the driver is dropping packets" at START.
        # Before the open the same work holds nothing: the traffic flows as it did.
        # Starting the capture thread first instead is not an option - the first
        # packet has to meet a resolved target (_bind_targeting).
        try:
            socket_error = self._start_socketwatch(real_windivert, socket_source)
            self._bind_targeting()
            if hasattr(self._divert, "open"):
                self._open_with_retry(self._divert.open)
        except BaseException:
            # A handle that will not open is NOT a session. This used to be
            # swallowed into a debug crash record, and the damage was entirely
            # in what happened next: `_running` went True, three workers were
            # spawned, and the capture thread's first `recv()` failed with
            # `RuntimeError("WinDivert handle is not open")`. That message -
            # a symptom, naming nothing - became `self.fault`, the log line,
            # the event log and the repro report, while the actual cause
            # (measured with a filter the driver rejects: `OSError [WinError
            # 87] The parameter is incorrect`; `[WinError 5]` when not
            # elevated) never left crashlog at severity=debug.
            #
            # Both callers already handle this properly and neither could ever
            # reach that code: `cli._run_session` wraps start() to report
            # "cannot start the capture: {e}" with exit RUNTIME, and the GUI's
            # `_finish_start` shows the start-failed dialog. Both then add the
            # advice that fits THIS error code (`driver.open_failure_hint`) -
            # which for a long time was "run as Administrator" whatever had
            # failed. Raising is what wires them up.
            #
            # Cleared first so the engine is clean for a retry: `_running` is
            # still False here and this object never reached _LIVE_ENGINES. No
            # close() - a WinDivert handle that never opened raises from close()
            # too (measured), which would replace the real error with a second
            # meaningless one. What DID open before it is closed: the socket
            # watcher holds a WinDivert handle of its own, and a thread.
            self._divert = None
            self._stop_socketwatch()
            raise
        self._running = True
        self._conns_settled = False     # the log moves from here until STOP is over
        session = self._session = _Session(divert, stuck)
        # From here a failure stops the session (the except below), because the
        # handle is open. The try used to begin only where the workers were built,
        # so an exception in between - or a Ctrl+C, which lands on the CLI's main
        # thread, the one running this - left `_running` True and an open handle
        # that nothing drained and atexit could not see.
        try:
            # Only once the handle is open: a start that failed leaves the facts of
            # the session before it, which is the one its seed and counters still
            # describe.
            self._simulated = not real_windivert
            self._scenario_file, self._scenario_loop = None, False    # start_scenario sets
            self._driver_queue = self._read_driver_queue()
            # Cleared, not carried: a beat left over from the previous session is
            # older than CAPTURE_STALL_S the moment this one starts, so an engine
            # reused for a second run would fail-stop itself before its capture
            # thread drew breath.
            self._cap_waiting = False
            self._cap_beat_at = None
            # always establish a concrete seed - this makes EVERY session reproducible
            self._effective_seed = self._seed if self._seed is not None else random.randrange(1, 2**31 - 1)
            self._rng = random.Random(self._effective_seed)
            self._filter = filt
            self._start_wall = time.time()
            self._start_mono = time.monotonic()
            self._stop_mono = self._stop_wall = None
            self.reset_stats()
            with self._elock:
                self._events = _EventLog()
            self.core.reset_buckets(time.monotonic())
            try:
                self._duration = max(0.0, float(duration or 0))
            except (TypeError, ValueError):
                self._duration = 0.0
            self._deadline = (self._start_mono + self._duration) if self._duration > 0 else None
            self.stop_reason = None
            self.fault = None
            self.fault_rights_missing = False
            # Registered BEFORE the workers are spawned, not after: from the moment
            # the divert is open and _running is True, atexit and the watchdog must
            # be able to find this engine. Adding it only once every thread was
            # already up meant a failed Thread.start() (out of threads/memory - most
            # likely in the very load tests this tool is aimed at) left a "running"
            # engine holding an open divert that NOTHING would ever close: the exact
            # fail-open hole convention 20 forbids.
            _LIVE_ENGINES.add(self)
            # Ask Windows for a fine timer tick, for the life of the SESSION. The
            # injector releases a delayed packet by waiting on a Condition with a
            # timeout, and Windows rounds such a timeout up to the system tick, so
            # without this the tool overshoots every configured delay by up to a
            # tick (measured: a 10 ms setting delivered at a median of 18.3 ms).
            # Taken here rather than at import so an idle program holds nothing;
            # released in _stop_locked, AFTER the injector thread has been joined.
            # See winenv.request_fine_timers for why querying the system-wide
            # resolution instead would be reading the wrong number.
            self._fine_timers = winenv.request_fine_timers()
            # ...and ask the INTERPRETER for the same courtesy, also for the life of
            # the session. The capture and inject threads hand every packet to each
            # other and both leave the interpreter for a syscall, so each packet
            # costs two waits for the interpreter lock - and CPython lets a waiter
            # sleep up to sys.getswitchinterval() (5 ms) before it insists. That
            # wait, not the driver, is what the syscalls were spending their time
            # on: send measured 26.9 us with nobody to contend with and 56.7 us
            # here. Paired, inside one session, this is worth a median 1.33-1.36x
            # end to end (24 pairs of 24, loopback and a real interface) at LOWER
            # CPU per packet. Full measurement in winenv.request_fast_thread_switch.
            self._fast_switch = winenv.request_fast_thread_switch()
            # UNCONDITIONALLY, target or no target: the resolver's life is the SESSION's.
            # Starting it only when a target already exists meant that narrowing down
            # mid-run - press START, watch, then type a process - left nobody keeping
            # the port set fresh, so it froze at whatever the first resolve produced and
            # new sockets were never picked up. That is precisely the failure live
            # targeting exists to prevent. With no target it blocks on its event and
            # costs nothing.
            self._resolver.start()
            self._t_cap = threading.Thread(target=self._capture_loop, args=(session,), daemon=True)
            self._t_inj = threading.Thread(target=self._inject_loop, args=(session,), daemon=True)
            self._t_wd = threading.Thread(target=self._watchdog_loop, args=(session,), daemon=True)
            # Before any worker exists, so the event log starts with START whatever
            # a worker records next; it is a list in memory and cannot block.
            self.log_event("START", f"filter={filt}, seed={self._effective_seed}"
                                    + (f", duration={self._duration:g}s" if self._duration else ""))
            # The QPC frequency (unless a test supplied one) and the floor under the
            # driver-wait samples, read the moment before the capture thread exists:
            # a packet stamped earlier waited for this start, not in a driver the
            # tool cannot keep up with (external review P1-5, see DriverWait.begin).
            self._driver_wait.begin()
            self._t_cap.start()
            self._t_inj.start()
            if socket_error is not None:
                # Recorded only for a start whose NETWORK handle opened (D-35). A
                # start that fails there has usually failed the SOCKET handle for
                # the same reason (no rights, no driver), and its own error already
                # reaches the user - a crash record of the same cause would be noise
                # in crashes/. A SOCKET handle that failed ALONE is worth one, every
                # session (`once` kept the first per process, P3-21): targeting then
                # runs on the poller for the whole session. Here, not right after the
                # open: a record writes a file and asks the GUI for its context, and
                # nothing drained the handle meanwhile.
                crashlog.note(socket_error, "engine.socketwatch.start")
            # ANNOUNCED ONCE THE HANDLE IS BEING DRAINED, and before the watchdog.
            # The log is the caller's code and can block (a console paused by a
            # text selection): said while the handle was open and nothing read it,
            # a blocked line held ALL the filtered traffic for as long as it blocked
            # (external review, pinned to P1-5 from NOWE-5a-1; reproduced). Now the
            # capture and inject threads run meanwhile. NOT after the watchdog: a
            # watchdog that finds a fault while this start still holds _stop_lock
            # leaves the stop to the lock's holder - this line, blocked.
            #
            # The log still reads START -> fault -> STOP. These lines once sat after
            # the workers had RUN, and a session that faulted at once printed its
            # log backwards (recv error, engine fault, then "Start. Filter: ...");
            # a fault is said by the stop, and a stop waits for this lock, so it now
            # comes after these lines. A worker's WARNING takes no lock, so one
            # raised in the first instant (a first send that fails) can precede
            # "Start." - the price of not holding the traffic (D-36).
            self.log(f"{T('log.start_filter')}: {filt}  (seed={self._effective_seed})")
            if self._driver_queue:
                # Said once, at START, because it frames every number that follows. The
                # three values are CEILINGS, not a delay the tool always adds - the text
                # says so, and takes the warning threshold from the constant it quotes.
                q = self._driver_queue
                self.log(T(capture_backend.current().text("driver_queue"), n=q["queue_len"],
                           t=q["queue_time"], kb=q["queue_size"] // 1024,
                           warn=f"{driverwait.WARN_MS:g}"))
            self._t_wd.start()
        except BaseException as exc:
            # A worker (or the resolver) could not be spawned. Do NOT leave a running
            # engine with an open divert and no capture thread draining it - fail OPEN:
            # stop() closes the divert, stops/joins whatever DID start, and clears
            # _running. Then re-raise so the caller (GUI _finish_start, CLI) reports the
            # failure instead of believing the session is live. Convention 20.
            # The fault is said BY the stop, after the divert is closed: said first, a
            # log that blocks held the divert open for as long as it blocked. Called
            # directly because start() already holds _stop_lock.
            self._stop_locked("fault", say=(T("log.engine_fault", e=str(exc)),))
            raise

    # Two extra tries, ~0.45 s in total, and ONLY for a driver on its way out.
    # Short on purpose: this is for a driver that is finishing an unload started
    # milliseconds ago (another program closing), which is over as soon as the last
    # handle goes. It cannot rescue a start blocked by a session that is still
    # RUNNING somewhere - that lasts as long as the session does, and the dialog
    # says so instead of stalling the window.
    OPEN_RETRY_DELAYS_S = (0.15, 0.30)

    def _open_with_retry(self, open_handle):
        """Open a handle, letting a driver that is mid-unload finish first.

        MEASURED 2026-08-04: stopping the WinDivert service while another handle is
        open leaves it in "stop pending", and every open until that finishes fails
        with 433. Our own exits no longer do that to each other (see
        ``driver.release_on_exit``), but nothing stops ANOTHER program that uses
        WinDivert from doing it, and a start that fails because it arrived 100 ms
        early is a start that should simply have waited. 1058 is the same moment seen
        a little later (``driver.still_unloading``, which also clears it).

        ``open_handle`` - the NETWORK handle's ``open``, or the socket watcher's
        ``start``, which opens the SOCKET one. That one opens FIRST (external review
        P1-5), so it meets an unloading driver first: without the wait it would
        fall back to the poller for the whole session while the NETWORK handle,
        opened a moment later, found the driver ready.
        """
        from .driver import still_unloading
        said = False
        for delay in self.OPEN_RETRY_DELAYS_S + (None,):
            try:
                open_handle()
                return
            except BaseException as exc:
                if delay is None or not still_unloading(exc):
                    raise
                if not said:
                    # A pause the user can see needs a reason the user can read.
                    self.log(T("log.driver_still_unloading"))
                    said = True
            time.sleep(delay)

    def _start_socketwatch(self, real_windivert, socket_source):
        """Start the live socket-event map for this session, when one is available.

        Runs only on the REAL WinDivert path (or with an injected source, for
        tests): the SOCKET-layer handle needs the same driver the NETWORK handle
        does. On the synthetic/simulate path there is nothing to open, so the engine
        keeps using the polling port table - the testable-without-WinDivert contract
        holds. This method only keeps the map LIVE; pointing targeting at it is
        _bind_targeting's job (see _targeting_table).

        Failure to open the SOCKET handle DEGRADES to the poller; it does not fail
        the session. A tester who cannot open a second handle still gets impairment
        via the (racier) polling path, not a dead session - and it is recorded, not
        swallowed: the failure is RETURNED, and start() records it once the NETWORK
        handle has opened and the capture thread drains it (see there for why not
        before). None otherwise.
        """
        factory = None
        if socket_source is not None:
            factory = socket_source if callable(socket_source) else (lambda: socket_source)
        elif real_windivert:
            # None when the platform's driver has no event source this map can
            # rest on - then the session polls the table, as it does on any path
            # without one (see capture_backend).
            factory = capture_backend.current().socket_source_factory()
        if factory is None:
            self._socketwatch = None
            return None
        from .socketwatch import SocketWatcher
        watcher = SocketWatcher(names=self._ports, source_factory=factory)
        # SUBSCRIBE FIRST, THEN SNAPSHOT. The other order looks equally sensible and
        # has a hole in it: a socket created between the snapshot being collected and
        # the event source being opened is in NEITHER - the snapshot predates it and
        # no event announced it - so it stays unknown until a later reconcile, which
        # for a short-lived connection is for ever. REPRODUCED 2026-08-04 by opening
        # a connection inside that window: the flow was never in scope, while the
        # connection table still named an owner for it (from the poller), which is
        # exactly the reported symptom.
        #
        # This order has no hole: anything created before the snapshot is IN the
        # snapshot, anything created after it is announced by an event. The overlap
        # is already handled - reconcile applies a snapshot entry only when the
        # snapshot was collected after whatever an event last said about that port.
        #
        # ...and PUBLISHED BEFORE THE THREAD EXISTS, which is what makes that
        # reordering safe. `stop()` stops whatever `self._socketwatch` points at, so
        # a watcher running while the attribute is still None is a thread with an
        # open WinDivert handle that nothing will ever stop - precisely the leak
        # convention 20 exists to prevent. Assigning after the bootstrap widened
        # that window from one statement to a whole port-table walk, and
        # `test_concurrency_chaos.py::test_the_socket_watcher_survives_start_stop_cycles`
        # caught it. Same shape as `_LIVE_ENGINES.add(self)` in start().
        self._socketwatch = watcher
        try:
            self._open_with_retry(watcher.start)
        except Exception as exc:
            # Stopped, not only dropped: a start that failed past the open (its
            # thread would not start) holds an open handle nothing else will close.
            watcher.stop()
            self._socketwatch = None
            return exc
        # Bootstrap from the current socket table, so connections OPEN before this
        # session are known from the first packet (events only announce NEW sockets).
        with crashlog.quiet("engine.socketwatch.bootstrap"):
            self._ports.refresh(force=True)
            # collected(), not snapshot(): the watcher weighs this data against what
            # its own events say, so it needs to know WHEN the data was gathered.
            ports, collected_at = self._ports.collected()
            watcher.reconcile(ports, collected_at)
        return None

    def _stop_socketwatch(self):
        """Stop this session's live socket map, if it has one: it holds a WinDivert
        handle and a thread, and nothing may be left sniffing after the session.

        Targeting goes back to the poller first (external review P3-20). Left on
        the stopped map, it resolved against the sockets of the moment of STOP, and
        the "Targeting" line of the next START counted those. Under _target_lock,
        so a target_for() racing this cannot leave a new targeting on the watcher.
        """
        watcher, self._socketwatch = self._socketwatch, None
        if watcher is not None:
            with self._target_lock:
                if self._targeting is not None:
                    self._targeting.set_table(self._ports)
            watcher.stop()

    def _retire_socketwatch(self, watcher, session):
        """Back to the poller when the live socket map's reader died (P3-21).

        The map would live on the watchdog's reconcile alone, while targeting's
        ``refresh`` is a no-op on it - so a new socket waited for the next snapshot
        (0.2-0.5 s), where the poller rebuilds on a miss (0.05 s). Same guards as
        ``_worker_stop``: this session's watchdog only, and never waiting for
        ``_stop_lock`` - a START or STOP holding it runs this again next tick.
        """
        if session is not self._session or not self._stop_lock.acquire(blocking=False):
            return
        try:
            if self._socketwatch is watcher:
                self._stop_socketwatch()
        finally:
            self._stop_lock.release()

    def _bind_targeting(self):
        """Resolve the target once, synchronously, for the session that is starting.

        So the very first packet is tested against a populated port set instead of
        an empty one. Safe to block here: start() already runs off the UI thread
        (the GUI drives it through gui/session_control.py), and this is the only place
        the resolution is allowed to be synchronous. It is the slowest step of a
        START - 30-36 ms cold and elevated (measured 2026-09-30) - which is why
        start() runs it before the handle opens.
        """
        # Held across the whole binding, not just the read. ``_targeting`` is
        # shared with every other thread that can install a target (a GUI
        # "Apply", a scenario step), and this block reads it and then acts on
        # that reference three times. Bare, a concurrent set_target() landing in
        # the middle would leave the resolver pointed at an ORPHAN while the core
        # tested against the object that replaced it - the same class of mismatch
        # set_target() was fixed for (see its docstring). Consistency of access,
        # not an observed symptom: the race was NOT reproduced (25 start/stop
        # cycles against a concurrent applier in test_concurrency_chaos.py stayed
        # green), and it is narrow today because the CLI applies before start.
        #
        # Safe to hold here. Lock order is _stop_lock -> _target_lock ->
        # ProcessTargeting._lock -> PortTable._lock, and nothing walks it the
        # other way: the resolver never calls back into the engine, and
        # retarget() is only ever reached with _target_lock already held. There is
        # not even contention here - the resolver starts after this, and stop()
        # joins it - so the synchronous refresh() has no contender.
        with self._target_lock:
            targeting = self._targeting
            if targeting is None:
                return
            # Point targeting at the live map when we have one, at the poller
            # otherwise (2c). Targeting may have been built before start() (the GUI
            # applies it first), against the poller, so this is where it is
            # (re)bound to whatever this session actually has - which is why the
            # socket watcher starts first.
            targeting.set_table(self._targeting_table())
            with crashlog.quiet("engine.target"):
                targeting.refresh()
            # Reconcile: whichever path installed the target (target_for alone, or
            # set_target), the session starts with the resolver pointed at it - and
            # with the live map talking to it, which set_target could not do when
            # it ran before this session had a map at all.
            self._resolver.retarget(targeting)
            self._bind_socket_listener()

    EVENT_BY_REASON = {"duration": "events.duration_reached",
                       "fault": "events.fault"}

    def stop(self, reason="user"):
        """Stop the session and release the divert. Safe to call twice / from any thread.

        External callers (GUI, CLI, atexit, tests) come through here and BLOCK on
        ``_stop_lock``, which serialises stop against ``start()``. A worker thread that
        needs to stop the engine from the inside (the watchdog on a deadline, or
        ``_fail_stop`` when a worker dies) must NOT use this - it goes through
        ``_worker_stop``, which never blocks on the lock. See there for why.
        """
        with self._stop_lock:
            self._stop_locked(reason)

    # How long STOP waits for the worker threads, all of them together (see the
    # joins in _stop_locked). The divert is closed before it starts, so this bounds
    # how long a STOP can take, not how long the network is affected.
    JOIN_S = 2.0
    # How long STOP's close waits for the watchdog's read of the driver's counters
    # (see _stop_locked): far above the read's ~0.1 ms, far below anything a user's
    # packets would notice.
    GUARD_S = 0.1

    def _worker_stop(self, reason, say=(), session=None):
        """Stop initiated BY one of the engine's own worker threads.

        It must not BLOCK on ``_stop_lock``. A concurrent external ``stop()`` holds
        that lock AND joins this very thread (within ``JOIN_S``), so blocking here
        would hang STOP for the whole of it - measured at 2.09 s when the user
        pressed STOP at the same instant the duration deadline fired: the watchdog's
        ``stop()`` waited for the lock while the user's ``stop()`` waited to join the
        watchdog. The user's ``stop()`` is already closing the divert, so the
        fail-open guarantee holds without us. So: take the lock only if it is free
        and do the stop ourselves (the uncontended deadline / fault case); if another
        stop already holds it, return AT ONCE so its join of this thread completes and
        this thread dies.

        ``say`` is said either way: by ``_stop_locked`` once the divert is closed, or
        here when bowing out, where the stop holding the lock does the closing.
        ``session`` - the worker's own, as in ``_stop_locked``.
        """
        if session is not None and session is not self._session:
            return                      # a worker of a session that is over: _Session
        if not self._stop_lock.acquire(blocking=False):
            self._say(say)
            return
        try:
            self._stop_locked(reason, say, session)
        finally:
            self._stop_lock.release()

    def _stop_locked(self, reason, say=(), session=None):
        """The stop body. The caller MUST hold ``_stop_lock`` - ``stop()`` blocks to
        take it, ``_worker_stop`` takes it without blocking.

        ``say`` - the lines explaining WHY (a fault, the deadline). They are said
        here, at the very end of the teardown just before "Stop.", and never by the
        caller before the call: the log is the caller's code and can block, and
        MEASURED 2026-09-28 on every stop path, a log said first held the divert
        open for exactly as long as the log blocked. Said even when there is
        nothing left to stop, so a caller that lost the race still reports.

        ``session`` - passed by a WORKER, which may only stop the session it
        belongs to. One that outlived its session (see ``_Session``) is ignored,
        silently: its lines would describe a session that is already over, in the
        log of one that is running. Checked here, under the lock START takes too,
        because a worker can wait for this lock across a whole STOP and START.
        ``None`` - an external stop (the user, atexit, a failed start) - stops
        whatever is running."""
        if session is not None and session is not self._session:
            return
        if not self._running:
            self._say(say)
            return
        self._running = False
        self._session.live = False
        # ...and the watchdog is told, not left to find out: asleep in its tick it
        # used to be most of an ordinary STOP (measured 2026-09-29: median 82 ms,
        # worst 212 ms of STOP, nearly all of it the join below waiting that out).
        self._session.woken.set()
        # Cleared EARLY (it used to be set near the end): once the deadline is gone,
        # a watchdog that is just finishing a slow maintenance op sees nothing to fire
        # and exits its loop instead of calling a second, racing stop.
        self._deadline = None
        self._stop_mono = time.monotonic()
        self._stop_wall = time.time()
        self.stop_reason = reason
        # FIRST, before anything that can block. Closing the divert unblocks a
        # capture thread stuck in recv() AND releases the WinDivert driver
        # (which otherwise keeps its .sys file locked - see driver.py).
        #
        # The order matters because ``_capture_loop`` runs ``while session.live``:
        # the lines above have already ended it, so from this point NOTHING is
        # draining the divert while WinDivert keeps diverting into it. Every step
        # that used to sit in between can block - ``_resolver.stop()`` joins with
        # a 0.25 s timeout and a resolve in flight really does use it (measured:
        # STOP took 252 ms with a scan running, against ~100 ms idle). That was up
        # to a quarter of a second of the user's packets queued into a void, which
        # is the exact failure FAIL-OPEN exists to prevent (convention 20). It is
        # invisible on a synthetic divert, whose recv() blocks, and shows up on the
        # real one, whose recv() returns immediately under traffic.
        #
        # It must NOT move above ``live = False``: recv() would then raise while
        # the session still looked live, so ``_capture_loop`` would take the
        # ``_fail_stop`` path and report a fault for an ordinary stop.
        if self._divert is not None:
            # The session's own handle (it is ``self._divert``), closed after a
            # watchdog read in flight - waiting GUARD_S at most for one.
            self._session.close_after_read(self.GUARD_S)
        self.stop_scenario()
        # Joins: the resolver holds OS handles and must stop touching them when
        # the session does, not "eventually".
        self._resolver.stop()
        # Same reasoning: the socket watcher holds a WinDivert handle. Stop it here,
        # next to the resolver, so the session leaves nothing sniffing.
        self._stop_socketwatch()
        self.log_event("STOP", self.EVENT_BY_REASON.get(reason, "events.stopped"))
        with self._cv:
            self._cv.notify_all()
        # Join the worker threads, so an ordinary STOP returns with them gone. One
        # that outlives the timeout is stuck somewhere, and it can no longer reach
        # the next session: it holds this session's _Session, whose flag is down
        # for good. (Before that, this join was the only thing keeping an old
        # capture thread off the NEW session's divert - and it gives up.) The
        # watchdog can be among them, and it is joined here too - safe only
        # because a watchdog-initiated stop goes through _worker_stop and never
        # blocks on _stop_lock, so joining it cannot deadlock against this stop.
        #
        # ONE deadline for all three (JOIN_S), not a timeout each: two stuck workers
        # made STOP wait 2 s per worker, up to 6 s (external review NOWE-5a-2), and
        # the divert is already closed, so waiting longer restores nothing. The
        # thread doing this stop is left out - it is about to end, not stuck - and
        # whoever outlives the deadline is recorded for the next START to report.
        deadline, me = time.monotonic() + self.JOIN_S, threading.current_thread()
        workers = [t for t in (self._t_cap, self._t_inj, self._t_wd)
                   if t is not None and t.is_alive() and t is not me]
        for t in workers:
            t.join(timeout=max(0.0, deadline - time.monotonic()))
        self._session.stuck += tuple(t for t in workers if t.is_alive())
        self._t_cap = self._t_inj = self._t_wd = None
        self._divert = None
        # After the join, because the injector is what the fine tick is for. Only
        # when this session was actually granted one: these are refcounted per
        # process, so a release we never took would let a later, real request be
        # cancelled by somebody else's stop.
        if self._fine_timers:
            self._fine_timers = False
            winenv.release_fine_timers()
        # Same place, same reason: the workers are what the shorter switch
        # interval is for, so it goes back once they are joined and not before.
        # An unbalanced release here is invisible from inside the program - the
        # process would simply keep a 0.5 ms interval (or somebody else's value)
        # for the rest of its life - which is why the balance has a test.
        if self._fast_switch:
            self._fast_switch = False
            winenv.release_fast_thread_switch()
        with self._cv:
            # PACKETS still queued, not queue entries: a duplicate copy left in the
            # queue means the application got one packet instead of two, and one
            # packet is what it asked for. An original still sitting here is the
            # only entry that means something never arrived. Counting entries made
            # a duplicating session overstate the loss (see _enqueue). The scan is
            # O(queue) but runs once, at STOP, off the capture thread.
            stranded = [entry[4] for entry in self._heap if not entry[3]]
            discarded = len(stranded)
            self._heap.clear()
        # Charge each stranded packet to the row that was expecting it, so a flow
        # does not report "dropped 0" in a session that ended with thousands of its
        # packets still queued. Outside the _cv block and off the capture thread:
        # this runs once, at STOP, on whichever thread called it.
        for key in stranded:
            self._conns_log.charge(key, "dropped")
        if discarded:
            # Packets still queued for delayed injection when the session ended:
            # counted at capture (seen / bytes_*_total) but never delivered. Record
            # them instead of letting them vanish from the seen/delivered/dropped
            # balance - they were dropped BY the shutdown, not lost in transit.
            self._bump("drop_shutdown", discarded)
        self._conns_settled = True      # after the last write to the log: the charges
        _LIVE_ENGINES.discard(self)
        # Only now, with nothing of the session left: see the docstring. Said at the
        # divert close, a held log kept the rest of the teardown waiting behind it -
        # the system-wide timer request, the switch interval, the queued packets and
        # the atexit registration all stayed until the log moved (measured).
        self._say(say)
        self._driver_wait.say_overflow_total()   # said only when there were any
        if self.core.flap_refused:
            # An outage that held packets ran out of room: said once, here, because
            # the counter it lands in ("Link outage") cannot tell these from an
            # outage that was asked to drop.
            self.log(T("log.flap_hold_full", n=self.core.flap_refused, cap=FLAP_HOLD_MAX))
        self.log(T("log.stop"))

    # How long the capture thread waits on _stop_lock before re-checking WHO holds
    # it. Short enough that a racing external STOP is never delayed noticeably,
    # long enough not to spin. See _fault_stop_blocking.
    FAULT_LOCK_POLL_S = 0.05

    def _fail_stop(self, error, blocking=True, lead=(), session=None, rights_missing=False):
        """A worker died: stop the session so the network is never left impaired.

        ``blocking`` picks HOW the stop is taken, and the two callers genuinely differ:

        * The CAPTURE thread calls this on a real recv() fault (blocking=True). It has
          to be able to WAIT: the fault can arrive while ``start()`` still holds
          ``_stop_lock`` (a divert that fails on its very first reads, before start()
          has returned), and that is not a corner case - it is what
          ``test_a_dead_capture_thread_fails_open`` exercises. Bowing out there would
          hand the teardown to the watchdog a tick later for no reason.
        * The WATCHDOG calls this from its liveness check (blocking=False). It must NOT
          block on ``_stop_lock``: an external ``stop()`` holds it while joining the
          watchdog thread, so blocking would hang STOP for the join timeout (F2). It
          goes through ``_worker_stop``, which bows out under contention.

        What changed (F13): the capture path waits for ``start()`` but never for
        another STOP - see ``_fault_stop_blocking``. The docstring here used to claim
        it "cannot deadlock against an external STOP: that path closes the divert
        first, so the capture loop sees _running already False and never reaches
        here". True when the fault IS that stop closing the divert; it does not cover
        a ``recv()`` failing for its own reason in the few instructions between the
        ``_running`` check below and the stop call. The capture thread then waited on
        the lock while the external stop waited to join it, and STOP took the full
        join budget (``JOIN_S``). Never a deadlock - but "cannot" was too strong, and a
        sentence like that is what stops the next session from looking. NOT
        reproduced: found by reading, and the window is a few instructions wide.

        ``lead`` - lines the caller has to say ahead of the fault line (the recv
        error). Handed over instead of said, and the fault line with them: the stop
        says them once the divert is closed (``_stop_locked``).

        ``session`` - the reporting worker's own. A worker whose session is over
        records nothing: its fault would land on the NEXT session, which is how an
        old watchdog marked a healthy session as failed (``_Session``).
        """
        if session is not None and session is not self._session:
            return
        if not self._running:
            self._say(lead)
            return
        # First fault wins. The watchdog's "worker thread died unexpectedly" is a
        # SYMPTOM of the real error - if the capture thread recorded the cause a
        # moment earlier, overwriting it here would throw away the only useful half
        # of the report. Both are still LOGGED: two failures are two events.
        if not self.fault:
            self.fault = str(error)
            self.fault_rights_missing = rights_missing
        say = (*lead, T("log.engine_fault", e=str(error)))
        if blocking:
            self._fault_stop_blocking(say, session)
        else:
            self._worker_stop("fault", say, session)

    def _fault_stop_blocking(self, say=(), session=None):
        """Take ``_stop_lock`` for a capture-thread fault: wait for a start, never
        for another stop.

        The difference is visible without any extra state. ``_stop_locked`` clears
        ``_running`` before anything that can block, so while the lock is held: still
        running means ``start()`` owns it and is about to release it (wait - that is
        the case the blocking path exists for), and no longer running means a stop
        already owns the teardown, is closing the divert, and is joining THIS thread
        within ``JOIN_S``. Waiting on that one buys nothing and costs the user a STOP
        that takes the whole of it. ``say`` and ``session`` as in ``_worker_stop``.
        """
        while not self._stop_lock.acquire(timeout=self.FAULT_LOCK_POLL_S):
            if not self._running:
                self._say(say)
                return
        try:
            self._stop_locked("fault", say, session)
        finally:
            self._stop_lock.release()

    # -- watchdog -------------------------------------------------------------- #
    def _watchdog_loop(self, session):
        """Enforce the deadline, keep the connection log bounded, and make a dead
        worker thread fail *open*. Every stop it asks for names ``session``: a
        watchdog kept past its session by a slow tick must not act on the next one
        (``_Session``)."""
        while session.live:
            session.woken.wait(WATCHDOG_TICK_S)     # a tick, or STOP - whichever first
            if not session.live:
                return
            # bounded memory is this thread's job now, so the capture thread never
            # pays for it (see _trim_conns)
            # Keeping the socket table fresh is maintenance, so it belongs here for
            # the same reason eviction does: the capture thread must not pay for it.
            # _process_for() reads the table without ever rebuilding it, so this
            # tick is what makes the connection log's process column work at all.
            #
            # Its OWN try block, and deliberately after the memory work below would
            # be wrong too - this is cosmetic (process names) while trimming is
            # memory safety. Sharing a failure path meant a socket-table hiccup
            # silently cancelled _trim_conns() and drain_retired() for that tick,
            # so the connection log would grow unbounded because a NAME lookup
            # failed. Different jobs, different failure domains.
            try:
                self._ports.refresh_if_stale()
                # ...and put the NAMES in the cache too, because the capture thread
                # is only allowed to read it, never to fill it. Without this the
                # connection log's process column is empty for every session that
                # has no target set - which is most of them, and which is the exact
                # bug the column was added to fix.
                self._ports.warm_names()
                # Safety net for the socket map: fold the fresh snapshot in, so a
                # missed CLOSE ages out and a connection open before the watcher (or
                # dropped under load) is still picked up. The events are the live
                # signal; this is the belt to their braces.
                #
                # Half of these ticks hand over a snapshot the PREVIOUS tick already
                # applied (measured: 10 of 20, because refresh_if_stale rebuilds every
                # 0.30 s while this loop runs every 0.20 s), so the collection time
                # travels with the data, and both halves skip a collection they have
                # already been through: warm_names by the map, SocketWatcher.reconcile
                # by its time (performance review W-B4). collected() is a reference.
                #
                # Read ONCE into a local, like _live_pid does: stop() clears this
                # attribute from another thread, and reading it twice lets the
                # second read be None. The AttributeError landed in the tick's
                # except and left a crash record for an ORDINARY stop.
                watcher = self._socketwatch
                if watcher is not None and watcher.died:
                    self._retire_socketwatch(watcher, session)
                elif watcher is not None:
                    ports, collected_at = self._ports.collected()
                    watcher.reconcile(ports, collected_at)
            except Exception as _exc:
                crashlog.note(_exc, "engine.ports")
            try:
                self._conns_log.trim()
                # Same principle: freeing a retired 200k flow generation costs
                # ~7-22 ms (measured). The capture thread must not spend that in a
                # tool whose job is to inject a PRECISE amount of latency, so the
                # rotation only hands the dict over and the frees happen here.
                self.core.drain_retired()
            except Exception as _exc:
                crashlog.note(_exc, "engine")
            # The ICE path timeline (ice.IceWatch.tick, at most once a second). Its
            # OWN try, for the reason the port refresh above has one: a fault in a
            # label must not cost the memory work its tick.
            try:
                path = self._conns_log.ice_tick(time.monotonic())
                if path:
                    self.log_event("PATH", path)
            except Exception as _exc:
                crashlog.note(_exc, "engine.ice")
            # What an overloaded driver let past this tool or dropped (eBPFDivert
            # counts both; a no-op where the driver counts neither, see driverwait).
            # This session's own handle, read under the guard STOP closes it under,
            # and only while the session is live.
            self._driver_wait.watch_overflow(
                session.divert, time.monotonic(), session.guard, lambda: session.live)
            if deadline_reached(self._deadline, time.monotonic()):
                # _worker_stop, not stop(): this runs on the watchdog thread, and a
                # user pressing STOP at the same instant holds _stop_lock while joining
                # this very thread. Blocking on the lock here would hang STOP for its
                # whole join budget (measured 2.09 s); the user's stop already closes
                # the divert, so we can just bow out.
                # The line goes WITH the stop, not before it: a console paused by a
                # text selection kept the session going past its --duration.
                self._worker_stop(
                    "duration", (T("log.duration_reached", v=f"{self._duration:g}"),), session)
                return
            for t in (self._t_cap, self._t_inj):
                if t is not None and not t.is_alive():
                    # blocking=False: this is the watchdog thread, and an external
                    # stop() joining it must never wait on a lock we are blocked on (F2).
                    self._fail_stop(RuntimeError(f"worker thread {t.name} died unexpectedly"),
                                    blocking=False, session=session)
                    return
            if self._capture_has_stalled():
                # The other half of fail-open. The check above sees a thread that
                # DIED. This one sees a thread that is perfectly alive and no
                # longer doing anything, which produces the identical outcome for
                # the user and used to produce no reaction at all.
                self._fail_stop(RuntimeError("capture thread stopped making progress"),
                                blocking=False, session=session)
                return
            busy = session.busy                     # read once: the injector writes it
            if busy is not None and time.monotonic() - busy > self.CAPTURE_STALL_S:
                # The same for the INJECTOR (external review P3-9): stuck on one
                # packet - a send() the driver never answers, or a warning held by
                # a console paused mid-selection - it delivers nothing, and at a low
                # packet rate the queue behind it never fills far enough for the
                # overflow path to notice anything.
                self._fail_stop(RuntimeError("inject thread stopped making progress"),
                                blocking=False, session=session)
                return

    # How long a worker may spend on one step before the session is stopped: the
    # capture thread between two `recv()` calls, the inject thread on one packet.
    # See `_capture_has_stalled` for why the number is this size and what it was
    # measured against. The injector's step is smaller still - one send() measured
    # 27-57 us (see `_start_locked`) - so the same ten seconds is further from it.
    CAPTURE_STALL_S = 10.0

    def _capture_has_stalled(self):
        """Is the capture thread alive, out of `recv()`, and no longer moving?

        The docstring at the top of this module says the dangerous state is a
        process still ALIVE with an open divert and no working capture thread, and
        until 2026-09-02 the watchdog only ever asked `is_alive()`. A thread
        spinning in a regular expression, waiting on a deadlocked lock or blocked
        on a driver that stopped answering is alive by that test, so the one state
        the whole fail-open argument exists for was the one it could not see.

        `_cap_waiting` is what makes this answerable at all. A stopped counter on
        its own means either "blocked in recv on a quiet link", which is normal and
        can last the whole session, or "stuck in our own code", which is the
        failure - and they are indistinguishable without knowing WHICH side of
        `recv()` the thread is on. Bumping a counter before `recv()` does not
        separate them either: both look like a counter that stopped.

        Ten seconds, and the size is deliberate rather than tuned, because the cost
        of being wrong is not symmetric: a missed stall is the failure this exists
        to catch, while a false one STOPS a running test on a machine that was
        merely busy. MEASURED 2026-09-02 over healthy 20 s sessions
        (`internal_tools/probe_capture_beat.py`), and run TWICE because a maximum
        is the least repeatable thing a sample has: the median gap between two
        beats came back at 1.075 and 1.061 ms, p99 at 8.679 and 2.573 ms, and the
        WORST gap at 31.912 and 13.315 ms. The larger worst case is the one this
        is set against, so ten seconds is 313 times a healthy session's worst
        observed gap. That measurement is conservative in the right direction too:
        the synthetic divert paces itself to ~900 packets/s while a real session
        runs an order of magnitude faster, so it beats more often, not less.
        """
        if self._cap_beat_at is None or self._cap_waiting:
            return False
        t = self._t_cap
        if t is None or not t.is_alive():
            return False        # already reported by the liveness check above
        return (time.monotonic() - self._cap_beat_at) > self.CAPTURE_STALL_S

    # -- worker threads -------------------------------------------------------- #
    def _capture_loop(self, session):
        rng = self._rng
        wait = self._driver_wait
        # pydivert's own packet class, or None: the one type whose header cache is
        # dropped before the queue (see the comment there). Looked up, never imported
        # - without pydivert loaded no such packet can exist - and only while it is
        # laid out the way that was measured (PYDIVERT_SLOTS).
        real_packet = getattr(sys.modules.get("pydivert"), "Packet", None)
        if not PYDIVERT_SLOTS <= set(getattr(real_packet, "__slots__", ())):
            real_packet = None
        meta = BeanCore.packet_meta     # ports, address, protocol: see its docstring
        divert = session.divert         # this session's handle, never the next one's
        while session.live:
            # Three stores per packet and not one allocation: `True`/`False` are
            # singletons and `now` below is a float this loop already reads. That
            # matters because this is the hot path - see the module's "What this
            # actually sustains" section.
            self._cap_waiting = True
            try:
                packet = divert.recv()
            except Exception as e:
                if session.live:
                    # The divert is still open but nothing drains it any more:
                    # WinDivert would keep queueing (and then dropping) the user's
                    # packets. Fail OPEN - stop the session and release the driver.
                    # The line is handed to the stop, which says it after closing.
                    self._fail_stop(e, lead=(f"{T('log.recv_error')}: {e}",), session=session)
                break
            now = time.monotonic()
            # BEAT FIRST, then clear the flag, and the order is the whole safety of
            # this pair. Written the other way round there is a window one bytecode
            # wide where `_cap_waiting` is already False and `_cap_beat_at` is still
            # the PREVIOUS beat - so a link that was quiet for a minute and then
            # carried one packet would look, to a watchdog tick landing exactly
            # there, like a thread that left recv() a minute ago and never came
            # back. That is the expensive direction: it stops a healthy session.
            # This way the flag only ever turns False after the beat behind it is
            # already current.
            self._cap_beat_at = now
            self._cap_waiting = False
            # Sampled on TIME, not on a packet count. A count-based sample never
            # fires on a quiet link - 24 packets in 12 seconds would never reach
            # a 1-in-256 - and quiet links are exactly where a 2-second driver
            # queue would go unnoticed. The cost on the common path is this float
            # compare (and one attribute load on a local); `now` was already read
            # on the line above.
            if now >= wait.next_at:
                wait.sample(packet, now)
            raw = packet.raw
            size = len(raw)
            (is_out, local_port, remote_port, remote_ip, proto, is_syn, is_tcp,
             is_synack) = meta(packet)

            key = BeanCore._flowkey(local_port, remote_ip, remote_port)
            if key is None and remote_ip is not None:
                # Portless traffic - ICMP, and anything else the IP layer carries
                # without a transport header - has no flow key, and the connection
                # log used to drop it on the floor: 500 ping packets counted in
                # `seen`, bytes counted, ZERO rows, under a tab that says it lists
                # every captured connection. A ping is still a conversation with a
                # host, so it gets a row keyed by peer instead. Both directions
                # land on the same key (remote_ip is dst_addr going out, src_addr
                # coming in), so a ping is one row, not two.
                #
                # Deliberately NOT done inside _flowkey: that key also drives
                # core's flow table (NAT expiry, RST cooldown, flapping), and
                # making ICMP a flow there would change what gets IMPAIRED, not
                # just what gets listed. A tuple of a different shape cannot
                # collide with the 3-tuple flow keys.
                key = (proto, remote_ip)

            dec = self.core.decide(size, is_out, local_port, now, rng,
                                   remote_ip=remote_ip, remote_port=remote_port,
                                   is_syn=is_syn, is_tcp=is_tcp, is_synack=is_synack,
                                   raw=raw)
            # One lock acquisition for all three counters instead of one each.
            # This runs per packet, and scoped_seen - the denominator of the loss
            # figure - is only knowable once decide() has ruled on targeting, so
            # moving the two older bumps behind decide() is what pays for the
            # third. decide() does not raise (Matcher.matches() is documented
            # never to), and if it ever did, the capture thread dies and the
            # session fail-stops; one uncounted packet would be the least of it.
            with self._slock:
                st = self.st
                st["seen"] += 1
                st["bytes_out_total" if is_out else "bytes_in_total"] += size
                if dec.scoped:
                    st["scoped_seen"] += 1
            if dec.drop:
                if dec.emit_rst:
                    # Counted HERE, not in _send_rst: the connection is torn down
                    # (put in cooldown, its traffic dropped) whether or not an RST
                    # can be built and injected for it. rst_sent answers the other
                    # question, and the gap between them is worth seeing.
                    #
                    # By CAUSE, through a map rather than an `if`: this function is
                    # one of the twelve already nested four deep, and that count is
                    # its own ratchet (tests/test_code_shape.py) with no headroom.
                    self._bump(RST_BY_REASON.get(dec.reason, "rst_reset"))
                    self._send_rst(packet)
                self._bump(DROP_BY_REASON.get(dec.reason, "drop_loss"))
                self._conns_log.log(key, remote_ip, remote_port, local_port,
                                    is_out, size, now, proto, dropped=True,
                                    scoped=dec.scoped, packet=packet)
                continue
            # The row is created BEFORE the packet is queued, and that order is
            # load-bearing: with no latency set the injector can deliver a packet
            # while the capture thread is still on this line, and _log_delivered
            # has nowhere to credit it if the row does not exist yet. (It usually
            # loses that race - it has to wake on _cv first - which is exactly the
            # kind of "usually" that becomes a flake later.)
            # And BEFORE the corruption below: the ICE column reads the bytes the
            # application sent, and a STUN message with a flipped bit is no longer
            # one - at --corrupt 100 no flow would ever be labelled. Corruption
            # keeps the size, so the counters are the same either way.
            self._conns_log.log(key, remote_ip, remote_port, local_port, is_out,
                                size, now, proto, scoped=dec.scoped, packet=packet)
            # Whether this packet's BYTES were changed decides whether the
            # injector has to recompute its checksums - see _enqueue. Corruption
            # is the only thing in this tool that edits a captured packet
            # (core.corrupt_packet, via the payload setter); everything else
            # either drops it, delays it or duplicates it unchanged.
            modified = False
            if dec.corrupt and self.core.corrupt_packet(packet, rng):
                self._bump("corrupted")
                modified = True
            # releases[0] is the packet itself; anything after it is a duplicate
            # copy (step 12). Kept as an explicit first call plus a branch rather
            # than a loop over an enumerate: all but the duplicating sessions have
            # exactly one release, and this is the per-packet path.
            rels = dec.releases
            # 🔴 DROP PYDIVERT'S CACHED HEADERS before the packet waits in the queue
            # (performance review 2026-09-26, W-A1/W-A3). Every header the reads above
            # touched is a `functools.cached_property` stored in the packet's
            # `__dict__`, and each header keeps the packet in `_packet`: a reference
            # CYCLE, which reference counting never frees. A packet sitting out a
            # delay outlives the young collections, ages into the OLDEST generation
            # and dies there, so only a FULL collection frees it - and that stops
            # both workers, landing on the very latency this tool promises to keep.
            # MEASURED 2026-10-02 (Win11, elevated, CPython 3.14.7, pydivert 3.1.3,
            # real driver, 8000 UDP datagrams/s, --latency 500, runs alternated in
            # one sitting, internal_tools/probe_latency_precision.py): before,
            # p99.9 120-183 ms LATE, worst 121-186 ms, 9-24% of packets over 20 ms
            # late, and full collections of 48-123 ms freeing 105-205k objects;
            # after, p99.9 16-19 ms, worst 20-25 ms, at most 56 of 60 000 over
            # 20 ms, one collection of 5 ms - the level of the same CLI with the
            # collector switched OFF (p99.9 18 ms, worst 22 ms), so what is left is
            # not the collector. Here and not right after the reads, so a
            # corruption's payload write (which rebuilds the headers) is covered too.
            # Only pydivert's class, and that is the safety of it: pydivert keeps
            # every real field in __slots__ (_raw, _wd_addr, _direction...) and only
            # those caches in __dict__, so send() and the checksum helper lose
            # nothing; the synthetic packet and the test fakes keep their real
            # fields IN __dict__. tests/test_packet_header_cache.py pins both.
            if type(packet) is real_packet:
                packet.__dict__.clear()
            queued = self._enqueue(rels[0], packet, key=key, modified=modified,
                                   scoped=dec.scoped)
            if len(rels) > 1:
                # Counted per copy that the queue ACCEPTED, not per decision to
                # duplicate. The tile says "Packets sent twice", and it used to be
                # bumped whatever happened to the copy: with a full queue the copy
                # was silently discarded and the number rose anyway. Measured with
                # a tiny queue - seen=40, duplicated=40, and ZERO packets sent -
                # a session that put nothing on the wire claiming 40 duplicates.
                # Counted at ENQUEUE, deliberately, which is the same standard
                # `corrupted` is held to: the work was really done, even though a
                # STOP can still strand the copy before it leaves.
                copies = sum(1 for rel in rels[1:]
                             if self._enqueue(rel, packet, copy=True, key=key,
                                              modified=modified, scoped=dec.scoped))
                if copies:
                    self._bump("duplicated", copies)
            if not queued:
                # A packet the QUEUE threw away used to count nowhere in its row:
                # `dropped` was recorded from `dec.drop` alone, one step too early.
                # Measured drop_overflow=5500 against `dropped=0` in the row it
                # happened to. Charged here instead, off the common path - a queue
                # that is not full costs nothing for this.
                self._conns_log.charge(key, "dropped")

    def _send_rst(self, packet):
        """Inject a TCP RST to the local end to reset the connection."""
        fields = BeanCore.build_rst_fields(packet)
        if not fields:
            return
        rst = self._build_rst_packet(packet, fields)
        if rst is None:
            return
        try:
            # ALWAYS recalculated, and explicitly so. Unlike everything on the
            # injector's path this packet was never captured - it was BUILT here,
            # header by header, so nothing has ever computed its checksums and no
            # offload flag applies to it. Sending it as-is would produce a segment
            # the local stack drops on arrival, and the failure would look like
            # "RST does not reset anything" rather than like a checksum bug.
            self._divert.send(rst, recalculate_checksum=True)
            self._bump("rst_sent")
        except Exception as e:
            # 🔴 RATE-LIMITED since the block gained a refuse mode, and the reason is
            # a measurement rather than a worry. The RST feature holds a flow in
            # cooldown for seconds, so a failing injection could only repeat that
            # slowly; a refused connection has no cooldown and Windows retransmits
            # the SYN - MEASURED 2026-09-05: five SYNs, five resets, in two seconds
            # for ONE connect() - so a client that reconnects in a loop turns a busy
            # driver into a log line per packet. The engine already learned this
            # above OVERFLOW_WARN_S: "a per-packet log line becomes the second bug",
            # and the GUI applies every queued line on the UI thread.
            self._warn_rst_failed(e)

    def _build_rst_packet(self, packet, fields):
        """Construct the RST packet to inject; ``None`` if it cannot be built.

        The traffic source owns packet construction. A divert that exposes
        ``make_rst`` (``SyntheticDivert`` in --simulate mode, test fakes) builds an
        RST of its own packet type, so the RST path - and the ``rst_sent`` counter
        - can be exercised without WinDivert. The real WinDivert divert has no such
        hook, so this falls back to ``BeanCore.build_rst_packet`` (pydivert). One
        failure path for both: the reset is skipped and said.
        """
        maker = getattr(self._divert, "make_rst", None) or BeanCore.build_rst_packet
        try:
            return maker(packet, fields)
        except Exception as e:
            if self._running:
                self.log(f"{T('log.rst_inject_failed')} ({e})")
            return None

    # A queue overflow means the TOOL is dropping the user's packets - packets they
    # did not ask to lose. Their measured loss is then not their application's loss,
    # it is ours, and a tester who does not know that will file a bug against the
    # wrong thing. So it has to be loud. But it can happen 150 000 times a second,
    # so it must also be rate-limited, or the log becomes the second bug.
    OVERFLOW_WARN_S = 5.0

    def _warn_overflow(self):
        """Say - once every OVERFLOW_WARN_S - that we are losing packets ourselves."""
        now = time.monotonic()
        if now - self._overflow_warned < self.OVERFLOW_WARN_S:
            return
        first = self._overflow_warned == 0.0
        self._overflow_warned = now
        with self._slock:
            dropped = self.st["drop_overflow"]
        self.log(T("log.queue_overflow", n=dropped, q=self.max_queue))
        if first:
            # in the event log too, so it lands in the repro report: a run whose
            # numbers are wrong must say so in the artefact people read later
            self.log_event("WARN", "events.queue_overflow")

    # A failed injection is the same kind of event as a queue overflow: the TOOL
    # lost a packet the user did not ask to lose. It is rate-limited for the same
    # reason, and the reason is written above OVERFLOW_WARN_S - a per-packet log
    # line "becomes the second bug". This path had no limit at all, and the GUI
    # applies EVERY queued line to the text widget on the UI thread
    # (App._drain_log), so a burst of failures froze the window on top of losing
    # the packets.
    SEND_WARN_S = 5.0

    def _warn_rst_failed(self, exc):
        """Say - once every SEND_WARN_S - that a forged reset would not go out.

        Its own timestamp rather than ``_send_warned``: these are different
        failures with different consequences (a lost packet against a connection
        that hangs instead of being refused), and sharing one clock would let a
        burst of the common one silence the rare one entirely.
        """
        now = time.monotonic()
        if now - self._rst_warned < self.SEND_WARN_S:
            return
        self._rst_warned = now
        self.log(f"{T('log.rst_inject_failed')} ({exc})")

    def _send_failed(self, exc, session):
        """A packet could not be put back: warn - or stop, when none ever will be.

        The backend knows when the system will refuse every packet after this one too
        (Linux: no CAP_NET_RAW). Kept going, such a session held all of its target's
        traffic under "Running" and ended "ok" (MEASURED 2026-11-03), so it stops and
        says why. Blocking, as the capture thread's fault is: the first packet can fail
        while ``start()`` still holds ``_stop_lock``, and a stop that bowed out then
        said "the session was stopped" over a session that went on (measured in the
        test, the second packet stopped it).
        """
        refused = capture_backend.current().send_refused_hint(exc)
        if refused:
            self._fail_stop(exc, lead=(T(refused),), session=session, rights_missing=True)
        else:
            self._warn_send_failed(exc)

    def _warn_send_failed(self, exc):
        """Say - once every SEND_WARN_S - that injection is failing, and how often."""
        now = time.monotonic()
        if now - self._send_warned < self.SEND_WARN_S:
            return
        first = self._send_warned == 0.0
        self._send_warned = now
        with self._slock:
            failed = self.st["drop_send"]
        self.log(T(capture_backend.current().text("send_failed"), n=failed, e=exc))
        if first:
            # into the event log too, so it reaches the repro report: a session
            # whose delivered counts are short must say why in the artefact
            self.log_event("WARN", "events.send_failed")

    def _enqueue(self, release, packet, copy=False, key=None, modified=False,
                 scoped=False):
        """Queue one release of ``packet`` for delayed injection.

        Returns True when the packet was actually QUEUED - not whether an overflow
        was counted, which is a different question and the two part company for a
        duplicate. The caller uses it twice: to record the loss against the flow's
        row when an ORIGINAL was refused, and to count a duplicate only when its
        copy really went into the queue. ``key`` rides along in the queue entry: the
        injector needs it to credit the DELIVERED bytes to the right row, and
        ``stop()`` needs it to charge whatever is still parked here to the rows
        that will never receive it.

        ``modified`` says whether this tool edited the packet's BYTES, and it
        rides along for the injector, which turns it into
        ``send(recalculate_checksum=...)``. An untouched packet goes back exactly
        as it arrived, pseudo-checksum and all - see _inject_loop for the
        measurement and why that is the correct thing to do, not merely the fast
        one. ``stop()`` indexes this tuple POSITIONALLY (entry[3], entry[4]), so a
        new field goes at the END, the one shape that cannot silently move somebody
        else's field.

        ``scoped`` is this packet's verdict from ``decide()`` (``Decision.scoped``),
        the last field: the injector credits the delivered bytes to the session's
        scoped totals by it (see ``_log_delivered``).

        ``copy=True`` marks a DUPLICATE release (pipeline step 12): the same
        packet already has an earlier entry in this queue. Overflow and shutdown
        then count - and warn about - the ORIGINAL only, so both counters stay in
        PACKETS, which is what their tooltips promise ("Packets dropped because
        the queue overflowed"). Charging every release made a session with 100%
        duplication report nearly twice the damage it did: measured seen=1000,
        duplicated=1000 -> drop_overflow=1900, drop_shutdown=100, so the overflow
        tile could read HIGHER than the packet tile beside it.

        A refused copy is not a loss to the application either: it receives one
        packet instead of two, which is one packet. And it must not warn, because
        the warning quotes the counter ("...you did not ask to lose (N so far)") -
        firing it with N unchanged would put a false number in the user's log.

        Known, deliberate edge: if the original is refused and the injector then
        frees a slot so the duplicate fits, the packet IS delivered (up to 20 ms
        late) yet counted once as lost. Closing that would mean tracking
        copy/original pairs through the heap; the window is not worth it.
        """
        with self._cv:
            if len(self._heap) >= self.max_queue:
                queued = False
                # A refused COPY is still not an overflow: see above.
                overflowed = not copy
                if overflowed:
                    self._bump("drop_overflow")
            else:
                queued, overflowed = True, False
                # 🔴 The injector is woken only when this packet becomes the HEAD
                # (performance review 2026-09-26, W-A4). It always waits for the
                # head's own release time and nobody else takes from the heap, so a
                # packet due later - or at the same time: it sorts behind the head
                # on its counter - changes nothing it is waiting for. Waking it for
                # every packet cost a lock hand-off and a thread switch to see
                # "not yet". MEASURED 2026-10-02 on the real driver (elevated,
                # probe_latency_precision.py, runs alternated): CPU per packet
                # 172-180 -> 133-137 us at 8000/s and 500 ms, 182-190 -> 153-161 us
                # at 2000/s and 20 ms; p99 lateness unchanged, the MEDIAN 0.3-0.4 ms
                # later. That median is Windows rounding a timed wait up to the 1 ms
                # tick: a busy link used to be polled by its own arrivals, while a
                # lone packet always waited out the tick - now both wait the same
                # (owner's decision D-9). stop() wakes it with notify_all.
                wake = not self._heap or release < self._heap[0][0]
                heapq.heappush(self._heap,
                               (release, next(self._counter), packet, copy, key,
                                modified, scoped))
                q = len(self._heap)
                # Without _slock, like _log_delivered's counters: this thread is the
                # only writer (both callers are _capture_loop, and reset_stats runs
                # before any worker), readers only copy, and an int store is atomic.
                # The lock cost a hand-off for every packet queued (W-A6).
                st = self.st
                if q > st["peak_queue"]:
                    st["peak_queue"] = q
                if wake:
                    self._cv.notify()
        if overflowed:
            self._warn_overflow()       # outside the lock: it logs, and logging waits
        return queued

    def _note_order(self, arrived, is_out, copy=False):
        """Did this packet leave after one that arrived AFTER it? Then it was overtaken.

        The injector knows both orders: the heap entry carries the number the packet
        was given when it ARRIVED, and the order packets leave this loop is the order
        the stack sees them in. An arrival number lower than the highest already sent
        on this direction means something that arrived later went out first.

        Why the counter exists at all: "10% got +50 ms" is NOT "10% arrived out of
        order". Whether anything overtakes anything depends on the gap between
        packets, which is a property of the TRAFFIC - at two packets a second a 50 ms
        spike reorders nothing. Without this number a run where reordering never
        happened reads exactly like a run the application coped with, which is the
        hole ``loss_bursts`` was added to close for runs of loss.

        🔴 PER DIRECTION, NOT PER FLOW - said here rather than left to be discovered.
        Two interleaved flows can overtake each other without either receiver seeing
        anything out of order, and this counts that. Per flow would mean a dict lookup
        per packet on this thread. The end-to-end answer is the rig
        (``internal_tools/probe_reorder_truth.py``), which numbers its own datagrams
        and counts gaps at the RECEIVER instead of reading this counter.

        Called only after ``send()`` returned, so the number describes what reached
        the stack rather than what the loop intended: a packet the driver refused
        leaves the mark alone and cannot make the packet behind it look overtaken by
        one that never went out.

        It lives outside ``_inject_loop`` because the loop is already four levels deep
        at the call site and the nesting ratchet (``tests/test_code_shape.py``) is
        answered by moving code out, not by raising the number.

        A duplicate COPY is not looked at: it leaves after its original, so the
        packet that arrived next usually goes before it, and every copy read as one
        packet overtaken - 877 of 878 copies with duplication alone and no delay at
        all (external review, P3-7b).
        """
        if copy:
            return
        if arrived < self._last_sent[is_out]:
            self._bump("reordered")
        else:
            self._last_sent[is_out] = arrived

    def _release_lost(self, copy, key, counter):
        """Count a release that left the queue and never reached the wire.

        True when that was a packet lost. A duplicate COPY is not one: the
        application gets the packet once instead of twice, which is the packet -
        the same rule ``_enqueue`` follows for overflow, and for the same reason
        the warning that quotes ``counter`` must not fire for it. Charging every
        release counted twice the packets they were: seen 200, drop_send 400 with
        every send refused at 100% duplication (external review, P3-7a, NOWE-2-4).
        """
        if copy:
            return False
        self._bump(counter)
        self._conns_log.charge(key, "dropped")
        return True

    def _inject_loop(self, session):
        divert = session.divert         # this session's handle, never the next one's
        while session.live:
            with self._cv:
                while session.live and not self._heap:
                    self._cv.wait()
                if not session.live:
                    break
                release, arrived, packet, copy, key, modified, scoped = self._heap[0]
                now = time.monotonic()
                if release > now:
                    self._cv.wait(timeout=min(release - now, 0.5))
                    continue
                heapq.heappop(self._heap)
                # Busy from HERE, not from the wait above: a packet waiting out its
                # delay is the job, and seconds of it are normal. Until the line
                # after the except, so a warning held by the log counts as well.
                session.busy = now
            try:
                if not session.live:
                    # STOP ended the session between the pop above and here, and it
                    # closes the handle first. The packet is already OFF the heap,
                    # so stop()'s stranded sweep will never see it either - without
                    # this it just left the seen/delivered/dropped balance,
                    # silently, which is the one thing keeping these numbers
                    # honest. Found while measuring the
                    # batched injector (built, measured and rejected): the hole
                    # was one packet wide already, and batching would have made it
                    # a whole batch wide.
                    self._release_lost(copy, key, "drop_shutdown")
                else:
                    # Recompute the checksums only when this tool actually edited
                    # the bytes. An untouched packet goes back exactly as it
                    # arrived - and that is the CORRECT thing, not just the cheap
                    # one: WinDivert hands us the packet with its checksum-valid
                    # flags in WINDIVERT_ADDRESS, and outbound traffic routinely
                    # arrives with a PSEUDO checksum for the hardware to finish
                    # (measured on this machine: udp_checksum was 0 on 120 of 120
                    # packets, on loopback and over a real interface alike). We
                    # re-inject the same bytes with the same address, so the flag
                    # rides along and the stack does what it would have done.
                    # Recomputing instead meant an unimpaired session did not
                    # actually pass traffic through byte for byte.
                    # Verified end to end over a real interface, not on loopback:
                    # 24 MiB of TCP through the engine to a sink in a WSL guest,
                    # 25 165 824 B received, SHA-256 match, drop_send 0. A wrong
                    # checksum does not corrupt data quietly - the receiver
                    # discards the segment - so the byte count is the guard.
                    # Worth a median 1.122x end to end (8 of 8 paired windows
                    # inside one session), because the work removed was competing
                    # with the CAPTURE thread, which is what sets the rate.
                    divert.send(packet, recalculate_checksum=modified)
                    size = len(packet.raw)
                    is_out = getattr(packet, "is_outbound", True)
                    # DELIVERED, for the session and per flow. The row already counts what was captured;
                    # this is the other half, and the two differ by exactly the
                    # damage done. Before, the row showed captured bytes under a
                    # heading the session panel used for delivered: measured
                    # bytes_in = 5 122 600 B in a row that received 409 600 B.
                    self._log_delivered(key, size, is_out, scoped)
                    # AFTER the send, deliberately - see _note_order.
                    self._note_order(arrived, bool(is_out), copy)
            except Exception as e:
                # The packet is already off the heap: not delivered, and until this
                # counter existed, not recorded either - it simply left the
                # seen/delivered/dropped balance, which is the one thing keeping
                # these numbers honest. Every other way a packet can die has a
                # counter; this one only had a log line.
                if self._release_lost(copy, key, "drop_send") and session.live:
                    self._send_failed(e, session)
            session.busy = None
