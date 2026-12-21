"""The path ladder window (``ladder.py``): the addresses a call can be reached at, the
steps they make, and "Save and use..." - which writes the scenario file and makes it
the one START plays, as "Load scenario..." does.

The fields are filled in from what the window already knows: the addresses the
Connections page saw a call check (the ICE labels LAN, NAT and TURN) and the public
address the NAT and STUN tool found. Nothing is asked of the network to fill them.
"""
import os
import tkinter as tk
from tkinter import filedialog, ttk

from .. import adapters, crashlog, jsonfile, ladder, paths
from ..i18n import T
from ..utils import canonical_ip
from . import dialogs, session_repro
from .theme import CHARS, space, wrap
from .toolbox import nat as nat_tool
from .toolbox.base import Poller, job

# The file "Save and use..." offers, in the data folder the first time.
FILE_NAME = "path-ladder.json"
# The three address fields: (name, label key) - ``ladder`` names the same keys.
ADDRESS_FIELDS = (("peer", ladder.PEER), ("public", ladder.PUBLIC), ("turn", ladder.RELAY))
_LAST_FOLDER = {"path": ""}


def _gateways():
    """Runs on the worker: this computer's routers (default gateways), canonical."""
    if not adapters.supported():
        return frozenset()
    found = set()
    for adapter in adapters.read().adapters:
        for gateway in adapter.gateways:
            address = canonical_ip(str(gateway).split("%", 1)[0])
            if address is not None:
                found.add(address)
    return frozenset(found)


def _prefill(app):
    """``(peer, public, turn)`` text from the Connections page and the NAT tool - or
    empty fields when reading them fails: the window must open either way."""
    try:
        rows = app.engine.connections_snapshot(limit=None)
        return ladder.suggestions(rows, nat_tool.public_address_found(app))
    except Exception as exc:
        crashlog.note(exc, "gui.ladder")
        return ("", "", "")


def _typed(value, field):
    """The addresses in one field as far as they read, for the router warning; a
    field that does not read yet warns about nothing (the problem line says why)."""
    try:
        return ladder.addresses(value, field)
    except ladder.LadderError:
        return []


def _save(win, steps):
    """Ask where, write the scenario there; the path, or "" (cancelled or failed -
    a failure is said in a dialog and the ladder window stays open)."""
    folder = _LAST_FOLDER["path"] or paths.user_data_dir()
    path = filedialog.asksaveasfilename(
        parent=win, title=T("dialogs.save_ladder"), initialdir=folder,
        initialfile=FILE_NAME, defaultextension=".json",
        filetypes=[("JSON", "*.json"), (T("dialogs.all_files"), "*.*")])
    if not path:
        return ""
    problem = jsonfile.write_json(path, ladder.scenario(steps))
    if problem is not None:
        dialogs.show_error(win, T("log.error"), f"{T('dialogs.ladder_not_saved')}: {problem}")
        return ""
    paths.hand_back(path)                   # a window run with sudo: the file stays theirs
    _LAST_FOLDER["path"] = os.path.dirname(path)
    return path


def open_ladder(app):
    """The window; on "Save and use..." the saved ladder becomes the session's scenario."""
    filled = _prefill(app)
    path = dialogs.modal(app.root, T("dialogs.path_ladder"),
                         lambda win, body, close: _build(app, win, body, close, filled))
    if not path:
        return
    try:
        session_repro.adopt_scenario(app, path)
    except (OSError, ValueError) as exc:    # the file, or what it says (jsonfile.load_json)
        dialogs.show_error(app.root, T("log.error"),
                           f"{T('dialogs.scenario_not_loaded')}: {exc}")


def _note(body, key, gap):
    """A muted line that explains, ``gap`` (a spacing token) under what is above it."""
    ttk.Label(body, text=T(key), style="Muted.TLabel", wraplength=wrap("dialog"),
              justify="left").pack(anchor="w", pady=(space(gap), 0))


def _build(app, win, body, close, filled):
    ttk.Label(body, text=T("ladder.intro"), wraplength=wrap("dialog"),
              justify="left").pack(anchor="w")
    if any(filled):
        _note(body, "ladder.filled", "row")
    grid = ttk.Frame(body)
    grid.pack(fill="x", pady=(space("row"), 0))
    grid.columnconfigure(1, weight=1)
    values = {}
    entries = []
    for row, ((name, label), text) in enumerate(zip(ADDRESS_FIELDS, filled, strict=True)):
        values[name] = tk.StringVar(value=text)
        ttk.Label(grid, text=T(label)).grid(row=row, column=0, sticky="w",
                                            padx=(0, space("inline")), pady=space("hair"))
        entry = ttk.Entry(grid, textvariable=values[name], width=CHARS["addresses"])
        entry.grid(row=row, column=1, sticky="ew", pady=space("hair"))
        entries.append(entry)
    values["hold"] = tk.StringVar(value=str(ladder.HOLD_DEFAULT))
    ttk.Label(grid, text=T("ladder.hold")).grid(row=len(ADDRESS_FIELDS), column=0,
                                                sticky="w", padx=(0, space("inline")),
                                                pady=space("hair"))
    hold = ttk.Entry(grid, textvariable=values["hold"], width=CHARS["seconds"])
    hold.grid(row=len(ADDRESS_FIELDS), column=1, sticky="w", pady=space("hair"))
    _note(body, "ladder.addresses_hint", "tight")
    _note(body, "ladder.takes_block", "row")
    ttk.Label(body, text=T("ladder.steps")).pack(anchor="w", pady=(space("row"), 0))
    # The steps, or - in the same place - why there are none: the person looks at
    # the steps while typing, so the problem appears where they are looking.
    preview = ttk.Label(body, text="", wraplength=wrap("dialog"), justify="left")
    preview.pack(anchor="w", pady=(space("tight"), 0))
    # Packed only while it says something: an empty label still takes a line.
    warning = ttk.Label(body, text="", style="Status.Warn.TLabel",
                        wraplength=wrap("dialog"), justify="left")

    bar = ttk.Frame(body)
    bar.pack(fill="x", pady=(space("bar"), 0))
    cancel = ttk.Button(bar, text=T("buttons.cancel"), command=lambda: close(None))
    cancel.pack(side="right")
    planned = {"steps": None}

    def save():
        if planned["steps"] is None:
            return
        path = _save(win, planned["steps"])
        if path:
            close(path)

    accept = ttk.Button(bar, text=T("buttons.save_and_use"), style="Accent.TButton",
                        command=save)
    accept.pack(side="right", padx=(0, space("inline")))

    routers = {"known": frozenset()}

    def refresh(*_):
        try:
            steps = ladder.rungs(values["peer"].get(), values["public"].get(),
                                 values["turn"].get(), values["hold"].get())
            planned["steps"] = steps
            preview.config(text="\n".join(ladder.lines(steps)), style="TLabel")
            accept.state(["!disabled"])
        except ladder.LadderError as exc:
            planned["steps"] = None
            preview.config(text=str(exc), style="Status.Bad.TLabel")
            accept.state(["disabled"])
        typed = [a for name, field in ADDRESS_FIELDS for a in _typed(values[name].get(), field)]
        hit = next((a for a in typed if a in routers["known"]), None)
        if hit:
            warning.config(text=T("ladder.gateway", value=hit))
            warning.pack(anchor="w", pady=(space("tight"), 0), before=bar)
        else:
            warning.pack_forget()

    # On every key, as the other typed fields of the window are (gui/form.py, the
    # connection search, the Tools tab): the steps are a few lines to rebuild.
    for entry in (*entries, hold):
        entry.bind("<KeyRelease>", refresh, add="+")
    refresh()
    _watch_routers(app, win, routers, refresh)
    focus = entries[0] if not values["peer"].get() else accept
    return [cancel, accept], accept, focus


def _watch_routers(app, win, routers, refresh):
    """Read this computer's routers on the worker and warn when one is typed. The
    adapter list takes ~20 ms here (measured 2026-12-21) and more elsewhere, and
    ``adapters.read`` says it runs on a worker: the window opens without waiting."""
    work = job(app, "ladder")
    alive = {"open": True}

    def arrived(outcome):
        if alive["open"] and not outcome.error and outcome.value is not None:
            routers["known"] = outcome.value
            with crashlog.quiet("gui.ladder"):
                refresh()

    poller = Poller(win, work, arrived)

    def gone(event):
        if event.widget is win:
            alive["open"] = False
            poller.cancel()

    win.bind("<Destroy>", gone, add="+")
    work.run("gateways", _gateways)
    poller.start()
