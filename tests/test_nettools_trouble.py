"""The "Where is the problem?" tool (``beantester/nettools/trouble.py``): the verdict read
from the far end, the outage log, and the rounds over a fake network with its own clock."""
import pytest

from beantester import adapters as system_adapters
from beantester import dnsquery
from beantester.nettools import Refused, adapters, ping, reach, trouble
from beantester.nettools.trouble import (COMPUTER, FINE, INTERNET, NAMES, OK, PROVIDER, ROUTER, SILENT, SITE,
                                         UNKNOWN, UNSTEADY, Log, Route, Step, verdict)
from fakes import check

HOME = Route("Ethernet", 7, "192.0.2.10", "192.0.2.1", ("192.0.2.1",))


def steps(**states):
    return [Step(name, state) for name, state in states.items()]


@pytest.mark.parametrize("states, route, there, word", [
    # everything past a silent step answers: it only drops pings
    ({"router": SILENT, "provider": SILENT, "internet": OK, "names": OK}, HOME, False, FINE),
    ({"router": UNKNOWN, "internet": OK, "names": OK}, HOME, False, FINE),
    ({"router": OK, "provider": OK, "internet": OK, "names": SILENT}, HOME, False, "names"),
    ({"router": OK, "internet": OK, "names": OK, "site": SILENT}, HOME, False, "site_quiet"),
    ({"router": OK, "internet": OK, "names": SILENT, "site": SILENT}, HOME, False, "names"),
    ({"router": OK, "provider": OK, "internet": SILENT, "names": SILENT}, HOME, False, "provider"),
    ({"router": OK, "provider": SILENT, "internet": SILENT, "names": SILENT}, HOME, False, "line"),
    ({"router": UNKNOWN, "internet": SILENT, "names": SILENT}, HOME, True, "line"),
    ({"router": UNKNOWN, "internet": SILENT, "names": SILENT}, HOME, False, "router"),
    ({"router": SILENT, "provider": SILENT, "internet": SILENT, "names": SILENT}, HOME, False, "router"),
    ({"router": OK, "internet": SILENT, "names": OK, "site": OK}, HOME, False, "only_site"),
    ({"internet": SILENT, "names": SILENT}, HOME._replace(router=""), False, "line"),
    ({"internet": SILENT, "names": SILENT}, Route(trouble="no_adapter"), False, "no_adapter"),
    ({"internet": SILENT, "names": SILENT}, Route(trouble="no_address"), False, "no_address"),
    # the system says there is no way out, and there is one all the same
    ({"internet": OK, "names": OK}, Route(trouble="no_router"), False, FINE)])
def test_the_verdict_is_read_from_the_far_end(states, route, there, word):
    said = verdict(route, steps(**states), there)
    check("the word", said == word, f"({said})")
    check("and the report has a sentence for it", said in trouble.VERDICTS)


def stats(sent, lost=0, jumps=0):
    made = ping.Stats()
    for n in range(sent):
        reach.add(made, reach.Answer(None if n < lost else 20 + jumps * (n % 2)))
    return made


@pytest.mark.parametrize("router, provider, internet, word", [
    ((60,), (60,), (60,), FINE), ((60, 6), (60, 6), (60, 6), UNSTEADY + ROUTER), ((60,), (60, 6), (60, 6), UNSTEADY + PROVIDER),
    ((60,), (60,), (60, 6), UNSTEADY + INTERNET), ((60, 0, 40), (60, 0, 40), (60, 0, 40), UNSTEADY + ROUTER),
    ((60, 30), (60,), (60,), FINE),         # it answers pings badly and carries traffic well
    ((60, 6), (60,), (60, 6), UNSTEADY + INTERNET),
    ((60, 2), (60, 2), (60, 2), FINE),      # 3 percent
    ((8, 4), (8, 4), (8, 4), FINE),         # too few to say
    ((12, 1), (12, 1), (12, 1), FINE)])     # one lost packet is one lost packet
def test_a_poor_line_is_blamed_on_the_first_step_that_all_later_ones_share(router, provider, internet, word):
    listed = [Step(COMPUTER, OK), Step(ROUTER, OK, stats=stats(*router)), Step(PROVIDER, OK, stats=stats(*provider)),
              Step(INTERNET, OK, stats=stats(*internet)), Step(NAMES, OK)]
    said = verdict(HOME, listed)
    check("the step", said == word, f"({said})")


# -- the log ------------------------------------------------------------------------------ #
def logged(*rounds, every=2.0):
    log = Log()
    for n, word in enumerate(rounds):
        if word is not None:            # None: a round the computer slept through
            log.add(1000 + n * every, word)
    return [(o.started - 1000, o.ended and o.ended - 1000, o.verdict) for o in log.outages]


def test_two_failed_rounds_are_an_outage_from_the_first_of_them():
    check("one is not", logged(FINE, "line", FINE) == [])
    check("two are", logged(FINE, "line", "line", FINE) == [(2, 6, "line")], f"({logged(FINE, 'line', 'line', FINE)})")
    check("a poor line is no outage", logged(FINE, "unsteady_router", "unsteady_router") == [])
    check("still going on", logged("router", "router", "router") == [(0, None, "router")])
    check("the later rounds know better what it was", logged("line", "line", "router", FINE) == [(0, 6, "router")])
    check("two of them", logged("line", "line", FINE, "site", "site", FINE) == [(0, 4, "line"), (6, 10, "site")])


def test_a_computer_that_slept_did_not_lose_its_connection():
    asleep = [None] * 11
    check("awake again and fine", logged(FINE, *asleep, FINE) == [])
    check("an outage ends where the clock stopped", logged("line", "line", *asleep, "line", FINE) == [(0, 2, "line")])


def test_a_clock_set_back_makes_no_outage_shorter_than_nothing():
    log = Log()
    for at, word in ((1000, "line"), (1001, "line"), (400, FINE)):
        log.add(at, word)
    check("not negative", [trouble.length(o, 400) for o in log.outages] == [0.0], f"({log.outages})")


def test_the_log_keeps_the_latest_and_counts_the_rest(monkeypatch):
    monkeypatch.setattr(trouble, "MOST_OUTAGES", 2)
    log = Log()
    for n in range(12):
        log.add(1000 + 2 * n, FINE if n % 3 == 2 else "line")
    check("two kept, two counted", len(log.outages) == 2 and log.forgotten == 2, f"({log.outages})")


def test_the_outages_sort_by_every_column_and_the_latest_come_first_without_one():
    kinds = [word for word in trouble.VERDICTS if word != FINE][:3]
    logged = (trouble.Outage(100.0, 130.0, kinds[0]), trouble.Outage(200.0, 205.0, kinds[1]),
              trouble.Outage(300.0, None, kinds[2]))          # the last one is still going on
    def starts(column, reverse=False):
        return [int(o.started) for o in trouble.sort(logged, column, reverse, now=310.0)]
    check("without a column", starts(None) == [300, 200, 100], f"({starts(None)})")
    check("by start and by end", starts("started") == starts("ended") == [100, 200, 300])
    check("by length, the one still going on by what it has lasted", starts("length") == [200, 300, 100],
          f"({starts('length')})")
    check("the other way", starts("length", True) == [100, 300, 200])
    words = [trouble.VERDICTS[o.verdict] for o in trouble.sort(logged, "what", False, now=310.0)]
    check("by what was wrong", words == sorted(words) and len(set(words)) == 3, f"({words})")


# -- the rounds ------------------------------------------------------------------------------ #
class Net(trouble.System):
    """A network whose places answer or not, by name; the clock moves with sleep alone."""

    def __init__(self, **down):
        self.t, self.route_now, self.down = 1000.0, HOME, set(down)
        self.asked, self.hops, self.proxy, self.found = [], [], False, True

    def now(self):
        return self.t

    clock = now

    def sleep(self, seconds):
        self.t += seconds

    def route(self):
        return self.route_now

    def measure(self, place, _wait_s, how="", port=0):
        self.asked.append((place.address, how, port))
        name = {"192.0.2.1": "router", "198.51.100.7": "site"}.get(place.address, "internet")
        return reach.Answer(None if name in self.down or place.address in self.down else 10)

    def hop(self, address, hops):
        self.hops.append(hops)
        who = {2: "192.168.5.1", 3: "", 4: "203.0.113.4", 5: "203.0.113.5", 6: address}[hops]
        return (who, 15) if who and "provider" not in self.down else ("", None)

    def name(self, server, _name):
        return dnsquery.Reply(None if "names" in self.down or server in self.down else 0, (), 4)

    def system_finds(self, _name, _wanted=None):
        return ("192.0.2.77",) if self.found else ()

    def resolve(self, place, wanted=None):
        if not self.found:
            raise Refused("tools.ping.not_found", name=place.typed)
        return place._replace(target=place.target._replace(address="198.51.100.7"))

    def router_is_there(self, _route):
        return False

    def uses_proxy(self):
        return self.proxy


def words(look):
    return {s.name: s.state for s in look.steps}


def test_a_round_asks_the_whole_way():
    net = Net()
    check_ = trouble.Check(reach.parse("example.com"), None, net)
    look = check_.run(3)
    check("every step answers", words(look) == dict.fromkeys(trouble.STEPS, OK), f"({look.steps})")
    addresses = {s.name: s.address for s in look.steps}
    check("the provider is the first answering hop past the router and past a second router at home",
          addresses[PROVIDER] == "203.0.113.4", f"({addresses})")
    check("and is asked by the same short life", net.hops[-1] == 4, f"({net.hops})")
    check("fine", look.verdict == FINE and look.rounds == 3 and trouble.total(look) == (0, 0, 0.0))


def test_an_answer_that_came_after_its_round_is_not_this_rounds():
    """A round walks away after its time, and what a thread learns later goes nowhere: the
    place kept its last answer itself, and an outage began a round late."""
    place = trouble._Asked(lambda _how, _port: reach.Answer(7), "192.0.2.1")
    place.count(place.ask(True))
    check("in time", place.last_ms == 7 and place.answered_once)
    place.ask(True)
    place.count(reach.Answer())
    check("late", place.last_ms is None, f"({place.last_ms})")


def test_an_outage_is_seen_logged_and_over():
    net = Net()
    run = trouble.Check(None, None, net)
    run.run(12)
    net.down |= {"provider", "internet", "names"}
    first = run.step()
    check("one failed round after good ones may be a lost packet", first.verdict == FINE
          and words(first)[INTERNET] == SILENT, f"({first.verdict})")
    net.t += 2
    look = run.step()
    check("two are the line", look.verdict == "line" and look.outages[-1].ended is None, f"({look})")
    check("which a hotel's login page looks like", "tools.trouble.hint.login" in trouble.hints(look))
    net.down.clear()
    net.t += 2
    look = run.step()
    check("over", look.outages[-1].ended == net.t and trouble.total(look) == (1, 4.0, 4.0), f"({look.outages})")
    text = trouble.report(look)
    check("the report has it", "Outages: 1, 4 s in total, the longest 4 s" in text
          and "the router is there, nothing past it answers" in text, f"({text})")


def test_a_problem_that_is_there_from_the_start_is_said_at_once():
    look = trouble.Check(None, None, Net(router=1, provider=1, internet=1, names=1)).step()
    check("in the first round", look.verdict == "router", f"({look})")


def test_one_company_blocking_one_public_address_is_no_loss():
    net = Net()
    net.down.add("1.1.1.1")
    look = trouble.Check(None, None, net).run(20)
    outside = next(s for s in look.steps if s.name == INTERNET)
    check("the other one speaks for the internet", outside.address == "8.8.8.8" and outside.stats.lost == 0
          and look.verdict == FINE, f"({outside})")


def test_a_place_that_never_answered_is_looked_for_again_only_now_and_then():
    net = Net(site=1)
    trouble.Check(reach.parse("example.com"), None, net).run(6)
    ways = [how for address, how, _port in net.asked if address == "198.51.100.7"]
    check("every way in rounds 1 and 6, a ping between", ways == ["", "ping", "ping", "ping", "ping", ""], f"({ways})")


def test_a_server_that_never_answered_may_just_be_silent():
    """A game server that drops pings works, and was said to be down, in an outage without an
    end - with advice about the spelling of a name that had been found."""
    look = trouble.Check(reach.parse("example.com"), None, Net(site=1)).run(4)
    check("not a server that went down", look.verdict == "site_quiet" and trouble.works(look.verdict)
          and words(look)[SITE] == SILENT, f"({look})")
    check("and no outage", look.outages == (), f"({look.outages})")
    net = Net()
    run = trouble.Check(reach.parse("example.com"), None, net)
    run.run(2)
    net.down.add("site")
    look = run.run(6)
    check("one that answered before went down", look.verdict == "site" and look.outages[-1].verdict == "site",
          f"({look})")


def test_names_are_believed_from_the_system_only_until_the_server_answered():
    net = Net(names=1)
    run = trouble.Check(None, None, net)
    check("encrypted DNS: the server never answers a plain question", run.run(2).verdict == FINE)
    net.down.clear()
    run.run(3)
    net.down.add("names")
    check("a server that did answer has failed", run.run(6).verdict == "names")


def test_a_name_that_cannot_be_found_and_then_can():
    net = Net()
    net.found = False
    run = trouble.Check(reach.parse("example.com"), None, net)
    look = run.run(2)
    check("said as it is, and no outage", words(look)[SITE] == SILENT and look.verdict == "site_missing"
          and look.outages == (), f"({look})")
    net.found = True
    check("looked up again", words(run.run(7))[SITE] == OK)


def test_a_vpn_and_a_proxy_are_said_and_a_new_way_out_starts_afresh():
    net = Net()
    net.proxy = True
    run = trouble.Check(None, None, net)
    run.run(4)
    net.route_now = HOME._replace(vpn=True, router="192.0.2.254")
    net.down |= {"internet", "names"}
    look = run.run(8)
    check("no provider step inside a tunnel", PROVIDER not in words(look), f"({look.steps})")
    check("both hints", {"tools.trouble.hint.vpn", "tools.trouble.hint.proxy"} <= set(trouble.hints(look)))


def test_a_reading_of_the_cards_that_fails_does_not_end_the_watch(monkeypatch):
    noted = []
    monkeypatch.setattr(trouble.crashlog, "note", lambda exc, area: noted.append(area))
    net = Net()
    run = trouble.Check(None, None, net)
    run.run(2)

    def failing():
        raise OSError("busy")
    net.route = failing
    check("the last known way is used", run.run(4).verdict == FINE and noted == ["nettools.trouble"] * 2, f"({noted})")


def test_stop_ends_the_run_at_once():
    progress = trouble.Progress()
    net = Net()
    sleep = net.sleep

    def stopping(seconds):
        progress.stop()
        sleep(seconds)
    net.sleep = stopping
    look = trouble.Check(None, progress, net).run()
    check("after the round that was made", look is progress.look and look.rounds == 1, f"({look.rounds})")


# -- the way out of this computer ----------------------------------------------------------------- #
def _adapter(name, mac="00-03-93-00-00-10", addresses=("192.0.2.10",), gateways=("192.0.2.1",), internet=(),
             up=True, dns=("192.0.2.53",), stub=()):
    row = system_adapters.AdapterRow(
        name, 7, 0, name, "", 6, 1 if up else 2, mac, 1500, None, None, True, "",
        tuple(system_adapters.AddressRow(ip, 6 if ":" in ip else 4, 24, 3, 3, 4) for ip in addresses),
        tuple(gateways), tuple(dns), "", 25, 25, tuple(stub))
    return adapters.Adapter(row, 0, internet)


VM = _adapter("VM", addresses=("198.51.100.1",), gateways=())


@pytest.mark.parametrize("listed, wanted", [
    ([VM, _adapter("LAN", internet=(4, 6))], dict(adapter="LAN", router="192.0.2.1", vpn=False, trouble="", version=4)),
    ([_adapter("LAN"), _adapter("Tunnel", mac="", gateways=(), internet=(4,))],
     dict(adapter="LAN", router="192.0.2.1", vpn=True, trouble="")),
    ([_adapter("Dial-up", mac="", gateways=(), internet=(4,))], dict(adapter="Dial-up", router="", vpn=False, trouble="")),
    ([_adapter("LAN", up=False)], dict(adapter="", trouble="no_adapter")),
    ([_adapter("LAN", addresses=("169.254.7.7", "fe80::1"), gateways=())], dict(adapter="LAN", own="", trouble="no_address")),
    ([VM, _adapter("LAN", up=False)], dict(adapter="VM", trouble="no_router")),
    ([_adapter("LAN", addresses=("fe80::1", "2001:db8::5"), gateways=("fe80::9",), internet=(6,))],
     dict(version=6, own="2001:db8::5", router="fe80::9", trouble="")),
    ([_adapter("LAN", internet=(4,), dns=("127.0.0.53", "192.0.2.53"), stub=("127.0.0.53",))], dict(dns=("192.0.2.53",))),
    ([_adapter("LAN", internet=(4,), dns=("127.0.0.53",), stub=("127.0.0.53",))], dict(dns=("127.0.0.53",)))])
def test_the_way_out_is_read_from_the_adapters(listed, wanted):
    route = trouble.route_of(adapters.Snapshot(tuple(listed), 0.0, 1.0, True))
    got = {key: getattr(route, key) for key in wanted}
    check("read", got == wanted, f"({route})")
