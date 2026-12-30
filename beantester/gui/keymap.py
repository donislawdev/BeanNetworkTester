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

The root's binding comes LAST, though: Tk runs a widget's class bindings first, and
some of them act on these very chords - an Entry's Ctrl+T swaps two letters, a
Text's Ctrl+Enter and Ctrl+O insert a line, and on X11 Ctrl+E moves the caret
(measured 2026-12-02 on real Tk 9.0 / Windows and 8.6 / X11,
``internal_tools/sondy/2026-12-02-global-hotkeys/probe_entry_class_keys.py``). So the
same chords are bound once more on a tag of our own, ``TAG``, put AHEAD of the class
tag of every widget in the main window - each one as it is mapped - and that binding
answers "break": the class never sees a chord that is a shortcut. One Tcl command
serves every chord (``_COMMAND``), so taking a chord back is ``unbind_class`` alone.
"""
from tkinter import Misc, TclError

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
    "mark_bug": lambda app: app.mark_bug(),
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


TAG = "BntShortcuts"


def _claim(root, widget):
    """Put ``TAG`` ahead of the class tag of ``widget``, a widget of the main window."""
    if not isinstance(widget, Misc):          # a widget made in Tcl alone: none here
        return
    with crashlog.quiet("gui.keymap"):
        if str(widget.winfo_toplevel()) != str(root):
            return                            # Settings, a dialog: their keys are theirs
        tags = widget.bindtags()
        if TAG not in tags:
            widget.bindtags(tags[:1] + (TAG,) + tuple(tags[1:]))


def _claim_all(root):
    pending = list(root.winfo_children())
    while pending:
        widget = pending.pop()
        _claim(root, widget)
        pending.extend(widget.winfo_children())


def _tag_command(app):
    """The one Tcl command the tag's bindings call, made once per root."""
    root = app.root
    command = getattr(root, "_bnt_keymap_cmd", None)
    if command is None:
        command = root.register(lambda action_id: _fire(app, action_id))
        root._bnt_keymap_cmd = command
        # every widget mapped from now on - a page built late, a rebuild - too
        root.bind("<Map>", lambda e: _claim(root, e.widget), add="+")
    return command


def bind(app):
    root = app.root
    # Kept on the root it was bound on, as a tooltip is kept on its widget: the
    # App is on the class-size ratchet (tests/test_code_shape.py).
    for sequence, funcid in getattr(root, "_bnt_keymap", ()):
        with crashlog.quiet("gui.keymap"):
            root.unbind(sequence, funcid)
            root.unbind_class(TAG, sequence)
    command = _tag_command(app)
    bound = []
    for action_id, text in chords(app).items():
        for sequence in hotkeys.tk_sequences(hotkeys.parse(text) if text else None):
            try:
                funcid = root.bind(sequence, lambda e, a=action_id: _fire(app, a))
                root.bind_class(TAG, sequence,
                                f'if {{"[{command} {action_id}]" == "break"}} break')
            except TclError as _exc:
                # insurance: tk_sequences spells keysyms per platform already
                crashlog.note(_exc, "gui.keymap")
                continue
            bound.append((sequence, funcid))
        advertise(app, action_id, text)
    root._bnt_keymap = bound
    _claim_all(root)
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
