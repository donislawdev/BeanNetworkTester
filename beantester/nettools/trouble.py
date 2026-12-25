"""Where is the problem?: this computer, the router, the provider or the internet - no tkinter.

"The internet does not work" has five causes, and each is repaired by somebody else. So
every round asks the places on the way out, all at the same moment, and one sentence says
where the way breaks (``verdict``):

    this computer -> router -> the provider's network -> the internet -> names -> your server

The way is read FROM ITS FAR END. Routers may ignore pings and work, and one hop in eight
answers nobody (measured 2026-12-24): when the internet answers, whoever is silent before it
is not a problem.

Left running it keeps the outages with their times, which is what a provider asks for on the
phone. What is sent each round (twice a second for the first ten, then every two seconds,
from Check to Stop): a ping to the router, one that the provider's first device answers, one
each to 1.1.1.1 and 8.8.8.8 (Cloudflare's and Google's public DNS servers; their IPv6
addresses on a network without IPv4; a TCP connection to port 443 or 80 where pings are
dropped), a question for the name of one of those two to this computer's DNS server, and a
ping to the person's own server when they typed one.
"""
import collections
import ipaddress
import time
from typing import NamedTuple

from .. import crashlog, dnsquery, icmp, neighbours
from . import Refused, adapters, order, ping, portcheck, proxy, reach, together

COMPUTER, ROUTER, PROVIDER, INTERNET, NAMES, SITE = STEPS = (
    "computer", "router", "provider", "internet", "names", "site")
OK, SILENT, UNKNOWN = STATES = ("ok", "silent", "unknown")

OUTSIDE = {4: ("1.1.1.1", "8.8.8.8"), 6: ("2606:4700:4700::1111", "2001:4860:4860::8888")}
ASKED_NAMES = ("one.one.one.one", "dns.google")
FURTHEST_HOP = 6                # the provider's first device is looked for this far out
SECOND_ROUTER = ipaddress.ip_network("192.168.0.0/16")

WAIT_S = 1.0
# The system's own lookup can hold a call for 10 to 20 s when the DNS server is dead.
ROUND_WITHIN_S = 4.0
FIRST_ROUNDS, FIRST_EVERY_S = 10, 0.5       # an answer within seconds, then a slow watch
EVERY_S = 2.0
SEARCH_EVERY = 5                # rounds between two searches for a place that never answered
RECENT = 60                     # rounds the quality is judged by: the last two minutes
LEAST_ANSWERS = 10
LOST_PCT, LEAST_LOST, JUMPS_MS = 5, 2, 30
OUTAGE_ROUNDS = 2               # one lost round is a lost packet, two are an outage
# A hole in the clock longer than any round: the computer slept, the line did not fail.
ASLEEP_S = 20
MOST_OUTAGES = 500

NO_ADAPTER, NO_ADDRESS, NO_ROUTER = "no_adapter", "no_address", "no_router"
FINE, UNSTEADY = "fine", "unsteady_"
# What ``verdict`` says besides the three above, each a sentence "tools.trouble.verdict.*".
ROUTER_DOWN, LINE_DOWN, PROVIDER_DOWN = "router", "line", "provider"
NAMES_DOWN, SITE_DOWN, ONLY_SITE = "names", "site", "only_site"
# A server that never answered in this run is not a server that went down: it may ignore
# pings, or its name may be misspelled. Neither is an outage.
SITE_QUIET, SITE_MISSING = "site_quiet", "site_missing"


class Route(NamedTuple):
    """The way out of this computer, as the system has it now."""
    adapter: str = ""
    if_index: int = 0
    own: str = ""
    router: str = ""
    dns: tuple = ()
    version: int = 4
    vpn: bool = False           # the way out goes through a tunnel, not through ``adapter``
    trouble: str = ""           # NO_ADAPTER, NO_ADDRESS, NO_ROUTER: no way out at all


class Step(NamedTuple):
    name: str
    state: str = UNKNOWN
    address: str = ""
    ms: int | None = None       # the last answer's
    stats: ping.Stats | None = None     # of the last RECENT rounds, once it has answered
    missing: bool = False       # no address was found for its name


class Outage(NamedTuple):
    started: float
    ended: float | None         # None: still going on
    verdict: str


class Forgotten(NamedTuple):
    """What is still known of the outages too old to be listed: they count in the totals."""
    number: int = 0
    seconds: float = 0.0
    longest: float = 0.0

    def and_one(self, seconds):
        return Forgotten(self.number + 1, self.seconds + seconds, max(self.longest, seconds))


class Look(NamedTuple):
    """Everything the window shows, as of the last round."""
    route: Route
    steps: tuple                # of Step
    verdict: str
    outages: tuple              # of Outage, the oldest first
    forgotten: Forgotten        # the older ones, no longer listed
    rounds: int
    started: float
    at: float
    proxy: bool                 # the system is set to use a proxy


class Progress(portcheck.Progress):
    def __init__(self):
        super().__init__()
        self.look = None


# -- the way out ------------------------------------------------------------------------ #
def route_of(snapshot):
    """The ``Route`` in an adapter list. The router is the one of the real network card even
    when a VPN carries the traffic: the tunnel goes through it too."""
    up = [a for a in snapshot.adapters if a.up]
    out = [a for a in up if a.internet]
    # A tunnel has no hardware address. A dial-up line has none either, and is the way out.
    cards = [a for a in up if a.row.mac] or out
    if not cards:
        return Route(trouble=NO_ADAPTER)
    version = 4 if any(4 in a.internet for a in out) or not out else 6
    # The card that carries this version of IP: another one may have only the other.
    card = min(cards, key=lambda a: (version not in a.internet, not a.internet, not a.row.gateways))
    own = next((x.ip for x in card.row.addresses if x.version == version and not _made_up(x.ip)), "")
    router = next((g for g in card.row.gateways if _version(g) == version), "")
    servers = [s for s in card.row.dns_servers if s not in card.row.stub_dns] or card.row.dns_servers
    trouble = NO_ROUTER if own else NO_ADDRESS
    return Route(card.row.name, card.row.if_index, own, router, tuple(servers[:2]), version,
                 bool(out) and version not in card.internet, "" if out else trouble)


def _version(address):
    try:
        return ipaddress.ip_address(address).version
    except ValueError:
        return 0


def _made_up(address):
    """169.254.x.x and fe80::: what a computer gives itself when no router gave it one."""
    return ipaddress.ip_address(address).is_link_local


class System:
    """Everything the check asks of the computer and the network, in one place the tests replace."""
    now = staticmethod(time.time)
    clock = staticmethod(time.monotonic)
    sleep = staticmethod(time.sleep)
    measure = staticmethod(reach.measure)
    resolve = staticmethod(reach.resolve)
    system_finds = staticmethod(reach.host_of)

    def route(self):
        return route_of(adapters.read())

    def hop(self, address, hops):
        """``(who answered, ms)`` for the device ``hops`` away, "" when nobody did.

        The system's own time, as for every other place of the round. A clock round the
        call also counts how long this thread waited for its turn: 1 to 49 ms on a virtual
        machine whose provider answered in 0 (2026-12-25), enough to blame a steady one."""
        echo = icmp.echo(ipaddress.ip_address(address), int(WAIT_S * 1000), hops=hops)
        if echo.status == icmp.IP_SUCCESS:
            return echo.reply_from, echo.rtt_ms or 0
        if echo.status == icmp.IP_TTL_EXPIRED_TRANSIT:
            return echo.reply_from, echo.error_ms or 0
        return "", None

    def name(self, server, name):
        return dnsquery.ask(server, name, WAIT_S)

    def router_is_there(self, route):
        """The router's hardware answers this computer, pings or not. ``KNOWN`` counts too:
        the system asks a router that is there again every half a minute or so, and for some
        5 s of it is not sure (8 of 61 rounds, 2026-12-25). One that went away is ``ABSENT``
        as soon as that question stays without an answer."""
        entry = neighbours.read(route.if_index).get(route.router)
        return entry is not None and entry.state != neighbours.ABSENT

    def uses_proxy(self):
        return proxy.in_use(proxy.read())


# -- one place, over the rounds ------------------------------------------------------------ #
class _Asked:
    """One place that is asked every round, and its last answers."""

    def __init__(self, ask, address=""):
        self._ask, self.address = ask, address
        self.latest = collections.deque(maxlen=RECENT)
        self.how, self.port = "", 0

    @property
    def answered_once(self):
        return bool(self.how)

    @property
    def answers_now(self):
        """Whether it answered in the last round."""
        return bool(self.latest) and self.latest[-1].ms is not None

    @property
    def last_ms(self):
        """Its latest answer's time, of this round or an earlier one."""
        return next((a.ms for a in reversed(self.latest) if a.ms is not None), None)

    def ask(self, search):
        """One question. A place that never answered is asked every way there is only when
        ``search``: each way waits a second."""
        return self._ask(self.how or ("" if search else reach.PING), self.port)

    def count(self, answer):
        """On the round's own thread, so a late answer of a stopped round changes nothing."""
        if answer.ms is not None and not self.how:
            self.how, self.port = answer.how, answer.port
        self.latest.append(answer)

    def stats(self):
        stats = ping.Stats()
        for answer in self.latest:
            reach.add(stats, answer)
        return stats


def poor(stats):
    """Whether these answers are bad enough to be felt."""
    return bool(stats) and stats.sent >= LEAST_ANSWERS and (
        (stats.lost >= LEAST_LOST and stats.lost_pct() >= LOST_PCT)
        or (stats.jitter() or 0) >= JUMPS_MS)


# -- the verdict ------------------------------------------------------------------------------ #
def verdict(route, steps, router_is_there=False):
    """The word for where the problem is, from the far end back."""
    state = {step.name: step.state for step in steps}
    if state.get(INTERNET) == OK:
        if state.get(NAMES) == SILENT:
            return NAMES_DOWN
        return _site_trouble(steps) or _quality(steps)
    if state.get(SITE) == OK:
        return ONLY_SITE
    if route.trouble:
        return route.trouble
    if state.get(PROVIDER) == OK:
        return PROVIDER_DOWN
    past_the_router = state.get(ROUTER) == OK or router_is_there or not route.router
    return LINE_DOWN if past_the_router else ROUTER_DOWN


def _site_trouble(steps):
    """What is wrong with the person's own server alone, "" for nothing."""
    site = next((step for step in steps if step.name == SITE and step.state == SILENT), None)
    if site is None:
        return ""
    if site.missing:
        return SITE_MISSING
    return SITE_QUIET if site.stats is None else SITE_DOWN


def _quality(steps):
    """FINE, or the first step from which every later one is poor too. A step that is poor
    with good ones behind it only answers pings badly."""
    on_the_way = [s for s in steps if s.name in (ROUTER, PROVIDER, INTERNET, SITE) and s.stats]
    blamed = ""
    for step in reversed(on_the_way):
        if not poor(step.stats):
            break
        blamed = step.name
    return UNSTEADY + blamed if blamed else FINE


def works(word):
    """Whether the connection works, whatever else there is to say about it."""
    return word in (FINE, SITE_QUIET, SITE_MISSING) or word.startswith(UNSTEADY)


class Log:
    """The outages of a run. One failed round is a lost packet; the second in a row makes an
    outage that began with the first. What it is put down to is what most of its rounds said:
    the way comes back one place after another, so its last round often blames another one."""

    def __init__(self):
        self.outages, self.forgotten = [], Forgotten()
        self._failing_since, self._failed, self._last = None, 0, None
        self._said = {}             # rounds of this outage by verdict, the last one said at the end

    @property
    def in_doubt(self):
        """One round failed after good ones: the next one tells whether it was a lost packet."""
        return self._failed == 1

    def add(self, at, word):
        if self._last is not None and at - self._last > ASLEEP_S:
            self._end(self._last)       # the computer slept: what happened meanwhile is unknown
        self._last = at
        if works(word):
            self._end(at)
            return
        self._failed += 1
        self._said[word] = self._said.pop(word, 0) + 1
        if self._failing_since is None:
            self._failing_since = at
        if self._failed == OUTAGE_ROUNDS:
            self.outages.append(Outage(self._failing_since, None, self._cause()))
            if len(self.outages) > MOST_OUTAGES:
                self.forgotten = self.forgotten.and_one(length(self.outages.pop(0), at))
        elif self._failed > OUTAGE_ROUNDS:
            self.outages[-1] = self.outages[-1]._replace(verdict=self._cause())

    def _cause(self):
        """What most rounds of this outage said. Of as many, the later: a router going down
        looks like the line first."""
        return max(reversed(self._said), key=self._said.__getitem__)

    def _end(self, at):
        if self._failed >= OUTAGE_ROUNDS:
            self.outages[-1] = self.outages[-1]._replace(ended=max(at, self.outages[-1].started))
        self._failing_since, self._failed, self._said = None, 0, {}


# -- the check --------------------------------------------------------------------------------- #
class Check:
    """A run from Check to Stop. ``step()`` is one round; ``run`` keeps the pace. Made and
    run on a worker: it reads the system's settings."""

    def __init__(self, site=None, progress=None, system=None):
        self.progress = progress or Progress()
        self.system = system or System()
        self.started, self.rounds, self.log = self.system.now(), 0, Log()
        self._site, self._site_missing = site, False
        self._route, self._asked = None, {}
        self._shown = ""
        self._direct_names = False      # the DNS server answered a direct question once
        self._proxy = self._ask_quietly(self.system.uses_proxy, False)

    def _wanted(self):
        return not self.progress.stopped

    @staticmethod
    def _ask_quietly(ask, otherwise):
        """An extra fact that must not end the check when it cannot be had."""
        try:
            return ask()
        except Exception as exc:
            crashlog.note(exc, "nettools.trouble")
            return otherwise

    # .. the places ..
    def _set_out(self, route):
        """Whom to ask on this way out. A changed way starts their answers afresh, and what
        was learned of the DNS server before it."""
        self._route, self._direct_names, asked = route, False, {}
        if route.router:
            asked[ROUTER] = [self._place(route.router)]
        asked[INTERNET] = [self._place(address) for address in OUTSIDE[route.version]]
        if SITE in self._asked:
            asked[SITE] = self._asked[SITE]
        self._asked = asked

    def _place(self, address):
        place = reach.at(address)
        return _Asked(self._way_to(place), address)

    def _way_to(self, place):
        return lambda how, port: self.system.measure(place, WAIT_S, how, port, self._wanted)

    def _find_provider(self):
        """The first device past the router that answers, by pings that live too short."""
        route = self._route
        if route.trouble or route.vpn or route.version != 4 or PROVIDER in self._asked:
            return
        target = OUTSIDE[4][0]
        hops = range(2, FURTHEST_HOP + 1)
        answers = together.together(lambda n: self.system.hop(target, n), hops, wanted=self._wanted)
        for n, answer in zip(hops, answers, strict=True):
            who = answer[0] if answer else ""
            if who and who not in (route.router, target) and ipaddress.ip_address(who) not in SECOND_ROUTER:
                def ask(_how, _port, n=n):
                    return reach.Answer(self.system.hop(target, n)[1])
                self._asked[PROVIDER] = [_Asked(ask, who)]
                return

    def _find_site(self):
        if self._site is None or SITE in self._asked:
            return

        def look_up(site):
            try:
                return self.system.resolve(site, wanted=self._wanted)
            except Refused:
                return site

        place = together.together(look_up, [self._site], wanted=self._wanted,
                                  within_s=ROUND_WITHIN_S)[0]
        self._site_missing = place is None or not place.address
        if not self._site_missing:
            self._asked[SITE] = [_Asked(self._way_to(place), place.address)]

    # .. one round ..
    def step(self):
        """Ask everybody once. Returns the ``Look``, or None when stopped meanwhile."""
        search = self.rounds % SEARCH_EVERY == 0
        # One reading of the cards that fails must not end a watch of many hours.
        route = self._ask_quietly(self.system.route, self._route) or Route()
        if route != self._route:
            self._set_out(route)
        if search:
            self._find_site()
            self._find_provider()
        places = [place for listed in self._asked.values() for place in listed]
        jobs = [lambda place=place: place.ask(search) for place in places] + [self._names]
        answers = together.together(lambda job: job(), jobs, at_once=len(jobs), wanted=self._wanted,
                                    within_s=ROUND_WITHIN_S)
        if self.progress.stopped:
            return None
        # Only here, on the round's own thread: an answer that came too late is no answer.
        for place, answer in zip(places, answers, strict=False):
            place.count(answer or reach.Answer())
        named = answers[-1] or (False, "", None)
        self._direct_names = self._direct_names or (named[0] and named[1] != "")
        return self._look(*named)

    def _names(self):
        """``(works, server, ms)``, the server "" when it was not the one that answered. The
        server itself is asked; where it never answers such a question (encrypted DNS, a
        VPN's own), the system's lookup is believed instead."""
        name = ASKED_NAMES[self.rounds % len(ASKED_NAMES)]
        for server in self._route.dns:
            if not self._wanted():
                return None
            reply = self.system.name(server, name)
            if reply.works:
                return True, server, reply.took_ms
        if self._direct_names:
            return False, self._route.dns[0] if self._route.dns else "", None
        return bool(self.system.system_finds(name, self._wanted)), "", None

    def _look(self, works_now, server, ms):
        route, steps = self._route, []
        steps.append(Step(COMPUTER, SILENT if route.trouble else OK, route.own))
        steps += [self._read(name) for name in (ROUTER, PROVIDER, INTERNET) if name in self._asked]
        steps.append(Step(NAMES, OK if works_now else SILENT, server, ms))
        if SITE in self._asked:
            steps.append(self._read(SITE))
        elif self._site is not None:    # its address is not known, or not yet
            steps.append(Step(SITE, SILENT if self._site_missing else UNKNOWN, self._site.typed,
                              missing=self._site_missing))
        there = False
        if steps[1].name == ROUTER and steps[1].state == UNKNOWN:
            there = self._ask_quietly(lambda: self.system.router_is_there(route), False)
        word = verdict(route, steps, there)
        at = self.system.now()
        self.log.add(at, word)
        self.rounds += 1
        if not self._shown or not self.log.in_doubt:
            self._shown = word
        look = Look(route, tuple(steps), self._shown, tuple(self.log.outages), self.log.forgotten,
                    self.rounds, self.started, at, self._proxy)
        self.progress.look, self.progress.made = look, self.rounds
        return look

    def _read(self, name):
        """The Step of a place: of the better of the two outside, so that one company
        blocking one of them is not a line that loses half of everything."""
        listed = self._asked[name]
        best = min(listed, key=lambda place: (not place.answered_once, place.stats().lost_pct()))
        stats = best.stats() if best.answered_once else None
        if any(place.answers_now for place in listed):
            return Step(name, OK, best.address, best.last_ms, stats)
        # A place that never answered may simply not answer pings.
        silent = best.answered_once or name in (INTERNET, SITE)
        return Step(name, SILENT if silent else UNKNOWN, best.address, None, stats)

    def run(self, rounds=0):
        """Rounds until Stop, or ``rounds`` of them. Returns the last ``Look`` (None: stopped
        before the first). On a worker."""
        while self._wanted():
            at = self.system.clock()
            if self.step() is None or (rounds and self.rounds >= rounds):
                break
            every = FIRST_EVERY_S if self.rounds < FIRST_ROUNDS else EVERY_S
            while self._wanted() and (left := at + every - self.system.clock()) > 0:
                self.system.sleep(min(left, together.POLL_S))
        return self.progress.look


# -- what the outages add up to --------------------------------------------------------------------- #
def length(outage, now):
    return max(0.0, (outage.ended or now) - outage.started)


def sort(outages, column, reverse, now):
    """``outages`` by one column of the window's table; the latest first without one."""
    keys = {"started": lambda o: o.started, "ended": lambda o: o.ended or now,
            "length": lambda o: length(o, now), "what": lambda o: VERDICTS[o.verdict]}
    latest_first = outages[::-1]
    return order.by(latest_first, keys[column], reverse) if column in keys else list(latest_first)


def total(look):
    """``(how many outages, seconds without a connection, the longest one)``."""
    lengths, old = [length(outage, look.at) for outage in look.outages], look.forgotten
    return len(lengths) + old.number, sum(lengths) + old.seconds, max([old.longest, *lengths])


def hints(look):
    """i18n keys of what else is worth knowing next to the verdict."""
    said = []
    if look.verdict == LINE_DOWN:
        said.append("tools.trouble.hint.login")
    if not works(look.verdict) and look.proxy:
        said.append("tools.trouble.hint.proxy")
    if look.route.vpn:
        said.append("tools.trouble.hint.vpn")
    return tuple(said)


# -- the report, in English like every report of the tab ---------------------------------------------- #
VERDICTS = {
    FINE: "everything answers",
    NO_ADAPTER: "no network card is connected",
    NO_ADDRESS: "the network card is connected, but no router gave it an address",
    NO_ROUTER: "a network card is connected, but none has a way out to the internet",
    ROUTER_DOWN: "the router does not answer",
    LINE_DOWN: "the router is there, nothing past it answers",
    PROVIDER_DOWN: "the provider's network answers, the internet does not",
    NAMES_DOWN: "the internet answers, the DNS server does not",
    SITE_DOWN: "the internet answers, your server does not",
    ONLY_SITE: "your server answers, the public addresses do not",
    SITE_QUIET: "the internet answers, your server never did (it may ignore pings)",
    SITE_MISSING: "the internet answers, no address was found for your server's name",
    UNSTEADY + ROUTER: "unsteady from the router on (Wi-Fi or the cable to it)",
    UNSTEADY + PROVIDER: "unsteady from the provider's network on",
    UNSTEADY + INTERNET: "unsteady past the provider's network",
    UNSTEADY + SITE: "unsteady only on the way to your server",
}


def _time(at):
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(at))


def report(look):
    count, down, longest = total(look)
    lines = [f"Where is the problem?, {_time(look.started)} to {_time(look.at)}, {look.rounds} rounds",
             f"Now: {VERDICTS[look.verdict]}"]
    for step in look.steps:
        line = f"  {step.name}: {step.state}" + (f", {step.address}" if step.address else "")
        if step.ms is not None:
            line += f", {step.ms} ms"
        if step.stats is not None:
            line += f", lost {step.stats.lost_pct():.0f}%, jitter {step.stats.jitter() or 0} ms"
        lines.append(line)
    if look.route.vpn:
        lines.append("  the way out goes through a VPN")
    lines.append(f"Outages: {count}" + (f", {down:.0f} s in total, the longest {longest:.0f} s"
                                        if count else ""))
    if look.forgotten.number:
        lines.append(f"  ({look.forgotten.number} older ones not listed)")
    for outage in look.outages:
        ended = _time(outage.ended) if outage.ended else "still going on"
        lines.append(f"  {_time(outage.started)} - {ended} ({length(outage, look.at):.0f} s): "
                     f"{VERDICTS[outage.verdict]}")
    return "\n".join(lines)
