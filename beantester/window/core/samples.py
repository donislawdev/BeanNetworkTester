"""The numbers of the session: a reading every tick, an hour of them for the chart."""
import time
from collections import deque

from ...gui import scope
from ...gui.rates import AVG_MIN_S, SessionPeaks, average_kbps
from .notify import Notifier

HISTORY = 7300                  # readings: an hour of them, the longest chart a person can ask for
# Counters that exist twice: for all traffic, and for the targeted traffic only. The rest has no twin on
# purpose: what this program lost by itself includes traffic nobody targeted, and must not be hidden.
TARGETED = {"seen": "scoped_seen", "bytes_in": "bytes_in_scoped", "bytes_out": "bytes_out_scoped"}
_BYTES = ("bytes_in", "bytes_out")


class Samples:
    def __init__(self, program):
        self.program = program
        self.stats = {}
        self.affected = None            # connections the session has changed so far, None while it only watches
        self.peaks = SessionPeaks()
        self.taken = Notifier()         # ()
        # (seconds, KB/s down, KB/s up), one list for each answer to "only the targeted traffic?"
        self._history = {False: deque(maxlen=HISTORY), True: deque(maxlen=HISTORY)}

    def begin(self):
        """A new session: the numbers of the last one are not its own."""
        for line in self._history.values():
            line.clear()
        self.peaks.reset()
        self.stats, self.affected = {}, None

    def take(self):
        now, stats = time.monotonic(), self._read()
        totals = {view: tuple(stats.get(TARGETED[key] if view else key, 0) for key in _BYTES)
                  for view in self._history}
        # one speed for the large number, the end of the line and the peak: the last second, whatever the
        # time between two readings
        for view, speed in self.peaks.add(now, totals[False], totals[True]).items():
            self._history[view].append((now, *speed))
        self.stats = stats
        self.taken.emit()

    def finish(self):
        """What the session ended with."""
        self.stats = self._read()
        self.taken.emit()

    def _read(self):
        session = self.program.session
        if session.touched:
            self.affected = session.engine.session_info()["connections_affected"]
        return session.engine.stats_snapshot()

    # -- read ---------------------------------------------------------------------------------------- #
    @property
    def targeted(self):
        """Does the person want to see the targeted traffic only?"""
        return bool(self.program.prefs["scope_view_to_target"])

    @property
    def history(self):
        return self._history[self.targeted]

    def count(self, key):
        """One counter, of the traffic the person wants to see. Every number on every page comes
        through here."""
        return self.stats.get(TARGETED.get(key, key) if self.targeted else key, 0)

    def rates(self):
        """(down, up) KB/s now, or None in the first second: there is nothing to tell yet."""
        return self.history[-1][1:] if self.history else None

    def average(self):
        """(down, up) KB/s over the whole session, or None while it is too short for a speed."""
        lasted = self.program.session.engine.session_info()["elapsed"] or 0.0
        return tuple(average_kbps(self.count(key), lasted) for key in _BYTES) if lasted > AVG_MIN_S else None

    def peak(self):
        """(down, up) KB/s in the fastest second, or None. A session of less than a second has none: then it is
        the whole of it. The fastest second is never slower than the average, also when the last packets came
        after the last reading."""
        measured, average = self.peaks.peak(self.targeted), self.average()
        if average is None:
            return measured if any(measured) else None
        return tuple(map(max, measured, average))

    def coverage(self):
        """What the numbers are OF, one of ``gui/scope.STATES``. Every sentence about it asks here."""
        engine = self.program.session.engine
        return scope.coverage(engine.capture_narrowed(), self.targeted, engine.process_target_active()).state
