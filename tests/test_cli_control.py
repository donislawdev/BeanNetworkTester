"""``--mcp-session`` (beantester/clicontrol.py and its wiring in cli.py): a session an
AI assistant started, with its settings and commands on standard input.

The parts are driven in memory - the channel over an ``os.pipe``, the commands
against a stand-in engine - and the whole once in a child process with
``--simulate``, because the contract IS the pipe: what the MCP server writes, what
comes back, and what closing it does.
"""
import io
import json
import os
import queue
import subprocess
import sys
import threading
import time

import pytest

from beantester import clicontrol, exitcodes
from beantester.cli import build_arg_parser, run_cli
from beantester.settings import DEFAULT_SETTINGS
from fakes import ROOT, check

LAUNCHER = os.path.join(ROOT, "bean_network_tester.py")
ENV = dict(os.environ, BEAN_NO_ELEVATE="1")
AIMED = dict(DEFAULT_SETTINGS, target="app-under-test.exe")


class _Clock:
    def __init__(self):
        self.t = 0.0

    def __call__(self):
        return self.t

    def sleep(self, seconds):
        self.t += max(0.0, float(seconds))


def _pipe(data, close=True):
    """A readable stream carrying ``data``, and the write end when ``close`` is False.

    Closed, the data goes in on a thread of its own: a pipe holds a few kilobytes
    (4 KiB on Windows), and a longer line written before anybody reads would wait
    for ever."""
    read_end, write_end = os.pipe()
    if not close:
        if data:
            os.write(write_end, data)
        return os.fdopen(read_end, "rb"), write_end

    def feed():
        view = memoryview(data or b"")
        while view:
            view = view[os.write(write_end, view):]
        os.close(write_end)
    threading.Thread(target=feed, name="test-stdin-feed", daemon=True).start()
    return os.fdopen(read_end, "rb"), None


def _reader_done():
    """The channel's reader has seen the end: the stream can be closed under it."""
    for thread in threading.enumerate():
        if thread.name == "mcp-session-input":
            thread.join(30)


def _control(first_line, argv=("--simulate",)):
    stream, _ = _pipe(first_line)
    clock, out, err = _Clock(), io.StringIO(), io.StringIO()
    try:
        code = run_cli(list(argv), sleep=clock.sleep, clock=clock, out=out, err=err,
                       stdin=stream, control=True)
    finally:
        _reader_done()
        stream.close()
    return code, out.getvalue(), err.getvalue()


def _line(obj):
    return json.dumps(obj).encode("utf-8") + b"\n"


# --- what this mode refuses ------------------------------------------------------ #

def test_the_options_that_name_a_file_are_listed_as_typed():
    args = build_arg_parser().parse_args(["--config", "c.json", "--save-config", "s.json",
                                          "--loss", "5", "--simulate"])
    check("the file options, as typed", clicontrol.refused_options(args)
          == ["--config", "--save-config"], f"({clicontrol.refused_options(args)})")


def test_a_file_option_is_a_usage_error_and_nothing_starts(tmp_path):
    log_file = tmp_path / "session.log"
    code, out, err = _control(_line({"settings": {"duration": 1}}),
                              ("--simulate", "--log-file", str(log_file)))
    check("usage error", code == exitcodes.USAGE, f"({code}, {err[-300:]!r})")
    check("the message names the option", "--log-file" in err, f"({err[-300:]!r})")
    check("no start record", '"start"' not in out)
    check("and the file it names was never opened", not log_file.exists())


def test_canary_the_same_first_line_without_it_runs_and_ends_with_its_input():
    code, out, err = _control(_line({"settings": {"duration": 1}}))
    records = [json.loads(line) for line in out.splitlines() if line.strip()]
    check("a normal end", code == exitcodes.OK, f"({code}, {err[-300:]!r})")
    check("it started", records and records[0]["event"] == "start", f"({records[:1]})")
    check("the closed input stopped it", records[-1].get("stop_reason") == "stdin",
          f"({records[-1]})")
    kinds = [r["event"] for r in records]
    check("the report comes just before the summary", kinds[-2:] == ["report", "summary"],
          f"({kinds[-3:]})")


@pytest.mark.parametrize("first, code, words", [
    (b"", exitcodes.USAGE, "closed before the settings"),
    (b"not json\n", exitcodes.USAGE, "not JSON"),
    (b"[1, 2]\n", exitcodes.USAGE, "JSON object"),
    (b'{"settings": 5}\n', exitcodes.CONFIG, "must be an object"),
    (b'{"settings": {"no_such_setting": 1}}\n', exitcodes.CONFIG, "no_such_setting"),
    (b'{"settings": {"loss": 500}}\n', exitcodes.CONFIG, "Loss"),
    (b'{"settings": {}, "scenario": {"loop": true}}\n', exitcodes.SCENARIO, "scenario"),
    (b'{"settings": {}, "scenario": 7}\n', exitcodes.SCENARIO, "scenario"),
])
def test_a_wrong_first_line_ends_the_run_before_the_capture(first, code, words):
    got, out, err = _control(first)
    check("the exit code says which part is wrong", got == code, f"({got}, {err[-300:]!r})")
    check("the message says what", words in err, f"({err[-300:]!r})")
    check("and nothing started", '"start"' not in out, f"({out[:200]!r})")


def test_a_first_line_past_the_limit_is_refused_without_waiting_for_its_end(monkeypatch):
    monkeypatch.setattr(clicontrol, "FIRST_LINE_LIMIT", 64)
    stream, write_end = _pipe(b"x" * 200, close=False)
    channel = clicontrol.Channel(stream)
    channel.start()
    try:
        with pytest.raises(clicontrol.NoRequest, match="longer than 64 bytes"):
            channel.first(5)
    finally:
        os.close(write_end)
        _reader_done()
        stream.close()


# --- the commands, against a stand-in engine ------------------------------------- #

class _Engine:
    def __init__(self, narrowed=False, rebases=True):
        self.narrowed = narrowed
        self.rebases = rebases
        self.rebased, self.resets = [], []

    def is_running(self):
        return True

    def time_left(self):
        return 42.0

    def stats_snapshot(self):
        return {"seen": 10, "scoped_seen": 4}

    def capture_narrowed(self):
        return self.narrowed

    def rebase_scenario(self, s, info):
        self.rebased.append(s)
        return self.rebases

    def reset_now(self, seconds):
        self.resets.append(seconds)

    def connections_snapshot(self, limit):
        return [{"limit": limit}]


class _Log:
    def __init__(self):
        self.records, self.lines = [], []

    def data(self, record, text):
        self.records.append(record)

    def info(self, text):
        self.lines.append(text)

    warn = info


def _serve(commands, engine=None, cfg=None):
    """Every command through the channel and one ``serve``: ``(answers by id, cfg, engine)``."""
    data = b"".join(c if isinstance(c, bytes) else _line(c) for c in commands)
    stream, _ = _pipe(_line({"settings": {}}) + data)
    channel = clicontrol.Channel(stream)
    channel.start()
    try:
        channel.first(5)
        check("the channel saw the end of its input", channel.closed.wait(30))
        engine = engine or _Engine()
        cfg = cfg if cfg is not None else {"settings": dict(AIMED)}
        log = _Log()
        channel.serve(engine, cfg, log, lambda _e: (True, "app-under-test.exe (1 process)"))
    finally:
        _reader_done()
        stream.close()
    return {r["id"]: r for r in log.records}, cfg, engine


def test_status_says_what_runs_and_what_the_target_catches():
    answer = _serve([{"op": "status", "id": 1}])[0][1]
    check("ok", answer["ok"] and answer["event"] == "control", f"({answer})")
    check("the engine's state", answer["running"] is True and answer["time_left"] == 42.0
          and answer["counters"] == {"seen": 10, "scoped_seen": 4}, f"({answer})")
    check("the target's verdict", answer["target"] == {
        "matched": True, "what": "app-under-test.exe (1 process)"}, f"({answer})")


def test_apply_changes_the_running_settings():
    answers, cfg, engine = _serve([{"op": "apply", "id": 1,
                                    "settings": dict(AIMED, loss=20)}])
    check("ok", answers[1]["ok"], f"({answers[1]})")
    check("the engine took the new settings", engine.rebased[-1]["loss"] == 20)
    check("and they are the session's now", cfg["settings"]["loss"] == 20)


@pytest.mark.parametrize("key, value", [("duration", 30), ("seed", 7), ("filter", "tcp")])
def test_apply_refuses_what_only_a_start_takes(key, value):
    answers, cfg, engine = _serve([{"op": "apply", "id": 1,
                                    "settings": dict(AIMED, loss=20, **{key: value})}])
    check("refused, naming the key", not answers[1]["ok"] and key in answers[1]["error"],
          f"({answers[1]})")
    check("nothing changed", not engine.rebased and cfg["settings"]["loss"] == 0)


@pytest.mark.parametrize("narrowed, refused", [(True, True), (False, False)])
def test_a_narrowed_capture_keeps_its_destination(narrowed, refused):
    answers = _serve([{"op": "apply", "id": 1, "settings": dict(AIMED, dst_port="8080")}],
                     engine=_Engine(narrowed=narrowed))[0]
    check("refused only when the driver's filter holds the destination",
          (not answers[1]["ok"]) == refused, f"({answers[1]})")


def test_apply_refuses_a_value_out_of_range_and_an_unknown_key():
    answers = _serve([{"op": "apply", "id": 1, "settings": dict(AIMED, loss=500)},
                      {"op": "apply", "id": 2, "settings": {"no_such_setting": 1}},
                      {"op": "apply", "id": 3, "settings": "loss=5"}])[0]
    check("out of range", not answers[1]["ok"] and "Loss" in answers[1]["error"],
          f"({answers[1]})")
    check("unknown key", not answers[2]["ok"] and "no_such_setting" in answers[2]["error"],
          f"({answers[2]})")
    check("not an object", not answers[3]["ok"], f"({answers[3]})")


def test_a_simulated_session_drops_the_target_as_at_its_start():
    _answers, cfg, engine = _serve([{"op": "apply", "id": 1, "settings": dict(AIMED)}],
                                   cfg={"settings": dict(AIMED), "simulate": True})
    check("the engine got no target", engine.rebased[-1]["target"] == "")


def test_without_a_scenario_apply_goes_to_the_engine_directly(monkeypatch):
    applied = []
    monkeypatch.setattr(clicontrol, "apply_settings", lambda e, s, info: applied.append(s))
    _serve([{"op": "apply", "id": 1, "settings": dict(AIMED, loss=5)}],
           engine=_Engine(rebases=False))
    check("apply_settings ran with the new settings", applied and applied[0]["loss"] == 5)


@pytest.mark.parametrize("seconds, ok", [(2, True), (0.5, True), (30, True), (0.1, False),
                                         (31, False), (True, False), ("2", False)])
def test_reset_takes_seconds_in_range(seconds, ok):
    answers, _cfg, engine = _serve([{"op": "reset", "id": 1, "seconds": seconds}])
    check("answered as the range says", answers[1]["ok"] == ok, f"({answers[1]})")
    check("the engine reset only when it was ok", bool(engine.resets) == ok)


@pytest.mark.parametrize("limit, ok", [(5, True), (500, True), (0, False), (501, False),
                                       (True, False), (2.5, False)])
def test_connections_takes_a_limit_in_range(limit, ok):
    answer = _serve([{"op": "connections", "id": 1, "limit": limit}])[0][1]
    check("answered as the range says", answer["ok"] == ok, f"({answer})")
    if ok:
        check("the engine was asked for that many", answer["connections"] == [{"limit": limit}])


def test_a_line_that_is_not_a_command_is_answered_and_the_next_one_still_read():
    answers = _serve([b"garbage\n", b"\n", {"op": "fly", "id": 2}, {"op": "status", "id": 3}])[0]
    check("not JSON: refused without an id", not answers[None]["ok"]
          and "one JSON object" in answers[None]["error"], f"({answers})")
    check("an unknown op: refused by name", not answers[2]["ok"]
          and "fly" in answers[2]["error"], f"({answers[2]})")
    check("a blank line is not a command", len(answers) == 3, f"({answers})")
    check("the next command still answered", answers[3]["ok"])


def test_a_line_nested_past_any_reason_is_not_a_command_and_the_next_one_comes():
    # json.loads raised RecursionError on it, past the reader's except: the reader
    # thread ended, and with it every command after.
    answers = _serve([b"[" * 60000 + b"\n", {"op": "status", "id": 2}])[0]
    check("refused as not a command", not answers[None]["ok"], f"({answers})")
    check("and the next command answered", answers[2]["ok"], f"({answers})")


def test_a_first_line_nested_past_any_reason_is_refused_at_once():
    got, out, err = _control(b"[" * 60000 + b"\n")
    check("a usage error, not a wait for settings that came",
          got == exitcodes.USAGE and "not JSON" in err, f"({got}, {err[-300:]!r})")
    check("and nothing started", '"start"' not in out)


def test_after_a_long_first_line_the_commands_take_their_own_limit_in_the_same_read(
        monkeypatch):
    monkeypatch.setattr(clicontrol, "LINE_LIMIT", 50)
    first = _line({"settings": {}, "pad": "x" * 100})       # longer than 50: the first
    long_command = _line({"op": "status", "id": 1, "pad": "y" * 100})
    stream, _ = _pipe(first + long_command + _line({"op": "status", "id": 2}))
    channel = clicontrol.Channel(stream)
    channel.start()
    try:
        check("the long first line came", channel.first(5).get("pad") == "x" * 100)
        check("the end is seen", channel.closed.wait(30))
        log = _Log()
        channel.serve(_Engine(), {"settings": dict(AIMED)}, log, lambda _e: None)
    finally:
        _reader_done()
        stream.close()
    ids = [r["id"] for r in log.records]
    check("the long command that came in the same read was dropped", ids == [2], f"({ids})")


def test_a_command_that_raises_is_an_answer_and_the_session_goes_on():
    class Broken(_Engine):
        def time_left(self):
            raise RuntimeError("engine fell over")

    answers = _serve([{"op": "status", "id": 1}, {"op": "reset", "id": 2, "seconds": 1}],
                     engine=Broken())[0]
    check("the error is the answer", not answers[1]["ok"]
          and "RuntimeError" in answers[1]["error"], f"({answers[1]})")
    check("the next command still runs", answers[2]["ok"], f"({answers[2]})")


def test_a_command_line_past_the_limit_is_skipped_whole(monkeypatch):
    monkeypatch.setattr(clicontrol, "LINE_LIMIT", 50)
    stream, write_end = _pipe(_line({"settings": {}}), close=False)
    channel = clicontrol.Channel(stream)
    channel.start()
    try:
        channel.first(5)
        os.write(write_end, b'{"op": "status", "id": 1, "pad": "' + b"x" * 200)
        time.sleep(0.3)             # the reader takes this part alone, with no newline
        os.write(write_end, b'"}\n' + _line({"op": "status", "id": 2}))
        os.close(write_end)
        check("the end is seen", channel.closed.wait(30))
        log = _Log()
        channel.serve(_Engine(), {"settings": dict(AIMED)}, log, lambda _e: None)
    finally:
        _reader_done()
        stream.close()
    ids = [r["id"] for r in log.records]
    check("only the command after the long line was run", ids == [2], f"({ids})")


def test_finish_answers_what_waits_then_writes_the_report(monkeypatch):
    monkeypatch.setattr(clicontrol, "build_repro_report",
                        lambda engine, s, connections=None: {"settings": s, "rows": connections})
    stream, _ = _pipe(_line({"settings": {}}) + _line({"op": "status", "id": 9}))
    channel = clicontrol.Channel(stream)
    channel.start()
    try:
        channel.first(5)
        channel.closed.wait(30)
        log = _Log()
        channel.finish(_Engine(), {"settings": dict(AIMED)}, log, connections=["row"])
    finally:
        _reader_done()
        stream.close()
    check("the waiting command: the session has ended", log.records[0] == {
        "event": "control", "id": 9, "ok": False, "error": clicontrol.ENDED},
        f"({log.records[:1]})")
    check("then the report, with the connections", log.records[1]["event"] == "report"
          and log.records[1]["report"]["rows"] == ["row"], f"({log.records[1:]})")


def test_a_report_that_fails_still_lets_the_summary_come(monkeypatch):
    def broken(*_args, **_kwargs):
        raise RuntimeError("no report")
    monkeypatch.setattr(clicontrol, "build_repro_report", broken)
    stream, _ = _pipe(_line({"settings": {}}))
    channel = clicontrol.Channel(stream)
    channel.start()
    try:
        channel.first(5)
        log = _Log()
        channel.finish(_Engine(), {"settings": dict(AIMED)}, log)
    finally:
        _reader_done()
        stream.close()
    check("no record, and no exception", log.records == [], f"({log.records})")


# --- end to end, in a child process -------------------------------------------- #

class _Child:
    """This program with ``--mcp-session --simulate``; its records on a queue."""

    def __init__(self, first):
        self.proc = subprocess.Popen([sys.executable, LAUNCHER, clicontrol.FLAG, "--simulate"],
                                     stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                     stderr=subprocess.PIPE, env=ENV, cwd=ROOT)
        self.records: "queue.Queue[object]" = queue.Queue()
        self.err: list = []
        threading.Thread(target=self._out, daemon=True).start()
        threading.Thread(target=lambda: self.err.extend(self.proc.stderr), daemon=True).start()
        self.send(first)

    def _out(self):
        for raw in self.proc.stdout:
            try:
                self.records.put(json.loads(raw))
            except ValueError:
                self.records.put({"event": "not-json", "line": raw})
        self.records.put(None)

    def send(self, obj):
        self.proc.stdin.write(_line(obj))
        self.proc.stdin.flush()

    def until(self, wanted, timeout=30):
        """Every record up to and including the first ``wanted(record)`` one."""
        seen, deadline = [], time.monotonic() + timeout
        while True:
            try:
                record = self.records.get(timeout=max(0.1, deadline - time.monotonic()))
            except queue.Empty:
                raise AssertionError(f"not within {timeout} s; seen {seen[-5:]}, "
                                     f"stderr {self.err[-5:]}") from None
            if record is None:
                raise AssertionError(f"the child ended; seen {seen[-5:]}, "
                                     f"stderr {self.err[-5:]}")
            seen.append(record)
            if wanted(record):
                return seen

    def answer(self, number):
        return self.until(lambda r: r.get("event") == "control" and r.get("id") == number)[-1]

    def close(self):
        if self.proc.poll() is None:
            self.proc.kill()
        self.proc.wait(30)


def test_a_session_in_a_child_answers_its_commands_and_ends_when_its_input_closes():
    base = dict(AIMED, loss=10, duration=60)
    child = _Child({"settings": base, "scenario": None})
    try:
        start = child.until(lambda r: r.get("event") == "start")[-1]
        check("it started, simulated, for the duration it was given",
              start["simulate"] is True and start["duration_s"] == 60.0, f"({start})")
        child.send({"op": "status", "id": 1})
        status = child.answer(1)
        check("status answers", status["ok"] and status["running"] is True, f"({status})")
        child.send({"op": "apply", "id": 2, "settings": dict(base, loss=25)})
        check("a live change is taken", child.answer(2)["ok"])
        child.send({"op": "apply", "id": 3, "settings": dict(base, duration=5)})
        refused = child.answer(3)
        check("a start-only change is refused by name", not refused["ok"]
              and "duration" in refused["error"], f"({refused})")
        child.send({"op": "report", "id": 4})
        report = child.answer(4)
        check("the report while it runs has the new loss", report["ok"]
              and "25" in json.dumps(report["report"]), f"({str(report)[:300]})")
        started = time.monotonic()
        child.proc.stdin.close()
        tail = child.until(lambda r: r.get("event") == "summary", timeout=20)
        took = time.monotonic() - started
        code = child.proc.wait(20)
    finally:
        child.close()
    kinds = [r.get("event") for r in tail]
    check("the report record comes just before the summary", kinds[-2:] == ["report", "summary"],
          f"({kinds[-4:]})")
    check("the closed input is the reason", tail[-1].get("stop_reason") == "stdin",
          f"({tail[-1]})")
    check("a normal end, at once - not at its 60 s", code == exitcodes.OK and took < 10,
          f"({code}, {took:.1f}s, {child.err[-3:]})")
