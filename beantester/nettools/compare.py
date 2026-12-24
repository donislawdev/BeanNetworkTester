"""Compare servers: which of several answers best from here - no tkinter.

A player choosing between Frankfurt, Warsaw and Stockholm, or anybody with several servers to
pick from, types their addresses. Every round asks all of them at the same moment, so a line
that is busy for a while is busy for all of them, and the table is sorted best first.

Best is one number a person can follow (``score``): the average time, plus how much it jumps
from one answer to the next, plus 10 ms for every percent that did not come back. A game
feels a jump and a loss more than ten milliseconds of distance.
"""
import re
import time
from typing import NamedTuple

from . import Refused, order, ping, portcheck, reach, together

MOST = 20
ROUNDS = (10, 20, 50, 100)
DEFAULT_ROUNDS = 20
EVERY_S = 0.5
WAIT_S = 1.0
LOST_PERCENT_MS = 10
_BETWEEN = re.compile(r"[\s,;]+")


class Row(NamedTuple):
    place: reach.Place
    stats: ping.Stats
    how: str = ""               # reach.PING or reach.TCP; "" before anything answered
    port: int = 0
    problem: tuple = ()         # (i18n key, args) when it could not be asked at all

    @property
    def score(self):
        """The number the table is sorted by, lower is better; None without an answer."""
        average = self.stats.average()
        return None if average is None else round(
            average + (self.stats.jitter() or 0) + LOST_PERCENT_MS * self.stats.lost_pct())


class Comparison(NamedTuple):
    rows: tuple                 # of Row, best first
    rounds: int                 # rounds made
    started: float
    elapsed_s: float
    stopped: bool


class Progress(portcheck.Progress):
    """Rounds ``made`` of ``planned``, and the ``rows`` as they are now."""

    def __init__(self):
        super().__init__()
        self.rows = ()


def parse(text):
    """The typed places in their order, each once - or ``Refused``."""
    found = {}
    for typed in filter(None, _BETWEEN.split(text or "")):
        place = reach.parse(typed)
        found.setdefault((place.target.name or place.target.address, place.port), place)
    if not found:
        raise Refused("tools.compare.refused_none")
    if len(found) > MOST:
        raise Refused("tools.compare.refused_many", n=len(found), most=MOST)
    return tuple(found.values())


def best_first(rows):
    """By ``score``; the ones that never answered last, in the order they were typed."""
    return tuple(order.by(rows, lambda row: row.score))


def _of_answers(read):
    """A number that only a place that answered has."""
    return lambda row: None if row.score is None else read(row.stats)


_SORT_KEYS = {
    "place": lambda row: row.place.typed.lower(),
    "address": lambda row: order.address(row.place.address),
    "average": _of_answers(lambda stats: stats.average()),
    "jumps": _of_answers(lambda stats: stats.jitter() or 0),
    "lost": _of_answers(lambda stats: stats.lost_pct()),
    "how": lambda row: (row.how, row.port) if row.how else None,
    "score": lambda row: row.score,
}


def sort(rows, column="score", reverse=False):
    """``rows`` by one column of the table, ties and the ones without an answer best first."""
    return order.by(best_first(rows), _SORT_KEYS.get(column, _SORT_KEYS["score"]), reverse)


def _round(rows, ask, wanted, first):
    """Ask every place that has an address once, and count the answers in ``rows``. Returns
    how many were asked."""
    asked = [n for n, row in enumerate(rows) if row.place.address]
    # The first round finds the way each place answers. One that answered none is asked
    # with a ping alone after that: every way in turn would hold each round for 3 s.
    silent = "" if first else reach.PING
    answers = together.together(
        lambda n: ask(rows[n].place, WAIT_S, rows[n].how or silent, rows[n].port, wanted),
        asked, at_once=MOST, wanted=wanted)
    for n, answer in zip(asked, answers, strict=True):
        if answer is None:              # stopped before it answered, which is no loss
            continue
        reach.add(rows[n].stats, answer)
        if answer.ms is not None and not rows[n].how:
            rows[n] = rows[n]._replace(how=answer.how, port=answer.port)
    return len(asked)


def compare(places, rounds=DEFAULT_ROUNDS, progress=None, ask=reach.measure, resolve=reach.resolve,
            clock=time.monotonic, sleep=time.sleep):
    """Ask every place ``rounds`` times. On a worker. Stopped, it returns what it has - None
    before each of them was asked once: "nobody answered" would be said of servers nobody
    had asked yet."""
    progress = progress or Progress()

    def wanted():
        return not progress.stopped

    started, began = time.time(), clock()
    progress.planned = rounds

    def found(place):
        try:
            return Row(resolve(place, wanted), ping.Stats())
        except Refused as refused:
            return Row(place, ping.Stats(), problem=(refused.user_key, refused.user_args))

    rows = [row or Row(place, ping.Stats()) for place, row in
            zip(places, together.together(found, places, wanted=wanted), strict=True)]
    while wanted() and progress.made < rounds:
        at = clock()
        asked = _round(rows, ask, wanted, first=not progress.made)
        if not progress.made and not wanted():
            break
        progress.made += 1
        progress.rows = best_first(rows)
        if not asked:
            break
        while wanted() and progress.made < rounds and (left := at + EVERY_S - clock()) > 0:
            sleep(min(left, together.POLL_S))
    if not progress.made:
        return None
    return Comparison(best_first(rows), progress.made, started, clock() - began, progress.stopped)


def conclusion(answer):
    """``(i18n key, args)``: the sentence the person came for."""
    good = [row for row in answer.rows if row.score is not None]
    if not good:
        return "tools.compare.none_answered", {}
    best = good[0]
    if len(answer.rows) == 1:
        return "tools.compare.one", {"place": best.place.typed, "ms": round(best.stats.average())}
    if len(good) == 1:
        return "tools.compare.one_answered", {"place": best.place.typed}
    ahead = good[1].score - best.score
    key = "tools.compare.best" if ahead >= 5 else "tools.compare.close"
    return key, {"place": best.place.typed, "second": good[1].place.typed, "ms": ahead}


def report(answer):
    """The table as text for the clipboard, in English like every report of the tab."""
    at = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(answer.started))
    lines = [f"Compare servers, {at}, {answer.rounds} rounds" + (", STOPPED" if answer.stopped else "")]
    for number, row in enumerate(answer.rows, 1):
        named = row.place.typed
        if row.place.target.name and row.place.address:
            named += f" ({row.place.address})"
        stats = row.stats
        if row.score is None:
            lines.append(f"{number:>2}. {named}: "
                         + ("name not found" if row.problem else "no answer"))
            continue
        low, average, high = stats.round_trips()
        how = "ping" if row.how == reach.PING else f"TCP port {row.port}"
        lines.append(f"{number:>2}. {named}: average {average} ms (lowest {low}, highest {high}), "
                     f"jitter {stats.jitter() or 0} ms, lost {stats.lost_pct():.0f}%, by {how}, "
                     f"score {row.score}")
    return "\n".join(lines)
