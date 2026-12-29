"""The tests an AI assistant starts (beantester/mcp/sessions.py and act.py).

Three layers. ``rights`` and ``child_command`` with the system's answers handed
in. The registry and the tools over ``FakeChild``: a thread that speaks
clicontrol's protocol over real pipes, so the server's reader and writer threads
run as they do. And twice with the real child - this program with
``--mcp-session --simulate`` - because the pipe between the two is the contract:
once tool by tool, once through the server, whose end must end the session.
"""
import json
import os
import sys
import threading
import time
import types

import pytest

from beantester import clicontrol
from beantester.mcp import act, gate, protocol, server, sessions, tools, wire
from beantester.nettools import sockets
from fakes import ROOT, check

LAUNCHER = os.path.join(ROOT, "bean_network_tester.py")
EVERYTHING = gate.Levels(True, True, "", "en")
TARGET = {"target": "app-under-test.exe"}
ROW = {"proc": "app-under-test.exe", "pid": 4321, "proto": "TCP", "dir": "out",
       "local_port": 50000, "remote_ip": "203.0.113.7", "remote_port": 443,
       "packets": 9, "bytes": 900, "dropped": 1, "scoped": True, "scoped_packets": 9,
       "sent": 800, "first": 1200.5, "last": 1204.54}


# -- a stand-in for the session's process ------------------------------------------ #

class FakeChild:
    """The session's process, played by a thread over real pipes."""

    def __init__(self, starts=True, answers=True, refuse=None, replies=None, err_lines=(),
                 exit_code=0, exit_before_start=None, ends_by_itself=False):
        in_r, in_w = os.pipe()
        out_r, out_w = os.pipe()
        err_r, err_w = os.pipe()
        self.stdin = os.fdopen(in_w, "wb", buffering=0)
        self.stdout = os.fdopen(out_r, "rb", buffering=0)
        self.stderr = os.fdopen(err_r, "rb", buffering=0)
        self._in = os.fdopen(in_r, "rb")
        self._out = os.fdopen(out_w, "wb", buffering=0)
        self._err = os.fdopen(err_w, "wb", buffering=0)
        self.starts, self.answers = starts, answers
        self.refuse, self.replies = refuse or {}, replies or {}
        self.err_lines, self.exit_code = err_lines, exit_code
        self.exit_before_start = exit_before_start
        self.ends_by_itself = ends_by_itself      # its duration runs out, nobody stops it
        self.first = None
        self.commands = []
        self.killed = threading.Event()
        self.returncode = None
        self._ended = threading.Event()
        self._lock = threading.Lock()
        threading.Thread(target=self._run, daemon=True).start()

    def _say(self, record):
        try:
            self._out.write(json.dumps(record).encode("utf-8") + b"\n")
        except (OSError, ValueError):
            pass

    def _run(self):
        for line in self.err_lines:
            self._err.write(line.encode("utf-8") + b"\n")
        first = self._in.readline()
        self.first = json.loads(first) if first.strip() else None
        if self.exit_before_start is not None:
            self._end(self.exit_before_start)
            return
        if self.starts:
            self._say({"event": "start", "simulate": True})
        if self.ends_by_itself:
            self._say({"event": "summary", "stop_reason": "duration", "packets": 3,
                       "counters": {"seen": 3}})
            self._end(self.exit_code)
            return
        for raw in self._in:
            if self.killed.is_set():
                break
            command = json.loads(raw)
            self.commands.append(command)
            if not self.answers:
                continue
            op = command["op"]
            if op in self.refuse:
                self._say({"event": "control", "id": command["id"], "ok": False,
                           "error": self.refuse[op]})
            else:
                self._say(dict(self.replies.get(op, {}), event="control", id=command["id"],
                               ok=True))
        if not self.killed.is_set():
            self._say({"event": "report", "report": {"connections": [ROW], "events": ["e1"]}})
            self._say({"event": "summary", "stop_reason": "stdin", "packets": 12,
                       "counters": {"seen": 12, "scoped_seen": 5, "dropped": 2, "delayed": 0}})
        self._end(self.exit_code)

    def _end(self, code):
        with self._lock:
            if self.returncode is None:
                self.returncode = code
        for stream in (self._out, self._err):
            try:
                stream.close()
            except OSError:
                pass
        self._ended.set()

    def kill(self):
        self.killed.set()
        self._end(-9)

    def wait(self, timeout=None):
        self._ended.wait(timeout)
        return self.returncode


def _registry(levels=lambda: EVERYTHING, children=None, **behaviour):
    children = [] if children is None else children

    def spawn(argv, **kwargs):
        child = FakeChild(**behaviour)
        child.argv = argv
        children.append(child)
        return child

    registry = sessions.Registry(
        read_levels=levels, spawn=spawn, watch_every=0.05,
        command=lambda simulate, how: (["bean", clicontrol.FLAG]
                                       + (["--simulate"] if simulate else []), {}))
    return registry, children


def _until(condition, timeout=30):
    deadline = time.monotonic() + timeout
    while not condition():
        if time.monotonic() > deadline:
            return False
        time.sleep(0.02)
    return True


def _running(registry, settings=None, simulate=True, how=sessions.DIRECT):
    session = registry.start(dict(settings or TARGET), None, simulate, how)
    session.wait_started(5, threading.Event(), lambda t: None)
    return session


# -- where a session runs -------------------------------------------------------------- #

@pytest.fixture
def linux(monkeypatch):
    state = types.SimpleNamespace(root=False)
    monkeypatch.setattr(sessions, "sys", types.SimpleNamespace(platform="linux"))
    monkeypatch.setattr(sessions.linuxenv, "is_linux", lambda: True)
    monkeypatch.setattr(sessions.winenv, "elevation_disabled", lambda: state.no_elevate)
    monkeypatch.setattr(sessions.capture_backend, "current",
                        lambda: types.SimpleNamespace(has_capture_rights=lambda: state.root))
    state.no_elevate = False
    return state


@pytest.mark.parametrize("root, no_elevate, probe, sudo, pkexec, display, how", [
    (True, False, True, False, False, False, sessions.DIRECT),
    (False, True, True, True, True, True, ""),
    (False, False, False, True, True, True, sessions.PKEXEC),
    (False, False, True, True, False, False, sessions.SUDO),
    (False, False, True, False, True, True, sessions.PKEXEC),
    (False, False, True, False, True, False, ""),
    (False, False, True, False, False, True, ""),
])
def test_linux_runs_a_session_the_way_the_system_allows(linux, root, no_elevate, probe, sudo,
                                                        pkexec, display, how):
    linux.root, linux.no_elevate = root, no_elevate

    def sudo_works():
        check("sudo is asked only when the call may ask it", probe)
        return sudo

    where = sessions.rights(False, probe_sudo=probe, environ={"DISPLAY": ":0"} if display else {},
                            which=lambda name: f"/usr/bin/{name}" if pkexec else None,
                            sudo_works=sudo_works)
    check("the way it runs", where.how == how, f"({where})")
    check("a refusal says why", bool(where.why) or where.how in (sessions.DIRECT, sessions.SUDO),
          f"({where})")


def test_a_simulated_session_runs_directly_everywhere(linux):
    where = sessions.rights(True, environ={}, which=lambda name: None,
                            sudo_works=lambda: pytest.fail("sudo asked for a simulation"))
    check("direct", where == sessions.Rights(sessions.DIRECT, ""), f"({where})")


@pytest.mark.parametrize("admin, how", [(True, sessions.DIRECT), (False, "")])
def test_windows_runs_a_real_session_only_as_administrator(monkeypatch, admin, how):
    monkeypatch.setattr(sessions, "sys", types.SimpleNamespace(platform="win32"))
    monkeypatch.setattr(sessions.winenv, "is_admin", lambda: admin)
    where = sessions.rights(False)
    check("the way it runs", where.how == how, f"({where})")
    check("refused with the reason the person can act on",
          admin or where.why == sessions.NOT_ELEVATED, f"({where})")


def test_another_system_runs_only_simulations(monkeypatch):
    monkeypatch.setattr(sessions, "sys", types.SimpleNamespace(platform="darwin"))
    monkeypatch.setattr(sessions.linuxenv, "is_linux", lambda: False)
    check("no real session", sessions.rights(False).how == "")
    check("a simulated one", sessions.rights(True).how == sessions.DIRECT)


def test_the_child_is_this_program_with_the_flag_and_nothing_the_model_chose(monkeypatch):
    monkeypatch.setattr(sessions.winenv, "_relaunch_command",
                        lambda argv: ("python", ["bean.py"] + list(argv)))
    direct, _env = sessions.child_command(True, sessions.DIRECT)
    check("directly", direct == ["python", "bean.py", clicontrol.FLAG, "--simulate"],
          f"({direct})")
    sudo, env = sessions.child_command(False, sessions.SUDO, which=lambda name: "/usr/bin/sudo")
    check("through sudo, which never asks", sudo == ["/usr/bin/sudo", "-n", "--", "python",
                                                     "bean.py", clicontrol.FLAG], f"({sudo})")
    check("with an environment", isinstance(env, dict))


def test_pkexec_without_keep_cwd_is_an_error_not_a_guess(monkeypatch):
    monkeypatch.setattr(sessions.linuxenv, "pkexec_environment", lambda: {})
    monkeypatch.setattr(sessions.linuxenv, "_keeps_cwd", lambda *args: False)
    monkeypatch.setattr(sessions.linuxenv, "relaunch_command", lambda *args: None)
    with pytest.raises(OSError, match="keep-cwd"):
        sessions.child_command(False, sessions.PKEXEC, which=lambda name: "/usr/bin/pkexec")


def test_the_home_folder_is_written_as_a_tilde():
    home = os.path.expanduser("~")
    if len(home) <= 3:
        pytest.skip("no home folder to hide here")
    for spelled in {home, home.replace(os.sep, "/")}:
        text = f"cannot open {spelled}{os.sep}driver.sys"
        check("hidden", sessions.hide_home(text) == f"cannot open ~{os.sep}driver.sys",
              f"({sessions.hide_home(text)!r})")
    check("canary: another folder stays", sessions.hide_home("in /srv/data") == "in /srv/data")


# -- the registry, over the stand-in -------------------------------------------------- #

def test_a_session_gets_its_settings_on_stdin_runs_and_stops_with_its_input():
    registry, children = _registry(replies={"status": {"running": True}})
    session = _running(registry, settings=dict(TARGET, loss=10))
    try:
        check("running once the child said start", session.state == sessions.RUNNING)
        check("its first line is the settings", children[0].first == {
            "settings": dict(TARGET, loss=10), "scenario": None}, f"({children[0].first})")
        check("no setting is on the command line",
              children[0].argv == ["bean", clicontrol.FLAG, "--simulate"], f"({children[0].argv})")
        check("a command is answered", session.ask("status")["running"] is True)
        session.stop("the assistant stopped it")
        check("the closed input ends it", session.wait_ended(5))
    finally:
        registry.close()
    check("why, in the stopper's words", session.why_ended == "the assistant stopped it",
          f"({session.why_ended})")
    check("the summary and the report were kept", session.summary["packets"] == 12
          and session.report["connections"] == [ROW])


def test_a_session_that_ends_by_itself_lets_its_writer_and_its_pipes_go():
    # Nobody stops a session whose duration ran out: its writer waited on its queue
    # for the life of the connection, with the input pipe, and the other two stayed
    # open - one connection that ran tests for hours ran out of handles.
    registry, children = _registry(ends_by_itself=True)
    try:
        session = registry.start(dict(TARGET), None, True, sessions.DIRECT)
        check("it ended by itself", session.wait_ended(5) and not session.stop_asked)
        check("for its own reason", session.why_ended == "its duration ran out",
              f"({session.why_ended})")
        writer = f"mcp-{session.id}-in"
        check("its writer ended",
              _until(lambda: all(t.name != writer for t in threading.enumerate())))
        child = children[0]
        check("its three pipes are closed",
              _until(lambda: child.stdin.closed and child.stdout.closed and child.stderr.closed),
              f"({child.stdin.closed}, {child.stdout.closed}, {child.stderr.closed})")
    finally:
        registry.close()


def test_one_session_at_a_time_on_a_connection():
    registry, _children = _registry()
    first = _running(registry)
    try:
        with pytest.raises(RuntimeError, match="one test at a time"):
            registry.start(dict(TARGET), None, True, sessions.DIRECT)
        first.stop("done")
        check("ended", first.wait_ended(5))
        second = _running(registry)
        check("after the first ended, a second starts", second.id == "s2"
              and second.state == sessions.RUNNING)
    finally:
        registry.close()


def test_turning_off_run_tests_stops_every_session():
    levels = {"now": EVERYTHING}
    registry, _children = _registry(levels=lambda: levels["now"])
    session = _running(registry)
    try:
        time.sleep(0.4)                     # eight reads of the switches
        check("canary: with the switch on it runs on", session.state == sessions.RUNNING)
        levels["now"] = gate.Levels(True, False, "", "en")
        check("the switch turned off stops it", session.wait_ended(5))
    finally:
        registry.close()
    check("and says so", "turned off running tests" in session.why_ended,
          f"({session.why_ended})")


def test_a_switch_file_that_cannot_be_read_stops_sessions_after_a_while(monkeypatch):
    monkeypatch.setattr(sessions, "UNREADABLE_STOP_S", 0.6)
    levels = {"now": EVERYTHING}
    registry, _children = _registry(levels=lambda: levels["now"])
    session = _running(registry)
    try:
        levels["now"] = gate.Levels(False, False, "locked by another program", "")
        time.sleep(0.2)
        check("one bad read does not stop a test", session.state == sessions.RUNNING)
        check("a file unreadable for a while does", session.wait_ended(5))
    finally:
        registry.close()
    check("naming the problem", "locked by another program" in session.why_ended,
          f"({session.why_ended})")


def test_closing_the_connection_stops_its_sessions_and_starts_no_more():
    registry, _children = _registry()
    session = _running(registry)
    registry.close()
    check("the session ends", session.wait_ended(5))
    check("because the connection closed", session.why_ended == "the assistant closed the connection",
          f"({session.why_ended})")
    with pytest.raises(RuntimeError, match="closing"):
        registry.start(dict(TARGET), None, True, sessions.DIRECT)


def test_a_session_still_starting_is_ended_outright():
    registry, children = _registry(starts=False)
    session = registry.start(dict(TARGET), None, True, sessions.DIRECT)
    try:
        check("still starting", session.state == sessions.STARTING)
        session.stop("the assistant cancelled the start")
        check("ended without waiting for a start", session.wait_ended(5))
    finally:
        registry.close()
    check("killed, not asked", children[0].killed.is_set())
    check("why", session.why_ended == "the assistant cancelled the start", f"({session.why_ended})")


def test_a_refusal_comes_back_in_the_sessions_own_words():
    registry, _children = _registry(refuse={"apply": "these settings are taken only when a "
                                                     "session starts: duration"})
    session = _running(registry)
    try:
        with pytest.raises(ValueError, match="only when a session starts: duration"):
            session.ask("apply", settings={})
    finally:
        registry.close()


def test_a_command_with_no_answer_gives_up_and_says_so(monkeypatch):
    monkeypatch.setattr(sessions, "ANSWER_WAIT_S", 0.3)
    registry, _children = _registry(answers=False)
    session = _running(registry)
    try:
        with pytest.raises(sessions.Gone, match="did not answer"):
            session.ask("status")
    finally:
        registry.close()
    check("ended after", session.wait_ended(5))
    with pytest.raises(sessions.Gone, match="has ended"):
        session.ask("status")


def test_events_are_numbered_readable_from_a_number_and_without_the_home_folder():
    home = os.path.expanduser("~")
    registry, _children = _registry(err_lines=["[bean] first", f"[bean] read {home}{os.sep}x"])
    session = _running(registry)
    try:
        check("both log lines arrive", _until(
            lambda: len([n for n, line in session.events_since(0, 100)[0]
                         if line.startswith("[bean]")]) == 2))
        lines, newest, more = session.events_since(0, 100)
        texts = [line for _n, line in lines]
        check("the server's own lines are marked", any(t == "[server] running" for t in texts),
              f"({texts})")
        if len(home) > 3:
            check("the home folder is hidden", f"[bean] read ~{os.sep}x" in texts, f"({texts})")
        check("nothing newer than the newest", session.events_since(newest, 100)[0] == [])
        _few, _newest, more = session.events_since(0, 1)
        check("a cut list says more are waiting", more)
    finally:
        registry.close()


@pytest.mark.parametrize("how, words", [
    (sessions.PKEXEC, "declined the system's password dialog"),
    (sessions.DIRECT, "exited with code 126 before it said why"),
])
def test_a_pkexec_dialog_declined_is_told_as_that(how, words):
    registry, _children = _registry(exit_before_start=126)
    session = registry.start(dict(TARGET), None, False, how)
    try:
        check("ended", session.wait_ended(5))
    finally:
        registry.close()
    check("the reason", words in session.why_ended, f"({session.why_ended})")


def test_only_the_newest_ended_sessions_are_kept():
    registry, _children = _registry()
    try:
        for _ in range(sessions.KEPT_ENDED + 2):
            session = _running(registry)
            session.stop("done")
            session.wait_ended(5)
        with pytest.raises(KeyError, match="s1"):
            registry.get("s1")
        check("the newest without a name", registry.get(None).id == f"s{sessions.KEPT_ENDED + 2}")
        check("an ended one still answers", registry.get("s2").state == sessions.ENDED)
    finally:
        registry.close()


def test_a_child_that_cannot_start_is_an_error_without_the_home_folder():
    home = os.path.expanduser("~")

    def spawn(argv, **kwargs):
        raise FileNotFoundError(2, "not found", os.path.join(home, "bean"))

    registry = sessions.Registry(read_levels=lambda: EVERYTHING, spawn=spawn,
                                 command=lambda simulate, how: (["bean"], {}))
    with pytest.raises(RuntimeError, match="could not be started") as caught:
        registry.start(dict(TARGET), None, True, sessions.DIRECT)
    if len(home) > 3:
        check("no home folder in the message", home not in str(caught.value), f"({caught.value})")
    check("and a later start is not blocked", registry.live() is None)


# -- the tools ---------------------------------------------------------------------- #

@pytest.fixture
def act_env(monkeypatch):
    env = types.SimpleNamespace(caught=False, unreadable=False, in_use=False,
                                rights=sessions.Rights(sessions.DIRECT, ""), previews=[],
                                behaviour={})

    def preview(target, dst_ip, dst_port, me=None):
        env.previews.append((target, dst_ip, dst_port))
        if env.unreadable:
            raise sockets.Unreadable("tools.sockets.error_denied", "access denied")
        app = {"pid": 77, "name": "assistant-app.exe"}
        return {"programs": [{"name": "app-under-test.exe"}], "sockets_caught": 3,
                "assistant": {"app": app, "processes": 2, "caught": env.caught,
                              "sockets": [{"remote_ip": "203.0.113.5", "remote_port": 443}]
                              if env.caught else []}}

    monkeypatch.setattr(act.machine, "preview", preview)
    monkeypatch.setattr(act.driver, "in_use_elsewhere", lambda: env.in_use)
    monkeypatch.setattr(act.sessions, "rights", lambda simulate, **kwargs:
                        sessions.Rights(sessions.DIRECT, "") if simulate else env.rights)
    env.children = []

    def spawn(argv, **kwargs):
        child = FakeChild(**env.behaviour)
        env.children.append(child)
        return child

    env.registry = sessions.Registry(
        read_levels=lambda: EVERYTHING, spawn=spawn, watch_every=0.05,
        command=lambda simulate, how: (["bean", clicontrol.FLAG], {}))
    yield env
    env.registry.close()


def run_tool(registry, name, arguments, cancelled=None):
    """One tool as the server runs it: the schema checked first."""
    tool = next(t for t in act.TOOLS if t.name == name)
    problem = tools.check(tool.input_schema, arguments)
    check(f"{name}: the arguments fit the schema", problem is None, f"({problem})")
    arguments = tools.whole_numbers(tool.input_schema, arguments)
    result = tool.handler(arguments, tools.Call(EVERYTHING, cancelled or threading.Event(), "t",
                                                sessions=registry))
    return result.get("structuredContent"), result


def _error(result):
    return result["content"][0]["text"] if result.get("isError") else ""


def test_a_real_test_without_a_target_is_refused_and_nothing_starts(act_env):
    _out, result = run_tool(act_env.registry, "start_session", {"settings": {"loss": 10}})
    check("refused with the rule", "A test needs a target" in _error(result), f"({result})")
    check("no process was started", act_env.children == [])
    out, result = run_tool(act_env.registry, "start_session",
                           {"settings": dict(TARGET, loss=10)})
    check("canary: with a target it starts", out and out["state"] == sessions.RUNNING,
          f"({result})")
    check("and the model learns what a target cannot catch", "first connection"
          in out["note"], f"({out['note']})")


def test_a_scenario_step_that_drops_the_target_is_refused(act_env):
    steps = {"steps": [{"at": 0, "settings": {"loss": 5}},
                       {"at": 10, "settings": {"target": ""}}]}
    _out, result = run_tool(act_env.registry, "start_session",
                            {"settings": TARGET, "scenario": steps})
    check("refused, naming the step", "the scenario step at 10 s" in _error(result),
          f"({result})")
    check("no process was started", act_env.children == [])
    steps["steps"][1]["settings"] = {"loss": 20}
    out, result = run_tool(act_env.registry, "start_session",
                           {"settings": TARGET, "scenario": steps})
    check("canary: a step that keeps the target starts", out is not None, f"({result})")
    check("the scenario went to the child as content", act_env.children[0].first["scenario"]
          == steps, f"({act_env.children[0].first})")


def test_a_target_that_would_catch_the_assistant_is_refused(act_env):
    act_env.caught = True
    _out, result = run_tool(act_env.registry, "start_session", {"settings": TARGET})
    text = _error(result)
    check("refused, naming the app", "assistant-app.exe (process 77)" in text
          and "203.0.113.5:443" in text and "allow_self_impact" in text, f"({text})")
    check("no process was started", act_env.children == [])
    out, result = run_tool(act_env.registry, "start_session",
                           {"settings": TARGET, "allow_self_impact": True})
    check("the person's yes starts it", out is not None, f"({result})")


def test_sockets_that_cannot_be_read_refuse_unless_allowed(act_env):
    act_env.unreadable = True
    _out, result = run_tool(act_env.registry, "start_session", {"settings": TARGET})
    check("refused: could not be checked", "could not be checked" in _error(result),
          f"({result})")
    out, result = run_tool(act_env.registry, "start_session",
                           {"settings": TARGET, "allow_self_impact": True})
    check("allowed: it starts", out is not None, f"({result})")


def test_a_simulated_test_needs_no_target_no_check_and_no_driver(act_env):
    act_env.in_use = True
    out, result = run_tool(act_env.registry, "start_session",
                           {"simulate": True, "settings": {"loss": 10}})
    check("started", out is not None and out["runs"] == "simulated", f"({result})")
    check("nothing was looked up", act_env.previews == [])
    check("the command repeats it simulated", "--simulate" in out["command"], f"({out})")


def test_another_test_on_this_computer_refuses_a_real_one(act_env):
    act_env.in_use = True
    _out, result = run_tool(act_env.registry, "start_session", {"settings": TARGET})
    check("refused", act.DRIVER_ELSEWHERE in _error(result), f"({result})")
    check("no process was started", act_env.children == [])


def test_no_rights_here_is_a_refusal_with_the_reason(act_env):
    act_env.rights = sessions.Rights("", sessions.NOT_ELEVATED)
    _out, result = run_tool(act_env.registry, "start_session", {"settings": TARGET})
    check("the reason", sessions.NOT_ELEVATED in _error(result), f"({result})")


def test_one_test_at_a_time(act_env):
    run_tool(act_env.registry, "start_session", {"settings": TARGET})
    _out, result = run_tool(act_env.registry, "start_session", {"settings": TARGET})
    check("the second is refused", "still running" in _error(result), f"({result})")


def test_a_cancelled_start_ends_the_session(act_env):
    act_env.behaviour = {"starts": False}
    cancelled = threading.Event()
    threading.Timer(0.3, cancelled.set).start()
    _out, result = run_tool(act_env.registry, "start_session", {"settings": TARGET},
                            cancelled=cancelled)
    check("cancelled", _error(result) == "cancelled", f"({result})")
    session = act_env.registry.get(None)
    check("and the session ended", session.wait_ended(5) and act_env.children[0].killed.is_set())


def test_a_start_that_fails_quotes_its_last_lines(act_env):
    act_env.behaviour = {"err_lines": ["[bean] error: the capture driver could not open"],
                         "exit_before_start": 4}
    _out, result = run_tool(act_env.registry, "start_session", {"settings": TARGET})
    text = _error(result)
    check("did not start, with the child's line", "did not start" in text
          and "the capture driver could not open" in text, f"({text})")


def test_update_keeps_the_rules_and_sends_the_whole_settings(act_env):
    out, _result = run_tool(act_env.registry, "start_session",
                            {"settings": dict(TARGET, loss=10, duration=60)})
    sid = out["session"]
    _out, result = run_tool(act_env.registry, "update_session",
                            {"session": sid, "settings": {"duration": 5}})
    check("a start-only change is refused", "duration" in _error(result), f"({result})")
    _out, result = run_tool(act_env.registry, "update_session",
                            {"session": sid, "settings": {"target": ""}})
    check("dropping the target is refused", "Not changed" in _error(result)
          and "needs a target" in _error(result), f"({result})")
    out, result = run_tool(act_env.registry, "update_session",
                           {"session": sid, "settings": {"loss": 30}})
    check("a live change goes through", out is not None, f"({result})")
    sent = [c for c in act_env.children[0].commands if c["op"] == "apply"]
    check("only the allowed change reached the session", len(sent) == 1, f"({sent})")
    check("whole: the target and the duration kept, the loss new",
          sent[0]["settings"]["target"] == TARGET["target"]
          and sent[0]["settings"]["duration"] == 60 and sent[0]["settings"]["loss"] == 30,
          f"({sent[0]})")


def test_a_narrowed_destination_is_the_tests_own_refusal(act_env):
    # narrow_filter ASKS the driver's filter to take the destination; whether it did
    # is known to the test alone, which refuses the change itself. Guessed here from
    # the setting, a change was refused for a filter that never narrowed.
    act_env.behaviour = {"refuse": {"apply": clicontrol.TAKEN_AT_START + "dst_port"}}
    out, _result = run_tool(act_env.registry, "start_session",
                            {"settings": {"dst_port": "8080", "narrow_filter": True}})
    _out, result = run_tool(act_env.registry, "update_session",
                            {"session": out["session"], "settings": {"dst_port": "9090"}})
    check("refused, in the test's words", "Not changed" in _error(result)
          and "dst_port" in _error(result), f"({result})")
    sent = [c for c in act_env.children[0].commands if c["op"] == "apply"]
    check("the test was asked", len(sent) == 1, f"({sent})")


def test_one_change_at_a_time_and_one_without_an_answer_is_not_called_refused(
        act_env, monkeypatch):
    monkeypatch.setattr(sessions, "ANSWER_WAIT_S", 1.0)
    act_env.behaviour = {"answers": False}
    out, _result = run_tool(act_env.registry, "start_session", {"settings": TARGET})
    sid = out["session"]
    child = act_env.children[0]
    first = {}

    def change():
        first["result"] = run_tool(act_env.registry, "update_session",
                                   {"session": sid, "settings": {"loss": 30}})[1]
    worker = threading.Thread(target=change)
    worker.start()
    check("the first change is on its way",
          _until(lambda: any(c["op"] == "apply" for c in child.commands)))
    _out, second = run_tool(act_env.registry, "update_session",
                            {"session": sid, "settings": {"loss": 40}})
    check("a second one meanwhile is refused", "still on its way" in _error(second),
          f"({second})")
    worker.join(30)
    text = _error(first["result"])
    check("no answer: the change may have been taken, and that is said",
          "may run with it now" in text and "Not changed" not in text, f"({text})")
    applies = [c for c in child.commands if c["op"] == "apply"]
    check("only the first reached the test", len(applies) == 1, f"({applies})")
    _out, third = run_tool(act_env.registry, "update_session",
                           {"session": sid, "settings": {"loss": 40}})
    check("canary: once the first is done, the next is sent",
          "still on its way" not in _error(third)
          and _until(lambda: len([c for c in child.commands if c["op"] == "apply"]) == 2))


def test_reading_the_log_in_parts_skips_no_line(act_env):
    out, _result = run_tool(act_env.registry, "start_session", {"settings": TARGET})
    sid = out["session"]
    run_tool(act_env.registry, "reset_connections", {"session": sid, "seconds": 1})
    part, _result = run_tool(act_env.registry, "session_events", {"session": sid, "limit": 1})
    check("more is waiting", part["more"] and part["newest"] > part["events"][0]["n"],
          f"({part})")
    check("the next read starts after the line given",
          part["next_since"] == part["events"][0]["n"], f"({part})")
    rest, _result = run_tool(act_env.registry, "session_events",
                             {"session": sid, "since": part["next_since"], "limit": 1})
    check("and gets the line right after it",
          rest["events"][0]["n"] == part["events"][0]["n"] + 1, f"({rest})")
    whole, _result = run_tool(act_env.registry, "session_events", {"session": sid})
    check("read whole, the next read waits for what is new",
          not whole["more"] and whole["next_since"] == whole["newest"], f"({whole})")


def test_status_connections_stop_report_and_events_over_the_stand_in(act_env):
    act_env.behaviour = {"replies": {
        "status": {"time_left": 50.0, "counters": {"seen": 20, "scoped_seen": 0},
                   "connections_in_scope": 3,
                   "target": {"matched": False, "what": "no such program"}},
        "connections": {"connections": [ROW]}}}
    out, _result = run_tool(act_env.registry, "start_session", {"settings": TARGET})
    sid = out["session"]
    status, _result = run_tool(act_env.registry, "session_status", {})
    check("the newest test without a name", status["session"] == sid)
    check("counters, and a word when the target caught nothing", status["packets"] == 20
          and status["in_scope"] == 0 and "caught nothing" in status["note"], f"({status})")
    check("and on how many connections", status["connections_in_scope"] == 3, f"({status})")
    flows, _result = run_tool(act_env.registry, "session_connections", {"session": sid})
    check("a connection, named for the model", flows["connections"][0]["program"]
          == "app-under-test.exe" and flows["connections"][0]["remote"] == "203.0.113.7:443",
          f"({flows})")
    check("what got through and how long it took: the two halves of its average speed",
          (flows["connections"][0]["delivered_bytes"], flows["connections"][0]["seconds"])
          == (800, 4.0), f"({flows})")
    stopped, _result = run_tool(act_env.registry, "stop_session", {"session": sid})
    check("ended, with why and the result", stopped["state"] == sessions.ENDED
          and stopped["ended_because"] == "the assistant stopped it"
          and stopped["result"]["in_scope"] == 5
          and stopped["result"]["counters"] == {"seen": 12, "scoped_seen": 5, "dropped": 2},
          f"({stopped})")
    report, _result = run_tool(act_env.registry, "session_report", {"session": sid})
    check("the report it wrote at its end", report["report"]["connections"] == [ROW],
          f"({report})")
    events, _result = run_tool(act_env.registry, "session_events", {"session": sid})
    lines = [e["line"] for e in events["events"]]
    check("the stop is in its log", "[server] stopping: the assistant stopped it" in lines,
          f"({lines})")


def test_no_session_yet_is_said_plainly(act_env):
    _out, result = run_tool(act_env.registry, "session_status", {})
    check("said", "no session has been started" in _error(result), f"({result})")
    _out, result = run_tool(act_env.registry, "stop_session", {"session": "s9"})
    check("an unknown name is said", "there is no session 's9'" in _error(result), f"({result})")


# -- the real child ------------------------------------------------------------------ #

def _real_command(simulate, how):
    return ([sys.executable, LAUNCHER, clicontrol.FLAG] + (["--simulate"] if simulate else []),
            dict(os.environ, BEAN_NO_ELEVATE="1"))


def test_a_simulated_test_with_the_real_child_tool_by_tool():
    registry = sessions.Registry(read_levels=lambda: EVERYTHING, command=_real_command)
    try:
        out, result = run_tool(registry, "start_session",
                               {"simulate": True, "settings": {"loss": 10, "duration": 60}})
        check("it runs", out and out["state"] == sessions.RUNNING, f"({result})")
        sid = out["session"]
        status, result = run_tool(registry, "session_status", {"session": sid})
        check("status from the session", status and "time_left_s" in status, f"({result})")
        changed, result = run_tool(registry, "update_session",
                                   {"session": sid, "settings": {"loss": 30}})
        check("a live change is taken", changed is not None, f"({result})")
        _out, result = run_tool(registry, "update_session",
                                {"session": sid, "settings": {"duration": 5}})
        check("a start-only one is refused", "duration" in _error(result), f"({result})")
        reset, result = run_tool(registry, "reset_connections", {"session": sid, "seconds": 1})
        check("reset", reset is not None, f"({result})")
        flows, result = run_tool(registry, "session_connections", {"session": sid, "limit": 10})
        check("connections", flows is not None and len(flows["connections"]) <= 10,
              f"({result})")
        report, result = run_tool(registry, "session_report", {"session": sid})
        check("the report so far has the new loss", report
              and report["report"]["settings"]["loss"] == 30, f"({str(result)[:300]})")
        started = time.monotonic()
        stopped, result = run_tool(registry, "stop_session", {"session": sid})
        took = time.monotonic() - started
        check("stopped, at once", stopped["state"] == sessions.ENDED and took < 10
              and stopped["ended_because"] == "the assistant stopped it"
              and stopped["exit"] == "OK", f"({stopped}, {took:.1f}s)")
        check("with its result", stopped["result"]["packets"] is not None, f"({stopped})")
        after, result = run_tool(registry, "session_report", {"session": sid})
        check("the report outlives the session", after is not None, f"({result})")
    finally:
        registry.close()


def test_the_server_ending_ends_the_test_it_started(monkeypatch):
    monkeypatch.setattr(sessions.winenv, "_relaunch_command",
                        lambda argv: (sys.executable, [LAUNCHER] + list(argv)))
    monkeypatch.setenv("BEAN_NO_ELEVATE", "1")
    meta = {protocol.META_VERSION: protocol.MODERN[0], protocol.META_CAPABILITIES: {},
            protocol.META_CLIENT: {"name": "test-client", "version": "1"}}
    call = {"jsonrpc": "2.0", "id": 1, "method": "tools/call",
            "params": {"name": "start_session", "_meta": meta,
                       "arguments": {"simulate": True, "settings": {"duration": 60}}}}
    read_end, write_end = os.pipe()
    out = _Bytes()
    srv = server.Server(wire.Wire(os.fdopen(read_end, "rb"), out),
                        read_levels=lambda: EVERYTHING, log=lambda line: None)
    runner = threading.Thread(target=srv.run, daemon=True)
    runner.start()
    try:
        os.write(write_end, wire.encode(call))
        check("the test started", _until(lambda: srv.sessions.live() is not None
                                         and srv.sessions.live().state == sessions.RUNNING, 30),
              f"({out.getvalue()[-300:]!r})")
        session = srv.sessions.live()
    finally:
        os.close(write_end)             # the assistant app goes away
    runner.join(30)
    check("the server ended", not runner.is_alive())
    check("and so did its test, long before its 60 s", session.wait_ended(20),
          f"({session.state})")
    check("because the connection closed", session.why_ended
          == "the assistant closed the connection", f"({session.why_ended})")


class _Bytes:
    """A thread-safe output buffer for the server."""

    def __init__(self):
        self._lock = threading.Lock()
        self._data = bytearray()

    def write(self, data):
        with self._lock:
            self._data += data
        return len(data)

    def flush(self):
        pass

    def getvalue(self):
        with self._lock:
            return bytes(self._data)
