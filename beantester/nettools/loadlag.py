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
        self._seen = collections.deque()
        self.read()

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
    """The answers and the speed of one part."""

    def __init__(self, stats):
        self.stats, self._speeds = stats, []

    def add(self, answer, speed):
        reach.add(self.stats, answer)
        self._speeds.append(speed)

    def speed(self):
        count = len(self._speeds) or 1
        return Speed(sum(s.down for s in self._speeds) / count, sum(s.up for s in self._speeds) / count)


def is_busy(speed, quiet):
    return speed.most >= max(BUSY_BPS, BUSY_TIMES * quiet.most)


def measure(progress=None, system=None):
    """The quiet part, the wait for a download, the busy part. On a worker; returns a
    ``Result`` with what there is when stopped or when no download came, and None when
    stopped before anything answered."""
    progress, system = progress or Progress(), system or System()
    started = system.now()
    route = system.route()
    meter = system.meter(route.adapter)
    place, first = _find(system, trouble.OUTSIDE[route.version], progress)
    if first is None:
        return None
    quiet, loaded = _Part(progress.quiet), _Part(progress.loaded)

    def rounds(seconds, part=None, until=None):
        """Ask at the pace for ``seconds``, or until ``until()``. A question asked while
        nobody loads the line does not count in the busy part and does not use up its time."""
        spent = 0.0
        while spent < seconds and not progress.stopped and not (until and until()):
            at = system.clock()
            answer = _ask(system, place, progress, WAIT_S, first.how, first.port)
            while (left := at + EVERY_S - system.clock()) > 0:
                system.sleep(min(left, together.POLL_S))
            progress.speed = meter.read()
            counts = part is not loaded or progress.said_busy or is_busy(progress.speed, quiet.speed())
            progress.idle = not counts
            if counts:
                spent += system.clock() - at
            if part is not None and counts and answer is not None:
                part.add(answer, progress.speed)
            progress.share = min(1.0, spent / seconds)

    if first.ms is not None:
        progress.said_busy = False
        rounds(QUIET_S, quiet)
        progress.phase, progress.share = WAITING, 0.0
        rounds(WAIT_FOR_LOAD_S, until=lambda: progress.said_busy
               or is_busy(progress.speed, quiet.speed()))
        if progress.said_busy or is_busy(progress.speed, quiet.speed()):
            progress.phase, progress.share = LOADED, 0.0
            _with_an_end(rounds, loaded, progress, system)
    return Result(place.address if first.ms is not None else "", quiet.stats, loaded.stats,
                  quiet.speed(), loaded.speed(), progress.said_busy, started, progress.stopped)


def _with_an_end(rounds, loaded, progress, system):
    """The busy part, given up when the download ended for good before it was over."""
    ends = system.clock() + LOADED_S + WAIT_FOR_MORE_S
    rounds(LOADED_S, loaded, until=lambda: system.clock() >= ends)


def _ask(system, place, progress, *how):
    """One answer, or None when stopped meanwhile: it is waited for on a thread of its own,
    so that Stop does not wait for a slow one."""
    answer = together.together(lambda where: system.measure(where, *how), [place],
                               wanted=lambda: not progress.stopped)[0]
    return None if progress.stopped else answer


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
    if not result.address:
        return NO_ANSWER
    if result.extra_ms is None:
        return NO_LOAD
    more_lost = result.loaded.lost_pct() - result.quiet.lost_pct()
    if result.extra_ms >= BAD_MS or more_lost >= BAD_LOST_PCT:
        return BAD
    return NOTICED if result.extra_ms >= NOTICED_MS else GOOD


def was_busy_before(result):
    """The "quiet" part was not quiet, so the difference is smaller than it really is."""
    return result.quiet_speed.most >= BUSY_BPS


# -- the report, in English like every report of the tab -------------------------------------- #
VERDICTS = {NO_ANSWER: "the internet does not answer",
            NO_LOAD: "no download was seen, so there is nothing to compare",
            GOOD: "the line keeps answering fast under load",
            NOTICED: "a game would feel it", BAD: "games and calls stutter while the line is busy"}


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
