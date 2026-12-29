"""Random hands on the new window: presses, typing, pages, menus, dialogs, sizes, START and STOP.

For ``test_window_hands.py``. In the real window an exception out of a button ends in the crash log and
the person sees only that nothing happened, so here each one is kept, with the steps that led to it. A
complaint of Qt itself counts as well: it is the first sign of a widget used after its end.

Kept out on purpose: links, sounds, shortcuts of the whole system, other programs, the network, the
driver. Sessions run on made-up traffic.
"""
import os
import random
import socket
import subprocess
import sys
import traceback
import webbrowser

from PySide6.QtCore import QPoint, Qt, QtMsgType, qInstallMessageHandler
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (QAbstractButton, QApplication, QComboBox, QDialog, QLineEdit, QScrollArea,
                               QTableView)
from window_rulers import wait

from beantester import globalkeys, netlink, tcpreset
from beantester.gui import sound
from beantester.window.core.pages import PAGES
from beantester.window.widgets.popup import Menu

TEXTS = ["", "0", "1", "50", "100", "-1", "1e400", "abc", "0.5", "80,443", "re:[", "10.0.0.0/8", "!", "chrome.exe",
         "1:100:50", "1e-309", "99999999999", " 7 ", "3,5", "nan", chr(0x663), "re:(a+)+$", "::1", "-x", "*", "x" * 300,
         chr(0x105) + " <b>"]
SIZES = [(800, 480), (1000, 600), (1360, 860), (1920, 1040)]
# What Qt says of a screen in memory, not of the window.
OF_THE_TEST = ("This plugin does not support",)


def _refuse(*_args, **_kwargs):
    raise OSError("a test window starts no programs")


class Hands:
    def __init__(self, window, seed, folder, patch):
        self.window, self.program, self.dice = window, window.program, random.Random(seed)
        self.steps, self.found, self.deep = [], [], 0
        # What is saved goes into the folder of the test, never over a file of the repository.
        self.saves = ["", os.path.join(folder, "saved.json"), os.path.join(folder, "no such folder", "x.csv")]
        self.opens = [*self.saves, "README.md", *sorted(os.path.join("scenarios", name) for name in os.listdir("scenarios"))]
        patch.setattr(self.program.desk, "save_path", lambda *_a, **_k: self.dice.choice(self.saves), raising=False)
        patch.setattr(self.program.desk, "open_path", lambda *_a, **_k: self.dice.choice(self.opens), raising=False)
        self._no_outside_world(patch)
        patch.setattr(QDialog, "exec", lambda dialog: self._dialog(dialog))
        patch.setattr(Menu, "open_at", lambda menu, _where: self._menu(menu))
        patch.setattr(sys, "excepthook", lambda _kind, error, trace: self._raised(error, trace))
        patch.setattr(self.program, "fault", lambda error, *_: self._raised(error, error.__traceback__))
        self._before = qInstallMessageHandler(self._complaint)

    def _no_outside_world(self, patch):
        """Everything that would leave this process, answered here instead."""
        patch.setattr(webbrowser, "open_new_tab", lambda *_a, **_k: True)
        patch.setattr(sound, "play", lambda *_a, **_k: None)
        patch.setattr(globalkeys, "backend", lambda *_a, **_k: None)
        patch.setattr(subprocess, "Popen", _refuse)
        patch.setattr(tcpreset, "reset", lambda *_a: tcpreset.Outcome(tcpreset.GONE))
        for way_out in ("connect", "connect_ex", "send", "sendall", "sendto", "sendmsg"):
            really = getattr(socket.socket, way_out, None)
            if really is not None:
                patch.setattr(socket.socket, way_out, self._locked(really, way_out), raising=False)

    def _locked(self, really, way_out):
        """What Linux is asked about itself goes through a socket too, to its kernel and no further. And
        connecting a UDP socket sends nothing: that is how the program learns its own address."""
        def send(sock, *args, **kwargs):
            if sock.family == netlink.AF_NETLINK or (way_out == "connect" and sock.type == socket.SOCK_DGRAM):
                return really(sock, *args, **kwargs)
            self._add("something in the window tried to send to the network", traceback.extract_stack())
            raise OSError("a test window sends nothing")
        return send

    # -- what went wrong ------------------------------------------------------------------------------- #
    def _add(self, words, stack):
        where = " > ".join(f"{os.path.basename(f.filename)}:{f.lineno} {f.name}" for f in stack
                           if "beantester" in f.filename)
        self.found.append(f"{words} ({where}) after: {'; '.join(self.steps[-6:])}")

    def _raised(self, error, trace):
        self._add(f"{type(error).__name__}: {error}", traceback.extract_tb(trace))

    def _complaint(self, kind, _context, text):
        if kind != QtMsgType.QtDebugMsg and not text.startswith(OF_THE_TEST):
            self._add(f"Qt: {text}", traceback.extract_stack())

    # -- windows and menus that wait for a person ---------------------------------------------------------- #
    def _dialog(self, dialog):
        """Some presses in it, then an answer."""
        self.deep += 1
        dialog.show()
        wait()
        if self.deep < 3:
            for _ in range(self.dice.randrange(4)):
                self.one([self.press, self.type, self.choose], dialog)
        done = dialog.result() if not dialog.isVisible() else None
        if done is None:
            done = self.dice.choice((QDialog.DialogCode.Accepted, QDialog.DialogCode.Rejected))
            dialog.done(done)
        self.deep -= 1
        return int(done)

    def _menu(self, menu):
        self._pick(menu)
        menu.deleteLater()

    def _pick(self, menu):
        lines = [one for one in self._lines(menu) if one.isEnabled() and not one.isSeparator()]
        if lines and self.dice.random() < 0.8:
            chosen = self.dice.choice(lines)
            self.steps.append(f"menu {chosen.text()!r}")
            chosen.trigger()

    def _lines(self, menu):
        for action in menu.actions():
            yield from self._lines(action.menu()) if action.menu() else [action]

    # -- what a hand can do ------------------------------------------------------------------------------------- #
    def _any(self, kind, top):
        there = [w for w in (top or self.window).findChildren(kind) if w.isVisible() and w.isEnabled()]
        return self.dice.choice(there) if there else None

    def press(self, top=None):
        button = self._any(QAbstractButton, top)
        if button is not None:
            self.steps.append(f"press {(button.accessibleName() or button.text())[:30]!r}")
            button.click()
            hangs = QApplication.activePopupWidget()
            if isinstance(hangs, Menu):                 # a button that has a menu of its own keeps it
                self._pick(hangs)
                hangs.close()

    def type(self, top=None):
        field = self._any(QLineEdit, top)
        if field is not None and not field.isReadOnly():
            text = self.dice.choice(TEXTS)
            self.steps.append(f"type {text[:20]!r} in {field.accessibleName()[:30]!r}")
            field.setFocus()
            field.selectAll()
            field.insert(text)
            if self.dice.random() < 0.5:
                QTest.keyClick(field, Qt.Key.Key_Return)
            if self.dice.random() < 0.5:
                field.clearFocus()

    def choose(self, top=None):
        box = self._any(QComboBox, top)
        if box is not None and box.count():
            at = self.dice.randrange(box.count())
            if box.model().item(at).isEnabled():
                self.steps.append(f"choose {box.itemText(at)[:30]!r} in {box.accessibleName()[:30]!r}")
                box.setCurrentIndex(at)

    def turn(self, _top=None):
        """Another page, or another tab of this one."""
        view = self.window.pages[self.program.page][0]
        if hasattr(view, "tabs") and self.dice.random() < 0.6:
            tab = self.dice.choice([one for one in view.tabs.items if not one.isHidden()])
            self.steps.append(f"tab {tab.text()!r}")
            tab.click()
        else:
            page = self.dice.choice(list(PAGES))
            self.steps.append(f"page {page}")
            self.program.go(page)

    def table(self, _top=None):
        view = self._any(QTableView, None)
        if view is None:
            return
        head, model = view.horizontalHeader(), view.model()
        if self.dice.random() < 0.4 or not model.rowCount():
            at = self.dice.randrange(head.count())
            self.steps.append(f"head {at}")
            if self.dice.random() < 0.5:
                head.sectionClicked.emit(at)
            else:
                head.customContextMenuRequested.emit(QPoint(head.sectionViewportPosition(at) + 2, 2))
            return
        row = self.dice.randrange(model.rowCount())
        self.steps.append(f"row {row}")
        view.selectRow(row)
        view.scrollToBottom() if self.dice.random() < 0.3 else None
        view.open_menu(model.index(row, self.dice.randrange(head.count())), QPoint(5, 5))

    def keys(self, _top=None):
        wanted = self.dice.choice(["Ctrl+F", "Ctrl+L", "Ctrl++", "Ctrl+-", "Ctrl+0", "Ctrl+1", "Ctrl+2", "Ctrl+3", "Tab",
                                   "Ctrl+Shift+K", "Escape", "Space", "Down", "PgDown"])
        self.steps.append(f"keys {wanted}")
        QTest.keySequence(QApplication.focusWidget() or self.window, wanted)

    def pull(self, _top=None):
        """Another size of the window, or a page scrolled."""
        area = self._any(QScrollArea, None)
        if area is not None and self.dice.random() < 0.5:
            bar = area.verticalScrollBar()
            bar.setValue(self.dice.randint(0, bar.maximum()))
        else:
            size = self.dice.choice(SIZES)
            self.steps.append(f"size {size}")
            self.window.resize(*size)

    def session(self, _top=None):
        self.steps.append("start or stop")
        self.program.session.toggle()

    def network(self, _top=None):
        """Own networks come and go, as from another page."""
        networks = self.program.networks
        name = self.dice.choice(["A", "x" * 60, "LTE", "a <b>"])
        self.steps.append(f"network {name[:10]!r}")
        if networks.own(name):
            networks.delete(name)
        elif not self.program.form.faults:
            networks.save(name, self.program.form.settings())

    WAYS = ("press", "press", "press", "type", "type", "choose", "turn", "turn", "table", "keys", "pull", "session", "network")

    def one(self, ways, top=None):
        try:
            self.dice.choice(ways)(top)
        except Exception as error:
            self._raised(error, error.__traceback__)

    def walk(self, steps):
        """What went wrong, or nothing."""
        try:
            self._steps(steps)
        finally:                                            # also when the drawing itself raised: the next test
            qInstallMessageHandler(self._before)            # must not write into this one
        return self.found

    def _steps(self, count):
        ways = [getattr(self, name) for name in self.WAYS]
        desk = self.program.desk
        for at in range(count):
            desk.answer = self.dice.random() < 0.7
            self.one(ways)
            self.one([lambda _top: wait()])
            if at % 5 == 0:
                self.one([lambda _top: self.window.tick()])
                self.window.grab()                          # everything on it is painted
            if len(self.found) > 5:
                return
