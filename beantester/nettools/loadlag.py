"""Lag under load: how much slower everything answers while somebody downloads - no tkinter.

A game or a call that stutters only when somebody in the house watches a film is the router
or the modem keeping a long queue ("bufferbloat"). A speed test does not show it, and a ping
alone does not either. So the same place is pinged twice: while the line is quiet, and while
the PERSON has started a download. This program downloads nothing and has no server.

The load is seen in the network card's own counters. A download on another computer in the
house does not pass this card, so the person can say it themself (``Progress.say_busy``).
"""
import collections
import time
from typing import NamedTuple

import psutil

from .. import crashlog
from . import adapters, ping, portcheck, reach, together, trouble

QUIET, WAITING, LOADED = PHASES = ("quiet", "waiting", "loaded")
QUIET_S, LOADED_S = 10.0, 15.0
WAIT_FOR_LOAD_S = 180.0         # nobody started a download: give up
WAIT_FOR_MORE_S = 60.0          # it ended before the busy part was over
EVERY_S = 0.25
# Under load an answer can take seconds, and counting it as lost would hide what the
# person came for.
WAIT_S = 4.0
FIND_WAIT_S = 1.0               # for each way of asking, before the quiet part
METER_S = 1.0                   # the speed shown is that of the last second
BUSY_BPS = 2_000_000            # less than this is a computer's own chatter
BUSY_TIMES = 3                  # and it has to be this many times what the quiet part had
NOTICED_MS, BAD_MS = 30, 100    # longer than this is felt in a game; in a call too
BAD_LOST_PCT = 3

NO_ANSWER, NO_LOAD, GOOD, NOTICED, BAD = "no_answer", "no_load", "good", "noticed", "bad"
CUT = "cut"                     # not one answer while the line was busy
LAGS = (NOTICED, BAD, CUT)      # the verdicts there is something to do about


class Speed(NamedTuple):
    down: float = 0.0           # bits a second
    up: float = 0.0

    @property
    def most(self):
        return max(self.down, self.up)


class Result(NamedTuple):
    address: str
    quiet: ping.Stats
    loaded: ping.Stats
    quiet_speed: Speed          # the average of the part
    loaded_speed: Speed
    said_busy: bool             # the person said so; the counters of this computer did not
    started: float
    stopped: bool

    @property
    def extra_ms(self):
        """How much longer the usual answer takes under load, or None without both parts."""
        quiet, loaded = self.quiet.percentile(0.5), self.loaded.percentile(0.5)
        return None if quiet is None or loaded is None else max(0, loaded - quiet)


class Progress(portcheck.Progress):
    """The part that runs now, its ``share`` done, and both parts' numbers so far."""

    def __init__(self):
        super().__init__()
        self.phase, self.share = QUIET, 0.0
        self.speed = Speed()
        self.quiet, self.loaded = ping.Stats(), ping.Stats()
        self.said_busy = False
        self.idle = False           # the busy part waits: the download has ended

    def say_busy(self):
        self.said_busy = True


class Meter:
    """The speed of one network card, from its byte counters."""

    def __init__(self, card, counters=None, clock=time.monotonic):
        self._card, self._clock = card, clock
        self._counters = counters or (lambda: psutil.net_io_counters(pernic=True))
        self._seen, self._mark = collections.deque(), None
        self.read()
        self.mark()

    def read(self):
        """The ``Speed`` of the last second. Zero for a card the system does not count."""
        try:
            card = self._counters().get(self._card)
        except Exception as exc:
            crashlog.note(exc, "nettools.loadlag")
            card = None
        if card is None:
            return Speed()
        now = self._clock()
        self._seen.append((now, card.bytes_recv, card.bytes_sent))
        while len(self._seen) > 2 and now - self._seen[1][0] >= METER_S:
            self._seen.popleft()
        return _speed(self._seen[0], self._seen[-1])

    def mark(self):
        """``since`` counts from the last reading."""
        self._mark = self._seen[-1] if self._seen else None

    def since(self):
        """The ``Speed`` from the mark to the last reading: of what passed after it alone."""
        return _speed(self._mark, self._seen[-1]) if self._mark else Speed()


def _speed(first, last):
    seconds = last[0] - first[0]
    if seconds <= 0:
        return Speed()
    # A counter that went back was started again (the card was off): nothing, not less.
    return Speed(*(max(0, b - a) * 8 / seconds for a, b in zip(first[1:], last[1:], strict=True)))


class System:
    now = staticmethod(time.time)
    clock = staticmethod(time.monotonic)
    sleep = staticmethod(time.sleep)
    measure = staticmethod(reach.measure)

    def route(self):
        return trouble.route_of(adapters.read())

    def meter(self, card):
        return Meter(card)


class _Part:
    """The answers and the traffic of one part. A round is held until the traffic says
    whether it belongs here."""

    def __init__(self, stats):
        self.stats, self.seconds = stats, 0.0
        self._held, self._down, self._up = [], 0.0, 0.0

    def hold(self, answer, seconds):
        self._held.append((answer, seconds))

    def count(self, speed):
        """The rounds held were a part of this one, at this speed."""
        for answer, seconds in self._held:
            reach.add(self.stats, answer)
            self.seconds += seconds
            self._down += speed.down * seconds
            self._up += speed.up * seconds
        self._held = []

    def drop(self):
        self._held = []

    def speed(self):
        """The average of the part."""
        return Speed(self._down / self.seconds, self._up / self.seconds) if self.seconds else Speed()


def is_busy(speed, quiet):
    return speed.most >= max(BUSY_BPS, BUSY_TIMES * quiet.most)


def measure(progress=None, system=None):
    """The quiet part, the wait for a download, the busy part. On a worker; returns a
    ``Result`` with what there is when stopped or when no download came, and None when
    stopped before anything answered."""
    progress, system = progress or Progress(), system or System()
    started = system.now()
    route = system.route()
    run = _Run(progress, system, system.meter(route.adapter))
    place, first = _find(system, trouble.OUTSIDE[route.version], progress)
    if first is None:
        return None
    if first.ms is not None:
        progress.said_busy = False
        run.ask(place, first)
        run.quiet_part()
        run.wait_for_load()
        if run.busy(progress.speed):
            run.loaded_part()
    return Result(place.address if first.ms is not None else "", run.quiet.stats, run.loaded.stats,
                  run.quiet.speed(), run.loaded.speed(), progress.said_busy, started, progress.stopped)


class _Run:
    """One measurement: the three parts, a question every ``EVERY_S`` in each."""

    def __init__(self, progress, system, meter):
        self._progress, self._system, self._meter = progress, system, meter
        self.quiet, self.loaded = _Part(progress.quiet), _Part(progress.loaded)
        self._place, self._way = None, reach.Answer()

    def ask(self, place, way):
        """Whom to ask, and the answer that says how: by ping, or by TCP to which port."""
        self._place, self._way = place, way

    def busy(self, speed):
        return self._progress.said_busy or is_busy(speed, self.quiet.speed())

    def _round(self):
        """One question at the pace: ``(answer, seconds it took)``, or None when stopped."""
        system, at = self._system, self._system.clock()
        answer = _ask(system, self._place, self._progress, WAIT_S, self._way.how, self._way.port)
        while (left := at + EVERY_S - system.clock()) > 0:
            system.sleep(min(left, together.POLL_S))
        self._progress.speed = self._meter.read()
        return None if answer is None else (answer, system.clock() - at)

    def quiet_part(self):
        self._meter.read()
        self._meter.mark()
        while self.quiet.seconds < QUIET_S and (made := self._round()):
            self.quiet.hold(*made)
            self.quiet.count(self._meter.since())
            self._meter.mark()
            self._progress.share = min(1.0, self.quiet.seconds / QUIET_S)

    def wait_for_load(self):
        self._progress.phase, self._progress.share = WAITING, 0.0
        ends = self._system.clock() + WAIT_FOR_LOAD_S
        while self._system.clock() < ends and not self.busy(self._progress.speed):
            if self._round() is None:
                return

    def loaded_part(self):
        """Given up when the download ended for good before it was over.

        The speed of the last second is still that of the download for a second after its
        end, and the fast answers of those rounds would make the line look better than it
        is. So a round counts once traffic AFTER the last counted one is busy: at once on
        most cards, up to a second later on one that counts its bytes once a second."""
        progress, meter = self._progress, self._meter
        progress.phase, progress.share = LOADED, 0.0
        ends = self._system.clock() + LOADED_S + WAIT_FOR_MORE_S
        meter.mark()
        while self.loaded.seconds < LOADED_S and self._system.clock() < ends and (made := self._round()):
            self.loaded.hold(*made)
            counts = self.busy(meter.since())
            if counts:
                self.loaded.count(meter.since())
            elif self.busy(progress.speed):
                continue                    # not known yet
            else:
                self.loaded.drop()
            meter.mark()
            progress.idle = not counts
            progress.share = min(1.0, self.loaded.seconds / LOADED_S)


def _ask(system, place, progress, wait_s, how="", port=0):
    """One answer, or None when stopped meanwhile: it is waited for on a thread of its own,
    so that Stop does not wait for a slow one."""
    def wanted():
        return not progress.stopped

    answer = together.together(lambda where: system.measure(where, wait_s, how, port, wanted), [place],
                               wanted=wanted)[0]
    return None if progress.stopped else answer or reach.Answer()


def _find(system, addresses, progress):
    """``(place, its answer)``: the first of the public addresses that answers, else the
    last. The answer is None when stopped meanwhile."""
    for address in addresses:
        place = reach.at(address)
        answer = _ask(system, place, progress, FIND_WAIT_S)
        if answer is None or answer.ms is not None:
            break
    return place, answer


def verdict(result):
    if not result.address or (result.quiet.sent and not result.quiet.replies):
        return NO_ANSWER
    if not result.loaded.sent:
        return NO_LOAD
    if not result.loaded.replies:
        return CUT
    more_lost = result.loaded.lost_pct() - result.quiet.lost_pct()
    if result.extra_ms >= BAD_MS or more_lost >= BAD_LOST_PCT:
        return BAD
    return NOTICED if result.extra_ms >= NOTICED_MS else GOOD


def was_busy_before(result):
    """The "quiet" part was not quiet, so the difference can look smaller than it is."""
    return result.quiet_speed.most >= BUSY_BPS


# -- the report, in English like every report of the tab -------------------------------------- #
VERDICTS = {NO_ANSWER: "the internet does not answer",
            NO_LOAD: "no download was seen, so there is nothing to compare",
            GOOD: "the line keeps answering fast under load",
            NOTICED: "a game would feel it", BAD: "games and calls stutter while the line is busy",
            CUT: "nothing answers while the line is busy: games and calls break off"}


def mbps(bits):
    return f"{bits / 1e6:.1f}"


def _part_line(name, stats, speed):
    if not stats.replies:
        return f"  {name}: {stats.sent} pings, no answer" if stats.sent else f"  {name}: not measured"
    return (f"  {name}: median {stats.percentile(0.5)} ms, 95th percentile {stats.p95()} ms, "
            f"lost {stats.lost_pct():.0f}%, {mbps(speed.down)} Mbit/s down, {mbps(speed.up)} Mbit/s up")


def report(result):
    at = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(result.started))
    lines = [f"Lag under load, {at}" + (f", pinging {result.address}" if result.address else ""),
             _part_line("quiet", result.quiet, result.quiet_speed),
             _part_line("under load", result.loaded, result.loaded_speed)]
    if result.extra_ms is not None:
        lines.append(f"  under load an answer takes {result.extra_ms} ms longer")
    if result.said_busy:
        lines.append("  the load was announced by hand (another device was downloading)")
    if was_busy_before(result):
        lines.append("  the line was busy during the quiet part already")
    lines.append(f"Verdict: {VERDICTS[verdict(result)]}" + (" (STOPPED before the end)"
                                                           if result.stopped else ""))
    return "\n".join(lines)
