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
import sys
import tkinter as tk
from tkinter import ttk

from .. import hotkeys
from ..globalkeys import common
from ..i18n import T
from . import dialogs, global_shortcuts, profile_actions
from .labels import wrapping_label
from .prefs import PREFS_BY_KEY
from .shortcut_rows import ShortcutRows
from .theme import CARD_WRAP_PAD, popdown_height, space, unhighlight_combobox, wrap
from .tooltip import add_tooltip

_ACTION_OF = {hotkeys.global_pref_key(a.id): a.id for a in hotkeys.GLOBAL_ACTIONS}
_STATUS = {common.OK: ("shortcuts.status_ok", "Hint.TLabel"),
           common.TAKEN: ("shortcuts.status_taken", "Bad.TLabel"),
           common.FAILED: ("shortcuts.status_failed", "Bad.TLabel"),
           common.UNAVAILABLE: ("shortcuts.status_unavailable", "Bad.TLabel"),
           common.PENDING: ("shortcuts.status_pending", "Hint.TLabel")}
# FAILED answers a person can act on, by what the Linux helper put in ``detail``.
_FAILED_BECAUSE = {common.NEEDS_ENTRY: "shortcuts.status_needs_entry",
                   common.NOT_GIVEN: "shortcuts.status_not_given",
                   common.CANCELLED: "shortcuts.status_cancelled",
                   common.STOPPED: "shortcuts.status_stopped"}


def status_words(result):
    """``(i18n key, style)`` for one ``globalkeys.Registration``."""
    if result.status == common.OK and result.detail:
        # Under Wayland the desktop's own words for the chord it gave, which may
        # not be the one offered - and "given" is all the portal ever says.
        return "shortcuts.status_given", "Hint.TLabel"
    if result.status == common.FAILED and result.detail in _FAILED_BECAUSE:
        return _FAILED_BECAUSE[result.detail], "Bad.TLabel"
    return _STATUS.get(result.status, _STATUS[common.FAILED])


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
        box.pack(anchor="w", pady=(0, space("tight")))
        add_tooltip(box, "tips.global_enabled")
        self.enabled = var
        # The Settings window re-reads its switches every tick (SettingsWindow.refresh).
        self.window._pref_vars[global_shortcuts.ENABLED] = var
        super()._header(card)
        if sys.platform.startswith("linux"):
            # What turning the switch on does under Wayland, said before it is turned
            # on: that is what makes the menu entry the person's choice.
            wrapping_label(card, T("prefs.global_hint_linux"), style="Hint.TLabel",
                           pad=CARD_WRAP_PAD).pack(fill="x", pady=(0, space("row")))

    def _extra(self, grid, row, key):
        action = _ACTION_OF[key]
        cell = ttk.Frame(grid, style="Card.TFrame")
        cell.grid(row=row, column=2, sticky="w", padx=(space("inline"), 0),
                  pady=(0, space("row")))
        if action in hotkeys.PROFILE_SLOTS:
            self._profile_box(cell, action)
        # Under a profile row's box, not beside it: after two boxes the answer ran
        # past the window's edge on Linux, whose font is wider (GNOME, 2026-12-02).
        # And it wraps: the longest answer is wider than one column.
        label = ttk.Label(cell, style="Hint.TLabel", wraplength=wrap("status"))
        label.pack(anchor="w")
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
        on = bool(self.enabled.get())
        self.window._store(global_shortcuts.ENABLED, on)
        self._rebind()
        if not on:
            global_shortcuts.forget_menu_entry(self.app, lambda: dialogs.ask_yes_no(
                self.window.win, T("shortcuts.entry_title"), T("shortcuts.entry_remove")))

    def _profile_box(self, cell, slot):
        pref = PREFS_BY_KEY[hotkeys.profile_pref_key(slot)]
        current = self.app.pref(pref.key)
        var = tk.StringVar(value=profile_actions.label(current)
                           if profile_actions.exists(self.app, current) else "")
        names = profile_actions.names(self.app)
        box = ttk.Combobox(cell, textvariable=var, values=names, state="readonly",
                           width=pref.width, height=popdown_height(names))
        # the person's own profiles change while Settings is open
        box.configure(postcommand=lambda b=box: b.configure(
            values=profile_actions.names(self.app)))
        box.pack(anchor="w")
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
        actions = {action.id: action for action in hotkeys.GLOBAL_ACTIONS}
        for action, label in self.status.items():
            text, style = "", "Hint.TLabel"
            result = results.get(action)
            if result is not None:
                key, style = status_words(result)
                text = T(key, detail=result.detail)
            elif on and action in hotkeys.PROFILE_SLOTS and self.app.pref(
                    hotkeys.global_pref_key(action)):
                text = T("shortcuts.status_needs_profile")
            elif on and (other := global_shortcuts.gives_way(self.app, actions[action])):
                text, style = T("shortcuts.err_taken_by", chord=self.app.pref(other),
                                action=T(PREFS_BY_KEY[other].label)), "Bad.TLabel"
            if label.cget("text") != text:
                label.config(text=text, style=style)
