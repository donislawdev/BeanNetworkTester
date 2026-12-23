"""A session's chores, on a thread of their own.

What a running session needs done now and then and no packet may wait for: keep the socket
table and its names fresh, hold the connection log to its cap, free what the packet path has
retired, tick the ICE timeline, read the driver's overload counters.

They ran on the watchdog. A chore takes as long as the system lets it - one read of a large
socket table is seconds on a loaded machine - and until it came back the watchdog looked at
neither the deadline nor the workers: a session with ``--duration 0.05`` was MEASURED still
impairing the network 1.5 s later (2026-12-23, Windows and Linux). So the watchdog keeps only
what must never be late, and everything that may be late is here.
"""
import threading
import time

from . import crashlog

UPKEEP_TICK_S = 0.2


class Upkeep:
    """One engine's chores. The parts are the engine's own and are never replaced; what
    belongs to one session comes with ``run``."""

    def __init__(self, owners, conns_log, core, driver_wait):
        self._owners, self._conns_log = owners, conns_log
        self._core, self._driver_wait = core, driver_wait
        self.thread = None          # this session's, for STOP to join

    def start(self, session, retire, log_event):
        """Begin ``session``'s chores on a thread of their own."""
        self.thread = threading.Thread(target=self.run, daemon=True,
                                       args=(session, retire, log_event))
        self.thread.start()

    def run(self, session, retire, log_event):
        """The thread's body: every chore, every tick, for as long as ``session`` is live.

        ``retire(watcher, session)`` takes a live socket map out of the session when its
        reader has died; ``log_event`` is the session's event log.

        Asked again before EACH chore, not once a tick: a slow one can outlast its session,
        and what follows it would then work on the session after.
        """
        # The socket table last: it is the one that can take seconds, and a short session
        # would otherwise be over before the others had their first turn.
        chores = (("engine", self._bound_memory),
                  ("engine.ice", lambda: self._note_path(log_event)),
                  ("engine.overflow", lambda: self._watch_driver(session)),
                  ("engine.ports", lambda: self._keep_owners_fresh(session, retire)))
        while session.live:
            session.woken.wait(UPKEEP_TICK_S)       # a tick, or STOP - whichever first
            for name, chore in chores:
                if not session.live:
                    return
                # Each fails alone. They are different jobs - a process name is cosmetic,
                # trimming the log is memory safety - and sharing one failure once let a
                # socket-table hiccup cancel the trim for that tick.
                with crashlog.quiet(name):
                    chore()

    def _keep_owners_fresh(self, session, retire):
        """The socket table, whose names and owners the rows show."""
        died = self._owners.keep_fresh()
        if died is not None:
            retire(died, session)

    def _bound_memory(self):
        """Hold the connection log to its cap, and free what the packet path retired.

        Freeing a retired 200k flow generation costs ~7-22 ms (measured). The capture
        thread must not spend that in a tool whose job is to inject a PRECISE amount of
        latency, so the rotation only hands the dict over and the frees happen here.
        """
        self._conns_log.trim()
        self._core.drain_retired()

    def _note_path(self, log_event):
        """The ICE path timeline (``ice.IceWatch.tick``, at most once a second)."""
        path = self._conns_log.ice_tick(time.monotonic())
        if path:
            log_event("PATH", path)

    def _watch_driver(self, session):
        """What an overloaded driver let past this tool or dropped (eBPFDivert counts both;
        a no-op where the driver counts neither, see ``driverwait``). This session's own
        handle, read under the guard STOP closes it under, and only while it is live."""
        self._driver_wait.watch_overflow(
            session.divert, time.monotonic(), session.guard, lambda: session.live)
