"""Global shortcuts on Windows: ``RegisterHotKey`` on a thread of its own.

``RegisterHotKey(NULL, id, ...)`` ties the chord to the CALLING thread: Windows
posts ``WM_HOTKEY`` to that thread's message queue, and only that thread may
``UnregisterHotKey`` it (Microsoft documentation, read 2026-12-01). So one thread
does all three - registers, pumps ``GetMessageW`` and lets go - and the window talks
to it by posting it messages: ``_WM_BIND`` with a new table, ``WM_QUIT`` to end.
The owner's Naughty Keyboard runs the same shape (its decision D55): one thread
that registers and pumps, released on its own thread, "taken" told apart by
``ERROR_HOTKEY_ALREADY_REGISTERED``.

``MOD_NOREPEAT`` rides on every chord (``hotkeys.win32_hotkey``): a held START/STOP
fires once, not once per keyboard auto-repeat.

The thread is a daemon: a process that ends lets its hot keys go with it, so a
window closed without ``close()`` leaves nothing registered behind.
"""
import ctypes
import queue
import threading
from ctypes import wintypes

from .. import crashlog, hotkeys
from .common import FAILED, OK, TAKEN, Registration

WM_QUIT = 0x0012
WM_HOTKEY = 0x0312
_WM_BIND = 0x8000 + 0x311         # WM_APP + something of ours
PM_NOREMOVE = 0x0000
ERROR_HOTKEY_ALREADY_REGISTERED = 1409
WAIT_S = 3.0                       # for the thread to start, or to answer a bind

_USER32 = [None]


def _user32():
    """user32 with full prototypes for the five calls this module makes. Cached.

    Its own ``WinDLL`` rather than ``winenv.user32()``: prototypes belong to the
    binding object, and these are this module's business."""
    if _USER32[0] is None:
        lib = ctypes.WinDLL("user32", use_last_error=True)
        lib.RegisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int, wintypes.UINT,
                                       wintypes.UINT]
        lib.RegisterHotKey.restype = wintypes.BOOL
        lib.UnregisterHotKey.argtypes = [wintypes.HWND, ctypes.c_int]
        lib.UnregisterHotKey.restype = wintypes.BOOL
        lib.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                                    wintypes.UINT, wintypes.UINT]
        lib.GetMessageW.restype = wintypes.BOOL          # -1 on error, 0 on WM_QUIT
        lib.PeekMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND,
                                     wintypes.UINT, wintypes.UINT, wintypes.UINT]
        lib.PeekMessageW.restype = wintypes.BOOL
        lib.PostThreadMessageW.argtypes = [wintypes.DWORD, wintypes.UINT,
                                           wintypes.WPARAM, wintypes.LPARAM]
        lib.PostThreadMessageW.restype = wintypes.BOOL
        _USER32[0] = lib
    return _USER32[0]


class WindowsHotkeys:
    def __init__(self, user32=None):
        self.fired = queue.Queue()
        self._user32 = user32
        self._lock = threading.Lock()
        self._thread = None
        self._thread_id = None
        self._ready = threading.Event()
        self._answered = threading.Event()
        self._pending = []
        self._results = []

    # -- the window's side --------------------------------------------------- #
    def bind(self, table):
        table = list(table)
        with self._lock:
            if not self._start():
                return [Registration(action, FAILED, "thread") for action, _ in table]
            self._pending = table
            self._results = []               # an earlier bind's answer is not this one's
            self._answered.clear()
            posted = self._lib().PostThreadMessageW(self._thread_id, _WM_BIND, 0, 0)
            if not posted or not self._answered.wait(WAIT_S):
                return [Registration(action, FAILED, "no answer") for action, _ in table]
            return list(self._results)

    def results(self):
        """The newest answer - also one that came after ``bind`` stopped waiting,
        which Settings then shows instead of "no answer" (``globalkeys`` contract)."""
        return list(self._results)

    def close(self):
        with self._lock:
            thread, self._thread = self._thread, None
            if thread is None or not thread.is_alive():
                return
            with crashlog.quiet("globalkeys.windows"):
                self._lib().PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
            thread.join(WAIT_S)

    def _lib(self):
        return self._user32 or _user32()

    def _start(self):
        if self._thread is not None and self._thread.is_alive():
            return True
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, name="bnt-hotkeys",
                                        daemon=True)
        self._thread.start()
        return self._ready.wait(WAIT_S)

    # -- the thread that owns the hot keys ----------------------------------- #
    def _run(self):
        lib = self._lib()
        msg = wintypes.MSG()
        # A thread has no message queue until it asks for a message: PostThreadMessage
        # to it would fail. One peek makes the queue before anyone is told it is ready.
        lib.PeekMessageW(ctypes.byref(msg), None, 0, 0, PM_NOREMOVE)
        self._thread_id = threading.get_native_id()
        self._ready.set()
        registered = {}                          # hot key id -> action id
        try:
            while lib.GetMessageW(ctypes.byref(msg), None, 0, 0) not in (0, -1):
                registered = self._handle(lib, msg, registered)
        finally:                                 # 0 = WM_QUIT, -1 = the call failed
            for number in registered:
                lib.UnregisterHotKey(None, number)

    def _handle(self, lib, msg, registered):
        if msg.message == WM_HOTKEY:
            action = registered.get(int(msg.wParam))
            if action is not None:
                self.fired.put(action)
        elif msg.message == _WM_BIND:
            return self._rebind(lib, registered)
        return registered

    def _rebind(self, lib, registered):
        for number in registered:
            lib.UnregisterHotKey(None, number)
        now, results = {}, []
        for number, (action, chord) in enumerate(self._pending, start=1):
            mods, vk = hotkeys.win32_hotkey(chord)
            if lib.RegisterHotKey(None, number, mods, vk):
                now[number] = action
                results.append(Registration(action, OK))
                continue
            error = ctypes.get_last_error()
            results.append(Registration(
                action, TAKEN if error == ERROR_HOTKEY_ALREADY_REGISTERED else FAILED,
                "" if error == ERROR_HOTKEY_ALREADY_REGISTERED else str(error)))
        self._results = results
        self._answered.set()
        return now
