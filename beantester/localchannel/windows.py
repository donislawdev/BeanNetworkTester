"""The window channel on Windows: a named pipe only this account on this computer can open.

Measured 2026-12-08 with the window elevated and the client an ordinary (medium
integrity) process, the token an AI assistant app runs with
(``internal_tools/sondy/2026-12-08-mcp-k4``), and read the same day in Microsoft
Learn ("Named Pipe Security and Access Rights", CreateNamedPipe):

* The default descriptor of a pipe gives Everyone READ, so it is never left to the
  default. Ours (``descriptor``): NETWORK denied, this account may read and write
  data (``USER_RIGHTS``), SYSTEM and Administrators everything, and a medium label
  that low-integrity processes (a browser's sandbox) cannot write through.
* ``FILE_GENERIC_WRITE`` carries ``FILE_APPEND_DATA``, which for a pipe IS
  ``FILE_CREATE_PIPE_INSTANCE``: whoever holds it can add a server instance of our
  pipe and take connections meant for the window. So this account gets the single
  rights and never that one. Only Administrators hold it - enabled in the elevated
  window's token, deny-only in an ordinary one - measured: the ordinary client's
  ``CreateNamedPipe`` on our name fails with error 5. The client therefore asks for
  the single rights too (``GENERIC_WRITE`` is refused, error 5). The create-instance
  right alone would open nothing either: a duplex instance needs the generic rights
  as well (measured the same day, with it added to ``USER_RIGHTS``).
* A window the person did not let run as administrator (they said no to Windows'
  question) holds that right no more than the client does. It cannot add a second
  instance, so it serves one connection at a time: once that one has ended, no
  instance of the name is left and it makes the first one again (``_next_instance``).
  A client that comes in that moment hears "no such pipe" and waits it out (``GAP_S``).
* ``PIPE_REJECT_REMOTE_CLIENTS``: nobody on another computer, even with this account.
* The NETWORK entry also refuses this same account signed in over the network (an
  assistant app started in an SSH session, measured on the Server VM): the client
  then says so (``network_sign_in``) instead of naming another account.
* ``FILE_FLAG_FIRST_PIPE_INSTANCE``: the window never shares a name it did not make.
* The pipe's name is random for each opening and written to a file in this account's
  data folder (``discovery``), because the pipe namespace is global: a fixed name could
  be taken by another account before the window opens it. The client accepts the pipe
  only when ``GetNamedPipeServerProcessId`` is the process the file names.
* The client opens with ``SECURITY_IDENTIFICATION``: whoever serves the pipe may learn
  who connected, never act as them.
* A connection ends with ``CloseHandle`` and never ``DisconnectNamedPipe``: measured,
  the client still reads a line written just before ``CloseHandle``, and gets error 233
  instead after ``DisconnectNamedPipe``.

Every operation is overlapped and waits on a stop event as well, so closing never
hangs on a peer that stopped reading or writing.
"""
import ctypes
import sys
import threading
import time
import uuid
from ctypes import wintypes
from typing import Any, Callable, List, Optional

from .. import crashlog
from .common import AREA, Connection, Unavailable, Unreachable

if sys.platform != "win32":     # imported there only; mypy reads this as "skip the rest"
    raise ImportError("the window channel's Windows side")

PREFIX = "\\\\.\\pipe\\BeanNetworkTester.window."
MAX_INSTANCES = 5           # four connections and the one waiting for the next
BUFFER = 65536
# How long the client waits out "no such pipe": the moment a window without
# administrator rights has between closing its one instance and making it again.
GAP_S = 0.5
# FILE_READ_DATA | FILE_WRITE_DATA | FILE_READ_ATTRIBUTES | READ_CONTROL | SYNCHRONIZE.
# Never FILE_APPEND_DATA (0x4): for a pipe it is FILE_CREATE_PIPE_INSTANCE.
USER_RIGHTS = 0x00120083
CREATE_PIPE_INSTANCE = 0x4
CLIENT_RIGHTS = 0x1 | 0x2 | 0x00100000      # read data, write data, synchronize

_PIPE_ACCESS_DUPLEX = 0x3
_FIRST_PIPE_INSTANCE = 0x00080000
_FLAG_OVERLAPPED = 0x40000000
_REJECT_REMOTE_CLIENTS = 0x8
_OPEN_EXISTING = 3
_SQOS_PRESENT = 0x00100000
_IDENTIFICATION = 0x00010000
_TOKEN_QUERY = 0x8
_TOKEN_USER = 1
_NETWORK_SID = "S-1-5-2"
OTHER_ACCOUNT = "the window runs under another Windows account"
NETWORK_SIGN_IN = ("this assistant app runs in a network sign-in (such as SSH), and the "
                   "window answers only apps started at this computer itself")
_INFINITE = 0xFFFFFFFF
_WAIT_TIMEOUT = 0x102
_INVALID = ctypes.c_void_p(-1).value

ERROR_FILE_NOT_FOUND = 2
ERROR_ACCESS_DENIED = 5
ERROR_BROKEN_PIPE = 109
ERROR_PIPE_BUSY = 231
ERROR_NO_DATA = 232
ERROR_PIPE_NOT_CONNECTED = 233
ERROR_PIPE_CONNECTED = 535
ERROR_OPERATION_ABORTED = 995
ERROR_IO_PENDING = 997
_GONE = (ERROR_BROKEN_PIPE, ERROR_NO_DATA, ERROR_PIPE_NOT_CONNECTED, ERROR_OPERATION_ABORTED)


class _OVERLAPPED(ctypes.Structure):
    _fields_ = [("Internal", ctypes.c_void_p), ("InternalHigh", ctypes.c_void_p),
                ("Offset", wintypes.DWORD), ("OffsetHigh", wintypes.DWORD),
                ("hEvent", ctypes.c_void_p)]


class _SECURITY_ATTRIBUTES(ctypes.Structure):
    _fields_ = [("nLength", wintypes.DWORD), ("lpSecurityDescriptor", ctypes.c_void_p),
                ("bInheritHandle", wintypes.BOOL)]


_API: List[Any] = [None]


def _api():
    """kernel32 and advapi32 with full prototypes: a HANDLE is pointer-sized."""
    if _API[0] is not None:
        return _API[0]
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    a = ctypes.WinDLL("advapi32", use_last_error=True)
    h, dw, p = ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p
    ov = ctypes.POINTER(_OVERLAPPED)
    k.CreateNamedPipeW.argtypes = [wintypes.LPCWSTR, dw, dw, dw, dw, dw, dw,
                                   ctypes.POINTER(_SECURITY_ATTRIBUTES)]
    k.CreateNamedPipeW.restype = h
    k.CreateFileW.argtypes = [wintypes.LPCWSTR, dw, dw, p, dw, dw, h]
    k.CreateFileW.restype = h
    k.ConnectNamedPipe.argtypes = [h, ov]
    k.ConnectNamedPipe.restype = wintypes.BOOL
    k.ReadFile.argtypes = [h, p, dw, ctypes.POINTER(dw), ov]
    k.ReadFile.restype = wintypes.BOOL
    k.WriteFile.argtypes = [h, p, dw, ctypes.POINTER(dw), ov]
    k.WriteFile.restype = wintypes.BOOL
    k.GetOverlappedResult.argtypes = [h, ov, ctypes.POINTER(dw), wintypes.BOOL]
    k.GetOverlappedResult.restype = wintypes.BOOL
    k.CancelIoEx.argtypes = [h, ov]
    k.CancelIoEx.restype = wintypes.BOOL
    k.CreateEventW.argtypes = [p, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR]
    k.CreateEventW.restype = h
    k.SetEvent.argtypes = [h]
    k.ResetEvent.argtypes = [h]
    k.WaitForMultipleObjects.argtypes = [dw, ctypes.POINTER(h), wintypes.BOOL, dw]
    k.WaitForMultipleObjects.restype = dw
    k.WaitNamedPipeW.argtypes = [wintypes.LPCWSTR, dw]
    k.WaitNamedPipeW.restype = wintypes.BOOL
    k.CloseHandle.argtypes = [h]
    k.GetNamedPipeClientProcessId.argtypes = [h, ctypes.POINTER(wintypes.ULONG)]
    k.GetNamedPipeServerProcessId.argtypes = [h, ctypes.POINTER(wintypes.ULONG)]
    k.GetCurrentProcess.restype = h
    k.LocalFree.argtypes = [p]
    a.OpenProcessToken.argtypes = [h, dw, ctypes.POINTER(h)]
    a.GetTokenInformation.argtypes = [h, ctypes.c_int, p, dw, ctypes.POINTER(dw)]
    a.ConvertSidToStringSidW.argtypes = [p, ctypes.POINTER(wintypes.LPWSTR)]
    a.ConvertStringSecurityDescriptorToSecurityDescriptorW.argtypes = [
        wintypes.LPCWSTR, dw, ctypes.POINTER(p), ctypes.POINTER(wintypes.ULONG)]
    a.ConvertStringSidToSidW.argtypes = [wintypes.LPCWSTR, ctypes.POINTER(p)]
    a.CheckTokenMembership.argtypes = [h, p, ctypes.POINTER(wintypes.BOOL)]
    _API[0] = (k, a)
    return _API[0]


def _error(what: str) -> OSError:
    code = ctypes.get_last_error()
    return OSError(code, f"{what} failed (Windows error {code})")


# -- who and what ------------------------------------------------------------------ #
def user_sid() -> str:
    """This process's account as a SID string (``S-1-5-21-...``)."""
    k, a = _api()
    token = ctypes.c_void_p()
    if not a.OpenProcessToken(k.GetCurrentProcess(), _TOKEN_QUERY, ctypes.byref(token)):
        raise _error("OpenProcessToken")
    try:
        size = wintypes.DWORD()
        a.GetTokenInformation(token, _TOKEN_USER, None, 0, ctypes.byref(size))
        buf = ctypes.create_string_buffer(size.value)
        if not a.GetTokenInformation(token, _TOKEN_USER, buf, size, ctypes.byref(size)):
            raise _error("GetTokenInformation")
        sid = ctypes.c_void_p.from_buffer(buf).value      # TOKEN_USER.User.Sid
        text = wintypes.LPWSTR()
        if not a.ConvertSidToStringSidW(sid, ctypes.byref(text)):
            raise _error("ConvertSidToStringSid")
        try:
            return str(text.value)
        finally:
            k.LocalFree(text)
    finally:
        k.CloseHandle(token)


def network_sign_in() -> bool:
    """Whether this process (or the account its thread acts as) signed in over the
    network - SSH, a remote shell - so its token carries NETWORK, which the pipe denies."""
    k, a = _api()
    sid = ctypes.c_void_p()
    if not a.ConvertStringSidToSidW(_NETWORK_SID, ctypes.byref(sid)):
        return False
    try:
        member = wintypes.BOOL()
        return bool(a.CheckTokenMembership(None, sid, ctypes.byref(member)) and member.value)
    finally:
        k.LocalFree(sid)


def descriptor(sid: str, admins: bool = True) -> str:
    """The pipe's security descriptor (SDDL), see the module docstring.

    ``admins=False`` leaves Administrators out: the tests use it, because the CI
    runner's account is an enabled administrator and would get through that entry.
    The first instance needs no create-instance right, only more instances do.
    """
    rest = "(A;;GA;;;BA)" if admins else ""
    return (f"D:P(D;;GA;;;NU)(A;;0x{USER_RIGHTS:08x};;;{sid})(A;;GA;;;SY){rest}"
            "S:(ML;;NW;;;ME)")


def _attributes(sddl: str):
    _k, a = _api()
    sd = ctypes.c_void_p()
    if not a.ConvertStringSecurityDescriptorToSecurityDescriptorW(sddl, 1, ctypes.byref(sd),
                                                                  None):
        raise _error("ConvertStringSecurityDescriptorToSecurityDescriptor")
    return _SECURITY_ATTRIBUTES(ctypes.sizeof(_SECURITY_ATTRIBUTES), sd, False), sd


def _event():
    k, _a = _api()
    handle = k.CreateEventW(None, True, False, None)
    if not handle:
        raise _error("CreateEvent")
    return handle


def _wait(handles, timeout_ms: int = _INFINITE) -> int:
    """Index of the first handle signalled, or -1 at the timeout."""
    k, _a = _api()
    array = (ctypes.c_void_p * len(handles))(*handles)
    got = k.WaitForMultipleObjects(len(handles), array, False, timeout_ms)
    return -1 if got == _WAIT_TIMEOUT else int(got)


class _Op:
    """One overlapped operation: its record, its event and its buffer stay alive
    together until the operation has finished."""

    def __init__(self, size: int = 0) -> None:
        self.event = _event()
        self.ov = _OVERLAPPED()
        self.ov.hEvent = self.event
        self.buffer = ctypes.create_string_buffer(size) if size else None
        self.pending = False

    def result(self, handle) -> int:
        """Bytes moved; raises ``OSError`` with the Windows error."""
        k, _a = _api()
        moved = wintypes.DWORD()
        self.pending = False
        if not k.GetOverlappedResult(handle, ctypes.byref(self.ov), ctypes.byref(moved), False):
            raise _error("I/O")
        return moved.value

    def cancel(self, handle) -> None:
        if not self.pending:
            return
        k, _a = _api()
        k.CancelIoEx(handle, ctypes.byref(self.ov))
        moved = wintypes.DWORD()
        k.GetOverlappedResult(handle, ctypes.byref(self.ov), ctypes.byref(moved), True)
        self.pending = False

    def free(self) -> None:
        _api()[0].CloseHandle(self.event)


# -- one connection -------------------------------------------------------------- #
class PipeConnection(Connection):
    def __init__(self, handle, peer_pid: Optional[int]) -> None:
        super().__init__(peer_pid)
        self._handle = handle
        self._wake_event = _event()
        self._stop_event = _event()

    def _wake(self) -> None:
        _api()[0].SetEvent(self._wake_event)

    def _abort(self) -> None:
        _api()[0].SetEvent(self._stop_event)

    def _release(self) -> None:
        k, _a = _api()
        for handle in (self._handle, self._wake_event, self._stop_event):
            k.CloseHandle(handle)

    def _loop(self) -> None:
        read = _Op(BUFFER)
        try:
            if self._issue_read(read):
                while self._step(read):
                    pass
        except OSError as exc:          # not a peer that left (``_GONE``): said, not hidden
            crashlog.note(exc, AREA)
        finally:
            read.cancel(self._handle)
            read.free()
            self._release()
            self._finished()

    def _step(self, read: _Op) -> bool:
        """Wait for a message, a send or the end; False when the connection ends.
        The stop is first: of several handles set at once the lowest wins, and a peer
        that keeps writing must not keep a stop waiting."""
        which = _wait([self._stop_event, read.event, self._wake_event])
        if which == 1:
            return self._finish_read(read) and self._issue_read(read)
        if which == 2:
            _api()[0].ResetEvent(self._wake_event)
            return self._flush()
        return False

    def _issue_read(self, read: _Op) -> bool:
        k, _a = _api()
        read.pending = True
        if k.ReadFile(self._handle, read.buffer, BUFFER, None, ctypes.byref(read.ov)):
            return True                 # done at once: its event is set as well
        code = ctypes.get_last_error()
        if code == ERROR_IO_PENDING:
            return True
        read.pending = False
        return False

    def _finish_read(self, read: _Op) -> bool:
        try:
            got = read.result(self._handle)
        except OSError as exc:
            if exc.errno in _GONE:
                return False
            raise
        if got and read.buffer is not None:     # 0: an empty message, nothing to hand on
            self._received(read.buffer.raw[:got])
        return True

    def _flush(self) -> bool:
        """Write everything queued. False when the connection must end."""
        while True:
            data, close_now = self._take()
            if data is None:
                return not close_now
            if not self._write(data):
                return False

    def _write(self, data: bytes) -> bool:
        k, _a = _api()
        op = _Op()
        try:
            while data:
                op.pending = True
                ok = k.WriteFile(self._handle, data, len(data), None, ctypes.byref(op.ov))
                if not ok and ctypes.get_last_error() != ERROR_IO_PENDING:
                    op.pending = False
                    return False
                if _wait([self._stop_event, op.event]) != 1:      # the stop first, as above
                    op.cancel(self._handle)
                    return False
                try:
                    data = data[op.result(self._handle):]
                except OSError:
                    return False
            return True
        finally:
            op.free()


# -- the window's side ------------------------------------------------------------ #
class Listener:
    """Waits for clients on a pipe of its own; ``on_connection(conn)`` for each.

    ``name`` is the pipe's name, made here; the caller publishes it (``discovery``).
    """

    def __init__(self, on_connection: Callable[[PipeConnection], None],
                 sddl: Optional[str] = None) -> None:
        self.name = PREFIX + uuid.uuid4().hex
        self._on_connection = on_connection
        self._last: Optional[PipeConnection] = None
        self._sd = self._waiting = None
        try:
            self._sa, self._sd = _attributes(sddl or descriptor(user_sid()))
            self._waiting = self._create(first=True)
            self._stop_event = _event()
        except OSError as exc:
            k, _a = _api()          # what was made before the failure: ``close`` never runs
            if self._waiting is not None:
                k.CloseHandle(self._waiting)
            if self._sd is not None:
                k.LocalFree(self._sd)
            raise Unavailable(f"the pipe could not be made: {exc.strerror}") from exc
        self._thread = threading.Thread(target=self._accept, name="window-channel",
                                        daemon=True)
        self._thread.start()

    def _create(self, first: bool):
        k, _a = _api()
        mode = _PIPE_ACCESS_DUPLEX | _FLAG_OVERLAPPED | (_FIRST_PIPE_INSTANCE if first else 0)
        handle = k.CreateNamedPipeW(self.name, mode, _REJECT_REMOTE_CLIENTS, MAX_INSTANCES,
                                    BUFFER, BUFFER, 0, ctypes.byref(self._sa))
        if handle in (None, _INVALID):
            raise _error("CreateNamedPipe")
        return handle

    def _accept(self) -> None:
        op = _Op()
        try:
            while self._waiting is not None:
                came = self._connect(op)
                if came is None:
                    return
                if came:
                    self._hand_on()
                else:
                    self._replace_waiting()
        finally:
            op.free()

    def _connect(self, op: _Op) -> Optional[bool]:
        """Wait for a client on the waiting instance: True when one came, False when
        that instance must be replaced, None when the listener is closing."""
        k, _a = _api()
        op.pending = True
        done = k.ConnectNamedPipe(self._waiting, ctypes.byref(op.ov))
        code = 0 if done else ctypes.get_last_error()
        if code != ERROR_IO_PENDING:
            op.pending = False
            return code in (0, ERROR_PIPE_CONNECTED)
        if _wait([op.event, self._stop_event]) != 0:
            op.cancel(self._waiting)
            return None
        try:
            op.result(self._waiting)
        except OSError:
            return False                # that client left before we saw it
        return True

    def _hand_on(self) -> None:
        k, _a = _api()
        handle = self._waiting
        # The next instance BEFORE this connection is handed on: until then this one
        # holds the name, so a client coming in between finds a pipe and not "no such
        # pipe". Measured 2026-12-08: a client that left at once let its instance close
        # before the next was made, and 1 open in 10 that came then heard "not open".
        # When none can be made now (all in use, or no right to a second one), the
        # next is waited for after the hand-on.
        self._waiting = self._spare()
        pid = wintypes.ULONG()
        k.GetNamedPipeClientProcessId(handle, ctypes.byref(pid))
        self._last = PipeConnection(handle, int(pid.value) or None)
        self._on_connection(self._last)
        if self._waiting is None:
            self._waiting = self._next_instance()

    def _spare(self):
        """Another instance now, or None when one cannot be made at this moment."""
        try:
            return self._create(first=False)
        except OSError:
            return None

    def _next_instance(self):
        """The instance the next client will get; waits while all are in use, and
        while the one connection is open when no second instance may be made (a
        window without administrator rights, see the module docstring)."""
        while _wait([self._stop_event], 0) != 0:
            try:
                return self._create(first=False)
            except OSError as exc:
                if exc.errno == ERROR_ACCESS_DENIED and self._last is not None:
                    return self._again_after(self._last)
                if exc.errno != ERROR_PIPE_BUSY:
                    return None
            time.sleep(0.5)
        return None

    def _again_after(self, conn: PipeConnection):
        """The first instance again, once ``conn`` has ended; None when closing."""
        while _wait([self._stop_event], 0) != 0:
            if not conn.closed.wait(0.25):
                continue
            try:
                return self._create(first=True)
            except OSError:
                time.sleep(0.25)        # the name is still held: try again
        return None

    def _replace_waiting(self) -> None:
        _api()[0].CloseHandle(self._waiting)
        self._waiting = self._next_instance()

    def close(self) -> None:
        """No new clients from now; the connections already made end on their own.
        A second call does nothing."""
        if self._sd is None:
            return
        k, _a = _api()
        k.SetEvent(self._stop_event)
        self._thread.join(5)
        if self._waiting is not None:
            k.CloseHandle(self._waiting)
            self._waiting = None
        if not self._thread.is_alive():     # never under a thread that still waits on it
            k.CloseHandle(self._stop_event)
        k.LocalFree(self._sd)
        self._sd = None


# -- the assistant's side --------------------------------------------------------- #
def _refused(code: int) -> str:
    """Why ``connect`` gave up, from the last Windows error."""
    if code == ERROR_PIPE_BUSY:
        return "the window is busy with other assistant apps"
    if code == ERROR_ACCESS_DENIED:
        return NETWORK_SIGN_IN if network_sign_in() else OTHER_ACCOUNT
    return "the window is not open"


def connect(name: str, server_pid: int, timeout: float = 2.0) -> PipeConnection:
    """Open the window's pipe; ``Unreachable`` with the reason when that cannot be."""
    k, _a = _api()
    if not name.startswith(PREFIX):
        raise Unreachable("the window's file names a pipe that is not the window's")
    deadline = time.monotonic() + timeout
    gap_ends: Optional[float] = None
    while True:
        handle = k.CreateFileW(name, CLIENT_RIGHTS, 0, None, _OPEN_EXISTING,
                               _FLAG_OVERLAPPED | _SQOS_PRESENT | _IDENTIFICATION, None)
        if handle not in (None, _INVALID):
            break
        code = ctypes.get_last_error()
        now = time.monotonic()
        if code != ERROR_FILE_NOT_FOUND:
            gap_ends = None
        elif gap_ends is None:
            gap_ends = min(now + GAP_S, deadline)
        if code == ERROR_PIPE_BUSY and now < deadline:
            k.WaitNamedPipeW(name, max(1, int((deadline - now) * 1000)))
            continue
        if gap_ends is not None and now < gap_ends:
            time.sleep(0.02)
            continue
        raise Unreachable(_refused(code))
    pid = wintypes.ULONG()
    if not k.GetNamedPipeServerProcessId(handle, ctypes.byref(pid)) or pid.value != server_pid:
        k.CloseHandle(handle)
        raise Unreachable("the pipe does not belong to the window that wrote the file")
    return PipeConnection(handle, int(pid.value))
