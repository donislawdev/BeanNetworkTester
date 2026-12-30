"""What Qt is started with on this system, and can a window open here at all?

On Linux Qt does not say no: without a screen, or without a library of the system that it needs, it ends
the whole program at once. So both are asked for first, and the answer is an ordinary exception.
"""
import ctypes
import os
import sys

# Qt's newer list of fonts draws the same letters and takes 43 MB more as soon as one Chinese, Japanese or
# Korean sign is on the screen: 127 MB against 84 (PySide 6.12.1, measured 2026-12-29).
WINDOWS = ["-platform", "windows:fontengine=gdi"]
PLUGIN = ("Qt", "plugins", "platforms", "libqxcb.so")


class NoScreen(Exception):
    """There is nothing to open a window on."""


def arguments(toolkit, environ=None, load=ctypes.CDLL):
    """What to start Qt with. ``toolkit`` is the folder PySide6 stands in.

    X11 wherever it answers, on a Wayland desktop too: there a program may not say where its window
    stands, nor keep the small clock above the others, and the copy started as administrator has X11
    only. Given to Qt as an argument, because the programs we start would inherit a variable."""
    environ = os.environ if environ is None else environ
    if environ.get("QT_QPA_PLATFORM"):
        return []
    if not sys.platform.startswith("linux"):
        return list(WINDOWS) if sys.platform == "win32" else []
    try:
        if environ.get("DISPLAY") and _answers(load("libxcb.so.1")):
            load(os.path.join(toolkit, *PLUGIN))
            return ["-platform", "xcb"]
    except OSError as missing:
        if not environ.get("WAYLAND_DISPLAY"):
            raise ImportError(str(missing), name="PySide6") from missing
    if environ.get("WAYLAND_DISPLAY"):
        return ["-platform", "wayland"]
    raise NoScreen("no screen answers here")


def sees_through(platform, load=None):
    """Does this system draw a window without a ground see-through? X11 does it only while a compositor runs, and
    that one owns a name of its own there. Without it, what should be clear comes out black."""
    if platform != "xcb":
        return True
    from ..globalkeys import x11            # Windows would load it for nothing
    try:
        lib = (load or x11.libx11)()
        display = lib.XOpenDisplay(None)
        if not display:
            return False
        try:
            name = b"_NET_WM_CM_S%d" % lib.XDefaultScreen(display)
            return bool(lib.XGetSelectionOwner(display, lib.XInternAtom(display, name, 0)))
        finally:
            lib.XCloseDisplay(display)
    except (OSError, AttributeError):       # not known: the plain box looks right everywhere
        return False


def _answers(xcb):
    xcb.xcb_connect.restype = ctypes.c_void_p
    xcb.xcb_connect.argtypes = (ctypes.c_char_p, ctypes.c_void_p)
    xcb.xcb_connection_has_error.argtypes = xcb.xcb_disconnect.argtypes = (ctypes.c_void_p,)
    line = xcb.xcb_connect(None, None)          # never null: a failed one is an object that says so
    try:
        return not xcb.xcb_connection_has_error(line)
    finally:
        xcb.xcb_disconnect(line)
