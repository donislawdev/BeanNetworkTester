"""The memory of the Devices tool (``beantester/nettools/devicebook.py``): which devices are
new, what the person called them, which are not answering now - and that the file it keeps
survives whatever happens to it."""
import itertools
import json

import pytest
from hypothesis import given
from hypothesis import strategies as st

from beantester import jsonfile
from beantester.nettools import devicebook, devices
from fakes import check
from fuzzing import damaged, finds, inputs, json_values

NET = devices.Network("Ethernet", 7, "192.0.2.10", "00-03-93-00-00-10", "192.0.2.0/24", "192.0.2.1", True)
ROUTER = devices.Device("192.0.2.1", "00-03-93-00-00-01", "router.home", "Apple", 1, "router")
THIS = devices.Device("192.0.2.10", "00-03-93-00-00-10", "this-pc", "Apple", None, "this")
TV = devices.Device("192.0.2.5", "00-03-93-00-00-05", "tv", "Apple", 3)
PHONE = devices.Device("192.0.2.6", "DA-00-00-00-00-06", "", "", None)
DAY = 24 * 3600.0
NOW = 1_800_000_000.0


def scan(*found, network=NET, stopped=False, router=ROUTER):
    rows = [d for d in (router, *found, THIS) if d]
    return devices.Scan(network, 253, "", tuple(rows), NOW, 5.0, stopped)


@pytest.fixture
def book(tmp_path):
    return str(tmp_path / "devices.json")


def by_address(view):
    return {e.device.address: e for e in view.entries}


def test_nothing_is_new_the_first_time_and_a_newcomer_is_for_a_day(book):
    first = devicebook.remember(scan(TV), book, NOW)
    check("the first scan of a network", first.first_scan and not any(e.new for e in first.entries), f"({first})")
    second = devicebook.remember(scan(TV, PHONE), book, NOW + 60)
    check("the phone is new, the rest are known", [e.device.address for e in second.entries if e.new]
          == ["192.0.2.6"] and not second.first_scan, f"({second})")
    check("still new in the evening", by_address(devicebook.remember(scan(TV, PHONE), book, NOW + DAY / 2))[
        "192.0.2.6"].new)
    check("not the day after", not by_address(devicebook.remember(scan(TV, PHONE), book, NOW + 2 * DAY))[
        "192.0.2.6"].new)


def test_a_device_that_does_not_answer_now_is_listed_with_when_it_was_seen(book):
    devicebook.remember(scan(TV, PHONE), book, NOW)
    view = devicebook.remember(scan(), book, NOW + 100)
    gone = [e for e in view.entries if not e.here]
    check("both, with what was known of them", sorted((e.device.address, e.name, e.last) for e in gone)
          == [("192.0.2.5", "tv", NOW), ("192.0.2.6", "", NOW)], f"({gone})")
    stopped = devicebook.remember(scan(stopped=True), book, NOW + 200)
    check("a stopped scan does not know who is missing", all(e.here for e in stopped.entries))


def test_a_name_of_the_persons_own_stays_with_the_device(book):
    devicebook.remember(scan(TV), book, NOW)
    check("written", devicebook.rename(TV.mac, "  TV in the\nliving room ", book) == "")
    moved = TV._replace(address="192.0.2.99", host="")
    check("at another address", by_address(devicebook.remember(scan(moved), book, NOW + 60))["192.0.2.99"].name
          == "TV in the living room")
    other = scan(TV, router=ROUTER._replace(mac="00-03-93-00-00-77"))
    check("and in another network", by_address(devicebook.remember(other, book, NOW + 90))["192.0.2.5"].own_name
          == "TV in the living room")
    devicebook.rename(TV.mac, " ", book)
    check("an empty name gives the network's back",
          by_address(devicebook.remember(scan(TV), book, NOW + 120))["192.0.2.5"].name == "tv")


def test_two_homes_with_the_same_addresses_are_two_networks(book):
    devicebook.remember(scan(TV), book, NOW)
    view = devicebook.remember(scan(PHONE, router=ROUTER._replace(mac="00-03-93-00-00-77")), book, NOW + 60)
    check("the other home starts afresh", view.first_scan and len(view.entries) == 3, f"({view})")


def test_a_router_the_scan_did_not_find_leaves_the_network_unknown(book):
    """Which home this is, only the router says. Taken for a new network it was remembered
    twice, and taken for the known one its devices could be another home's."""
    devicebook.remember(scan(TV, PHONE), book, NOW)
    devicebook.rename(TV.mac, "TV", book)
    before = open(book, encoding="utf-8").read()
    view = devicebook.remember(scan(TV._replace(mac="00-03-93-00-00-55"), TV, router=None), book, NOW + 60)
    check("the person's names are there", by_address(view)["192.0.2.5"].own_name == "TV", f"({view})")
    check("nobody is called new or missing", not view.first_scan and all(e.state == "here" for e in view.entries),
          f"({view})")
    check("and nothing is remembered", open(book, encoding="utf-8").read() == before)
    alone = scan(TV, router=None, network=NET._replace(router=""))
    check("a network that has no router is known by its addresses", devicebook.remember(alone, book, NOW + 90).first_scan
          and not devicebook.remember(alone, book, NOW + 99).first_scan)


def test_an_unnamed_device_is_forgotten_after_a_month_and_a_named_one_never(book):
    devicebook.remember(scan(TV, PHONE), book, NOW)
    devicebook.rename(TV.mac, "TV", book)
    view = devicebook.remember(scan(), book, NOW + 40 * DAY)
    check("only the named one is still listed", [e.name for e in view.entries if not e.here] == ["TV"],
          f"({view.entries})")
    text = open(book, encoding="utf-8").read()
    check("and the phone's address is out of the file", PHONE.mac not in text and TV.mac in text)


def test_the_file_does_not_grow_without_end(book, monkeypatch):
    monkeypatch.setattr(devicebook, "MOST_DEVICES", 5)
    monkeypatch.setattr(devicebook, "MOST_NETWORKS", 3)
    devicebook.rename(TV.mac, "TV", book)
    crowd = [devices.Device(f"192.0.2.{n}", f"DA-00-00-00-00-{n:02X}") for n in range(20, 40)]
    devicebook.remember(scan(TV, *crowd), book, NOW)
    for n in range(6):
        devicebook.remember(scan(router=ROUTER._replace(mac=f"00-03-93-00-01-0{n}")), book, NOW + n)
    data = json.load(open(book, encoding="utf-8"))
    check("networks, the latest ones", sorted(data["networks"]) == [f"00-03-93-00-01-0{n}" for n in (3, 4, 5)],
          f"({sorted(data['networks'])})")
    devicebook.remember(scan(TV, *crowd), book, NOW + 99)
    kept = json.load(open(book, encoding="utf-8"))["networks"][ROUTER.mac]["devices"]
    check("devices, the named one among them", len(kept) == 5 and TV.mac in kept, f"({sorted(kept)})")


@pytest.mark.parametrize("column, order", [
    ("address", "2 6 9 10"), ("name", "2 9 10 6"), ("maker", "9 10 2 6"), ("rtt", "2 10 9 6"),
    ("mac", "9 2 10 6"), ("state", "6 10 2 9"), ("a column nobody has", "2 6 9 10")])
def test_every_column_sorts_with_the_empty_cells_last(column, order):
    def entry(end, own, maker, rtt, mac, here=True, new=False):
        return devicebook.Entry(devices.Device(f"192.0.2.{end}", mac, "", maker, rtt), own, new, here, NOW + end)
    entries = [entry(10, "TV", "sony", 7, "B8-27-EB-00-00-01"), entry(9, "printer", "Brother", None, "00-03-93-00-00-01", here=False),
               entry(2, "box", "TP-Link", 1, "A4-D1-D2-00-00-01"), entry(6, "", "", None, "", new=True)]
    ends = [e.device.address.rsplit(".", 1)[1] for e in devicebook.sort(entries, column)]
    check(f"by {column}", ends == order.split(), f"({ends})")
    empty = {"name": "6", "maker": "6", "mac": "6"}.get(column)
    down = [e.device.address.rsplit(".", 1)[1] for e in devicebook.sort(entries, column, reverse=True)]
    check("the other way the empty cell stays last", empty is None or down[-1] == empty, f"({down})")


def test_half_of_an_unknown_network_is_not_kept_to_compare_with(book):
    devicebook.remember(scan(stopped=True), book, NOW)
    view = devicebook.remember(scan(TV), book, NOW + 60)
    check("the first whole scan is the first", view.first_scan and not any(e.new for e in view.entries), f"({view})")


def test_forget_empties_the_file(book):
    devicebook.remember(scan(TV), book, NOW)
    devicebook.rename(TV.mac, "TV", book)
    kept, _problem = devicebook.load(book)
    check("there is something to forget", kept["networks"] and kept["names"], f"({kept})")
    check("no problem", devicebook.forget(book) == "")
    text = open(book, encoding="utf-8").read()
    kept, _problem = devicebook.load(book)
    check("no address and no name is left", not kept["networks"] and not kept["names"] and TV.mac not in text and "TV" not in text)


def test_forget_takes_the_copies_of_a_broken_file_with_it(book, tmp_path, monkeypatch):
    """A file that could not be read is set aside whole, and with it went every name and
    hardware address "Forget everything" promised to delete."""
    with open(book, "wb") as handle:
        handle.write(GOOD[:-1])
    check("canary: the broken one is set aside", devicebook.remember(scan(TV), book, NOW).problem != "")
    aside = [p for p in tmp_path.iterdir() if ".corrupt-" in p.name]
    check("with what it knew", len(aside) == 1 and TV.mac in aside[0].read_text(encoding="utf-8"), f"({aside})")
    others = [tmp_path / name for name in ("devices.corrupt-notes.json", "other.corrupt-20261224-120000.json",
                                           "devices.corrupt-20261224-120000.json.bak")]
    for other in others:
        other.write_text("somebody's own", encoding="utf-8")
    check("no problem", devicebook.forget(book) == "")
    check("the copy is gone, and nobody else's file", sorted(p.name for p in tmp_path.iterdir())
          == sorted(["devices.json", *(p.name for p in others)]), f"({list(tmp_path.iterdir())})")

    held = tmp_path / "devices.corrupt-20261224-120000.json"
    held.write_text(TV.mac, encoding="utf-8")

    def refusing(path):
        raise PermissionError(f"held: {path}")
    monkeypatch.setattr(jsonfile.os, "remove", refusing)
    check("one that cannot be deleted is said", "held" in devicebook.forget(book))


def test_the_report_has_every_row_of_the_window(book):
    crowd = ROUTER._replace(rtt_ms=0, more=3)
    devicebook.remember(scan(TV, router=crowd), book, NOW - 60)
    devicebook.rename(PHONE.mac, "phone of a guest", book)
    answer = scan(PHONE, router=crowd, stopped=False)
    text = devicebook.report(answer, devicebook.remember(answer, book, NOW).entries)
    for part in ("Devices of 192.0.2.0/24 (Ethernet)", "253 addresses asked in 5.0 s\n", "ping < 1 ms  router",
                 "answers for 3 more addresses", "phone of a guest  random address  no answer to ping  new",
                 "this-pc  Apple  this computer", "tv  Apple  not found now, last seen 20"):
        check(f"it says {part!r}", part in text, f"({text})")
    check("a stopped one says so", "STOPPED" in devicebook.report(answer._replace(stopped=True), ()))


def test_a_file_that_cannot_be_written_is_said_and_the_scan_is_still_shown(tmp_path):
    folder = tmp_path / "devices.json"
    folder.mkdir()
    view = devicebook.remember(scan(TV), str(folder), NOW)
    check("the devices", len(view.entries) == 3)
    check("and the problem", view.problem != "", f"({view.problem!r})")


# -- a file somebody or something has been at ------------------------------------------------ #
GOOD = json.dumps({"format": 1, "names": {TV.mac: "TV"}, "networks": {ROUTER.mac: {
    "first": NOW, "devices": {TV.mac: {"address": "192.0.2.5", "host": "tv", "maker": "Apple",
                                       "first": NOW, "last": NOW}}}}}).encode()
# One odd value in each place of the file: drawn at random, most would never get past the
# outermost dictionary.
PLACES = [lambda v: v, lambda v: {"names": v}, lambda v: {"names": {TV.mac: v}}, lambda v: {"networks": v},
          lambda v: {"networks": {ROUTER.mac: v}}, lambda v: {"networks": {ROUTER.mac: {"first": v, "devices": {}}}},
          lambda v: {"networks": {ROUTER.mac: {"first": 1, "devices": v}}},
          lambda v: {"networks": {ROUTER.mac: {"first": 1, "devices": {TV.mac: v}}}},
          lambda v: {"networks": {ROUTER.mac: {"first": 1, "devices": {TV.mac: {
              "first": v, "last": 5, "address": v, "host": v}}}}},
          lambda v: {"networks": {ROUTER.mac: {"first": 1, "devices": {TV.mac: {"last": v}}}}}]
FILES = (st.builds(lambda place, value: json.dumps(place(value)).encode(), st.sampled_from(PLACES), json_values)
         | st.binary(max_size=60) | damaged([GOOD]))


def test_a_time_no_calendar_shows_is_no_time(book):
    """Windows shows no moment after the year 3000 and raises: one such row in the file, and
    the list could be neither drawn nor saved."""
    for last in (32_503_680_000, 9e10, 1e300, float("inf"), -5, True, "now"):
        network = {"first": NOW, "devices": {PHONE.mac: {"address": "192.0.2.6", "first": NOW, "last": last}}}
        with open(book, "w", encoding="utf-8") as handle:
            json.dump({"format": 1, "networks": {ROUTER.mac: network}}, handle)
        answer = scan(TV)
        view = devicebook.remember(answer, book, NOW)
        check(f"{last!r} is dropped", all(e.here for e in view.entries) or view.problem, f"({view})")
        check("and the rest can be written down", "192.0.2.5" in devicebook.report(answer, view.entries))


def the_memory_works_whatever_the_file_holds(raw, folder):
    path = folder()
    path.write_bytes(raw)
    view = devicebook.remember(scan(TV), str(path), NOW)
    assert [e.device.address for e in view.entries[:3]] == ["192.0.2.1", "192.0.2.5", "192.0.2.10"]
    assert all(isinstance(e.name, str) and len(e.name) <= 255 for e in view.entries)
    if view.problem:
        kept = [p.read_bytes() for p in path.parent.iterdir() if p.name.startswith(path.stem + ".corrupt")]
        assert raw in kept or path.read_bytes() == raw, "the broken file is nowhere"
    again = devicebook.remember(scan(TV), str(path), NOW + 60)
    assert not again.first_scan or view.problem
    json.loads(path.read_bytes())


@pytest.fixture(scope="module")
def folder(tmp_path_factory):
    root, number = tmp_path_factory.mktemp("books"), itertools.count()

    def new():
        path = root / str(next(number))
        path.mkdir()
        return path / "devices.json"
    return new


@inputs(250)
@given(raw=FILES)
def test_the_memory_works_whatever_the_file_holds(raw, folder):
    the_memory_works_whatever_the_file_holds(raw, folder)


def test_a_reader_that_trusts_the_file_is_noticed(monkeypatch, folder):
    monkeypatch.setattr(devicebook, "_when", lambda value: value)
    finds(lambda raw: the_memory_works_whatever_the_file_holds(raw, folder),
          raises=(TypeError, OverflowError, AssertionError, ValueError), raw=FILES)


def test_a_broken_file_that_is_written_over_is_noticed(monkeypatch, folder):
    """The canary for "nothing is lost": a reader that calls a broken file an empty one."""
    monkeypatch.setattr(devicebook, "read_json", lambda path, expect: ({}, "broken"))
    monkeypatch.setattr(devicebook, "write_json", lambda path, data, unread: jsonfile.write_json(path, data))
    with pytest.raises(AssertionError):
        the_memory_works_whatever_the_file_holds(b"{broken", folder)
