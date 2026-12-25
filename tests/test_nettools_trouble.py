"""The "Where is the problem?" tool (``beantester/nettools/trouble.py``): the verdict read
from the far end, the outage log, and the rounds over a fake network with its own clock."""
import itertools
import threading

import pytest

from beantester import adapters as system_adapters
from beantester import dnsquery, icmp, neighbours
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
    check("two of them", logged("line", "line", FINE, "site", "site", FINE) == [(0, 4, "line"), (6, 10, "site")])


@pytest.mark.parametrize("rounds, cause", [
    (["line"] * 3 + ["site"], "line"),          # the line is back, the server a round later
    (["line"] * 1800 + ["names"] * 2, "line"),  # an hour without a line, the DNS server back last
    (["line"] + ["router"] * 5 + ["line"], "router"),   # a router going down and coming back
    (["line", "router"], "router"),             # as many of each: the later one
    (["router", "line", "router", "line"], "line"),
    (["line"] * 2 + ["names"] * 3, "names")])
def test_an_outage_is_put_down_to_what_most_of_its_rounds_said(rounds, cause):
    said = logged(FINE, *rounds, FINE)
    check("one outage, this cause", [o[2] for o in said] == [cause], f"({said})")
    check("from its first round to the end", [o[:2] for o in said] == [(2, 2 + 2 * len(rounds))], f"({said})")


def test_an_outage_is_not_put_down_to_what_the_one_before_it_was():
    said = logged(*["line"] * 5, FINE, "site", "site", FINE)
    check("each its own", [o[2] for o in said] == ["line", "site"], f"({said})")
    said = logged(FINE, *["line"] * 5, FINE, "line", FINE, "site", "site")
    check("nor to a lost packet between them", [o[2] for o in said] == ["line", "site"], f"({said})")
    said = logged(*["line"] * 5, *[None] * 11, "router", "router", FINE)
    check("nor to the one the computer slept in", [o[2] for o in said] == ["line", "router"], f"({said})")


def test_an_outage_still_going_on_says_what_it_mostly_was_so_far():
    log, said = Log(), []
    for n, word in enumerate(["line", "line", "names", "names", "names"]):
        log.add(1000 + 2 * n, word)
        said.append(log.outages[-1].verdict if log.outages else "")
    check("it follows the rounds", said == ["", "line", "line", "names", "names"], f"({said})")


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
    check("two kept, two counted", len(log.outages) == 2 and log.forgotten == (2, 8.0, 4.0), f"({log.outages})")
    look = trouble.Look(HOME, (), FINE, tuple(log.outages), log.forgotten, 12, 1000.0, 1022.0, False)
    check("a day without internet stays in the totals", trouble.total(look) == (4, 16.0, 4.0), f"({trouble.total(look)})")
    check("and the report says how many it does not list", "(2 older ones not listed)" in trouble.report(look))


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

    def measure(self, place, _wait_s, how="", port=0, _wanted=None):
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


@pytest.mark.parametrize("state, there", [
    (neighbours.MET, True),
    (neighbours.KNOWN, True),       # being asked again, which a router that is there is every half a minute
    (neighbours.ABSENT, False), (None, False)])
def test_a_router_that_answers_nothing_is_there_until_its_hardware_stops_answering(monkeypatch, state, there):
    """The line behind such a router was down, and every 40 s the router was blamed for 5 s."""
    table = {"192.0.2.9": neighbours.Neighbour(neighbours.MET)}
    if state:
        table[HOME.router] = neighbours.Neighbour(state, "00-03-93-0A-0B-0C")
    monkeypatch.setattr(trouble.neighbours, "read", lambda index: table if index == HOME.if_index else {})
    said = trouble.System().router_is_there(HOME)
    check("there", said is there, f"({state}: {said})")


@pytest.mark.parametrize("echo, want", [
    (icmp.Echo(icmp.IP_TTL_EXPIRED_TRANSIT, reply_from="203.0.113.4", error_ms=3), ("203.0.113.4", 3)),
    (icmp.Echo(icmp.IP_SUCCESS, 7, 60, "1.1.1.1"), ("1.1.1.1", 7)),
    (icmp.Echo(icmp.IP_REQ_TIMED_OUT), ("", None)),
    (icmp.Echo(icmp.IP_DEST_NET_UNREACHABLE, reply_from="192.0.2.1", error_ms=1), ("", None))])
def test_the_way_to_the_provider_is_timed_by_the_system(monkeypatch, echo, want):
    """As the other places of a round are. A clock round the call counted this thread's wait
    for its turn as well, and the provider was blamed where the line past it jumped."""
    monkeypatch.setattr(trouble.icmp, "echo", lambda *_a, **_kw: echo)
    late = itertools.count(10.0, 0.5)
    system = trouble.System()
    monkeypatch.setattr(system, "clock", lambda: next(late), raising=False)
    said = system.hop("1.1.1.1", 2)
    check("who and how far", said == want, f"({said})")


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
    answer = place.ask(True)
    check("asking counts nothing", not place.latest and not place.answered_once)
    place.count(answer)
    check("the round does", place.answers_now and place.last_ms == 7 and place.answered_once)


def test_a_round_that_walked_away_is_not_changed_by_what_comes_after_it(monkeypatch):
    monkeypatch.setattr(trouble, "ROUND_WITHIN_S", 0.3)
    net = Net(names=1)                  # a DNS server that answers no plain question
    run = trouble.Check(None, None, net)
    check("the system's lookup is believed", run.step().verdict == FINE)
    go_on, measure = threading.Event(), net.measure

    def late(place, *how):
        if place.address == HOME.router:
            go_on.wait(120)
        return measure(place, *how)

    def late_name(_server, _name):
        go_on.wait(120)
        return dnsquery.Reply(0, (), 4)
    net.measure, net.name = late, late_name
    look = run.step()
    check("silent when its time was up", words(look)[ROUTER] == words(look)[NAMES] == SILENT, f"({look.steps})")
    go_on.set()
    for thread in threading.enumerate():
        if thread.name == "ask":
            thread.join(30)
    check("and still, once the answers are there", not run._asked[ROUTER][0].answers_now and not run._direct_names)


def test_the_time_shown_is_that_of_the_address_shown():
    """8.8.8.8's 50 ms stood next to 1.1.1.1 in a round only the first of them answered."""
    net = Net()
    answers = {"1.1.1.1": iter([10, 10, 10, None]), "8.8.8.8": iter([None, None, 50, 50])}
    measure = net.measure
    net.measure = lambda place, *how: (reach.Answer(next(answers[place.address])) if place.address in answers
                                       else measure(place, *how))
    look = trouble.Check(None, None, net).run(4)
    outside = next(s for s in look.steps if s.name == INTERNET)
    check("the better one, its own time, and the internet answers", (outside.address, outside.ms, outside.state)
          == ("1.1.1.1", 10, OK), f"({outside})")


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


def test_another_way_out_has_another_dns_server_to_learn_about():
    """Home's DNS server answered plain questions. The hotel's does not and its names work,
    and that was an outage from the first round on."""
    net = Net()
    run = trouble.Check(None, None, net)
    run.run(3)
    net.route_now = HOME._replace(own="198.51.100.10", router="198.51.100.1", dns=("198.51.100.53",))
    net.down.add("names")
    check("believed from the system again", run.run(6).verdict == FINE)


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
    # two cards, each with one version of IP: the one asked is the one that has it
    ([_adapter("Phone", addresses=("2001:db8::7",), gateways=("fe80::9",), internet=(6,)), _adapter("LAN", internet=(4,))],
     dict(adapter="LAN", own="192.0.2.10", router="192.0.2.1", version=4, vpn=False)),
    ([_adapter("LAN", internet=(6,)), _adapter("Tunnel", mac="", gateways=(), internet=(4,))],
     dict(adapter="LAN", router="192.0.2.1", version=4, vpn=True, trouble="")),
    ([_adapter("LAN", internet=(4,), dns=("127.0.0.53", "192.0.2.53"), stub=("127.0.0.53",))], dict(dns=("192.0.2.53",))),
    ([_adapter("LAN", internet=(4,), dns=("127.0.0.53",), stub=("127.0.0.53",))], dict(dns=("127.0.0.53",)))])
def test_the_way_out_is_read_from_the_adapters(listed, wanted):
    route = trouble.route_of(adapters.Snapshot(tuple(listed), 0.0, 1.0, True))
    got = {key: getattr(route, key) for key in wanted}
    check("read", got == wanted, f"({route})")
