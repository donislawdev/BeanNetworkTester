"""The Settings rows that record a keyboard shortcut (preferences of kind SHORTCUT).

Click a box and press the keys. The chord is read from the key press
(``hotkeys.from_event``), checked by ``hotkeys.check_window`` and refused, with the
reason under the rows, when it cannot be a shortcut or another action has it.
Backspace or Delete alone removes the shortcut, Escape keeps the one it had, and Tab
or Shift+Tab alone still move to the next control: a recorder that swallowed Tab
would trap anyone using the keyboard.

A recorded chord is live at once: ``keymap.bind`` re-binds the main window and
re-words its tooltips. Recording cannot set anything off by itself - the boxes are
in the Settings window, whose widgets do not carry the main window in their
bindtags, so pressing Ctrl+E here records Ctrl+E instead of starting a session.
"""
import tkinter as tk
from tkinter import ttk

from .. import hotkeys
from ..i18n import T
from . import dialogs, keymap
from .labels import wrapping_label
from .prefs import PREFS_BY_KEY
from .theme import CARD_WRAP_PAD, space
from .tooltip import add_tooltip

# Left to Tk's focus traversal rather than recorded.
_TRAVERSAL = {((), "Tab"), (("Shift",), "Tab")}
_REMOVE = {"Backspace", "Delete"}


def message(exc):
    """The sentence for a refused chord (``hotkeys.ChordError``)."""
    detail = dict(exc.detail)
    if "use" in detail:
        detail["use"] = T("shortcuts.use_" + detail["use"])
    return T("shortcuts.err_" + exc.reason, **detail)


class ShortcutRows:
    """One card of shortcut boxes for the preference ``keys`` of a Settings group.

    The window's shortcuts as they are; ``gui/global_rows.py`` is the same card for
    the shortcuts that work from any program, through the four hooks below
    (``_header``, ``_extra``, ``_check``, ``_rebind``) - one recorder, two rule sets.
    """

    HINT = "prefs.shortcuts_hint"

    def __init__(self, window, card, keys):
        self.window = window
        self.app = window.app
        self.keys = tuple(keys)
        self.vars = {}
        self.entries = {}
        self._header(card)
        grid = ttk.Frame(card, style="Card.TFrame")
        grid.pack(fill="x")
        for row, key in enumerate(self.keys):
            pref = PREFS_BY_KEY[key]
            label = ttk.Label(grid, text=T(pref.label), style="Card.TLabel")
            label.grid(row=row, column=0, sticky="w", padx=(0, space("inline")),
                       pady=(0, space("row")))
            var = tk.StringVar(value=self._shown(key))
            # A NORMAL entry, not "readonly": this theme paints a readonly one grey,
            # and a box that looks switched off is not one anybody clicks (owner,
            # 2026-12-02). Nothing can be typed into it all the same - every key
            # goes through on_key, which answers "break" - and pasting is refused.
            entry = ttk.Entry(grid, textvariable=var, width=pref.width)
            entry.grid(row=row, column=1, sticky="w", pady=(0, space("row")))
            entry.bind("<FocusIn>", lambda e, k=key: self.vars[k].set(
                T("prefs.shortcut_press")), add="+")
            entry.bind("<FocusOut>", lambda e, k=key: self._show(k), add="+")
            entry.bind("<KeyPress>", lambda e, k=key: self.on_key(k, e))
            for sequence in ("<<Paste>>", "<<Cut>>", "<<Clear>>", "<Button-2>"):
                entry.bind(sequence, lambda e: "break")
            add_tooltip(entry, pref.tip)
            add_tooltip(label, pref.tip)
            self.vars[key] = var
            self.entries[key] = entry
            self._extra(grid, row, key)
        self.restore = ttk.Button(card, text=T("prefs.shortcuts_restore"),
                                  command=self.restore_defaults)
        self.restore.pack(anchor="w", pady=(space("row"), 0))
        add_tooltip(self.restore, "tips.shortcuts_restore")
        # Packed only while it says something, above the button (as the pref
        # groups' own error line is).
        self.error = wrapping_label(card, "", style="Bad.TLabel", pad=CARD_WRAP_PAD)

    # -- the hooks ----------------------------------------------------------- #
    def _header(self, card):
        wrapping_label(card, T(self.HINT), style="Hint.TLabel",
                       pad=CARD_WRAP_PAD).pack(fill="x", pady=(0, space("row")))

    def _extra(self, grid, row, key):
        """Anything a row carries after its box (nothing, here)."""

    def _check(self, key, chord):
        """Raise ``hotkeys.ChordError`` unless ``chord`` may be ``key``'s."""
        hotkeys.check_window(chord)
        text = chord.text()
        self._check_free(key, text)
        # A chord a shortcut from any program holds never reaches the window - the
        # system hands it to that one first. Refused whether those are on or not,
        # so turning them on later cannot take a window shortcut away; the global
        # card refuses the other way round (global_rows._check).
        for action in hotkeys.GLOBAL_ACTIONS:
            if self.app.pref(hotkeys.global_pref_key(action.id)) == text:
                raise hotkeys.ChordError("taken_by", chord=text, action=T(action.label))

    def _rebind(self):
        keymap.bind(self.app)

    # -- the recorder ---------------------------------------------------------- #
    def _shown(self, key):
        return self.app.pref(key) or T("prefs.shortcut_none")

    def _show(self, key):
        self.vars[key].set(self._shown(key))

    def on_key(self, key, event):
        """One key press in the box of ``key``: record it, refuse it, or let it by."""
        try:
            chord = hotkeys.from_event(event.state, event.keysym)
            if chord is None:                       # a modifier on its own: wait
                return "break"
            if (chord.mods, chord.key) in _TRAVERSAL:
                return None
            if not chord.mods and chord.key == "Escape":
                self._done()
                return "break"
            text = "" if not chord.mods and chord.key in _REMOVE else chord.text()
            if text:
                self._check(key, chord)
        except hotkeys.ChordError as exc:
            self._say(message(exc))
            return "break"
        self._store(key, text)
        self._done()
        return "break"

    def _check_free(self, key, text):
        for other in self.keys:
            if other != key and self.app.pref(other) == text:
                raise hotkeys.ChordError("taken_by", chord=text,
                                         action=T(PREFS_BY_KEY[other].label))

    def _store(self, key, text):
        self.window._store(key, text)
        self._show(key)
        self._rebind()
        self._say("")

    def _done(self):
        """Leave the box, so the next key press is not recorded by accident."""
        self.window.win.focus_set()

    def _say(self, text):
        self.error.config(text=text)
        if text and not self.error.winfo_ismapped():
            self.error.pack(fill="x", pady=(space("tight"), 0), before=self.restore)
        elif not text:
            self.error.pack_forget()

    def restore_defaults(self):
        changed = [key for key in self.keys if self.app.pref(key) != PREFS_BY_KEY[key].default]
        # Shortcuts the person set are theirs: asked before they are replaced, and
        # nothing to ask when every one is the default already.
        if changed and not dialogs.ask_yes_no(self.window.win, T("shortcuts.restore_title"),
                                              T("shortcuts.restore_ask"), careful=True):
            return
        for key in self.keys:
            self.window._store(key, PREFS_BY_KEY[key].default)
            self._show(key)
        self._rebind()
        self._say("")
