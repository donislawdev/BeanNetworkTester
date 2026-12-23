"""``--mcp``'s network checks (beantester/mcp/network.py): ping, port scan, the NAT
and STUN check and the driver cleanup, as an assistant gets them.

The network is stood in for where each check meets it - ``ping.send``, the scan's
``FakeNet`` and the NAT check's ``FakeNat`` from those tools' own tests - so what is
tested is what the assistant's tool makes of the answers: the rows, the totals, the
parts of a ping around a test, a scan read while it runs, and what never leaves the
computer (this network's public address). One scan connects for real, to a port this
test opens on loopback, so the tool is seen end to end once.
"""
import json
import socket
import threading
import time

import pytest

from beantester import capabilities, driver, i18n, icmp
from beantester.mcp import catalogue, gate, jobs, network, rights, sessions, tools
from beantester.nettools import Refused, diagnostics, nat, ping
from beantester.nettools import portscan as ps
from fakes import check
from test_nettools_nat import LOCAL, PUBLIC, FakeNat, quick  # noqa: F401 - quick: fast NAT
from test_nettools_portscan import Clock, FakeNet, a_plan

EVERYTHING = gate.Levels(True, True, "", "en")
REPLY = icmp.Echo(icmp.IP_SUCCESS, 5, 64)
LOST = icmp.Echo(icmp.IP_REQ_TIMED_OUT)


@pytest.fixture(autouse=True)
def _english():
    i18n.set_language(tools.LANGUAGE)


@pytest.fixture
def registry():
    connection = sessions.Registry(read_levels=lambda: EVERYTHING, watch_every=0.05)
    yield connection
    connection.close()


def _call(registry):
    return tools.Call(EVERYTHING, threading.Event(), "t", tools.no_progress, registry)


def call_tool(registry, name, arguments):
    tool = catalogue.BY_NAME[name]
    problem = tools.check(tool.input_schema, arguments)
    check(f"{name}: the arguments fit the schema", problem is None, f"({problem})")
    out = tool.handler(tools.whole_numbers(tool.input_schema, arguments), _call(registry))
    return out.get("structuredContent"), out


def _error(out):
    check("an error result", out.get("isError"), f"({out})")
    return out["content"][0]["text"]


# -- ping ------------------------------------------------------------------------- #

class Pinger:
    """Stands in for ``ping.send``: the answers in turn; ``before(n)`` runs as the
    n-th request goes, between the two marks the tool takes around it."""

    def __init__(self, answers=(REPLY,), before=lambda n: None):
        self.answers, self.before, self.sent = answers, before, 0

    def __call__(self, target, wait_s, size=icmp.SIZE):
        self.sent += 1
        self.before(self.sent)
        return self.answers[(self.sent - 1) % len(self.answers)]


@pytest.fixture
def pings_go(monkeypatch):
    """The system lets a ping out: a Linux runner without ICMP rights says it does
    not, and the tool stops at that before ``ping.send`` is asked."""
    monkeypatch.setattr(capabilities, "why_not", lambda name: None)


def test_a_ping_gives_each_answer_and_the_totals(registry, monkeypatch, pings_go):
    monkeypatch.setattr(ping, "send", Pinger((REPLY, LOST)))
    body, _ = call_tool(registry, "ping", {"address": "192.0.2.10", "count": 4,
                                           "every_s": 0.2})
    check("done in the call", body["state"] == jobs.DONE, f"({body})")
    check("the address", body["address"] == "192.0.2.10")
    totals = body["pings"]
    check("the totals", (totals["sent"], totals["replies"], totals["lost"],
                         totals["lost_percent"]) == (4, 2, 2, 50.0), f"({totals})")
    check("the round trip", totals["round_trip_ms"]["average"] == 5, f"({totals})")
    check("each answer in its own words",
          [row["result"] for row in body["rows"]] == ["reply", "no reply"] * 2,
          f"({body['rows']})")
    check("a reply's numbers", (body["rows"][0]["ms"], body["rows"][0]["ttl"]) == (5, 64))
    check("no parts without a test", "parts" not in body, f"({body})")


class _Test:
    """A test of this connection, as the tools see it."""
    id = "s1"
    state = "running"
    alive = True


def test_a_ping_is_cut_where_the_test_started_changed_and_stopped(registry, monkeypatch,
                                                                  pings_go):
    test = _Test()

    def before(n):
        if n == 3:
            registry.note_mark("START", test, "loss 10%")
        elif n == 5:
            registry.note_mark("CHANGE", test, "loss 50%")
        elif n == 7:
            test.alive = False          # STOP, noticed at the next look

    monkeypatch.setattr(ping, "send", Pinger(before=before))
    body, _ = call_tool(registry, "ping", {"address": "192.0.2.10", "count": 8,
                                           "every_s": 0.2})
    parts = body["parts"]
    check("before, started, changed, stopped",
          [p["test"] for p in parts] == ["none", "start", "change", "stop"], f"({parts})")
    check("each with what the test did then",
          [p.get("settings") for p in parts] == [None, "loss 10%", "loss 50%", None],
          f"({parts})")
    check("a ping that a moment cut through counts in no part",
          [row["n"] for row in body["rows"] if row.get("in_no_part")] == [3, 5, 7],
          f"({body['rows']})")
    check("each part counts its own", [p["sent"] for p in parts] == [2, 1, 1, 1],
          f"({parts})")
    check("the run counts all", body["pings"]["sent"] == 8)


def test_a_ping_that_cannot_go_says_why(registry, monkeypatch, pings_go):
    out = call_tool(registry, "ping", {"address": "999.1.1.1"})[1]
    check("a wrong address is refused in words", "999.1.1.1" in _error(out)
          or "address" in _error(out).lower(), f"({out})")

    def no_answer(name):
        raise OSError(11001, "not found")
    monkeypatch.setattr(ping, "_lookup", no_answer)
    body, _ = call_tool(registry, "ping", {"address": "nowhere.invalid"})
    check("a name not found is said in the result", "nowhere.invalid" in body["problem"],
          f"({body})")
    check("and nothing was counted", "pings" not in body)

    monkeypatch.setattr(capabilities, "why_not",
                        lambda name: "tools.ping.not_here_linux" if name == "ping" else None)
    text = _error(call_tool(registry, "ping", {"address": "192.0.2.10"})[1])
    check("a system that lets no ping out says so, as the window does",
          text == tools.english("tools.ping.not_here_linux"), f"({text})")


# -- port scan --------------------------------------------------------------------- #

def test_a_real_scan_of_a_port_opened_here_finds_it_open(registry):
    listener = socket.socket()
    listener.bind(("127.0.0.1", 0))
    listener.listen(5)
    port = listener.getsockname()[1]
    try:
        body, _ = call_tool(registry, "port_scan", {"address": "127.0.0.1",
                                                    "ports": str(port), "show": "all"})
    finally:
        listener.close()
    check("done in the call", body["state"] == jobs.DONE, f"({body})")
    check("TCP unless asked", body["protocols"] == ["TCP"], f"({body})")
    check("the port reads open", body["rows"] == [
        {"ports": str(port), "protocol": "TCP", "state": "open"}], f"({body['rows']})")
    check("and it is said to be this computer", body.get("own_address") is True)


def _slow_scan(open_ports, hold_after, holding):
    """A scan of ports 1-2000 that answers at once until ``hold_after`` port checks,
    then sets ``holding`` and holds until the job is stopped."""
    def scan(plan, progress):
        clock = Clock()
        script = {port: (ps.Answer(ps.OPEN), 0) for port in open_ports}
        net = FakeNet(clock, script)
        original = net.start

        def start(proto, port, wait_s):
            while progress.made >= hold_after and not progress.stopped:
                holding.set()
                time.sleep(0.005)
            return original(proto, port, wait_s)
        net.start = start
        return ps.scan(plan, progress, net=net, clock=clock)
    return scan


@pytest.mark.parametrize("tool", ["ping", "port_scan"])
def test_a_job_stopped_during_its_name_lookup_ends_then(registry, monkeypatch, tool):
    asked, held = threading.Event(), threading.Event()

    def dead_dns(name):
        asked.set()
        held.wait(120)
        return []
    monkeypatch.setattr(ping, "_lookup", dead_dns)
    monkeypatch.setattr(ping, "send", lambda *a, **k: pytest.fail("sent after Stop"))
    work = (network._Ping(ping.parse("slow.test"), 1, 4, 32, 1) if tool == "ping"
            else network._Scan(ping.parse("slow.test"), ps.parse_ports("22"), (ps.TCP,), "open"))
    out = jobs.run(_call(registry), tool, gate.ACT, work, work.progress, within=0.05)
    check("looking up", asked.wait(30))
    ended = call_tool(registry, "stop_job", {"job": out["structuredContent"]["job"]})[0]
    check("stopped, with the lookup still out", ended["state"] == jobs.STOPPED
          and not held.is_set(), f"({ended})")
    held.set()


def test_a_long_scan_shows_the_open_ports_so_far_and_stops(registry):
    # Read where the scan holds, not after a guessed time: a slow runner had not
    # reached the open ports half a second in.
    holding = threading.Event()
    work = network._Scan(None, None, (ps.TCP,), "open",
                         plan=lambda *asked, wanted: a_plan(range(1, 2001)),
                         scan=_slow_scan({22, 80}, 300, holding))
    out = jobs.run(_call(registry), "port_scan", gate.ACT, work, work.progress, within=0.05)
    first = out["structuredContent"]
    check("still running when the call answers", first["state"] == jobs.RUNNING, f"({first})")
    check("the scan reaches the point where it holds", holding.wait(30))
    body = call_tool(registry, "job_status", {"job": first["job"]})[0]
    check("job_status reads it running", body["state"] == jobs.RUNNING, f"({body})")
    so_far = body["so_far"]
    check("with the checks made so far", 300 <= so_far["port_checks"] < 2000
          and so_far["of"] == 2000, f"({so_far})")
    check("and the open ports found so far", so_far["open"] == ["TCP 22", "TCP 80"],
          f"({so_far})")
    ended = call_tool(registry, "stop_job", {"job": body["job"]})[0]
    check("stop_job stops it", ended["state"] == jobs.STOPPED, f"({ended})")
    check("short of the end, saying where", ended["port_checks"]["made"] < 2000
          and ended["stopped_at"].startswith("TCP"), f"({ended})")
    check("show 'open' gives the open ports only",
          [row["ports"] for row in ended["rows"]] == ["22", "80"], f"({ended['rows']})")
    check("and every state counted", ended["ports_by_state"]["TCP"]["open"] == 2,
          f"({ended['ports_by_state']})")


def test_a_scan_refuses_what_it_cannot_ask(registry):
    for arguments in ({"address": "0.0.0.0"}, {"address": "192.0.2.10", "ports": "0-70000"}):
        out = call_tool(registry, "port_scan", arguments)[1]
        check(f"{arguments}: refused in words, nothing started", out.get("isError")
              and not registry.jobs.all(), f"({out})")


# -- NAT and STUN ------------------------------------------------------------------- #

def _nat_body(registry, net, within=10.0):
    work = network._Nat(nat.Run(nat.parse_server("stun.test", "stun"),
                                nat.parse_server("turn.test", "turn"), net))
    return jobs.run(_call(registry), "nat_check", gate.ACT, work, work.progress,
                    within=within)["structuredContent"]


@pytest.mark.parametrize("router", ["nat", "no_nat"])
def test_the_public_address_never_reaches_the_assistant(registry, router):
    """This network's public address tells where the person is, and the assistant's
    answers go to its AI service. ``no_nat``: the computer has the public address
    itself, so its own address is the public one too."""
    net = FakeNat(no_nat=router == "no_nat")
    body = _nat_body(registry, net)
    text = json.dumps(body)
    public = LOCAL if router == "no_nat" else PUBLIC
    raw = [nat.words(row, "en") for row in net_rows(net)]
    check("canary: the check's own words carry the address",
          any(public in " ".join(words) for words in raw), f"({raw})")
    check("done", body["state"] == jobs.DONE, f"({body})")
    check("the address is in no word the assistant gets", public not in text, f"({text})")
    check("its place says it was held back",
          any(row["result"] == network.HIDDEN for row in body["rows"]), f"({body['rows']})")
    check("and why", "not given to AI assistants" in body["public_address"])
    check("every row of the check is there, in its words",
          [row["check"] for row in body["rows"]] == [words[0] for words in raw],
          f"({body['rows']})")


def net_rows(net):
    """The rows the check finds on ``net``, run again without the tool around it."""
    run = nat.Run(nat.parse_server("stun.test", "stun"), nat.parse_server("turn.test", "turn"),
                  FakeNat(no_nat=net.no_nat))
    while not run.done():
        run.step()
    return run.rows


def test_another_public_address_is_held_back_too():
    """A router that maps to a second public address for another server: the mapping
    row names it before the port, and that is held back as well."""
    rows = [nat.Step("public", nat.OK, "tools.nat.result.address", "tools.nat.detail.port_kept",
                     (("address", "203.0.113.7"), ("port", 4632), ("local", "192.0.2.20"),
                      ("local_port", 4632))),
            nat.Step("mapping", nat.WARN, "tools.nat.result.by_address",
                     "tools.nat.detail.dependent",
                     (("first", "4632"), ("second", "198.51.100.9 4700"), ("third", "-"),
                      ("other", 443)))]
    hidden = network._public(rows)
    check("both public addresses are found", hidden == {"203.0.113.7", "198.51.100.9"},
          f"({hidden})")
    mapping = dict(network.hide_public(rows[1], hidden).args)
    check("the other one is replaced, its port kept",
          mapping["second"] == f"{network.HIDDEN_OTHER} 4700", f"({mapping})")
    check("a port alone is left as it is", mapping["first"] == "4632")
    public = dict(network.hide_public(rows[0], hidden).args)
    check("the computer's own address stays", public["local"] == "192.0.2.20")


def test_the_computers_own_public_address_is_held_back_when_a_nat_gives_another():
    """A computer with a public address of its own behind a NAT that hands out
    another one: the address it sends from tells where it is as much."""
    row = nat.Step("public", nat.OK, "tools.nat.result.address", "tools.nat.detail.port_kept",
                   (("address", "203.0.113.7"), ("port", 4632), ("local", "1.1.1.1"),
                    ("local_port", 4632)))
    hidden = network._public([row])
    check("both are held back", hidden == {"203.0.113.7", "1.1.1.1"}, f"({hidden})")
    check("its place says so", dict(network.hide_public(row, hidden).args)["local"]
          == network.HIDDEN)
    lan = row._replace(args=(("address", "203.0.113.7"), ("local", "10.0.0.5")))
    check("canary: an address of the local network stays",
          network._public([lan]) == {"203.0.113.7"})


def test_a_stop_during_the_last_check_still_says_what_it_did_not_check():
    """The stop comes while the run's LAST job sends: the loop ends as 'done', and
    the rows that job never gave must still be there as not checked."""
    run = nat.Run(nat.parse_server("stun.test", "stun"), nat.parse_server("turn.test", "turn"),
                  FakeNat())
    work = network._Nat(run)
    stopped = threading.Event()

    class Job:
        @property
        def stopped(self):
            return stopped.is_set()
    while run.next < len(run.jobs) - 1:          # every job but the last, whole
        work.rows.extend(run.step())

    def last_job(wanted=None):
        run.next += 1                            # the last job is taken...
        stopped.set()                            # ...and the stop lands inside it
        return ()
    run.step = last_job
    check("the job says stopped", work.run(Job()) is False)
    check("the run knows it was stopped", run.stopped)
    left = [row.test for row in run.not_checked()]
    check("so the last job's rows are 'not checked'", left, f"({left})")


def test_a_stopped_nat_check_says_what_it_did_not_check(registry):
    net = FakeNat()

    def stop_at_the_first_send(_net):
        for job in registry.jobs.all():
            job.stop("the assistant stopped it")
    net.on_send = stop_at_the_first_send
    body = _nat_body(registry, net)
    check("stopped", body["state"] == jobs.STOPPED, f"({body})")
    skipped = [row for row in body["rows"] if row["state"] == nat.SKIPPED]
    check("the checks it did not make are rows that say so", skipped, f"({body['rows']})")


def test_the_nat_check_names_its_default_servers_and_refuses_bad_ones(registry):
    words = catalogue.BY_NAME["nat_check"].description
    for server in (nat.DEFAULT_STUN, nat.DEFAULT_TURN):
        host = server.split(":")[0]
        check(f"the description names {host}, the server it asks", host in words)
    out = call_tool(registry, "nat_check", {"stun_server": "a..b"})[1]
    check("a server that is no name is refused, nothing started",
          out.get("isError") and not registry.jobs.all(), f"({out})")


# -- the driver cleanup -------------------------------------------------------------- #

def test_the_driver_cleanup_refuses_whenever_it_would_break_something(registry,
                                                                     monkeypatch):
    monkeypatch.setattr(diagnostics, "cleanup_blocker",
                        lambda: "tools.diagnostics.clean_needs_admin")
    monkeypatch.setattr(driver, "is_windows", lambda: True)
    text = _error(call_tool(registry, "clean_up_driver", {})[1])
    check("without administrator rights: how the person can do it",
          text == rights.CLEANUP_NEEDS_ADMIN, f"({text})")

    monkeypatch.setattr(driver, "is_windows", lambda: False)
    body, out = call_tool(registry, "clean_up_driver", {})
    check("on Linux: nothing to clean, said as a result",
          not out.get("isError") and body["cleaned_up"] is False and body["said"], f"({out})")

    monkeypatch.setattr(diagnostics, "cleanup_blocker", lambda: "")
    monkeypatch.setattr(driver, "is_windows", lambda: True)
    monkeypatch.setattr(registry, "live", lambda: _Test())
    text = _error(call_tool(registry, "clean_up_driver", {})[1])
    check("never under this connection's own test", "s1" in text and "stop_session" in text,
          f"({text})")

    monkeypatch.setattr(registry, "live", lambda: None)
    monkeypatch.setattr(driver, "in_use_elsewhere", lambda: True)
    text = _error(call_tool(registry, "clean_up_driver", {})[1])
    check("never under another copy's", "another copy" in text, f"({text})")


def test_the_driver_cleanup_stands_down_and_hides_the_home_folder(registry, monkeypatch):
    asked = []
    home = sessions.os.path.expanduser("~")
    monkeypatch.setattr(diagnostics, "cleanup_blocker", lambda: "")
    monkeypatch.setattr(driver, "is_windows", lambda: True)
    monkeypatch.setattr(driver, "in_use_elsewhere", lambda: False)
    monkeypatch.setattr(driver, "cleanup_driver", lambda **kw: asked.append(kw) or [
        "WinDivert: stopped and removed", f"removed {home}{sessions.os.sep}Temp{sessions.os.sep}x"])
    body, _ = call_tool(registry, "clean_up_driver", {})
    check("it yields to another copy that took the driver meanwhile",
          asked == [{"yield_to_others": True}], f"({asked})")
    check("the lines come back", body["said"][0] == "WinDivert: stopped and removed")
    check("without the person's home folder", home not in json.dumps(body), f"({body})")


def test_refused_is_a_problem_not_a_crash(registry, monkeypatch):
    """A lookup the scan refuses on its worker is the job's ``problem``, not a failed job."""
    def refuse(target, matcher, protocols, wanted):
        raise Refused("tools.ping.refused.not_found", name="nowhere.invalid")
    work = network._Scan(None, None, (ps.TCP,), "open", plan=refuse)
    body = jobs.run(_call(registry), "port_scan", gate.ACT, work, work.progress,
                    within=5)["structuredContent"]
    check("done, with the reason", body["state"] == jobs.DONE
          and "nowhere.invalid" in body["problem"], f"({body})")
