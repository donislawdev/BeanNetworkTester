"""One tool's work off the window's thread, and what it came to - no toolkit.

Both windows ask through this: a tool's work is run on a worker, any failure becomes an ``Outcome``
that can be said to a person, and the last answer outlives the widgets that show it.
"""
import time
from typing import NamedTuple

from .. import crashlog
from ..i18n import T
from ..nettools import Refused
from .model_worker import AsyncModel


def duration_text(seconds):
    """"about 40 s", "about 55 min", "about 1 h 42 min" - in the window's words."""
    seconds = max(1, round(seconds))
    if seconds < 90:
        return T("tools.common.time.s", s=seconds)
    minutes = round(seconds / 60)
    if minutes < 90:
        return T("tools.common.time.min", min=minutes)
    return T("tools.common.time.h", h=minutes // 60, min=minutes % 60)


class Outcome(NamedTuple):
    """What one run of a tool's work came to - an answer, or why there is none."""
    kind: str           # what was asked ("check", "clean"...): one worker per panel
    value: object       # the answer; None when the work failed
    error: str          # "" on success, else the exception - program text
    elapsed_ms: int
    finished: float     # time.time() at the end: a result says how old it is
    # An i18n key for a failure the tool KNOWS and can put in words - the exception
    # carries it as `user_key` (e.g. nettools.sockets.Unreadable). "" for any other
    # failure, which the status line then shows as program text.
    error_key: str = ""
    # What that sentence says in numbers ("1001 ports, 1000 at most"), from the
    # exception's `user_args`, as sorted pairs so an Outcome stays immutable.
    error_args: tuple = ()


def _guarded(payload):
    """Runs on the WORKER: do the work, and turn ANY failure into an Outcome.

    ``AsyncModel`` answers a raising build by keeping the old model and saying
    nothing - right for a table mid-session, and for a tool it would mean a status
    line reading "working" for ever. BaseException for the reason the worker gives
    (``gui/model_worker.py::_run``): a build that ends any other way is the one
    that is never heard of again.
    """
    kind, work = payload
    started = time.perf_counter()
    error_key, error_args = "", ()
    try:
        value, error = work(), ""
    except BaseException as exc:
        # A refusal of what was asked is an answer for the person, not a fault of
        # the program (``nettools.Refused``). Anything else is recorded whole.
        if not isinstance(exc, Refused):
            crashlog.note(exc, "gui.toolbox")
        value, error = None, f"{type(exc).__name__}: {exc}"
        # Said in the window's language when the tool can name it; the crash log
        # above keeps the whole exception either way.
        error_key = str(getattr(exc, "user_key", "") or "")
        error_args = tuple(sorted((getattr(exc, "user_args", None) or {}).items()))
    return Outcome(kind, value, error, round((time.perf_counter() - started) * 1000),
                   time.time(), error_key, error_args)


def _unstarted(payload, fault):
    """No worker could be started. The person who pressed the button hears of it like of any other failure."""
    def work():
        raise fault
    return _guarded((payload[0], work))


class ToolJob:
    """One tool's worker in one window, and what it last answered.

    Kept against the App like ``remembered``, not on the panel: a language change
    rebuilds the panel while the work is still running, and the answer - a list of
    what the driver cleanup did, say - must reach the panel that exists when it
    arrives, not die with the one that asked. ``last`` holds the latest outcome of
    each kind and ``value`` the latest ANSWER, so a failed re-check does not wipe
    rows that were true a minute ago.

    The worker is ``gui/model_worker.AsyncModel`` unchanged: coalescing (a request
    made while one runs waits, the newest wins), stale results dropped, and the
    BaseException handling paid for there.
    """

    def __init__(self, name, done=None):
        """``done()`` is called on the worker once an answer waits (``AsyncModel``)."""
        self._model = AsyncModel(_guarded, name=name, done=done, unstarted=_unstarted)
        self.last = {}          # kind -> Outcome
        self.value = {}         # kind -> the latest successful Outcome.value
        # kind -> what the latest run of that kind says while it works (how far it
        # is, and its Stop), for whichever panel exists then: kept here for the
        # reason the answer is, a rebuild mid-run. None for work that says nothing.
        self.progress = {}
        self.doing = ""         # the kind asked for last: what runs, while ``busy``

    def run(self, kind, work, progress=None):
        """Start ``work()`` on the worker (UI thread; never blocks)."""
        self.progress[kind], self.doing = progress, kind
        self._model.request((kind, work))

    def busy(self):
        """A run is in flight OR its answer has not been collected yet."""
        return self._model.busy()

    def collect(self):
        """UI thread: the Outcome that has arrived since the last call, or None."""
        outcome = self._model.poll()
        if outcome is not None:
            self.last[outcome.kind] = outcome
            if not outcome.error:
                self.value[outcome.kind] = outcome.value
        return outcome
