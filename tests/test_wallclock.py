"""The time of day a row's first and last packet came (``beantester/wallclock.py``).

A row holds stamps of the clock that never jumps, and the "first" and "last" columns show
the time of day, so what is tested is the way from one to the other: over a corrected
clock, a computer that slept, a session cleared in the middle - and how a moment is spelt
(``views.day_or_time``).
"""
import time

import pytest

from beantester import views
from beantester.connlog import ConnectionLog
from beantester.engine import BeanEngine
from beantester.wallclock import WallClock

NOON = 1_700_000_000.0


def test_a_stamp_is_read_with_the_difference_that_held_then():
    """The clock is put an hour forward in the middle of a session - or, on Linux, the
    computer slept an hour while the steady clock stood still. Rows from before must not
    move, and rows from after must read the new time."""
    clock = WallClock()
    clock.note(100.0, NOON)
    clock.note(200.0, NOON + 100)               # nothing jumped: nothing to keep
    clock.note(300.0, NOON + 200 + 3600)
    assert clock.at(150.0) == NOON + 50
    assert clock.at(299.0) == NOON + 199
    assert clock.at(300.0) == NOON + 200 + 3600
    assert clock.at(350.0) == NOON + 250 + 3600
    clock.note(400.0, NOON + 300)               # and put back again
    assert (clock.at(350.0), clock.at(401.0)) == (NOON + 250 + 3600, NOON + 301)


def test_a_stamp_older_than_the_first_note_and_no_stamp_at_all():
    clock = WallClock()
    assert clock.at(5.0) is None, "before anything was noted there is no answer to give"
    clock.note(100.0, NOON)
    assert clock.at(90.0) == NOON - 10
    assert clock.at(None) is None


def test_slow_drift_is_followed_and_makes_no_list_of_notes():
    """A clock that drifts a millisecond a tick never jumps, and still must not end up an
    hour away: the difference is taken again once it has grown to a second."""
    clock = WallClock()
    for tick in range(5000):
        clock.note(tick * 0.25, NOON + tick * 0.251)
    assert len(clock._known[0]) < 10, len(clock._known[0])
    assert abs(clock.at(1249.0) - (NOON + 1249.0 * 0.251 / 0.25)) <= WallClock.JUMP_S


def test_a_clock_corrected_all_the_time_does_not_grow_for_ever():
    clock = WallClock()
    for tick in range(WallClock.KEEP + 500):
        clock.note(float(tick), NOON + tick * 10)
    assert len(clock._known[0]) == WallClock.KEEP
    last = WallClock.KEEP + 499
    assert clock.at(float(last)) == NOON + last * 10, "the newest notes are the ones kept"


def test_a_moment_whose_note_was_let_go_has_no_time_rather_than_a_wrong_one():
    """A quiet connection can be older than the notes kept. Read with the oldest of them,
    its time moved without a packet."""
    clock = WallClock()
    for tick in range(WallClock.KEEP):
        clock.note(float(tick), NOON + tick * 10)
    assert clock.at(0.0) == NOON and clock.at(-5.0) == NOON - 5, "all of them are still here"
    clock.note(float(WallClock.KEEP), NOON + WallClock.KEEP * 10)
    assert clock.at(0.0) is None, clock.at(0.0)
    assert clock.at(1.0) == NOON + 10 and clock.at(WallClock.KEEP + 2.0) == NOON + WallClock.KEEP * 10 + 2


def test_the_table_of_connections_keeps_the_clock_true(monkeypatch):
    """Noted where a session begins and on each tick of the watchdog, never per packet."""
    steady, wall = [500.0], [NOON]
    monkeypatch.setattr(time, "monotonic", lambda: steady[0])
    monkeypatch.setattr(time, "time", lambda: wall[0])
    log = ConnectionLog(lambda *_: "", lambda *_: None)
    log.clear()
    assert log.clock.at(510.0) == NOON + 10
    steady[0], wall[0] = 520.0, NOON + 20 + 7200        # asleep for two hours
    log.trim()
    assert log.clock.at(519.0) == NOON + 19 and log.clock.at(521.0) == NOON + 21 + 7200


def test_the_window_reads_the_clock_of_the_table_it_shows():
    engine = BeanEngine()
    now = engine.row_clock.at(time.monotonic())
    assert now is not None and abs(now - time.time()) < 2.0


# -- how a moment is spelt --------------------------------------------------------------- #
def _local(*when):
    return time.mktime((*when, 0, 0, -1))


def test_a_moment_today_is_a_time_and_an_older_one_has_its_date():
    noon = _local(2026, 3, 14, 12, 0, 0)
    assert views.day_or_time(noon - 61, now=noon) == "11:58:59"
    assert views.day_or_time(_local(2026, 3, 14, 0, 0, 0), now=noon) == "00:00:00"
    # a second before midnight belongs to the day before
    assert views.day_or_time(_local(2026, 3, 13, 23, 59, 59), now=noon) == "2026-03-13 23:59"
    # and once midnight has passed, what was "today" gets its date: nothing is remembered
    # past the day it was true in
    assert views.day_or_time(noon, now=_local(2026, 3, 15, 0, 0, 1)) == "2026-03-14 12:00"


@pytest.mark.parametrize("nonsense", [float("nan"), float("inf"), -float("inf"), 1e300, -1e300, 1e18])
def test_a_moment_no_calendar_holds_is_an_empty_cell_not_an_error(nonsense):
    """A computer whose clock says the year 30 000 000 000 still shows its table."""
    assert views.day_or_time(nonsense, now=NOON) == ""
    assert views.day_or_time(NOON, now=nonsense) == ""
