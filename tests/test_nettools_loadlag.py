"""The "Lag under load" tool (``beantester/nettools/loadlag.py``): the quiet part, the wait
for a download it never starts itself, the busy part, and what the difference means."""
from typing import NamedTuple

import pytest

from beantester.nettools import loadlag, ping, reach, trouble
from beantester.nettools.loadlag import BAD, CUT, GOOD, NO_ANSWER, NO_LOAD, NOTICED, Speed
from fakes import check


class Counters(NamedTuple):
    bytes_recv: int
    bytes_sent: int


class Line(loadlag.System):
    """A line with a clock of its own: answers take ``slow`` ms while ``busy(t)`` says there
    is a download, and the card's counters show it unless it is ``elsewhere`` - at once, or
    ``each_s`` seconds, as some cards do."""

    def __init__(self, busy, slow=200, elsewhere=False, answers=True, each_s=0):
        self.t, self.busy, self.slow, self.elsewhere, self.answers = 0.0, busy, slow, elsewhere, answers
        self.each_s, self.asked = each_s, []
        self.passed, self.shown, self.shown_at = [0.0, 0.0], Counters(0, 0), 0.0

    def now(self):
        return 1000.0 + self.t

    def clock(self):
        return self.t

    def sleep(self, seconds):
        seconds = max(seconds, 0.001)
        down, up = (80e6, 1e6) if self.busy(self.t) and not self.elsewhere else (0.1e6, 0.05e6)
        self.t += seconds
        self.passed = [self.passed[0] + down * seconds / 8, self.passed[1] + up * seconds / 8]

    def counters(self):
        if self.t - self.shown_at >= self.each_s:
            self.shown, self.shown_at = Counters(*map(round, self.passed)), self.t
        return {"Ethernet": self.shown}

    def route(self):
        return trouble.Route("Ethernet", own="192.0.2.10")

    def measure(self, place, _wait_s, _how="", _port=0, _wanted=None):
        self.asked.append(place.address)
        return reach.Answer((self.slow if self.busy(self.t) else 20) if self.answers else None)

    def meter(self, card):
        return loadlag.Meter(card, self.counters, self.clock)


def megabits(speed):
    return round(speed.down / 1e6, 1), round(speed.up / 1e6, 1)


def test_a_download_is_waited_for_and_the_lag_measured():
    progress, line = loadlag.Progress(), Line(lambda t: t > 25)
    result = loadlag.measure(progress, line)
    check("ten seconds quiet, fifteen busy", 38 <= result.quiet.sent <= 42 and 56 <= result.loaded.sent <= 62,
          f"({result.quiet.sent}, {result.loaded.sent})")
    check("180 ms more", result.extra_ms == 180 and loadlag.verdict(result) == BAD, f"({result.extra_ms})")
    check("with the speed of each part", megabits(result.loaded_speed) == (80, 1)
          and megabits(result.quiet_speed) == (0.1, 0.1), f"({result.loaded_speed}, {result.quiet_speed})")
    check("nobody had to say it", not result.said_busy and progress.phase == loadlag.LOADED and progress.share == 1.0)
    check("only the one public address is asked", set(line.asked) == {trouble.OUTSIDE[4][0]}, f"({set(line.asked)})")


def test_stop_is_heard_while_the_first_answer_is_looked_for():
    """Without the internet that takes seconds, and a line nobody measured has no verdict."""
    progress, line = loadlag.Progress(), Line(lambda t: False, answers=False)
    measure = line.measure

    def stopping(*args):
        progress.stop()
        return measure(*args)
    line.measure = stopping
    check("nothing to say", loadlag.measure(progress, line) is None)
    check("and the second address was not asked", len(line.asked) <= 1, f"({line.asked})")


def test_a_download_on_another_computer_is_said_by_the_person():
    progress = loadlag.Progress()
    line = Line(lambda t: t > 12, elsewhere=True)
    sleep = line.sleep

    def saying(seconds):
        sleep(seconds)
        if line.t > 14 and progress.phase == loadlag.WAITING:
            progress.say_busy()
    line.sleep = saying
    result = loadlag.measure(progress, line)
    check("measured at their word", result.said_busy and result.extra_ms == 180, f"({result})")


def test_nobody_starts_a_download():
    result = loadlag.measure(None, Line(lambda _t: False))
    check("given up after three minutes", loadlag.verdict(result) == NO_LOAD and result.extra_ms is None
          and result.loaded.sent == 0 and result.quiet.sent, f"({result})")


@pytest.mark.parametrize("each_s, least", [(0, 24), (1.0, 20)])
def test_a_download_that_ends_early_does_not_dilute_what_it_did(each_s, least):
    """The last second's speed is still the download's for a second after its end: four fast
    answers of a quiet line counted as loaded ones, twice if the download came in two parts."""
    progress, line = loadlag.Progress(), Line(lambda t: 12 < t < 20, each_s=each_s)
    result = loadlag.measure(progress, line)
    check("not one quiet answer counts as a loaded one", result.loaded.sent >= least and result.extra_ms == 180
          and result.loaded.round_trips()[0] == 200, f"({result.loaded.sent}, {result.loaded.round_trips()})")
    check("and it ends without them", line.t < 110 and progress.idle, f"({line.t})")


def test_a_card_that_counts_once_a_second_is_measured_whole():
    """Three rounds of four see no new byte on such a card, and the download goes on."""
    progress, line = loadlag.Progress(), Line(lambda t: t > 12, each_s=1.0)
    result = loadlag.measure(progress, line)
    check("every round counts", 56 <= result.loaded.sent <= 64 and result.extra_ms == 180 and progress.share == 1.0,
          f"({result.loaded.sent}, {progress.share})")
    check("in fifteen seconds and a little", line.t < 32, f"({line.t})")


def test_a_download_in_two_parts_is_measured_in_both():
    progress, line = loadlag.Progress(), Line(lambda t: 12 < t < 20 or t > 30)
    result = loadlag.measure(progress, line)
    check("the pause between them does not count", 56 <= result.loaded.sent <= 64 and not progress.idle
          and result.loaded.round_trips()[0] == 200, f"({result.loaded.sent}, {result.loaded.round_trips()})")


def test_a_line_busy_from_the_start_is_said():
    result = loadlag.measure(None, Line(lambda _t: True))
    check("the quiet part was not quiet", loadlag.was_busy_before(result) and "busy during the quiet part"
          in loadlag.report(result), f"({loadlag.report(result)})")


def test_without_the_internet_there_is_nothing_to_measure():
    line = Line(lambda _t: False, answers=False)
    result = loadlag.measure(None, line)
    check("both addresses were tried, and that is all", line.asked == list(trouble.OUTSIDE[4])
          and loadlag.verdict(result) == NO_ANSWER and result.quiet.sent == 0, f"({line.asked})")


def test_stop_ends_any_part():
    progress, line = loadlag.Progress(), Line(lambda _t: False)
    sleep = line.sleep

    def stopping(seconds):
        sleep(seconds)
        if line.t > 5:
            progress.stop()
    line.sleep = stopping
    result = loadlag.measure(progress, line)
    check("with what there is", result.stopped and 15 <= result.quiet.sent <= 21 and "STOPPED" in loadlag.report(result),
          f"({result.quiet.sent})")


def _stats(ms, lost=0, sent=100):
    stats = ping.Stats()
    for n in range(sent):
        reach.add(stats, reach.Answer(None if n < lost else ms))
    return stats


@pytest.mark.parametrize("quiet, loaded, word", [
    ((20,), (45,), GOOD), ((20,), (50,), NOTICED), ((20,), (119,), NOTICED), ((20,), (120,), BAD), ((20,), (15,), GOOD),
    ((20,), (20, 3), BAD), ((20, 5), (20, 5), GOOD), ((20,), (20, 0, 0), NO_LOAD),
    ((20,), (20, 100), CUT), ((20,), (20, 1, 1), CUT),       # nothing gets through: the worst lag there is
    ((20, 100), (20, 100), NO_ANSWER), ((20, 100), (20, 0, 0), NO_ANSWER)])
def test_what_the_difference_means(quiet, loaded, word):
    result = loadlag.Result("192.0.2.1", _stats(*quiet), _stats(*loaded), Speed(), Speed(80e6), False, 0.0, False)
    check("the word", loadlag.verdict(result) == word, f"({loadlag.verdict(result)})")
    check("and the report has a sentence for it", loadlag.VERDICTS[word] in loadlag.report(result))


# -- the card's counters ----------------------------------------------------------------------- #
def test_the_speed_is_the_last_seconds():
    times, values = iter([0.0, 0.5, 1.0, 1.5, 2.0]), iter([0, 0, 1_000_000, 2_000_000, 2_000_000])
    meter = loadlag.Meter("Ethernet", lambda: {"Ethernet": Counters(next(values), 0)}, lambda: next(times))
    speeds = [round(meter.read().down / 1e6) for _ in range(4)]
    check("megabits, over one second", speeds == [0, 8, 16, 8], f"({speeds})")


def test_a_card_that_is_not_counted_or_was_reset_reads_as_nothing(monkeypatch):
    noted = []
    monkeypatch.setattr(loadlag.crashlog, "note", lambda exc, area: noted.append(area))
    check("no such card", loadlag.Meter("Gone", dict).read() == Speed())
    values, times = iter([5_000_000, 0]), iter([0.0, 1.0])
    meter = loadlag.Meter("Ethernet", lambda: {"Ethernet": Counters(next(values), 0)}, lambda: next(times))
    check("a counter that went back is not a negative speed", meter.read() == Speed(0, 0))

    def failing():
        raise OSError("no counters")
    check("counters that cannot be read", loadlag.Meter("Ethernet", failing).read() == Speed() and noted, f"({noted})")
