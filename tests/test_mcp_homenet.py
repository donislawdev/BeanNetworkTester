"""``--mcp``'s checks of a network and a line (beantester/mcp/homenet.py): its devices, where
the problem is, several servers together, lag under load - as an assistant gets them.

What the checks compute has its own tests (``test_nettools_devices.py`` and its neighbours);
the network is stood in for here. Tested is what an assistant's tool makes of the answers, and
above all what it leaves out: an answer goes to an AI service.
"""
import json
import threading
import time

import pytest

from beantester import capabilities, i18n
from beantester.mcp import catalogue, gate, homenet, jobs, sessions, tools
from beantester.nettools import adapters, compare, devicebook, devices, loadlag, ping, reach, trouble
from fakes import check
from test_mcp_network import call_tool

EVERYTHING = gate.Levels(True, True, "", "en")
NET = devices.Network("Ethernet", 7, "192.0.2.20", "00-03-93-00-00-20", "192.0.2.0/24", "192.0.2.1", True)
OTHER = NET._replace(adapter="Wi-Fi", network="198.51.100.0/24", internet=False)
ROWS = (devices.Device("192.0.2.1", "00-1A-2B-00-00-01", "", "Ayecom", 1, devices.ROUTER),
        devices.Device("192.0.2.20", "00-03-93-00-00-20", "my-laptop", "Apple", None, devices.THIS),
        devices.Device("192.0.2.31", "6E-11-22-33-44-55", "phone"))


@pytest.fixture(autouse=True)
def _here(monkeypatch):
    i18n.set_language(tools.LANGUAGE)
    for name in ("ping", "devices"):
        monkeypatch.setattr(capabilities.CAPABILITIES[name].module, "supported", lambda: True)


@pytest.fixture
def registry():
    connection = sessions.Registry(read_levels=lambda: EVERYTHING, watch_every=0.05)
    yield connection
    connection.close()


def start(registry, name, work, within=30.0):
    call = tools.Call(EVERYTHING, threading.Event(), "t", tools.no_progress, registry)
    return jobs.run(call, name, gate.ACT, work, work.progress, within=within)["structuredContent"]


def until(said, what):
    ends = time.monotonic() + 30
    while not said():
        assert time.monotonic() < ends, what
        time.sleep(0.005)


def stats(*times):
    made = ping.Stats()
    for ms in times:
        reach.add(made, reach.Answer(ms))
    return made


# -- the devices ------------------------------------------------------------------------ #

def scan_of(rows=ROWS, **more):
    def scan(network, progress):
        progress.planned, progress.made, progress.found = 253, 253, len(rows) - 1
        return devices.Scan(network, 253, "", rows, 1000.0, 9.4, progress.stopped)._replace(**more)
    return scan


def test_the_devices_come_without_hardware_addresses_and_without_the_persons_names(
        registry, monkeypatch):
    monkeypatch.setattr(devicebook, "load", lambda *a: pytest.fail("the person's names were read"))
    monkeypatch.setattr(devicebook, "remember", lambda *a: pytest.fail("the memory was changed"))
    body = start(registry, "network_devices", homenet._Devices(
        "", networks=lambda: (NET, OTHER), scan=scan_of()))
    check("done", body["state"] == jobs.DONE, f"({body})")
    check("each device in words", body["devices"] == [
        {"address": "192.0.2.1", "is": "router", "network_card_made_by": "Ayecom", "ping_ms": 1},
        {"address": "192.0.2.20", "is": "this computer"},
        {"address": "192.0.2.31", "name": "phone", "random_hardware_address": True,
         "ping_ms": "no answer"}], f"({body['devices']})")
    check("the other network is named", body["other_networks_of_this_computer"] == [OTHER.network])
    said = json.dumps(body)
    check("canary: the rows had MAC addresses to leave out", all(row.mac for row in ROWS))
    check("no MAC address anywhere", not any(row.mac in said for row in ROWS), f"({said})")
    check("what it means, in English", any("2" in line for line in body["what_it_means"]), f"({body})")


def test_a_network_of_public_addresses_says_not_whose_it_is(registry):
    """A server, or a company with addresses of its own: there every row is a public address."""
    ours = NET._replace(own="8.8.4.20", network="8.8.4.0/24", router="8.8.4.1")
    rows = (devices.Device("8.8.4.1", "00-1A-2B-00-00-01", "gw-8-8-4-1.isp.test", "Ayecom", 1, devices.ROUTER),
            devices.Device("8.8.4.20", "00-03-93-00-00-20", "my-laptop", "Apple", None, devices.THIS))
    body = start(registry, "network_devices", homenet._Devices(
        "", networks=lambda: (ours, NET), scan=scan_of(rows, narrowed="8.8.4.0/24")))
    check("the devices, without their addresses and the names that spell them", body["devices"] == [
        {"address": homenet.HIDDEN, "is": "router", "network_card_made_by": "Ayecom", "ping_ms": 1},
        {"address": homenet.HIDDEN, "is": "this computer"}], f"({body['devices']})")
    other = start(registry, "network_devices", homenet._Devices(
        "", networks=lambda: (NET, ours), scan=scan_of()))
    wrong = start(registry, "network_devices", homenet._Devices(
        "203.0.113.0/24", networks=lambda: (NET, ours), scan=scan_of()))
    check("canary: each of them names the network", all(homenet.HIDDEN in json.dumps(b) for b in (body, other, wrong)))
    for said in (body, other, wrong):
        check("its address is nowhere", "8.8.4" not in json.dumps(said) and "8-8-4" not in json.dumps(said), f"({said})")


def test_a_network_this_computer_is_not_in_is_not_scanned(registry):
    def scan(*_asked):
        pytest.fail("scanned")
    for wanted, networks, said in (("203.0.113.0/24", (NET, OTHER), NET.network), ("", (), "network")):
        body = start(registry, "network_devices", homenet._Devices(
            wanted, networks=lambda found=networks: found, scan=scan))
        check(f"{wanted!r} of {len(networks)}: said in words", said in body["problem"], f"({body})")
    chosen = start(registry, "network_devices", homenet._Devices(
        OTHER.network, networks=lambda: (NET, OTHER), scan=scan_of()))
    check("a network named is the one scanned", chosen["network"] == OTHER.network, f"({chosen})")

    not_ready = "tools.adapters.error_not_ready"
    for error, said in ((adapters.Unreadable(not_ready, "x"), i18n.T(not_ready)), (OSError("no table"), "no table")):
        def broken(error=error):
            raise error
        body = start(registry, "network_devices", homenet._Devices("", networks=broken, scan=scan))
        check(f"{error!r} is a sentence", said in body["problem"], f"({body})")


def test_a_device_scan_is_read_while_it_runs_and_stops(registry):
    def scan(network, progress):
        progress.planned, progress.made, progress.found = 253, 100, 4
        while not progress.stopped:
            time.sleep(0.005)
        return scan_of()(network, progress)
    work = homenet._Devices("", networks=lambda: (NET,), scan=scan)
    first = start(registry, "network_devices", work, within=0.05)
    until(lambda: work.going is not None and work.going.found == 4, "the scan never began")
    body = call_tool(registry, "job_status", {"job": first["job"]})[0]
    check("how far it is", body["so_far"] == {"addresses_decided": 100, "of": 253, "devices": 4}, f"({body})")
    ended = call_tool(registry, "stop_job", {"job": first["job"]})[0]
    check("stopped, with what it had", ended["state"] == jobs.STOPPED and len(ended["devices"]) == 3,
          f"({ended})")


# -- where the problem is ------------------------------------------------------------------ #

class Steps:
    """A check's step list, one Look a round, without a network."""

    def __init__(self, looks):
        self.looks = looks

    def check(self, site, progress, system=None):
        self.site = site
        outer = self

        class Check:
            def run(self, rounds=0):
                for look in outer.looks[:rounds or None]:
                    progress.look = look
                while not rounds and not progress.stopped:
                    time.sleep(0.005)
                return progress.look
        return Check()


def look(word, *steps, outages=(), rounds=10, **route):
    return trouble.Look(trouble.Route("Ethernet", 7, **route), steps, word, tuple(outages), trouble.Forgotten(), rounds,
                        1000.0, 2000.0, False)


def test_the_problem_is_named_and_whose_network_it_is_is_not(registry, monkeypatch):
    fake = Steps([look(
        trouble.PROVIDER_DOWN,
        trouble.Step(trouble.COMPUTER, trouble.OK, "2a02:a31a:1::5"),
        trouble.Step(trouble.ROUTER, trouble.OK, "192.168.1.1", 1, stats(1, 1, 2)),
        trouble.Step(trouble.PROVIDER, trouble.OK, "83.0.12.1", 9, stats(9, 9)),
        trouble.Step(trouble.INTERNET, trouble.SILENT, "1.1.1.1", None, stats(None, None)),
        trouble.Step(trouble.NAMES, trouble.SILENT, "8.8.8.8"),
        trouble.Step(trouble.SITE, trouble.SILENT, "104.16.1.1"),
        outages=[trouble.Outage(1500.0, 1560.0, trouble.LINE_DOWN),
                 trouble.Outage(1900.0, None, trouble.PROVIDER_DOWN)])])
    monkeypatch.setattr(trouble, "Check", fake.check)
    body = call_tool(registry, "find_problem", {"server": "play.example.com:443"})[0]
    check("the typed server is asked", (fake.site.target.name, fake.site.port) == ("play.example.com", 443))
    check("the sentence", body["verdict"] == i18n.T("tools.trouble.verdict.provider"), f"({body})")
    addresses = {row["place"]: row["address"] for row in body["path"]}
    check("its own and the provider's public addresses are hidden, the rest is not", addresses == {
        "this computer": homenet.HIDDEN, "router": "192.168.1.1",
        "the internet provider's network": homenet.HIDDEN, "internet": "1.1.1.1",
        "DNS server": "8.8.8.8", "the typed server": "104.16.1.1"}, f"({addresses})")
    said = json.dumps(body)
    check("nowhere else either", "83.0.12.1" not in said and "2a02:" not in said, f"({said})")
    outages = body["outages"]
    check("the outages, the latest first", outages["count"] == 2 and outages["seconds_in_total"] == 160
          and [o["to"] == "still going on" for o in outages["latest"]] == [True, False], f"({outages})")


def test_a_watch_until_stopped_keeps_its_last_look(registry, monkeypatch):
    monkeypatch.setattr(jobs, "ANSWER_WITHIN_S", 0.05)
    fake = Steps([look(trouble.FINE, trouble.Step(trouble.COMPUTER, trouble.OK), rounds=n) for n in (1, 2)])
    monkeypatch.setattr(trouble, "Check", fake.check)
    work = homenet._Trouble(None, 0)
    first = start(registry, "find_problem", work, within=0.05)
    until(lambda: work.going is not None and work.going.look is not None and work.going.look.rounds == 2,
          "no look")
    body = call_tool(registry, "job_status", {"job": first["job"]})[0]
    check("read while it runs", body["state"] == jobs.RUNNING and body["rounds"] == 2, f"({body})")
    ended = call_tool(registry, "stop_job", {"job": first["job"]})[0]
    check("stopped, still there", ended["state"] == jobs.STOPPED and ended["rounds"] == 2, f"({ended})")


# -- servers and the busy line ----------------------------------------------------------------- #

def test_servers_are_given_best_first_with_the_reason_a_name_led_nowhere(registry, monkeypatch):
    def row(typed, times, how="ping", port=0, problem=()):
        place = reach.parse(typed)
        address = "" if problem else "104.16.1.1"
        return compare.Row(place._replace(target=place.target._replace(address=address)), stats(*times), how,
                           port, problem)
    rows = [row("far.test", (80, 82)), row("near.test", (9, 10, 9), reach.TCP, 443),
            row("dead.test", (None,)), row("typo.test", (), problem=(
                "tools.ping.refused.not_found", {"name": "typo.test"}))]
    asked = []

    def fake(places, rounds, progress):
        asked.append(([p.typed for p in places], rounds))
        return compare.Comparison(compare.best_first(rows), rounds, 1000.0, 10.0, False)
    monkeypatch.setattr(homenet._Compare.__init__, "__defaults__", ((), fake))
    body = call_tool(registry, "compare_servers",
                     {"servers": ["far.test", "near.test", "dead.test", "typo.test"], "rounds": 10})[0]
    check("asked as given", asked == [(["far.test", "near.test", "dead.test", "typo.test"], 10)], f"({asked})")
    check("best first", [r["server"] for r in body["servers"]]
          == ["near.test", "far.test", "dead.test", "typo.test"], f"({body})")
    near = body["servers"][0]
    check("its numbers", (near["average_ms"], near["lowest_ms"], near["measured_by"])
          == (9, 9, "TCP port 443"), f"({near})")
    check("no answer and no address are two things", body["servers"][2]["result"] == "no answer"
          and "typo.test" in body["servers"][3]["problem"], f"({body['servers']})")
    check("a sentence", "near.test" in body["what_it_means"], f"({body['what_it_means']})")


def test_lag_under_load_says_what_it_waits_for_and_then_the_verdict(registry):
    go_on = threading.Event()

    def measure(progress):
        progress.phase, progress.speed = loadlag.WAITING, loadlag.Speed(1.5e6, 2e5)
        go_on.wait(120)
        return loadlag.Result("1.1.1.1", stats(10, 11), stats(150, 160), loadlag.Speed(1e5),
                              loadlag.Speed(9e7), False, 1000.0, False)
    work = homenet._LoadLag(measure=measure)
    first = start(registry, "lag_under_load", work, within=0.05)
    until(lambda: work.going is not None and work.going.phase == loadlag.WAITING, "it never waited")
    body = call_tool(registry, "job_status", {"job": first["job"]})[0]
    check("the person has something to do", "ask the person" in body["now"]
          and body["download_mbit_s"] == "1.5", f"({body})")
    go_on.set()
    until(lambda: not registry.jobs.get(first["job"]).alive, "it never ended")
    body = call_tool(registry, "job_status", {"job": first["job"]})[0]
    check("the verdict and both parts", body["verdict"] == loadlag.VERDICTS[loadlag.BAD]
          and body["quiet"]["median_ms"] == 10 and body["under_load"]["download_mbit_s"] == "90.0"
          and "SQM" in body["what_helps"], f"({body})")


# -- all of them --------------------------------------------------------------------------------- #

@pytest.mark.parametrize("name, arguments", [
    ("find_problem", {"server": "host:99999"}), ("find_problem", {"server": "a b"}),
    ("compare_servers", {"servers": [" , "]}),
    ("compare_servers", {"servers": ["ok.test", "bad:port"]})])
def test_what_cannot_be_asked_is_refused_and_starts_nothing(registry, name, arguments):
    out = call_tool(registry, name, arguments)[1]
    check("refused in words", out.get("isError") and not registry.jobs.all(), f"({out})")


@pytest.mark.parametrize("name", ["network_devices", "find_problem", "compare_servers", "lag_under_load"])
def test_a_system_that_lacks_it_says_so_and_a_running_test_is_mentioned(registry, monkeypatch, name):
    arguments = {"servers": ["a.test"]} if name == "compare_servers" else {}
    monkeypatch.setattr(capabilities, "why_not", lambda _name: "tools.not_here")
    out = call_tool(registry, name, arguments)[1]
    check("not here", out.get("isError") and not registry.jobs.all(), f"({out})")
    check("a test that runs is said", homenet._notes(tools.Call(
        EVERYTHING, threading.Event(), "t", tools.no_progress,
        type("Live", (), {"live": lambda self: object()})())) == [homenet.SESSION_NOTE])
    check("the description promises what is left out", name not in ("network_devices", "find_problem")
          or "not given to you" in catalogue.BY_NAME[name].description)
