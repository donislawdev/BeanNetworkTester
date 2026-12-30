"""Where the new window opens on Linux, and what the command line says when it cannot open."""
import ctypes
import os
import sys

import pytest

from beantester import cli, exitcodes, linuxenv
from beantester.window import screen

QT = "/opt/PySide6"
X11, WAYLAND = ["-platform", "xcb"], ["-platform", "wayland"]


class _Xcb:
    """The library of the system: whether a screen answers is ``fault``."""

    def __init__(self, fault):
        def has_error(line):
            return fault if line == 77 else pytest.fail("asked about another line")
        self.closed = []
        self.xcb_connect = lambda _name, _number: 77
        self.xcb_connection_has_error = has_error
        self.xcb_disconnect = lambda line: self.closed.append(line)


class _System:
    def __init__(self, answers=True, missing=()):
        self.xcb, self.missing, self.loaded = _Xcb(0 if answers else 1), missing, []

    def load(self, name):
        self.loaded.append(name)
        if any(part in name for part in self.missing):
            raise OSError(f"{self.missing[0]}: cannot open shared object file: No such file or directory")
        return self.xcb


@pytest.fixture
def linux(monkeypatch):
    monkeypatch.setattr(sys, "platform", "linux")


@pytest.mark.usefixtures("linux")
@pytest.mark.parametrize("environ, answers, wanted", [
    ({"DISPLAY": ":0"}, True, X11),
    ({"DISPLAY": ":0", "WAYLAND_DISPLAY": "wayland-0"}, True, X11),
    ({"DISPLAY": ":9", "WAYLAND_DISPLAY": "wayland-0"}, False, WAYLAND),
    ({"WAYLAND_DISPLAY": "wayland-0"}, True, WAYLAND),
    ({"DISPLAY": ":0", "QT_QPA_PLATFORM": "offscreen"}, True, [])])
def test_x11_where_it_answers_then_wayland(environ, answers, wanted):
    system = _System(answers)
    assert screen.arguments(QT, environ, system.load) == wanted
    asked = "DISPLAY" in environ and wanted != []
    assert system.xcb.closed == ([77] if asked else []), "a line to the screen is always closed again"


@pytest.mark.usefixtures("linux")
@pytest.mark.parametrize("environ", [{}, {"DISPLAY": ""}, {"DISPLAY": ":9"}])
def test_no_screen_is_an_ordinary_error(environ):
    with pytest.raises(screen.NoScreen):
        screen.arguments(QT, environ, _System(answers=False).load)


@pytest.mark.usefixtures("linux")
@pytest.mark.parametrize("missing", ["libxcb.so.1", "libxcb-cursor.so.0"])
def test_a_missing_library_is_named_or_wayland_is_taken(missing):
    system = _System(missing=[missing] if "cursor" not in missing else [missing, "libqxcb.so"])
    with pytest.raises(ImportError, match=missing) as said:
        screen.arguments(QT, {"DISPLAY": ":0"}, system.load)
    assert said.value.name == "PySide6"
    assert screen.arguments(QT, {"DISPLAY": ":0", "WAYLAND_DISPLAY": "w"}, system.load) == WAYLAND


@pytest.mark.parametrize("system, wanted", [("win32", ["-platform", "windows:fontengine=gdi"]), ("darwin", [])])
def test_only_linux_is_asked(monkeypatch, system, wanted):
    monkeypatch.setattr(sys, "platform", system)
    def load(_name):
        pytest.fail("a library of Linux was loaded")
    assert screen.arguments(QT, {}, load) == wanted
    assert screen.arguments(QT, {"QT_QPA_PLATFORM": "offscreen"}, load) == [], "what a person asked for goes first"


@pytest.mark.skipif(not os.path.exists("/proc/version"), reason="asks the real library of Linux")
def test_the_real_library_says_that_nobody_answers(monkeypatch):
    try:
        ctypes.CDLL("libxcb.so.1")
    except OSError:
        pytest.skip("this system has no libxcb")
    monkeypatch.setenv("DISPLAY", ":987")
    with pytest.raises(screen.NoScreen):
        screen.arguments(QT, {"DISPLAY": ":987"})


class _X11:
    """libX11 with a compositor (``owner``) or without one."""

    def __init__(self, owner=0, display=5):
        self.owner, self.display, self.asked, self.open = owner, display, [], 0

    def XOpenDisplay(self, _name):
        self.open += bool(self.display)
        return self.display

    def XCloseDisplay(self, _display):
        self.open -= 1

    def XDefaultScreen(self, _display):
        return 1

    def XInternAtom(self, _display, name, only_if_there):
        self.asked.append((name, only_if_there))
        return 300

    def XGetSelectionOwner(self, _display, atom):
        return self.owner if atom == 300 else pytest.fail("asked for another name")


@pytest.mark.parametrize("lib, wanted", [(_X11(owner=9), True), (_X11(owner=0), False), (_X11(display=None), False)])
def test_a_desktop_without_a_compositor_gets_plain_boxes(lib, wanted):
    assert screen.sees_through("xcb", lambda: lib) is wanted
    assert lib.open == 0 and lib.asked in ([(b"_NET_WM_CM_S1", 0)], [])


def test_only_x11_is_asked_for_a_compositor():
    def load():
        raise OSError("no libX11 here")
    assert screen.sees_through("windows", load) and screen.sees_through("wayland", load)
    assert not screen.sees_through("xcb", load), "a plain box looks right everywhere"


# -- what a person reads ----------------------------------------------------------------------------------- #
def ended(monkeypatch, capsys, error):
    """The program started without options, and a window that ends with ``error``."""
    def run():
        raise error
    monkeypatch.setattr("beantester.window.run", run)
    monkeypatch.setattr(cli.winenv, "is_admin", lambda: True)
    monkeypatch.setattr(cli.linuxenv, "wants_root", lambda: False)
    monkeypatch.setattr(cli.linuxenv, "take_desktop", lambda **_how: None)
    monkeypatch.setattr(cli.crashlog, "arm_native", lambda *_a, **_k: None)
    return cli._run_gui([]), capsys.readouterr().err


@pytest.mark.parametrize("error, said", [
    (ModuleNotFoundError("No module named 'PySide6'", name="PySide6"), "The window needs PySide6"),
    (ImportError("libxcb-cursor.so.0: cannot open shared object file", name="PySide6"), "needs libxcb-cursor.so.0 from the system"),
    (screen.NoScreen("no screen answers here"), "There is no screen here to open a window on")])
def test_the_command_line_says_why_there_is_no_window(monkeypatch, capsys, tmp_path, error, said):
    monkeypatch.setattr(cli.linuxenv, "started_by_pkexec", lambda: False)
    monkeypatch.setattr(cli.crashlog, "record", lambda *_a, **_k: pytest.fail("nothing broke, it is no crash"))
    code, words = ended(monkeypatch, capsys, error)
    assert code == exitcodes.RUNTIME and said in words
    assert "tkinter" not in words


def test_the_administrators_copy_without_a_screen_hands_back(monkeypatch, capsys):
    """The person's own copy opens the window then, see ``linuxenv.ask_for_root``."""
    monkeypatch.setattr(cli.linuxenv, "started_by_pkexec", lambda: True)
    assert ended(monkeypatch, capsys, screen.NoScreen("no"))[0] == linuxenv.NO_WINDOW
