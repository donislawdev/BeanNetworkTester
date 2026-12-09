"""The window channel on Linux: a unix socket only the person (and root) can reach.

The window usually runs as root through pkexec, and the assistant's server as the
person. Where the socket lives depends on that:

* window as root: ``/run/beannetworktester/window-<uid>.sock``. The folder is root's
  (0711: others may pass through it, not list or write it), so nobody can put or
  swap anything there; the socket is handed to the person (0600). Root never touches a path in a folder the
  person controls: a link swapped in between two calls would let root change any
  file (the rule of ``paths.write_atomically``). For the same reason this is NOT
  ``paths.hand_back``, which only works inside a folder the person owns.
* window as the person (a build with the capture capabilities): the person's own
  ``$XDG_RUNTIME_DIR`` (0700, theirs), where there is no privilege to protect.
* root started by nobody known (``paths.invoking_user()`` is None): no channel.

Both ends ask the kernel who is at the other end (``SO_PEERCRED``): the window takes
the person and root only; the assistant takes root and itself only. Connecting to a
unix socket needs write permission on it, so the 0600 is the first check, this the
second.

One window per socket path: the one that holds the lock on the file beside it
(``common.Claim``, made in the same folder, so root's lies in root's folder).
"""
import os
import selectors
import socket
import stat
import struct
import sys
import threading
from typing import Callable, List, Optional, Tuple

from .. import crashlog, paths
from .common import AREA, Claim, Connection, Unavailable, Unreachable, discard

if not sys.platform.startswith("linux"):    # imported there only; mypy reads this too
    raise ImportError("the window channel's Linux side")

ROOT_DIR = "/run/beannetworktester"
OWN_NAME = "bean-network-tester-window.sock"
BACKLOG = 4
_CRED = struct.Struct("3i")         # struct ucred: pid, uid, gid


def root_path(uid: int) -> str:
    return os.path.join(ROOT_DIR, f"window-{uid}.sock")


def own_path(uid: int, environ=None) -> str:
    environ = os.environ if environ is None else environ
    runtime = environ.get("XDG_RUNTIME_DIR") or f"/run/user/{uid}"
    return os.path.join(runtime, OWN_NAME)


def lock_path(socket_path: str) -> str:
    """The claim's file, beside the socket, in the same private folder."""
    return socket_path[:-len(".sock")] + ".lock"


def peer(sock: socket.socket) -> Tuple[int, int]:
    """``(pid, uid)`` of the process at the other end, from the kernel."""
    pid, uid, _gid = _CRED.unpack(sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED,
                                                  _CRED.size))
    return pid, uid


def _private_dir(path: str, owner: int, others_may_write: bool = False) -> bool:
    """Is ``path`` a real folder (not a link) of ``owner`` that nobody else can write?"""
    try:
        st = os.lstat(path)
    except OSError:
        return False
    if not stat.S_ISDIR(st.st_mode) or st.st_uid != owner:
        return False
    return others_may_write or not st.st_mode & 0o022


def _make_root_dir() -> None:
    """``ROOT_DIR``, made root's own (0711); one that exists is checked by the caller."""
    try:
        os.mkdir(ROOT_DIR, 0o711)
    except FileExistsError:
        return
    # Root's new folder: nobody else can swap anything in it. The person must pass
    # through it to reach their socket, so others keep x and nothing else: no read
    # (they cannot list it) and no write. CodeQL reads any bit for others as "world
    # readable"; this one is the search right the design needs (the socket in it is
    # 0600, the person's own).
    os.chmod(ROOT_DIR, 0o711)  # noqa: S103


# -- one connection -------------------------------------------------------------- #
class SocketConnection(Connection):
    def __init__(self, sock: socket.socket, peer_pid: Optional[int]) -> None:
        super().__init__(peer_pid)
        sock.setblocking(False)
        self._sock = sock
        self._wake_r, self._wake_w = socket.socketpair()
        self._wake_r.setblocking(False)
        self._wake_w.setblocking(False)     # a full pair never blocks the Tk thread's send
        self._stopping = False
        self._pending = b""

    def _wake(self) -> None:
        try:
            self._wake_w.send(b"\0")
        except OSError:
            return                      # full: wakes are waiting already; closed: it ended

    def _abort(self) -> None:
        self._stopping = True
        self._wake()

    def _release(self) -> None:
        for sock in (self._sock, self._wake_r, self._wake_w):
            sock.close()

    def _loop(self) -> None:
        selector = selectors.DefaultSelector()
        try:
            selector.register(self._wake_r, selectors.EVENT_READ, "wake")
            selector.register(self._sock, selectors.EVENT_READ, "sock")
            while not self._stopping and self._step(selector):
                pass
        except ConnectionError:
            return                      # the other end went away without closing: over
        except OSError as exc:          # anything else ends it too, said, not hidden
            crashlog.note(exc, AREA)
        finally:
            selector.close()
            self._release()
            self._finished()

    def _step(self, selector) -> bool:
        """One round of the loop; False when the connection must end."""
        writing = bool(self._pending) or self._has_queued()
        selector.modify(self._sock, selectors.EVENT_READ
                        | (selectors.EVENT_WRITE if writing else 0), "sock")
        for key, events in selector.select():
            if key.data == "wake":
                self._drain_wake()
                if not self._pending and not self._has_queued() and self._closing_now():
                    return False
            elif events & selectors.EVENT_READ and not self._read():
                return False
            elif events & selectors.EVENT_WRITE and not self._write():
                return False
        return True

    def _drain_wake(self) -> None:
        while True:
            try:
                if not self._wake_r.recv(4096):
                    return
            except BlockingIOError:
                return                  # nothing more waiting

    def _read(self) -> bool:
        try:
            chunk = self._sock.recv(65536)
        except BlockingIOError:
            return True
        if not chunk:
            return False
        self._received(chunk)
        return True

    def _write(self) -> bool:
        if not self._pending:
            data, close_now = self._take()
            if data is None:
                return not close_now
            self._pending = data
        try:
            sent = self._sock.send(self._pending)
        except BlockingIOError:
            return True
        self._pending = self._pending[sent:]
        if not self._pending and not self._has_queued() and self._closing_now():
            return False
        return True

    def _has_queued(self) -> bool:
        with self._lock:
            return bool(self._outbox)

    def _closing_now(self) -> bool:
        with self._lock:
            return self._close_after_sending


# -- the window's side ------------------------------------------------------------ #
class Listener:
    """Waits for clients on the window's socket; ``on_connection(conn)`` for each."""

    def __init__(self, on_connection: Callable[[SocketConnection], None]) -> None:
        self._on_connection = on_connection
        self._allowed, self.name, handed_to = self._place()
        # The path is this window's while it holds the claim beside it (``Claim``):
        # ``Taken`` when another window holds it, and a socket left there is one a
        # window that ended left behind.
        self._claim = Claim(lock_path(self.name))
        try:
            self._sock = self._bind(self.name, handed_to)
        except BaseException:
            self._claim.release()
            raise
        self._stopping = False
        self._thread = threading.Thread(target=self._accept, name="window-channel",
                                        daemon=True)
        self._thread.start()

    @staticmethod
    def _place() -> Tuple[Tuple[int, ...], str, Optional[Tuple[int, int]]]:
        """``(uids allowed to connect, socket path, (uid, gid) it is handed to)`` for
        this window - handed to nobody when the window runs as the person."""
        if os.geteuid() != 0:
            uid = os.getuid()
            path = own_path(uid)
            if not _private_dir(os.path.dirname(path), uid):
                raise Unavailable("the folder for it is missing or not private "
                                  f"({os.path.dirname(path)})")
            return (uid,), path, None
        who = paths.invoking_user()
        if who is None:
            raise Unavailable("this window runs as root and does not know whose "
                              "desktop it is on")
        try:
            _make_root_dir()
        except OSError as exc:
            raise Unavailable(f"{ROOT_DIR} could not be made: {exc.strerror}") from exc
        if not _private_dir(ROOT_DIR, 0):
            raise Unavailable(f"{ROOT_DIR} is not root's own folder")
        return (who[0], 0), root_path(who[0]), (who[0], who[1])

    def _bind(self, path: str, handed_to: Optional[Tuple[int, int]]) -> socket.socket:
        self._clear(path)
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            sock.bind(path)
            if handed_to is not None:
                # In root's own folder (checked above): nothing here can be a link
                # someone planted, so following the path is safe.
                os.chown(path, handed_to[0], handed_to[1], follow_symlinks=False)
            os.chmod(path, 0o600)
            sock.listen(BACKLOG)
        except OSError as exc:
            sock.close()
            raise Unavailable(f"the socket could not be made: {exc.strerror}") from exc
        sock.settimeout(0.5)
        return sock

    @staticmethod
    def _clear(path: str) -> None:
        """Remove the socket a window that ended left behind. Called with the claim
        held, so no window that is open can own it - nothing is asked whether it
        answers: a busy window, or one between ``bind`` and ``listen``, looked closed."""
        try:
            st = os.lstat(path)
        except FileNotFoundError:
            return
        if not stat.S_ISSOCK(st.st_mode):
            raise Unavailable(f"something that is not a socket is at {path}")
        os.unlink(path)

    def _accept(self) -> None:
        while not self._stopping:
            try:
                client, _addr = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                return
            try:
                pid, uid = peer(client)
            except OSError:
                client.close()
                continue
            if uid not in self._allowed:
                client.close()
                continue
            self._on_connection(SocketConnection(client, pid))

    def close(self) -> None:
        self._stopping = True
        self._thread.join(5)
        # The name goes while the claim is still held: no other window can have put
        # its own socket in its place.
        discard(self.name)
        self._sock.close()
        self._claim.release()


# -- the assistant's side --------------------------------------------------------- #
def candidates(uid: int, environ=None) -> List[Tuple[str, int]]:
    """``(socket path, owner of its folder)`` in the order the client tries them."""
    return [(root_path(uid), 0), (own_path(uid, environ), uid)]


def connect(timeout: float = 2.0) -> SocketConnection:
    """Open the window's socket; ``Unreachable`` with the reason when that cannot be."""
    uid = os.getuid()
    for path, owner in candidates(uid):
        if not _private_dir(os.path.dirname(path), owner):
            continue
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(timeout)
        try:
            sock.connect(path)
            pid, peer_uid = peer(sock)
        except OSError:
            sock.close()
            continue
        if peer_uid not in (0, uid):
            sock.close()
            raise Unreachable("the window's socket is held by another account")
        return SocketConnection(sock, pid)
    raise Unreachable("the window is not open")
