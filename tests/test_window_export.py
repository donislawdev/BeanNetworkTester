"""What the new window gives away as text: how long something took, the fastest and the average speed, the CSV files
of the Live page, what is said after something was copied or saved. No toolkit here.
"""
import csv
import os
import re
import threading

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


def saved(program, kind):
    """Saved, written and told of: the worker's end comes to the window with its next turn."""
    worker = export.save(program, kind)
    if worker is not None:
        worker.join(20)
        assert not worker.is_alive()
    program.settle()
    return worker is not None and not program.desk.faults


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
        assert peak == tuple(map(max, measured, average))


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
    assert export.there_is(after, kind) and saved(after, kind)
    head, *rows = read(path)
    assert head == list(export.KINDS[kind][1]) and rows and all(len(line) == len(head) for line in rows)
    assert after.desk.told == [(T("win.export.saved"), True)] and path in last_word(after)
    assert os.listdir(tmp_path).count("out.csv") == 1 and not [one for one in os.listdir(tmp_path) if one.endswith(".tmp")]


def test_the_files_hold_what_the_page_shows(after, tmp_path):
    after.desk.path = str(tmp_path / "out.csv")
    saved(after, "counters")
    kept = dict(read(after.desk.path)[1:])
    assert kept[csv_export.CSV_COLUMNS.get("seen", "seen")] == str(after.samples.stats["seen"]) and set(csv_export.CSV_SESSION_COLUMNS.values()) <= set(kept)
    saved(after, "speed")
    assert [(float(down), float(up)) for _at, down, up in read(after.desk.path)[1:]] == [
        (pytest.approx(down, abs=0.051), pytest.approx(up, abs=0.051)) for _at, down, up in after.samples.history]
    saved(after, "events")
    assert [line[2] for line in read(after.desk.path)[1:]] == [
        kind for _at, _stamp, kind, _words in after.session.engine.events.snapshot()]


def test_a_file_reads_the_same_in_every_language(after, tmp_path):
    """A spreadsheet or a script reads it, on another computer too."""
    after.desk.path = str(tmp_path / "out.csv")
    found = []
    for code in ("en", "pl", "ja"):
        set_language(code)
        try:
            saved(after, "events")
            found.append(read(after.desk.path))
        finally:
            set_language("en")
    assert found[0] == found[1] == found[2]


def test_words_that_a_spreadsheet_would_calculate_stay_words(after, tmp_path, monkeypatch):
    after.desk.path = str(tmp_path / "out.csv")
    monkeypatch.setattr(after.session.engine.events, "snapshot",
                        lambda: [(1.0, "12:00:00", "BUG", "=HYPERLINK(\"http://example.invalid\")")])
    saved(after, "events")
    assert not read(after.desk.path)[1][3].startswith("=")


def test_nothing_is_offered_before_there_is_something(program):
    assert [export.there_is(program, kind) for kind in ("speed", "events")] == [False, False]


def test_who_changes_their_mind_gets_no_file_and_no_word(after, tmp_path):
    after.desk.path = ""
    assert not saved(after, "speed") and after.desk.told == after.desk.faults == []


def test_a_file_that_cannot_be_written_is_said_and_the_old_one_stays(after, tmp_path, monkeypatch):
    path = tmp_path / "out.csv"
    path.write_text("mine", encoding="utf-8")
    after.desk.path = str(path)

    def full(*_args, **_kw):
        raise OSError("the disk is full")
    monkeypatch.setattr(csv_export, "write_atomically", full)
    assert not saved(after, "speed")
    assert after.desk.faults == [(T("log.csv_error"), f"{T('win.export.failed')}\n\nthe disk is full")] and after.desk.told == []
    assert path.read_text(encoding="utf-8") == "mine"


def test_a_slow_disk_does_not_hold_the_window(after, tmp_path, monkeypatch):
    after.desk.path = str(tmp_path / "out.csv")
    go_on, real = threading.Event(), csv_export.write_atomically
    monkeypatch.setattr(csv_export, "write_atomically", lambda *args, **kw: go_on.wait(120) and real(*args, **kw))
    worker = export.save(after, "speed")
    after.settle()
    assert worker.is_alive() and after.desk.told == [], "it is not said before it is there"
    go_on.set()
    worker.join(20)
    after.settle()
    assert after.desk.told == [(T("win.export.saved"), True)]


def test_the_connections_say_where_the_person_looks_that_they_are_saved(after, tmp_path, monkeypatch):
    """The same for every table of a tool: all of them end in ``csv_export._written``."""
    after.desk.path = str(tmp_path / "out.csv")
    files.save_connections(after)
    rig.until(lambda: after.desk.told, after.settle)
    assert after.desk.told == [(T("win.export.saved"), True)] and len(read(after.desk.path)) > 1

    def full(*_args, **_kw):
        raise OSError("the disk is full")
    monkeypatch.setattr(csv_export, "write_atomically", full)
    csv_export.export_sockets(after.app, [])
    rig.until(lambda: after.desk.faults, after.settle)
    assert after.desk.faults == [(T("log.csv_error"), f"{T('win.export.failed')}\n\nthe disk is full")] and len(after.desk.told) == 1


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


def test_the_counters_come_with_the_session_they_are_of(after, tmp_path):
    after.desk.path = str(tmp_path / "out.csv")
    saved(after, "counters")
    kept, info = dict(read(after.desk.path)[1:]), after.session.engine.session_info()
    assert (kept["session_start"], kept["session_stop"], kept["seed"]) == (info["start"], info["stop"], str(info["seed"]))
    assert float(kept["session_elapsed_s"]) > 0 and None not in kept.values() and "None" not in kept.values()


def test_the_speed_is_that_of_the_last_hour(after):
    """A window that is out of sight takes a reading a second, and as many of them are two hours."""
    line = after.samples.history
    line.clear()
    line.extend((float(at), 1.0, 1.0) for at in range(7200))
    assert len(list(export.KINDS["speed"][2](after))) == export.HOUR_S + 1


def test_the_program_ends_after_the_files_it_was_asked_for():
    written, never = [], threading.Event()
    csv_export.Writer(target=lambda: written.append(not never.wait(0.3)), daemon=True).start()
    csv_export.wait_for_files()
    assert written == [True]
    csv_export.Writer(target=lambda: never.wait(120), daemon=True).start()
    csv_export.wait_for_files(0.1)              # a disk that does not answer does not hold it for ever
    never.set()
