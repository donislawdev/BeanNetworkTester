"""The sessions an assistant starts: a child process each, and what is known of it.

A session is this program again, as a command-line session with
``--mcp-session`` (``clicontrol.py``): its settings go in as the first line on its
standard input, its commands after them, and its records come back on its
standard output. Its log - the command line's ``[bean]`` lines - is its standard
error, kept here as the session's events, numbered so an assistant can ask for
what is new.

What stops a session, and why each is enough on its own:

* the end of its standard input. ``stop`` closes it; and when this server ends,
  however it ends, the pipe closes with it, so no session outlives the assistant;
* a stop the switches ask for: while a session of this server is alive, the
  person's state file is read once a second, and "run tests" off stops them all -
  the person's own emergency stop, which needs nothing from the assistant;
* a session still starting (a system dialog asking for root, a driver opening)
  is also ended outright: there is nothing yet to report from it.

Where it runs (``rights``): directly when this process may capture or when the
session only simulates; on Linux otherwise through ``sudo -n`` when that needs no
password, else through pkexec, whose dialog the person answers for each session.
On Windows a server without administrator rights starts no real session: UAC
cannot hand a pipe to the program it starts, and the window is the way in for
that case - a session of ``window.py``, which the open window runs. Both kinds
share ``Tracked`` (state, waiting, numbered events), so the tools of ``act.py``
work on either, and the ``Registry`` keeps both: one test at a time per
connection, whichever place it runs in.
"""
import collections
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
from typing import Any, Callable, Deque, Dict, List, NamedTuple, Optional, Tuple

from .. import capture_backend, clicontrol, crashlog, linuxenv, winenv
from . import gate, jobs
from .tools import clean_text

STARTING, RUNNING, ENDED = "starting", "running", "ended"
DIRECT, SUDO, PKEXEC = "direct", "sudo", "pkexec"
WINDOW = "window"           # the open window runs it (``window.py``)

START_WAIT_S = 20.0        # a start answers by then (Codex ends a call at 60 s)
STOP_WAIT_S = 10.0         # a stop waits this long for the summary, then kills
KILL_WAIT_S = 5.0
ANSWER_WAIT_S = 10.0       # a command the session does not answer by then fails
EVENT_LINES = 2000         # log lines kept per session
EVENT_LIMIT = 1000         # characters kept of one log line
KEPT_ENDED = 5             # ended sessions an assistant can still ask about
OUT_LINE_LIMIT = 16 * 1024 * 1024
WATCH_EVERY_S = 1.0
UNREADABLE_STOP_S = 5.0    # an unreadable state file stops sessions after this long
SUDO_CHECK_S = 10.0

# What pkexec answers when it did not run the program (``linuxenv.NOT_STARTED``).
_PKEXEC_WHY = {126: "the person declined the system's password dialog",
               127: "the system could not ask the person for root (no dialog agent, "
                    "or not allowed)"}

_CREATE_NO_WINDOW = 0x08000000      # a console child of a hidden server opens no window


class Rights(NamedTuple):
    how: str        # DIRECT, SUDO, PKEXEC, or "" when no real session can start here
    why: str        # for "": why not, said to the model


NOT_ELEVATED = ("This assistant app was not started as administrator, and a test in "
                "the background needs administrator rights on Windows. Ask the person "
                "to open the Bean Network Tester window, where your tests run while it "
                "is open, or to start the assistant app as administrator. simulate: true "
                "works without them.")


def _sudo_works(which=shutil.which) -> bool:
    sudo = which("sudo")
    if not sudo:
        return False
    env = dict(os.environ)
    linuxenv.restore_library_path(env)
    try:
        done = subprocess.run([sudo, "-n", "true"],      # noqa: S603 - fixed arguments
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                              stderr=subprocess.DEVNULL, env=env, timeout=SUDO_CHECK_S,
                              check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        crashlog.note(exc, "mcp.sudo")
        return False
    return done.returncode == 0


def rights(simulate: bool, probe_sudo: bool = True, environ=None,
           which=shutil.which, sudo_works: Callable[[], bool] = _sudo_works) -> Rights:
    """Where a session would run. ``probe_sudo`` False answers without starting
    ``sudo -n true`` (which a system may log), for ``get_status``."""
    environ = os.environ if environ is None else environ
    if simulate:
        return Rights(DIRECT, "")
    if sys.platform == "win32":
        return Rights(DIRECT, "") if winenv.is_admin() else Rights("", NOT_ELEVATED)
    if not linuxenv.is_linux():
        return Rights("", "Tests capture traffic on Windows and Linux only; "
                          "simulate: true works here.")
    if capture_backend.current().has_capture_rights():
        return Rights(DIRECT, "")
    if winenv.elevation_disabled():
        return Rights("", "A test needs root, and BEAN_NO_ELEVATE is set, so this "
                          "program asks for none. simulate: true works without it.")
    if not probe_sudo:
        return Rights(PKEXEC, "A test needs root: it runs through sudo when sudo needs "
                              "no password, otherwise the system asks the person to "
                              "confirm each test in its password dialog.")
    if sudo_works():
        return Rights(SUDO, "")
    if which("pkexec") and (environ.get("DISPLAY") or environ.get("WAYLAND_DISPLAY")):
        return Rights(PKEXEC, "The system asks the person to confirm the test in its "
                              "password dialog.")
    return Rights("", "A test needs root here: sudo asks for a password and there is "
                      "no desktop to show the system's dialog. The person can start the "
                      "assistant app as root or allow sudo without a password for this "
                      "program. simulate: true works without root.")


def child_command(simulate: bool, how: str, which=shutil.which) -> Tuple[List[str], Dict[str, str]]:
    """``(argv, environment)`` that start a session: this program again, the way this
    server was started, through sudo or pkexec when ``how`` says so."""
    argv = [clicontrol.FLAG] + (["--simulate"] if simulate else [])
    if how == PKEXEC:
        pkexec = which("pkexec") or "pkexec"
        env = linuxenv.pkexec_environment()
        command = linuxenv.relaunch_command(argv, pkexec,
                                            linuxenv._keeps_cwd(pkexec, env, linuxenv._run))
        if command is None:
            raise OSError("this way of running the program cannot be repeated through "
                          "pkexec (an older polkit without --keep-cwd)")
        return command, env
    program, args = winenv._relaunch_command(argv)
    env = dict(os.environ)
    if how == SUDO:
        linuxenv.restore_library_path(env)
        return [which("sudo") or "sudo", "-n", "--", program] + args, env
    return [program] + args, env


_HOME = os.path.expanduser("~")
_HOME_RX = (re.compile(re.escape(_HOME).replace(r"\\", r"[\\/]"),
                       re.IGNORECASE if sys.platform == "win32" else 0)
            if len(_HOME) > 3 else None)


def hide_home(text: str) -> str:
    """``text`` with the person's home folder written as "~": a driver's or Python's
    error can name a path under it, and the account name would reach the AI service."""
    return _HOME_RX.sub("~", text) if _HOME_RX is not None else text


class Gone(Exception):
    """The session ended, or did not answer, before a command came back.

    ``sent``: the command had gone out and the test still runs - it may have done
    what was asked, and no answer will say so."""

    def __init__(self, why: str, sent: bool = False) -> None:
        super().__init__(why)
        self.sent = sent


_CLOSE = object()       # the writer's last item: close the session's standard input


class Tracked:
    """What is known of one test, wherever it runs: its state, why it ended, its
    result and its numbered events. ``Session`` (a child process) and
    ``window.WindowSession`` (the open window) fill it in."""

    def __init__(self, sid: str, how: str, settings: dict, scenario: Any, simulate: bool,
                 log: Callable[[str], None], clock=time.monotonic):
        self.id = sid
        self.how = how
        self.settings = dict(settings)
        self.scenario = scenario
        self.simulate = simulate
        self.started_wall = time.strftime("%Y-%m-%d %H:%M:%S")
        self.state = STARTING
        self.summary: Optional[dict] = None
        self.report: Optional[dict] = None
        self.exit_code: Optional[int] = None
        self.why_ended = ""
        self.stop_asked = ""
        self._log = log
        self._clock = clock
        self._started = clock()
        self._ended: Optional[float] = None
        self._lock = threading.Lock()
        self.changed = threading.Condition(self._lock)
        self._events: Deque[Tuple[int, str]] = collections.deque(maxlen=EVENT_LINES)
        self._event_count = 0
        # One change at a time: two at once could reach the test in one order and
        # be kept here in the other, and ``settings`` would no longer be what it runs.
        self.updating = threading.Lock()

    @property
    def alive(self) -> bool:
        return self.state != ENDED

    def elapsed(self) -> float:
        end = self._ended if self._ended is not None else self._clock()
        return round(end - self._started, 1)

    # -- what each kind does its own way --------------------------------------- #
    def stop(self, reason: str) -> None:        # pragma: no cover - each kind has its own
        raise NotImplementedError

    def kill(self) -> None:                     # pragma: no cover
        raise NotImplementedError

    def ask(self, op: str, cancelled: Optional[threading.Event] = None,
            **fields: Any) -> dict:             # pragma: no cover
        raise NotImplementedError

    def wait_ended(self, timeout: float, cancelled: Optional[threading.Event] = None) -> bool:
        deadline = self._clock() + timeout
        with self._lock:
            while self.state != ENDED:
                left = deadline - self._clock()
                if left <= 0 or (cancelled is not None and cancelled.is_set()):
                    return False
                self.changed.wait(min(left, 0.2))
            return True

    def wait_started(self, timeout: float, cancelled: threading.Event,
                     tick: Callable[[float], None]) -> None:
        """Until the session runs or ends, ``timeout`` passes or the call is cancelled."""
        deadline = self._clock() + timeout
        while True:
            with self._lock:
                left = deadline - self._clock()
                if self.state != STARTING or cancelled.is_set() or left <= 0:
                    return
                self.changed.wait(min(left, 0.5))
            tick(self.elapsed())

    def event(self, text: str, server: bool = False) -> None:
        line = clean_text(hide_home(text), EVENT_LIMIT)
        if server:
            line = f"[server] {line}"
        with self._lock:
            self._event_count += 1
            self._events.append((self._event_count, line))

    def events_since(self, since: int, limit: int) -> Tuple[List[Tuple[int, str]], int, bool]:
        """``(lines after number since, the newest number, more waiting)``."""
        with self._lock:
            newer = [(n, line) for n, line in self._events if n > since]
            newest = self._event_count
        return newer[:limit], newest, len(newer) > limit


class Session(Tracked):
    """One child process and everything it has said."""

    def __init__(self, sid: str, process, how: str, settings: dict, scenario: Any,
                 simulate: bool, log: Callable[[str], None], clock=time.monotonic):
        super().__init__(sid, how, settings, scenario, simulate, log, clock)
        self.start_record: Optional[dict] = None
        self.sample: Optional[dict] = None
        self._process = process
        self._answers: Dict[int, Optional[dict]] = {}
        self._next_command = 0
        self._outbox: "queue.Queue[object]" = queue.Queue()
        self._readers: List[threading.Thread] = []

    # -- life ----------------------------------------------------------------- #
    def begin(self, first_line: dict) -> None:
        """Start the threads: the writer with the first line in its queue, the two
        readers, and the one that waits for the end."""
        self._outbox.put(first_line)
        for target, name in ((self._write, "in"), (self._read_out, "out"),
                             (self._read_err, "err")):
            thread = threading.Thread(target=target, name=f"mcp-{self.id}-{name}", daemon=True)
            thread.start()
            if name != "in":
                self._readers.append(thread)
        threading.Thread(target=self._wait, name=f"mcp-{self.id}-wait", daemon=True).start()

    def stop(self, reason: str) -> None:
        """Ask the session to end: close its input; end it outright while it is still
        starting. Returns at once - ``wait_ended`` waits."""
        with self._lock:
            if self.state == ENDED:
                return
            first = not self.stop_asked
            if first:
                self.stop_asked = reason
            starting = self.state == STARTING
        if first:
            self.event(f"stopping: {reason}", server=True)
            self._outbox.put(_CLOSE)
        if starting:
            self.kill()

    def kill(self) -> None:
        try:
            self._process.kill()
        except OSError as exc:      # pkexec's program runs as root: the closed pipe ends it
            crashlog.note(exc, "mcp.session.kill")

    # -- commands ------------------------------------------------------------- #
    def ask(self, op: str, cancelled: Optional[threading.Event] = None, **fields) -> dict:
        """Send one command and wait for its answer. ``Gone`` when the session ended
        or did not answer; ``ValueError`` with the session's own sentence when it
        refused."""
        with self._lock:
            if self.state != RUNNING:
                raise Gone("the session is not running" if self.state == STARTING
                           else "the session has ended")
            self._next_command += 1
            number = self._next_command
            self._answers[number] = None
        self._outbox.put(dict(fields, op=op, id=number))
        try:
            answer = self._answer(number, cancelled)
        finally:
            with self._lock:
                self._answers.pop(number, None)
        if not answer.get("ok"):
            raise ValueError(str(answer.get("error") or "the session refused"))
        return answer

    def _answer(self, number: int, cancelled: Optional[threading.Event]) -> dict:
        """Answer ``number`` once it comes; ``Gone`` when it will not."""
        deadline = self._clock() + ANSWER_WAIT_S
        with self._lock:
            while self._answers.get(number) is None:
                left = deadline - self._clock()
                why = ("the session has ended" if self.state == ENDED
                       else "cancelled" if cancelled is not None and cancelled.is_set()
                       else f"the session did not answer within {ANSWER_WAIT_S:g} s"
                       if left <= 0 else "")
                if why:
                    raise Gone(why, sent=self.state != ENDED)
                self.changed.wait(min(left, 0.2))
            return self._answers[number] or {}

    # -- the threads ---------------------------------------------------------- #
    def _write(self) -> None:
        stream = self._process.stdin
        try:
            while True:
                item = self._outbox.get()
                if item is _CLOSE:
                    break
                stream.write((json.dumps(item, ensure_ascii=True) + "\n").encode("ascii"))
                stream.flush()
        except (OSError, ValueError) as exc:     # the session ended under the write
            crashlog.note(exc, "mcp.session.write")
        finally:
            try:
                stream.close()
            except (OSError, ValueError) as exc:
                crashlog.note(exc, "mcp.session.close")

    def _read_out(self) -> None:
        stream = self._process.stdout
        try:
            for line in iter(lambda: stream.readline(OUT_LINE_LIMIT), b""):
                if line.endswith(b"\n") or len(line) < OUT_LINE_LIMIT:
                    self._record(line)
                else:
                    self._skip_rest(stream)
        except (OSError, ValueError) as exc:
            crashlog.note(exc, "mcp.session.out")

    def _skip_rest(self, stream) -> None:
        """The rest of a record too long to keep, read and dropped."""
        line = stream.readline(OUT_LINE_LIMIT)
        while line and not line.endswith(b"\n"):
            line = stream.readline(OUT_LINE_LIMIT)
        self.event("the session wrote a record too long to keep", server=True)

    def _record(self, line: bytes) -> None:
        try:
            record = json.loads(line.decode("utf-8", "replace"))
        except ValueError:
            record = None
        if not isinstance(record, dict):
            if line.strip():
                self.event(line.decode("utf-8", "replace").rstrip())
            return
        kind = record.get("event")
        with self._lock:
            if kind == "start":
                self.start_record = record
                if self.state == STARTING:
                    self.state = RUNNING
            elif kind == "sample":
                self.sample = record
            elif kind == "control":
                number = record.get("id")
                if number in self._answers:
                    self._answers[number] = record
            elif kind == "report":
                self.report = record.get("report")
            elif kind == "summary":
                self.summary = record
            self.changed.notify_all()
        if kind == "start":
            self.event("running", server=True)

    def _read_err(self) -> None:
        stream = self._process.stderr
        try:
            for raw in iter(lambda: stream.readline(EVENT_LIMIT * 4), b""):
                text = raw.decode("utf-8", "replace").rstrip("\r\n")
                if text.strip():
                    self.event(text)
        except (OSError, ValueError) as exc:
            crashlog.note(exc, "mcp.session.err")

    def _wait(self) -> None:
        code = self._process.wait()
        for reader in self._readers:     # what it said before it ended, all of it
            reader.join(2.0)
        # A session that ended by itself (its duration, its scenario, a fault) was
        # never stopped: its writer still waited on the queue, holding the input
        # pipe, the thread and this object for the life of the connection.
        self._outbox.put(_CLOSE)
        streams = (self._process.stdout, self._process.stderr)   # begin() reads both
        for reader, stream in zip(self._readers, streams, strict=True):
            if not reader.is_alive():   # one still reading holds the stream's own lock
                try:
                    stream.close()
                except (OSError, ValueError) as exc:
                    crashlog.note(exc, "mcp.session.close")
        with self._lock:
            self.exit_code = code
            self._ended = self._clock()
            self.why_ended = self._why(code)
            self.state = ENDED
            self.changed.notify_all()
        self.event(f"ended: {self.why_ended}", server=True)
        self._log(f"session {self.id} ended: {self.why_ended}")

    def _why(self, code: int) -> str:
        if self.how == PKEXEC and self.start_record is None and code in _PKEXEC_WHY:
            return _PKEXEC_WHY[code]
        reason = (self.summary or {}).get("stop_reason")
        said = {"duration": "its duration ran out", "scenario_done": "its scenario ended",
                "stdin": self.stop_asked or "stopped",
                "fault": "a fault stopped it - its events say why"}.get(str(reason))
        if said:
            return said
        if self.stop_asked:
            return self.stop_asked
        if self.summary is not None:
            return f"it ended ({reason})"
        return f"the program exited with code {code} before it said why - its events may"


class Registry:
    """The sessions of one assistant connection (one ``Server``), both kinds, and its
    checks that run in the background (``jobs``), which the same switch watcher stops.

    ``window`` is this connection's link to the open window (``window.WindowLink``),
    or None where there is none: it starts the window's sessions, and it closes
    with the registry, which stops the test this connection runs there."""

    def __init__(self, read_levels: Callable[[], gate.Levels] = gate.read_levels,
                 log: Callable[[str], None] = lambda line: None,
                 spawn: Optional[Callable[..., Any]] = None,
                 command: Callable[[bool, str], Tuple[List[str], Dict[str, str]]] = child_command,
                 clock: Callable[[], float] = time.monotonic,
                 watch_every: float = WATCH_EVERY_S, window: Any = None):
        self._read_levels = read_levels
        self._log = log
        self._spawn = spawn
        self._command = command
        self._clock = clock
        self._watch_every = watch_every
        self.window = window
        self._sessions: "collections.OrderedDict[str, Tracked]" = collections.OrderedDict()
        self._next = 0
        self._next_window = 0
        self._lock = threading.Lock()
        self._closed = False
        self._starting = False
        self._watching = False
        # The checks this connection runs in the background (ping, scans): the same
        # watcher stops them when a switch goes off, and they end with the connection.
        self.jobs = jobs.Jobs(log, clock, on_start=self._watch_switches)
        self._mark: Optional[Tuple[int, str, str]] = None
        self._marked: Optional[Tracked] = None

    def get(self, sid: Optional[str]) -> Tracked:
        """The session ``sid`` names; without one, the newest. ``KeyError`` when none."""
        with self._lock:
            if not sid:
                if not self._sessions:
                    raise KeyError("no session has been started on this connection")
                return next(reversed(self._sessions.values()))
            if sid not in self._sessions:
                known = ", ".join(self._sessions) or "none"
                raise KeyError(f"there is no session {clean_text(sid, 20)!r} "
                               f"(this connection's sessions: {known})")
            return self._sessions[sid]

    def live(self) -> Optional[Tracked]:
        """The session still starting or running, if any - a window session that
        ended a moment ago asks the window first, so it is not taken for live."""
        with self._lock:
            running = next((s for s in self._sessions.values() if s.alive), None)
        refresh = getattr(running, "refresh", None)
        if running is not None and callable(refresh):
            refresh()
            return running if running.alive else None
        return running

    def _reserve(self) -> None:
        """The one start that may begin now; ``RuntimeError`` naming why not."""
        with self._lock:
            if self._closed:
                raise RuntimeError("the connection is closing")
            running = next((s for s in self._sessions.values() if s.alive), None)
            if running is not None:
                raise RuntimeError(f"session {running.id} is still {running.state}: one "
                                   "test at a time - stop it first, or change it with "
                                   "update_session")
            if self._starting:
                raise RuntimeError("another session is starting this moment")
            self._starting = True

    def _register(self, session: Tracked) -> None:
        with self._lock:
            self._sessions[session.id] = session
            self._forget_old()
            closed = self._closed
        place = "simulated" if session.simulate else session.how
        self._log(f"session {session.id} started ({place})")
        self._watch_switches()
        if closed:                      # the connection closed while it was launched
            session.stop("the assistant closed the connection")

    def _watch_switches(self) -> None:
        """Start the switch watcher unless it runs: a session or a job began."""
        with self._lock:
            if self._watching:
                return
            self._watching = True
        threading.Thread(target=self._watch, name="mcp-switch-watch", daemon=True).start()

    # -- the moments a ping is cut at --------------------------------------------- #
    def note_mark(self, kind: str, session: Tracked, words: str) -> None:
        """This connection's test started (START) or was changed (CHANGE): a moment
        the ping tool cuts its run at, as the Tools tab's Ping cuts at the engine's
        ``session_mark``. ``words`` say what the test does from then on."""
        with self._lock:
            number = self._mark[0] + 1 if self._mark else 1
            self._mark, self._marked = (number, kind, words), session

    def mark(self) -> Optional[Tuple[int, str, str]]:
        """``(number, kind, words)`` of the last such moment, None before the first.
        A test that has ended since is a STOP, noticed here: a ping asks before each
        request and at each answer, which is when it matters."""
        with self._lock:
            if (self._mark is not None and self._mark[1] != "STOP"
                    and self._marked is not None and not self._marked.alive):
                self._mark = (self._mark[0] + 1, "STOP", "")
            return self._mark

    def start(self, settings: dict, scenario: Any, simulate: bool, how: str) -> Session:
        """Start a session; ``RuntimeError`` naming why it could not."""
        self._reserve()
        try:            # "starting" until it is registered: no second start slips in
            process = self._launch(simulate, how)
            with self._lock:
                self._next += 1
                sid = f"s{self._next}"
            session = Session(sid, process, how, settings, scenario, simulate, self._log,
                              self._clock)
            session.event(f"started ({'simulated' if simulate else how})", server=True)
            session.begin({"settings": settings, "scenario": scenario})
            self._register(session)
        finally:
            with self._lock:
                self._starting = False
        return session

    def start_window(self, settings: dict, scenario: Any) -> Tracked:
        """Ask the open window to run a session. ``RuntimeError`` when it cannot be
        asked, ``ValueError`` with the window's own reason when it refused."""
        if self.window is None:
            raise RuntimeError("this server has no window channel")
        self._reserve()
        try:
            with self._lock:
                self._next_window += 1
                sid = f"w{self._next_window}"
            session = self.window.start(sid, settings, scenario, self._log, self._clock)
            self._register(session)
        finally:
            with self._lock:
                self._starting = False
        return session

    def _launch(self, simulate: bool, how: str):
        """The child process (``RuntimeError`` when it cannot start). Outside the lock:
        asking pkexec what it supports can take seconds."""
        try:
            argv, env = self._command(simulate, how)
            kwargs: Dict[str, Any] = dict(stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                          stderr=subprocess.PIPE, env=env, bufsize=0)
            if sys.platform == "win32":
                kwargs["creationflags"] = _CREATE_NO_WINDOW
            if self._spawn is not None:         # a test's stand-in child
                return self._spawn(argv, **kwargs)
            return subprocess.Popen(argv, **kwargs)     # noqa: S603 - argv is ours
        except OSError as exc:
            raise RuntimeError("the session could not be started: "
                               f"{hide_home(gate.reason(exc))}") from None

    def _forget_old(self) -> None:
        ended = [sid for sid, s in self._sessions.items() if not s.alive]
        for sid in ended[:max(0, len(ended) - KEPT_ENDED)]:
            del self._sessions[sid]

    def stop_all(self, reason: str) -> None:
        with self._lock:
            sessions = [s for s in self._sessions.values() if s.alive]
        for session in sessions:
            session.stop(reason)

    def close(self) -> None:
        """The connection ends: every session it started stops (without waiting - the
        closed pipes would end them even if this did nothing, and the window stops
        the test of a connection that closed)."""
        with self._lock:
            self._closed = True
        self.stop_all("the assistant closed the connection")
        self.jobs.close()
        if self.window is not None:
            self.window.close()

    def _busy(self) -> bool:
        with self._lock:
            sessions = any(s.alive for s in self._sessions.values())
        return sessions or self.jobs.running()

    def _watch(self) -> None:
        """While a session or a job lives: the person's switches, once a second."""
        unreadable_since: Optional[float] = None
        while True:
            time.sleep(self._watch_every)
            if not self._busy():
                with self._lock:
                    self._watching = False
                # A job started between the look and the flag found it still set and
                # started no watcher: look once more, now that the next start will.
                if self._busy():
                    self._watch_switches()
                return
            levels = self._read_levels()
            if levels.problem:
                if unreadable_since is None:
                    unreadable_since = self._clock()
                if self._clock() - unreadable_since < UNREADABLE_STOP_S:
                    continue
                reason = f"the person's settings could not be read ({levels.problem})"
            elif levels.act:
                unreadable_since = None
                continue
            elif levels.read:
                reason = ("the person turned off running tests in Bean Network Tester's "
                          "Settings")
                self._log(f"stopping every session and network check: {reason}")
                self.stop_all(reason)
                self.jobs.stop_level(gate.ACT, reason)
                continue
            else:
                reason = ("the person turned off AI assistants in Bean Network Tester's "
                          "Settings")
            self._log(f"stopping every session and check: {reason}")
            self.stop_all(reason)
            self.jobs.stop_level(None, reason)
