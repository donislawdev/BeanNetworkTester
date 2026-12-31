"""START, STOP and "Apply changes", off the window's thread.

Opening the driver waits for the resolver, closing it for up to five threads. Between the press and the
answer ``state`` says which of the two is under way, and the window goes on answering.
"""
import queue
import threading
import time

from ... import crashlog
from ...engine import BeanEngine
from ...fields import NARROWING_KEYS
from ...filters import windivert_for
from ...gui import assistant_link, session_repro, sound
from ...gui.advice import start_failure_message
from ...gui.scope import capture_scope_note
from ...i18n import T, current_language
from ...settings import apply_settings, warn_about_late_targeting, warn_at_start, warn_if_unbounded
from ...summary import settings_summary
from ..words import closed, sentences
from . import summary
from .events import MARKED
from .form import LOCKS, START_ONLY
from .notify import Notifier
from .times import face, lasted

AREA = "window.session"
STOPPED, STARTING, RUNNING, STOPPING = "stopped", "starting", "running", "stopping"
RESET_S = 3.0                   # "Reset now" keeps every connection broken this long
SILENT_S = 5.0                  # so long without a packet of the chosen traffic is worth a word


class Session:
    def __init__(self, program, open_divert=None):
        """``open_divert`` gives a stand-in for the driver, for the tests and the tools."""
        self.program, self.engine = program, BeanEngine(program.log.say)
        self.open_divert = open_divert
        self.state = STOPPED
        self.fault = ""                 # why the last session did not start, or broke
        self.closing = False            # the window goes away: a start under way must not open the driver
        self.given = None               # the settings of the start under way, then of the session
        self.changed = Notifier()       # ()
        self.marked = Notifier()        # (), after every bug moment
        self.touched = False            # has it changed any traffic so far, or did it only watch?
        self.lasted = None              # seconds of the last session, None = none has ended since the last start
        self._target = ""
        self._aimed = (0.0, 0)          # when the traffic was chosen, and the packets of it counted till then
        self._answers = queue.Queue()   # (what was under way, the error or None)
        self._worker = None

    @property
    def running(self):
        return self.state == RUNNING

    @property
    def busy(self):
        """The name of the change under way, or None."""
        return self.state if self.state in (STARTING, STOPPING) else None

    # -- asked by a person ------------------------------------------------------------------------- #
    def toggle(self):
        self.stop() if self.running else self.start()

    def start(self):
        if self.state != STOPPED:
            return
        try:
            settings = self.program.form.settings()
        except ValueError as error:
            self.refused(str(error))
            return
        self.fault, self.given, self.lasted = "", settings, None
        self.touched = bool(self.program.scenario.chosen) or self.program.form.anything_set(settings)
        self.engine.set_seed(settings["seed"])
        self.program.log.say(T("log.starting"))

        def work():
            apply_settings(self.engine, settings, self.program.log.say)
            self.engine.start(windivert_for(settings["filter"]), duration=settings["duration"],
                              divert=self.open_divert() if self.open_divert else None,
                              narrow=bool(settings["narrow_filter"]), admit=lambda: not self.closing)
        self._begin(STARTING, work, settings)

    def stop(self):
        if self.running:
            self.program.log.say(T("log.stopping"))
            self._begin(STOPPING, self.engine.stop, self.program.form.applied)

    def apply(self):
        """Hands the form to the running session. What only a start can use stays as it was."""
        form, log = self.program.form, self.program.log
        if not self.running:
            return
        try:
            settings = {**form.settings(), **{key: form.applied[key] for key in form.fixed}}
        except ValueError as error:
            log.say(f"{T('log.error')}: {error}")
            return
        ran = session_repro.apply(self.program.app, settings)
        self.touched |= form.anything_set(settings)
        if any(settings[key] != form.applied[key] for key in NARROWING_KEYS):
            self._aimed = time.monotonic(), self.engine.stats_snapshot()["scoped_seen"]
        target = str(settings["target"]).strip()
        if target != self._target:
            warn_about_late_targeting(settings, log.say)
        self._target = target
        warn_if_unbounded(settings, log.say)
        event = self.engine.log_event("CHANGE", settings_summary(settings, "en"))
        if ran:                     # not in the moment between its end and the word of it
            self.program.story.change(event[0], settings)
        log.say(f"{T('log.applied_changes')}: {settings_summary(settings, current_language())}")
        self._set(RUNNING, settings)
        assistant_link.person_applied(self.program.app)
        self._remember_target()

    def reset_now(self):
        if self.running:
            self.touched = True             # also a session that only watches cuts connections now
            self.engine.reset_now(RESET_S)
            self.program.log.say(T("log.resetting"))

    def mark(self):
        """A bug was seen now: into the events and the log. Returns the event, or None when there is no
        session to mark it in: the person behind a game has to hear that too."""
        if not self.running:
            self.program.log.say(T("win.log.not_marked"))
            self._tone("error")
            return None
        event = self.engine.log_event("BUG", MARKED)
        self.program.story.mark(event)
        self.program.log.say(f"*** {T('log.bug_marked')} @ {event[0]:.1f}s (seed={self.engine.effective_seed()}) ***")
        self._tone("mark")
        self.marked.emit()
        return event

    def _remember_target(self):
        """For the next time. What an assistant tests is not what the person works on."""
        if not assistant_link.test_running(self.program.app):
            self.program.last_programs.note(self._target)

    # -- what it says -------------------------------------------------------------------------------- #
    def clock(self, bare=False):
        """How long is left, or has gone. "" while nothing runs. ``bare`` is the time without its words."""
        if not self.running:
            return ""
        left = self.engine.time_left()
        words = "session.time_so_far" if left is None else "session.time_left"
        time = face(self.engine.session_info()["elapsed"]) if left is None else face(left, round_up=True)
        return time if bare else T(words, time=time)

    def ended_after(self):
        """The last session, in the window's life and until the next one starts. "" = there was none. The bugs too:
        this is when a person sits down to report them."""
        if self.lasted is None:
            return ""
        said, bugs = T("win.bar.ended", time=lasted(self.lasted)), self.program.story.bug_count
        return f"{said} · {T('win.bar.marked', n=bugs)}" if bugs else said

    def normal_again(self):
        """The answer to "is it over?". "" where the session only watched, so nothing had to come back."""
        return T("win.bar.normal") if self.lasted is not None and self.touched else ""

    @property
    def works(self):
        """Does the running session change anything about the traffic, by its settings or by its scenario?"""
        return self.running and (self.program.form.anything_set(self.program.form.applied)
                                 or bool(self.program.scenario.playing))

    @property
    def unused(self):
        """It was told whose traffic to change, and for a while now there has been none of it."""
        if not (self.works and self.engine.targeting_active()):
            return False
        since, counted = self._aimed
        return time.monotonic() - since >= SILENT_S and self.engine.stats_snapshot()["scoped_seen"] <= counted

    @property
    def target(self):
        """The programs the running session was told to touch."""
        return self._target

    def refused(self, words):
        """It did not start. Said above the page."""
        self.fault = words
        self.program.log.say(f"{T('log.error')}: {' '.join(words.split())}")
        self._call_back()
        self.changed.emit()

    def _call_back(self):
        """The test does not work, and the person may be looking at another program: a tone, if they want
        those, and the button on the taskbar."""
        self._tone("error")
        self.program.desk.flash()

    def heard(self):
        """The person has read why."""
        self.fault = ""
        self.changed.emit()

    # -- the work ---------------------------------------------------------------------------------- #
    def _set(self, state, applied):
        form = self.program.form
        self.state, form.applied = state, applied
        # the driver was given the servers when it opened, and its filter cannot change
        form.fixed = LOCKS if state == RUNNING and self.engine.capture_narrowed() else START_ONLY
        self.changed.emit()

    def _begin(self, state, work, applied):
        def go():
            error = None
            try:
                work()
            except BaseException as fault:      # carried to the window's thread, never swallowed
                error = fault
            finally:
                self._answers.put((state, error))
                self.program.desk.wake()
        self._worker = threading.Thread(target=go, name="session", daemon=True)
        self._worker.start()            # first: a view that breaks on the news must not keep the network as it is
        self._set(state, applied)

    def settle(self):
        """Takes the answers of the worker. On the window's thread."""
        while True:
            try:
                state, error = self._answers.get_nowait()
            except queue.Empty:
                return
            self._worker = None
            if state == STARTING:
                self._started(error)
            else:
                if error is not None:
                    crashlog.note(error, AREA)
                self._ended()
            assistant_link.settled(self.program.app)

    def look(self):
        """Its time ran out, or a thread of the engine broke: the engine stopped by itself. It counts the
        packets that were still waiting last of all, so it is over only when that is done."""
        if self.running and not self.engine.is_running() and self.engine.connections_settled():
            self._ended()

    def wait(self):
        """Until nothing is under way. For the tests."""
        while self._worker is not None:
            self._worker.join()
            self.settle()

    def _started(self, error):
        program, settings = self.program, self.given
        if error is not None:
            self._set(STOPPED, None)
            if not assistant_link.start_failed(program.app, error):
                self.refused(start_failure_message(error, program.may_capture) or repr(error))
            return
        if self.closing:
            return
        session_repro.started(program.app, settings)
        warn_at_start(settings, program.log.say)
        program.samples.begin()
        program.support.began()
        try:
            program.scenario.play(self.engine, settings, program.log.say)
        except Exception as fault:              # a scenario is a file: the session it broke must stop
            self.engine.worker_failed(fault)
            crashlog.note(fault, AREA)
        program.story.begin(settings, program.scenario.playing)
        note = capture_scope_note(settings, self.engine.capture_narrowed())
        if note:
            program.log.say(T(note))
        self._target = str(settings["target"]).strip()
        self._aimed = time.monotonic(), 0       # the capture began before this: a packet by now is one too
        self._tone("start")
        self._set(RUNNING, settings)        # from here Stop works, so what a view may break on comes later
        program.log.say(f"{T('win.log.started')} {summary.in_words(program, settings, summary.NOW)}")
        self._remember_target()

    def _ended(self):
        broke = self.engine.stop_reason == "fault"
        if broke:
            self.fault = f"{T('win.fault.broke')} {T('win.fault.again')} {self.engine.fault or ''}".strip()
        self.program.samples.finish()
        self.program.support.ended(by_hand=self.state == STOPPING)
        self.program.scenario.playing = ""
        self.lasted = self.engine.session_info()["elapsed"]
        if not broke:
            self.program.log.say(sentences(closed(self.ended_after(), current_language()), self.normal_again()))
        self._set(STOPPED, None)
        self._call_back() if broke else self._tone("stop")

    def _tone(self, name):
        if self.program.prefs["sounds"]:
            sound.play(name)
