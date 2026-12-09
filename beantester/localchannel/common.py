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
import stat
import sys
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
    the other end writes cannot grow this process without end. Each line is held to
    the limit as it is cut out, so one read that brings several lines holds each of
    them to it. ``first_limit`` is the first line's own (the CLI child's first line
    carries the settings and a scenario); every line after it takes ``limit``.
    """

    def __init__(self, limit: int, first_limit: Optional[int] = None) -> None:
        self.limit = limit
        self._first_limit = first_limit
        self._buffer = bytearray()
        self._skipping = False

    def _now(self) -> int:
        return self.limit if self._first_limit is None else self._first_limit

    def _out(self, out: List[Union[bytes, object]], item: Union[bytes, object]) -> None:
        out.append(item)
        self._first_limit = None        # the first line is over, whole or dropped

    def feed(self, chunk: bytes) -> List[Union[bytes, object]]:
        """The lines ``chunk`` completed, each without its line break; ``TOO_LONG``
        in the place of a line that was dropped."""
        self._buffer += chunk
        out: List[Union[bytes, object]] = []
        while True:
            end = self._buffer.find(b"\n")
            if end < 0:
                break
            if self._skipping:          # the rest of a line that was too long
                self._skipping = False
            elif end > self._now():
                self._out(out, TOO_LONG)
            else:
                self._out(out, bytes(self._buffer[:end]))
            del self._buffer[:end + 1]
        if self._skipping:
            del self._buffer[:]         # all of it belongs to the line being skipped
        elif len(self._buffer) > self._now():
            del self._buffer[:]
            self._out(out, TOO_LONG)
            self._skipping = True
        return out


class Claim:
    """This account's one window channel, held while a window offers it: an exclusive
    lock on the file ``path``. ``Taken`` when another window holds it.

    The system drops the lock when the process ends, however it ends, so a window
    that crashed leaves nothing a later one has to clear, and nothing has to be
    asked whether it still answers - a window busy with a client, or one between
    two calls, used to look closed to such a question. The file itself stays:
    removed, a window that had just opened it would lock a file nobody else finds.
    The same lock as the helper package's ``_lock.py``, which this package cannot
    import (two distributions).
    """

    def __init__(self, path: str) -> None:
        self.path = path
        flags = (os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
                 | getattr(os, "O_BINARY", 0) | getattr(os, "O_CLOEXEC", 0))
        try:
            fd = os.open(path, flags, 0o600)
        except OSError as exc:
            raise Unavailable(f"its lock file could not be opened: {exc.strerror}") from exc
        try:
            if not stat.S_ISREG(os.fstat(fd).st_mode):
                raise Unavailable(f"something that is not a file is at {path}")
            if not _lock(fd):
                raise Taken()
        except BaseException:
            os.close(fd)
            raise
        self._fd: Optional[int] = fd

    def release(self) -> None:
        """Let another window have the channel. A second call does nothing."""
        fd, self._fd = self._fd, None
        if fd is None:
            return
        if sys.platform == "win32":     # Windows drops a lock at close "in time": now, here
            import msvcrt
            try:
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            except OSError as exc:
                crashlog.note(exc, AREA)
        os.close(fd)                    # on Linux, closing the file drops its lock


def _lock(fd: int) -> bool:
    """Lock ``fd`` for this process alone, without waiting; False when it is held."""
    try:
        if sys.platform == "win32":
            import msvcrt
            os.lseek(fd, 0, os.SEEK_SET)
            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return False
    return True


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
        self._started = False

    # -- the owner's side ------------------------------------------------------- #
    def start(self, on_message: Handler, on_closed: Callable[[], None],
              name: str = "local-channel") -> None:
        """Run the loop. A connection closed before this has nothing to run: its
        ``on_closed`` is called at once instead."""
        with self._lock:
            self._on_message, self._on_closed = on_message, on_closed
            gone = self.closed.is_set()
            self._started = not gone
        if gone:
            on_closed()
            return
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
        """End the connection: at once, or once every queued message is written. One
        that never started has no loop to end it: its handles go here."""
        with self._lock:
            unstarted = not self._started
            first = unstarted and not self.closed.is_set()
            if first:
                self.closed.set()       # under the lock: a ``start`` now finds it closed
        if unstarted:
            if first:
                self._release()
            return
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

    def _release(self) -> None:         # pragma: no cover - the handles, with no loop
        raise NotImplementedError
