"""Devices: what else is in this network?

What the scans before knew stays on this computer (``nettools/devicebook.py``): the names a person gave, and
who was here when. So a new device is marked, and one that is away is listed with the time it was last seen.
"""
import time
from typing import NamedTuple

from .... import makers
from ....gui import csv_export
from ....i18n import T
from ....nettools import devicebook, devices
from ..rows import address_lines
from ..specs import Ask, Move, Table
from .base import A_MAC, AN_IPV4, RUN, JobState, Said, column, failure

NETWORKS, RENAME, FORGET = "networks", "rename", "forget"
TABLE = "devices"
RANDOM = "tools.devices.random"     # true of every scan: it stands with the details
INKS = {devicebook.NEW: "warn", devicebook.AWAY: "text_muted"}


class Found(NamedTuple):
    """One scan and what the memory adds to it, made together on the worker."""
    scan: devices.Scan
    view: devicebook.View


def _state(entry):
    """What the row is, in words: which of them a person looks for depends on it."""
    said, device = [], entry.device
    if device.role:
        said.append(T(f"tools.devices.role.{device.role}"))
    if entry.new:
        said.append(T("tools.devices.new"))
    if device.more:
        said.append(T("tools.devices.more", n=device.more))
    if not entry.here:
        said.append(_gone(entry.last))
    return ", ".join(said)


def _gone(last=0):
    """When it was there for the last time."""
    return T("tools.devices.away", time=time.strftime("%Y-%m-%d %H:%M", time.localtime(last)))


def _maker(entry):
    device = entry.device
    return device.maker or (T("tools.devices.random_mac") if makers.is_random(device.mac) else "")


class State(JobState):
    GO, SAVE_TIP, FILLS = "tools.portscan.scan", "tips.tools_devices_export", False
    ASKS = (Ask("network", "tools.devices.network", "", lambda: (), "tips.tools_devices_network"),)
    MOVES = (Move("forget", "tools.devices.forget", "tips.tools_devices_forget", "trash", head=True),)

    def __init__(self, program, tool):
        super().__init__(program, tool)
        self.trouble = None             # ``Said``: the memory could not be read or saved
        self.tables = (Table(
            TABLE, tool.title, (
                column(tool.id, "name", lambda entry: entry.name or T("win.tool.no_name"), 200,
                       ink=lambda entry: "" if entry.name else "text_muted"),
                column(tool.id, "address", lambda entry: entry.device.address, 140, says=AN_IPV4),
                column(tool.id, "state", _state, 220, ink=lambda entry: INKS.get(entry.state, ""), says=(_gone,)),
                column(tool.id, "maker", _maker, 220),
                column(tool.id, "rtt", lambda entry: str(devices.ping_text(entry.device)), 90, True),
                column(tool.id, "mac", lambda entry: entry.device.mac, 160, says=A_MAC)),
            row_key=lambda entry: (entry.device.address, entry.device.mac), sort="", descending=False,
            ink=lambda entry: "text_muted" if entry.state == devicebook.AWAY else "", fills="name",
            empty_title="win.tool.empty", empty_text="tools.devices.empty"),)

    # -- the networks of this computer: a laptop changes its Wi-Fi while the window is open ---------------- #
    @property
    def networks(self):
        return self.job.value.get(NETWORKS) or ()

    def _network(self):
        """The chosen one, or the first when that one is gone."""
        wanted = self.asked["network"]
        return next((one for one in self.networks if one.key == wanted), self.networks[0] if self.networks else None)

    def seen(self):
        if NETWORKS not in self.job.last:
            self.look_again("network")

    def look_again(self, _key):
        if not self.job.busy():
            self.job.run(NETWORKS, devices.networks)

    def lists(self):
        return {"network": [(one.key, T("tools.devices.network_named", network=one.network, adapter=one.adapter))
                            for one in self.networks]}

    # -- the scan ------------------------------------------------------------------------------------------- #
    def _path(self):
        return devicebook.beside(self.program.ui.path)

    def new_progress(self):
        return devices.Progress()

    def work(self):
        network, path = self._network(), self._path()
        if network is None:
            self.wrong["network"] = Said("tools.devices.no_network", {})
            return None
        self.trouble = None

        def call(progress):
            scan = devices.scan(network, progress)
            return Found(scan, devicebook.remember(scan, path))
        return call

    def doing(self, progress):
        if progress.naming:
            return T("tools.devices.naming", n=progress.found)
        return T("tools.devices.progress", made=progress.made, planned=progress.planned, n=progress.found)

    def arrived(self, outcome):
        if outcome.kind == NETWORKS:
            chosen = self._network()
            self.asked["network"] = chosen.key if chosen else ""
            if outcome.error or not self.networks:
                self.wrong["network"] = failure(outcome) if outcome.error else Said("tools.devices.no_network", {})
            else:
                self.wrong.pop("network", None)
            return
        problem = outcome.error or outcome.value        # in words, "" when it is saved
        self.trouble = Said("tools.devices.memory_problem", {"error": problem}) if problem else None
        if outcome.kind == FORGET and not problem:
            self.program.log.say(T("tools.devices.forgotten"))

    def was_stopped(self, result):
        return result.scan.stopped

    # -- what it says ----------------------------------------------------------------------------------------- #
    def rows(self, table_id):
        entries, (by, descending) = self.result.view.entries if self.result else (), self.order_of(table_id)
        return devicebook.sort(entries, by, descending) if by else entries

    def outcome(self):
        if not self.done:
            return None
        key, args = devices.conclusions(self.result.scan)[0]
        return "info", T(key, **args)

    def says(self):
        if not self.done:
            return ()
        scan, view = self.result
        new = sum(entry.new for entry in view.entries)
        said = [("tools.devices.new_ones", {"n": new})] if new else []
        said += [one for one in devices.conclusions(scan)[1:] if one[0] != RANDOM]
        if view.first_scan and not scan.stopped:
            said.append(("tools.devices.first", {}))
        return [T(key, **args) for key, args in said]

    def explains(self):
        return [T(RANDOM)] if self.done and RANDOM in dict(devices.conclusions(self.result.scan)) else ()

    def notes(self):
        problem = self.trouble or (self.done and self.result.view.problem and Said(
            "tools.devices.memory_problem", {"error": self.result.view.problem}))
        return super().notes() + ([("warn", problem.words())] if problem else [])

    def report(self):
        return devicebook.report(self.result.scan, self.result.view.entries)

    def save(self):
        csv_export.export_devices(self.program.app, self.rows(TABLE), self.result.scan.network.network)

    def help(self):
        return ("tools.devices.help_body", "tools.devices.help_rows", "tools.devices.help_memory",
                "tools.devices.help_sends")

    # -- the names a person gives, and the memory ---------------------------------------------------------------- #
    def actions(self, _table_id, entry):
        may = entry.device.mac and not self.job.busy()
        return [(T("tools.devices.menu.name"), (lambda: self._name(entry)) if may else None), None,
                *address_lines(self.program, entry.device.address)]

    def _name(self, entry):
        mac, path = entry.device.mac, self._path()
        name = self.program.desk.name(T("tools.devices.name_title"),
                                      T("tools.devices.name_prompt", address=entry.device.address), entry.name)
        if name is None or self.job.busy():
            return
        name = devicebook.clean_name(name)
        self._change(lambda one: one._replace(own_name=name) if one.device.mac == mac else one)
        self.job.run(RENAME, lambda: devicebook.rename(mac, name, path))
        self.tell()

    def can(self, _key):
        return not self.job.busy()

    def move(self, _key):
        """Everything it remembers goes. What this scan found stays on the screen, without the names and the
        marks that came from the memory."""
        asked = self.program.desk.sure(T("tools.devices.forget_title"), T("tools.devices.forget_body"),
                                       T("win.tool.forget"))
        if not asked or self.job.busy():
            return
        path = self._path()
        self._change(lambda one: one._replace(own_name="", new=False) if one.here else None)
        self.job.run(FORGET, lambda: devicebook.forget(path))
        self.tell()

    def _change(self, change):
        """The last results with each row changed (None: gone)."""
        if self.result is not None:
            entries = tuple(one for one in map(change, self.result.view.entries) if one is not None)
            self.job.value[RUN] = self.result._replace(view=self.result.view._replace(entries=entries))
