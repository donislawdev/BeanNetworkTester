"""Shortcuts that work while another program is in front - a game (issue #311).

The point of the request: someone plays, or tests another program full screen, and
starts or stops the impairment without leaving it. The window's own shortcuts
(``keymap``) cannot do that - Tk hears a key only while its window has the focus.

Off until the person turns them on in Settings (preference ``global_enabled``):
each chord is taken away from every other program for as long as this one runs.
Then the chords of ``hotkeys.GLOBAL_ACTIONS`` go to the platform's backend
(``beantester/globalkeys``), and a timer drains its presses every POLL_MS on the
Tk thread - only while some chord is registered.

``sync`` is called from ``keymap.bind`` (every UI build, every shortcut change), so
it compares what is wanted with what is registered and does nothing when they
match: a language switch does not let the chords go and take them again.

What a press does:

* ``start_stop`` - STOP when a session runs. Otherwise START - except that a form
  START would refuse is not handed to it, because START would answer with a dialog
  behind the game the person is looking at. The log says why, the taskbar button
  blinks and the failure tone plays when tones are on (``session_feedback``).
* ``countdown_window`` - the session window on or off, as Ctrl+T.
* ``mark_bug`` - "Mark bug moment" of the running session.
* ``profile_1..3`` - the profile chosen for that slot, applied at once when a
  session runs (as picking it and pressing "Apply changes").
"""
import functools

from .. import crashlog, globalkeys, hotkeys
from ..globalkeys.common import UNAVAILABLE
from ..i18n import T
from ..presets import PRESETS

POLL_MS = 100            # a press shows within a tenth of a second
ENABLED = "global_enabled"
# ui.json: the applications-menu entry the Linux helper wrote for the desktop's
# portal, so that turning the shortcuts off can offer to take it away again - and
# only one this program added, never one the person made with --install-desktop.
MENU_ENTRY = "global.menu_entry"


class _State:
    def __init__(self):
        self.backend = None
        self.table = []          # [(action id, chord text)] as registered now
        self.results = {}        # action id -> globalkeys.Registration
        self.polling = False


def _state(app):
    state = getattr(app.root, "_bnt_global", None)
    if state is None:
        state = _State()
        app.root._bnt_global = state
    return state


def known(app, key):
    """Does ``key`` name a network: a ready one or one of the person's own?"""
    return bool(key) and bool(PRESETS.get(key) or app.profiles.get(key))


def works(app, action_id):
    """Can a press of it do anything? A profile slot needs a profile."""
    return action_id not in hotkeys.PROFILE_SLOTS or known(app, app.pref(hotkeys.profile_pref_key(action_id)))


def gives_way(app, action):
    """The preference of the other shortcut a person gave the first keys of ``action`` to, or None. A new version
    brings actions with keys of their own, and those may be in use already, here or in the window alone."""
    text = app.pref(hotkeys.global_pref_key(action.id))
    if not text or text != action.default():
        return None
    others = [(hotkeys.global_pref_key(other.id), other.default()) for other in hotkeys.GLOBAL_ACTIONS
              if other is not action and works(app, other.id)]
    others += [(hotkeys.pref_key(other.id), other.default) for other in hotkeys.WINDOW_ACTIONS
               if other.id != action.id]        # the same keys for the same thing are one shortcut
    return next((key for key, default in others if default != text and app.pref(key) == text), None)


def wanted(app):
    """``[(action id, chord text)]`` the preferences ask for now ([] when off).

    A profile slot without a profile is left out: a chord taken from every program
    for a press that can only say "choose a profile" is a chord taken for nothing.
    So is one that ``gives_way``."""
    if not app.pref(ENABLED):
        return []
    table = []
    for action in hotkeys.GLOBAL_ACTIONS:
        text = app.pref(hotkeys.global_pref_key(action.id))
        if not text or gives_way(app, action):
            continue
        if works(app, action.id):
            table.append((action.id, text))
    return table


def sync(app):
    state = _state(app)
    table = wanted(app)
    if table == state.table:
        return
    if state.backend is None:
        if not table:
            return
        state.backend = globalkeys.backend()
        if state.backend is None:
            state.table = table
            state.results = {action: globalkeys.Registration(action, UNAVAILABLE)
                             for action, _ in table}
            return
    registrations = state.backend.bind(
        [(action, hotkeys.parse(text)) for action, text in table])
    state.table = table
    state.results = {r.action: r for r in registrations}
    if table and not state.polling:
        state.polling = True
        app.root.after(POLL_MS, _poll, app)


def results(app):
    """``{action id: Registration}`` of what is registered now (empty when off)."""
    state = _state(app)
    # A backend that answers later (Linux: the desktop may ask the person first)
    # has the newest answer itself; what bind() returned was "pending".
    live = getattr(state.backend, "results", None)
    if state.table and callable(live):
        current = {r.action: r for r in live()}
        if current:
            return current
    return dict(state.results)


def _poll(app):
    state = _state(app)
    state.polling = False
    if state.backend is None:
        return
    bound = {action for action, _text in state.table}
    while not state.backend.fired.empty():
        action = state.backend.fired.get_nowait()
        if action not in bound:
            continue      # pressed just before it was let go (turned off, or changed)
        with crashlog.quiet("gui.global_shortcuts"):
            (getattr(app, "fire_global", None) or functools.partial(fire, app))(action)
    take_entry = getattr(state.backend, "take_entry", None)
    written = take_entry() if callable(take_entry) else None
    if written:
        app.ui.set(MENU_ENTRY, written)
        app.ui.persist()
    if state.table:
        state.polling = True
        app.root.after(POLL_MS, _poll, app)


def fire(app, action):
    """Do what the global chord of ``action`` was pressed for."""
    from . import profile_actions, session_feedback
    if action == "start_stop":
        if not app.running:
            try:
                app._settings_from_widgets()
            except ValueError as exc:
                app.log(T("log.global_start_refused", reason=str(exc)))
                session_feedback.start_failed(app)
                return
        app.toggle()
    elif action == "countdown_window":
        session_feedback.toggle_window(app)
    elif action == "mark_bug":
        app.mark_bug()
    elif action in hotkeys.PROFILE_SLOTS:
        key = app.pref(hotkeys.profile_pref_key(action))
        if known(app, key):
            profile_actions.select(app, key, apply=True)
        else:
            app.log(T("log.global_profile_missing", slot=action.rsplit("_", 1)[1]))


def forget_menu_entry(app, ask):
    """The shortcuts were turned off: if turning them on added this program to the
    applications menu, ask (``ask()`` -> bool) whether to take it away again.

    Asked once: the record goes either way, so a "keep it" is never asked again."""
    written = app.ui.get(MENU_ENTRY)
    backend = _state(app).backend
    if not written or backend is None or not hasattr(backend, "remove_entry"):
        return
    app.ui.set(MENU_ENTRY, "")
    app.ui.persist()
    if ask():
        backend.remove_entry()


def close(app):
    """Let every chord go (the backend's thread ends with it)."""
    state = _state(app)
    if state.backend is not None:
        state.backend.close()
    state.backend, state.table, state.results = None, [], {}
