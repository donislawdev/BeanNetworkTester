"""Tools tab: what else is in this network? Computed in ``nettools/devices.py``.

Pick one of this computer's networks and press Scan. Each device is a row: the name the
person gave it or the one the network knows, its address, who made it, whether it answers
ping. What the scan before knew stays on this computer (``nettools/devicebook.py``), so a
device never seen here before is marked, and one that does not answer now is still listed
with the time it was last seen.

The networks are read when the tab is first looked at and each time the list is opened: a
laptop changes its Wi-Fi while the window is open.
"""
import time
import tkinter as tk
from tkinter import ttk
from typing import NamedTuple

from ... import makers
from ...i18n import T
from ...nettools import devicebook, devices
from .. import csv_export, dialogs
from ..table_menu import CopyEntries, popup
from ..theme import CHARS, DEVICE_COLORS, ROWS, popdown_height, popdown_width, space, style_menu
from ..tooltip import add_tooltip
from ..widgets import make_room
from .base import on_screen
from .ping import offered as ping_offered, ping_from
from .portscan import scan_from
from .run import RUN, RunPanel

NETWORKS, RENAME, FORGET = "networks", "rename", "forget"
COLUMNS = {"name": "tools.devices.col.name", "address": "tools.devices.col.address",
           "state": "tools.devices.col.state", "maker": "tools.devices.col.maker",
           "rtt": "tools.devices.col.rtt", "mac": "tools.devices.col.mac"}
TIPS = {column: f"tips.tools_devices_col_{column}" for column in COLUMNS}
MIN_CHARS = {"name": CHARS["device"], "address": CHARS["ipv4"], "maker": CHARS["maker"],
             "rtt": CHARS["ms"], "mac": CHARS["mac"], "state": CHARS["device_state"]}
# The row menu, after its copy entries and a line.
NAME_IT, PING_IT, SCAN_IT = range(CopyEntries.COUNT + 1, CopyEntries.COUNT + 4)


class Found(NamedTuple):
    """One scan and what the memory adds to it, made together on the worker."""
    scan: devices.Scan
    view: devicebook.View


def network_text(network):
    """"192.168.1.0/24 (Ethernet)": what a person can tell two networks apart by."""
    return T("tools.devices.network_named", network=network.network, adapter=network.adapter)


def maker_text(device):
    if device.maker or not makers.is_random(device.mac):
        return device.maker
    return T("tools.devices.random_mac")


def state_text(entry):
    """What the row is, in words: which of them the person is looking for depends on it."""
    said = []
    if entry.device.role:
        said.append(T(f"tools.devices.role.{entry.device.role}"))
    if entry.new:
        said.append(T("tools.devices.new"))
    if entry.device.more:
        said.append(T("tools.devices.more", n=entry.device.more))
    if not entry.here:
        said.append(T("tools.devices.away",
                      time=time.strftime("%Y-%m-%d %H:%M", time.localtime(entry.last))))
    return ", ".join(said)


def render(entry):
    device = entry.device
    return (entry.name, device.address, state_text(entry), maker_text(device),
            devices.ping_text(device), device.mac)


def tag_of(entry):
    return "away" if not entry.here else "new" if entry.new else ""


class DevicesPanel(RunPanel):
    ID = "devices"
    LABEL = "tools.devices.tab"
    START = "tools.portscan.scan"
    HELP = ("tools.devices.help_body", "tools.devices.help_rows", "tools.devices.help_memory",
            "tools.devices.help_sends")

    # -- building -------------------------------------------------------------- #
    def fields(self, bar):
        ttk.Label(bar, text=T("tools.devices.network")).pack(side="left")
        self.network = tk.StringVar(value="")
        self.box = ttk.Combobox(bar, textvariable=self.network, state="readonly",
                                postcommand=self._read_networks)
        self.box.pack(side="left", padx=(space("tight"), space("inline")))
        self.box.bind("<<ComboboxSelected>>", lambda _event: self._chose(), add="+")
        add_tooltip(self.box, "tips.tools_devices_network")
        self.choices.append(self.box)
        self._fill_box()

    def more(self, bar):
        self.with_answer.append(self.button(bar, "tools.common.export", "tips.tools_devices_export",
                                            self.export, side="right"))
        self.inputs.append(self.button(bar, "tools.devices.forget", "tips.tools_devices_forget",
                                       self.forget, side="right"))

    def tables(self):
        self.list = self.table("devices", COLUMNS, ROWS["table"], menu=False, min_chars=MIN_CHARS,
                               tips=TIPS, tags=DEVICE_COLORS, numeric=frozenset({"rtt"}),
                               empty_text="tools.devices.empty")
        make_room(self.list, {"state": [T("tools.devices.away", time="0000-00-00 00:00")],
                              "maker": [T("tools.devices.random_mac")]})
        self.menu = style_menu(tk.Menu(self.frame, tearoff=0))
        self.copying = CopyEntries(self.app, self.menu, self.list, "gui.toolbox.devices")
        self.menu.add_separator()
        self.menu.add_command(label=T("tools.devices.menu.name"), command=self.rename)
        self.menu.add_command(label=T("menu.ping_address"), command=lambda: self._open(ping_from))
        self.menu.add_command(label=T("tools.devices.menu.ports"), command=lambda: self._open(scan_from))
        self.list.bind_row_menu(self._show_menu)

    # -- the networks ------------------------------------------------------------ #
    def _networks(self):
        return self.job.value.get(NETWORKS) or ()

    def _chosen(self):
        """The network in the box; the first one when the one chosen before is gone."""
        listed = self._networks()
        wanted = self.memory.get("network", "")
        return next((n for n in listed if n.key == wanted), listed[0] if listed else None)

    def _chose(self):
        chosen = self.box.current()
        if 0 <= chosen < len(self._networks()):
            self.memory["network"] = self._networks()[chosen].key

    def _read_networks(self):
        if not self.job.busy():
            self.start(NETWORKS, devices.networks)

    def _fill_box(self):
        shown = [network_text(n) for n in self._networks()]
        self.box.config(values=shown, height=popdown_height(shown),
                        width=popdown_width(shown, CHARS["adapter"]))
        chosen = self._chosen()
        self.network.set(network_text(chosen) if chosen is not None else "")

    def refresh(self):
        if NETWORKS not in self.job.last and not self.job.busy() and on_screen(self.app, self.ID):
            self._read_networks()
        super().refresh()

    # -- a scan -------------------------------------------------------------------- #
    def _path(self):
        return devicebook.beside(self.app.ui.path)

    def may_run(self):
        return self._chosen() is not None

    def new_progress(self):
        return devices.Progress()

    def work(self):
        network, path = self._chosen(), self._path()

        def call(progress):
            scan = devices.scan(network, progress)
            return Found(scan, devicebook.remember(scan, path))
        return call

    def running_text(self, progress):
        if progress.naming:
            return T("tools.devices.naming", n=progress.found)
        return T("tools.devices.progress", made=progress.made, planned=progress.planned, n=progress.found)

    def show(self, answer):
        entries = answer.view.entries
        column = self.list.sort["col"]
        rows = devicebook.sort(entries, column, self.list.sort["reverse"]) if column else entries
        self.list.set_empty_text("tools.devices.empty")
        self.list.set_model(rows, render=render, key_of=lambda e: f"{e.device.address} {e.device.mac}",
                            tag_of=tag_of, keep_view=True)
        said, *notes = devices.conclusions(answer.scan)
        new = sum(entry.new for entry in entries)
        lines = [said] + ([("tools.devices.new_ones", {"n": new})] if new else [])
        if answer.view.first_scan and not answer.scan.stopped:
            notes.append(("tools.devices.first", {}))
        if answer.view.problem:
            notes.append(("tools.devices.memory_problem", {"error": answer.view.problem}))
        self.say(lines, notes=notes)

    def report(self, answer):
        return devices.report(answer.scan, {e.device.mac: e.own_name for e in answer.view.entries if e.own_name})

    def export(self):
        """"Save CSV": the rows on screen, in their order."""
        answer = self.answer()
        return answer and csv_export.export_devices(self.app, self.list.items, answer.scan.network.network)

    # -- the row menu ---------------------------------------------------------------- #
    def _entry(self):
        row = self.list.acting_row()
        return next((e for e in self.list.items if row is not None
                     and f"{e.device.address} {e.device.mac}" == row.key), None)

    def _show_menu(self, x_root, y_root):
        entry, idle = self._entry(), not self.job.busy()
        popup(self.menu, {**self.copying.allowed(),
                          NAME_IT: bool(entry and entry.device.mac) and idle,
                          PING_IT: entry is not None and ping_offered(entry.device.address),
                          SCAN_IT: entry is not None}, x_root, y_root, "gui.toolbox.devices")

    def _open(self, tool):
        entry = self._entry()
        if entry is not None:
            tool(self.app, entry.device.address)

    def rename(self):
        entry = self._entry()
        if entry is None or not entry.device.mac or self.job.busy():
            return
        name = dialogs.ask_string(self.app.root, T("tools.devices.name_title"),
                                  T("tools.devices.name_prompt", address=entry.device.address), entry.name)
        if name is None:
            return
        mac, path = entry.device.mac, self._path()
        name = devicebook.clean_name(name)
        self._change(lambda e: e._replace(own_name=name) if e.device.mac == mac else e)
        self.start(RENAME, lambda: devicebook.rename(mac, name, path))

    def forget(self):
        """Everything the tool remembers goes, after a yes. What this scan found stays on
        screen, without the names and the marks that came from the memory."""
        if self.job.busy() or not dialogs.ask_yes_no(
                self.app.root, T("tools.devices.forget_title"), T("tools.devices.forget_body"), careful=True):
            return
        path = self._path()
        self._change(lambda e: e._replace(own_name="", new=False) if e.here else None)
        self.start(FORGET, lambda: devicebook.forget(path))

    def _change(self, change):
        """Redraw the last answer with each of its rows changed (None: gone)."""
        answer = self.answer()
        if answer is not None:
            entries = tuple(e for e in map(change, answer.view.entries) if e is not None)
            self.job.value[RUN] = answer._replace(view=answer.view._replace(entries=entries))
            self.redraw()

    # -- answers of the other work ------------------------------------------------------ #
    def arrived(self, outcome):
        if outcome.kind == NETWORKS:
            self._fill_box()
            if outcome.error:
                self.status.show(outcome)
            elif not outcome.value:
                self.status.refused(T("tools.devices.no_network"))
        elif outcome.error or outcome.value:        # a problem in words, "" when it is saved
            self.status.refused(T("tools.devices.memory_problem", error=outcome.error or outcome.value))
        elif outcome.kind == FORGET:
            self.status.working(T("tools.devices.forgotten"))
