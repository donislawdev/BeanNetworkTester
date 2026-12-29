"""Tests an AI assistant runs in the OPEN window: the MCP server's side
(``beantester/mcp/window.py`` and the ``place`` rules of ``mcp/act.py``).

The window is played in this process by ``FakeWindow``, which answers the way
``gui/assistant_link.py`` does (its own tests are ``test_gui_assistant_link.py``),
over a connection that hands each message straight to it. Where a test runs - the
window or the background - and the refusals in between are what this file pins.
"""
import threading

import pytest

from beantester import localchannel
from beantester.mcp import act, catalogue, sessions, tools, window

from fakes import check, wait_until
from test_mcp_sessions import EVERYTHING, TARGET, _error, act_env, run_tool  # noqa: F401

PERSON_TEST = {"whose": "the person's", "state": "running", "settings": {"loss": 5}}


class FakeWindow:
    """The window's answers, as ``gui/assistant_link.py`` gives them."""

    def __init__(self, can_run=True, driver_opened=False):
        self.can_run, self.driver_opened = can_run, driver_opened
        self.person_test = None
        self.refuse_start = ""
        self.owner = None
        self.state = ""
        self.why = ""
        self.settings = {}
        self.asked = []
        self.conns = []
        self.notes = []             # [number of the note, number of the event, line]
        self.rows = [[1, "0 s START: started"], [2, "1 s CHANGE: loss 10 %"]]
        self.log = 7                # which session of its log the test is

    def connect(self, timeout=2.0):
        conn = FakeConn(self)
        self.conns.append(conn)
        return conn

    def answer(self, conn, message):
        op = message.get("op")
        self.asked.append(op)
        try:
            out = getattr(self, "_" + op)(conn, message)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        return dict(out, ok=True)

    def gone(self, conn):
        if self.owner is conn and self.state == "running":
            self._end("the assistant app closed its connection to the window")

    def _end(self, why):
        self.state, self.why = "ended", why

    def _view(self, conn):
        if self.person_test:
            return self.person_test
        if self.state in ("starting", "running"):
            return {"whose": "yours" if self.owner is conn else "another assistant app's",
                    "state": self.state, "settings": self.settings}
        return None

    def _hello(self, conn, message):
        return dict(self._window_status(conn, message), version=localchannel.VERSION,
                    program=message.get("program"))

    def _window_status(self, conn, _message):
        return {"can_run_tests": self.can_run, "driver_opened": self.driver_opened,
                "test": self._view(conn)}

    def _start(self, conn, message):
        if self.person_test:
            raise ValueError("the person's test runs in the window")
        if not self.can_run:
            raise ValueError("this window cannot capture traffic")
        if self.refuse_start:
            raise ValueError(self.refuse_start)
        self.owner, self.state, self.settings = conn, "running", message["settings"]
        return {"state": "starting"}

    def _mine(self, conn):
        if self.owner is not conn or not self.state:
            raise ValueError("no test of yours is in the window")

    def _status(self, conn, _message):
        self._mine(conn)
        if self.state == "ended":
            return {"state": "ended", "why": self.why,
                    "summary": {"packets": 12, "counters": {"seen": 12, "dropped": 3}}}
        return {"state": self.state, "settings": self.settings, "running": True,
                "counters": {"seen": 12}, "time_left": None, "target": None}

    def _events(self, conn, message):
        self._mine(conn)
        rows = [row for row in self.rows if row[0] > message.get("since", 0)][:message["limit"]]
        return {"session": self.log, "events": rows, "newest": self.rows[-1][0],
                "notes": [row for row in self.notes if row[0] > message.get("notes_since", 0)]}

    def _report(self, conn, _message):
        self._mine(conn)
        return {"report": {"connections": [{"proc": "app-under-test.exe"}]}}

    def _connections(self, conn, message):
        self._mine(conn)
        return {"connections": [{"proc": "app-under-test.exe"}][:message.get("limit", 50)]}

    def _apply(self, conn, message):
        self._mine(conn)
        self.settings = message["settings"]
        return {}

    def _stop(self, conn, _message):
        self._mine(conn)
        self._end("the assistant stopped it")
        return {"state": "stopping"}


class FakeConn:
    """A connection that hands each message to the window and its answer back."""

    def __init__(self, win):
        self.window = win
        self.peer_pid = 4
        self.closed = threading.Event()
        self._on_message = self._on_closed = None

    def start(self, on_message, on_closed, name=""):
        self._on_message, self._on_closed = on_message, on_closed

    def send(self, message):
        if self.closed.is_set():
            return False
        self._on_message(dict(self.window.answer(self, message), id=message["id"]), None)
        return True

    def close(self, after_sending=False):
        if not self.closed.is_set():
            self.closed.set()
            self.window.gone(self)
            self._on_closed()


@pytest.fixture
def win(act_env):  # noqa: F811 - the fixture imported above
    """The act tools' stand-ins, and a window the registry reaches."""
    fake = FakeWindow()
    act_env.window = fake
    act_env.registry.window = window.WindowLink(connect=fake.connect)
    act_env.rights = sessions.Rights("", sessions.NOT_ELEVATED)    # the usual assistant app
    return act_env


def _start(env, **arguments):
    return run_tool(env.registry, "start_session", dict({"settings": TARGET}, **arguments))


# -- where a test runs ------------------------------------------------------------ #

def test_a_window_that_can_run_tests_takes_the_test_when_nothing_says_where(win):
    out, result = _start(win)
    check("started in the window", out and out["runs"] == sessions.WINDOW, f"({result})")
    check("its id says so", out["session"] == "w1", f"({out})")
    check("the window was asked", "start" in win.window.asked)
    check("no process of its own", win.children == [])


def test_a_window_without_rights_sends_the_test_to_a_background_that_has_them(win):
    win.window.can_run = False
    win.rights = sessions.Rights(sessions.DIRECT, "")
    out, result = _start(win)
    check("started in the background", out and out["session"] == "s1", f"({result})")
    check("the window was not asked to start", "start" not in win.window.asked)


def test_when_neither_can_run_it_the_window_says_why(win):
    win.window.can_run = False
    _out, result = _start(win)
    check("the window's own reason", "cannot capture traffic" in _error(result), f"({result})")
    check("nothing started", win.children == [])


def test_a_busy_window_is_a_refusal_never_a_quiet_start_in_the_background(win):
    win.window.person_test = PERSON_TEST
    win.rights = sessions.Rights(sessions.DIRECT, "")     # the background could run it
    _out, result = _start(win)
    check("refused, naming the person's test", "the person's test" in _error(result),
          f"({result})")
    check("and nothing started behind it", win.children == [])


def test_place_is_obeyed_both_ways(win):
    win.rights = sessions.Rights(sessions.DIRECT, "")
    out, result = _start(win, place="background")
    check("background when asked", out and out["session"] == "s1", f"({result})")
    run_tool(win.registry, "stop_session", {"session": "s1"})
    check("it ended", wait_until(lambda: win.registry.live() is None, 30))
    out, result = _start(win, place="window")
    check("the window when asked", out and out["runs"] == sessions.WINDOW, f"({result})")


def test_a_window_that_cannot_be_reached_is_named_when_asked_for(win):
    def unreachable(timeout=2.0):
        raise localchannel.Unreachable("the window is not open")

    win.registry.window = window.WindowLink(connect=unreachable)
    _out, result = _start(win, place="window")
    check("why", "the window cannot be reached (the window is not open)" in _error(result),
          f"({result})")
    _out, result = _start(win)
    check("left to itself: the background's own refusal",
          sessions.NOT_ELEVATED in _error(result), f"({result})")


def test_a_simulated_test_never_goes_to_the_window(win):
    _out, result = _start(win, simulate=True, place="window")
    check("refused", "the window runs real tests only" in _error(result), f"({result})")
    check("the window was not even asked", win.window.asked == [])
    out, result = _start(win, simulate=True, settings={"loss": 10})
    check("canary: without place it runs simulated", out and out["runs"] == "simulated",
          f"({result})")
    check("still without asking the window", win.window.asked == [])


def test_the_capture_driver_held_elsewhere(win):
    win.in_use = True
    _out, result = _start(win)
    check("the window has not used it: another copy has", act.DRIVER_NOT_WINDOW
          in _error(result), f"({result})")
    win.window.driver_opened = True
    win.rights = sessions.Rights(sessions.DIRECT, "")
    _out, result = _start(win, place="background")
    check("the window has: not in the background", act.DRIVER_AND_WINDOW in _error(result),
          f"({result})")
    out, result = _start(win)
    check("the window's own driver is no reason to refuse it",
          out and out["runs"] == sessions.WINDOW, f"({result})")


# -- the window's session through the session tools ------------------------------ #

def test_a_window_session_answers_every_session_tool(win):
    out, _result = _start(win)
    sid = out["session"]
    check("running once the window says so",
          wait_until(lambda: win.registry.live() is not None
                     and win.registry.live().state == sessions.RUNNING, 5.0))
    out, result = run_tool(win.registry, "session_status", {"session": sid})
    check("its status", out and out["state"] == sessions.RUNNING, f"({result})")
    out, result = run_tool(win.registry, "update_session",
                           {"session": sid, "settings": dict(TARGET, loss=30)})
    check("changed in the window", not result.get("isError")
          and win.window.settings.get("loss") == 30, f"({result})")
    out, result = run_tool(win.registry, "session_connections", {"session": sid})
    check("connections read", not result.get("isError"), f"({result})")
    check("its log is pulled in", wait_until(lambda: any(
        "loss 10 %" in line for _n, line in win.registry.get(sid).events_since(0, 50)[0]),
        5.0))
    out, result = run_tool(win.registry, "stop_session", {"session": sid})
    check("stopped", out and out["state"] == sessions.ENDED, f"({result})")
    check("for the window's reason", "the assistant stopped it" in out.get("ended_because", ""),
          f"({out})")
    check("with the window's counters", out["result"]["packets"] == 12, f"({out})")


def test_a_note_a_person_writes_later_reaches_the_session_once(win):
    out, _result = _start(win)
    session = win.registry.get(out["session"])

    def lines(words):
        return [line for _n, line in session.events_since(0, 50)[0] if words in line]
    check("the log is there", wait_until(lambda: lines("loss 10 %"), 5.0))
    win.window.notes = [[1, 2, "1 s CHANGE: the photo did not load"]]
    for _poll in range(3):
        session.refresh()
    check("its words, once, said to be a note", lines("did not load") == [
        "1 s CHANGE: the photo did not load (a person's note, added later)"], f"({lines('did not load')})")


def test_a_note_that_came_with_its_event_is_not_said_twice(win):
    win.window.notes = [[1, 2, "1 s CHANGE: loss 10 %"]]
    out, _result = _start(win)
    session = win.registry.get(out["session"])
    session.refresh()
    said = [line for _n, line in session.events_since(0, 50)[0] if "loss 10 %" in line]
    check("once", said == ["1 s CHANGE: loss 10 %"], f"({said})")


def test_a_note_beside_an_event_that_waits_for_the_next_page_is_not_said_before_it(win):
    last = window.EVENTS_PER_ASK + 1
    win.window.rows = [[n, f"{n} s INFO: line {n}"] for n in range(1, last)] + [[last, "9 s BUG: it froze"]]
    win.window.notes = [[2, last, "9 s BUG: it froze"]]
    out, _result = _start(win)
    session = win.registry.get(out["session"])
    session.refresh()
    session.refresh()
    said = [line for _n, line in session.events_since(0, 2 * last)[0] if "froze" in line]
    check("once, as the event itself", said == ["9 s BUG: it froze"], f"({said})")


def test_a_note_written_when_the_test_is_over_arrives_and_a_newer_test_is_left_alone(win):
    out, _result = _start(win)
    session = win.registry.get(out["session"])

    def lines(words):
        return [line for _n, line in session.events_since(0, 50)[0] if words in line]
    check("the log is there", wait_until(lambda: lines("loss 10 %"), 5.0))
    win.window._end("its time ran out")
    check("ended", wait_until(lambda: session.state == sessions.ENDED, 30))
    win.window.notes = [[1, 2, "1 s CHANGE: the photo did not load"]]
    check("asked for when somebody reads", len(lines("did not load")) == 1 == len(lines("did not load")))
    win.window.log, win.window.notes = 8, [[2, 1, "0 s START: of another test"]]
    win.window.rows = [[n, "of another test"] for n in range(1, 9)]
    check("another test of the same connection", lines("another test") == [])
    def busy(*_args, **_fields):
        raise TimeoutError
    session._client.ask = busy
    check("one that does not answer takes nothing away", len(lines("did not load")) == 1)
    win.window.conns[0].close()
    check("and a window that is gone is not asked", lines("did not load") and session.state == sessions.ENDED)


def test_the_connection_ending_ends_the_session(win):
    out, _result = _start(win)
    session = win.registry.get(out["session"])
    win.window.conns[0].close()
    check("ended", wait_until(lambda: session.state == sessions.ENDED, 30))
    check("saying the window or the switch ended it", session.why_ended == window.GONE,
          f"({session.why_ended})")
    check("a new start is allowed", win.registry.live() is None)


# -- what the assistant can see of the window ------------------------------------- #

def test_window_status_says_what_is_there_and_never_touches_it(win):
    out, result = run_tool(win.registry, "window_status", {})
    check("open, runs tests, nothing running", out == {"open": True, "runs_tests": True,
                                                       "test": None}, f"({result})")
    win.window.person_test = PERSON_TEST
    out, _result = run_tool(win.registry, "window_status", {})
    check("the person's test, in words", out["test"]["whose"] == "the person's"
          and "5" in out["test"]["summary"], f"({out})")
    check("only read", set(win.window.asked) <= {"hello", "window_status"},
          f"({win.window.asked})")
    win.registry.window = None
    out, _result = run_tool(win.registry, "window_status", {})
    check("no channel here", out == {"open": False,
                                     "why": "this system has no window channel"}, f"({out})")


def test_get_status_says_whether_the_window_takes_tests(win):
    tool = catalogue.BY_NAME["get_status"]

    def status(levels=EVERYTHING):
        result = tool.handler({}, tools.Call(levels, threading.Event(), "t",
                                             sessions=win.registry))
        data = result["structuredContent"]
        check("fits its schema", tools.check(tool.output_schema, data, "result") is None)
        return data["window"]

    check("reachable", status() == {"reachable": True, "runs_tests": True}, f"({status()})")
    win.window.can_run = False
    check("reachable without rights", status() == {"reachable": True, "runs_tests": False})
    reading_only = EVERYTHING._replace(act=False)
    check("not while run_tests is off", status(reading_only)["reachable"] is False)
