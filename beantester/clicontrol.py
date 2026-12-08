"""``--mcp-session``: one command-line session, run for an AI assistant.

The MCP server (``mcp/sessions.py``) starts this program again with this flag and
three pipes for its standard streams. Nothing the model chose is on the command
line: the session's settings arrive on standard input instead, and so do the
commands that change it while it runs.

    first line   {"settings": {...}, "scenario": <scenario content> | null}
    then         {"op": "status" | "apply" | "reset" | "connections" | "report",
                  "id": n, ...}

Every answer is a record on standard output, among the command line's own NDJSON
records (``--format json`` is forced):

    {"event": "control", "id": n, "ok": true, ...}    or  "ok": false, "error": "..."
    {"event": "report", "report": {...}}              once, just before the summary

The end of standard input ends the session, as ``--stop-on-stdin-close`` does
(``StdinWatch``, the simplest control of the two: only that end matters).
However the server ends - closed by the assistant, killed, crashed - its end of
the pipe closes with it, so a session an assistant started cannot outlive it.

The settings are a config object, held to a ``--config`` file's rule
(``settings.settings_from_object``), and the scenario is its content
(``scenario.parse_scenario``) - never a path. A session with administrator rights
therefore reads nothing that a process without them could change between our
write and its read. The commands run on the main thread, between two passes of
the report loop, which is where the command line already drives the engine.
"""
import json
import os
import queue
import threading
from typing import Any, Callable, Optional, Tuple

from . import crashlog, exitcodes, scenario
from .repro import build_repro_report
from .settings import NOT_APPLIED_LIVE, apply_settings, settings_from_object, validate_settings

FLAG = "--mcp-session"

FIRST_LINE_SECONDS = 60.0          # the server writes it at once; this only ends a wait for none
FIRST_LINE_LIMIT = 4 * 1024 * 1024  # a scenario of 1000 steps is well under it
LINE_LIMIT = 64 * 1024             # a command; the longest is an "apply" with every setting
CONNECTIONS_LIMIT = 500
RESET_SECONDS = (0.5, 30.0)
ENDED = "the session has ended"

# Command-line options this mode refuses: the ones that name a file (nothing an
# assistant asked for may become a path, read or written by a process that may hold
# administrator rights) and the commands that do something other than a session.
REFUSED = ("config", "scenario", "save_config", "repro_out", "log_file", "print_config",
           "dry_run", "doctor", "cleanup_driver", "license", "install_desktop",
           "remove_desktop", "preset")

# The destination a narrowed capture took at START: the driver's filter holds it.
DESTINATION = ("dst_ip", "dst_port")


class StdinWatch:
    """``--stop-on-stdin-close``: the session ends when its standard input closes.

    The one stop every language can send. Node on Windows can only kill
    (TerminateProcess: the traffic comes back, but no summary is written), and
    Ctrl+Break reaches only a process that shares a console with the sender. It is
    also the dead man's switch a test helper needs: when the program that started
    the run dies, its end of the pipe closes with it, and the run ends at the next
    pass of the report loop instead of at ``--duration``.

    Only the END of the input matters. Whatever is written is read and dropped, so
    a parent that writes by mistake cannot fill the pipe and block on it.
    """

    def __init__(self, stream):
        try:
            self._fd = stream.fileno()
        except (AttributeError, OSError, ValueError) as exc:
            # None (a windowed run), or a stream with no descriptor behind it
            # (io.UnsupportedOperation is both an OSError and a ValueError).
            raise ValueError("--stop-on-stdin-close needs a standard input, "
                             "and this run has none") from exc
        self.closed = threading.Event()

    def start(self):
        threading.Thread(target=self._read, name="stdin-watch", daemon=True).start()

    def _read(self):
        try:
            while os.read(self._fd, 4096):
                pass
        except OSError as exc:      # a pipe that broke rather than closed: gone too
            crashlog.note(exc, "cli.stdin")
        self.closed.set()


class NoRequest(ValueError):
    """The first line never came, or is not the object it has to be."""


class BadScenario(ValueError):
    """The scenario in the first line is not one."""


class Refused(Exception):
    """This run cannot be a session: ``code`` is its exit code, the message says why."""

    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def refused_options(args) -> list:
    """The options of ``args`` this mode does not take, as they are typed."""
    return ["--" + name.replace("_", "-") for name in REFUSED if getattr(args, name, None)]


def request(raw: dict) -> Tuple[dict, Optional[scenario.Scenario]]:
    """``(settings, scenario)`` from the first line. ``ValueError`` for the settings,
    ``BadScenario`` for the scenario, each with the program's own sentence."""
    data = raw.get("settings", {})
    if not isinstance(data, dict):
        raise ValueError("the settings must be an object")
    s = settings_from_object(data)
    content = raw.get("scenario")
    if content is None:
        return s, None
    try:
        return s, scenario.parse_scenario(content)
    except ValueError as exc:
        raise BadScenario(str(exc)) from None


def open_request(args, stdin) -> Tuple["Channel", dict, Optional[scenario.Scenario]]:
    """The channel, reading, and the settings and scenario of its first line.
    ``Refused`` with the exit code the command line gives each kind of mistake."""
    refused = refused_options(args)
    if refused:
        raise Refused(exitcodes.USAGE, f"{FLAG} takes no {', '.join(refused)}: its "
                                       "settings arrive on standard input")
    try:
        channel = Channel(stdin)
        channel.start()
        settings, scen = request(channel.first())
    except NoRequest as exc:
        raise Refused(exitcodes.USAGE, str(exc)) from None
    except BadScenario as exc:
        raise Refused(exitcodes.SCENARIO, f"scenario error: {exc}") from None
    except ValueError as exc:
        raise Refused(exitcodes.CONFIG, str(exc)) from None
    return channel, settings, scen


class Channel:
    """Standard input, read on a thread of its own: the first line, the commands,
    and its end.

    Read by ``os.read`` on the descriptor, like ``StdinWatch``: only the end
    of input stops the session, and nothing written to the pipe can block us.
    ``closed`` is set at that end - ``cli._ended_without_the_clock`` asks it as it
    asks the stdin watch.
    """

    def __init__(self, stream) -> None:
        try:
            self._fd = stream.fileno()
        except (AttributeError, OSError, ValueError) as exc:
            raise NoRequest(f"{FLAG} needs a standard input, and this run has none") from exc
        self.closed = threading.Event()
        self._first: "queue.Queue[object]" = queue.Queue(maxsize=1)
        self._commands: "queue.SimpleQueue[dict]" = queue.SimpleQueue()
        self._waiting_first = True      # the reader thread's own state
        self._skipping = False

    def start(self) -> None:
        threading.Thread(target=self._read, name="mcp-session-input", daemon=True).start()

    def first(self, timeout: float = FIRST_LINE_SECONDS) -> dict:
        """The first line as an object; ``NoRequest`` when it is not one."""
        try:
            item = self._first.get(timeout=timeout)
        except queue.Empty:
            raise NoRequest(f"no settings arrived within {timeout:g} s") from None
        if isinstance(item, Exception):
            raise item
        return item  # type: ignore[return-value]

    # -- the reader thread ----------------------------------------------------- #
    def _read(self) -> None:
        buffer = bytearray()
        try:
            for chunk in iter(lambda: os.read(self._fd, 65536), b""):
                buffer += chunk
                self._lines(buffer)
                self._bound(buffer)
        except OSError as exc:      # a pipe that broke rather than closed: gone too
            crashlog.note(exc, "clicontrol.read")
        finally:
            if self._waiting_first:
                self._first.put(NoRequest("standard input closed before the settings came"))
            self.closed.set()

    def _lines(self, buffer: bytearray) -> None:
        """Hand on every whole line in ``buffer``, and cut it out."""
        while True:
            end = buffer.find(b"\n")
            if end < 0:
                return
            line = bytes(buffer[:end])
            del buffer[:end + 1]
            if self._skipping:          # the rest of a line that was too long
                self._skipping = False
            elif self._waiting_first:
                self._waiting_first = False
                self._deliver_first(line)
            else:
                self._command(line)

    def _bound(self, buffer: bytearray) -> None:
        """A line past its limit is dropped, and the rest of it skipped when it comes:
        what the other end writes cannot grow this process without end."""
        limit = FIRST_LINE_LIMIT if self._waiting_first else LINE_LIMIT
        if len(buffer) <= limit:
            return
        del buffer[:]
        self._skipping = True
        if self._waiting_first:
            self._waiting_first = False
            self._first.put(NoRequest(f"the first line is longer than {limit} bytes"))

    def _deliver_first(self, line: bytes) -> None:
        try:
            item: object = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError) as exc:
            item = NoRequest(f"the first line is not JSON: {exc}")
        if not isinstance(item, (dict, Exception)):
            item = NoRequest("the first line must be a JSON object")
        self._first.put(item)

    def _command(self, line: bytes) -> None:
        if not line.strip():
            return
        try:
            command = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError):
            command = None
        if not isinstance(command, dict):
            command = {"op": _NOT_A_COMMAND, "id": None}
        self._commands.put(command)

    # -- the main thread ------------------------------------------------------- #
    def serve(self, engine, cfg: dict, log, targeting: Callable[[Any], Any]) -> None:
        """Run the commands that arrived since the last pass, each answered at once."""
        while True:
            try:
                command = self._commands.get_nowait()
            except queue.Empty:
                return
            answer = {"event": "control", "id": command.get("id")}
            try:
                answer.update(ok=True, **_run(command, engine, cfg, log, targeting))
            except ValueError as exc:
                answer.update(ok=False, error=str(exc))
            except Exception as exc:        # a bug here must not end the session
                crashlog.note(exc, "clicontrol.serve")
                answer.update(ok=False, error=f"{type(exc).__name__}: {exc}")
            log.data(answer, "")

    def finish(self, engine, cfg: dict, log, connections=None) -> None:
        """The session is over: answer what is still waiting, then the report."""
        while True:
            try:
                command = self._commands.get_nowait()
            except queue.Empty:
                break
            log.data({"event": "control", "id": command.get("id"), "ok": False,
                      "error": ENDED}, "")
        try:
            report = build_repro_report(engine, cfg["settings"], connections)
        except Exception as exc:            # the summary still comes
            crashlog.note(exc, "clicontrol.report")
            return
        log.data({"event": "report", "report": report}, "")


_NOT_A_COMMAND = object()


def _run(command: dict, engine, cfg: dict, log, targeting) -> dict:
    op = command.get("op")
    if op is _NOT_A_COMMAND:
        raise ValueError("a command is one JSON object on one line")
    if op == "status":
        return _status(engine, targeting)
    if op == "apply":
        return _apply(command.get("settings"), engine, cfg, log)
    if op == "reset":
        return _reset(command.get("seconds"), engine)
    if op == "report":
        return {"report": build_repro_report(engine, cfg["settings"])}
    if op == "connections":
        limit = command.get("limit", 100)
        if not isinstance(limit, int) or isinstance(limit, bool) \
                or not 1 <= limit <= CONNECTIONS_LIMIT:
            raise ValueError(f"limit must be a whole number from 1 to {CONNECTIONS_LIMIT}")
        return {"connections": engine.connections_snapshot(limit=limit)}
    raise ValueError(f"no such command: {str(op)[:40]!r}")


def _status(engine, targeting) -> dict:
    state = targeting(engine)
    finished = getattr(engine, "scenario_finished", None)
    return {"running": bool(engine.is_running()), "time_left": engine.time_left(),
            "counters": engine.stats_snapshot(),
            "target": None if state is None else {"matched": state[0], "what": state[1]},
            "scenario_finished": bool(finished()) if callable(finished) else False}


def _apply(data, engine, cfg: dict, log) -> dict:
    """"Apply changes" for the session: the window's path (``gui/session_repro.apply``)."""
    if not isinstance(data, dict):
        raise ValueError("settings must be an object")
    s = settings_from_object(data)
    validate_settings(s, "en")
    fixed = list(NOT_APPLIED_LIVE)
    if engine.capture_narrowed():
        fixed += DESTINATION
    now = cfg["settings"]
    changed = sorted(key for key in fixed if s.get(key) != now.get(key))
    if changed:
        raise ValueError("these settings are taken only when a session starts: "
                         + ", ".join(changed))
    if cfg.get("simulate"):
        s["target"] = ""                # as at the start: a simulated run has no programs
    if not engine.rebase_scenario(s, log.info):
        apply_settings(engine, s, log.info)
    cfg["settings"] = s
    return {}


def _reset(seconds, engine) -> dict:
    low, high = RESET_SECONDS
    if not isinstance(seconds, (int, float)) or isinstance(seconds, bool) \
            or not low <= seconds <= high:
        raise ValueError(f"seconds must be a number from {low:g} to {high:g}")
    engine.reset_now(float(seconds))
    return {}
