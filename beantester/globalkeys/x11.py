"""Global shortcuts in an X11 session: ``XGrabKey`` on the root window (issue #311).
Runs in the person-side helper (``person_helper``), with the person's DISPLAY.

ONE thread owns the connection to the server - opens it, grabs, reads the events,
lets go - so no Xlib call ever runs on two threads (no ``XInitThreads`` needed).
The helper's requests reach it through a queue and a pipe it sleeps on together
with the server's socket.

What a grab needs, measured by the owner's Naughty Keyboard on a real Xorg (its
``linux_hotkeys.rs`` and OBS-215):

* a grab names EXACT modifiers, so each chord is grabbed four times - with and
  without Caps Lock (Lock) and Num Lock (Mod2) - or it dies when either is on;
* another client holding the chord answers ``BadAccess``, asynchronously: the
  grabs are followed by ``XSync`` and the error handler's record is read after it;
* a held key repeats as KeyPress events; with XKB's detectable auto-repeat on, a
  key counts as pressed again only after its KeyRelease;
* a layout toggle on the chord's two modifiers (``grp:alt_shift_toggle`` and its
  kind) eats the chord while the grab still "succeeds" - which is why the Linux
  defaults are the Ctrl+Alt family (``hotkeys.GLOBAL_ACTIONS``).
"""
import ctypes
import ctypes.util
import os
import queue
import select
import threading

from .. import crashlog, hotkeys
from .common import FAILED, OK, TAKEN

SHIFT, LOCK, CONTROL, MOD1, MOD2, MOD4 = 1, 2, 4, 8, 16, 64
_MASKS = {"Shift": SHIFT, "Ctrl": CONTROL, "Alt": MOD1, "Win": MOD4}
_LOCK_VARIANTS = (0, LOCK, MOD2, LOCK | MOD2)
_RELEVANT = SHIFT | CONTROL | MOD1 | MOD4
KEY_PRESS, KEY_RELEASE = 2, 3
BAD_ACCESS = 10
GRAB_MODE_ASYNC = 1


class XKeyEvent(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("serial", ctypes.c_ulong),
                ("send_event", ctypes.c_int), ("display", ctypes.c_void_p),
                ("window", ctypes.c_ulong), ("root", ctypes.c_ulong),
                ("subwindow", ctypes.c_ulong), ("time", ctypes.c_ulong),
                ("x", ctypes.c_int), ("y", ctypes.c_int), ("x_root", ctypes.c_int),
                ("y_root", ctypes.c_int), ("state", ctypes.c_uint),
                ("keycode", ctypes.c_uint), ("same_screen", ctypes.c_int)]


class XEvent(ctypes.Union):
    _fields_ = [("type", ctypes.c_int), ("xkey", XKeyEvent), ("pad", ctypes.c_long * 24)]


class XErrorEvent(ctypes.Structure):
    _fields_ = [("type", ctypes.c_int), ("display", ctypes.c_void_p),
                ("resourceid", ctypes.c_ulong), ("serial", ctypes.c_ulong),
                ("error_code", ctypes.c_ubyte), ("request_code", ctypes.c_ubyte),
                ("minor_code", ctypes.c_ubyte)]


ERROR_HANDLER = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p, ctypes.POINTER(XErrorEvent))


def libx11():                         # pragma: no cover - needs a system libX11
    """libX11 with prototypes for the calls below (every Display* is pointer-sized)."""
    lib = ctypes.CDLL(ctypes.util.find_library("X11") or "libX11.so.6")
    D, W, KS = ctypes.c_void_p, ctypes.c_ulong, ctypes.c_ulong
    for name, args, result in (
            ("XOpenDisplay", [ctypes.c_char_p], D),
            ("XCloseDisplay", [D], ctypes.c_int),
            ("XDefaultRootWindow", [D], W),
            ("XDefaultScreen", [D], ctypes.c_int),
            ("XInternAtom", [D, ctypes.c_char_p, ctypes.c_int], ctypes.c_ulong),
            ("XGetSelectionOwner", [D, ctypes.c_ulong], W),
            ("XConnectionNumber", [D], ctypes.c_int),
            ("XStringToKeysym", [ctypes.c_char_p], KS),
            ("XKeysymToKeycode", [D, KS], ctypes.c_ubyte),
            ("XGrabKey", [D, ctypes.c_int, ctypes.c_uint, W, ctypes.c_int, ctypes.c_int,
                          ctypes.c_int], ctypes.c_int),
            ("XUngrabKey", [D, ctypes.c_int, ctypes.c_uint, W], ctypes.c_int),
            ("XSync", [D, ctypes.c_int], ctypes.c_int),
            ("XPending", [D], ctypes.c_int),
            ("XNextEvent", [D, ctypes.POINTER(XEvent)], ctypes.c_int),
            ("XSetErrorHandler", [ERROR_HANDLER], ctypes.c_void_p),
            ("XkbSetDetectableAutoRepeat", [D, ctypes.c_int, ctypes.c_void_p], ctypes.c_int)):
        fn = getattr(lib, name)
        fn.argtypes, fn.restype = args, result
    return lib


def grab_masks(chord):
    """The four modifier states a chord is grabbed with (Lock and Num Lock or not)."""
    mods = 0
    for name in chord.mods:
        mods |= _MASKS[name]
    return [mods | variant for variant in _LOCK_VARIANTS]


def keysym_name(chord):
    key = chord.key
    if key in hotkeys.NAMED_KEYS:
        return hotkeys.NAMED_KEYS[key]
    return key.lower() if len(key) == 1 else key


class X11Grabs:
    def __init__(self, out, lib=None):
        self.out = out
        self._lib = lib
        self._requests: "queue.Queue" = queue.Queue()
        self._wake_r, self._wake_w = os.pipe()
        self._thread = threading.Thread(target=self._run, name="bnt-x11-keys", daemon=True)
        self._thread.start()

    def bind(self, table, _entry, seq=None):
        self._requests.put((list(table), seq))
        os.write(self._wake_w, b"b")

    def close(self):
        self._requests.put(None)
        os.write(self._wake_w, b"q")
        self._thread.join(3)
        if not self._thread.is_alive():      # nothing sleeps on the pipe any more
            for fd in (self._wake_r, self._wake_w):
                with crashlog.quiet("globalkeys.x11"):
                    os.close(fd)

    # -- the thread that owns the display -------------------------------------- #
    def _run(self):
        try:
            lib = self._lib or libx11()
            display = lib.XOpenDisplay(None)
        except OSError as exc:
            display, lib = None, None
            self.out({"op": "note", "text": f"libX11: {exc}"})
        if not display:
            self._refuse_all("no display")
            return
        errors = []

        def on_error(_display, event):
            errors.append(event.contents.error_code)
            return 0

        handler = ERROR_HANDLER(on_error)          # kept alive for the thread's life
        lib.XSetErrorHandler(handler)
        lib.XkbSetDetectableAutoRepeat(display, 1, None)
        root = lib.XDefaultRootWindow(display)
        grabbed = {}                               # (keycode, mods) -> action
        try:
            self._loop(lib, display, root, grabbed, errors)
        finally:
            for keycode, mods in grabbed:
                for variant in _LOCK_VARIANTS:
                    lib.XUngrabKey(display, keycode, mods | variant, root)
            with crashlog.quiet("globalkeys.x11"):
                lib.XCloseDisplay(display)

    def _loop(self, lib, display, root, grabbed, errors):
        """Sleep on the server's socket and the wake pipe together, until asked to stop."""
        down: "set[int]" = set()                    # keys pressed and not yet released
        server = lib.XConnectionNumber(display)
        while True:
            ready, _, _ = select.select([server, self._wake_r], [], [])
            if self._wake_r in ready:
                os.read(self._wake_r, 64)
                if not self._serve(lib, display, root, grabbed, errors):
                    return
            self._drain(lib, display, grabbed, down)

    def _serve(self, lib, display, root, grabbed, errors):
        """Apply the newest request; False when it is the request to stop."""
        request = None
        while not self._requests.empty():
            request = self._requests.get_nowait()
            if request is None:
                return False
        if request is None:
            return True
        table, seq = request
        for keycode, mods in grabbed:
            for variant in _LOCK_VARIANTS:
                lib.XUngrabKey(display, keycode, mods | variant, root)
        grabbed.clear()
        results = []
        for action, text, _description in table:
            chord = hotkeys.parse(text)
            keysym = lib.XStringToKeysym(keysym_name(chord).encode("ascii"))
            keycode = lib.XKeysymToKeycode(display, keysym) if keysym else 0
            if not keycode:
                results.append([action, FAILED, "no such key"])
                continue
            masks = grab_masks(chord)
            errors.clear()
            for mask in masks:
                lib.XGrabKey(display, keycode, mask, root, 1, GRAB_MODE_ASYNC,
                             GRAB_MODE_ASYNC)
            lib.XSync(display, 0)
            if BAD_ACCESS in errors:
                for mask in masks:
                    lib.XUngrabKey(display, keycode, mask, root)
                lib.XSync(display, 0)
                results.append([action, TAKEN, ""])
                continue
            grabbed[(keycode, masks[0])] = action
            results.append([action, OK, ""])
        self.out({"op": "bound", "seq": seq, "results": results})
        return True

    def _drain(self, lib, display, grabbed, down):
        event = XEvent()
        while lib.XPending(display):
            lib.XNextEvent(display, ctypes.byref(event))
            if event.type not in (KEY_PRESS, KEY_RELEASE):
                continue
            key = (event.xkey.keycode, event.xkey.state & _RELEVANT)
            if event.type == KEY_RELEASE:
                down.discard(event.xkey.keycode)
                continue
            action = grabbed.get(key)
            if action is not None and event.xkey.keycode not in down:
                down.add(event.xkey.keycode)
                self.out({"op": "fired", "action": action})

    def _refuse_all(self, why):
        while True:
            request = self._requests.get()
            if request is None:
                return
            table, seq = request
            self.out({"op": "bound", "seq": seq,
                      "results": [[action, FAILED, why] for action, _t, _d in table]})
