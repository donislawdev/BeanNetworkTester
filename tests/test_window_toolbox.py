"""The tools of the new window behind it, without a screen: the list of them, the work off the window's
thread, and what each one asks, does and says. Nothing here reaches a network (``closed_world.py``).

What they look like is held by ``test_window_toolbox_drawn.py``; what they compute by ``test_nettools_*.py``.
"""
import glob
import os
import threading

import pytest
import tool_answers
import window_rig as rig
from closed_world import ClosedWorld
from fakes import ROOT
from hypothesis import given
from hypothesis import strategies as st

import fuzzing
from beantester import capabilities, capture_backend, tool_registry
from beantester.gui import field_actions
from beantester.gui.tool_job import ToolJob
from beantester.i18n import T, language_codes, set_language, translate
from beantester.icmp import Echo
from beantester.nettools import (
    Refused,
    adapters,
    compare,
    devicebook,
    devices,
    diagnostics,
    loadlag,
    ping,
    portcheck,
    portscan,
    sockets,
    tcphealth,
    trouble,
)
from beantester.tcprow import Connection, Target
from beantester.tool_registry import GROUPS, TOOL_BY_ID, TOOLS
from beantester.window.core.pages import PAGES, place_of, tool_of, tool_page
from beantester.window.core.toolbox import Toolbox
from beantester.window.core.toolbox import nat as nat_state
from beantester.window.core.toolbox import portscan as portscan_state
from beantester.window.core.toolbox.base import PLAN, RUN, JobState, Said, Stream, clock, seen_by_session

HOLD_S = 120                    # a stand-in that holds a worker waits longer than any test
EVERY_ANSWER = [(tool, name) for tool, (_make, names) in tool_answers.ANSWERS.items() for name in names]


@pytest.fixture
def world(monkeypatch):
    return ClosedWorld(monkeypatch)


@pytest.fixture
def program(tmp_path, world):
    """The program behind a window, on a system that has everything the tools need."""
    set_language("en")
    with rig.running(tmp_path) as made:
        yield made
        made.tools.closing()
    assert world.found == []


def work(program, done, seconds=30):
    """Lets the program live until ``done()``: what the workers left is taken in, as a window does it."""
    def turn():
        program.settle()
        program.desk.turn()
    rig.until(done, turn, seconds)


def finish(program, state):
    work(program, lambda: not state.working)


# -- the list of them ------------------------------------------------------------------------------------------- #
def files_of(layer):
    found = glob.glob(os.path.join(ROOT, "beantester", "window", layer, "toolbox", "*.py"))
    return {os.path.basename(path)[:-3] for path in found} - {"__init__", "base", "details"}


def test_the_list_and_the_files_say_the_same():
    """A tool without its file opens as "not available", and a file nobody lists is a tool nobody can open."""
    assert files_of("core") == set(TOOL_BY_ID) and len(TOOL_BY_ID) == len(TOOLS)
    assert {tool.group for tool in TOOLS} == {group.id for group in GROUPS}
    assert all(not tool.needs or tool.needs in capabilities.CAPABILITIES for tool in TOOLS)


def test_a_page_of_its_own_belongs_to_a_tool(program):
    named = {program.tools.state(tool.id).VIEW for tool in TOOLS} - {""}
    assert files_of("pages") == named


def test_every_tool_has_answers_to_look_at():
    assert set(tool_answers.ANSWERS) == set(TOOL_BY_ID)


def names_of(state):
    """Every text a tool names in its lists: a wrong one would stand on the screen as its key."""
    out = [state.tool.title, state.tool.about, *state.help()]
    out += [state.GO, state.STOP, state.COPY, state.COPY_TIP, state.SAVE_TIP]
    if state.tool.sends:
        out.append(state.tool.sending)
    for ask in state.ASKS:
        out += [ask.title, ask.tip, ask.hint, ask.unit, *(key for title, tip, _answer in ask.ready for key in (title, tip))]
    for move in state.MOVES:
        out += [move.title, move.tip]
    for table in state.tables:
        out += [table.title, table.empty_title, table.empty_text]
        out += [key for column in table.columns for key in (column.title, column.tip, *column.says) if isinstance(key, str)]
    return {key for key in out if key}


def lost_texts(state):
    return sorted(key for key in names_of(state) for code in language_codes() if translate(key, code) == key)


def test_every_text_a_tool_names_is_there_in_every_language(program):
    states = [program.tools.state(tool.id) for tool in TOOLS]
    assert {state.tool.id: lost for state in states if (lost := lost_texts(state))} == {}
    assert sum(len(names_of(state)) for state in states) > 200
    states[0].GO = "tools.no.such"
    assert lost_texts(states[0]), "a text that is not there would look right"


def test_the_pages_of_the_tools_stand_under_one_place():
    for tool in TOOLS:
        page = tool_page(tool.id)
        assert tool_of(page) is tool and place_of(page) == "tools" and PAGES[page].title == tool.title
    assert tool_of("live") is None and tool_of("tools") is None


# -- the list, for a person ------------------------------------------------------------------------------------------ #
def test_favourites_stand_in_the_order_of_the_list_and_are_kept(tmp_path):
    with rig.running(tmp_path) as program:
        for name in ("compare", "ping", "no such tool"):
            program.tools.shelf.star(name, True)
        assert [tool.id for tool in program.tools.favourites()] == ["ping", "compare"]
        program.tools.shelf.fold("home", True)
    with rig.running(tmp_path) as program:
        assert [tool.id for tool in program.tools.favourites()] == ["ping", "compare"]
        assert program.tools.shelf.is_folded("home") and not program.open_cards.has("home")
        program.tools.shelf.star("ping", False)
        assert [tool.id for tool in program.tools.favourites()] == ["compare"]


def test_a_tool_is_found_by_its_name_first_and_by_what_it_does(program):
    def found(words):
        return [tool.id for tool in program.tools.found(words)]
    assert found("PORT")[0] in ("portscan", "portcheck") and set(found("port")) >= {"portscan", "portcheck", "sockets"}
    assert found("port sca") == ["portscan"] and found("no such thing") == []
    set_language("pl")
    assert "devices" in found("urządzenia") and "devices" in found("devices"), "the English name works everywhere"


@fuzzing.inputs(150)
@given(st.text(max_size=30))
def test_no_words_break_the_search(words):
    found = Toolbox.found(None, words)
    assert set(found) <= set(TOOLS)
    if not words.split():
        assert found == TOOLS, "nothing typed finds everything"


def test_what_the_system_lacks_is_said_in_words(program, monkeypatch):
    monkeypatch.setattr(capabilities.CAPABILITIES["devices"].module, "supported", lambda: False)
    assert program.tools.missing("devices") == T(capabilities.why_not("devices"))
    assert program.tools.missing("exprtest") is None


def test_every_tool_can_be_tried_on_any_computer(program):
    """In these tests, that is. A person of the Linux runner may send no ping, and four tools were missing there."""
    assert {tool.id: program.tools.missing(tool.id) for tool in TOOLS if tool.needs != "tcp_health"} == {
        tool.id: None for tool in TOOLS if tool.needs != "tcp_health"}


# -- nothing goes out before its button ------------------------------------------------------------------------------- #
def test_nothing_is_sent_by_looking_at_a_tool(program, world):
    for tool in TOOLS:
        program.go(tool_page(tool.id))
        state = program.tools.state(tool.id)
        for _ in range(3):
            state.seen()
            program.tools.tick()
            work(program, lambda state=state: not (hasattr(state, "job") and state.job.busy()))
        assert not (tool.sends and state.working), tool.id
    assert world.found == [] and world.pressed == set()


def test_a_tool_that_sends_because_another_one_was_started_is_found(program, world):
    """The canary of the test above, and of every test that presses a button: what one tool may do says nothing
    about the others."""
    ping_state = program.tools.state("ping")
    ping_state.asked["address"] = "192.0.2.1"
    ping_state.go()
    work(program, lambda: ping_state.run is not None and ping_state.run.results)
    ping_state.stop()
    assert world.pressed == {"ping"} and world.found == []
    places = compare.parse("192.0.2.2, 192.0.2.3")
    sneaks = threading.Thread(target=lambda: compare.compare(places, compare.ROUNDS[0], compare.Progress()), name="tool-compare")
    sneaks.start()
    sneaks.join(HOLD_S)
    assert world.found and "compare" in world.found[0]
    world.found.clear()


def test_a_session_is_mentioned_where_it_matters(program):
    state = program.tools.state("compare")
    assert state.notes() == []
    program.session.start()
    program.session.wait()
    assert state.notes() == [("info", T("tools.common.session_on"))]
    assert program.tools.state("sockets").notes() == [], "a list of sockets is not touched by a session"


# -- work that ends by itself (JobState), on a tool made for the test ------------------------------------------------------ #
class Slow(JobState):
    """It works until the test lets it go, and gives what the test wants."""
    GO, BLAMES = "tools.portscan.scan", "address"
    asks_first = False

    def __init__(self, program):
        super().__init__(program, TOOL_BY_ID["portscan"])
        self.gate, self.gives, self.calls, self.told = threading.Event(), "results", 0, []
        self.asked["address"] = "192.0.2.1"
        self.kept = []

    def begin(self):
        if self.asks_first:
            self.plan(self._call)
        else:
            super().begin()

    def work(self):
        return self._call

    def _call(self, progress):
        self.calls += 1
        self.seen_progress = progress
        assert self.gate.wait(HOLD_S)
        if isinstance(self.gives, BaseException):
            raise self.gives
        return self.gives

    def planned(self, found):
        self.told.append(("planned", found))
        self.gate.clear()
        self.start(self._call)

    def landed(self, result):
        self.kept.append(result)


@pytest.fixture
def slow(program):
    made = Slow(program)
    program.tools.states["portscan"] = made
    yield made
    made.gate.set()


def let_go(program, slow, gives="results"):
    slow.gives = gives
    slow.gate.set()
    finish(program, slow)
    slow.gate.clear()


def test_one_run_from_the_button_to_its_results(program, slow):
    assert not slow.done and slow.verdict() is None and slow.status() == ""
    slow.go()
    assert slow.working and program.tools.working == {"portscan"} and program.tools.beats
    assert slow.status() == T("tools.portscan.planning") or slow.status() == T("tools.common.working")
    slow.go()                                           # a second press of a slow hand
    assert not slow.fill(address="192.0.2.9") and slow.asked["address"] == "192.0.2.1", "it works on that address"
    let_go(program, slow)
    assert slow.calls == 1 and slow.result == "results" == slow.kept[0] and slow.done
    assert program.tools.working == frozenset() and not program.tools.beats
    assert slow.fill(address="192.0.2.9")


def test_the_last_results_stay_when_the_next_run_fails_and_say_that_they_are_old(program, slow):
    slow.go()
    let_go(program, slow)
    slow.go()
    let_go(program, slow, ValueError("something broke"))
    assert slow.result == "results" and slow.done and slow.kept == ["results"]
    role, words = slow.verdict()
    assert role == "bad" and "something broke" in words and slow.status() == T("win.tool.from_before")
    slow.go()
    assert slow.verdict() is None, "the fault of the last run is not one of this run"
    let_go(program, slow, "newer")
    assert slow.result == "newer" and slow.status() != T("win.tool.from_before")


def test_a_refusal_of_the_worker_stands_beside_the_question_it_is_about(program, slow):
    slow.go()
    let_go(program, slow, Refused("tools.ping.refused.not_found", name="nobody"))
    assert slow.faults == {"address": T("tools.ping.refused.not_found", name="nobody")} and slow.broken is None
    slow.answer("address", "192.0.2.2")
    assert slow.faults == {}, "with the first letter it is out of date"
    slow.BLAMES = ""
    slow.go()
    let_go(program, slow, Refused("tools.ping.refused.not_found", name="nobody"))
    assert slow.faults == {} and T("tools.ping.refused.not_found", name="nobody") in slow.verdict()[1]


def test_stop_ends_it_and_keeps_what_was_there_before(program, slow):
    slow.go()
    let_go(program, slow)
    slow.go()
    slow.halt()
    assert slow.stopping and slow.seen_progress.stopped and slow.status() == T("tools.common.stopping")
    let_go(program, slow, None)                         # stopped before it found anything
    assert slow.result == "results" and slow.kept == ["results", "results"] and not slow.stopping


def test_what_has_to_be_known_first_is_asked_first(program, slow):
    slow.asks_first, slow.gives = True, "a plan"
    slow.go()
    slow.gate.set()
    work(program, lambda: slow.told)
    assert slow.told == [("planned", "a plan")]
    let_go(program, slow)
    assert slow.calls == 2 and slow.result == "results"
    slow.go()
    slow.halt()                                         # in the middle of the plan: nothing is started after it
    let_go(program, slow, "a plan")
    assert slow.calls == 3 and slow.told == [("planned", "a plan")] and slow.status() == T("win.tool.not_started")
    slow.go()
    let_go(program, slow, None)                         # a plan that came to nothing
    assert slow.status() == T("win.tool.not_started")


def test_the_end_of_the_program_stops_every_tool(program, slow):
    slow.go()
    progress = slow.progress            # the worker may not have begun yet
    program.closing()
    assert progress.stopped


def test_a_tool_that_breaks_breaks_alone(program, slow, monkeypatch):
    other, heard = program.tools.state("ping"), []

    def broken():
        raise RuntimeError("this one is ill")
    for name in ("settle", "beat", "stop"):
        monkeypatch.setattr(slow, name, broken)
        monkeypatch.setattr(other, name, lambda name=name: heard.append(name))
    for one in (slow, other):
        monkeypatch.setattr(type(one), "beats", True)
    monkeypatch.setattr(program.warnings, "look", lambda: heard.append("the session"))
    program.settle()
    program.tick()
    program.desk.turn()
    program.tools.closing()
    assert heard == ["settle", "beat", "the session", "stop"], "the tool after it, and what is no tool at all"
    assert program.desk.faults and all("this one is ill" in words for _title, words in program.desk.faults)


def test_what_the_session_did_is_said_only_from_what_it_saw(program):
    flows = {}

    class Engine:
        @staticmethod
        def flow_packets(flow):
            return flows[flow]
    program.session.start()
    program.session.wait()
    program.session.engine, real = Engine, program.session.engine
    try:
        assert seen_by_session(program, "portscan", ()) == ""
        for seen, word in ((None, "not_captured"), ((3, 0), "outside"), ((3, 1), "impaired")):
            flows["a"] = seen
            assert seen_by_session(program, "portscan", ["a"]) == f"tools.portscan.session.{word}"
        flows.pop("a")
        assert seen_by_session(program, "portscan", ["a"]) == "", "a fault of the log is not an answer"
    finally:
        program.session.engine = real
    program.session.stop()
    program.session.wait()
    assert seen_by_session(program, "portscan", ["a"]) == ""


# -- work that goes on until Stop (Stream) -------------------------------------------------------------------------------- #
class Heard:
    def __init__(self):
        self.woken, self.found, self.ended = threading.Semaphore(0), [], []
        self.stream = Stream("test", self.woken.release)

    def take(self):
        return self.stream.take(self.found.append, self.ended.append)

    def until(self, done):
        rig.until(done, self.take)


def test_a_stream_tells_what_it_finds_and_how_it_ended():
    one = Heard()
    one.stream.start(lambda tell, _halt: [tell(at) for at in range(3)])
    one.until(lambda: one.ended)
    assert one.found == [0, 1, 2] and one.ended == [None] and not one.stream.running
    fault = RuntimeError("planted")

    def broken(_tell, _halt):
        raise fault
    one.stream.start(broken)
    one.until(lambda: len(one.ended) == 2)
    assert one.ended[1] is fault and not one.take()


def test_a_new_stream_hears_nothing_of_the_one_before():
    one, gate = Heard(), threading.Event()

    def late(tell, _halt):
        assert gate.wait(HOLD_S)
        tell("late")
    one.stream.start(late)
    one.stream.start(lambda tell, _halt: tell("new"))
    gate.set()
    for _word in range(4):              # each says one thing and that it ended: only now all of it waits here
        assert one.woken.acquire(timeout=HOLD_S)
    one.take()
    assert one.found == ["new"] and one.ended == [None]



def no_more(_thread):
    """A computer that is out of threads."""
    raise RuntimeError("can't start new thread")


def test_work_that_cannot_begin_is_said_like_any_other_failure(program, slow, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(threading.Thread, "start", no_more)
        slow.go()
    assert slow.working, "until the window takes it in"
    work(program, lambda: not slow.job.busy())
    role, words = slow.verdict()
    assert role == "bad" and "can't start new thread" in words and not slow.working and slow.calls == 0
    slow.go()
    let_go(program, slow)
    assert slow.result == "results" and slow.broken is None, "and the next press works"


def test_a_connection_to_watch_is_not_lost_without_a_word(program, monkeypatch):
    """The list has given the request to the worker by then: asked for again, it would do nothing for ever."""
    state = program.tools.state("tcphealth")
    connection = Connection("192.0.2.10", 50000, "192.0.2.20", 443)
    with monkeypatch.context() as patch:
        patch.setattr(threading.Thread, "start", no_more)
        state.ask(tcphealth.Request("browser.exe", 7, connection))
    work(program, lambda: not state.job.busy())
    assert not state.list.sent and not state.list.pending
    assert any("192.0.2.20:443" in words for _at, words in program.log.lines)


def test_the_answer_to_the_last_question_before_stop_still_counts():
    one, gate = Heard(), threading.Event()

    def waits(tell, _halt):
        assert gate.wait(HOLD_S)
        tell("the last one")
    one.stream.start(waits)
    one.stream.stop()
    assert not one.stream.running, "a person who pressed Stop does not wait for a slow computer"
    gate.set()
    one.until(lambda: one.ended)
    assert one.found == ["the last one"]


def test_work_that_could_not_start_does_not_go_on(monkeypatch):
    one = Heard()
    monkeypatch.setattr(threading.Thread, "start", no_more)
    one.stream.start(lambda _tell, _halt: None)
    assert one.take() and not one.stream.running and [type(fault) for fault in one.ended] == [RuntimeError]
    job, came = ToolJob("tool-test"), []
    job.run("first", lambda: 1)
    first = job.collect()
    assert "can't start new thread" in first.error and not job.busy(), "a tool that says it works, and nobody does"
    monkeypatch.undo()
    job.run("second", lambda: 2)
    rig.until(lambda: came, lambda: came.extend(filter(None, [job.collect()])))
    assert (came[0].kind, came[0].value) == ("second", 2)


# -- what the reviews found ------------------------------------------------------------------------------------------- #
def test_why_it_failed_is_said_in_the_language_of_the_window(program):
    state = program.tools.state("adapters")
    state.job.run(RUN, lambda: (_ for _ in ()).throw(adapters.Unreadable("tools.adapters.error_changing", "planted")))
    work(program, lambda: state.broken)
    english = state.verdict()[1]
    state.wrong = {}
    portscan_tool = program.tools.state("portscan")
    portscan_tool.asked.update({portscan.TCP: False, portscan.UDP: False})
    portscan_tool.go()
    asks = portscan_tool.verdict()[1]
    set_language("de")
    assert state.verdict()[1] == T("tools.common.failed", error=T("tools.adapters.error_changing")) != english
    assert portscan_tool.verdict()[1] != asks and T("tools.portscan.tcp") in portscan_tool.verdict()[1]


@pytest.mark.parametrize("tool, scenario, change", [
    ("compare", "best", lambda result, stopped: result._replace(stopped=stopped)),
    ("devices", "home", lambda found, stopped: found._replace(scan=found.scan._replace(stopped=stopped)))])
def test_stop_pressed_after_the_last_answer_stopped_nothing(program, tool, scenario, change):
    state = put(program, tool, scenario)
    progress = state.job.progress[RUN] = state.new_progress()
    progress.stop()
    for stopped in (False, True):
        state.job.value[RUN] = change(state.result, stopped)
        assert (T("tools.common.status_stopped", time=clock(tool_answers.NOW)) in state.status()) is stopped


def test_a_problem_of_the_memory_is_over_when_the_next_change_is_saved(program, monkeypatch):
    state = put(program, "devices", "home")
    entry = next(one for one in state.rows("devices") if one.device.mac)
    answers = iter(["the disk is full", "", "the disk is full", ""])
    monkeypatch.setattr(devicebook, "rename", lambda *_a: next(answers))
    monkeypatch.setattr(devicebook, "forget", lambda *_a: next(answers))
    monkeypatch.setattr(program.desk, "name", lambda *_a: "Printer", raising=False)
    monkeypatch.setattr(program.desk, "sure", lambda *_a: True, raising=False)
    for ask in (lambda: state._name(entry), lambda: state.move("forget")):
        seen = []
        for _ in range(2):
            ask()
            work(program, lambda: not state.job.busy())
            seen.append(any("the disk is full" in words for _kind, words in state.notes()))
        assert seen == [True, False]


@pytest.mark.parametrize("ports, about", [("0", "ports"), ("!1-65535", "ports")])
def test_ports_that_leave_nothing_to_scan_are_said_beside_the_ports(program, ports, about):
    state = program.tools.state("portscan")
    state.asked.update(address="192.0.2.1", ports=ports)
    state.go()
    work(program, lambda: not state.working)
    assert set(state.faults) == {about}


def test_the_note_about_the_mark_is_about_the_rows_that_are_shown(program):
    state = put(program, "sockets", "changed")
    note = T("tools.sockets.note_mark", time=clock(state.latest.snapshot.carry.mark.at))
    assert state.latest.show == sockets.SINCE_MARK and note in state.says()
    state.asked["show"] = sockets.ALL           # chosen, and not worked out yet
    assert note in state.says()
    state.job.value["read"] = state.latest._replace(show=sockets.ALL)
    state.asked["show"] = sockets.SINCE_MARK
    assert note not in state.says()


# -- what every tool says of every answer -------------------------------------------------------------------------------------- #
LOOKS = {("ping", "all"): "good", ("ping", "patchy"): "warn", ("ping", "none"): "bad", ("portscan", "open"): "good",
         ("portscan", "silent"): "info", ("trouble", "fine"): "good", ("trouble", "line"): "bad",
         ("trouble", "unsteady"): "warn", ("trouble", "off"): "bad", ("loadlag", "bad"): "bad", ("loadlag", "good"): "good",
         ("loadlag", "cut"): "bad", ("loadlag", "no_load"): "info", ("compare", "best"): "good", ("compare", "none"): "bad",
         ("portcheck", "free"): "good", ("portcheck", "held"): "bad", ("portcheck", "many"): "warn",
         ("adapters", "home"): "info", ("adapters", "off"): "warn", ("exprtest", "match"): "good",
         ("exprtest", "no_match"): "info", ("exprtest", "wrong"): "bad", ("diagnostics", "good"): "good",
         ("diagnostics", "bad"): "bad"}


def put(program, tool, scenario):
    state = program.tools.state(tool)
    tool_answers.put(state, scenario)
    return state


@pytest.mark.parametrize("tool, scenario", EVERY_ANSWER)
def test_every_answer_is_read_in_words(program, tool, scenario):
    state = put(program, tool, scenario)
    said = state.verdict()
    assert said is None or said[1] and said[0] in ("good", "info", "warn", "bad")
    assert (said and said[0]) == LOOKS.get((tool, scenario), said and said[0])
    words = [said[1] if said else "", state.status(), *state.says(), *state.details(),
             *(text for _kind, text in state.notes())]
    assert not [one for one in words if "tools." in one or "win." in one or "{" in one], words
    assert state.done or tool == "exprtest" or (tool, scenario) == ("sockets", "none")
    if state.done and state.COPY:
        assert len(state.report()) > 40
    for spec in state.tables:
        for row in state.rows(spec.id):
            cells = [column.text(row) for column in spec.columns]
            assert all(isinstance(cell, str) for cell in cells), (spec.id, cells)
            assert not [cell for cell in cells if cell.startswith(("tools.", "win."))], cells
            assert all(spec.ink(row) is not None for _ in (0,) if spec.ink)
            hash(spec.row_key(row))
        keys = [spec.row_key(row) for row in state.rows(spec.id)]
        assert len(keys) == len(set(keys)), "two rows of one key: the table would show one of them twice"


def test_what_is_true_of_every_answer_stands_with_the_details(program):
    """What was found is read at once. What the words mean and what was sent is there for who wants it, once."""
    explained = set()
    for tool, scenario in EVERY_ANSWER:
        state = put(program, tool, scenario)
        details = state.details()
        assert not set(details) & {state.status(), *state.says()}, (tool, scenario)
        assert (T(state.tool.sending) in details) == bool(state.tool.sends), tool
        explained |= {tool} if state.explains() else set()
    assert explained == {"portscan", "devices"}


def test_a_scan_says_first_what_a_person_can_act_on(program):
    known = [T(key) for key in portscan_state.KNOWN]
    state = put(program, "portscan", "open")
    said, explained = state.says(), state.explains()
    assert [one for one in known if one in said] == [] and [one for one in known if one in explained] != []
    assert T("tools.portscan.note_zero") in said, "a port that was asked for and left out"
    assert "192.0.2.10" in state.status() and len(state.status()) < 120, "one line"
    stopped = put(program, "portscan", "stopped")
    assert any("1024" in one or "1,024" in one for one in stopped.says()), "how far it came before Stop"


def test_a_conclusion_about_the_router_looks_like_what_it_means(program):
    """A blue sign beside "calls to this computer do not work" was read as good news."""
    looks = {}
    for scenario in ("open", "blocked"):
        looks[scenario] = put(program, "nat", scenario).verdict()[0]
    assert looks == {"open": "info", "blocked": "warn"}
    named = {key for key in nat_state.LOOKS if translate(key, "en") == key}
    assert named == set() and set(nat_state.LOOKS.values()) == {"good", "warn"}


def test_servers_with_a_score_say_which_way_it_counts(program):
    assert put(program, "compare", "best").says()[0] == T("win.compare.score")
    assert T("win.compare.score") not in put(program, "compare", "none").says()


def test_lacking_rights_are_said_with_what_to_do(program):
    state = put(program, "diagnostics", "bad")
    rights = next(line for line in state.checks() if line.look == "bad")
    assert rights.detail == T(capture_backend.current().rights_banner()) and "elevated" not in rights.detail


def test_sockets_that_could_not_be_read_are_said_above_the_rows(program):
    state = put(program, "sockets", "changed")
    kinds = [kind for kind, words in state.notes() if "TCP IPv6" in words]
    assert kinds == ["warn"] and not [one for one in state.says() if "IPv6" in one]


def test_a_device_without_a_name_says_so(program):
    state = put(program, "devices", "home")
    name = next(column for column in state.tables[0].columns if column.key == "name")
    said = {name.text(row): name.ink(row) for row in state.rows("devices") if not row.name}
    assert said == {T("win.tool.no_name"): "text_muted"}


def test_the_numbers_of_a_ping_stand_beside_those_before_the_session_changed(program):
    state = put(program, "ping", "patchy")
    said = {one.name: (one.value, one.was) for one in state.figures()}
    now, before = state.run.parts[-1].stats, state.run.parts[-2].stats
    assert said[T("win.ping.lost")] == tuple(
        T("win.ping.lost_of", lost=one.lost, sent=30, pct=f"{one.lost / 30 * 100:.1f}") for one in (now, before))
    assert said[T("win.ping.average")] == (f"{round(now.average())} ms", f"{round(before.average())} ms")
    assert T("tools.ping.part.none") in state.status() and T("tools.ping.part.start") in state.status()
    assert state.verdict()[1] == T("tools.ping.verdict.some", target=state.named(), sent=30, lost=now.lost), \
        "the sentence and the number under it are of the same pings"
    state.run.add(tool_answers.NOW + 60, state.run.results[-1].echo, (2, "STOP", ""), (3, "START", ""))
    assert state.figures()[0].value == "-", "the only ping of this part went before a change and came back after it"
    steady = put(program, "ping", "all").figures()
    assert len(steady) == 4 and not any(one.was for one in steady) and all(one.tip for one in steady)
    assert put(program, "ping", "none").figures()[1].value == "-", "no answer, so there is no average"


@pytest.mark.parametrize("tool, scenario", EVERY_ANSWER)
def test_every_column_sorts_and_nothing_is_lost(program, tool, scenario):
    state = put(program, tool, scenario)
    for spec in state.tables:
        if not spec.sorts:
            continue
        kept = {spec.row_key(row) for row in state.rows(spec.id)}
        for column in spec.columns:
            said = {}
            for descending in (False, True):
                state.order(spec.id, column.key, descending)
                work(program, lambda: not (hasattr(state, "job") and state.job.busy()))
                rows = state.rows(spec.id)
                assert {spec.row_key(row) for row in rows} == kept, column.key
                said[descending] = [words for words in (column.text(row) for row in rows) if words]
            if column.number and all(words.isdecimal() for words in said[False]):
                values = [int(words) for words in said[False]]
                assert values == sorted(values) and [int(words) for words in said[True]] == sorted(values, reverse=True)


def test_every_column_sorts_the_other_way_round_too(program):
    """Rows that are equal keep their order and the ones without a value stay last, so one answer says little:
    some answer has to come out turned."""
    turned, says_more = {}, {}
    for tool, scenario in EVERY_ANSWER:
        state = put(program, tool, scenario)
        for spec in state.tables:
            for column in spec.columns if spec.sorts else ():
                orders = []
                for descending in (False, True):
                    state.order(spec.id, column.key, descending)
                    work(program, lambda state=state: not (hasattr(state, "job") and state.job.busy()))
                    orders.append([spec.row_key(row) for row in state.rows(spec.id)])
                name = f"{tool}.{column.key}"
                turned[name] = turned.get(name, False) or orders[0] != orders[1]
                says_more[name] = says_more.get(name, False) or len(
                    {column.text(row) for row in state.rows(spec.id)} - {""}) > 1
    assert len(turned) > 30
    assert [name for name, done in turned.items() if says_more[name] and not done] == []


def test_the_menu_of_every_row_can_be_opened(program):
    offered = 0
    for tool, scenario in EVERY_ANSWER:
        state = put(program, tool, scenario)
        for spec in state.tables:
            for row in state.rows(spec.id):
                for line in state.actions(spec.id, row):
                    offered += line is not None
                    assert line is None or line[0] and (line[1] is None or callable(line[1])), (tool, line)
    assert offered > 100


# -- Ping ------------------------------------------------------------------------------------------------------------------------ #
class Echoes:
    """In the place of ``ping.start_and_send``: a reply for each of ``times``, None = no reply."""

    def __init__(self, patch, *times):
        self.times, self.sent, self.gate = list(times), [], threading.Event()
        self.gate.set()
        patch.setattr(ping, "start_and_send", self)

    def __call__(self, target, _wait_s, wanted, size, going):
        if not wanted():
            return target, None
        found = target._replace(address=target.address or "192.0.2.10")
        going(found)
        self.sent.append(size)
        assert self.gate.wait(HOLD_S)
        ms = self.times.pop(0) if self.times else 1
        return found, Echo(11010) if ms is None else Echo(0, ms, 57, found.address)


def test_a_ping_counts_to_its_number_and_ends(program, monkeypatch):
    echoes, state = Echoes(monkeypatch, 20, None, 24, 22), program.tools.state("ping")
    state.asked.update(address="example.com", every=0.2, count=4, size="100")
    monkeypatch.setattr(ping, "EVERY_S", (0.01,))
    state.asked["every"] = 0.01
    state.go()
    assert state.working and program.tools.beats
    finish(program, state)
    assert echoes.sent == [100] * 4 and state.run.sent == 4 and state.run.lost == 1
    assert state.verdict() == ("warn", T("tools.ping.verdict.some", target=state.named(), sent=4, lost=1))
    assert "192.0.2.10" in state.named() and "example.com" in state.named()
    assert [ms for _at, ms in state.line] == [20, None, 24, 22]
    assert [one.seq for one in state.rows("ping")] == [4, 3, 2, 1], "the newest on top"
    assert [one.value for one in state.figures()][:2] == [T("win.ping.lost_of", lost=1, sent=4, pct="25.0"), "22 ms"]
    assert state.status() == "", "the run is over, and the numbers say what came of it"


def test_stop_ends_a_ping_at_once_and_a_new_one_begins_from_nothing(program, monkeypatch):
    echoes, state = Echoes(monkeypatch), program.tools.state("ping")
    echoes.gate.clear()
    state.asked.update(address="192.0.2.10", count=0)
    state.go()
    work(program, lambda: echoes.sent)
    state.halt()
    assert not state.working
    state.asked.update(count=1)
    state.go()
    echoes.gate.set()
    finish(program, state)
    assert state.run.sent == 1, "the answer to the first run is not one of the second"


def test_a_ping_that_cannot_start_says_why_beside_the_field(program, monkeypatch):
    state = program.tools.state("ping")
    state.asked.update(address="", size="a lot")
    state.go()
    assert set(state.faults) == {"address", "size"} and not state.working and state.run is None

    def nobody(*_args, **_kwargs):
        raise Refused("tools.ping.refused.not_found", name="nobody.example")
    monkeypatch.setattr(ping, "start_and_send", nobody)
    state.asked.update(address="nobody.example", size="32")
    state.go()
    finish(program, state)
    assert set(state.faults) == {"address"} and state.verdict()[0] == "bad" and not state.done


def test_a_ping_says_what_the_session_does_to_it(program, monkeypatch):
    Echoes(monkeypatch, *[5] * 50)
    state = program.tools.state("ping")
    state.asked.update(address="192.0.2.10", count=0, every=0.01)
    program.session.start()
    program.session.wait()
    state.go()
    work(program, lambda: state.run.sent > 1)
    assert state.notes() == [("info", T("tools.ping.session.not_captured"))]
    state.halt()
    assert state.notes() == [("info", T("tools.common.session_on"))]


# -- Port scan, Port check ------------------------------------------------------------------------------------------------------------- #
def plan_of(ports):
    return portscan.Plan(ping.Target("192.0.2.1", "", "192.0.2.1"), tuple(ports), ("TCP",), portscan.FAR, False, False)


def test_a_scan_that_takes_long_is_asked_about_first(program, monkeypatch):
    scanned, state = [], program.tools.state("portscan")
    monkeypatch.setattr(portscan, "plan", lambda *_a, **_k: plan_of(range(1, 65536)))
    monkeypatch.setattr(portscan, "scan", lambda plan, _progress: scanned.append(plan) or
                        tool_answers.made_up("portscan", "open"))
    state.asked.update(address="192.0.2.1", ports="1-65535")
    program.desk.answer = False
    state.go()
    finish(program, state)
    assert program.desk.asked == [T("tools.portscan.long_title")] and scanned == []
    assert state.status() == T("win.tool.not_started")
    program.desk.answer = True
    state.go()
    work(program, lambda: state.done)
    assert len(scanned) == 1 and state.verdict()[0] == "good"
    monkeypatch.setattr(portscan, "plan", lambda *_a, **_k: plan_of((80,)))
    program.desk.asked.clear()
    state.go()
    work(program, lambda: len(scanned) == 2 and state.done)
    assert program.desk.asked == [], "a short one is not worth a question"


@pytest.mark.parametrize("tool, off, asks", [("portscan", ("TCP", "UDP"), "address"), ("portcheck", ("TCP", "UDP"), "ports")])
def test_at_least_one_protocol_has_to_be_ticked(program, tool, off, asks):
    state = program.tools.state(tool)
    state.asked.update({name: False for name in off}, **{asks: "80" if asks == "ports" else "192.0.2.1"})
    state.go()
    assert list(state.faults) == [off[0]] and not state.working
    state.asked[asks] = "not a port or an address!"
    state.go()
    assert set(state.faults) == {asks, off[0]}, "everything that is wrong, at once"


def test_a_check_that_the_system_writes_down_is_asked_about(program, monkeypatch):
    checked, state = [], program.tools.state("portcheck")
    monkeypatch.setattr(portcheck, "check", lambda *a, **_k: checked.append(a) or tool_answers.made_up("portcheck", "many"))
    monkeypatch.setattr(portcheck, "with_adapter_names", lambda result: result)
    state.asked["ports"] = "1-65535"
    for logged, title in (((262_140, True), "tools.portcheck.audit_title"),
                          ((262_140, False), "tools.portcheck.audit_title_unknown")):
        monkeypatch.setattr(portcheck, "audit_question", lambda *_a, logged=logged: logged)
        program.desk.answer = False
        program.desk.asked.clear()
        state.go()
        finish(program, state)
        assert program.desk.asked == [T(title)] and checked == []
    program.desk.answer = True
    state.go()
    work(program, lambda: state.done)
    assert len(checked) == 1


def test_one_port_is_answered_by_name_and_free_ports_can_be_hidden(program):
    state = put(program, "portcheck", "held")
    assert state.verdict() == ("bad", T("win.portcheck.held", port="8080", what="TCP", name="node.exe"))
    state = put(program, "portcheck", "many")
    everything = len(state.rows("port_check"))
    state.answer("hide_free", True)
    assert len(state.rows("port_check")) == everything - 1
    state = put(program, "portcheck", "free")
    assert state.rows("port_check") == [] and T("tools.portcheck.empty_all_free") in state.why_empty("port_check")


# -- Devices ------------------------------------------------------------------------------------------------------------------------------- #
@pytest.fixture
def home(program, monkeypatch):
    """Two networks, and a scan that finds what was made up."""
    found = tool_answers.made_up("devices", "home")
    monkeypatch.setattr(devices, "networks", lambda: tool_answers.networks(found))
    monkeypatch.setattr(devices, "scan", lambda network, _progress: found.scan._replace(network=network))
    state = program.tools.state("devices")
    state.seen()
    work(program, lambda: not state.job.busy())
    return state


def test_the_first_look_lists_the_networks_and_scans_nothing(program, home):
    first, second = home.lists()["network"]
    assert home.asked["network"] == first[0] and "Ethernet" in first[1] and "Wi-Fi" in second[1]
    assert not home.done and not home.working


def test_a_computer_without_a_network_says_so_beside_the_list(program, monkeypatch):
    monkeypatch.setattr(devices, "networks", tuple)
    state = program.tools.state("devices")
    state.seen()
    work(program, lambda: not state.job.busy())
    assert state.faults == {"network": T("tools.devices.no_network")}
    state.go()
    assert not state.working


def test_what_a_person_named_is_remembered_until_it_is_forgotten(program, home):
    home.go()
    work(program, lambda: home.done)
    rows = home.rows("devices")
    assert len(rows) == 5 and not any(row.own_name for row in rows)
    phone = next(row for row in rows if row.device.address == "192.0.2.31")
    program.desk.typed = "  My phone "
    lines = dict(line for line in home.actions("devices", phone) if line)
    lines[T("tools.devices.menu.name")]()
    work(program, lambda: not home.job.busy())
    assert next(row for row in home.rows("devices") if row.device.mac == phone.device.mac).name == "My phone"
    home.go()
    work(program, lambda: home.done and not home.job.busy())
    assert next(row for row in home.rows("devices") if row.device.mac == phone.device.mac).name == "My phone"
    program.desk.answer = False
    home.move("forget")
    assert any(row.own_name for row in home.rows("devices")), "asked first, and told no"
    program.desk.answer = True
    home.move("forget")
    work(program, lambda: not home.job.busy())
    assert not any(row.own_name for row in home.rows("devices"))
    kept, problem = devicebook.load(devicebook.beside(program.ui.path))
    assert problem == "" and not kept["names"] and not kept["networks"], "nor in the file"


def test_a_name_nobody_gave_changes_nothing(program, home):
    home.go()
    work(program, lambda: home.done)
    program.desk.typed = None
    row = home.rows("devices")[0]
    dict(line for line in home.actions("devices", row) if line)[T("tools.devices.menu.name")]()
    assert not home.job.busy() and not any(one.own_name for one in home.rows("devices"))


def test_a_memory_that_cannot_be_written_is_said_and_the_devices_stay(program, home, monkeypatch):
    monkeypatch.setattr(devicebook, "remember", lambda scan, _path: devicebook.View(
        tuple(devicebook.Entry(one, "", False, True, 0.0) for one in scan.rows), False, "the disk is full"))
    home.go()
    work(program, lambda: home.done)
    assert home.rows("devices") and any("the disk is full" in words for _kind, words in home.notes())


# -- the tools with one button and a sentence ---------------------------------------------------------------------------------------------- #
def test_the_first_round_of_a_watch_is_an_answer_already(program, monkeypatch):
    gate, look = threading.Event(), tool_answers.made_up("trouble", "line")

    class Check:
        def __init__(self, site, progress):
            self.site, self.progress = site, progress

        def run(self):
            self.progress.look = look
            assert gate.wait(HOLD_S)
            return look
    monkeypatch.setattr(trouble, "Check", Check)
    state = program.tools.state("trouble")
    state.asked["site"] = "not a site!"
    state.go()
    assert set(state.faults) == {"site"}, "a wrong address, before anything is sent"
    state.asked["site"] = "  "
    state.go()
    work(program, lambda: state.look is not None)
    assert state.working and state.done and state.verdict()[0] == "bad" and state.report()
    assert len(state.rows("trouble_outages")) == 3
    gate.set()
    finish(program, state)
    assert state.verdict()[0] == "bad"


def test_another_device_can_say_that_it_downloads(program, monkeypatch):
    gate = threading.Event()

    def measure(progress):
        progress.phase = loadlag.WAITING
        assert gate.wait(HOLD_S)
        return tool_answers.made_up("loadlag", "good")
    monkeypatch.setattr(loadlag, "measure", measure)
    state = program.tools.state("loadlag")
    assert not state.can("busy")
    state.go()
    work(program, lambda: state.can("busy"))
    assert state.share() is None, "nobody knows how long a person takes"
    state.move("busy")
    gate.set()
    work(program, lambda: state.done)
    assert state.verdict()[0] == "good" and not state.can("busy")


def test_servers_are_read_before_anything_is_sent(program, world, monkeypatch):
    state = program.tools.state("compare")
    state.go()
    assert set(state.faults) == {"places"} and not state.working
    monkeypatch.setattr(compare, "compare", lambda places, rounds, _progress: tool_answers.made_up("compare", "best"))
    state.asked["places"] = "eu-west.example.com, us-east.example.com"
    state.go()
    work(program, lambda: state.done)
    assert [row.place.typed for row in state.rows("compare")][0] == "eu-west.example.com"
    assert "eu-west.example.com" in state.verdict()[1]


# -- the tools that show this computer ---------------------------------------------------------------------------------------------------------- #
def test_adapters_are_read_at_the_first_look_and_the_chosen_one_stays(program, monkeypatch):
    home = tool_answers.made_up("adapters", "home")
    monkeypatch.setattr("beantester.window.core.toolbox.adapters._read", lambda _progress: home)
    state = program.tools.state("adapters")
    state.seen()
    work(program, lambda: state.done)
    assert state.chosen["adapters"] == "eth" and "Ethernet" in state.verdict()[1]
    state.choose("adapters", "vpn")
    before = state.rows("adapter_details")
    state.go()
    work(program, lambda: state.done)
    assert state.chosen["adapters"] == "vpn" and state.rows("adapter_details") == before
    monkeypatch.setattr("beantester.window.core.toolbox.adapters._read", lambda _progress: home._replace(
        adapters=home.adapters._replace(adapters=tuple(one for one in home.adapters.adapters if one.key != "vpn"))))
    state.go()
    work(program, lambda: state.done)
    assert state.chosen["adapters"] == "eth", "the chosen one is gone"


def test_an_adapter_that_cannot_be_read_leaves_the_last_list(program, monkeypatch):
    state = put(program, "adapters", "home")

    def broken(_progress):
        raise adapters.Unreadable("tools.adapters.error_not_ready", "not ready")
    monkeypatch.setattr("beantester.window.core.toolbox.adapters._read", broken)
    state.go()
    finish(program, state)
    assert state.rows("adapters") and T("tools.adapters.error_not_ready") in state.verdict()[1]


def test_the_driver_is_unloaded_only_after_a_yes_and_never_under_a_session(program, monkeypatch):
    monkeypatch.setattr(diagnostics, "cleanup_blocker", lambda: "")
    monkeypatch.setattr(diagnostics, "diagnose", lambda: tool_answers.made_up("diagnostics", "good").diagnosis)
    cleaned = []
    monkeypatch.setattr(diagnostics, "clean_up", lambda opened: cleaned.append(opened) or ["stopped"])
    state = program.tools.state("diagnostics")
    state.seen()
    work(program, lambda: state.done)
    program.desk.answer = False
    state.move("clean")
    assert not cleaned and not state.working
    program.desk.answer = True
    state.move("clean")
    work(program, lambda: state.done)
    assert len(cleaned) == 1 and "stopped" in state.says()
    program.session.start()
    program.session.wait()
    assert not state.can("clean")
    state.move("clean")
    assert len(cleaned) == 1


def test_addresses_are_in_a_report_only_when_they_are_ticked(program, monkeypatch):
    asked = []
    monkeypatch.setattr(diagnostics, "report", lambda _diagnosis, include: asked.append(include) or "")
    state = put(program, "diagnostics", "good")
    monkeypatch.setattr(type(state), "hidden", lambda self: ("proxy",))
    state.report()
    state.answer("adapters", True)
    state.answer("proxy", True)
    state.report()
    assert asked == [(), ("adapters",)], "nor what this system does not have"


def test_the_filter_tester_answers_after_the_last_letter(program):
    state = program.tools.state("exprtest")
    assert state.verdict() is None and state.status() == T("tools.exprtest.no_value")
    state.answer("field", "dst_port")
    for text in ("8", "80", "80,"):
        state.answer("expression", text)
    state.answer("value", "80")
    waiting = list(program.desk.waiting)
    assert len(waiting) == 4
    for call in waiting[:-1]:
        call()
    assert state.verdict() is None, "a letter that was followed by another one is not answered"
    waiting[-1]()
    assert state.verdict() == ("good", T("tools.exprtest.match"))
    state.answer("field", "target")
    assert state.hidden() == ("value",) and state.verdict() is None, "another question"


def test_a_filter_goes_into_the_settings_once_it_is_right(program):
    state = put(program, "exprtest", "wrong")
    assert set(state.faults) == {"expression"} and not state.can("use")
    state = put(program, "exprtest", "match")
    state.move("use")
    assert program.form.values["dst_port"] == "80, 443, 9000-9100, !9050"
    program.session.start()
    program.session.wait()
    locked = [field for field, _name in state.ASKS[0].choices() if program.form.locked(field)]
    if locked:
        state.answer("field", locked[0])
        assert not state.can("use"), "what cannot be changed while a session runs"


# -- Sockets ------------------------------------------------------------------------------------------------------------------------------------- #
class Reads:
    """In the place of ``sockets.read``: counts, waits and fails as the test wants."""

    def __init__(self, patch):
        self.count, self.marks, self.fault, self.gate = 0, 0, None, threading.Event()
        self.gate.set()
        self.snapshot = tool_answers.made_up("sockets", "all").snapshot
        patch.setattr(sockets, "read", self)

    def __call__(self, _previous=None, _fresh=True, mark=False):
        self.count += 1
        self.marks += mark
        assert self.gate.wait(HOLD_S)
        if self.fault:
            raise self.fault
        return self.snapshot


@pytest.fixture
def listed(program, world, monkeypatch):
    reads, state = Reads(monkeypatch), program.tools.state("sockets")
    program.go(tool_page("sockets"))
    state.seen()
    work(program, lambda: state.done)
    return state, reads


def quiet(program, state):
    work(program, lambda: not state.job.busy())


def test_sockets_are_read_at_the_first_look_and_then_only_when_asked(program, listed):
    state, reads = listed
    for _ in range(5):
        state.seen()
    assert reads.count == 1 and not program.tools.beats
    state.go()
    quiet(program, state)
    assert reads.count == 2 and len(state.rows("sockets")) == len(tool_answers.SOCKETS)


def test_a_search_reads_nothing_and_waits_for_the_last_letter(program, listed):
    state, reads = listed
    for text in ("c", "ch", "chrome"):
        state.answer("query", text)
    for call in list(program.desk.waiting):
        call()
    quiet(program, state)
    assert [one.proc for one in state.rows("sockets")] == ["chrome.exe"] and reads.count == 1
    assert not state.steady("sockets"), "another question: the table begins at its top"
    state.answer("show", sockets.LISTENING)
    quiet(program, state)
    assert state.rows("sockets") == [] and T("tools.sockets.empty_match") in state.why_empty("sockets")


def test_an_order_that_cannot_be_made_is_not_tried_again_and_again(program, listed, monkeypatch):
    state, reads = listed
    real, tried = sockets.table, []

    def broken(*_args, **_more):
        tried.append(1)
        raise ValueError("an odd address")
    monkeypatch.setattr(sockets, "table", broken)
    state.order("sockets", "pid", True)
    work(program, lambda: not state.job.busy(), 5)
    for _ in range(5):
        program.settle()
    assert len(tried) == 1 and "an odd address" in state.verdict()[1] and state.rows("sockets")
    monkeypatch.setattr(sockets, "table", real)
    state.order("sockets", "pid", False)
    quiet(program, state)
    assert state.verdict() is None or "odd" not in state.verdict()[1]
    assert reads.count == 1 and [one.pid for one in state.rows("sockets")] == sorted(
        (one.pid for one in state.rows("sockets")), key=lambda pid: (pid is None, pid))


def test_what_is_typed_during_a_read_is_asked_for_when_it_lands(program, listed):
    state, reads = listed
    reads.gate.clear()
    state.go()
    state.asked["query"] = "backup"
    state.order("sockets", "pid", True)
    reads.gate.set()
    quiet(program, state)
    assert [one.proc for one in state.rows("sockets")] == ["backup.exe"] and reads.count == 2


def test_live_sockets_are_read_only_while_somebody_looks(program, listed, monkeypatch):
    state, reads = listed
    monkeypatch.setattr(type(state), "_every_ms", lambda self: 0)
    state.answer("live", True)
    quiet(program, state)
    assert reads.count == 2 and program.tools.beats, "ticked: the first read is now"
    state.seen()
    assert state.job.busy() and not state.working, "nobody waits for a read of its own: no button says so"
    quiet(program, state)
    assert reads.count == 3 and state.steady("sockets")
    program.go("live")
    assert not program.tools.beats


def test_a_read_that_is_asked_for_comes_after_the_one_that_is_out(program, listed, monkeypatch):
    state, reads = listed
    monkeypatch.setattr(type(state), "_every_ms", lambda self: 0)
    state.asked["live"], state.read_at = True, None
    reads.gate.clear()
    state.seen()
    assert not state.working
    state.move("mark")
    assert state.working and state.asked["show"] == sockets.SINCE_MARK
    reads.gate.set()
    work(program, lambda: reads.marks == 1 and not state.job.busy())
    assert reads.count == 3


def test_a_live_list_that_cannot_be_read_stops_itself(program, listed, monkeypatch):
    state, reads = listed
    monkeypatch.setattr(type(state), "_every_ms", lambda self: 0)
    reads.fault = sockets.Unreadable("", "no answer")
    state.asked["live"] = True
    for _ in range(sockets.FAILURES_TO_STOP + 3):
        state.seen()
        quiet(program, state)
    assert not state.asked["live"] and reads.count == 1 + sockets.FAILURES_TO_STOP
    assert T("tools.sockets.note_live_stopped", n=sockets.FAILURES_TO_STOP) in state.says()
    assert state.rows("sockets"), "the rows that were true a moment ago stay"
    assert state.verdict()[0] == "bad"
    reads.fault = None
    state.answer("live", True)
    quiet(program, state)
    assert state.verdict() is None and not state.gave_up


def test_after_a_reset_the_list_is_read_once(program, listed, monkeypatch):
    state, reads = listed
    gate = threading.Event()
    worker = threading.Thread(target=gate.wait, args=(HOLD_S,), daemon=True)
    worker.start()
    monkeypatch.setattr(field_actions, "reset_connection", lambda _app, _row: worker)
    state._reset(state.rows("sockets")[0])
    assert program.tools.beats
    state.seen()
    assert reads.count == 1, "it is not reset yet"
    gate.set()
    worker.join(HOLD_S)
    state.seen()
    quiet(program, state)
    state.seen()
    quiet(program, state)
    assert reads.count == 2 and not program.tools.beats


def test_only_a_connection_that_is_there_can_be_reset(program, listed, monkeypatch):
    state, _reads = listed
    monkeypatch.setattr(field_actions, "can_reset", lambda _row: True)
    rows = {one.proc or one.proto + one.state: one for one in state.latest.snapshot.sockets}
    assert state._can_reset(rows["chrome.exe"])
    assert not state._can_reset(rows["node.exe"]), "nothing is connected"
    assert not state._can_reset(rows["TCPTIME_WAIT"]), "nobody holds it any more"
    assert not state._can_reset(rows["chrome.exe"]._replace(change=sockets.CLOSED))


# -- TCP health ------------------------------------------------------------------------------------------------------------------------------------- #
ONE = Connection("192.0.2.20", 50_100, "192.0.2.10", 443)


class Cycles:
    """In the place of ``tcphealth.cycle``."""

    def __init__(self, patch, kind=tcphealth.WATCHING):
        self.asked, self.kind, self.fault, self.gate = [], kind, None, threading.Event()
        self.gate.set()
        patch.setattr(tcphealth, "cycle", self)

    def __call__(self, requests, _watched):
        self.asked.append(requests)
        assert self.gate.wait(HOLD_S)
        if self.fault:
            raise self.fault
        return tcphealth.Result(tuple((request, None, self.kind, None) for request in requests), {})


@pytest.fixture
def health(program, world):
    state = program.tools.state("tcphealth")
    state.blocker = ""
    return state


def test_a_connection_that_is_gone_is_said_in_the_log(program, health, monkeypatch):
    cycles = Cycles(monkeypatch, tcphealth.GONE)
    health.ask(tcphealth.Request("chrome.exe", 1, target=Target(1, "192.0.2.10", 443)))
    work(program, lambda: not health.job.busy() and not health.list.pending)
    said = [words for _at, words in program.log.lines if "192.0.2.10:443" in words]
    assert len(cycles.asked) == 1 and len(said) == 1 and not health.done and not health.beats


def test_a_request_made_during_a_run_is_not_lost(program, health, monkeypatch):
    cycles = Cycles(monkeypatch, tcphealth.GONE)
    cycles.gate.clear()
    health.ask(tcphealth.Request("a.exe", 1, target=Target(1, "192.0.2.10", 443)))
    health.ask(tcphealth.Request("b.exe", 2, target=Target(2, "192.0.2.11", 443)))
    cycles.gate.set()
    work(program, lambda: len(cycles.asked) == 2 and not health.job.busy())
    assert [one.process for requests in cycles.asked for one in requests] == ["a.exe", "b.exe"]


def test_a_run_that_fails_says_which_connections_were_not_added(program, health, monkeypatch):
    cycles = Cycles(monkeypatch)
    cycles.fault = OSError("planted")
    health.ask(tcphealth.Request("a.exe", 1, target=Target(1, "192.0.2.10", 443)))
    work(program, lambda: not health.job.busy() and not health.list.pending)
    assert health.verdict()[0] == "bad" and any("192.0.2.10:443" in str(line) for line in program.log.lines)


def test_connections_are_read_while_looked_at_or_when_it_is_ticked(program, health, monkeypatch):
    cycles = Cycles(monkeypatch)
    tool_answers.put(health, "watched")
    program.go("live")
    assert not health.beats
    program.go(tool_page("tcphealth"))
    assert health.beats
    program.go("live")
    health.answer("background", True)
    assert health.beats
    health.asked_at = 0.0
    program.tools.tick()
    quiet(program, health)
    program.tools.tick()
    assert len(cycles.asked) == 1, "not twice a second"


def test_the_first_connection_is_shown_until_a_person_chooses(program, health):
    tool_answers.put(health, "watched")
    first, second, _third = health.list.watches.values()
    assert health.watch is first and health.points()
    health.choose("tcp_health", second.key)
    assert health.watch is second
    health.move("stop")
    assert health.watch is first and second.key not in health.list.watches


def test_the_way_to_a_connection_leads_to_the_sockets(program, health):
    health.go()
    assert program.page == tool_page("sockets")
    assert program.tools.state("sockets").asked["show"] == sockets.CONNECTED


# -- from one tool or page to another ------------------------------------------------------------------------------------------------------------------- #
def test_an_address_from_another_page_starts_the_tool_once(program, monkeypatch):
    echoes = Echoes(monkeypatch)
    program.tools.open_with("ping", start=True, address="192.0.2.77", count=1)
    state = program.tools.state("ping")
    assert program.page == tool_page("ping") and state.asked["address"] == "192.0.2.77"
    finish(program, state)
    assert state.run.sent == 1 and len(echoes.sent) == 1
    program.tools.open_with("ping", address="192.0.2.78")
    assert not state.working and state.asked["address"] == "192.0.2.78"


def test_a_tool_at_work_keeps_its_question(program, slow):
    slow.go()
    program.tools.open_with("portscan", address="192.0.2.99")
    assert slow.asked["address"] == "192.0.2.1" and slow.working and program.page == tool_page("portscan")


def test_the_rows_can_be_saved(program, tmp_path, monkeypatch):
    monkeypatch.setattr(sockets, "read", lambda *_a, **_k: tool_answers.made_up("sockets", "all").snapshot)
    saved = 0
    for tool in TOOLS:
        state = program.tools.state(tool.id)
        if not state.SAVE_TIP:
            continue
        tool_answers.put(state, tool_answers.ANSWERS[tool.id][1][0])
        program.desk.path = str(tmp_path / f"{tool.id}.csv")
        state.save()
        rig.until(lambda: os.path.exists(program.desk.path), program.settle)      # it appears when it is whole
        with open(program.desk.path, encoding="utf-8-sig") as file:
            assert len(file.read().splitlines()) > 1, tool.id
        saved += 1
    assert saved == 4


# -- however many tools there are ---------------------------------------------------------------------------------------------------------------------------- #
def test_a_long_list_costs_nothing_until_a_tool_is_opened(program):
    assert Toolbox(program).states == {}, "a tool is loaded when it is opened"
    many = tuple(tool_registry.Tool(f"tool{at}", GROUPS[at % 4].id, "list") for at in range(200))
    assert sum(len(tool_registry.tools_in(group.id, many)) for group in GROUPS) == 200


def test_a_sentence_waits_for_the_language_it_is_read_in(program):
    said = Said("tools.common.stopping", {})
    english = said.words()
    set_language("pl")
    assert said.words() != english and Said("", {"text": "as it is"}).words() == "as it is"
    assert (PLAN, RUN) == ("plan", "run")
