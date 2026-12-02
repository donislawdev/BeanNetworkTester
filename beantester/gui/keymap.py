"""The window's keyboard shortcuts: bound from the preferences, re-bound when they change.

``hotkeys.WINDOW_ACTIONS`` says which actions exist and what they start as; the
person's chords are preferences (``gui/prefs.py``, kind ``SHORTCUT``). This module
is the rest: what each action DOES, which control advertises it in its tooltip
(convention 40), and the binding itself.

Bound on the root, like the five shortcuts it replaces: a key works wherever the
caret is in the main window, and nowhere in another window (a panel window's
widgets carry their own toplevel in their bindtags). Ctrl+F stays outside this
table - two pages share it through ``pages.focus_search``, and ``hotkeys.RESERVED``
keeps a person from giving it to anything else.

``bind`` is called once per UI build (a language switch rebuilds the widgets, the
root stays) and again whenever a shortcut preference is written. It first takes
back what it bound the last time, BY FUNCID: ``unbind(sequence)`` alone would leave
the Tcl command of every earlier binding behind, one per rebuild.
"""
from tkinter import TclError

from .. import crashlog, hotkeys
from . import global_shortcuts, session_feedback
from .pages import PAGES
from .tooltip import retip


def _step_page(app, step):
    ids = [page.id for page in PAGES if page.id in app.pages]
    if not ids:
        return
    at = ids.index(app._page_id) if app._page_id in ids else 0
    app.select_page(ids[(at + step) % len(ids)])


# What each action does. Every id in hotkeys.WINDOW_ACTIONS has an entry - guarded
# by tests/test_keymap.py, so a new action cannot ship as a row that does nothing.
HANDLERS = {
    "start_stop": lambda app: app.toggle(),
    "apply": lambda app: app.apply_if_running(announce=True),
    "save": lambda app: app.save_config_file(),
    "load": lambda app: app.load_config_file(),
    "next_tab": lambda app: _step_page(app, 1),
    "prev_tab": lambda app: _step_page(app, -1),
    "settings": lambda app: app.open_window("settings"),
    "countdown_window": lambda app: session_feedback.toggle_window(app),
    "clear_log": lambda app: app.clear_log(),
}

# The control whose tooltip names the action's chord: (attribute on App, tooltip
# key). An action whose chord is turned off shows its tooltip without the line.
ADVERTISED = {
    "start_stop": ("btn_start", "tips.start"),
    "apply": ("btn_apply", "tips.apply"),
    "save": ("btn_save", "tips.save_config"),
    "load": ("btn_load", "tips.load_config"),
    "settings": ("btn_gear", "tips.settings"),
}


def chords(app):
    """``{action id: chord text}`` as the window binds them now ("" = none).

    The first action in ``WINDOW_ACTIONS`` order keeps a chord two of them were
    given - possible only in a hand-edited ui.json, since Settings refuses it."""
    taken, result = set(), {}
    for action in hotkeys.WINDOW_ACTIONS:
        text = app.pref(hotkeys.pref_key(action.id))
        if text in taken:
            text = ""
        taken.add(text)
        result[action.id] = text
    return result


def _fire(app, action_id):
    HANDLERS[action_id](app)
    # "break": Ctrl+Tab must not ALSO run Tk's <Tab> focus traversal on the "all"
    # tag, which matches it too (a binding's modifiers are a minimum, not an exact set).
    return "break"


def bind(app):
    root = app.root
    # Kept on the root it was bound on, as a tooltip is kept on its widget: the
    # App is on the class-size ratchet (tests/test_code_shape.py).
    for sequence, funcid in getattr(root, "_bnt_keymap", ()):
        with crashlog.quiet("gui.keymap"):
            root.unbind(sequence, funcid)
    bound = []
    for action_id, text in chords(app).items():
        for sequence in hotkeys.tk_sequences(hotkeys.parse(text) if text else None):
            try:
                funcid = root.bind(sequence, lambda e, a=action_id: _fire(app, a))
            except TclError as _exc:
                # insurance: tk_sequences spells keysyms per platform already
                crashlog.note(_exc, "gui.keymap")
                continue
            bound.append((sequence, funcid))
        advertise(app, action_id, text)
    root._bnt_keymap = bound
    # The chords that work from other programs follow the same two moments (a UI
    # build, a shortcut written); sync is a no-op when nothing changed.
    with crashlog.quiet("gui.keymap"):
        global_shortcuts.sync(app)


def advertise(app, action_id, text):
    """Put the action's current chord in its control's tooltip (convention 40)."""
    attr, tip = ADVERTISED.get(action_id, (None, None))
    widget = getattr(app, attr, None) if attr else None
    if widget is not None:
        retip(widget, tip, shortcut=text or None)
