"""The one request for support (``window/core/support.py``): who gets it, when, and that it comes only once.

It is a promise to a person, so every way it could come twice, too early, at the start or in the middle of a
work is here.
"""
import json
import os
import webbrowser
from datetime import date

import pytest
import window_rig as rig
from hypothesis import given
from hypothesis import strategies as st

from beantester import paths
from beantester.gui import assistant_link, links
from beantester.i18n import T, language_codes, set_language
from beantester.tool_registry import TOOL_BY_ID
from beantester.window.core import support
from beantester.window.core.pages import PAGES
from beantester.window.core.support import DAYS, MOMENT_MS, Support, Used, read
from beantester.window.core.toolbox.base import JobState, Said, ToolState

LONG_USED = {"days": DAYS + 5, "last": "2026-12-01"}


@pytest.fixture
def program(tmp_path):
    """What is done in it counts, although its traffic is made up."""
    set_language("en")
    with rig.running(tmp_path) as made:
        made.support.counts = True
        yield made


def session(program, how="stop"):
    """One session, from Start to its end."""
    program.session.start()
    program.session.wait()
    assert program.session.running
    if how == "stop":
        program.session.stop()
        program.session.wait()
    else:                               # its time ran out, or a part of the engine broke
        program.session.engine.stop()
        rig.until(lambda: program.session.state == "stopped", program.session.look)


def moment(program):
    """What waits for the moment after Stop is done now."""
    waiting, program.desk.waiting = program.desk.waiting, []
    for call in waiting:
        call()
    return program.desk.offers


class Work(ToolState):
    """A tool whose work a test begins and ends."""
    on = False

    @property
    def working(self):
        return self.on

    def begin(self):
        self.on = True

    def stop(self):
        self.on = False


def tool(program, how="stop", broken=None):
    """The work of a tool, from its button to its end."""
    made = program.tools.states["ping"] = Work(program, TOOL_BY_ID["ping"])
    made.go()
    assert program.tools.working == {"ping"}
    if how == "stop":
        made.halt()
    else:                               # it found all there was, or it failed
        made.on, made.broken = False, broken
        made.tell()
    assert not program.tools.working


def write(program, **held):
    with open(program.support.usage, "w", encoding="utf-8") as file:
        json.dump(held, file)


def counted(program):
    return read(program.support.usage)


# -- who gets it ------------------------------------------------------------------------------------------------------ #
def test_a_person_who_used_it_a_lot_is_asked_once_and_never_again(program):
    write(program, **LONG_USED)
    session(program)
    assert program.desk.offers == [], "in the moment of Stop the window is still busy"
    (title, words, link, after), = moment(program)
    assert title == T("win.support.title") and str(DAYS + 6) in words and T("buttons.donate") in after
    assert link[0] == T("buttons.donate")
    assert os.path.exists(program.support.marker) and not os.path.exists(program.support.usage)
    for _ in range(3):
        session(program)
        assert len(moment(program)) == 1
    assert not os.path.exists(program.support.usage), "after the question nothing is counted"


@pytest.mark.parametrize("days, asked", [(0, False), (12, False), (13, True), (500, True)])
def test_the_fourteenth_day_is_the_first_that_asks(program, days, asked):
    """The number is a decision of the owner of the program, so it stands here once more."""
    write(program, days=days, last="2026-12-01")
    session(program)
    assert bool(moment(program)) == asked
    assert asked or counted(program).days == days + 1


def test_the_first_session_begins_the_count(program):
    assert not os.path.exists(program.support.usage)
    session(program)
    assert counted(program) == Used(1, date.today().isoformat())
    session(program)
    tool(program)
    assert counted(program).days == 1, "the same day is one day"
    with open(program.support.usage, encoding="utf-8") as file:
        assert set(json.load(file)) == {"days", "last"}, "nothing about what was tested"


def test_the_work_of_a_tool_is_use_too(program):
    """Some never need a session: they come for the ping and the port scan."""
    write(program, days=DAYS - 1, last="2026-12-01")
    tool(program, how="by itself")
    assert counted(program).days == DAYS and moment(program) == [], "a person reads what was found now"
    tool(program)
    assert len(moment(program)) == 1


def test_a_tool_that_did_nothing_does_not_count(program):
    write(program, **LONG_USED)
    before = counted(program)
    tool(program, how="failed", broken=Said("", {"text": "no such name"}))
    assert counted(program) == before and moment(program) == []
    job = JobState(program, TOOL_BY_ID["nat"])
    assert job.achieved
    job.left = True                             # planned, and a person did not want it after all
    assert not job.achieved


def test_a_saved_file_is_something_done(program):
    write(program, **LONG_USED)
    program.app.exported("no space")
    program.settle()
    assert moment(program) == [] and counted(program).days == LONG_USED["days"]
    program.app.exported("")
    assert moment(program) == [], "the thread that wrote it asks nothing by itself"
    program.settle()
    assert len(moment(program)) == 1


def test_sessions_that_are_not_a_persons_are_not_counted(program, monkeypatch):
    write(program, **LONG_USED)
    before = counted(program)
    program.support.counts = False
    session(program)
    tool(program)
    program.support.counts = True
    monkeypatch.setattr(assistant_link, "test_running", lambda _app: True)
    session(program)
    assert counted(program) == before and moment(program) == []


def test_a_stand_in_for_the_driver_does_not_count(tmp_path):
    with rig.running(tmp_path) as made:
        assert not made.support.counts, "every test and picture of this window would count otherwise"
    assert not Support(made, counts=False).counts


# -- when ------------------------------------------------------------------------------------------------------------------- #
def test_the_start_of_the_program_never_asks(program):
    """Whatever the count says: the window opens, a person looks around in it, changes things and starts."""
    write(program, **LONG_USED)
    program.open()
    for page in PAGES:
        program.go(page)
        program.tick()
        program.settle()
    program.choose_network("presets.lte")
    program.session.start()
    program.session.wait()
    program.tick()
    assert program.desk.waiting == [] and program.desk.offers == [] and not program.support.settled
    program.session.stop()
    program.session.wait()
    assert len(moment(program)) == 1, "the same count asks after Stop"


def test_a_session_that_ends_by_itself_asks_nothing(program):
    """The person is somewhere else. It is counted, and the next Stop asks."""
    write(program, **LONG_USED)
    session(program, how="time")
    assert moment(program) == [] and counted(program).days == DAYS + 6
    session(program)
    assert len(moment(program)) == 1


def test_a_person_who_is_busy_is_asked_after_another_session(program, monkeypatch):
    write(program, **LONG_USED)
    program.desk.here = False                   # Stop by a shortcut, from inside a game
    session(program)
    assert moment(program) == [] and not program.support.settled
    program.desk.here = True
    with monkeypatch.context() as patch:
        patch.setattr(type(program.tools), "working", frozenset({"ping"}))
        session(program)
        assert moment(program) == [] and not program.support.settled
    session(program)
    program.session.start()                     # and again, before the question came
    assert moment(program) == [] and not program.support.settled
    program.session.wait()
    program.session.stop()
    program.session.wait()
    assert len(moment(program)) == 1


def test_a_window_closed_during_a_session_counts_it(program):
    program.session.start()
    program.session.wait()
    program.closing()
    assert counted(program).days == 1 and program.desk.waiting == []


def test_a_window_closed_during_the_work_of_a_tool_counts_it(program):
    program.tools.states["ping"] = made = Work(program, TOOL_BY_ID["ping"])
    made.go()
    program.closing()
    assert counted(program).days == 1 and program.desk.waiting == []


def test_it_waits_a_moment_after_stop(program, monkeypatch):
    waited = []
    write(program, **LONG_USED)
    monkeypatch.setattr(program.desk, "later", lambda ms, call: waited.append(ms))
    session(program)
    assert MOMENT_MS in waited and MOMENT_MS > 0


# -- once is once ---------------------------------------------------------------------------------------------------------- #
def test_two_open_windows_ask_once(program):
    other = Support(program, counts=True)
    assert support.create_once(other.marker, "x")
    write(program, **LONG_USED)
    program.support._ask(20)                    # it was on its way when the other window asked
    assert program.desk.offers == []


def test_a_disk_that_cannot_be_written_means_no_question(program, monkeypatch):
    write(program, **LONG_USED)

    def full(*_args):
        raise OSError("no space")
    monkeypatch.setattr(support, "create_once", full)
    session(program)
    assert moment(program) == [] and program.session.state == "stopped"
    used = support.read(program.support.usage)
    assert used.enough and used.days >= LONG_USED["days"], "the question only comes later: nothing is counted from the start"


def test_a_count_that_cannot_be_deleted_does_not_take_the_question_away(program, monkeypatch):
    """A virus scanner holds a file it has just seen written. The marker is there by then: it is now or never."""
    write(program, **LONG_USED)

    def held(_path):
        raise PermissionError("in use")
    monkeypatch.setattr(support.os, "remove", held)
    session(program)
    assert len(moment(program)) == 1
    session(program)
    assert len(moment(program)) == 1, "once, with the count still there"


@pytest.mark.parametrize("answer", [True, False])
def test_whoever_opened_the_page_by_themselves_is_not_asked(program, monkeypatch, answer):
    monkeypatch.setattr(webbrowser, "open_new_tab", lambda _url: answer)
    monkeypatch.setattr(links, "running_as_root", lambda: False)
    write(program, **LONG_USED)
    program.follow(links.GITHUB)
    assert not program.support.settled
    assert (program.follow(links.DONATE) == "") == answer
    assert program.support.settled and not os.path.exists(program.support.usage)
    session(program)
    assert moment(program) == []


def test_the_button_of_the_question_opens_the_page(program, monkeypatch):
    opened = []
    monkeypatch.setattr(webbrowser, "open_new_tab", lambda url: opened.append(url) or True)
    monkeypatch.setattr(links, "running_as_root", lambda: False)
    write(program, **LONG_USED)
    session(program)
    (_title, _words, link, _after), = moment(program)
    assert opened == [], "a browser opens after a press only"
    assert link[2]() == "" and opened == [links.DONATE.url]


def test_a_reset_of_the_window_does_not_ask_again(program):
    support.create_once(program.support.marker, "x")
    program.forget_layout()
    assert program.support.settled


# -- the file ----------------------------------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("data", [
    b"", b"{", b"[]", b"null", b"42", b"[" * 100_000, b"\xff\xfe\x00", b'{"days": 99}',
    b'{"days": "99", "last": "2026-12-01"}', b'{"days": true, "last": "2026-12-01"}',
    b'{"days": 99.5, "last": "2026-12-01"}', b'{"days": -3, "last": "2026-12-01"}',
    b'{"days": NaN, "last": "2026-12-01"}', b'{"days": 1e999, "last": "2026-12-01"}',
    b'{"days": 99, "last": 5}', b'{"days": 99, "last": "yesterday"}', b'{"days": 99, "last": null}',
    b'{"days": 1' + b"0" * 400 + b', "last": "2026-12-01"}', b" " * (1 << 25)])
def test_a_damaged_count_begins_from_nothing(program, data):
    """Never an error, and never a question too early."""
    with open(program.support.usage, "wb") as file:
        file.write(data)
    assert read(program.support.usage) == Used()
    session(program)
    assert moment(program) == [] and counted(program).days == 1 and program.session.state == "stopped"


def test_a_folder_in_the_place_of_the_count_stops_nothing(program):
    os.mkdir(program.support.usage)
    session(program)
    assert moment(program) == [] and program.session.state == "stopped"


JSON = st.recursive(st.none() | st.booleans() | st.integers() | st.floats() | st.text(max_size=12),
                    lambda inner: st.lists(inner, max_size=3) | st.dictionaries(st.text(max_size=8), inner, max_size=4))


@given(held=st.fixed_dictionaries({}, optional={"days": JSON, "last": JSON | st.dates().map(str)}) | JSON)
def test_no_content_of_the_file_breaks_the_count(tmp_path_factory, held):
    path = str(tmp_path_factory.mktemp("usage") / "usage.json")
    with open(path, "w", encoding="utf-8") as file:
        json.dump(held, file)
    used = read(path).after("2026-12-29")
    assert used.last == "2026-12-29" and 0 <= used.days <= support.MOST_DAYS + 1


@given(st.lists(st.dates(), max_size=30))
def test_a_clock_that_moves_never_counts_more_days_than_there_were(days):
    used = Used()
    for day in days:
        before, used = used, used.after(day.isoformat())
        assert used.days - before.days in (0, 1)
        assert used.after(day.isoformat()) == used, "the same day twice"
    assert used.days <= len(days)


def test_one_program_only_creates_the_marker(tmp_path):
    path = str(tmp_path / "asked.txt")
    assert paths.create_once(path, "first") and not paths.create_once(path, "second")
    with open(path, encoding="utf-8") as file:
        assert file.read() == "first"
    with pytest.raises(OSError):
        paths.create_once(str(tmp_path / "no" / "asked.txt"), "x")


# -- its words ------------------------------------------------------------------------------------------------------------------- #
def test_the_words_name_the_button_and_the_days_in_every_language():
    for code in language_codes():
        set_language(code)
        words, after = T("win.support.text", days=21), T("win.support.after", donate=T("buttons.donate"))
        assert "21" in words and T("buttons.donate") in after and "{" not in words + after, code
    set_language("en")
