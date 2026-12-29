"""The session's event log (``beantester/eventlog.py``): numbers that never move, a note that lands on the
event it was written for and nowhere else, and a report that carries it."""
import json
import threading

from hypothesis import given, settings
from hypothesis import strategies as st

from beantester.engine import BeanEngine
from beantester.eventlog import KEPT, MOST, NOTE_LONGEST, EventLog
from beantester.repro import build_repro_report
from beantester.settings import DEFAULT_SETTINGS


def filled(count):
    log = EventLog()
    return log, [log.add(at, "BUG", "events.bug_marker") for at in range(count)]


def test_an_event_keeps_its_number_when_the_oldest_are_cut():
    log, _events = filled(MOST)
    assert log.after(0, 1)[0][0][0] == 1
    log.add(MOST, "BUG", "the last straw")
    rows, newest, _noted = log.after(0, 2)
    assert newest == MOST + 1 and len(log.snapshot()) == KEPT
    assert [number for number, _event in rows] == [MOST + 2 - KEPT, MOST + 3 - KEPT]
    assert log.after(newest - 1, 9) == ([(newest, log.snapshot()[-1])], newest, [])
    assert log.after(newest, 9) == ([], newest, []) and log.after(newest + 5, 9) == ([], newest, [])


def test_a_note_lands_on_its_own_event_among_twins():
    """Two marks within ten milliseconds are equal tuples, and only one of them was written about."""
    log = EventLog()
    first, second = (log.add(1.0, "BUG", "events.bug_marker") for _ in range(2))
    if first[1] != second[1]:       # the clock went on by a second between the two
        first, second = (log.add(1.0, "BUG", "events.bug_marker") for _ in range(2))
        log.session().rows[:] = [first, second]
    noted = log.annotate(first, "the photo did not load")
    assert noted == (*first[:3], "the photo did not load")
    assert log.snapshot()[0] is noted and log.snapshot()[1] is second
    again = log.annotate(noted, "the photo came late")
    assert log.annotate(noted, "written on the old one") is None, "that row is not in the log any more"
    assert log.snapshot() == [again, second] and log.after(0, 9)[1] == 2, "no event was added"


def test_the_words_of_a_note_reach_a_reader_who_has_the_event_already():
    log, events = filled(2)
    assert log.after(2, 9) == ([], 2, [])
    noted = log.annotate(events[1], "the photo did not load")
    assert log.after(2, 9) == ([], 2, [(1, 2, noted)]), "the event keeps its number, so it does not come again"
    assert log.after(2, 9, noted_since=1) == ([], 2, [])
    again = log.annotate(noted, "it came late")
    assert log.after(2, 9) == ([], 2, [(2, 2, again)]), "only the last words, never the draft"
    first = log.annotate(events[0], "slow")
    assert log.after(2, 9)[2] == [(2, 2, again), (3, 1, first)], "in the order they were written"
    log.clear()
    assert log.after(0, 9) == ([], 0, [])


def test_notes_do_not_outlive_their_events():
    """Every note of a long session would stay in memory, and an event that was cut has no words to show."""
    log = EventLog()
    for at in range(MOST):
        log.annotate(log.add(at, "BUG", "x"), f"note {at}")
    kept = log.annotate(log.add(MOST, "BUG", "x"), "the last")
    noted = log.after(0, 0)[2]
    assert len(noted) == KEPT and noted[-1] == (MOST + 1, MOST + 1, kept)
    assert [event for _words, _number, event in noted] == log.snapshot()


def test_who_reads_for_an_ended_session_gets_its_late_notes_and_nothing_of_the_next():
    log, events = filled(2)
    mine, frozen = log.session(), log.session(frozen=True)
    late = log.annotate(events[0], "written when it was over")
    log.clear()
    log.annotate(log.add(0, "BUG", "x"), "of the next session")
    assert log.after(0, 9, 0, mine) == ([(1, late), (2, events[1])], 2, [(1, 1, late)])
    assert log.after(0, 9, 0, frozen) == ([(1, events[0]), (2, events[1])], 2, [])
    assert log.session().number == mine.number + 1 == frozen.number + 1


def test_a_note_written_slowly_does_not_land_in_the_next_session():
    log, events = filled(3)
    log.clear()
    fresh = [log.add(at, "BUG", "events.bug_marker") for at in range(3)]
    assert log.annotate(events[1], "about the session before") is None
    assert log.snapshot() == fresh


def test_a_reader_can_tell_that_something_changed():
    log = EventLog()
    seen = [log.version]
    event = log.add(0, "BUG", "x")
    for change in (lambda: None, lambda: log.annotate(event, "y"), log.clear):
        change()
        seen.append(log.version)
    assert len(set(seen)) == 4
    log.annotate(event, "gone")
    log.annotate(event, "")
    assert log.version == seen[-1], "nothing was written"


@settings(deadline=None)
@given(words=st.text(max_size=NOTE_LONGEST * 2))
def test_any_note_is_one_short_line_that_a_report_can_hold(words):
    log = EventLog()
    noted = log.annotate(log.add(0, "BUG", "x"), words)
    if noted is None:
        assert not any(sign.isprintable() and not sign.isspace() for sign in words)
        assert log.snapshot()[0][3] == "x", "an empty note leaves what was there"
        return
    said = noted[3]
    assert 0 < len(said) <= NOTE_LONGEST and said == said.strip() and said.isprintable()
    assert json.loads(json.dumps(said.encode("utf-8").decode("utf-8"))) == said


def test_many_threads_write_and_nothing_is_lost():
    log, noted = EventLog(), []

    def work(name):
        for at in range(200):
            event = log.add(at, "BUG", name)
            if at % 20 == 0:
                noted.append(log.annotate(event, f"note {name} {at}"))
    workers = [threading.Thread(target=work, args=(str(n),)) for n in range(4)]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join()
    texts = [event[3] for event in log.snapshot()]
    assert len(texts) == 800 and sum(text.startswith("note ") for text in texts) == 40 and None not in noted


def test_the_report_says_the_note():
    engine = BeanEngine()
    engine.events.annotate(engine.log_event("BUG", "events.bug_marker"), "the photo did not load")
    engine.log_event("BUG", "events.bug_marker")
    said = [event["description"] for event in build_repro_report(engine, DEFAULT_SETTINGS)["events"]]
    assert said == ["the photo did not load", "tester marker: bug occurred here"]
