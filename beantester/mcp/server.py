"""Which request goes where: the reader loop, the workers, cancelling, the limits.

One thread reads. Cheap requests (``server/discover``, ``tools/list``, ``ping``,
``initialize``) are answered on that thread, in order. A tool call runs on a
worker thread of its own, so a long call never holds up a ping or a cancel; at
most ``MAX_CALLS`` run at once. Workers are daemon threads on purpose: when the
client closes our standard input the process must end, and a worker still
inside a call must not keep it alive (``ThreadPoolExecutor``'s threads would).

Every request is checked against the switches first (``gate.py``), so nothing
an assistant asks for happens while "read and plan" is off - and since the file
is read again each time, turning a switch off stops the very next call.

Every request is written to standard error, one line each: clients keep that
stream in their own log, which makes it the audit trail of what an assistant
asked for. Nothing is sent anywhere else.
"""
import signal
import sys
import threading
import time
import traceback
from typing import Callable, Dict, List, NoReturn, Optional

from .. import appinfo, crashlog, exitcodes
from . import gate, protocol, tools, wire
from .protocol import RpcError

MAX_CALLS = 4            # tool calls running at once
# The request budget: a burst of ``BURST`` and ``RATE`` more each second. A model
# makes a few calls a minute; this is only ever met by a client stuck in a loop.
RATE = 10.0
BURST = 30.0
DRAIN_SECONDS = 1.0      # at the end of input, how long running calls get to answer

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


def _stderr_log(line: str) -> None:
    stream = sys.stderr
    if stream is None:
        return
    # A client that stopped reading our standard error must not stop the server.
    with crashlog.quiet("mcp.log"):
        stream.write(f"{time.strftime('%H:%M:%S')} {_LOG_PREFIX}: {line}\n")
        stream.flush()


class Server:
    """One assistant's connection, from the first line read to the end of input."""

    def __init__(self, link: wire.Wire,
                 read_levels: Callable[[], gate.Levels] = gate.read_levels,
                 clock: Callable[[], float] = time.monotonic,
                 log: Callable[[str], None] = _stderr_log):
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
            self._send(protocol.error_answer(error.request_id, error))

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
                      "serverInfo": self.server_info, "instructions": tools.INSTRUCTIONS}
        elif method == "server/discover":
            result = {"supportedVersions": list(protocol.SUPPORTED),
                      "capabilities": self._capabilities(),
                      "instructions": tools.INSTRUCTIONS}
        elif method == "tools/list":
            if params.get("cursor") is not None:
                raise RpcError(protocol.INVALID_PARAMS, "this server sends every tool in one "
                               "answer, so there is no cursor to continue from")
            result = {"tools": tools.listing()}
        elif method == "tools/call":
            self._call(request_id, version, params, levels)
            return
        else:
            raise RpcError(protocol.METHOD_NOT_FOUND,
                           f"this server has no method {tools.clean_text(method, 60)!r}")
        cacheable = method in ("server/discover", "tools/list")
        self._log(f"{method}: answered")
        self._send(protocol.answer(request_id, protocol.complete(
            result, version, self.server_info, cacheable=cacheable)))

    @staticmethod
    def _capabilities() -> dict:
        return {"tools": {"listChanged": False}}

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
        if not isinstance(name, str) or name not in tools.BY_NAME:
            raise RpcError(protocol.INVALID_PARAMS,
                           f"there is no tool {tools.clean_text(name, 60)!r}; "
                           "tools/list names every tool")
        tool = tools.BY_NAME[name]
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
        with self._lock:
            if len(self._calls) >= MAX_CALLS:
                raise RpcError(protocol.BUSY, f"{MAX_CALLS} tool calls are already running: "
                               "wait for one to finish")
            cancelled = threading.Event()
            self._calls[request_id] = cancelled
        call = tools.Call(levels, cancelled, self._client)
        worker = threading.Thread(target=self._run_call, name=f"mcp-{name}", daemon=True,
                                  args=(request_id, version, tool, arguments, call))
        worker.start()

    def _run_call(self, request_id, version: str, tool: tools.Tool,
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
        finally:
            with self._idle:
                self._calls.pop(request_id, None)
                self._idle.notify_all()
        took = int((self._clock() - started) * 1000)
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


def _stop_on_signal(signum, frame):
    raise KeyboardInterrupt


def serve() -> int:
    """Take the standard streams and serve until the assistant closes them."""
    try:
        reader, writer = wire.claim_streams()
    except OSError as exc:
        _stderr_log(f"cannot start: the standard input and output are not usable ({exc})")
        return exitcodes.RUNTIME
    if hasattr(signal, "SIGTERM"):
        # A client that stops us with SIGTERM gets the same clean end as end of
        # input: the close hooks run, so the sessions this assistant started stop.
        signal.signal(signal.SIGTERM, _stop_on_signal)
    server = Server(wire.Wire(reader, writer))
    try:
        return server.run()
    except KeyboardInterrupt:
        return exitcodes.OK
