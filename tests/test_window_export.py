"""What the new window gives away as text: how long something took, the fastest and the average speed, the CSV files
of the Live page, what is said after something was copied or saved. No toolkit here.
"""
import csv
import os
import re

import pytest
import window_rig as rig
from hypothesis import given
from hypothesis import strategies as st

from beantester import paths
from beantester.gui import csv_export
from beantester.i18n import T, language_codes, set_language
from beantester.window.core import counters, export, files, times
from beantester.window.core.samples import Samples


@pytest.fixture
def program(tmp_path):
    with rig.running(tmp_path) as made:
        yield made


@pytest.fixture
def after(program):
    """A program whose session has run for a moment."""
    def turn():
        program.tick()
        program.settle()
    program.session.start()
    rig.until(lambda: len(program.samples.history) > 1 and program.samples.stats.get("seen"), turn)
    program.session.stop()
    rig.until(lambda: program.session.state == "stopped", turn)
    program.samples.take()
    return program


def last_word(program):
    program.settle()                    # the log takes what was said with the next turn of the window
    return program.log.tail(1)[0]


# -- how long ---------------------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("seconds, face", [
    (0, "0:00"), (59.9, "0:59"), (3600, "1:00:00"), (86399.9, "23:59:59"), (86400, "1 d 0:00:00"),
    (3 * 86400 + 7925, "3 d 2:12:05"), (400 * 86400, "400 d 0:00:00"), (None, "0:00"), (-5, "0:00")])
def test_a_session_of_days_says_so(seconds, face):
    assert times.face(seconds) == face


def test_a_countdown_ends_at_nought_and_not_a_second_early():
    assert times.face(0.2, round_up=True) == "0:01" and times.face(86399.2, round_up=True) == "1 d 0:00:00"


@pytest.mark.parametrize("seconds, said", [
    (0.6, "0.6 s"), (0.04, "< 0.1 s"), (0, "< 0.1 s"), (59.96, "59.9 s"), (60, "1:00"), (90000, "1 d 1:00:00"), (None, "< 0.1 s")])
def test_a_short_session_lasted_longer_than_nothing(seconds, said):
    assert times.lasted(seconds) == said


@given(st.floats(0, 1e9, allow_nan=False))
def test_the_face_of_a_clock_is_the_time_it_shows(seconds):
    found = re.fullmatch(r"(?:(\d+) d )?(?:(\d+):)?(\d+):(\d\d)", times.face(seconds))
    days, hours, minutes, rest = (int(part or 0) for part in found.groups())
    assert days * 86400 + hours * 3600 + minutes * 60 + rest == int(seconds) and hours < 24
    assert minutes < 60 and rest < 60


def test_every_language_writes_the_days_with_the_clock_behind_them():
    for code in language_codes():
        set_language(code)
        try:
            assert re.fullmatch(r"3.+2:12:05", times.face(3 * 86400 + 7925)), code
        finally:
            set_language("en")


# -- the fastest second --------------------------------------------------------------------------------------------- #
speeds = st.tuples(st.floats(0, 1e6), st.floats(0, 1e6))


@given(speeds, st.none() | speeds)
def test_the_peak_is_never_below_the_average(measured, average):
    made = Samples.__new__(Samples)

    class Peaks:
        def peak(self, _targeted):
            return measured
    made.peaks = Peaks()
    made.average = lambda: average
    made.program = type("P", (), {"targeted": False})()
    Samples.targeted, before = False, Samples.targeted
    try:
        peak = made.peak()
    finally:
        Samples.targeted = before
    if average is None:
        assert peak == (measured if any(measured) else None), "a session too short for any speed says nothing"
    else:
        assert all(most >= mean for most, mean in zip(peak, average, strict=True))
        assert set(peak) <= {*measured, *average}


def test_before_a_session_and_right_after_its_start_there_is_no_speed(program):
    said = {name: words for name, _title, words, _tip in counters.session_facts(program)}
    assert (said["peak_rate"], said["avg_rate"], said["elapsed"]) == ("-", "-", "-")


# -- the CSV files --------------------------------------------------------------------------------------------------- #
def read(path):
    with open(path, encoding="utf-8-sig", newline="") as file:
        return list(csv.reader(file))


@pytest.mark.parametrize("kind", export.KINDS)
def test_every_kind_is_saved_where_the_person_wants(after, tmp_path, kind):
    path = after.desk.path = str(tmp_path / "out.csv")
    assert export.there_is(after, kind) and export.save(after, kind)
    head, *rows = read(path)
    assert head == list(export.KINDS[kind][1]) and rows and all(len(line) == len(head) for line in rows)
    assert after.desk.told == [(T("win.export.saved"), True)] and path in last_word(after)
    assert os.listdir(tmp_path).count("out.csv") == 1 and not [one for one in os.listdir(tmp_path) if one.endswith(".tmp")]


def test_the_files_hold_what_the_page_shows(after, tmp_path):
    after.desk.path = str(tmp_path / "out.csv")
    export.save(after, "counters")
    kept = dict(read(after.desk.path)[1:])
    assert kept[csv_export.CSV_COLUMNS.get("seen", "seen")] == str(after.samples.stats["seen"]) and set(csv_export.CSV_SESSION_COLUMNS.values()) <= set(kept)
    export.save(after, "speed")
    assert [(float(down), float(up)) for _at, down, up in read(after.desk.path)[1:]] == [
        (pytest.approx(down, abs=0.051), pytest.approx(up, abs=0.051)) for _at, down, up in after.samples.history]
    export.save(after, "events")
    assert [line[2] for line in read(after.desk.path)[1:]] == [
        kind for _at, _stamp, kind, _words in after.session.engine.events.snapshot()]


def test_a_file_reads_the_same_in_every_language(after, tmp_path):
    """A spreadsheet or a script reads it, on another computer too."""
    after.desk.path = str(tmp_path / "out.csv")
    found = []
    for code in ("en", "pl", "ja"):
        set_language(code)
        try:
            export.save(after, "events")
            found.append(read(after.desk.path))
        finally:
            set_language("en")
    assert found[0] == found[1] == found[2]


def test_words_that_a_spreadsheet_would_calculate_stay_words(after, tmp_path, monkeypatch):
    after.desk.path = str(tmp_path / "out.csv")
    monkeypatch.setattr(after.session.engine.events, "snapshot",
                        lambda: [(1.0, "12:00:00", "BUG", "=HYPERLINK(\"http://example.invalid\")")])
    export.save(after, "events")
    assert not read(after.desk.path)[1][3].startswith("=")


def test_nothing_is_offered_before_there_is_something(program):
    assert [export.there_is(program, kind) for kind in ("speed", "events")] == [False, False]


def test_who_changes_their_mind_gets_no_file_and_no_word(after, tmp_path):
    after.desk.path = ""
    assert not export.save(after, "speed") and after.desk.told == after.desk.faults == []


def test_a_file_that_cannot_be_written_is_said_and_the_old_one_stays(after, tmp_path, monkeypatch):
    path = tmp_path / "out.csv"
    path.write_text("mine", encoding="utf-8")
    after.desk.path = str(path)

    def full(*_args, **_kw):
        raise OSError("the disk is full")
    monkeypatch.setattr(export, "KINDS", {"speed": (*export.KINDS["speed"][:2], full)})
    assert not export.save(after, "speed")
    assert after.desk.faults == [(T("log.csv_error"), "the disk is full")] and after.desk.told == []
    assert path.read_text(encoding="utf-8") == "mine"


def test_a_line_of_the_counters_is_added_to_the_file_that_grows(after, tmp_path):
    files.add_counters(after)
    files.add_counters(after)
    assert after.desk.told == [(T("win.export.added"), True)] * 2
    assert len(read(tmp_path / paths.STATS_CSV_NAME)) == 3, "its heading once, and two lines"


def test_a_line_that_was_not_added_is_not_said_to_be(after, monkeypatch):
    monkeypatch.setattr(csv_export, "CSV_FILE", os.path.join("no", "such", "folder", "a.csv"))
    files.add_counters(after)
    assert after.desk.told == [] and T("log.csv_error") in last_word(after)


# -- onto the clipboard ---------------------------------------------------------------------------------------------- #
def test_whatever_is_copied_is_said_where_it_was_pressed(program):
    program.copy("192.0.2.1", "Private IPv4")
    program.app.copy_to_clipboard("a command")
    assert program.desk.clipboard == "a command" and program.desk.told == [(T("win.copied"), True)] * 2
    assert "Private IPv4" in last_word(program)


def test_a_clipboard_that_is_taken_is_no_copy(program, monkeypatch):
    monkeypatch.setattr(program.desk, "copy", lambda _text: False)
    program.copy("x", "A")
    assert program.desk.told == [(T("win.log.not_copied"), False)] and T("win.log.not_copied") in last_word(program)


def test_every_fact_stands_on_one_card_of_the_details(program):
    on_cards = [name for _title, names in counters.FACTS for name in names]
    assert sorted(on_cards) == sorted(name for name, *_rest in counters.all_facts(program))
