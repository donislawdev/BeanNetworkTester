"""The packets this tool lost itself, and how it says so.

A packet that did not fit in the queue, or that the system would not take back, is one the
user did not ask to lose. Their measured loss is then not their application's loss, it is
ours, and a tester who does not know that will file a bug against the wrong thing. So it has
to be loud. But it can happen thousands of times a second, and the window applies every log
line on the UI thread, so a line per packet would become the second bug: each kind speaks
once every ``WARN_S``.

One clock per kind, never a shared one: these are different failures with different
consequences (a lost packet against a connection that hangs instead of being refused), and
a burst of the common one must not silence the rare one.
"""
import time

from . import capture_backend
from .i18n import T

WARN_S = 5.0            # as in driverwait.py: the wait in the driver's own queue


class OwnLoss:
    """One per engine, reset with its counters.

    ``stats`` is the engine's live dict, handed over whole so a count is read only when a
    line is really written. Without the engine's lock: one int, and the line may be a packet
    behind.
    """

    def __init__(self, log, log_event):
        self._log, self._log_event = log, log_event
        self._said = {}         # kind -> when it last spoke

    def reset(self):
        """A new session starts with every kind free to speak."""
        self._said = {}

    def _first(self, kind):
        """True for the first line of this kind in the session, False for a later one,
        None when it is too soon to speak again."""
        now, last = time.monotonic(), self._said.get(kind)
        if last is not None and now - last < WARN_S:
            return None
        self._said[kind] = now
        return last is None

    def overflow(self, stats, waiting, held):
        """The queue was full - ``waiting`` packets, ``held`` bytes - so a packet was dropped."""
        first = self._first("overflow")
        if first is None:
            return
        self._log(T("log.queue_overflow", n=stats["drop_overflow"], q=waiting, mb=round(held / 1048576)))
        if first:
            # in the event log too, so it lands in the repro report: a run whose
            # numbers are wrong must say so in the artefact people read later
            self._log_event("WARN", "events.queue_overflow")

    def send_failed(self, stats, exc):
        """The system would not take a packet back."""
        first = self._first("send")
        if first is None:
            return
        self._log(T(capture_backend.current().text("send_failed"), n=stats["drop_send"], e=exc))
        if first:
            # into the event log too, so it reaches the repro report: a session
            # whose delivered counts are short must say why in the artefact
            self._log_event("WARN", "events.send_failed")

    def reset_failed(self, exc):
        """A forged reset would not go out, so a refused connection hangs instead."""
        if self._first("reset") is not None:
            self._log(f"{T('log.rst_inject_failed')} ({exc})")
