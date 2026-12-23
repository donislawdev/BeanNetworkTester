"""The targeted port set is resolved on its own thread, never on the packet path.

The invariant this file exists for: ``ProcessTargeting.__contains__`` runs inside
``BeanCore.decide()``, on the capture thread, holding the core lock, at up to
150 000 calls a second. It may look things up. It may not go and ASK the operating
system, which is what it used to do - four iphlpapi calls, an O(n) dict copy and a
``psutil.Process()`` per PID, at a steady ~20 Hz whenever a target was set (every
packet from every non-targeted application is a miss, and a miss triggered the
rebuild).

A stalled capture thread is the failure the whole fail-open design exists to
prevent: WinDivert keeps diverting into a queue nobody drains, so the user loses
connectivity while the UI still says "running".
"""
import threading
import time

import pytest

import bean_network_tester as bnt
from beantester import crashlog
from beantester.engine import BeanEngine
from beantester.synthetic import SyntheticDivert
from beantester.target_resolver import TargetResolver
from beantester.targeting import ProcessTargeting
from fakes import check


class _CountingTable:
    """A socket table that records every time somebody makes it look."""

    def __init__(self, ports=None, info=None):
        self.ports = dict(ports or {})
        self._info = dict(info or {})
        self.refreshes = 0
        self.threads = set()

    def refresh(self, now=None, force=False):
        self.refreshes += 1
        self.threads.add(threading.current_thread().name)
        return True

    def snapshot(self):
        return dict(self.ports)

    def name_of(self, pid, cheap=False):
        return self._info.get(pid, ("", None))[0]

    def ancestors(self, pid, depth=8):
        return []

    def warm_names(self):
        """The watchdog calls this every tick; a double without it degrades the
        engine silently (the exception is swallowed into crashlog)."""
        return None

    # the engine's side of the PortTable surface (see portowner.py)
    def refresh_if_stale(self, now=None, miss=False):
        return self.refresh(now=now, force=True)

    def process_for_port(self, port, now=None, allow_refresh=True):
        if allow_refresh:
            self.refresh_if_stale(now, miss=True)
        pid = self.ports.get(port)
        return self.name_of(pid) if pid else ""

    def pid_for(self, port):
        return self.ports.get(port)


def _targeting(expr="chrome", table=None):
    table = table if table is not None else _CountingTable(
        ports={5001: 200}, info={200: ("chrome.exe", 1)})
    return ProcessTargeting(bnt.parse_target(expr), table=table), table


PATIENCE_S = 30
# For a resolver that has to be woken: its routine tick comes long after any wait here
# gave up, so what a test saw happen was the wake-up.
FAR_S = 4 * PATIENCE_S


def _wait(predicate, timeout=PATIENCE_S):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return True
        time.sleep(0.005)
    return False


# -- the resolver itself ------------------------------------------------------ #
def test_a_miss_wakes_the_resolver_and_the_new_port_is_picked_up():
    """The wake-up, not the timer, is what closes the race on a new connection."""
    targeting, table = _targeting()
    targeting.refresh()

    # A long interval on purpose: if the port appears, it is because the MISS woke
    # the resolver, not because a routine tick happened to come round.
    resolver = TargetResolver(interval=FAR_S)
    resolver.retarget(targeting)
    resolver.start()
    try:
        check("the resolver did its first pass", _wait(lambda: resolver.rebuilds >= 1))
        settled = resolver.rebuilds

        table.ports[5002] = 200                 # the app opens a socket right now
        check("the packet path says 'not mine' for now", 5002 not in targeting)
        check("the miss woke the resolver",
              _wait(lambda: resolver.rebuilds > settled))
        check("and the new port is now targeted", _wait(lambda: 5002 in targeting))
    finally:
        resolver.stop()


def test_stop_joins_the_thread_because_it_holds_os_handles():
    targeting, _ = _targeting()
    resolver = TargetResolver(interval=0.02)
    resolver.retarget(targeting)
    resolver.start()
    check("the resolver is running", _wait(resolver.is_running))

    resolver.stop()
    check("stop() joined, it did not merely signal", not resolver.is_running())


@pytest.mark.clock
def test_stop_never_waits_for_a_scan_in_flight():
    """STOP is the control this tool may never make slow.

    A resolve is not always cheap. Measured on a normal desktop: **1.7 seconds**
    the first time (25 PIDs own sockets but the process-info cache holds 346 - the
    expensive part is one full ``psutil.process_iter()``), against 1.4 ms once
    warm. An earlier version of this joined with a 2 s timeout, so pressing STOP
    while that scan was in flight blocked for 1.6 s - on the button the user
    reaches for precisely because they have just broken their own network.

    Not joining that is safe: ``stop()`` has already cleared the target and let go
    of the thread, so a straggler finishes at most one more scan into an object
    nobody reads any more, then exits - even when the resolver is started again
    meanwhile (``test_a_thread_that_outlived_its_stop_is_not_revived_by_the_next_start``).
    It is a daemon either way.
    """
    class _SlowTable:
        def __init__(self, delay):
            self.delay = delay
            self.inside = threading.Event()

        def refresh(self, now=None, force=False):
            self.inside.set()
            time.sleep(self.delay)
            return True

        def snapshot(self):
            return {}

        def name_of(self, pid):
            return ""

        def ancestors(self, pid, depth=8):
            return []

    slow = _SlowTable(3.0)               # far longer than any sane join timeout
    targeting = ProcessTargeting(bnt.parse_target("app"), table=slow)
    resolver = TargetResolver(interval=0.02, min_interval=0.0)
    resolver.retarget(targeting)
    resolver.start()
    try:
        check("the resolver is inside a scan", slow.inside.wait(timeout=30))

        t0 = time.monotonic()
        resolver.stop()
        elapsed_ms = (time.monotonic() - t0) * 1000
        check("stop() did not wait for the scan", elapsed_ms < 900,
              f"({elapsed_ms:.0f} ms)")
    finally:
        resolver.stop()
        time.sleep(3.1)                  # let the straggler retire before we leave


class _HeldTable:
    """A socket table whose FIRST scan waits for ``release`` - a cold resolve."""

    def __init__(self):
        self.inside, self.release = threading.Event(), threading.Event()

    def refresh(self, now=None, force=False):
        if not self.inside.is_set():
            self.inside.set()
            self.release.wait(120)
        return True

    def snapshot(self):
        return {}

    def name_of(self, pid, cheap=False):
        return ""

    def ancestors(self, pid, depth=8):
        return []


def _resolver_threads():
    return [t for t in threading.enumerate() if t.name == "bean-target-resolver"]


def test_a_thread_that_outlived_its_stop_is_not_revived_by_the_next_start():
    """External review P2-12, the resolver half, reproduced before the fix.

    The stop signal was one shared Event and ``start()`` cleared it, so a thread
    still inside a scan when ``stop()`` gave up on it never saw the signal: after a
    quick STOP and START, two threads scanned the socket table for the whole of the
    next session. The flaky ``test_repeated_start_stop_cycles_do_not_stack_resolver_threads``
    below was this, caught under load.
    """
    table = _HeldTable()
    targeting = ProcessTargeting(bnt.parse_target("app"), table=table)
    resolver = TargetResolver(interval=0.02, min_interval=0.0)
    before = set(_resolver_threads())
    resolver.retarget(targeting)
    resolver.start()
    try:
        check("the resolver is inside a scan", table.inside.wait(30))
        straggler = resolver._thread
        resolver.stop()
        check("stop() did not wait for it", straggler.is_alive())

        resolver.retarget(targeting)
        resolver.start()                # the next session, at once
        table.release.set()
        straggler.join(30)
        check("P2-12: the old thread ended after its scan", not straggler.is_alive())
        alive = set(_resolver_threads()) - before
        check("P2-12: one resolver thread in the new session", len(alive) == 1,
              f"({len(alive)})")
    finally:
        table.release.set()
        resolver.stop()


def test_stop_does_join_an_idle_resolver():
    """The other half: the common case must still be clean, not merely fast."""
    targeting, _ = _targeting()
    resolver = TargetResolver(interval=FAR_S)
    resolver.retarget(targeting)
    resolver.start()
    check("the resolver settled", _wait(lambda: resolver.rebuilds >= 1))

    resolver.stop()
    check("an idle resolver is joined, not abandoned", not resolver.is_running())


def test_retargeting_swaps_a_reference_instead_of_churning_threads():
    """Applying settings repeatedly must not start and stop a thread each time."""
    first, _ = _targeting("chrome")
    second, _ = _targeting("firefox")
    resolver = TargetResolver(interval=0.02)
    resolver.start()
    try:
        thread = resolver._thread
        for _ in range(20):
            resolver.retarget(first)
            resolver.retarget(second)
            resolver.retarget(None)
        check("forty retargets, still the same thread", resolver._thread is thread)
        check("and it is still alive", resolver.is_running())
    finally:
        resolver.stop()


def test_the_same_target_again_neither_wakes_nor_needs_a_rebuild():
    """Performance review W-B8: every settings apply while a scenario plays hands the
    resolver the targeting it already has. Waking it then bought a rebuild for
    nothing, and the caller's own synchronous rebuild was just as redundant - which
    is what ``keeps_fresh`` answers. Not started, or stopped, nothing keeps it fresh."""
    targeting, _ = _targeting("chrome")
    other, _ = _targeting("firefox")
    resolver = TargetResolver(interval=FAR_S)
    # The doorbell is read with NO worker running: a live one clears it, so it could
    # both hide a correct ring and swallow a wrong one (review of #250).
    resolver.retarget(targeting)
    resolver._wake.clear()
    resolver.retarget(targeting)
    check("the same targeting again does not wake it", not resolver._wake.is_set())
    resolver.retarget(other)
    check("a different one does", resolver._wake.is_set())
    resolver.retarget(targeting)
    check("before start nothing keeps it fresh", not resolver.keeps_fresh(targeting))
    resolver.start()
    try:
        check("the first pass ran", _wait(lambda: resolver.rebuilds >= 1))
        check("a live resolver keeps its own target fresh", resolver.keeps_fresh(targeting))
        check("...and only that one", not resolver.keeps_fresh(other))
    finally:
        resolver.stop()
    check("after stop nothing keeps it fresh", not resolver.keeps_fresh(targeting))


def test_an_orphaned_targeting_stops_waking_the_resolver():
    """A target that has been replaced must not keep poking the thread awake."""
    old, _ = _targeting("chrome")
    new, _ = _targeting("firefox")
    resolver = TargetResolver(interval=FAR_S)
    resolver.retarget(old)
    resolver.retarget(new)

    check("the replaced targeting was detached", old._on_miss is None)
    check("the current one is attached", new._on_miss is not None)


def test_a_failing_adoption_does_not_kill_the_resolver():
    """Adoption asks the OS for a process name, so it can fail like any other
    socket-table call - and this thread must survive it.

    A resolver that has quietly died leaves the port set frozen for the rest of the
    session, which looks exactly like a session that is impairing and is not. The
    rebuild below has had this guard since it existed; the adoption path arrived
    outside it (2026-08-04) and is only one exception away from the same silence.
    """
    targeting, _ = _targeting()

    calls = []

    def boom():
        calls.append(1)
        raise RuntimeError("the socket table hiccupped")

    targeting.adopt_new_pids = boom
    resolver = TargetResolver(interval=0.02, min_interval=0.01)
    resolver.retarget(targeting)
    resolver.start()
    try:
        check("the resolver kept running past the failure",
              _wait(lambda: len(calls) >= 3), f"({len(calls)} calls)")
        check("and it is still alive", resolver.is_running())
    finally:
        resolver.stop()


def test_a_failing_refresh_does_not_kill_the_resolver():
    """A socket table that hiccups leaves the port set stale, not the session dead."""
    class _Broken:
        def refresh(self, *a, **k):
            raise RuntimeError("socket table exploded")

        def snapshot(self):
            return {}

        def name_of(self, pid):
            return ""

        def ancestors(self, pid, depth=8):
            return []

    targeting = ProcessTargeting(bnt.parse_target("chrome"), table=_Broken())
    resolver = TargetResolver(interval=0.02)
    resolver.retarget(targeting)
    resolver.start()
    try:
        time.sleep(0.15)
        check("the resolver survived a broken table", resolver.is_running())
    finally:
        resolver.stop()


def test_a_second_kind_of_resolver_failure_is_recorded_too():
    """``crashlog.once`` keys on the SUBSYSTEM NAME, not on the fault.

    So the first thing that went wrong in the resolver used to silence every later
    one - including a completely different fault, which is the one worth reading.
    A resolver whose table hiccupped once at startup and then began failing for a
    real reason reported the hiccup and nothing else, for the life of the session.

    The cost argument that puts ``once`` in the packet path does not reach here:
    this line runs only when something has ALREADY failed, at most once per
    ``min_interval``. Repeats stay cheap on disk because ``record`` de-duplicates
    them by fingerprint - which is a different key from the subsystem, and that is
    the whole point.
    """
    class _BrokenTwice:
        """First pass fails one way, every pass after it fails another."""

        def __init__(self):
            self.calls = 0

        def refresh(self, *a, **k):
            self.calls += 1
            if self.calls == 1:
                raise RuntimeError("socket table exploded")
            raise OSError("the handle is gone")

        def snapshot(self):
            return {}

        def name_of(self, pid):
            return ""

        def ancestors(self, pid, depth=8):
            return []

    def kinds():
        return {r["type"] for r in crashlog.recent(200)
                if r.get("subsystem") == "targeting.resolver"}

    table = _BrokenTwice()
    targeting = ProcessTargeting(bnt.parse_target("chrome"), table=table)
    resolver = TargetResolver(interval=0.02, min_interval=0.01)
    resolver.retarget(targeting)
    resolver.start()
    try:
        check("the resolver kept going past the first failure",
              _wait(lambda: table.calls >= 3), f"({table.calls} passes)")
        # The SECOND kind is the assertion. The first may already be in the table
        # from another test in this file, and with `once` that is exactly the
        # silence being tested - the subsystem is burned by whoever failed first.
        check("a different fault in the same subsystem is recorded, not swallowed",
              _wait(lambda: "OSError" in kinds()), f"({sorted(kinds())})")
    finally:
        resolver.stop()


@pytest.mark.clock
def test_constant_misses_cannot_turn_into_a_continuous_scan():
    """The floor, and why it is not optional.

    Targeting narrows traffic to ONE application, so every packet from every other
    application is a miss - misses arrive continuously, not occasionally. If a miss
    simply woke the resolver, the wake would be re-armed as fast as it was consumed
    and the socket table would be scanned without pause. Measured while this guard
    was missing: 63 rebuilds a second against a 0.3 s routine tick, bounded only by
    the GIL.
    """
    targeting, _ = _targeting()
    targeting.refresh()

    # routine tick far away, so anything that happens is miss-driven
    resolver = TargetResolver(interval=FAR_S, min_interval=0.05)
    resolver.retarget(targeting)
    resolver.start()
    try:
        check("the resolver settled", _wait(lambda: resolver.rebuilds >= 1))
        base = resolver.rebuilds

        stop = threading.Event()

        def storm():                      # unrelated traffic: a miss every time
            while not stop.is_set():
                _ = 9999 in targeting           # the lookup itself is the point

        noise = threading.Thread(target=storm, daemon=True)
        noise.start()
        time.sleep(0.6)
        stop.set()
        noise.join(timeout=2)

        did = resolver.rebuilds - base
        # 0.6 s at a 0.05 s floor allows about 12; anything approaching "continuous"
        # is in the dozens-to-hundreds. The margin is deliberately generous - this
        # asserts the ORDER of magnitude, not a stopwatch.
        check("the rebuild rate stayed bounded by the floor", did <= 25,
              f"({did} rebuilds in 0.6 s of constant misses)")
    finally:
        resolver.stop()


# -- dynamic process trees ----------------------------------------------------- #
class _TreeTable:
    """A socket table whose process TREE can grow while the test runs."""

    def __init__(self):
        self.ports = {5001: 100}                    # the parent's own socket
        self.info = {100: ("myapp.exe", 1)}         # pid -> (name, ppid)
        self.refreshes = 0

    def refresh(self, now=None, force=False):
        self.refreshes += 1
        return True

    def snapshot(self):
        return dict(self.ports)

    def name_of(self, pid):
        return self.info.get(pid, ("", None))[0]

    def ancestors(self, pid, depth=8):
        chain, current = [], self.info.get(pid, ("", None))[1]
        while current and len(chain) < depth:
            name, parent = self.info.get(current, ("", None))
            chain.append((current, name))
            current = parent
        return chain


def test_a_child_spawned_mid_session_starts_being_impaired():
    """The targeted app spawns workers while the session runs - that is the norm.

    A browser opens a network-service child; a game launcher spawns a downloader; a
    test harness forks per case. Their sockets belong to the target as much as the
    parent's, and they appear at a moment nobody can schedule for.
    """
    table = _TreeTable()
    targeting = ProcessTargeting(bnt.parse_target("myapp"), table=table)
    targeting.refresh()
    check("only the parent's socket is targeted at first",
          targeting.ports() == {5001}, f"({targeting.ports()})")

    resolver = TargetResolver(interval=FAR_S, min_interval=0.02)
    resolver.retarget(targeting)
    resolver.start()
    try:
        check("the resolver settled", _wait(lambda: resolver.rebuilds >= 1))

        # the app spawns a worker, which opens its own socket
        table.info[200] = ("myapp-helper.exe", 100)
        table.ports[7001] = 200
        check("the child's FIRST packet slips through (the documented race)",
              7001 not in targeting)
        check("but the child is targeted moments later", _wait(lambda: 7001 in targeting))

        # ...and a grandchild, two levels down
        table.info[300] = ("renderer.exe", 200)
        table.ports[7002] = 300
        _ = 9999 in targeting                        # any packet re-arms the miss
        check("a grandchild is targeted too", _wait(lambda: 7002 in targeting))

        check("the whole tree is in scope", targeting.ports() == {5001, 7001, 7002},
              f"({targeting.ports()})")
    finally:
        resolver.stop()


def test_an_excluded_child_is_not_pulled_back_in_by_its_parent():
    """`myapp, !myapp-helper` must keep excluding the helper as it respawns."""
    table = _TreeTable()
    targeting = ProcessTargeting(bnt.parse_target("myapp, !myapp-helper"), table=table)
    resolver = TargetResolver(interval=FAR_S, min_interval=0.02)
    resolver.retarget(targeting)
    resolver.start()
    try:
        check("the resolver settled", _wait(lambda: resolver.rebuilds >= 1))
        table.info[200] = ("myapp-helper.exe", 100)
        table.ports[7001] = 200
        _ = 9999 in targeting                        # re-arms the miss
        check("a rebuild happened", _wait(lambda: resolver.rebuilds >= 2))
        time.sleep(0.05)
        check("the excluded child stays out despite its matching parent",
              7001 not in targeting, f"({targeting.ports()})")
        check("the parent itself is still targeted", 5001 in targeting)
    finally:
        resolver.stop()


# -- wired into the engine ----------------------------------------------------- #
def test_the_capture_thread_never_touches_the_socket_table():
    """The whole point, asserted end to end.

    Runs a real session over synthetic traffic with targeting active, then checks
    WHICH threads made the socket table look. The capture thread must not be
    among them.

    The table is injected into BOTH the targeting AND the engine on purpose. An
    earlier version of this test gave the counting table only to the targeting and
    left the engine on ``portmap.default_table()`` - so it watched an object the
    capture thread never used, passed, and missed the fact that ``_log_conn`` ->
    ``process_for`` -> ``process_for_port`` was still rebuilding the real table
    about sixteen times a second on that very thread. A live run caught what the
    test could not; the test now watches what the engine actually uses.
    """
    table = _CountingTable(ports={5001: 200}, info={200: ("chrome.exe", 1)})
    targeting = ProcessTargeting(bnt.parse_target("chrome"), table=table)

    engine = BeanEngine()
    engine._owners.table = table                       # the table the capture thread reads
    engine.set_target(True, targeting)
    engine.start("true", divert=SyntheticDivert(seed=7))
    try:
        check("traffic flowed", _wait(lambda: engine.stats_snapshot()["seen"] > 200))
        check("the resolver was doing the looking", table.refreshes > 0)
    finally:
        engine.stop()

    capture_threads = {name for name in table.threads if "capture" in name.lower()}
    check("no socket-table access from a capture thread",
          not capture_threads, f"({sorted(table.threads)})")
    check("the resolver thread stopped with the engine",
          not engine.resolver().is_running())


def test_a_target_applied_mid_session_still_gets_a_live_port_set():
    """Start broad, then narrow it down - and the port set must not freeze.

    A regression this rewrite introduced and very nearly shipped: the resolver was
    started only when a target already existed at ``start()``. Press START, watch
    for a while, then type a process name - a completely ordinary workflow - and
    nobody was left keeping the port set fresh. It froze at whatever the first
    resolve produced, so sockets the target opened afterwards were never picked up.
    That is exactly the failure live targeting was built to prevent.

    The resolver's life is the SESSION's now, target or no target; with nothing to
    resolve it blocks on its event and costs nothing.
    """
    table = _CountingTable(ports={5001: 200}, info={200: ("chrome.exe", 1),
                                                    201: ("chrome.exe", 1)})
    engine = BeanEngine()
    engine._owners.table = table

    engine.start("true", divert=SyntheticDivert(seed=13))       # no target yet
    try:
        check("the resolver runs even with nothing to resolve",
              engine.resolver().is_running())

        # the user narrows it down while the session is running
        targeting = ProcessTargeting(bnt.parse_target("chrome"), table=table)
        engine.set_target(True, targeting)
        targeting.refresh()                    # what apply_targeting(announce) does
        check("the resolver is still up", engine.resolver().is_running())

        # ...and the app opens a new socket, which is the whole point of a LIVE set
        table.ports[6001] = 201
        check("the new socket misses at first", 6001 not in targeting)
        check("but the resolver picks it up", _wait(lambda: 6001 in targeting))
    finally:
        engine.stop()
    check("and it stops with the session", not engine.resolver().is_running())


def test_stopping_the_engine_leaves_no_resolver_thread_behind():
    before = {t.name for t in threading.enumerate()}
    targeting, _ = _targeting()

    engine = BeanEngine()
    engine.set_target(True, targeting)
    engine.start("true", divert=SyntheticDivert(seed=3))
    time.sleep(0.05)
    engine.stop()
    time.sleep(0.2)

    leaked = {t.name for t in threading.enumerate()} - before
    check("no thread outlives the session", not leaked, f"({leaked})")


def test_repeated_start_stop_cycles_do_not_stack_resolver_threads():
    """The regression this rewrite also removes.

    The GUI used to spawn a refresher thread on every start and never join it, so a
    STOP followed by a START inside its 2 s sleep left the OLD thread looping as
    well - one extra permanent scanner per fast restart cycle.

    Waits for the threads to END rather than giving them a fixed 0.2 s: a thread
    that missed a join under load is allowed to finish its pass, and what this
    guards is that it then ends. It was flaky with the fixed grace, and the red
    runs were a resolver thread revived by the next start - external review
    P2-12, now pinned exactly by
    ``test_a_thread_that_outlived_its_stop_is_not_revived_by_the_next_start``.
    Threads are compared as objects, not by name: the resolver's name is the same
    for every thread, so another test's leftover could hide a leak here.
    """
    before = set(threading.enumerate())
    targeting, _ = _targeting()
    engine = BeanEngine()
    engine.set_target(True, targeting)

    for cycle in range(5):
        engine.start("true", divert=SyntheticDivert(seed=cycle))
        time.sleep(0.02)
        engine.stop()

    def leaked():
        return [t.name for t in set(threading.enumerate()) - before]

    check("five start/stop cycles leave no thread behind",
          _wait(lambda: not leaked()), f"({leaked()})")


def test_start_binds_the_targeting_under_the_lock_that_protects_it():
    """``_targeting`` is shared with every thread that can install a target, so the
    start path must not read it bare and then act on that reference three times.

    A mechanical guard rather than an attempt to reproduce the race: the window is
    narrow (the CLI applies before start, so only a GUI "Apply" landing inside start
    could hit it) and a timing test for it would be flaky and prove nothing either
    way. What this pins down is that the access is CONSISTENT with every other one -
    if a concurrent set_target() ever does land in the middle, the resolver cannot end
    up pointed at an orphan while the core tests against its replacement.

    This does NOT claim the race was real; it was not reproduced. It claims the field
    is no longer touched without its lock.
    """
    targeting, _ = _targeting()
    engine = BeanEngine()
    engine.set_target(True, targeting)

    real_lock = engine._target_lock
    taken = []

    class _Watched:
        """Passes straight through to the real lock, recording every acquisition."""

        def __enter__(self):
            taken.append(True)
            return real_lock.__enter__()

        def __exit__(self, *exc):
            return real_lock.__exit__(*exc)

    engine._target_lock = _Watched()
    try:
        engine.start("true", divert=SyntheticDivert(seed=7))
        engine.stop()
    finally:
        engine._target_lock = real_lock

    check("start() took the targeting lock before binding the target", taken,
          f"({taken})")
