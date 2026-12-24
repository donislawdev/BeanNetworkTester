"""The Devices tool: what a scan asks, when it decides, and what it says
(``beantester/nettools/devices.py``, ``together.py``). The network is a fake one with a
clock of its own, so a scan of nine seconds takes none."""
import threading
import time

import pytest

from beantester import adapters as system_adapters
from beantester import icmp
from beantester.neighbours import ABSENT, KNOWN, MET, Neighbour
from beantester.nettools import adapters, devices, together
from fakes import check

NET = devices.Network("Ethernet", 7, "192.0.2.10", "00-03-93-00-00-10", "192.0.2.0/28", "192.0.2.1", True)


def mac(n):
    return f"00-03-93-00-00-{n:02X}"


class Home(devices.System):
    """A network of ``{address: MAC}`` devices. ``left`` were known and are gone; a device
    in ``shy`` does not answer pings."""

    can_ping = staticmethod(lambda: True)

    def __init__(self, present, left=(), shy=(), before=()):
        self.present, self.left, self.shy = dict(present), set(left), set(shy)
        self.known, self.t, self.poked, self.pinged, self.most = set(before), 0.0, [], [], 0
        self.lock = threading.Lock()

    def clock(self):
        return self.t

    def sleep(self, seconds):
        self.t += seconds

    def table(self, _network):
        rows = {}
        for address in self.present:
            if address in self.known:       # believed until asked again: 5 s, as measured
                rows[address] = Neighbour(MET if self.t > 5 else KNOWN, self.present[address])
            elif address in self.poked:
                rows[address] = Neighbour(MET, self.present[address])
        for address in self.left:
            rows[address] = Neighbour(KNOWN if self.t < 7.8 else ABSENT, mac(99))
        return rows

    def poke(self, _network, asked, _wanted):
        self.poked += asked
        self.most = max(self.most, len(asked))

    def ping(self, address, _wanted):
        with self.lock:
            self.pinged.append(address)
        return 3 if address in self.present and address not in self.shy else None

    def host(self, address, _wanted):
        return {"192.0.2.1": "router.home"}.get(address, "")

    def own_name(self):
        return "this-pc"

    def makers(self, macs):
        return dict.fromkeys(macs, "Apple")


def test_a_scan_finds_the_devices_and_names_them():
    home = Home({"192.0.2.1": mac(1), "192.0.2.5": mac(5)}, shy=["192.0.2.5"])
    progress = devices.Progress()
    scan = devices.scan(NET, progress, home)
    check("every address but this computer's is asked, once",
          sorted(home.poked) == sorted(f"192.0.2.{n}" for n in range(1, 15) if n != 10), f"({home.poked})")
    check("the rows, by address, with this computer", [(d.address, d.role, d.rtt_ms, d.host) for d in scan.rows] == [
        ("192.0.2.1", "router", 3, "router.home"), ("192.0.2.5", "", None, ""),
        ("192.0.2.10", "this", None, "this-pc")], f"({scan.rows})")
    check("the progress ends where it said", progress.made == progress.planned == scan.asked == 13)
    check("an empty address is given its silence and no more", 3.5 <= scan.elapsed_s < 4.5, f"({scan.elapsed_s})")


def test_a_device_that_left_is_not_reported_though_the_system_still_believes_in_it():
    home = Home({"192.0.2.1": mac(1), "192.0.2.5": mac(5)}, left=["192.0.2.7"], before=["192.0.2.5"])
    scan = devices.scan(NET, None, home)
    check("the two that are there", [d.address for d in scan.rows if d.role != "this"]
          == ["192.0.2.1", "192.0.2.5"], f"({scan.rows})")
    check("a known one was asked by ping at once", {"192.0.2.5", "192.0.2.7"} <= set(home.pinged))


def test_a_known_device_that_drops_pings_is_waited_for():
    home = Home({"192.0.2.5": mac(5)}, before=["192.0.2.5"], shy=["192.0.2.5"])
    scan = devices.scan(NET, None, home)
    check("found once the system has asked it again", [d.address for d in scan.rows]
          == ["192.0.2.5", "192.0.2.10"], f"({scan.rows})")


def test_a_big_network_is_asked_in_portions_and_around_this_computer():
    big = NET._replace(own="10.1.2.3", network="10.1.0.0/16", router="10.1.0.1")
    asked, part = devices.addresses(big)
    check("the part around it and the router, wherever that is", part == "10.1.2.0/24" and asked[0] == "10.1.0.1"
          and len(asked) == 254 and "10.1.2.3" not in asked, f"({part}, {len(asked)})")
    wide = NET._replace(own="10.1.2.3", network="10.1.0.0/22", router="10.1.0.1")
    asked, part = devices.addresses(wide)
    check("1022 addresses are asked whole", part == "" and len(asked) == 1021, f"({part}, {len(asked)})")
    home = Home({})
    devices.scan(wide, None, home)
    check("in portions the system's table can hold", home.most == devices.PORTION, f"({home.most})")


def test_one_device_answering_for_everybody_is_one_row():
    """A router with proxy ARP says "that is me" for every address of the network."""
    home = Home({f"192.0.2.{n}": mac(1) for n in range(1, 15) if n != 10})
    scan = devices.scan(NET, None, home)
    others = [d for d in scan.rows if d.role != "this"]
    check("the router's own row", [(d.address, d.role, d.more) for d in others] == [("192.0.2.1", "router", 12)],
          f"({others})")
    check("and it is said", ("tools.devices.shared", {}) in devices.conclusions(scan))
    away = devices.scan(NET._replace(router=""), None, home)
    check("without a router too", [d.more for d in away.rows if d.role != "this"] == [12], f"({away.rows})")


def test_stop_keeps_what_was_found():
    progress = devices.Progress()

    class Stopping(Home):
        def sleep(self, seconds):       # after the first look at who answered
            super().sleep(seconds)
            progress.stop()

    home = Stopping({"192.0.2.1": mac(1)})
    scan = devices.scan(NET, progress, home)
    check("it ends at once and says so", scan.stopped and scan.elapsed_s < 1, f"({scan})")
    check("with the router it had found", [(d.address, d.role) for d in scan.rows]
          == [("192.0.2.1", "router"), ("192.0.2.10", "this")], f"({scan.rows})")
    check("which is asked nothing more", home.pinged == [], f"({home.pinged})")
    keys = [key for key, _args in devices.conclusions(scan)]
    check("and does not call a half-seen network empty", "tools.devices.alone" not in keys, f"({keys})")


@pytest.mark.parametrize("rows, narrowed, keys", [
    ((devices.Device("192.0.2.1", mac(1), role="router"),), "", ["found", "alone"]),
    ((devices.Device("192.0.2.5", mac(5)),), "", ["found"]),
    ((devices.Device("192.0.2.5", "DA-00-00-00-00-05"),), "192.0.2.0/24", ["found", "random", "narrowed"]),
    ((), "", ["found_none"])])
def test_the_sentences_a_scan_ends_with(rows, narrowed, keys):
    this = devices.Device("192.0.2.10", "02-00-00-00-00-01", role="this")
    scan = devices.Scan(NET, 13, narrowed, (*rows, this), 0.0, 1.0, False)
    said = [key.removeprefix("tools.devices.") for key, _args in devices.conclusions(scan)]
    check("in this order, and this computer's own address is nobody's random one", said == keys, f"({said})")
    without = [key.removeprefix("tools.devices.") for key, _args in devices.conclusions(scan._replace(pinged=False))]
    check("a system that sends no pings is said, not shown as silence",
          "no_ping" in without and [k for k in without if k != "no_ping"] == keys, f"({without})")


def test_nothing_more_is_sent_once_stop_was_pressed(monkeypatch):
    """A thousand addresses take the socket's own waits, and two pings two seconds: Stop has
    to be heard between them, not after."""
    system, sent, pinged = devices.System(), [], []
    monkeypatch.setattr(system, "_send", lambda _senders, address: sent.append(address))
    system.poke(NET._replace(own="127.0.0.1"), ["192.0.2.1", "192.0.2.2", "192.0.2.3"], lambda: len(sent) < 2)
    check("the third address is not asked", sent == ["192.0.2.1", "192.0.2.2"], f"({sent})")
    monkeypatch.setattr(devices.icmp, "echo",
                        lambda address, _ms: pinged.append(address) or icmp.Echo(icmp.IP_REQ_TIMED_OUT))
    check("nor is the second ping sent", system.ping("192.0.2.1", lambda: not pinged) is None
          and len(pinged) == 1, f"({pinged})")


@pytest.mark.parametrize("given, shown", [
    ("tv.home.", "tv.home"), ("_gateway", ""), (None, ""), ("a\nb\x1b[31m\u202ec", "ab[31mc"), ("x" * 300, "x" * 255)])
def test_a_name_a_device_gave_itself_is_one_plain_line(given, shown):
    check("cleaned", devices._host_name(given) == shown, f"({devices._host_name(given)!r})")


# -- which networks ------------------------------------------------------------------------ #
def _adapter(name="Ethernet", up=True, mac_="00-03-93-00-00-10", addresses=(("192.0.2.10", 24),),
             gateways=(), internet=()):
    row = system_adapters.AdapterRow(
        name, 7, 0, name, "", 6, 1 if up else 2, mac_, 1500, None, None, True, "",
        tuple(system_adapters.AddressRow(ip, 6 if ":" in ip else 4, prefix, 3, 3, 4) for ip, prefix in addresses),
        tuple(gateways), (), "", 25, 25)
    return adapters.Adapter(row, 0, internet)


def test_this_computers_networks_the_one_with_the_internet_first():
    found = devices.networks(adapters.Snapshot((
        _adapter("VM", addresses=(("198.51.100.1", 24),)),
        _adapter("Off", up=False), _adapter("Tunnel", mac_=""),
        _adapter("Alone", addresses=(("169.254.3.4", 16), ("203.0.113.1", 31), ("fe80::1", 64), ("192.0.2.77", None))),
        _adapter("Wi-Fi", gateways=("fe80::9", "192.0.2.1"), internet=(4, 6))), 0.0, 1.0, True))
    check("two of them", [(n.adapter, n.network, n.router, n.internet) for n in found] == [
        ("Wi-Fi", "192.0.2.0/24", "192.0.2.1", True), ("VM", "198.51.100.0/24", "", False)], f"({found})")


def test_this_computers_card_is_written_like_every_other_devices():
    """Linux lists a card as 00:03:93:... and the neighbours come as 00-03-93-...: with the
    first one, a name given to this computer was not there after the next scan."""
    for listed, wanted in (("00:03:93:0a:00:10", "00-03-93-0A-00-10"), ("00-03-93-0A-00-10",) * 2, ("odd", "")):
        found = devices.networks(adapters.Snapshot((_adapter(mac_=listed),), 0.0, 1.0, True))
        check(f"{listed!r}", [n.mac for n in found] == [wanted], f"({found})")


# -- many calls at once ---------------------------------------------------------------------- #
def test_answers_come_in_the_order_of_the_questions_and_a_bad_one_costs_only_itself(monkeypatch):
    noted = []
    monkeypatch.setattr(together.crashlog, "note", lambda exc, area: noted.append(area))

    def work(n):
        time.sleep(0.01 * (5 - n))
        return 10 // n
    check("in order", together.together(work, [1, 2, 0, 5], at_once=2) == [10, 5, None, 2])
    check("the bad one is noted", noted == ["nettools.together"], f"({noted})")
    check("nothing to ask", together.together(work, []) == [])


@pytest.mark.parametrize("how", ["stop", "time"])
def test_the_one_who_asked_walks_away_from_a_call_that_hangs(how):
    let_go, started = threading.Event(), []

    def work(n):
        started.append(n)
        return n if n == 0 else let_go.wait(120)
    begun = time.monotonic()
    ends = {"stop": {"wanted": lambda: len(started) < 2}, "time": {"within_s": 0.2}}[how]
    answers = together.together(work, [0, 1, 2, 3], at_once=2, **ends)
    let_go.set()
    check("with what there is", answers[0] == 0 and answers[1:] == [None, None, None], f"({answers})")
    check("at once", time.monotonic() - begun < 5)
    time.sleep(0.1)
    check("and nobody else is asked afterwards", len(started) <= 3, f"({started})")


def test_no_call_starts_after_stop():
    """The one who asked had walked away, and the threads went on through the whole list."""
    made = []

    def work(n):
        made.append(n)
        return n
    check("not even the first", together.together(work, range(50), wanted=lambda: False) == [None] * 50 and not made,
          f"({made})")
    answers = together.together(work, range(50), at_once=1, wanted=lambda: len(made) < 3)
    check("nor the ones after it", made == [0, 1, 2] and answers[:4] == [0, 1, 2, None], f"({made}, {answers[:4]})")
