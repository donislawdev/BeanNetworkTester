"""What stands behind the new window (``beantester/window/core``): no toolkit, no screen, no driver.

The window is thrown away and built again whenever a person changes the size of the letters or the
language, so everything that must not be lost lives here and is checked here.
"""
import inspect
import json
import os
import re
import subprocess
import sys
import threading
import time
from itertools import pairwise
from types import SimpleNamespace

import pytest
import window_rig as rig
from fuzzing import inputs
from hypothesis import given
from hypothesis import strategies as st

from beantester import capture_backend, driverwait, hotkeys, matchers
from beantester.damage import IMPAIRMENT_DROP_KEYS
from beantester.filters import CLI_FILTERS
from beantester.gui import assistant_link
from beantester.gui.pages.conns import COLUMNS as OLD_COLUMNS
from beantester.gui.prefs import PREFS, ui_key
from beantester.i18n import T, set_language
from beantester.settings import DEFAULT_SETTINGS
from beantester.synthetic import SyntheticDivert
from beantester.views import event_cells
from beantester.window.core import (assistants, connections, counters, desk, export, files, keys, programs,
                                    questions, rows, samples,
                                    session, story, summary, tables)
from beantester.window.core.events import described
from beantester.window.core.networks import LONGEST, shown_name
from beantester.window.core.pages import PAGES

HAND_EDITED = {
    "empty": b"", "not json": b"{", "a list": b"[1, 2]", "not text": bytes(range(256)),
    "wrong kinds": json.dumps({
        **{ui_key(key): value for key, value in {
            "interface_size": "big", "text_size": [1], "theme": 7, "log_lines": -4, "rate_unit": "parsec",
            "chart_seconds": "nan"}.items()}, "page": {"a": 1}, "language": 12, "conn_sort": 3,
        "event_sort": None, "tables": [], "main_window": "x", "profile": ["x"], "overlay.pos": 1e308}).encode(),
    "wrong inside": json.dumps({
        "conn_sort": {"col": 9, "reverse": "x"}, "tables": {"window.connections": [1], "window.events": {"order": 5}},
        "page": "catalogue2", "language": "xx", "profile": "no such network"}).encode(),
    "huge": json.dumps({"page": "live", "profile": "x" * 3_000_000}).encode(),
}


@pytest.fixture
def program(tmp_path):
    with rig.running(tmp_path) as made:
        yield made


def play(program):
    """A session that has already carried traffic."""
    program.session.start()
    program.session.wait()
    assert program.session.running, program.session.fault
    rig.until(lambda: any(program.samples.rates() or ()), program.tick)
    program.settle()


# -- no toolkit -------------------------------------------------------------------------------------------- #
def test_the_core_loads_no_toolkit():
    """Asked of a process of its own: this one may have loaded either long ago."""
    code = ("import importlib, pkgutil, sys, beantester.window.core as core\n"
            "names = [m.name for m in pkgutil.iter_modules(core.__path__)]\n"
            "for name in names: importlib.import_module('beantester.window.core.' + name)\n"
            "print(len(names), [t for t in ('tkinter', 'PySide6') if t in sys.modules])")
    done = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=120)
    count, _, loaded = done.stdout.strip().partition(" ")
    assert done.returncode == 0, done.stderr
    assert int(count) > 20 and loaded == "[]"


def test_a_desk_of_a_test_answers_what_a_desk_is_asked():
    """The core talks to a window through ``Desk``. A stand-in that lost a method would hide a call."""
    asked = [name for name in vars(desk.Desk) if not name.startswith("_")]
    assert len(asked) >= 8
    for name in asked:
        ours, theirs = (inspect.signature(getattr(one, name)) for one in (rig.Told, desk.Desk))
        assert len(ours.parameters) == len(theirs.parameters), name


# -- nothing of the program is lost ------------------------------------------------------------------------ #
def test_every_setting_is_asked_somewhere():
    assert questions.forgotten() == set()


def test_the_check_of_the_settings_can_fail(monkeypatch):
    monkeypatch.setitem(questions._ITEMS, "destination", ("dst_ip", "family"))
    assert questions.forgotten() == {"dst_port"}


def test_every_column_of_the_old_table_is_in_the_new_one(program):
    assert set(OLD_COLUMNS) <= {column.key for column in tables.connection_table(program).columns}


def test_every_reason_of_a_loss_has_words():
    """``why_lost`` names each counter that "Not delivered" is made of, and a new one must not be silent."""
    assert set(IMPAIRMENT_DROP_KEYS) <= set(counters.WHY_LOST)
    shown = {key for _title, _about, found in counters.groups() for key, _name, _tip in found}
    assert set(IMPAIRMENT_DROP_KEYS) <= shown


@given(st.dictionaries(st.sampled_from(sorted(IMPAIRMENT_DROP_KEYS)), st.integers(0, 10 ** 9)))
def test_the_reasons_add_up_to_what_was_lost(stats):
    """The sentence named three reasons and was silent about a fourth: seen by a tester who added them up."""
    numbers = [int(one.replace(",", "")) for one in re.findall(r"(?:^|, )([\d,]+) ", counters.why_lost(stats))]
    assert sum(numbers) == sum(stats.values()) and len(numbers) <= 4


# -- a session --------------------------------------------------------------------------------------------- #
def test_a_whole_session(program):
    said = []
    program.session.changed.connect(lambda: said.append(program.session.state))
    program.form.load_network("presets.cafe")
    play(program)
    assert said[:2] == [session.STARTING, session.RUNNING]
    assert any(program.samples.rates())
    assert program.session.clock()
    assert shown_name("presets.cafe") in list(program.log.lines)[-1][-1], "the last line says what runs now"
    program.session.stop()
    assert program.session.busy == session.STOPPING
    program.session.wait()
    assert program.session.state == session.STOPPED and not program.session.clock()
    assert program.samples.count("seen"), "the numbers of the last session stay to be read"


def test_the_number_the_line_and_the_peak_are_one_speed(program, monkeypatch):
    """50 KB arrive every half a second, and a page change adds readings in between: still about 100 KB/s."""
    clock, stamps = [0.0], [at / 2 for at in range(20)] + [3.02, 3.04, 7.01]

    def arrived(at):
        return int(at / 0.5) * 50 * 1024

    monkeypatch.setattr(samples.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(program.session.engine, "stats_snapshot",
                        lambda: {"bytes_in": arrived(clock[0]), "bytes_out": 0})
    assert program.samples.rates() is None, "no speed is known before the first second is over"
    seen, stamps = [], sorted(stamps)
    for clock[0] in stamps:
        program.samples.take()
        if program.samples.history:
            assert program.samples.rates() == program.samples.history[-1][1:]
            seen.append(program.samples.rates()[0])
    alone = [(arrived(b) - arrived(a)) / 1024 / (b - a) for a, b in pairwise(stamps)]
    assert min(alone) == 0 and max(alone) > 100, "readings that are even one by one would prove nothing"
    assert len(seen) > 15 and 90 < min(seen) and max(seen) <= 100.01
    assert program.samples.peak()[0] == max(seen)


@pytest.mark.parametrize("lost, said", [
    ({}, False), ({"drop_loss": 9, "drop_rate": 8}, False), ({"drop_loss": 8, "drop_rate": 9}, True)])
def test_the_speed_limit_is_named_only_when_it_lost_the_most(lost, said):
    assert counters.limit_explains(lost) is said


@pytest.mark.parametrize("down, up, said", [
    ("4 MB/s", "1.25 MB/s", "↓ 4  ↑ 1.25 MB/s"), ("4 MB/s", "512 KB/s", "↓ 4 MB/s  ↑ 512 KB/s"),
    ("3%", "1%", "↓ 3%  ↑ 1%"), ("no limit", "5 KB/s", "↓ no limit  ↑ 5 KB/s"),
    ("no limit", "no limit", "↓ no limit  ↑ no limit")])
def test_a_unit_stands_once_when_both_directions_have_it(down, up, said):
    assert summary.both_ways(down, up) == said


def test_a_change_waits_until_it_is_applied(program):
    play(program)
    program.form.put("loss", "20")
    program.form.put("seed", "5")
    assert program.form.pending() == {"loss"} and program.form.waiting() == {"seed"}
    program.session.apply()
    assert program.form.pending() == set() and program.form.waiting() == {"seed"}
    program.form.put("loss", "3")
    program.form.take_back()
    assert program.form.values["loss"] == 20


def test_a_start_only_setting_is_said_to_be_of_the_next_session(program):
    program.form.put("duration", "60")
    play(program)
    program.form.put("duration", "120")
    assert (program.form.pending(), program.form.waiting()) == (set(), {"duration"})
    program.session.apply()
    assert program.form.applied["duration"] == 60.0 and program.form.waiting() == {"duration"}


NARROW = {"narrow_filter": True, "dst_port": "443"}


def test_a_narrowed_session_keeps_its_servers_until_it_ends(program, monkeypatch):
    """The driver was given them when it opened. "Applied" would be a lie, and the report would repeat it."""
    form, session = program.form, program.session
    form.put_all(NARROW)
    play(program)
    if not session.engine.capture_narrowed():
        monkeypatch.setattr(session.engine, "capture_narrowed", lambda: True)
        session._set("running", dict(form.applied))
    assert form.locked("dst_port") and form.asleep("dst_port") == (True, "fields.locked_running")
    form.put_all({"dst_port": "8443", "latency": 80.0})
    assert (form.pending(), form.waiting()) == ({"latency"}, {"dst_port"})
    session.apply()
    assert (form.applied["dst_port"], form.applied["latency"]) == ("443", 80.0)
    assert (form.pending(), form.waiting()) == (set(), {"dst_port"})
    fact = next(fact for fact in summary.facts(program) if "dst_port" in fact.keys)
    assert fact.waits
    offered = dict(filter(None, rows.actions(program, flows(1)[0], "remote_ip", "Address", "10.0.0.1")))
    assert offered[rows.T("win.row.only_server")] is None, "it would change nothing until the end"
    session.stop()
    session.wait()
    assert not form.locked("dst_port") and form.fixed == session_locks()


def session_locks():
    from beantester.window.core.form import START_ONLY
    return START_ONLY


def test_a_session_that_is_not_narrowed_takes_another_server_at_once(program):
    play(program)
    program.form.put("dst_port", "8443")
    assert not program.form.locked("dst_port") and program.form.pending() == {"dst_port"}
    program.session.apply()
    assert program.form.applied["dst_port"] == "8443" and not program.form.pending()


def test_the_note_about_a_narrowed_capture_is_of_what_the_form_says(program, monkeypatch):
    form = program.form
    form.put_all(NARROW)
    play(program)
    monkeypatch.setattr(program.session.engine, "capture_narrowed", lambda: True)
    before = counters.narrowed(program)
    form.put("dst_port", "")            # the next session would capture everything again
    assert counters.narrowed(program) != before
    form.put("dst_port", "443")
    assert counters.narrowed(program) == before


def test_a_mistake_in_the_form_starts_nothing(program):
    program.form.put("latency", "abc")
    program.session.start()
    assert program.session.state == session.STOPPED
    assert program.session.fault and program.desk.flashes == 1
    program.session.heard()
    assert program.session.fault == ""


def test_a_driver_that_does_not_open_is_told(program):
    def broken():
        raise OSError(5, "no")
    program.session.open_divert = broken
    program.session.start()
    program.session.wait()
    program.tick()
    assert program.session.state == session.STOPPED and program.form.applied is None
    assert ("fault", "bad") in [found[:2] for found in program.warnings.now]


@pytest.mark.parametrize("fault, said", [(SystemExit("the driver gave up"), "the driver gave up"),
                                         (OSError(5, "no"), "no"), (MemoryError(), "MemoryError")])
def test_the_person_reads_what_really_stopped_a_start(program, fault, said):
    """Also a fault that is no ``Exception``, and one that brings no words with it."""
    def broken():
        raise fault
    program.session.open_divert = broken
    program.session.start()
    program.session.wait()
    assert program.session.state == session.STOPPED
    assert said in program.session.fault, program.session.fault


def test_a_fault_while_stopping_ends_the_session_and_is_noted(program, monkeypatch):
    noted, fault = [], SystemExit("the driver gave up")
    play(program)
    really = program.session.engine.stop

    def broken():
        really()
        raise fault
    monkeypatch.setattr(program.session.engine, "stop", broken)
    monkeypatch.setattr(session.crashlog, "note", lambda error, area: noted.append(error))
    program.session.stop()
    program.session.wait()
    assert program.session.state == session.STOPPED and noted == [fault]


def test_a_session_that_broke_by_itself_calls_the_person_back(program):
    play(program)
    program.session.engine.worker_failed(OSError(5, "the driver went away"))
    program.tick()
    assert program.session.state == session.STOPPED and program.form.applied is None
    assert "the driver went away" in program.session.fault and program.desk.flashes == 1


def test_a_session_a_person_stopped_calls_nobody(program):
    play(program)
    program.session.stop()
    program.session.wait()
    assert program.session.state == session.STOPPED and not program.session.fault and not program.desk.flashes


def test_a_scenario_that_plays_is_not_taken_away(program):
    program.scenario.use(object(), "steps.json")
    program.session.state = "running"
    program.log.settle()
    before = len(program.log.lines)
    files.drop_scenario(program)
    program.log.settle()
    assert program.scenario.name == "steps.json" and len(program.log.lines) == before + 1
    program.session.state = "stopped"
    files.drop_scenario(program)
    assert program.scenario.chosen is None


def test_a_window_that_closes_does_not_let_a_start_through(program):
    opened, gone = [], threading.Event()

    class Driver(SyntheticDivert):
        def open(self):
            opened.append(self)

    def after_the_window():
        """The start is still being prepared when the window goes."""
        assert gone.wait(120)
        return Driver()
    program.session.open_divert = after_the_window
    program.session.start()
    program.closing()
    gone.set()
    program.session.wait()
    assert opened == [] and not program.session.engine.is_running()
    program.session.closing = False
    program.session.engine.start("true", divert=Driver())
    assert len(opened) == 1, "a driver that opens would not be seen"
    program.close()
    assert not program.session.engine.is_running()


def test_a_fault_of_the_window_is_told_once_and_the_session_goes_on(program):
    play(program)
    for _ in range(3):
        try:
            raise RuntimeError("drawn wrong")
        except RuntimeError as error:
            program.fault(error)
    assert program.desk.faults == [], "it broke in the middle of a drawing: no window may open from there"
    program.desk.turn()
    assert len(program.desk.faults) == 1
    assert program.session.running and program.session.engine.is_running()


def test_a_broken_tick_does_not_stop_the_ticks(program, monkeypatch):
    monkeypatch.setattr(program.warnings, "look", lambda: 1 / 0)
    program.tick()
    program.desk.turn()
    assert len(program.desk.faults) == 1


# -- what a person must know ------------------------------------------------------------------------------- #
def test_a_session_that_reaches_nobody_says_so(program):
    program.form.load_network("presets.cafe")
    program.form.put("target", "surely-no-such-program.exe")
    play(program)
    rig.until(lambda: program.warnings.idle, program.tick)
    words = next(words for name, _kind, words in program.warnings.now if name == "target")
    assert "surely-no-such-program.exe" in words
    assert "reach" not in [name for name, _kind, _words in program.warnings.now]


def test_a_session_for_everybody_is_not_idle(program):
    program.form.load_network("presets.cafe")
    play(program)
    assert not program.warnings.idle
    assert "reach" in [name for name, _kind, _words in program.warnings.now]


# -- the list of connections ------------------------------------------------------------------------------- #
class Counting:
    """An engine whose rows go on changing after they were handed out, as those of the real one do."""

    def __init__(self, count):
        self.rows = [{"proto": "TCP", "remote_ip": f"10.0.0.{at}", "remote_port": 1, "local_port": at, "sent_in": at,
                      "bytes_in": at, "bytes_out": 0, "sent": at, "sent_out": 0, "packets": 1, "first": 0, "last": 1}
                     for at in range(count)]

    def connections_snapshot(self, limit):
        return list(self.rows)

    def targeting_active(self):
        return False

    def count_on(self):
        for row in self.rows:
            row["sent_in"] = 1000 - row["sent_in"]


def _decided(count):
    engine = Counting(count)
    made = connections.Connections._decide({
        "held": None, "engine": engine, "query": "", "sort": "down", "descending": True, "limit": 4, "names": {},
        "now": 1.0, "targeted": False, "from": None, "total": 0})
    engine.count_on()
    return made["matched"], [row["sent_in"] for row in made["rows"]]


@pytest.mark.parametrize("still", [100, 6])
def test_what_is_shown_is_what_was_sorted(monkeypatch, still):
    monkeypatch.setattr(connections, "STILL", still)
    assert _decided(20) == (20, [19, 18, 17, 16])


def test_the_check_of_the_sorting_can_fail(monkeypatch):
    monkeypatch.setattr(connections, "_still", lambda rows: rows)
    assert _decided(20)[1] == [981, 982, 983, 984]


def test_a_frozen_list_stands_still(program):
    play(program)
    listed = program.connections
    listed.ask()
    rig.until(lambda: listed.rows, program.settle)
    listed.freeze(True)
    before = [dict(row) for row in listed.rows]
    for _ in range(4):
        program.tick()
        listed.tick()
    assert listed.rows == before


def test_an_answer_from_before_a_freeze_comes_too_late(program):
    """The worker was still reading when a person stopped the list: other rows must not take their place."""
    listed = listed_of(program, flows(30))
    for on in (True, False):
        late = listed._decide({"held": listed._held, "engine": program.session.engine, "query": "app1", "limit": 0,
                               "sort": "down", "descending": True, "names": {}, "now": 1.0, "targeted": False,
                               "from": None, "total": 30})
        listed.frozen, listed._held = on, {"rows": listed.rows, "query": "", "still": True} if on else None
        before, poll = listed.rows, listed._model.poll
        listed._model.poll = lambda late=late: late
        listed.settle()
        assert listed.rows is before, "frozen" if on else "let go"
        listed._model.poll = poll


def test_a_list_that_stands_still_does_not_count_on(program, monkeypatch):
    """More rows than are copied for nothing: the engine goes on writing into them."""
    monkeypatch.setattr(connections, "STILL", 5)
    theirs = flows(30)
    listed = listed_of(program, theirs)
    settle(program, lambda: listed.freeze(True))
    before = [dict(row) for row in listed.rows]
    for row in theirs:
        row["down"] += 5000
    assert listed.rows == before
    settle(program, lambda: listed.order("remote_ip", False))
    assert sorted(map(str, listed.rows)) == sorted(map(str, before))


def test_other_connections_wanted_let_the_frozen_ones_go(program):
    listed = listed_of(program, [{**row, "scoped": row["local_port"] < 11} for row in flows(30)])
    settle(program, lambda: listed.freeze(True))
    program.prefs.put("scope_view_to_target", True)
    settle(program, listed.recount)
    assert not listed.frozen and len(listed.rows) == len([row for row in listed.rows if row["scoped"]])


# -- the form ---------------------------------------------------------------------------------------------- #
def listed_of(program, rows, limit="0"):
    """The list with ``rows`` in it, as if the engine had them."""
    listed = program.connections
    program.session.engine.connections_snapshot = lambda limit=None: rows
    program.form.put("row_limit", limit)
    settle(program, listed.ask)
    return listed


def settle(program, change):
    """``change()`` asks the worker for something: until its answer is taken in."""
    answers = []
    program.connections.changed.connect(lambda: answers.append(1))
    change()
    rig.until(lambda: answers, program.settle)


def flows(count):
    return [{"proc": f"app{n % 3}.exe", "remote_ip": f"10.0.0.{n}", "remote_port": 443, "local_port": n,
             "proto": "TCP", "down": 1000 * n, "up": 0, "scoped": True} for n in range(1, count + 1)]


def test_a_search_in_a_frozen_list_can_be_taken_back(program):
    listed = listed_of(program, flows(30))
    settle(program, lambda: listed.freeze(True))
    settle(program, lambda: listed.search("app1"))
    assert (len(listed.rows), listed.matched, listed.total) == (10, 10, 30)
    settle(program, lambda: listed.search(""))
    assert (len(listed.rows), listed.matched, listed.total) == (30, 30, 30)


def test_a_frozen_list_keeps_what_it_said_about_the_rows_it_does_not_show(program):
    listed = listed_of(program, flows(30), limit="10")
    before = listed.matched, listed.total, listed.sums
    assert before[:2] == (30, 30) and len(listed.rows) == 10
    settle(program, lambda: listed.freeze(True))
    settle(program, lambda: listed.order("remote_ip", False))
    assert (listed.matched, listed.total, listed.sums) == before and len(listed.rows) == 10


def test_the_list_is_read_once_more_when_the_session_is_over(program, monkeypatch):
    """The last packets are counted at the very end, and nobody ticks after it."""
    play(program)
    listed, asked = program.connections, []
    settle(program, listed.ask)
    monkeypatch.setattr(listed, "ask", lambda: asked.append(listed._settled()))
    listed._asked = time.monotonic()
    listed.tick()
    assert asked == [], "a second has not gone by"
    program.session.stop()
    program.session.wait()
    listed.tick()
    assert len(asked) == 1 and asked[0] is not None


def test_a_session_is_over_when_its_last_packets_are_counted(program, monkeypatch):
    play(program)
    engine = program.session.engine
    settled = []
    monkeypatch.setattr(engine, "connections_settled", lambda: bool(settled))
    engine.stop()
    program.tick()
    assert program.session.running, "the engine is still counting"
    settled.append(1)
    program.tick()
    assert program.session.state == "stopped"
    assert program.samples.stats == engine.stats_snapshot()


def test_a_view_that_breaks_keeps_nobody_from_the_news(program):
    heard = []

    def breaks():
        raise ValueError("a planted fault")
    program.session.changed.connect(breaks)
    program.session.changed.connect(lambda: heard.append(program.session.state))
    for ask, state in ((program.session.start, "starting"), (program.session.wait, "running"),
                       (program.session.stop, "stopping"), (program.session.wait, "stopped")):
        with pytest.raises(ValueError, match="planted"):
            ask()
        assert heard[-1] == state
    assert not program.session.engine.is_running()
    program.session.changed.forget_views()


def test_only_the_name_of_a_program_needs_all_the_connections(program):
    rows_, read = flows(3), []
    program.session.engine.connections_snapshot = lambda limit=None: read.append(1) or rows_
    for column in ("remote_ip", "proto", "scoped", "proc"):
        read.clear()
        program.connections.query = ""
        program.connections.ask = lambda: None
        rows._narrow(program, rows_[0], column, False)
        assert program.connections.query and bool(read) == (column == "proc"), column


def test_the_menu_of_a_row_searches_for_the_name_it_shows(program, monkeypatch):
    """The port has another owner by the time a person chooses a line of the open menu."""
    row = {**flows(1)[0], "proc": ""}
    listed = program.connections
    listed.names = {1: "first.exe"}
    offered = dict(filter(None, rows.actions(program, row, "proc", "Program", "first.exe")))
    listed.names = {1: "second.exe"}
    asked = []
    monkeypatch.setattr(listed, "search", asked.append)
    for words, act in offered.items():
        if act is not None and "first.exe" in words:
            act()
    assert any("first.exe" in query for query in [*asked, str(program.form.raw()["target"])])
    assert not any("second.exe" in query for query in [*asked, str(program.form.raw()["target"])])


@pytest.mark.parametrize("port, wanted, shown", [(443, "443", "10.0.0.1:443"), (0, "0", "10.0.0.1:0"),
                                                 (None, "", "10.0.0.1")])
def test_a_port_is_shown_and_aimed_at_as_it_is(program, port, wanted, shown):
    """Port 0 is a port. Without one, as in ICMP, the whole server is meant."""
    row = {**flows(1)[0], "remote_port": port}
    column = next(column for column in tables.connection_table(program).columns if column.key == "remote_port")
    assert column.text(row) == wanted
    rows.limit_to(program, row)
    program.log.settle()
    assert program.form.values["dst_port"] == wanted
    assert program.log.lines[-1][1].endswith(shown) or program.log.lines[-2][1].endswith(shown)


def test_a_mistake_stays_with_its_reason_and_the_good_value_works(program):
    form = program.form
    form.put("latency", "120")
    form.put("latency", "12x")
    assert form.values["latency"] == 120 and form.raw()["latency"] == "12x" and form.faults["latency"]
    with pytest.raises(ValueError):
        form.settings()
    form.put("latency", "120")
    assert not form.faults and form.settings()["latency"] == 120


def test_a_name_with_a_comma_is_one_name(program):
    """A program can be called "a, b.exe", and the field writes that comma with a backslash."""
    text = matchers.add_term("", "a, b.exe")
    assert "a, b.exe" in questions.whose({**DEFAULT_SETTINGS, "target": matchers.add_term(text, "c.exe")})
    assert matchers.split_terms(matchers.add_term(text, "a, b.exe", "c.exe", "", "c.exe")) == ["a, b.exe", "c.exe"]


def test_a_thousand_programs_are_added_at_once(program):
    """Each one alone meant reading the whole field again: 4 s for 2000 of them."""
    names = [f"program {at}.exe" for at in range(2000)]
    began = time.process_time()
    text = matchers.add_term("", *names)
    assert matchers.split_terms(text) == names and time.process_time() - began < 1.0


def test_upload_set_apart_starts_from_download_and_not_from_an_old_mistake(program):
    form = program.form
    form.put("asym", True)
    form.put("latency_up", "abc")
    assert "latency_up" in form.faults
    form.put("asym", False)
    form.put("latency", "70")
    told = []
    form.changed.connect(told.append)
    form.put("asym", True)
    assert "latency_up" not in form.faults and form.raw()["latency_up"] == 70.0
    assert "latency_up" in told[-1], "the field would still show the mistake"
    form.replace({"asym": False, "latency_up": 999999999})      # a file edited by hand
    assert not form.faults, "a field nobody can reach would stop every start"
    form.put("asym", True)
    assert form.settings()["latency_up"] == 70


def test_the_line_of_a_network_knows_a_shorter_queue(program):
    default = summary.network_line(program, "presets.perfect")
    program.networks.save("Short", {**DEFAULT_SETTINGS, "buffer": 5.0})
    assert summary.network_line(program, "Short") != default


def test_a_warning_names_the_programs_of_the_running_session(program, monkeypatch):
    """Not those the form or an older START named, and one with a comma in it is one."""
    play(program)
    session = program.session
    live = SimpleNamespace(expression=matchers.add_term("", "a, b.exe", "c.exe"), matched=False, refreshes=9)
    monkeypatch.setattr(session.engine, "targeting", lambda: live)
    session._target = "old.exe"
    program.warnings.look()
    said = next(words for name, _kind, words in program.warnings.now if name == "target")
    assert "a, b.exe, c.exe" in said and "old.exe" not in said


def test_a_network_is_known_again_by_its_values(program):
    form = program.form
    form.load_network("presets.cafe")
    was = form.values["loss"]
    form.put("loss", "77")
    assert form.profile == ""
    form.put("loss", str(was))
    assert form.profile == "presets.cafe"


def test_clear_all_can_be_taken_back_and_leaves_the_programs_own_settings(program):
    form = program.form
    form.load_network("presets.cafe")
    form.put("target", "a.exe")
    form.put("row_limit", "50")
    before = dict(form.values)
    form.clear()
    assert form.nothing_differs() and form.values["row_limit"] == 50
    form.unclear()
    assert form.values == before


def test_taking_a_clear_back_touches_nothing_it_did_not_clear(program):
    form = program.form
    form.load_network("presets.cafe")
    form.put("seed", "7")
    form.clear()
    form.put("row_limit", "50")             # chosen after the clearing
    play(program)
    form.unclear()                          # the seed cannot change while a session runs
    assert form.values["row_limit"] == 50 and form.values["seed"] == DEFAULT_SETTINGS["seed"]
    assert form.profile == "presets.cafe"


def test_a_file_that_holds_nonsense_is_a_mistake_on_the_screen(program):
    program.form.replace({"loss": 900, "dst_port": "http", "latency": 5})
    assert set(program.form.faults) == {"loss", "dst_port"}
    assert program.form.values["latency"] == 5 and program.form.values["loss"] == DEFAULT_SETTINGS["loss"]


def test_a_damaged_settings_file_changes_nothing(program, tmp_path):
    path = tmp_path / "test.json"
    program.desk.path = str(path)
    program.form.load_network("presets.cafe")
    before = dict(program.form.values)
    for data in (b"", b"{", b"[]", bytes(range(256)), b"9" * 100_000):
        path.write_bytes(data)
        program.desk.faults.clear()
        files.open_settings(program)
        assert len(program.desk.faults) == 1 and program.form.values == before, data[:20]


def test_a_folder_the_system_does_not_open_is_named(program):
    """Then the person needs its path, and a place to copy it from."""
    files.open_own_folder(program)
    folder = program.desk.folders[-1]
    assert os.path.isdir(folder) and not program.desk.faults
    program.desk.takes = False
    files.open_own_folder(program)
    assert len(program.desk.faults) == 1 and folder in program.desk.faults[0][1]


def test_settings_saved_to_a_file_come_back(program, tmp_path):
    program.desk.path = str(tmp_path / "test.json")
    program.form.load_network("presets.cafe")
    program.form.put("target", "a.exe")
    before = dict(program.form.values)
    files.save_settings(program)
    program.form.clear()
    files.open_settings(program)
    assert program.form.values == before and not program.desk.faults


def test_the_bar_the_dots_and_the_list_count_the_same(program):
    form = program.form
    form.load_network("presets.cafe")
    form.put_all({"dst_ip": "10.0.0.1", "ipv4_only": True})
    found = summary.facts(program)
    assert sum(summary.counts(found)) == len(found)
    taken_back = {key for fact in found for key in fact.keys}
    form.put_all({key: DEFAULT_SETTINGS[key] for key in taken_back})
    assert summary.facts(program) == [] and form.nothing_differs()


# -- networks of a person ---------------------------------------------------------------------------------- #
def test_the_name_of_a_network_is_checked(program):
    networks = program.networks
    assert networks.fault("  ") and networks.fault("x" * (LONGEST + 1)) and networks.fault("Cafe (crowded WiFi)")
    assert networks.fault("Office") == ""


def test_a_network_is_saved_renamed_and_deleted(tmp_path):
    with rig.running(tmp_path) as program:
        program.form.put("loss", "7")
        program.networks.save(" Office ", program.form.values)
        program.networks.rename("Office", "Office ")        # the same name: nothing is lost
        program.networks.rename("Office", "Home")
    with rig.running(tmp_path) as program:
        assert program.networks.names() == ["Home"]
        program.choose_network("Home")
        assert program.form.values["loss"] == 7 and program.form.profile == "Home"
        program.networks.delete("Home")
        program.form.recheck_network()
        assert program.networks.names() == [] and program.form.profile == ""


# -- the settings of the program --------------------------------------------------------------------------- #
@pytest.mark.parametrize("name", HAND_EDITED)
def test_a_file_edited_by_hand_never_stops_the_program(tmp_path, name):
    data = HAND_EDITED[name]
    with rig.running(tmp_path, ui=data, profiles=data) as program:
        program.open()
        program.tick()
        assert program.page in PAGES
        assert program.prefs["interface_size"] == 100 and program.prefs["log_lines"] > 0
        assert program.connections.sort and program.events.sort
        for table in (tables.connection_table(program), tables.events_table(program)):
            assert tables.arrangement(program, table)
        assert not program.desk.faults


def test_the_layout_is_forgotten_and_nothing_else(tmp_path):
    kept = {"tables": {"window.events": {"widths": {"t": 300}}, "sockets": {"widths": {"a": 1}}},
            "main_window": {"x": 1}, ui_key("rate_unit"): "mb", "language": "en"}
    with rig.running(tmp_path, ui=json.dumps(kept).encode()) as program:
        told = []
        program.unarranged.connect(lambda: told.append(1))
        program.desk.answer = False
        program.forget_layout()
        assert not told and "main_window" in program.ui.data
        program.desk.answer = True
        program.forget_layout()
        assert told == [1] and "main_window" not in program.ui.data
        assert list(program.ui.get("tables")) == ["sockets"], "the old window has tables of its own"
        assert program.prefs["rate_unit"] == "mb" and program.ui.get("language") == "en"


def test_a_setting_that_could_not_be_kept_is_said_and_written_again(program, monkeypatch):
    kept, answers = [], ["No room", None]
    monkeypatch.setattr(program.ui, "persist", lambda: kept.append(1) or answers.pop(0))
    program.prefs.put("log_lines", 700)
    program.log.settle()
    assert "No room" in program.log.lines[-1][1]
    program.prefs.put("log_lines", 700)             # the same choice once more
    assert len(kept) == 2
    program.prefs.put("log_lines", 700)             # it is kept by now
    assert len(kept) == 2


def test_two_settings_that_belong_together_are_written_once(program, monkeypatch):
    kept, really, told = [], program.ui.persist, []
    monkeypatch.setattr(program.ui, "persist", lambda: kept.append(1) or really())
    program.prefs.changed.connect(told.append)
    assistants.allow(program, "mcp_read", True)
    assistants.allow(program, "mcp_act", True)
    before = len(kept)
    assistants.allow(program, "mcp_read", False)    # and with it the second one
    assert len(kept) == before + 1 and {"mcp_read", "mcp_act"} <= set(told[-2:])


def test_fewer_lines_of_the_log_are_told_to_the_view(program):
    for at in range(40):
        program.log.say(f"line {at}")
    program.log.settle()
    told = []
    program.log.changed.connect(lambda *_: told.append(len(program.log.lines)))
    monkey = program.log.keep
    program.log.keep = lambda: 10
    program.log.settle()
    program.log.keep = monkey
    assert told == [10]


def test_a_search_of_the_events_speaks_the_language_of_the_window(program):
    play(program)
    program.session.mark()
    events = program.events
    try:
        set_language("en")
        events.query = T("win.bug.no_note")
        assert len(events.look()) == 1
        set_language("pl")
        assert events.look() == [], "nothing says these words any more"
        events.query = T("win.bug.no_note")
        assert len(events.look()) == 1
    finally:
        set_language("en")


UNTOLD = story.Story(None)              # a session nobody told: its events are said from their own words


def started(driver, seed=7, seconds=0.0):
    """An event as ``engine.start`` writes it down."""
    length = f", duration={seconds:g}s" if seconds else ""
    return 0.0, "2026-12-30 08:00:00", "START", f"filter={driver}, seed={seed}{length}"


def test_the_start_of_a_session_is_said_as_in_the_form(program):
    """"filter=(tcp or udp or icmp...), seed=..." is for a machine. The file of the events keeps it."""
    program.form.put("duration", "90")
    play(program)
    engine, events = program.session.engine, program.events
    row = next(event for event in events.look() if event[2] == "START")
    said = next(column.text(row) for column in tables.events_table(program).columns if column.key == "desc")
    assert "filter=" in row[3], "the engine writes it another way now: nothing here is checked"
    assert said == " · ".join((T("win.story.watched"), T("win.whose.all"),
                               f"{T('win.fact.seed')}: {engine.effective_seed()}", f"{T('session.duration')}: 1 min 30 s"))
    events.query = "1 min 30"
    assert row in events.look(), "found by what the cell says"
    assert any("filter=" in line[3] for line in export.KINDS["events"][2](program))


@inputs(200)
@given(name=st.sampled_from(sorted(CLI_FILTERS)), seed=st.integers(-2**63, 2**63), seconds=st.floats(0, 1e9))
def test_every_start_the_engine_can_write_is_read(name, seed, seconds):
    said = described(started(CLI_FILTERS[name], seed, seconds), UNTOLD)
    assert said.startswith(f"{summary.filter_name(name)} · ") and str(seed) in said and "=" not in said
    assert (T("session.duration") in said) == bool(seconds)


@inputs(300)
@given(kind=st.sampled_from(("START", "STOP", "CHANGE", "BUG")), words=st.text(max_size=80))
def test_words_that_are_no_start_are_shown_as_they_are(kind, words):
    event = 0.0, "", kind, words
    assert described(event, UNTOLD) == event_cells(event)[3]


def test_a_narrowed_start_does_not_show_the_filter_of_the_driver():
    said = described(started("(tcp or udp) and (ip.DstAddr == 10.0.0.1)"), UNTOLD)
    assert T("session.capture_narrowed") in said and "DstAddr" not in said and "7" in said


def test_what_the_details_say_has_its_unit_beside_it(program):
    """"Data down (MB)" above "0.00" said nothing for the first minute of a slow session."""
    play(program)
    found = {name: (T(title), said) for name, title, said, _tip in counters.session_facts(program)}
    for name in ("data_down", "data_up", "data_total"):
        title, said = found[name]
        assert "(" not in title and said.split()[1] in ("B", "KB", "MB", "GB") and float(said.split()[0]) > 0
    assert found["eff_loss"][0] == T("win.live.lost"), "one number has one name on this page"


@pytest.mark.parametrize("counts, stats, said", [
    (False, {}, []),
    (False, {"driver_wait_peak_ms": driverwait.WARN_MS - 0.1}, []),
    (False, {"driver_wait_peak_ms": driverwait.WARN_MS}, ["win.warn.driver_wait"]),
    (True, {"driver_wait_peak_ms": 900.0}, []),             # this driver counts what it lost
    (True, {"driver_dropped": 1, "drop_send": 1}, ["win.warn.driver_dropped", "warn.send_failed"]),
    (True, {"kernel_bypassed": 1, "driver_dropped": 1}, ["win.warn.bypassed"]),
    (False, {"drop_send": 1}, ["warn.send_failed"]),
    (False, {"drop_overflow": 1, "driver_wait_peak_ms": 900.0}, ["win.warn.overflow", "win.warn.driver_wait"]),
])
def test_what_the_program_lost_itself_is_said_above_every_page(program, monkeypatch, counts, stats, said):
    """The log says it too, but the log is folded until a person opens it."""
    monkeypatch.setattr(capture_backend.current(), "counts_overload", counts)
    monkeypatch.setattr(program.samples, "stats", stats)
    program.warnings.look()
    for page in PAGES:
        shown = [words for name, _kind, words in program.warnings.on(page) if name in ("engine", "send", "driver")]
        assert shown == [f"{T(key)} {T('win.warn.less_work')}" if key.startswith("win.") else T(key) for key in said], page
    program.warnings.close("driver")
    assert "driver" not in [name for name, *_ in program.warnings.now]
    monkeypatch.setattr(program.samples, "stats", {})       # the next session starts from nothing
    program.warnings.look()
    monkeypatch.setattr(program.samples, "stats", stats)
    program.warnings.look()
    assert ("driver" in [name for name, *_ in program.warnings.now]) == ("win.warn.driver_wait" in said)


def test_a_warning_stands_where_it_can_be_answered(program):
    program.warnings.now = (("reach", "warn", "every program"), ("fault", "bad", "it broke"))
    assert program.warnings.everything
    assert [name for name, *_ in program.warnings.on("simulation")] == ["reach", "fault"]
    for page in PAGES:
        assert ("fault", "bad", "it broke") in program.warnings.on(page), "a fault is said everywhere"
        assert (len(program.warnings.on(page)) == 2) == (page == "simulation")


def test_a_preference_survives_without_a_good_end(tmp_path):
    with rig.running(tmp_path) as program:
        program.prefs.put("theme", "sepia")
        assert json.loads((tmp_path / rig.UI_FILE).read_text(encoding="utf-8"))[ui_key("theme")] == "sepia"


def test_an_assistant_that_may_act_may_read(program):
    read, act = assistants.LEVELS
    assert assistants.allow(program, read, True) == "" and assistants.allow(program, act, True) == ""
    assert assistants.allow(program, read, False) == ""
    assert not program.prefs[act] and not program.prefs[read]


def test_what_an_assistant_changed_is_given_back_to_the_form(program):
    """The real form, not only the names the shared part knows it by."""
    program.form.put("latency", "70")
    program.form.put("target", "game.exe")
    mine = assistant_link._form_state(program.app)
    program.app._settings_to_widgets({"latency": 300.0, "loss": 5.0})
    assert program.form.values["latency"] == 300 and program.form.values["target"] == ""
    program.form.put("jitter", "12x")
    assistant_link._restore(program.app, mine)
    values = program.form.values
    assert (values["latency"], values["loss"], values["target"]) == (70, 0, "game.exe")
    assert not program.form.faults and program.app.asked == {}
    program.form.put("latency", "80")
    assert program.app.vars["latency"].get() == 80, "a later change of the person would be read as the old one"


# -- shortcuts --------------------------------------------------------------------------------------------- #
def test_keys_that_are_taken_are_refused(program):
    save = hotkeys.pref_key("save")
    for taken in ("Ctrl+F", "Ctrl+1", program.prefs[hotkeys.pref_key("load")]):
        with pytest.raises(hotkeys.ChordError):
            keys.check(program, save, hotkeys.parse(taken))
    keys.check(program, save, hotkeys.parse("Ctrl+Shift+Y"))


def test_no_first_key_of_an_action_is_one_the_window_keeps():
    """Two owners of the same keys: Qt then calls neither."""
    own = {pref.default for pref in PREFS if pref.key in keys.HERE} - {""}
    assert len(own) > 5 and not own & set(keys._TAKEN)


def test_keys_a_person_gave_to_an_older_action_stay_with_it(program):
    """A new action brings first keys of its own, and somebody can have those for something else."""
    new = hotkeys.WINDOW_ACTIONS[-1].id
    came_with = program.prefs[hotkeys.pref_key(new)]
    assert came_with and keys.chord(program, new) == came_with
    program.prefs.put(hotkeys.pref_key("clear_log"), came_with)
    assert keys.chord(program, "clear_log") == came_with
    assert keys.chord(program, new) == "", "no tip and no help may name keys that do something else"


# -- the list of running programs --------------------------------------------------------------------------- #
class Machine:
    """A made-up computer: number of a process -> (its name, who started it)."""
    TREE = {4: ("System", 0), 10: ("explorer.exe", 1), 20: ("steam.exe", 10), 21: ("steamwebhelper.exe", 20),
            22: ("SteamWebHelper.exe", 21), 30: ("chrome.exe", 10), 31: ("chrome.exe", 30), 32: ("crash.exe", 31),
            33: ("notify.exe", 32), 40: ("conhost.exe", 20), 41: ("conhost.exe", 30), 50: ("orphan.exe", 999),
            **{100 + at: (f"app{at:02}.exe", 10) for at in range(programs.MOST_PARTS)}}

    def ancestors(self, pid):
        out, at = [], self.TREE[pid][1]
        while at in self.TREE:
            out.append((at, self.TREE[at][0]))
            at = self.TREE[at][1]
        return out


@pytest.fixture
def machine(monkeypatch):
    set_language("en")
    made = Machine()
    names = {pid: name for pid, (name, _by) in made.TREE.items()}
    monkeypatch.setattr(programs, "process_names", lambda: {0: "[System Process]", 60: "", **names})
    monkeypatch.setattr(programs, "process_table", lambda: {pid: (*one, None) for pid, one in made.TREE.items()})
    monkeypatch.setattr(programs, "PortTable", lambda: made)
    monkeypatch.setattr(programs, "program_path", lambda pid: "" if pid == 30 else f"C:/{pid}")
    return made


def test_a_part_of_another_program_says_whose_it_is(machine):
    names = programs.running()
    assert len(names) == len({name.lower() for name in names}) and not any(name.startswith("[") for name in names)
    known = programs.told(names)
    told = {name.lower(): one.words for name, one in known.items()}
    helper = next(name for name in names if name.lower() == "steamwebhelper.exe")
    assert told[helper.lower()] == T("win.pick.part_of", name="steam.exe")
    assert told["crash.exe"] == T("win.pick.part_of", name="chrome.exe")
    assert told["notify.exe"] == T("win.pick.part_of", name="crash.exe")
    assert told["steam.exe"] == T("win.pick.with_parts", n=2), "its helper and a console"
    assert told["chrome.exe"] == T("win.pick.with_parts", n=3)
    assert told["conhost.exe"] == "", "two programs started it, so it is a part of neither"
    assert told["app00.exe"] == "", "Explorer opens what a person asks for"
    assert told["orphan.exe"] == "" and told["system"] == ""
    assert known["chrome.exe"].path == "C:/31", "the first process that says its file"
    assert known["chrome.exe"].parts == T("win.pick.with_part", name="conhost.exe, crash.exe, notify.exe")
    assert not [name for name, one in known.items() if bool(one.parts) != ("programs it started" in one.words)], (
        "the names are there where the words only count them")


def test_a_bare_name_that_reaches_further_is_written_exactly():
    """``host.exe`` stands in ``svchost.exe`` as well. The list shows one tick, so the field must mean one program."""
    names = ["host.exe", "svchost.exe", "other.exe"]
    assert set(programs.named_in("HOST.exe", names)) == {"host.exe"}
    field = programs.choose_programs("HOST.exe,!x.exe", {"host.exe", "other.exe"}, names)
    target = matchers.parse_matcher(field, matchers.KIND_PROCESS)
    assert [name for name in names if target.matches(7, name)] == ["host.exe", "other.exe"] and "!x.exe" in field
    alone = programs.choose_programs(field, {"host.exe"}, ["host.exe"])
    assert matchers.exact_name("host.exe") in alone, "what is exact already stays as it is"


def test_a_long_list_of_programs_is_compared_only_where_it_must_be(monkeypatch):
    """Every name against every other one took a second for 4000 of them, on the thread of the window."""
    compared, really = [], programs.name_term

    def counted(name, others=(), spaces=True):
        compared.extend([name] if others else [])
        return really(name, others, spaces)
    monkeypatch.setattr(programs, "name_term", counted)
    names = [f"app{at:04}.exe" for at in range(4000)]
    assert programs.choose_programs(names[5], {names[5], names[7]}, names) == f"{names[5]},{names[7]}"
    assert len(compared) <= 2


def test_the_list_says_what_the_engine_does_with_a_family(machine):
    """What a row promises is what targeting does: a process is hit when one of those who started it is named."""
    names = programs.running()
    for name, (words, _path, _parts) in programs.told(names).items():
        target = matchers.parse_matcher(programs.choose_programs("", {name}, names), matchers.KIND_PROCESS)
        hit = {one.lower() for pid, (one, _by) in machine.TREE.items()
               if target.matches(pid, one) or any(target.matches(*up) for up in machine.ancestors(pid))}
        others = hit - {name.lower()}
        if len(others) == 1 and "started by" not in words:
            assert words.lower() == T("win.pick.with_part", name=others.pop()).lower()
        elif others and "started by" not in words:
            assert words == T("win.pick.with_parts", n=len(others)), name
        elif not others:
            assert "affects" not in words, name


def test_a_program_that_ended_between_two_looks_is_only_left_out(machine):
    assert "gone.exe" not in programs.told([*programs.running(), "gone.exe"])
    assert programs.told([]) == {}
