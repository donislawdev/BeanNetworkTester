"""The new window (``beantester/window``) for a test: an empty data folder, made-up traffic, no screen.

``running(folder)`` is everything behind the window and needs no toolkit. ``shown(folder)`` puts the real
window of the real toolkit on top of it, drawn into memory. Nothing opens a driver or shows on a screen.
"""
import contextlib
import functools
import os
import sys
import threading

import pytest

from beantester import crashlog, paths
from beantester.gui import csv_export
from beantester.gui.profiles import ProfileStore
from beantester.gui.ui_state import UiStateStore
from beantester.synthetic import SyntheticDivert
from beantester.window.core import state

UI_FILE, PROFILES_FILE = (os.path.basename(path) for path in (paths.UI_STATE_FILE, paths.PROFILE_FILE))

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
QT_MUST_BE_THERE = "BEAN_TEST_QT"       # CI sets it: there a missing toolkit is a fault, not a reason to skip


def needs_qt():
    """At the top of a test file that draws. The jobs that install no toolkit skip the file."""
    if not os.environ.get(QT_MUST_BE_THERE):
        pytest.importorskip("PySide6.QtWidgets")


@contextlib.contextmanager
def data_folder(folder):
    """The program's data in ``folder``, and what a program installs in its process taken away after.

    The two stores and the file of the counters learn their paths when they are imported, so the variable
    alone would leave them at the files of whoever runs the tests."""
    before = os.environ.get(paths.DATA_DIR_ENV), sys.excepthook, threading.excepthook, csv_export.CSV_FILE
    folder = str(folder)
    os.environ[paths.DATA_DIR_ENV] = folder
    state.UiStateStore = functools.partial(UiStateStore, os.path.join(folder, UI_FILE))
    state.ProfileStore = functools.partial(ProfileStore, os.path.join(folder, PROFILES_FILE))
    csv_export.CSV_FILE = os.path.join(folder, paths.STATS_CSV_NAME)
    try:
        yield folder
    finally:
        state.UiStateStore, state.ProfileStore = UiStateStore, ProfileStore
        env, sys.excepthook, threading.excepthook, csv_export.CSV_FILE = before
        crashlog.set_context_provider(None)
        if env is None:
            del os.environ[paths.DATA_DIR_ENV]
        else:
            os.environ[paths.DATA_DIR_ENV] = env


class Told:
    """A ``Desk`` that writes down what the program asks of it. ``answer`` = what the person says to a
    question, ``path`` = the file they choose, ``typed`` = the name they give (None = they changed their mind)."""

    def __init__(self):
        self.answer, self.path, self.clipboard, self.typed = True, "", "", None
        self.asked, self.faults, self.flashes, self.waiting, self.soon = [], [], 0, [], []
        self.here, self.offers, self.folders, self.takes = True, [], [], True
        self.told = []          # what was said beside the place of the press

    def wake(self):
        pass

    def later(self, ms, call):
        """Kept, not called: some of it asks to be called again and again."""
        (self.waiting if ms else self.soon).append(call)

    def turn(self):
        """What a window does with the next turn of its loop."""
        while self.soon:
            self.soon.pop(0)()

    def copy(self, text):
        self.clipboard = text
        return True

    def tell(self, words, good=True):
        self.told.append((words, good))

    def flash(self):
        self.flashes += 1

    def fault(self, title, text):
        self.faults.append((title, text))

    def sure(self, title, _text, _action, _loses=True):
        self.asked.append(title)
        return self.answer

    def free(self):
        return self.here

    def offer(self, title, text, link, after):
        self.offers.append((title, text, link, after))

    def name(self, title, _text, _now):
        self.asked.append(title)
        return self.typed

    def note(self, title, _text, _now, _longest):
        self.asked.append(title)
        return self.typed

    def save_path(self, _title, _folder, _name, _ext):
        return self.path

    def open_folder(self, path):
        self.folders.append(path)
        return self.takes

    def open_path(self, _title, _folder=""):
        return self.path


def program(open_divert=None):
    """The program behind a window. Inside ``data_folder``."""
    made = state.State(open_divert=open_divert or (lambda: SyntheticDivert(gen_kbps=2600)))
    made.may_capture = True
    made.desk = Told()
    return made


@contextlib.contextmanager
def running(folder, **files):
    """A program in ``folder``, closed at the end. ``ui`` and ``profiles`` = the bytes its files already hold."""
    with data_folder(folder):
        for name, data in files.items():
            with open(os.path.join(str(folder), {"ui": UI_FILE, "profiles": PROFILES_FILE}[name]), "wb") as file:
                file.write(data)
        made = program()
        try:
            yield made
        finally:
            made.closing()
            made.session.wait()
            made.close()


def until(done, tick, seconds=20):
    """Ticks until ``done()``. A loaded computer gets the time it needs, a fast one does not wait."""
    import time
    end = time.monotonic() + seconds
    while not done():
        assert time.monotonic() < end, "it did not happen in time"
        tick()
        time.sleep(0.01)


# -- the real window --------------------------------------------------------------------------------------- #
def app():
    """The one QApplication a process can have, in the theme and the sizes of a fresh program.

    Drawing into memory, Qt finds no font of Windows by itself and gives every letter the same width, so
    a ruler of words would measure nonsense. ``test_window_look.py`` holds the letters to be real."""
    if sys.platform == "win32":
        os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ["SystemRoot"], "Fonts"))
    if os.environ["QT_QPA_PLATFORM"] == "offscreen":        # its own screen is 800 x 800, the least of ours is Full HD
        screen = os.path.relpath(os.path.join(os.path.dirname(__file__), "window_screen.json"))
        os.environ["QT_QPA_PLATFORM"] = f"offscreen:configfile={screen}"
    from PySide6.QtWidgets import QApplication

    from beantester.window.look.theme import FIXED, theme
    out = QApplication.instance() or QApplication([])
    if theme.active is None:
        if sys.platform == "win32":
            font = out.font()
            font.setFamily("Segoe UI")
            out.setFont(font)
            FIXED["offscreen"] = FIXED["windows"]       # the letters of columns, that Qt does not find here either
        theme.start(out)
    theme.set_scale(out, 1.0, 1.0)
    theme.choose(out, "dark")
    return out


def bury(widget):
    """Deletes it now. What was connected to it goes with it, so nothing of it answers in the next test."""
    from PySide6.QtCore import QCoreApplication, QEvent
    widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@contextlib.contextmanager
def shown(folder, size=(1360, 860), language="en", **files):
    """The window of a program in ``folder``, on a screen in memory. Closed at the end. Without ``size`` it
    stands where the program puts it."""
    from PySide6.QtGui import QIcon

    from beantester.i18n import set_language
    from beantester.window import start
    from beantester.window.shell.window import Window
    out = app()
    with running(folder, **files) as made:
        set_language(language)
        start.dress(out, made.prefs)
        icon = QIcon(str(paths.resource_path("bean.ico")))
        window = Window(made, icon, start.running_icon(icon))
        desk = made.desk = asked_desk(window)
        if size:
            window.resize(*size)
        window.show()
        out.processEvents()
        try:
            yield window
        finally:
            desk.answer = True
            window.close()
            made.session.wait()         # what is still under way is told to a window that is there
            bury(window)
    app()


def asked_desk(window):
    """The desk of the real window, but for what waits for a person: that is written down and answered."""
    from beantester.window.shell.desk import WindowDesk

    class Asked(WindowDesk):
        answer, path, typed = True, "", None
        sure, name, fault, offer = Told.sure, Told.name, Told.fault, Told.offer
        save_path, open_path = Told.save_path, Told.open_path

    out = Asked(window, window.program.settle)
    out.asked, out.faults, out.offers = [], [], []
    return out
