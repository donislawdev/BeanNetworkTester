"""What opens over the window for a moment: a menu, a window that waits for an answer.

Qt keeps both for as long as the page or the window they opened from. These go as soon as they are
closed, so a day of asking and choosing leaves nothing behind.
"""
import threading

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtWidgets import QDialog, QMenu, QPushButton, QVBoxLayout
from shiboken6 import isValid

from ... import crashlog
from ...appinfo import APP_NAME
from .base import label, px
from .buttons import Button

LOOK_MS = 30            # how often a window asks whether what it waits for is ready


def let_go(opened):
    """What it was opened from can be deleted while it waits for an answer, and it goes with that."""
    if isValid(opened):
        opened.deleteLater()


class Menu(QMenu):
    def put(self, lines):
        """``lines``: (words, what it does), (words, None) for one that cannot be used now, None for a line between."""
        for line in lines:
            if line is None:
                self.addSeparator()
                continue
            words, work = line
            action = self.addAction(words)
            action.setEnabled(work is not None)
            if work is not None:
                action.triggered.connect(lambda _checked=False, work=work: work())

    def open_at(self, where):
        """``where``: a point of the screen, or the button it hangs under. Waits until it is closed."""
        self.exec(where if isinstance(where, QPoint) else where.mapToGlobal(where.rect().bottomLeft()))
        let_go(self)


class MenuButton(Button):
    """A button that opens a menu. ``lines()``: what ``Menu.put`` takes, asked for at every press."""

    def __init__(self, text, lines, icon="down", tip=""):
        super().__init__(text, icon, tip=tip, icon_last=icon == "down", on_click=self.open)
        self.lines = lines

    def menu_now(self):
        menu = Menu(self)
        menu.put(self.lines())
        return menu

    def open(self):
        self.menu_now().open_at(self)


class Modal(QDialog):
    """Margins and a heading, the rest goes to ``box``. What was typed can be read after ``exec``: the
    window itself goes with the next turn of the loop. The frame says whose window it is, the heading what it
    is about: the same words in both would be read twice."""

    def __init__(self, parent, title):
        super().__init__(parent)
        self.setWindowTitle(APP_NAME)
        self.setAccessibleName(title)
        self.about = title
        self.answers = None             # has it a button of its own for Enter? Known when it is first shown
        self.box = QVBoxLayout(self)
        gap = px("space_l")
        self.box.setContentsMargins(gap, gap, gap, gap)
        self.box.setSpacing(px("space_m"))
        self.box.addWidget(label(title, role="heading", wrap=True))

    def showEvent(self, event):
        """Before Qt chooses a button for Enter, which would be the first one there is."""
        if self.answers is None:
            self.answers = any(button.isDefault() for button in self.findChildren(QPushButton))
        super().showEvent(event)

    def keyPressEvent(self, event):
        """Enter that nothing in the window took. A button the keyboard went to has taken it already."""
        if self.answers or event.key() not in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            super().keyPressEvent(event)

    def read_aside(self, read, put):
        """``read()`` may take its time, so it runs in a thread; then ``put(answer, fault)`` here.

        The window looks for the answer itself. A signal sent by the thread could reach a window that is
        just being closed, and Qt does not survive that."""
        ready = []

        def work():
            try:
                ready.append((read(), ""))
            except Exception as error:                      # said in the window as well
                crashlog.note(error, "window.popup")
                ready.append((None, str(error) or type(error).__name__))

        def look():
            if ready:
                waits.stop()
                put(*ready[0])
        waits = QTimer(self, interval=LOOK_MS)
        waits.timeout.connect(look)
        waits.start()
        threading.Thread(target=work, daemon=True).start()

    def exec(self):
        answer = super().exec()
        let_go(self)
        return answer
