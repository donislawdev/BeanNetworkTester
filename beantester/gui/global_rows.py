"""The Settings card of the shortcuts that work from any program (issue #311).

The window-shortcut recorder (``ShortcutRows``) with what this kind needs on top:

* a switch above the rows - off by default, because each chord is taken from every
  other program while this one runs;
* the stricter rule of ``hotkeys.check_global`` (two of Ctrl, Alt and Shift), and a
  chord that one of the WINDOW's shortcuts already has is refused too: registered
  globally, it would never reach that shortcut again;
* for each profile slot, which profile it switches to;
* after each row, what the system said: it works, another program has it, or the
  system refused it. That is the only place the person can learn that a chord they
  picked will never fire, so it is re-read on every tick of the Settings window.
"""
import tkinter as tk
from tkinter import ttk

from .. import globalkeys, hotkeys
from ..i18n import T
from . import global_shortcuts, profile_actions
from .prefs import PREFS_BY_KEY
from .scaling import scaled
from .shortcut_rows import ShortcutRows
from .theme import popdown_height, unhighlight_combobox
from .tooltip import add_tooltip

_ACTION_OF = {hotkeys.global_pref_key(a.id): a.id for a in hotkeys.GLOBAL_ACTIONS}
_STATUS = {globalkeys.OK: ("shortcuts.status_ok", "Hint.TLabel"),
           globalkeys.TAKEN: ("shortcuts.status_taken", "Bad.TLabel"),
           globalkeys.FAILED: ("shortcuts.status_failed", "Bad.TLabel"),
           global_shortcuts.UNAVAILABLE: ("shortcuts.status_unavailable", "Bad.TLabel")}


class GlobalRows(ShortcutRows):
    HINT = "prefs.global_hint"

    def __init__(self, window, card, keys):
        self.status = {}
        self.profiles = {}
        chords = [k for k in keys if k in _ACTION_OF]
        super().__init__(window, card, chords)
        self.refresh()

    # -- ShortcutRows' hooks --------------------------------------------------- #
    def _header(self, card):
        var = tk.BooleanVar(value=bool(self.app.pref(global_shortcuts.ENABLED)))
        box = ttk.Checkbutton(card, text=T("prefs.global_enabled"), variable=var,
                              command=self._toggle)
        box.pack(anchor="w", pady=(0, scaled(4)))
        add_tooltip(box, "tips.global_enabled")
        self.enabled = var
        # The Settings window re-reads its switches every tick (SettingsWindow.refresh).
        self.window._pref_vars[global_shortcuts.ENABLED] = var
        super()._header(card)

    def _extra(self, grid, row, key):
        action = _ACTION_OF[key]
        column = 2
        if action in hotkeys.PROFILE_SLOTS:
            self._profile_box(grid, row, action)
            column = 3
        # Wraps rather than runs past the window's edge: the longest answer ("another
        # program has this combination") is wider than what a profile row leaves.
        label = ttk.Label(grid, style="Hint.TLabel", wraplength=scaled(170))
        label.grid(row=row, column=column, sticky="w", padx=(scaled(8), 0),
                   pady=(0, scaled(5)))
        self.status[action] = label

    def _check(self, key, chord):
        hotkeys.check_global(chord)
        text = chord.text()
        self._check_free(key, text)
        mine = _ACTION_OF[key]
        for action in hotkeys.WINDOW_ACTIONS:
            if action.id != mine and self.app.pref(hotkeys.pref_key(action.id)) == text:
                raise hotkeys.ChordError("taken_by", chord=text, action=T(action.label))

    def _rebind(self):
        super()._rebind()                   # keymap.bind syncs the global chords too
        self.refresh()

    # -- what this card adds --------------------------------------------------- #
    def _toggle(self):
        self.window._store(global_shortcuts.ENABLED, bool(self.enabled.get()))
        self._rebind()

    def _profile_box(self, grid, row, slot):
        pref = PREFS_BY_KEY[hotkeys.profile_pref_key(slot)]
        current = self.app.pref(pref.key)
        var = tk.StringVar(value=profile_actions.label(current)
                           if profile_actions.exists(self.app, current) else "")
        names = profile_actions.names(self.app)
        box = ttk.Combobox(grid, textvariable=var, values=names, state="readonly",
                           width=pref.width, height=popdown_height(names))
        # the person's own profiles change while Settings is open
        box.configure(postcommand=lambda b=box: b.configure(
            values=profile_actions.names(self.app)))
        box.grid(row=row, column=2, sticky="w", padx=(scaled(8), 0), pady=(0, scaled(5)))
        box.bind("<<ComboboxSelected>>",
                 lambda e, k=pref.key, v=var: self._pick_profile(e, k, v), add="+")
        add_tooltip(box, pref.tip)
        self.profiles[slot] = var

    def _pick_profile(self, event, key, var):
        unhighlight_combobox(event)
        self.window._store(key, profile_actions.key_for(self.app, var.get()))
        self._rebind()

    def refresh(self):
        """Say, after each row, what the system made of its chord."""
        results = global_shortcuts.results(self.app)
        on = bool(self.app.pref(global_shortcuts.ENABLED))
        for action, label in self.status.items():
            text, style = "", "Hint.TLabel"
            result = results.get(action)
            if result is not None:
                key, style = _STATUS.get(result.status, _STATUS[globalkeys.FAILED])
                text = T(key, detail=result.detail)
            elif on and action in hotkeys.PROFILE_SLOTS and self.app.pref(
                    hotkeys.global_pref_key(action)):
                text = T("shortcuts.status_needs_profile")
            if label.cget("text") != text:
                label.config(text=text, style=style)
