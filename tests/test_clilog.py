"""CLI output plumbing (``beantester/clilog.py``).

The CLI is the CI/CD interface (convention 18), and its contract is a channel
split: human-readable **log goes to stderr** with a ``[bean]`` prefix, while
**machine-readable data goes to stdout** (a text line, or one JSON object per
line in ``--format json``). A pipeline redirects stdout to a file and still
watches the log on the console; if the two channels ever blur, or a JSON line
comes out unparseable, the pipeline breaks silently. These tests pin the split,
the level filtering and the NDJSON shape by capturing both streams.
"""
import io
import json
import threading
import time

import pytest

from beantester.clilog import (CliLog, DEBUG, ERROR, INFO, JSON, TEXT, WARN,
                               level_from_args)
from fakes import check


def make_log(level=INFO, fmt=TEXT, samples=True):
    out, err = io.StringIO(), io.StringIO()
    return CliLog(level=level, fmt=fmt, samples=samples, out=out, err=err), out, err


def _until(ready, timeout=30):
    end = time.monotonic() + timeout
    while not ready() and time.monotonic() < end:
        time.sleep(0.01)
    return ready()


# --- channel separation ------------------------------------------------------ #
def test_log_goes_to_stderr_with_the_bean_prefix():
    log, out, err = make_log()
    log.info("starting up")
    check("log line lands on stderr", "starting up" in err.getvalue())
    check("log line carries the [bean] prefix", err.getvalue().startswith("[bean]"))
    check("nothing leaked onto stdout", out.getvalue() == "", f"(out={out.getvalue()!r})")


def test_data_goes_to_stdout_only():
    log, out, err = make_log()
    log.data({"seen": 5}, "seen=5")
    check("data lands on stdout", out.getvalue().strip() == "seen=5")
    check("data does not leak onto stderr", err.getvalue() == "", f"(err={err.getvalue()!r})")


# --- level filtering --------------------------------------------------------- #
def test_default_info_level_shows_info_but_hides_debug():
    log, _, err = make_log(level=INFO)
    log.debug("noisy internal detail")
    log.info("normal line")
    text = err.getvalue()
    check("info is shown at info level", "normal line" in text)
    check("debug is hidden at info level", "noisy internal detail" not in text)


def test_quiet_level_shows_only_errors():
    log, _, err = make_log(level=ERROR)
    log.info("info line")
    log.warn("warn line")
    log.error("boom")
    text = err.getvalue()
    check("error is shown when quiet", "boom" in text)
    check("info is suppressed when quiet", "info line" not in text)
    check("warn is suppressed when quiet", "warn line" not in text)


def test_verbose_level_shows_debug():
    log, _, err = make_log(level=DEBUG)
    log.debug("compiled matcher: dst_port in {443}")
    check("debug is shown at debug level", "compiled matcher" in err.getvalue())


# --- text vs JSON data ------------------------------------------------------- #
def test_text_format_emits_the_text_line():
    log, out, _ = make_log(fmt=TEXT)
    log.data({"seen": 1, "dropped": 0}, "seen=1 dropped=0")
    check("text format prints the text line, not JSON",
          out.getvalue().strip() == "seen=1 dropped=0")


def test_json_format_emits_one_parseable_object_per_line():
    log, out, _ = make_log(fmt=JSON)
    log.data({"kind": "sample", "seen": 1}, "ignored text")
    log.data({"kind": "summary", "seen": 2, "exit_code": 0}, "ignored text")
    lines = out.getvalue().splitlines()
    check("one line per record (NDJSON)", len(lines) == 2, f"({len(lines)} lines)")
    parsed = [json.loads(line) for line in lines]     # must not raise
    check("first record is the sample", parsed[0] == {"kind": "sample", "seen": 1})
    check("second record is the summary",
          parsed[1] == {"kind": "summary", "seen": 2, "exit_code": 0})


def test_json_data_never_falls_back_to_the_text_argument():
    log, out, _ = make_log(fmt=JSON)
    log.data({"x": 1}, "THE-TEXT-SHOULD-NOT-APPEAR")
    check("the text argument is ignored in JSON mode",
          "THE-TEXT-SHOULD-NOT-APPEAR" not in out.getvalue())


# --- samples suppressed by --quiet ------------------------------------------- #
def test_samples_are_suppressed_when_disabled():
    log, out, _ = make_log(samples=False)
    log.sample({"kind": "sample"}, "sample line")
    check("periodic samples are silent under --quiet", out.getvalue() == "")


def test_samples_are_emitted_when_enabled():
    log, out, _ = make_log(samples=True)
    log.sample({"kind": "sample"}, "sample line")
    check("periodic samples are emitted by default", "sample line" in out.getvalue())


# --- log file ---------------------------------------------------------------- #
def test_log_file_records_both_log_and_data(tmp_path):
    path = tmp_path / "run.log"
    out, err = io.StringIO(), io.StringIO()
    log = CliLog(level=INFO, fmt=TEXT, log_file=str(path), out=out, err=err)
    log.info("hello")
    log.data({"seen": 3}, "seen=3")
    log.close()
    contents = path.read_text(encoding="utf-8")
    check("the log file captured the log line", "hello" in contents)
    check("the log file captured the level label", "info" in contents)
    check("the log file captured the data line", "seen=3" in contents)


def test_a_bad_log_file_path_does_not_kill_the_run(tmp_path):
    out, err = io.StringIO(), io.StringIO()
    bad = tmp_path / "no_such_dir" / "run.log"
    # Must not raise; it reports the problem on stderr and carries on.
    log = CliLog(level=INFO, log_file=str(bad), out=out, err=err)
    log.info("still running")
    check("the run continues despite the bad log path", "still running" in err.getvalue())


# --- writing to a broken stream is swallowed, not fatal ---------------------- #
class _BrokenStream:
    def write(self, *_):
        raise OSError("stream is gone (windowed exe)")

    def flush(self):
        raise OSError("stream is gone")


def test_writing_to_a_dead_stream_is_survived():
    log = CliLog(level=INFO, out=_BrokenStream(), err=_BrokenStream())
    # A windowed build may have no real stdout/stderr; a write must never raise.
    log.info("into the void")
    log.data({"x": 1}, "into the void")
    check("writing to a dead stream does not raise", True)


# --- a code page that cannot hold every character ---------------------------- #
def _strict_cp1252():
    """What stdout redirected to a file is on a Windows CI runner."""
    raw = io.BytesIO()
    return raw, io.TextIOWrapper(raw, encoding="cp1252", errors="strict", newline="\n")


def test_a_line_the_code_page_cannot_hold_arrives_escaped_not_lost():
    """External review P1-6: the whole line vanished and the run still said 0.

    ``UnicodeEncodeError`` IS a ``ValueError``, and ``_write`` swallowed that
    class for closed streams - so a Cyrillic folder in ``--doctor``'s "user
    files:" line, or a Chinese process name in ``--log-conns``, took the line
    with it, silently.
    """
    raw, out = _strict_cp1252()
    _, err = _strict_cp1252()
    log = CliLog(fmt=TEXT, out=out, err=err)
    log.data({}, "user files: D:/\u0414\u043c\u0438\u0442\u0440\u0438\u0439/data")
    log.data({}, "next line")
    out.flush()
    lines = raw.getvalue().decode("cp1252").splitlines()
    check("the line is there, the character escaped",
          lines == ["user files: D:/\\u0414\\u043c\\u0438\\u0442\\u0440\\u0438\\u0439/data",
                    "next line"], f"({lines!r})")


def test_a_json_record_is_ascii_so_no_code_page_can_drop_it():
    """``--format json`` lost the WHOLE record the same way (0 bytes, exit 0).

    ASCII on the wire, and ``json.loads`` gives back the exact text - a
    character outside the BMP too, which the text fallback's escape could not
    carry (``\\U0001f600`` is not JSON).
    """
    raw, out = _strict_cp1252()
    log = CliLog(fmt=JSON, out=out, err=io.StringIO())
    record = {"event": "config", "target": "\u5fae\u4fe1.exe", "note": "\U0001f600 \u0142"}
    log.data(record, "ignored")
    out.flush()
    lines = raw.getvalue().decode("ascii").splitlines()
    check("one record arrived", len(lines) == 1, f"({lines!r})")
    check("and it reads back unchanged", json.loads(lines[0]) == record, f"({lines!r})")


# --- level_from_args --------------------------------------------------------- #
def test_level_from_args_precedence():
    check("explicit --log-level wins over everything",
          level_from_args(quiet=True, verbose=2, log_level="warn") == WARN)
    check("--quiet beats -v", level_from_args(quiet=True, verbose=3) == ERROR)
    check("-v gives debug", level_from_args(verbose=1) == DEBUG)
    check("the default is info", level_from_args() == INFO)


# --- while a session runs: nobody waits for the console ----------------------- #
class _Paused:
    """A console somebody has selected text in: every write waits until it is let go."""

    def __init__(self):
        self.gate, self.reached, self.text = threading.Event(), threading.Event(), []

    def write(self, text):
        self.reached.set()
        self.gate.wait(120)
        self.text.append(text)

    def flush(self):
        """Nothing is held back here."""


def _in_a_thread(work):
    done = threading.Event()
    threading.Thread(target=lambda: (work(), done.set()), daemon=True).start()
    return done


@pytest.mark.parametrize("paused", ["the log", "the data", "both"])
def test_a_paused_console_does_not_keep_the_session_running(paused, monkeypatch):
    """Old review R02. The engine says its first lines while it holds the lock every stop
    needs, so a console paused by a text selection held a --duration run for as long as the
    selection lasted, with the network impaired. Through ``run_cli``, because the promise is
    the program's and not one class's."""
    from beantester import cli
    from beantester.engine import BeanEngine
    engines, out, err = [], io.StringIO(), io.StringIO()
    console = _Paused()
    if paused != "the log":
        out = console
    if paused != "the data":
        err = console

    def remembered(*args, **kwargs):
        engines.append(BeanEngine(*args, **kwargs))
        return engines[-1]

    monkeypatch.setattr(cli, "BeanEngine", remembered)
    codes = []
    done = _in_a_thread(lambda: codes.append(cli.run_cli(
        ["--simulate", "--duration", "0.4", "--interval", "0.1"], out=out, err=err)))
    try:
        check("the console is being written to", console.reached.wait(30))
        check("the session started", _until(lambda: engines and engines[0].stats_snapshot()["seen"]))
        check("it ended on time", _until(lambda: not engines[0].is_running(), 5),
              f"(running={engines[0].is_running()})")
        check("with the console still paused", not console.gate.is_set() and not done.is_set())
    finally:
        console.gate.set()
    check("let go, the run finishes", done.wait(20))
    check("with its ordinary code", codes == [0], f"({codes})")
    said = "".join("".join(s.text) if s is console else s.getvalue() for s in {out, err})
    for line in ("Start.", "Running, stopping after 0.4s", "Session seed", "Finished: ok"):
        check(f"and said everything: {line}", line in said, f"({said!r})")


def test_lines_said_in_the_background_arrive_whole_and_in_order(tmp_path):
    """Both channels and the file, from several threads: one writer, so the order on the
    screen is the order they were said in."""
    both, path = _Paused(), tmp_path / "run.log"
    both.gate.set()
    log = CliLog(level=INFO, log_file=str(path), out=both, err=both)
    log.info("before")
    with log.in_background():
        for n in range(200):
            (log.info if n % 2 else lambda text: log.data({}, text))(f"line {n}")
    log.info("after")
    log.close()
    seen = "".join(both.text).replace("[bean] ", "").splitlines()
    expected = ["before", *(f"line {n}" for n in range(200)), "after"]
    check("on the screen", seen == expected, f"({seen[:5]} ... {len(seen)})")
    kept = [line.split("info ")[-1].strip() for line in path.read_text(encoding="utf-8").splitlines()]
    check("and in the log file", kept == expected, f"({kept[:5]} ... {len(kept)})")


def test_a_line_said_while_the_last_ones_are_written_keeps_its_place():
    """A worker that outlives the session speaks while the queue is being emptied. Refused
    there, its line was written at once, ahead of the older ones."""
    console = _Paused()
    log = CliLog(level=INFO, out=console, err=console)
    with log.in_background():
        log.info("first")
        check("the writer is stuck on the first", console.reached.wait(30))
        log.info("second")
        background = log._background
        ending = threading.Thread(target=background.finish)
        ending.start()
        _until(lambda: not background._open, 0.3)       # what the old order did first
        said = threading.Thread(target=log.info, args=("late",))
        said.start()
        said.join(0.5)
        check("nobody waits for the console to say it", not said.is_alive())
        console.gate.set()
        ending.join(30)
        check("and the end comes", not ending.is_alive())
    seen = "".join(console.text).replace("[bean] ", "").split()
    check("in the order they were said", seen == ["first", "second", "late"], f"({seen})")


def test_a_flood_nobody_reads_is_bounded_and_says_what_is_missing(monkeypatch):
    """Log lines past the room are dropped and counted where they are missing. A data record
    is what the run is for: it waits instead."""
    from beantester import clilog
    monkeypatch.setattr(clilog, "ROOM", 10)
    console, out = _Paused(), io.StringIO()
    log = CliLog(level=INFO, out=out, err=console)
    with log.in_background():
        log.info("line 0")
        check("the writer is stuck on the first", console.reached.wait(30))
        for n in range(1, 101):
            log.info(f"line {n}")
        check("the rest is bounded", len(log._background._waiting) == 10)
        record = _in_a_thread(lambda: log.data({}, "the record"))
        check("a record waits for room", not record.wait(0.3))
        console.gate.set()
        check("and gets it", record.wait(30))
        log.info("the last one")
    lines = "".join(console.text).splitlines()
    check("the first lines are there", lines[:11] == [f"[bean] line {n}" for n in range(11)],
          f"({lines[:12]})")
    check("then how many are not", "90 log line(s) are missing here" in lines[11], f"({lines[11:]})")
    check("then what came after", lines[12:] == ["[bean] the last one"], f"({lines[12:]})")
    check("the record is out", out.getvalue() == "the record\n", f"({out.getvalue()!r})")


def test_quiet_says_nothing_about_missing_lines(monkeypatch):
    """``-q`` hides the lines, so there is nothing missing to speak of."""
    from beantester import clilog
    monkeypatch.setattr(clilog, "ROOM", 1)
    console = _Paused()
    log = CliLog(level=ERROR, out=io.StringIO(), err=console)
    with log.in_background():
        log.error("one")
        console.reached.wait(30)
        for _ in range(5):
            log.info("hidden")
        console.gate.set()
    check("only the error", console.text == ["[bean] one\n"], f"({console.text})")


def test_a_line_that_cannot_be_written_does_not_silence_the_next(monkeypatch):
    """The writer is one thread for the whole run: dead, it would take every later line and
    leave a data record waiting for room for ever."""
    from beantester import crashlog
    monkeypatch.setattr(crashlog, "record", lambda *a, **k: None)
    out, err = io.StringIO(), io.StringIO()
    log = CliLog(out=out, err=err)
    real, broken = log._deliver, []

    def deliver(stream, line, file_line):
        if not broken:
            broken.append(line)
            raise MemoryError("the first one")
        real(stream, line, file_line)

    monkeypatch.setattr(log, "_deliver", deliver)
    with log.in_background():
        log.info("first")
        log.info("second")
    check("the second line is out", err.getvalue() == "[bean] second\n", f"({err.getvalue()!r})")


def test_a_line_said_after_the_session_is_written_at_once():
    """atexit and a worker that outlived its session still speak once the writer is gone."""
    log, out, err = make_log()
    with log.in_background():
        background = log._background
    background.finish()                                 # asked twice: close() after a Ctrl+C
    log.info("late")
    check("it is there", "late" in err.getvalue())
    log._background = background                        # the instant before it is taken off
    log.info("later")
    log.data({}, "a record")
    check("a finished writer takes nothing", "later" in err.getvalue() and "a record" in out.getvalue())
    log.close()
