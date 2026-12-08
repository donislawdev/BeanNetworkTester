"""The window channel: how an AI assistant's server reaches the OPEN window.

The window offers it (``Offer``) only while it is open AND both assistant switches are
on (``gui/assistant_link.py`` decides that); the assistant's server connects
(``connect``) and asks with ``Client``. Nothing here listens on the network: a named
pipe on Windows (``windows.py``) and a unix socket on Linux (``linux.py``), each open
to this account only. ``common.py`` holds what both share: lines, limits, the loop of
one connection.

Why the window and not only the background (K3): on Windows an assistant app runs
without administrator rights, so it cannot start a real test itself; the window got
those rights once, when it started, and the person sees there what runs and can stop
it.
"""
import os
import sys
import threading
import time
from typing import Any, Callable, Dict, Optional, Set

from .. import jsonfile, paths
from .common import VERSION, Connection, Taken, Unavailable, Unreachable, discard

__all__ = ["VERSION", "Client", "Connection", "Offer", "Taken", "Unavailable",
           "Unreachable", "connect", "supported", "window_file"]

# Windows: where the open window says which pipe is its own. Not one of the files a
# person would miss (``paths.USER_FILE_NAMES``): it lives as long as the window.
WINDOW_FILE = "bean_network_tester_window.json"


def supported() -> bool:
    return sys.platform == "win32" or sys.platform.startswith("linux")


def window_file() -> str:
    return os.path.join(paths.user_data_dir(), WINDOW_FILE)


class Offer:
    """The window's open channel. ``Unavailable`` (for the person) when it cannot be."""

    def __init__(self, on_connection: Callable[[Connection], None]) -> None:
        if sys.platform == "win32":
            from . import windows
            if _window_answers():
                raise Taken()
            self._listener: Any = windows.Listener(on_connection)
            problem = jsonfile.write_json(window_file(), {"pipe": self._listener.name,
                                                          "pid": os.getpid()})
            if problem:
                self._listener.close()
                raise Unavailable(f"its file could not be written: {problem}")
        elif sys.platform.startswith("linux"):
            from . import linux
            self._listener = linux.Listener(on_connection)
        else:
            raise Unavailable("it exists on Windows and Linux only")

    def close(self) -> None:
        """No new connections; the file goes, unless another window wrote it since."""
        self._listener.close()
        if sys.platform != "win32":
            return
        try:
            data = jsonfile.load_json(window_file())
        except (OSError, ValueError):
            return
        if isinstance(data, dict) and data.get("pipe") == self._listener.name:
            discard(window_file())


def _window_answers() -> bool:
    """Does a window that is open now answer at the pipe the file names?"""
    try:
        conn = connect(timeout=0.5)
    except Unreachable:
        return False
    conn.close()
    return True


def connect(timeout: float = 2.0) -> Connection:
    """The open window's channel; ``Unreachable`` with the reason, for a person."""
    if sys.platform == "win32":
        from . import windows
        try:
            data = jsonfile.load_json(window_file())
        except FileNotFoundError:
            raise Unreachable("the window is not open") from None
        except (OSError, ValueError):
            raise Unreachable("the window's file cannot be read") from None
        pipe = data.get("pipe") if isinstance(data, dict) else None
        pid = data.get("pid") if isinstance(data, dict) else None
        if not isinstance(pipe, str) or not isinstance(pid, int) or isinstance(pid, bool):
            raise Unreachable("the window's file cannot be read")
        return windows.connect(pipe, pid, timeout)
    if sys.platform.startswith("linux"):
        from . import linux
        return linux.connect(timeout)
    raise Unreachable("the window channel exists on Windows and Linux only")


class Client:
    """Questions to the window and their answers, matched by number.

    One connection, any number of threads asking; an answer nobody waits for any
    more (its question timed out) is dropped.
    """

    def __init__(self, conn: Connection) -> None:
        self._conn = conn
        self._cond = threading.Condition()
        self._answers: Dict[int, dict] = {}
        self._waiting: Set[int] = set()
        self._next = 0
        self.gone = False
        conn.start(self._message, self._closed, name="window-client")

    @property
    def peer_pid(self) -> Optional[int]:
        return self._conn.peer_pid

    def ask(self, op: str, timeout: float, **fields: Any) -> dict:
        """The window's answer to one command. ``Unreachable`` when the connection
        ended, ``TimeoutError`` when no answer came in ``timeout`` seconds."""
        with self._cond:
            self._next += 1
            number = self._next
            self._waiting.add(number)
        try:
            if not self._conn.send({"op": op, "id": number, **fields}):
                raise Unreachable("the window closed the connection")
            return self._answer(number, timeout)
        finally:
            with self._cond:
                self._waiting.discard(number)

    def _answer(self, number: int, timeout: float) -> dict:
        deadline = time.monotonic() + timeout
        with self._cond:
            while number not in self._answers:
                if self.gone:
                    raise Unreachable("the window closed the connection")
                left = deadline - time.monotonic()
                if left <= 0:
                    raise TimeoutError(f"the window did not answer within {timeout:g} s")
                self._cond.wait(min(left, 0.2))
            return self._answers.pop(number)

    def tell(self, op: str, **fields: Any) -> bool:
        """Send a command without waiting for its answer (dropped when it comes).
        False when the connection has ended."""
        with self._cond:
            self._next += 1
            number = self._next
        return self._conn.send({"op": op, "id": number, **fields})

    def close(self) -> None:
        self._conn.close()

    def _message(self, message: Optional[dict], _problem: Optional[str]) -> None:
        if message is None:
            return
        number = message.get("id")
        with self._cond:
            if isinstance(number, int) and number in self._waiting:
                self._answers[number] = message
                self._cond.notify_all()

    def _closed(self) -> None:
        with self._cond:
            self.gone = True
            self._cond.notify_all()
