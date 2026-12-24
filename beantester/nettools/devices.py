"""Devices: what else is in the network this computer is in - no tkinter.

A device answers the question "who has this address?" (ARP) even when it drops pings: it
could not be reached at all otherwise. So the scan asks nothing special of anybody. It
sends one empty UDP datagram to every address of ONE of this computer's own networks,
which makes the system ask for each, and reads the answers in the system's own neighbour
table (``beantester/neighbours.py``). No administrator rights and no driver.

What is sent, all of it inside that one network, from Scan to the end or Stop:

* the empty datagram to each address (port 9, "discard");
* an ordinary ping to the devices found, for the time and for "answers ping";
* a question for each found device's NAME to the system's own resolver (the router
  answers it at home).

The maker comes from a list in the program (``beantester/makers.py``), nothing is asked.

Measured 2026-12-24 (``neighbours.py``): an address nobody has is told by its 3.1 s of
silence, and one the system knew BEFORE the scan needs 5 to 8 s or a ping, because the
system goes on believing in a device that has left. Hence the two limits below.
"""
import collections
import ipaddress
import socket
import time
from typing import NamedTuple, Optional

from .. import icmp, makers, neighbours
from . import adapters, names, portcheck, together

PORT = 9
# Addresses asked at a time. The neighbour table is small: 256 entries an adapter on
# Windows, 512 on Linux before it starts throwing out the oldest.
PORTION = 254
MOST = 1022                 # a /22; a bigger network is asked around this computer only
NARROWED_PREFIX = 24
SMALLEST_PREFIX = 30        # /31 and /32 have no other device to find
ABSENT_S = 3.5              # nobody has it: silence this long
SURE_S = 9.0                # known before the scan and still not confirmed: it has left
LOOK_S = 0.25
PING_WAIT_MS = 1000
PINGS = 2                   # the first can wake a sleeping phone: the better one counts
# A name is worth no more waiting than this, all of them together (measured: 1.4 s for a
# device without one on Windows).
NAMES_WITHIN_S = 4.0
SENDERS = 8                 # Linux holds a socket's datagrams until each address answers
SHARED = 8                  # more addresses than this behind one MAC: one device answers for all

ROUTER, THIS = "router", "this"


class Network(NamedTuple):
    """One of this computer's own networks: an adapter that is up and one IPv4 address of it."""
    adapter: str                # the adapter's name
    if_index: int               # its number in the neighbour table
    own: str                    # this computer's address there
    mac: str
    network: str                # "192.168.1.0/24", whole
    router: str = ""            # its gateway, "" for a network without a way out
    internet: bool = False      # the route to the internet leaves here

    @property
    def key(self):
        return f"{self.adapter} {self.own}/{self.network.rsplit('/', 1)[-1]}"


class Device(NamedTuple):
    address: str
    mac: str = ""
    host: str = ""              # the name the network gave it
    maker: str = ""
    rtt_ms: Optional[int] = None    # None: it did not answer ping
    role: str = ""              # ROUTER, THIS or ""
    more: int = 0               # other addresses this one device answers for


class Scan(NamedTuple):
    network: Network
    asked: int                  # addresses asked, this computer's own not among them
    narrowed: str               # the part that was asked, when the network was too big
    rows: tuple                 # of Device, by address
    started: float
    elapsed_s: float
    stopped: bool
    pinged: bool = True         # False: this system lets the program send no pings


class Progress(portcheck.Progress):
    """``made`` of ``planned`` addresses decided, ``found`` devices so far, and ``naming``
    once every address is decided and only names and times are left."""

    def __init__(self):
        super().__init__()
        self.found = 0
        self.naming = False


# -- which networks there are -------------------------------------------------------- #
def networks(snapshot=None):
    """This computer's networks, the one the internet goes through first. On a worker; may
    raise ``adapters.Unreadable``. An adapter without a MAC (a VPN's tunnel) is not here:
    nothing on it answers for an address."""
    out = []
    for adapter in (snapshot or adapters.read()).adapters:
        row = adapter.row
        if not adapter.up or not row.mac or not row.if_index:
            continue
        for address in row.addresses:
            if address.version != 4 or not address.prefix or address.prefix > SMALLEST_PREFIX:
                continue
            whole = ipaddress.ip_interface(f"{address.ip}/{address.prefix}")
            if whole.ip.is_loopback or whole.ip.is_link_local:
                continue
            router = next((g for g in row.gateways if _inside(g, whole.network)), "")
            out.append(Network(row.name, row.if_index, address.ip, row.mac, str(whole.network),
                               router, 4 in adapter.internet))
    return tuple(sorted(out, key=lambda n: (not n.internet, not n.router)))


def _inside(text, network):
    try:
        return ipaddress.ip_address(text) in network
    except ValueError:
        return False


def addresses(network):
    """``(the addresses to ask, the part they are)``: every one but this computer's own.
    The part is "" when that is the whole network, and "192.168.1.0/24" around this computer
    when the whole is over ``MOST``. The router is asked wherever it is."""
    whole = ipaddress.ip_network(network.network)
    part = whole
    if whole.num_addresses - 2 > MOST:
        part = ipaddress.ip_network(f"{network.own}/{NARROWED_PREFIX}", strict=False)
    listed = [str(address) for address in part.hosts() if str(address) != network.own]
    if network.router and network.router not in listed:
        listed.insert(0, network.router)
    return listed, "" if part == whole else str(part)


# -- what touches the system ---------------------------------------------------------- #
class System:
    """Everything a scan asks of the computer, in one place the tests replace."""
    clock = staticmethod(time.monotonic)
    sleep = staticmethod(time.sleep)
    can_ping = staticmethod(icmp.supported)

    def table(self, network):
        return neighbours.read(network.if_index)

    def poke(self, network, wanted_addresses):
        """One empty datagram to each address, from this computer's address in that network
        so it leaves by that adapter. An address the system refuses is simply not asked."""
        senders = []
        try:
            for _ in range(SENDERS):
                sender = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                senders.append(sender)
                sender.setblocking(False)
                sender.bind((network.own, 0))
            for n, address in enumerate(wanted_addresses):
                self._send(senders[n % SENDERS:] + senders[:n % SENDERS], address)
        finally:
            for sender in senders:
                sender.close()

    def _send(self, senders, address):
        for sender in senders:
            try:
                sender.sendto(b"", (address, PORT))
                return
            except OSError:
                # Full (Linux keeps a datagram until its address answers), or Windows
                # telling this socket about an earlier one's "port unreachable": the next.
                continue
        self.sleep(0.02)

    def ping(self, address):
        """The shortest round trip in ms, or None when it answered none of the tries."""
        echoes = [icmp.echo(ipaddress.ip_address(address), PING_WAIT_MS) for _ in range(PINGS)]
        return min((e.rtt_ms or 0 for e in echoes if e.status == icmp.IP_SUCCESS), default=None)

    def host(self, address, wanted):
        """The name the system's resolver gives an address, or ""."""
        try:
            answer = names.look_up(lambda: socket.getnameinfo((address, 0), socket.NI_NAMEREQD),
                                   wanted)
        except (OSError, UnicodeError):
            return ""
        return _host_name(answer[0]) if answer else ""

    def own_name(self):
        return _host_name(socket.gethostname())

    def makers(self, macs):
        return makers.names(macs)


def _host_name(text):
    """A name as a cell shows it. systemd calls every router "_gateway": no name at all.
    A device chooses its own name, so nothing that is not a letter on a line comes through."""
    name = "".join(c for c in str(text or "").rstrip(".") if c.isprintable())[:255]
    return "" if name.startswith("_") else name


# -- the scan ---------------------------------------------------------------------------- #
def scan(network, progress=None, system=None):
    """Find the devices of ``network``. On a worker; may raise ``OSError`` when the system
    gives no neighbour table. Stopped, it returns what was found so far."""
    progress, system = progress or Progress(), system or System()
    started, began = time.time(), system.clock()
    listed, narrowed = addresses(network)
    progress.planned = len(listed)
    found, trips = {}, {}
    for at in range(0, len(listed), PORTION):
        if progress.stopped:
            break
        _portion(network, listed[at:at + PORTION], progress, system, found, trips)
    rows = _devices(network, found, trips, progress, system)
    return Scan(network, progress.made, narrowed, rows, started, system.clock() - began,
                progress.stopped, system.can_ping())


def _portion(network, asked, progress, system, found, trips):
    """Ask one portion of addresses and wait until each is decided. ``found`` gets the MACs,
    ``trips`` the pings already made on the way."""
    def wanted():
        return not progress.stopped

    before = system.table(network)
    waiting = set(asked)
    system.poke(network, asked)
    began = system.clock()
    # Known before the scan: a ping answers at once what the table says after seconds.
    doubtful = [a for a in asked if a in before and before[a].state != neighbours.ABSENT]
    answers = together.together(system.ping, doubtful, wanted=wanted)
    pinged = {a: ms for a, ms in zip(doubtful, answers, strict=True) if ms is not None}
    trips.update(pinged)
    while waiting and wanted():
        spent = system.clock() - began
        table = system.table(network)
        for address in sorted(waiting):
            entry = table.get(address)
            if entry is not None and entry.mac and (entry.state == neighbours.MET
                                                    or address in pinged):
                found[address] = entry.mac
            elif spent < (SURE_S if entry is not None and entry.state == neighbours.KNOWN
                          else ABSENT_S):
                continue
            waiting.discard(address)
            progress.made += 1
        progress.found = len(found)
        if waiting:
            system.sleep(LOOK_S)


def _devices(network, found, trips, progress, system):
    """The rows: one per device found, this computer among them."""
    def wanted():
        return not progress.stopped

    progress.naming = True
    shared = {mac: n for mac, n in collections.Counter(found.values()).items() if n > SHARED}
    shown = {}
    for address in sorted(found, key=ipaddress.ip_address):
        mac = found[address]
        # One device answers for many addresses (proxy ARP): its own row, not hundreds.
        if mac not in shared or mac not in shown.values() or address == network.router:
            shown[address] = mac
    for mac, at in {mac: network.router for mac in shared if found.get(network.router) == mac}.items():
        shown = {a: m for a, m in shown.items() if m != mac or a == at}
    ends = system.clock() + NAMES_WITHIN_S
    asked = [(system.ping, a) for a in shown if a not in trips]
    asked += [(lambda a: system.host(a, lambda: wanted() and system.clock() < ends), a) for a in shown]
    answers = together.together(lambda one: one[0](one[1]), asked, at_once=2 * names.MOST_AT_ONCE,
                                wanted=wanted, within_s=NAMES_WITHIN_S)
    trips.update((a, ms) for (ask, a), ms in zip(asked, answers, strict=True) if ask == system.ping)
    hosts = {a: name for (ask, a), name in zip(asked, answers, strict=True) if ask != system.ping}
    by_mac = system.makers([*shown.values(), network.mac])
    rows = [Device(address, mac, hosts.get(address) or "", by_mac.get(mac, ""), trips.get(address),
                   ROUTER if address == network.router else "", shared.get(mac, 1) - 1)
            for address, mac in shown.items()]
    rows.append(Device(network.own, network.mac, system.own_name(), by_mac.get(network.mac, ""),
                       None, THIS))
    return tuple(sorted(rows, key=lambda d: ipaddress.ip_address(d.address)))


# -- what it means --------------------------------------------------------------------------- #
def conclusions(answer):
    """``((key, args), ...)``: what the person came for, in sentences."""
    others = [d for d in answer.rows if d.role != THIS]
    said = [("tools.devices.found" if others else "tools.devices.found_none",
             {"n": len(others), "network": answer.network.network})]
    if any(d.more for d in answer.rows):
        said.append(("tools.devices.shared", {}))
    elif others and not answer.stopped and all(d.role == ROUTER for d in others):
        said.append(("tools.devices.alone", {}))
    if any(d.role != THIS and makers.is_random(d.mac) for d in answer.rows):
        said.append(("tools.devices.random", {}))
    if answer.narrowed:
        said.append(("tools.devices.narrowed", {"part": answer.narrowed, "most": MOST}))
    if not answer.pinged:
        said.append(("tools.devices.no_ping", {}))
    return tuple(said)


# -- the report, in English like every report of the tab ---------------------------------------- #
ROLES = {ROUTER: "router", THIS: "this computer", "": ""}


def ping_text(device):
    """"3", "< 1" - or "" when it did not answer (or is this computer)."""
    if device.rtt_ms is None:
        return ""
    return "< 1" if device.rtt_ms == 0 else str(device.rtt_ms)


def report(answer, own_names=None):
    """The scan as text for the clipboard. ``own_names``: ``{mac: the person's name for it}``."""
    network = answer.network
    at = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(answer.started))
    lines = [f"Devices of {answer.narrowed or network.network} ({network.adapter}), {at}, "
             f"{answer.asked} addresses asked in {answer.elapsed_s:.1f} s"
             + (", STOPPED before the end" if answer.stopped else "")]
    for d in answer.rows:
        name = (own_names or {}).get(d.mac, "") or d.host
        cells = [f"{d.address:<15}", d.mac or "-", name or "-",
                 d.maker or ("random address" if makers.is_random(d.mac) else "-")]
        if d.role != THIS and answer.pinged:
            cells.append(f"ping {ping_text(d)} ms" if d.rtt_ms is not None else "no answer to ping")
        if d.role:
            cells.append(ROLES[d.role])
        if d.more:
            cells.append(f"answers for {d.more} more addresses")
        lines.append("  ".join(cells))
    return "\n".join(lines)
