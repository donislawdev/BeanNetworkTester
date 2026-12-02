"""What tells the person about the session when they are not watching START.

* The clock beside START / "Apply changes": "4:32 left" while the run time counts
  down, "12:03 so far" when the session has no time limit, nothing when stopped.
  Beside the button rather than in the header's "Running": the header shows and
  hides the author's name by its spare width (``App._fit_header``), and a text whose
  width moves every second would make it flicker.
* The always-on-top window (``gui/overlay.py``): off by design, and even when turned
  on in Settings it is on the screen only while a session runs.
* A short tone when a session starts, when it stops (for any reason: STOP, the run
  time ending, a fault), and when a START fails (``gui/sound.py``), off by design.
  The start and the stop are told by the change itself - ``sync`` sees the state
  move - so every way a session can end sounds the same without a hook in each.

Issue #311. The App calls ``build`` once per UI build (the clock is a widget of the
bottom bar) and ``sync`` wherever it re-tells the running state
(``App._sync_running_ui``: every start, stop and rebuild). While a session runs a
timer re-draws every CLOCK_MS from the engine's own deadline and session clock, so
the clock cannot drift from the moment the engine really stops.

The state is kept on the root, as ``keymap`` keeps its bindings: the App sits on the
class-size ratchet (``tests/test_code_shape.py``), and the root outlives a rebuild.
"""
from tkinter import TclError, ttk

from .. import crashlog, winenv
from ..i18n import T
from ..utils import clock_duration
from . import sound
from .overlay import Overlay
from .theme import space

# A quarter of a second: a clock read once a second, by a timer that is never
# exactly on time, shows the same second twice and then skips one.
CLOCK_MS = 250
PREF = "countdown_window"
SOUNDS = "sounds"


class _State:
    def __init__(self):
        self.label = None       # the bar's clock, rebuilt with the UI
        self.overlay = None
        self.timer = None
        self.was_running = False


def _state(app):
    state = getattr(app.root, "_bnt_feedback", None)
    if state is None:
        state = _State()
        app.root._bnt_feedback = state
    return state


def clock_text(app):
    """The clock's words now: "" when no session runs."""
    if not app.running:
        return ""
    engine = app.engine
    with crashlog.quiet("gui.session_feedback"):
        left = engine.time_left()
        if left is not None:
            return T("session.time_left", time=clock_duration(left, round_up=True))
        return T("session.time_so_far",
                 time=clock_duration(engine.session_info().get("elapsed", 0)))
    return ""


def build(app, bar):
    """The clock label, in the bottom bar after "Apply changes"."""
    label = ttk.Label(bar, style="Muted.TLabel")
    label.pack(side="left", padx=(space("tight"), 0))
    _state(app).label = label


def sync(app):
    """Re-tell the clock and the window, and keep the timer running while needed."""
    state = _state(app)
    if app.running != state.was_running:
        state.was_running = app.running
        _tone(app, "start" if app.running else "stop")
    _draw(app, state)
    if app.running and state.timer is None:
        state.timer = app.root.after(CLOCK_MS, _tick, app)


def _tick(app):
    state = _state(app)
    state.timer = None
    sync(app)


def _draw(app, state):
    text = clock_text(app)
    if state.label is not None:
        with crashlog.quiet("gui.session_feedback"):
            if state.label.cget("text") != text:
                state.label.config(text=text)
    # Only while a session runs: a window left on the screen after STOP is the
    # clutter the owner asked to be rid of (2026-12-02).
    wanted = bool(app.pref(PREF)) and app.running
    if state.overlay is not None and not state.overlay.alive():
        state.overlay = None                    # a UI rebuild destroyed it
    if wanted and state.overlay is None:
        try:
            state.overlay = Overlay(app)
        except TclError as _exc:
            crashlog.note(_exc, "gui.session_feedback")
            return
    if not wanted and state.overlay is not None:
        state.overlay.close()
        state.overlay = None
    if state.overlay is not None:
        with crashlog.quiet("gui.session_feedback"):
            state.overlay.show(text)


def start_failed(app):
    """START did not start a session (a refused field, the driver, no rights).

    The taskbar button blinks too: when START was asked from another program
    through a global shortcut, it is the one thing on screen that can say so -
    and the tones are off unless the person turned them on."""
    _tone(app, "error")
    with crashlog.quiet("gui.session_feedback"):
        winenv.flash_taskbar(app.root)


def _tone(app, name):
    if app.pref(SOUNDS):
        sound.play(name)


def toggle_window(app):
    """Ctrl+T: turn the always-on-top window on or off, and say which - with no
    session running nothing appears, so the log line is the only answer."""
    on = not app.pref(PREF)
    app.set_pref(PREF, on)
    app.log(T("log.session_window_on" if on else "log.session_window_off"))
    sync(app)


def pref_changed(app, key):
    """A preference was written in Settings: the window's switch acts at once."""
    if key == PREF:
        sync(app)
