"""The Settings card of AI assistants over MCP (``beantester/mcp/``).

Two switches, both off until the person turns them on: "read and plan", and "run
tests and network checks", which counts only while the first is on and is greyed
out until then. Turning the first off turns the second off too, so turning it back
on later never brings back, unasked, the power to run tests.

The switches show what the server reads, not what was asked for: after every
change the card reads the file back through ``mcp/gate.py``, and when the change
did not reach it (a write that failed, a broken file that is never saved over)
the switches go back to what assistant apps see, with a line saying why.

Under them, whether assistant apps can reach THIS window to run their tests in
it (``gui/assistant_link.py`` opens that channel while both switches are on), and
when they cannot, why.

Below them, what to add to an assistant app so it can start this program: pick
the app, copy the text, paste it where the line under it says. The text is built
by ``mcp/connect.py`` (no tkinter there, so it is tested without a window); this
card only shows it.
"""
import tkinter as tk
from tkinter import ttk

from ..i18n import T
from ..mcp import connect, gate
from . import assistant_link
from .clipboard import copy_confirmed
from .labels import first_gives_way, wrapping_label
from .prefs import PREFS_BY_KEY, ui_key
from .theme import CARD_WRAP_PAD, CHARS, popdown_height, space, unhighlight_combobox
from .tooltip import add_tooltip

GROUP = "prefs.group_assistants"


def client_name(client):
    """The name the list shows: the product's own, or "Other app" in the window's language."""
    return client.name or T("prefs.mcp_other")


class AssistantRows:
    def __init__(self, window, card):
        self.window = window
        self.app = window.app
        self.argv = connect.server_argv()
        self.boxes = {}
        self.read = self._switch(card, gate.READ, self._toggle_read)
        self.act = self._switch(card, gate.ACT, self._toggle_act)
        # Packed only while a change could not be saved (``_apply``).
        self.unsaved = wrapping_label(card, "", style="Bad.TLabel", pad=CARD_WRAP_PAD)
        # Packed while both switches are on: can assistant apps reach this window?
        self.reach = wrapping_label(card, "", style="Hint.TLabel", pad=CARD_WRAP_PAD)
        self.hint = wrapping_label(card, T("prefs.mcp_hint"), style="Hint.TLabel",
                                   pad=CARD_WRAP_PAD)
        self.hint.pack(fill="x", pady=(0, space("row")))
        self._say(assistant_link.card_text(self.app), self.reach)

        row = ttk.Frame(card, style="Card.TFrame")
        row.pack(fill="x", pady=(0, space("tight")))
        fields, buttons = first_gives_way(row, "Card.TFrame")
        ttk.Label(fields, text=T("prefs.mcp_client"), style="Card.TLabel").pack(
            side="left", padx=(0, space("tight")))
        names = [client_name(client) for client in connect.CLIENTS]
        self.client = tk.StringVar(value=names[0])
        box = ttk.Combobox(fields, textvariable=self.client, values=names, state="readonly",
                           width=CHARS["assistant_app"], height=popdown_height(names))
        box.pack(side="left")
        box.bind("<<ComboboxSelected>>", self._pick, add="+")
        add_tooltip(box, "tips.mcp_client")
        copy = ttk.Button(buttons, text=T("prefs.mcp_copy"), command=self.copy)
        copy.pack(side="left", padx=(space("inline"), 0))
        add_tooltip(copy, "tips.mcp_copy")

        self.code = wrapping_label(card, "", style="Code.TLabel", pad=CARD_WRAP_PAD)
        self.code.pack(fill="x", pady=(0, space("tight")))
        self.where = wrapping_label(card, "", style="Hint.TLabel", pad=CARD_WRAP_PAD)
        self.where.pack(fill="x")
        self.show()
        self.refresh()

    def _switch(self, card, key, command):
        pref = PREFS_BY_KEY[key]
        var = tk.BooleanVar(value=self.app.pref(key))
        box = ttk.Checkbutton(card, text=T(pref.label), variable=var, command=command)
        box.pack(anchor="w", pady=(0, space("tight")))
        add_tooltip(box, pref.tip)
        # The Settings window re-reads its switches every tick (SettingsWindow.refresh).
        self.window._pref_vars[key] = var
        self.boxes[key] = box
        return var

    def chosen(self):
        """The app the list shows, ``connect.CLIENTS``' first when nothing matches."""
        picked = self.client.get()
        for client in connect.CLIENTS:
            if client_name(client) == picked:
                return client
        return connect.CLIENTS[0]

    def text(self):
        return connect.snippet(self.chosen().id, self.argv)

    def show(self):
        self.code.config(text=self.text())
        self.where.config(text=T(self.chosen().where))

    def _pick(self, event):
        unhighlight_combobox(event)
        self.show()

    def copy(self):
        client = self.chosen()
        copy_confirmed(self.app, self.text(),
                       T("prefs.mcp_copied", app=client_name(client)), "gui.assistant_rows")

    def _toggle_read(self):
        on = bool(self.read.get())
        changes = [(gate.READ, on)]
        if not on and self.app.pref(gate.ACT):
            self.act.set(False)
            changes.append((gate.ACT, False))
        self._apply(changes)
        self.refresh()

    def _toggle_act(self):
        self._apply([(gate.ACT, bool(self.act.get()))])

    def _apply(self, changes):
        """Store the switches in ONE write, then show what the server will read.

        One write because the file is replaced whole: turning "read" off takes
        "run tests" with it, and two writes could leave either half alone on disk.
        """
        for key, value in changes[:-1]:
            self.app.ui.set(ui_key(key), value)
        self.window._store(*changes[-1])
        levels = gate.read_levels(self.app.ui.path)
        seen = {gate.READ: levels.read, gate.ACT: levels.act}
        for key, var in ((gate.READ, self.read), (gate.ACT, self.act)):
            if self.app.pref(key) != seen[key]:
                # Back to the truth, in memory too: the Settings window re-reads
                # the switches from ``App.pref`` on every tick.
                self.app.ui.set(ui_key(key), seen[key])
                var.set(seen[key])
        if any(seen[key] != value for key, value in changes):
            why = levels.problem or self.app.ui.problem or self.app.ui.path
            self._say(T("prefs.mcp_not_saved", problem=why))
        else:
            self._say("")
        # What the switches allow now, the window channel included (a switch turned
        # off closes it and stops an assistant's test in this window).
        assistant_link.sync(self.app)
        self._say(assistant_link.card_text(self.app), self.reach)

    def _say(self, text, label=None):
        """Show a line under the switches (``unsaved`` unless ``label`` is given), or
        take it away for ``""``."""
        label = self.unsaved if label is None else label
        label.config(text=text)
        if text and not label.winfo_ismapped():
            label.pack(fill="x", pady=(0, space("tight")), before=self.hint)
        elif not text:
            label.pack_forget()

    def refresh(self):
        """Grey the second switch out while the first is off."""
        state = "!disabled" if self.app.pref(gate.READ) else "disabled"
        self.boxes[gate.ACT].state([state])
