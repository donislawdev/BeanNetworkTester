"""The devices this program has seen in each network, on this computer only - no tkinter.

What the memory is for: a device that was not there before is worth a look, a device the
person named "TV in the living room" should be called that, and one that is asleep now was
here yesterday. So the file keeps, for each network, when each device was seen first and
last, and what the person called it. It is never sent anywhere, and "Forget" deletes it.

A file of its own beside the settings, and not a part of them: people paste the settings
file into bug reports, and this one holds the names and hardware addresses of a home.

* A network is known by its router's MAC: two homes both call theirs 192.168.1.0/24. One
  without a router is known by its addresses. When there is a router and the scan did not
  find it, nothing says which network this is: the names are shown, nothing is remembered.
* A name belongs to the device in every network, so a new router does not lose it.
* The first scan of a network has nothing to compare with: nothing is "new" then.
* A device without a name of the person's own is forgotten ``FORGET_S`` after it was last
  seen: a phone that changes its random address would fill the file for ever.
"""
import os
import re
import time
from typing import NamedTuple

from .. import makers
from ..jsonfile import delete_set_aside, read_json, write_json
from ..paths import DEVICES_NAME
from . import order
from .devices import ROLES, ROUTER, THIS, Device, ping_text

FORMAT = 1
NEW_S = 24 * 3600               # called new this long after it was first seen
FORGET_S = 30 * 24 * 3600
MOST_NETWORKS = 20
MOST_DEVICES = 500              # in one network
LONGEST_NAME = 60
LATEST = 32_503_680_000         # the year 3000: Windows shows no later time, and raises instead
_MAC = re.compile(r"(?:[0-9A-F]{2}-){5}[0-9A-F]{2}\Z")
_TEXTS = ("address", "host", "maker")
HERE, NEW, AWAY = "here", "new", "away"     # Entry.state


class Entry(NamedTuple):
    """One row of the window: a device of this scan, or one that is not answering now."""
    device: Device
    own_name: str = ""
    new: bool = False
    here: bool = True
    last: float = 0.0           # when it was seen last, time.time()

    @property
    def name(self):
        """What it is called: the person's own name for it, or the network's."""
        return self.own_name or self.device.host

    @property
    def state(self):
        if not self.here:
            return AWAY
        return NEW if self.new else HERE


class View(NamedTuple):
    entries: tuple              # of Entry: this scan's devices, then the ones not answering
    first_scan: bool            # nothing was known about this network before
    problem: str = ""           # the file could not be read or written (program text)


def network_key(answer):
    """What the scanned network is remembered by (see the module's docstring), "" when
    nothing says which network it is."""
    router = next((d.mac for d in answer.rows if d.role == ROUTER and _MAC.match(d.mac)), "")
    return router or ("" if answer.network.router else answer.network.network)


_SORT_KEYS = {
    "name": lambda e: e.name.lower() or None,
    "address": lambda e: order.address(e.device.address),
    "maker": lambda e: e.device.maker.lower() or None,
    "rtt": lambda e: e.device.rtt_ms,
    "mac": lambda e: e.device.mac or None,
    # What is worth a look first: a device never seen before, then the ones that are here,
    # then the ones that are not, the latest seen first.
    "state": lambda e: (not e.new, not e.here, -e.last),
}


def sort(entries, column, reverse=False):
    """``entries`` by one column of the window's table, empty cells last."""
    return order.by(entries, _SORT_KEYS.get(column, _SORT_KEYS["address"]), reverse)


# -- the file ------------------------------------------------------------------------- #
def beside(settings_file):
    """Where the memory is kept: next to the settings file, wherever that is."""
    return os.path.join(os.path.dirname(os.path.abspath(settings_file)), DEVICES_NAME)


def _when(value):
    """A stored time, or 0 for anything that is not one."""
    good = isinstance(value, (int, float)) and not isinstance(value, bool) and 0 < value < LATEST
    return value if good else 0


def clean_name(text):
    """A name as it is kept: one line of what can be seen, at most ``LONGEST_NAME``."""
    seen = "".join(c if c.isprintable() else " " for c in str(text or ""))
    return " ".join(seen.split())[:LONGEST_NAME].rstrip()


def _device(data):
    """One stored device with only what it should have, or None."""
    if not isinstance(data, dict) or not _when(data.get("last")):
        return None
    kept = {key: clean_name(data[key]) for key in _TEXTS if isinstance(data.get(key), str)}
    return {**kept, "first": _when(data.get("first")) or data["last"], "last": data["last"]}


def _clean(data):
    """What a file holds, as this version keeps it. Anything of another shape is dropped,
    piece by piece: the file is a person's, and one bad line must not cost the rest."""
    data = data if isinstance(data, dict) else {}
    own = data.get("names") if isinstance(data.get("names"), dict) else {}
    out = {"format": FORMAT, "networks": {},
           "names": {mac: clean_name(name) for mac, name in own.items()
                     if _MAC.match(mac) and isinstance(name, str) and clean_name(name)}}
    known = data.get("networks") if isinstance(data.get("networks"), dict) else {}
    for key, network in known.items():
        if not key or not isinstance(network, dict) or not _when(network.get("first")):
            continue
        listed = network.get("devices") if isinstance(network.get("devices"), dict) else {}
        found = {mac: _device(device) for mac, device in listed.items() if _MAC.match(mac)}
        out["networks"][key] = {"first": network["first"],
                                "devices": {mac: d for mac, d in found.items() if d}}
    return out


def load(path):
    """``(what is remembered, a problem or "")``. A broken file is set aside, not lost."""
    data, error = read_json(path, expect=dict)
    return _clean(data), error or ""


def _save(data, path, problem=""):
    # ``unread`` when the file could not be read: it is moved aside first, or nothing is
    # written - never saved over.
    return write_json(path, data, unread=bool(problem)) or ""


# -- what the window asks ------------------------------------------------------------------ #
def remember(answer, path, now=None):
    """Put a scan into the memory and say what the memory adds to it. On a worker: it reads
    and writes the file."""
    now = time.time() if now is None else now
    data, problem = load(path)
    key = network_key(answer)
    first_scan = key != "" and key not in data["networks"]
    network = data["networks"].setdefault(key, {"first": now, "devices": {}})
    devices, own = network["devices"], data["names"]
    entries = []
    for device in answer.rows:
        kept = devices.get(device.mac, {})
        if _MAC.match(device.mac):
            # What was not learned this time stays as it was learned before.
            texts = {t: getattr(device, t) or kept.get(t, "") for t in _TEXTS}
            devices[device.mac] = {**texts, "first": kept.get("first", now), "last": now}
        first = devices.get(device.mac, {}).get("first", now)
        entries.append(Entry(device._replace(host=device.host or kept.get("host", "")),
                             own.get(device.mac, ""),
                             device.role != THIS and first > network["first"] and now - first < NEW_S,
                             True, now))
    if not key:
        return View(tuple(entries), False, problem)
    if not answer.stopped:          # a stopped scan does not know who is missing
        entries += _absent(devices, {d.mac for d in answer.rows}, own, now)
    if first_scan and answer.stopped:
        # Half of a network is nothing to compare with: the other half would be "new".
        del data["networks"][key]
    _forget_old(data, key, now)
    return View(tuple(entries), first_scan, _save(data, path, problem) or problem)


def _absent(devices, present, own, now):
    """The devices remembered here that did not answer, the latest seen first."""
    gone = [(device["last"], mac, device) for mac, device in devices.items() if mac not in present
            and (mac in own or now - device["last"] < FORGET_S)]
    return [Entry(Device(d.get("address", ""), mac, d.get("host", ""), d.get("maker", "")),
                  own.get(mac, ""), False, False, last)
            for last, mac, d in sorted(gone, key=lambda one: (-one[0], one[1]))]


def _forget_old(data, key, now):
    """Keep the file small: see ``FORGET_S`` and the two limits."""
    own = data["names"]
    for network in data["networks"].values():
        # The named ones first, then the latest seen.
        latest = sorted(network["devices"].items(), key=lambda one: (one[0] not in own, -one[1]["last"]))
        network["devices"] = {mac: device for mac, device in latest[:MOST_DEVICES]
                              if mac in own or now - device["last"] < FORGET_S}

    def seen(name):
        return max((d["last"] for d in data["networks"][name]["devices"].values()), default=0)

    kept = sorted(data["networks"], key=lambda name: (name != key, -seen(name)))[:MOST_NETWORKS]
    data["networks"] = {name: data["networks"][name] for name in kept}


def rename(mac, name, path):
    """The person's own name for a device, "" to take it away. Returns a problem or ""."""
    data, problem = load(path)
    name = clean_name(name)
    if name:
        data["names"][mac] = name
    else:
        data["names"].pop(mac, None)
    return _save(data, path, problem)


def forget(path):
    """Everything remembered goes, names too - also from the copies a broken file was set
    aside as. Returns a problem or ""."""
    problem = delete_set_aside(path)
    return _save(_clean({}), path) or problem


# -- the report, in English like every report of the tab ---------------------------------------- #
def _cells(entry, pinged):
    """One row as text: every column of the window that has something to say."""
    device = entry.device
    cells = [f"{device.address:<15}", device.mac or "-", entry.name or "-",
             device.maker or ("random address" if makers.is_random(device.mac) else "-")]
    if not entry.here:
        return [*cells, f"not found now, last seen {_time(entry.last)}"]
    if device.role != THIS and pinged:
        cells.append("no answer to ping" if device.rtt_ms is None else f"ping {ping_text(device)} ms")
    if device.role:
        cells.append(ROLES[device.role])
    if entry.new:
        cells.append("new")
    if device.more:
        cells.append(f"answers for {device.more} more addresses")
    return cells


def _time(at):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(at))


def report(answer, entries):
    """A scan as text for the clipboard, with the rows the window shows (``entries``)."""
    network = answer.network
    head = (f"Devices of {answer.narrowed or network.network} ({network.adapter}), {_time(answer.started)}, "
            f"{answer.asked} addresses asked in {answer.elapsed_s:.1f} s"
            + (", STOPPED before the end" if answer.stopped else ""))
    return "\n".join([head, *("  ".join(_cells(entry, answer.pinged)) for entry in entries)])
