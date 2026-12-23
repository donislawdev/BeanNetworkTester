"""START, STOP and "Apply changes": what the window asks of the engine, and what it was given.

The blocking halves run OFF the UI thread - the driver load (about 0.5-1 s) on START, the
joins of the worker threads on STOP - so the window never freezes. The worker leaves its result
in a queue and the main thread applies it (convention 26: a worker never touches a widget).

``App`` keeps the public names (``toggle``, ``apply_if_running``, ``running``) and the widgets.
This object keeps what a start or a stop in flight needs, and what the session was given.
"""
import queue
import threading

from .. import crashlog
from ..filters import windivert_for
from ..i18n import T
from ..settings import (apply_settings, warn_about_late_targeting, warn_at_start,
                        warn_if_unbounded)
from ..summary import settings_summary
from . import applied, assistant_link, banners, dialogs, scope, session_feedback, session_repro

AREA = "gui.session"
POLL_MS = 30                # how often a start or a stop in flight is looked at


class SessionControl:
    def __init__(self, app):
        self.app = app
        # None | "starting" | "stopping" while one is in flight.
        self.transition = None
        # The settings of the START in flight, and of the last one.
        self.starting_with = None
        # The window is going away: set by on_close, asked by a start in flight.
        self.closing = False
        # The target the user last APPLIED (START / "Apply changes"), not what the
        # field holds now. Only the banner reads it - see App._refresh_target_verdict.
        self.applied_target = ""
        # ...and the fingerprint of everything applied (gui/applied.py), None when
        # nothing runs. "Apply changes" lights up while the form differs from it.
        self.applied_sig = None
        self._results = queue.Queue()
        self._thread = None

    # -- START ------------------------------------------------------------------ #
    def toggle(self):
        self.stop() if self.app.running else self.start()

    def start(self):
        app = self.app
        if self.transition is not None:
            return                      # a start/stop is already in flight
        try:
            s = app._settings_from_widgets()
        except ValueError as e:
            session_feedback.start_failed(app)        # before the modal dialog
            dialogs.show_error(app.root, T("log.error"), str(e))
            return
        app.engine.set_seed(s.get("seed", -1))
        self.starting_with = s
        # What the engine gets, read NOW: read when the start finished (0.5-2 s
        # later), it marked an edit typed meanwhile as applied (review P3-24).
        self.applied_sig = applied.signature(app._raw_settings())
        filt = windivert_for(s["filter"])
        duration = s.get("duration", 0)
        # Immediate feedback: without it the click feels dead until the driver is up.
        app.log(T("log.starting"))

        def work():
            # duration is a START-time setting (like the traffic filter): the
            # engine owns the deadline and stops itself when it is reached.
            apply_settings(app.engine, s, app.log)
            # Not if the window closed meanwhile (external review P2-14): the
            # target resolution above can take seconds, and on_close has stopped
            # an engine that was not running yet and released a driver nobody had
            # loaded - a start from here would open one that nothing unloads.
            # Asked by the engine under the lock its stop takes (see `admit`), not
            # here: checked here, a close could still land between the answer and
            # the start. `narrow` is start-only, like `filter` and `duration`: it
            # decides what the DRIVER hands over, and a handle's filter is fixed
            # when it opens.
            app.engine.start(filt, duration=duration, narrow=bool(s.get("narrow_filter")),
                             admit=lambda: not self.closing)

        self._begin("starting", work)

    def _finish_start(self, err):
        """Apply the result of an async start. Main thread only."""
        app = self.app
        if err is not None:
            # Which dialog, and what advice, is the dialogs' call (shared with the
            # CLI through the backend's open_failure_hint). `_is_admin` is the same flag
            # that drives the rights banner - the one thing the window knows that
            # the message needs. An AI assistant's start: no dialog, its log line says it.
            if not assistant_link.start_failed(app, err):
                session_feedback.start_failed(app)
                dialogs.show_start_failure(app.root, err, app._is_admin)
            app._sync_running_ui()     # button back to START
            return
        if self.closing:
            # the window is going away; on_close already stops the engine, so do
            # not resurrect a UI nobody is driving any more
            return
        s = self.starting_with
        session_repro.started(app, s)
        # Same sentence the CLI prints, from the same condition and the same
        # function: nothing narrows this run and nothing ends it, so every
        # connection on the machine is in scope. Said once the session RUNS, and
        # the banner (gui/banners.py) keeps saying it: before the driver opened, a
        # START refused for missing rights logged "affects every connection" over
        # a run that never touched one (UX audit 2026-11-13, UX-GUI-019).
        warn_at_start(s, app.log)
        app.running = True
        app.peaks.reset()
        try:
            if app._scenario is not None:
                app._scenario.loop = app.loop_var.get()
                app.engine.start_scenario(app._scenario, s, log=app.log)
        except Exception as e:
            # A timeline that cannot start is a failed session, as it is on the
            # command line (external review P3-30). Raised out of here, it skipped
            # the UI sync below and left a running session behind a START button
            # that stopped it. worker_failed stops it right here without a new
            # thread, which matters: the likely reason a runner cannot start is
            # that no new thread could be had. The tick then turns the UI round the
            # way it does for any other fault. Recorded as well: out of threads is
            # not an ordinary event - but AFTER the stop, which is what gives the
            # network back. A record writes a file and asks for context, and neither
            # may stand between the fault and the stop (the rule of _stop_locked).
            app.engine.worker_failed(e)
            crashlog.note(e, AREA)
        note = scope.capture_scope_note(s, app.engine.capture_narrowed())
        if note:
            app.log(T(note))
        # What START applied (the worker ran apply_settings with `s`), not what
        # the field holds now - an edit made while the driver loaded is unapplied.
        self.applied_target = str(s.get("target", "")).strip()
        app._sync_running_ui()

    # -- "Apply changes" -------------------------------------------------------- #
    def apply(self, announce=False):
        """The form to the running engine. ``announce``: say so when nothing runs."""
        app = self.app
        if not app.running:
            if announce:
                app.log(T("log.apply_needs_start"))
            return
        try:
            s = app._settings_from_widgets()
        except ValueError as e:
            app.log(f"{T('log.error')}: {e}")
            return
        session_repro.apply(app, s)
        target = str(s.get("target", "")).strip()
        if target != self.applied_target:
            warn_about_late_targeting(s, app.log)
        self.applied_target = target
        # A session can BECOME unbounded: clear the target, press "Apply changes",
        # and from that moment everything on the machine is in scope. Warning only
        # at START would mean the one path that reaches this state in silence is
        # the one the user takes deliberately.
        warn_if_unbounded(s, app.log)
        banners.refresh_reach(app)
        app.engine.log_event("CHANGE", settings_summary(s, "en"))
        app.log(f"{T('log.applied_changes')}: {settings_summary(s, app._lang)}")
        self.applied_sig = applied.after_apply(self.applied_sig, app._raw_settings())
        app._form_changed = True
        app._refresh_dirty()
        assistant_link.person_applied(app)      # an AI assistant's test is the person's now

    # -- STOP ------------------------------------------------------------------- #
    def stop(self):
        if self.transition is not None:
            return
        self.app.log(T("log.stopping"))     # immediate feedback (see start)
        self._begin("stopping", self.app.engine.stop)

    def ended(self):
        """The session is over: STOP, the deadline reached, or a worker that died.

        The engine already logged why (and released the divert - the network is
        back to normal); the UI only has to stop lying about the session.
        """
        self.app.running = False
        self.applied_sig = None
        self.app._sync_running_ui()

    # -- the worker, and its result back on the main thread --------------------- #
    def _begin(self, kind, work):
        """Run a blocking engine call (start/stop) OFF the UI thread.

        ``work`` is a zero-arg callable run on a worker thread; its outcome - None
        on success or the exception on failure - comes back through the queue and is
        applied on the UI thread (``_poll``, with the window's tick as a backstop).
        The button keeps showing START/STOP the whole time - the work is normally
        milliseconds, and a second click is a no-op while a transition is in flight,
        so there is nothing to relabel or disable.
        """
        self.transition = kind

        def run():
            # The `put` is in a `finally` and the catch is BaseException, and both
            # halves are load-bearing. `transition` is only ever cleared by reading
            # this queue, so a `run()` that ends without putting leaves it on
            # "starting" or "stopping" FOREVER: `start` and `stop` return immediately
            # while a transition is in flight, and `_poll` re-arms itself in a loop.
            # START and STOP are then dead for the life of the window, with a divert
            # possibly still open - which is the one control a network tester must
            # never take away. A one-line escape past a bare `except Exception` was
            # all it took, so the queue is fed no matter how this ends.
            err = None
            try:
                work()
            except BaseException as e:  # carried to the main thread, never swallowed
                err = e
            finally:
                self._results.put((kind, err))

        self._thread = threading.Thread(target=run, daemon=True)
        self._thread.start()
        self._poll()

    def _poll(self):
        """Flip the button as soon as the worker finishes, not on the next tick.

        Runs on the UI thread and re-arms itself while a transition is in flight, so
        START/STOP feel instant. The tick drains the same queue as a backstop (and in
        the fake-tk tests, where timers never fire on their own).
        """
        self.drain()
        if self.transition is not None:
            self.app.root.after(POLL_MS, self._poll)

    def drain(self):
        """Apply a finished start or stop. Main thread only."""
        while True:
            try:
                kind, err = self._results.get_nowait()
            except queue.Empty:
                return
            self.transition = None
            self._thread = None
            if kind == "starting":
                self._finish_start(err)
            else:
                # engine.stop() joins its own workers and is best-effort; even if it
                # raised, the session is over and the watchdog + atexit still release
                # the divert (fail-open, convention 20), so there is nothing to undo.
                self.ended()

    def wait_until_settled(self):
        """Block until an in-flight start/stop has been applied.

        The live UI drains the queue from its tick and never needs this; it exists so
        a headless test can drive the async start/stop deterministically.
        """
        t = self._thread
        if t is not None:
            t.join()
        self.drain()
