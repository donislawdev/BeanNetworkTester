"""The Settings card of AI assistants over MCP (``beantester/mcp/``).

Two switches, both off until the person turns them on: "read and plan", and "run
tests and network checks", which counts only while the first is on and is greyed
out until then. Turning the first off turns the second off too, so turning it back
on later never brings back, unasked, the power to run tests.

Below them, what to add to an assistant app so it can start this program: pick
the app, copy the text, paste it where the line under it says. The text is built
by ``mcp/connect.py`` (no tkinter there, so it is tested without a window); this
card only shows it.
"""
import tkinter as tk
from tkinter import ttk

from ..i18n import T
from ..mcp import connect, gate
from .clipboard import copy_confirmed
from .labels import wrapping_label
from .prefs import PREFS_BY_KEY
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
        wrapping_label(card, T("prefs.mcp_hint"), style="Hint.TLabel",
                       pad=CARD_WRAP_PAD).pack(fill="x", pady=(0, space("row")))

        row = ttk.Frame(card, style="Card.TFrame")
        row.pack(fill="x", pady=(0, space("tight")))
        ttk.Label(row, text=T("prefs.mcp_client"), style="Card.TLabel").pack(
            side="left", padx=(0, space("tight")))
        names = [client_name(client) for client in connect.CLIENTS]
        self.client = tk.StringVar(value=names[0])
        box = ttk.Combobox(row, textvariable=self.client, values=names, state="readonly",
                           width=CHARS["assistant_app"], height=popdown_height(names))
        box.pack(side="left")
        box.bind("<<ComboboxSelected>>", self._pick, add="+")
        add_tooltip(box, "tips.mcp_client")
        copy = ttk.Button(row, text=T("prefs.mcp_copy"), command=self.copy)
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
        var = tk.BooleanVar(value=bool(self.app.pref(key)))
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
        self.window._store(gate.READ, on)
        if not on and self.app.pref(gate.ACT):
            self.act.set(False)
            self.window._store(gate.ACT, False)
        self.refresh()

    def _toggle_act(self):
        self.window._store(gate.ACT, bool(self.act.get()))

    def refresh(self):
        """Grey the second switch out while the first is off."""
        state = "!disabled" if self.app.pref(gate.READ) else "disabled"
        self.boxes[gate.ACT].state([state])
