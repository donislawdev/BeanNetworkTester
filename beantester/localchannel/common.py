"""What both ends of the window channel share: lines, limits, one connection's loop.

A connection carries one JSON object per line each way (``mcp.wire``'s codec: strict
UTF-8, no repeated keys, bounded nesting). Each connection runs on ONE thread of its
own that both reads and writes, so no handle is ever used by two threads at once and
closing never races a read. The owner talks to it through ``send`` and ``close`` -
both only queue and wake the thread, so neither can block the caller. That matters
on the window's side: the Tk thread calls ``send``, and a Tk thread that waited for a
client to read would be a window whose STOP button does nothing.
"""
import collections
import os
import threading
from typing import Any, Callable, Deque, List, Optional, Tuple, Union

from .. import crashlog
from ..mcp import wire

AREA = "localchannel"

VERSION = 1                 # the commands both ends speak; a mismatch is refused at hello
START_LIMIT = 4 * 1024 * 1024   # the longest line: a start carrying a 1000-step scenario
LINE_LIMIT = 64 * 1024          # a command without a scenario
OUTBOX_LIMIT = 16 * 1024 * 1024  # bytes queued for a peer that does not read: then it is dropped
TOO_LONG = object()         # what ``Lines.feed`` hands on for a line it dropped


class Unreachable(Exception):
    """The window's channel cannot be reached; the message says why, for a person."""


class Unavailable(Exception):
    """This window cannot offer the channel; the message says why, for a person."""


class Taken(Unavailable):
    """Another window of this account offers the channel already."""

    def __init__(self) -> None:
        super().__init__("another Bean Network Tester window already offers it")


class Lines:
    """Bytes in, whole lines out, none longer than ``limit``.

    A line past the limit is dropped and the rest of it skipped when it comes: what
    the other end writes cannot grow this process without end. ``limit`` may be
    changed between two feeds (the CLI child takes a longer first line).
    """

    def __init__(self, limit: int) -> None:
        self.limit = limit
        self._buffer = bytearray()
        self._skipping = False

    def feed(self, chunk: bytes) -> List[Union[bytes, object]]:
        """The lines ``chunk`` completed, each without its line break; ``TOO_LONG``
        in the place of a line that was dropped."""
        self._buffer += chunk
        out: List[Union[bytes, object]] = []
        while True:
            end = self._buffer.find(b"\n")
            if end < 0:
                break
            line = bytes(self._buffer[:end])
            del self._buffer[:end + 1]
            if self._skipping:          # the rest of a line that was too long
                self._skipping = False
            else:
                out.append(line)
        if len(self._buffer) > self.limit:
            del self._buffer[:]
            if not self._skipping:
                out.append(TOO_LONG)
            self._skipping = True
        return out


def discard(path: str) -> None:
    """Remove the file at ``path``. One that is gone already is fine; any other
    failure goes to the crash log (the window is closing, nobody else would say it)."""
    try:
        os.remove(path)
    except FileNotFoundError:
        return
    except OSError as exc:
        crashlog.note(exc, AREA)


Handler = Callable[[Optional[dict], Optional[str]], None]


class Connection:
    """One end of one connection; ``Windows`` and ``Linux`` subclasses do the I/O.

    ``start(on_message, on_closed)`` runs the loop: ``on_message(message, None)`` for
    each object received, ``on_message(None, problem)`` for a line that was not one,
    and ``on_closed()`` once, when the other end went away or ``close`` was asked.
    Both are called on the connection's own thread.
    """

    def __init__(self, peer_pid: Optional[int]) -> None:
        self.peer_pid = peer_pid
        self.closed = threading.Event()
        self._lock = threading.Lock()
        self._outbox: Deque[bytes] = collections.deque()
        self._queued = 0
        self._close_after_sending = False
        self._lines = Lines(START_LIMIT)
        self._on_message: Handler = lambda _m, _p: None
        self._on_closed: Callable[[], None] = lambda: None

    # -- the owner's side ------------------------------------------------------- #
    def start(self, on_message: Handler, on_closed: Callable[[], None],
              name: str = "local-channel") -> None:
        self._on_message, self._on_closed = on_message, on_closed
        threading.Thread(target=self._loop, name=name, daemon=True).start()

    def send(self, message: Any) -> bool:
        """Queue one message. False when the connection is closing, or when the peer
        has left so much unread that it is dropped instead."""
        data = wire.encode(message)
        with self._lock:
            if self.closed.is_set() or self._close_after_sending:
                return False
            if self._queued + len(data) > OUTBOX_LIMIT:
                overflow = True
            else:
                overflow = False
                self._outbox.append(data)
                self._queued += len(data)
        if overflow:
            self.close()
            return False
        self._wake()
        return True

    def close(self, after_sending: bool = False) -> None:
        """End the connection: at once, or once every queued message is written."""
        if after_sending:
            with self._lock:
                self._close_after_sending = True
            self._wake()
        else:
            self._abort()

    # -- the connection's own thread --------------------------------------------- #
    def _take(self) -> Tuple[Optional[bytes], bool]:
        """The next queued message, and whether to close once nothing is left."""
        with self._lock:
            if self._outbox:
                data = self._outbox.popleft()
                self._queued -= len(data)
                return data, False
            return None, self._close_after_sending

    def _received(self, chunk: bytes) -> None:
        for line in self._lines.feed(chunk):
            if not isinstance(line, bytes):     # TOO_LONG
                self._on_message(None, f"a line longer than {self._lines.limit} bytes")
                continue
            if not line.strip():
                continue
            try:
                message = wire.decode(line)
            except ValueError as exc:
                self._on_message(None, str(exc))
                continue
            if isinstance(message, dict):
                self._on_message(message, None)
            else:
                self._on_message(None, "a message is one JSON object")

    def _finished(self) -> None:
        self.closed.set()
        self._on_closed()

    # -- for the platform's subclass -------------------------------------------- #
    def _loop(self) -> None:            # pragma: no cover - each platform has its own
        raise NotImplementedError

    def _wake(self) -> None:            # pragma: no cover
        raise NotImplementedError

    def _abort(self) -> None:           # pragma: no cover
        raise NotImplementedError
