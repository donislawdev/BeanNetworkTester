"""Which request goes where: the reader loop, the workers, cancelling, the limits.

One thread reads. Cheap requests (``server/discover``, ``tools/list``, ``ping``,
``initialize``, the prompts) are answered on that thread, in order. A tool call runs on a
worker thread of its own, so a long call never holds up a ping or a cancel; at
most ``MAX_CALLS`` run at once. Workers are daemon threads on purpose: when the
client closes our standard input the process must end, and a worker still
inside a call must not keep it alive (``ThreadPoolExecutor``'s threads would).

Every request is checked against the switches first (``gate.py``), so nothing
an assistant asks for happens while "read and plan" is off - and since the file
is read again each time, turning a switch off stops the very next call.

Every request is written to standard error, one line each: clients keep that
stream in their own log, which makes it the audit trail of what an assistant
asked for. Nothing is sent anywhere else. The lines are written by a thread of
their own (``AuditLog``), so a client that stops reading that stream never
stops the server.
"""
import queue
import signal
import sys
import threading
import time
import traceback
from typing import Any, Callable, Dict, List, NoReturn, Optional

from .. import appinfo, crashlog, exitcodes, i18n, localchannel
from . import catalogue, gate, protocol, sessions, tools, window, wire
from .protocol import RpcError

MAX_CALLS = 4            # tool calls running at once
# The request budget: a burst of ``BURST`` and ``RATE`` more each second. A model
# makes a few calls a minute; this is only ever met by a client stuck in a loop.
RATE = 10.0
BURST = 30.0
DRAIN_SECONDS = 1.0      # at the end of input, how long running calls get to answer
LOG_LINES = 1000         # audit lines that may wait for a client reading its log slowly
LOG_FLUSH_SECONDS = 0.2  # at the end, how long the waiting lines get to be written
PROGRESS_GAP = 0.5       # seconds between two progress notifications of one request

_LOG_PREFIX = "bean-mcp"


class _Budget:
    """A token bucket. Used from the reader thread only, so it takes no lock."""

    def __init__(self, rate: float, burst: float, clock: Callable[[], float]):
        self._rate = rate
        self._burst = burst
        self._clock = clock
        self._tokens = burst
        self._last = clock()

    def take(self) -> bool:
        now = self._clock()
        self._tokens = min(self._burst, self._tokens + (now - self._last) * self._rate)
        self._last = now
        if self._tokens >= 1.0:
            self._tokens -= 1.0
            return True
        return False


def _stamped(line: str) -> str:
    return f"{time.strftime('%H:%M:%S')} {_LOG_PREFIX}: {line}\n"


def _stderr_write(text: str) -> None:
    stream = sys.stderr
    if stream is None:
        return
    # A client that closed our standard error must not stop the server.
    with crashlog.quiet("mcp.log"):
        stream.write(text)
        stream.flush()


def _stderr_log(line: str) -> None:
    _stderr_write(_stamped(line))


class AuditLog:
    """The audit lines, written to standard error by a thread of their own.

    The specification lets a client ignore our standard error, and one that never
    reads the pipe fills its buffer (64 KiB) in a few hundred lines; from then on
    every write waits. Written from the reader thread, that wait would stop the
    server answering anything, a cancel included. So a line is stamped and queued,
    never written by the thread that logs it. When ``LOG_LINES`` are already
    waiting, a new line is counted and dropped, and the count is written ahead of
    the next line that gets through.
    """

    def __init__(self, write: Callable[[str], None] = _stderr_write, size: int = LOG_LINES):
        self._write = write
        self._lines: "queue.Queue[object]" = queue.Queue(maxsize=size)
        self._dropped = 0
        self._lock = threading.Lock()
        threading.Thread(target=self._run, name="mcp-log", daemon=True).start()

    def __call__(self, line: str) -> None:
        try:
            self._lines.put_nowait(_stamped(line))
        except queue.Full:
            with self._lock:
                self._dropped += 1

    def _run(self) -> None:
        while True:
            item = self._lines.get()
            if isinstance(item, threading.Event):        # flush(): everything before it is out
                item.set()
                continue
            with self._lock:
                dropped, self._dropped = self._dropped, 0
            if dropped:
                self._write(_stamped(f"{dropped} log lines were dropped: the assistant app "
                                     "was not reading this log"))
            self._write(str(item))

    def flush(self, timeout: float) -> bool:
        """Wait up to ``timeout`` for the queued lines to be written; True when they were."""
        done = threading.Event()
        try:
            self._lines.put(done, timeout=timeout)
        except queue.Full:
            return False
        return done.wait(timeout)


class _Progress:
    """``notifications/progress`` for one request that asked for them.

    At most one every ``PROGRESS_GAP`` seconds, the value always rising, and none
    once the answer is on its way (``finish``) - the three rules of the
    specification's "Progress" page. A tool calls it as often as it likes.
    """

    def __init__(self, send: Callable[[dict], None], token: protocol.RequestId,
                 clock: Callable[[], float]):
        self._send = send
        self._token = token
        self._clock = clock
        self._lock = threading.Lock()
        self._sent_at: Optional[float] = None
        self._value: Optional[float] = None
        self._done = False

    def __call__(self, done: float, total: Optional[float] = None, message: str = "") -> None:
        with self._lock:
            now = self._clock()
            if self._done or (self._value is not None and done <= self._value):
                return
            if self._sent_at is not None and now - self._sent_at < PROGRESS_GAP:
                return
            self._sent_at, self._value = now, done
            params: dict = {"progressToken": self._token, "progress": done}
            if total is not None:
                params["total"] = total
            if message:
                params["message"] = message
            self._send({"jsonrpc": "2.0", "method": "notifications/progress", "params": params})

    def finish(self) -> None:
        with self._lock:
            self._done = True


class Server:
    """One assistant's connection, from the first line read to the end of input."""

    def __init__(self, link: wire.Wire,
                 read_levels: Callable[[], gate.Levels] = gate.read_levels,
                 clock: Callable[[], float] = time.monotonic,
                 log: Callable[[str], None] = _stderr_log,
                 window_link: Any = None):
        """``window_link``: the connection to the open window (``window.WindowLink``);
        None - every test's default - reaches no window, so no test can start one
        in a window that happens to be open on the machine running it."""
        self._wire = link
        self._read_levels = read_levels
        self._clock = clock
        self._log = log
        self._budget = _Budget(RATE, BURST, clock)
        self._legacy: Optional[str] = None       # the version ``initialize`` agreed on
        self._client = ""
        self._calls: Dict[protocol.RequestId, threading.Event] = {}
        self._lock = threading.Lock()
        self._idle = threading.Condition(self._lock)     # notified when a call ends
        self._told_off = False
        self._throttled = False
        # Run once when the connection ends, newest first. The sessions an
        # assistant starts register their stop here, so they end with it.
        self.on_close: List[Callable[[], None]] = []
        self.sessions = sessions.Registry(read_levels=read_levels, log=log,
                                          window=window_link)
        self.on_close.append(self.sessions.close)
        self.server_info = {"name": appinfo.TOOL_ID, "title": appinfo.APP_NAME,
                            "version": appinfo.__version__}

    # -- the loop -------------------------------------------------------- #
    def run(self) -> int:
        self._log(f"started, version {appinfo.__version__}; it reads requests until "
                  "the assistant closes the connection")
        try:
            while not self._wire.closed:
                try:
                    line = self._wire.read_line()
                except wire.Oversize:
                    self._refuse_line(protocol.BadMessage(
                        protocol.INVALID_REQUEST,
                        f"a message longer than {wire.MAX_LINE} bytes is not read"))
                    continue
                except OSError as exc:
                    self._log(f"reading stopped: {exc}")
                    break
                if line is None:
                    self._drain(DRAIN_SECONDS)
                    break
                if line.strip():
                    self.handle_line(line)
        finally:
            self.close()
        return exitcodes.OK

    def _drain(self, seconds: float) -> None:
        """At the end of input, give running calls a moment to answer.

        A client that pipes its requests in and then closes its end still reads
        what comes back; without this the process ended under a call that was a
        few milliseconds from its answer. Short, because a client that closes
        the pipe to STOP us is about to kill the process (Claude Code on Windows
        after 300 ms), and the close hooks have to run before that.
        """
        with self._idle:
            if self._calls:
                self._idle.wait_for(lambda: not self._calls, timeout=seconds)

    def close(self) -> None:
        """Run the close hooks once each, then forget them."""
        hooks, self.on_close = self.on_close, []
        for hook in reversed(hooks):
            try:
                hook()
            except Exception as exc:     # one failing hook must not skip the rest
                crashlog.note(exc, "mcp.close")
                self._log(f"a close step failed: {type(exc).__name__}: {exc}")
        self._log("connection closed")

    def handle_line(self, line: bytes) -> None:
        try:
            message = protocol.classify(wire.decode(line))
        except protocol.BadMessage as exc:
            self._refuse_line(exc)
            return
        except ValueError as exc:
            self._refuse_line(protocol.BadMessage(protocol.PARSE_ERROR,
                                                  f"not a JSON message: {exc}"))
            return
        if message.kind == protocol.RESPONSE:
            # This server sends no requests, so there is nothing to match it to.
            self._log("ignored an answer to a request this server never sent")
        elif message.kind == protocol.NOTIFICATION:
            self._notification(message)
        else:
            self._request(message)

    def _refuse_line(self, error: protocol.BadMessage) -> None:
        if self._spend():
            self._log(f"refused a message: {error.message}")
            self._send(protocol.error_answer(error.request_id, error, self._legacy or ""))

    def _spend(self) -> bool:
        """One unit of the request budget; says so once when it runs out."""
        if self._budget.take():
            self._throttled = False
            return True
        if not self._throttled:
            self._throttled = True
            self._log("too many requests: refusing until the client slows down")
        return False

    def _send(self, message: dict) -> None:
        if not self._wire.send(message):
            self._log("the assistant stopped reading; closing")

    # -- notifications --------------------------------------------------- #
    def _notification(self, message: protocol.Message) -> None:
        if message.method != "notifications/cancelled":
            return                      # notifications/initialized and the rest: nothing to do
        request_id = message.params.get("requestId")
        if not protocol.is_id(request_id):
            return
        with self._lock:
            cancelled = self._calls.get(request_id)
        if cancelled is not None:
            cancelled.set()
            self._log(f"request {tools.clean_text(request_id, 40)} cancelled by the assistant")

    # -- requests -------------------------------------------------------- #
    def _request(self, message: protocol.Message) -> None:
        request_id = message.id
        if request_id is None:       # unreachable: ``classify`` makes a REQUEST only with an id
            return
        if not self._spend():
            self._send(protocol.error_answer(request_id, RpcError(
                protocol.BUSY, "too many requests: wait a moment and try again")))
            return
        with self._lock:
            in_use = request_id in self._calls
        try:
            if in_use:
                raise RpcError(protocol.INVALID_REQUEST,
                               "this id belongs to a request that has not been answered yet")
            self._serve(message, request_id)
        except RpcError as exc:
            self._log(f"{tools.clean_text(message.method, 60)}: refused "
                      f"({exc.code}) {tools.clean_text(exc.message, 160)}")
            self._send(protocol.error_answer(request_id, exc))

    def _version(self, message: protocol.Message) -> str:
        """The version this request is served by (``RpcError`` when there is none)."""
        if protocol.wants_modern(message.params):
            version = protocol.check_modern(message.params)
            self._note_client(message.params.get(protocol.META, {}).get(protocol.META_CLIENT))
            return version
        if self._legacy is not None:
            return self._legacy
        return protocol.check_modern(message.params)    # raises: says what is missing

    def _note_client(self, info) -> None:
        if not isinstance(info, dict):
            return
        name = tools.clean_text(f"{info.get('name', '?')} {info.get('version', '')}".strip(), 80)
        if name != self._client:
            self._client = name
            self._log(f"client: {name}")

    def _serve(self, message: protocol.Message, request_id: protocol.RequestId) -> None:
        method, params = message.method, message.params
        if method == "ping":
            # Answered before anything else, the switches included: it carries no
            # data, and the legacy lifecycle allows it before ``initialize``.
            version = protocol.check_modern(params) if protocol.wants_modern(params) \
                else (self._legacy or "")
            self._send(protocol.answer(request_id, protocol.complete({}, version, self.server_info)))
            return
        if method == "initialize":
            version = protocol.legacy_version(params)
            self._note_client(params.get("clientInfo"))
        else:
            version = self._version(message)
        levels = self._read_levels()
        if not levels.read:
            self._refuse_off(levels)
        self._told_off = False
        if method == "initialize":
            if self._legacy is None:
                self._log(f"legacy protocol {version}")
            self._legacy = version
            result = {"protocolVersion": version, "capabilities": self._capabilities(),
                      "serverInfo": self.server_info, "instructions": catalogue.INSTRUCTIONS}
        elif method == "server/discover":
            result = {"supportedVersions": list(protocol.SUPPORTED),
                      "capabilities": self._capabilities(),
                      "instructions": catalogue.INSTRUCTIONS}
        elif method in _LISTS:
            if params.get("cursor") is not None:
                raise RpcError(protocol.INVALID_PARAMS, "this server sends the whole list "
                               "in one answer, so there is no cursor to continue from")
            result = _LISTS[method]()
        elif method == "prompts/get":
            result = _prompt(params)
        elif method == "tools/call":
            self._call(request_id, version, params, levels)
            return
        else:
            raise RpcError(protocol.METHOD_NOT_FOUND,
                           f"this server has no method {tools.clean_text(method, 60)!r}")
        cacheable = method == "server/discover" or method in _LISTS
        self._log(f"{method}: answered")
        self._send(protocol.answer(request_id, protocol.complete(
            result, version, self.server_info, cacheable=cacheable)))

    @staticmethod
    def _capabilities() -> dict:
        return {"tools": {"listChanged": False}, "prompts": {"listChanged": False}}

    def _refuse_off(self, levels: gate.Levels) -> NoReturn:
        """Every request while "read and plan" is off: an error naming the switch."""
        text = gate.refusal(levels, gate.READ)
        if not self._told_off:
            self._told_off = True
            self._log("refusing every request: the person has not turned on "
                      f"{gate.READ!r} in Settings"
                      + (f" ({levels.problem})" if levels.problem else ""))
        data = {"switch": gate.READ}
        if levels.problem:
            data["problem"] = tools.clean_text(levels.problem, 300)
        raise RpcError(protocol.TURNED_OFF, text, data)

    # -- tool calls ------------------------------------------------------ #
    def _call(self, request_id, version: str, params: dict, levels: gate.Levels) -> None:
        name = params.get("name")
        if not isinstance(name, str) or name not in catalogue.BY_NAME:
            raise RpcError(protocol.INVALID_PARAMS,
                           f"there is no tool {tools.clean_text(name, 60)!r}; "
                           "tools/list names every tool")
        tool = catalogue.BY_NAME[name]
        arguments = params.get("arguments", {})
        if arguments is None:
            arguments = {}
        problem = tools.check(tool.input_schema, arguments)
        if problem is None and tool.level == gate.ACT and not levels.act:
            problem = gate.refusal(levels, gate.ACT)
        if problem is not None:
            # A result, not a protocol error: the model reads it and can put it right.
            self._log(f"tools/call {name}: refused, {tools.clean_text(problem, 160)}")
            self._send(protocol.answer(request_id, protocol.complete(
                tools.failed(problem), version, self.server_info)))
            return
        arguments = tools.whole_numbers(tool.input_schema, arguments)
        with self._lock:
            if len(self._calls) >= MAX_CALLS:
                raise RpcError(protocol.BUSY, f"{MAX_CALLS} tool calls are already running: "
                               "wait for one to finish")
            cancelled = threading.Event()
            self._calls[request_id] = cancelled
        call = tools.Call(levels, cancelled, self._client, self._progress_for(params),
                          self.sessions)
        worker = threading.Thread(target=self._run_call, name=f"mcp-{name}", daemon=True,
                                  args=(request_id, version, tool, arguments, call))
        worker.start()

    def _progress_for(self, params: dict) -> tools.Progress:
        """The request's progress reporter: a real one when it carries a token."""
        meta = params.get(protocol.META)
        token = meta.get("progressToken") if isinstance(meta, dict) else None
        if not protocol.is_id(token):
            return tools.no_progress
        return _Progress(self._send, token, self._clock)

    def _run_call(self, request_id, version: str, tool: tools.Tool,
                  arguments: dict, call: tools.Call) -> None:
        # The id stays registered until the answer is WRITTEN, not just computed:
        # until then the id is still in use, the call still counts towards
        # MAX_CALLS, and the drain at the end of input still waits for it - released
        # earlier, the process could end between the result and the write.
        try:
            self._finish_call(request_id, version, tool, arguments, call)
        finally:
            with self._idle:
                self._calls.pop(request_id, None)
                self._idle.notify_all()

    def _finish_call(self, request_id, version: str, tool: tools.Tool,
                     arguments: dict, call: tools.Call) -> None:
        started = self._clock()
        error: Optional[RpcError] = None
        result: dict = {}
        try:
            result = tool.handler(arguments, call)
        except Exception as exc:
            crashlog.note(exc, f"mcp.{tool.name}")
            self._log(f"tools/call {tool.name}: failed\n{traceback.format_exc().rstrip()}")
            error = RpcError(protocol.INTERNAL_ERROR, f"the tool {tool.name} failed inside "
                             "Bean Network Tester; the server's log says why")
        took = int((self._clock() - started) * 1000)
        finish = getattr(call.progress, "finish", None)
        if finish is not None:
            finish()                    # no progress once the answer is on its way
        if call.cancelled.is_set():
            self._log(f"tools/call {tool.name}: cancelled, nothing sent ({took} ms)")
            return
        if error is not None:
            self._send(protocol.error_answer(request_id, error))
            return
        outcome = "error result" if result.get("isError") else "answered"
        self._log(f"tools/call {tool.name}: {outcome} ({took} ms)")
        self._send(protocol.answer(request_id, protocol.complete(
            result, version, self.server_info)))


def _prompt(params: dict) -> dict:
    """``prompts/get``: the template filled in, or -32602 saying what is wrong."""
    name = params.get("name")
    arguments = params.get("arguments") or {}
    if not isinstance(name, str) or name not in catalogue.PROMPTS_BY_NAME:
        raise RpcError(protocol.INVALID_PARAMS, f"there is no prompt "
                       f"{tools.clean_text(name, 60)!r}; prompts/list names every prompt")
    if not isinstance(arguments, dict):
        raise RpcError(protocol.INVALID_PARAMS, "prompt arguments must be an object")
    try:
        return catalogue.render(name, arguments)
    except ValueError as exc:
        raise RpcError(protocol.INVALID_PARAMS, str(exc)) from None


# The lists a client asks for, each sent whole: none is long enough to page.
_LISTS: Dict[str, Callable[[], dict]] = {
    "tools/list": lambda: {"tools": catalogue.listing()},
    "prompts/list": lambda: {"prompts": catalogue.prompt_listing()},
}


def _stop_on_signal(signum, frame):
    raise KeyboardInterrupt


def serve() -> int:
    """Take the standard streams and serve until the assistant closes them."""
    try:
        reader, writer = wire.claim_streams()
    except OSError as exc:
        _stderr_log(f"cannot start: the standard input and output are not usable ({exc})")
        return exitcodes.RUNTIME
    # What the program says to the model is the command line's English
    # (convention 3): the product's own messages read the process's language.
    i18n.set_language(tools.LANGUAGE)
    if hasattr(signal, "SIGTERM"):
        # A client that stops us with SIGTERM gets the same clean end as end of
        # input: the close hooks run, so the sessions this assistant started stop.
        signal.signal(signal.SIGTERM, _stop_on_signal)
    log = AuditLog()
    server = Server(wire.Wire(reader, writer), log=log,
                    window_link=window.WindowLink() if localchannel.supported() else None)
    try:
        return server.run()
    except KeyboardInterrupt:
        return exitcodes.OK
    finally:
        log.flush(LOG_FLUSH_SECONDS)
