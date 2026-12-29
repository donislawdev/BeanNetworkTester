"""Tests an assistant runs in the OPEN window: the MCP server's side of the channel.

``gui/assistant_link.py`` is the window's side, and the rules live there: the
window checks the switches and the target again, owns nothing it did not start
for this connection, and stops this connection's test when the connection
closes. This file only asks, with the same face as a child-process session
(``sessions.Tracked``), so every tool of ``act.py`` works on either.

What it knows of a test comes from asking: a thread polls the window's ``status``
(four times a second while the test starts, once a second while it runs) and
keeps its log lines, numbered here, so they stay readable after the connection
ends. A window that does not answer in time is not taken for gone - a dialog
open there stops its timers until the person closes it - only a connection that
ended is.
"""
import threading
import time
from typing import Any, Callable, Optional

from .. import appinfo, crashlog, localchannel
from .sessions import ANSWER_WAIT_S, ENDED, RUNNING, STARTING, WINDOW, Gone, Tracked

CONNECT_S = 2.0
POLL_STARTING_S = 0.25
POLL_RUNNING_S = 1.0
EVENTS_PER_ASK = 500

GONE = ("the connection to the window ended: the window closed, or the person turned "
        "off running tests by AI assistants")


class WindowLink:
    """This server's one connection to the window, made when it is first needed and
    made again after it ends. ``Unreachable`` says why there is none."""

    def __init__(self, connect: Callable[..., Any] = localchannel.connect) -> None:
        self._connect = connect
        self._lock = threading.Lock()
        self._client: Optional[localchannel.Client] = None

    def client(self) -> localchannel.Client:
        with self._lock:
            if self._client is not None and not self._client.gone:
                return self._client
            self._client = None
            client = localchannel.Client(self._connect(timeout=CONNECT_S))
            try:
                hello = client.ask("hello", ANSWER_WAIT_S, version=localchannel.VERSION,
                                   program=appinfo.__version__)
            except (TimeoutError, localchannel.Unreachable) as exc:
                client.close()
                raise localchannel.Unreachable(f"the window did not answer: {exc}") from None
            if not hello.get("ok"):
                client.close()
                raise localchannel.Unreachable(str(hello.get("error") or "the window refused"))
            self._client = client
            return client

    def ask(self, op: str, **fields: Any) -> dict:
        """The window's answer. ``Unreachable`` (no window, or it ended), ``TimeoutError``
        (it did not answer), ``ValueError`` with its reason (it refused)."""
        answer = self.client().ask(op, ANSWER_WAIT_S, **fields)
        if not answer.get("ok"):
            raise ValueError(str(answer.get("error") or "the window refused"))
        return answer

    def state(self) -> dict:
        """Is a test in the window, whose, and can the window run one at all."""
        try:
            return self.ask("window_status")
        except TimeoutError as exc:
            raise localchannel.Unreachable(f"{exc} - a dialog may be open there") from None

    def start(self, sid: str, settings: dict, scenario: Any, log: Callable[[str], None],
              clock: Callable[[], float] = time.monotonic) -> "WindowSession":
        """Ask the window to start a test: ``RuntimeError`` when it cannot be asked,
        ``ValueError`` with the window's reason when it refused."""
        try:
            client = self.client()
            answer = client.ask("start", ANSWER_WAIT_S, settings=settings, scenario=scenario)
        except localchannel.Unreachable as exc:
            raise RuntimeError(f"the window cannot be reached: {exc}") from None
        except TimeoutError:
            # The window may still carry it out: closing the connection makes it stop
            # whatever this connection started.
            self.close()
            raise RuntimeError(f"the window did not answer within {ANSWER_WAIT_S:g} s - "
                               "a dialog may be open there") from None
        if not answer.get("ok"):
            raise ValueError(str(answer.get("error") or "the window refused"))
        session = WindowSession(sid, client, settings, scenario, log, clock)
        session.begin()
        return session

    def close(self) -> None:
        with self._lock:
            client, self._client = self._client, None
        if client is not None:
            client.close()


class WindowSession(Tracked):
    """A test the open window runs for this connection."""

    def __init__(self, sid: str, client: localchannel.Client, settings: dict, scenario: Any,
                 log: Callable[[str], None], clock: Callable[[], float] = time.monotonic):
        super().__init__(sid, WINDOW, settings, scenario, False, log, clock)
        self._client = client
        self._seen = 0              # the newest of the window's event numbers kept here
        self._noted = 0             # the same for the words a person put beside its events
        self._of = 0                # which session of the window's log those are
        self._asking = threading.Lock()

    def begin(self) -> None:
        self.event("started (in the window)", server=True)
        threading.Thread(target=self._watch, name=f"mcp-{self.id}-window", daemon=True).start()

    # -- what the tools call -------------------------------------------------- #
    def ask(self, op: str, cancelled: Optional[threading.Event] = None, **fields) -> dict:
        """One command for this test. ``Gone`` when it is not running or the window did
        not answer; ``ValueError`` with the window's own reason when it refused."""
        with self._lock:
            if self.state != RUNNING:
                raise Gone("the session is not running" if self.state == STARTING
                           else "the session has ended")
        answer = self._ask(op, **fields)
        if not answer.get("ok"):
            raise ValueError(str(answer.get("error") or "the window refused"))
        return answer

    def _ask(self, op: str, **fields) -> dict:
        try:
            return self._client.ask(op, ANSWER_WAIT_S, **fields)
        except localchannel.Unreachable:
            raise Gone(GONE) from None
        except TimeoutError:
            raise Gone(f"the window did not answer within {ANSWER_WAIT_S:g} s - a dialog "
                       "may be open there", sent=True) from None

    def stop(self, reason: str) -> None:
        """Ask the window to stop it; returns at once - ``wait_ended`` waits."""
        with self._lock:
            if self.state == ENDED or self.stop_asked:
                return
            self.stop_asked = reason
        self.event(f"stopping: {reason}", server=True)
        self._client.tell("stop")

    def kill(self) -> None:
        """Close the connection: the window stops what this connection started."""
        self._client.close()

    def refresh(self) -> None:
        """Ask the window now rather than at the next poll."""
        self._step()

    # -- the watching thread ------------------------------------------------- #
    def _watch(self) -> None:
        while True:
            self._step()
            with self._lock:
                if self.state == ENDED:
                    return
                self.changed.wait(POLL_STARTING_S if self.state == STARTING
                                  else POLL_RUNNING_S)

    def _step(self) -> None:
        with self._asking:          # the poll and a tool's refresh, one at a time
            if self.state == ENDED:
                return
            try:
                status = self._ask("status")
                self._pull_events()
            except Gone as exc:
                if self._client.gone:
                    self._end(GONE)
                else:
                    crashlog.note(exc, "mcp.window.status")     # it may answer next time
                return
            if not status.get("ok"):        # this connection has no test there any more
                self._end(str(status.get("error") or "the window does not know it"))
                return
            state = status.get("state")
            if state == "ended":
                self._finish(status)
            elif state in ("running", "stopping") and self.state == STARTING:
                with self._lock:
                    self.state = RUNNING
                    self.changed.notify_all()
                self.event("running", server=True)

    def events_since(self, since: int, limit: int):
        """After its end too a person may write what a bug moment was: asked for when somebody reads."""
        if self.state == ENDED and not self._client.gone:
            try:
                with self._asking:
                    self._pull_events()
            except Gone as exc:
                crashlog.note(exc, "mcp.window.late_notes")
        return super().events_since(since, limit)

    def _pull_events(self) -> None:
        answer = self._ask("events", since=self._seen, notes_since=self._noted, limit=EVENTS_PER_ASK)
        of, read = answer.get("session"), self._seen
        if not of or self._of not in (0, of):       # it has none yet, or the window has a newer test
            return
        self._of = of
        for number, line in answer.get("events") or []:
            if isinstance(number, int) and number > self._seen:
                self._seen = number
                self.event(str(line))
        for number, event, line in answer.get("notes") or []:
            if isinstance(number, int) and number > self._noted:
                self._noted = number
                if event <= read:       # a newer event comes with its words, in this answer or a later one
                    self.event(f"{line} (a person's note, added later)")

    def _finish(self, status: dict) -> None:
        self.summary = status.get("summary")
        try:
            self.report = self._ask("report").get("report")
            while True:             # every line it logged, up to its end
                before = self._seen
                self._pull_events()
                if self._seen == before:
                    break
        except Gone as exc:
            crashlog.note(exc, "mcp.window.finish")
        self._end(str(status.get("why") or "it ended"))

    def _end(self, why: str) -> None:
        with self._lock:
            if self.state == ENDED:
                return
            self.why_ended = why
            self._ended = self._clock()
            self.state = ENDED
            self.changed.notify_all()
        self.event(f"ended: {why}", server=True)
        self._log(f"session {self.id} ended: {why}")
