"""What opens over the window for a moment: a menu, a window that waits for an answer.

Qt keeps both for as long as the page or the window they opened from. These go as soon as they are
closed, so a day of asking and choosing leaves nothing behind.
"""
import threading

from PySide6.QtCore import QPoint, QTimer
from PySide6.QtWidgets import QDialog, QMenu, QVBoxLayout
from shiboken6 import isValid

from ... import crashlog
from .base import label, px

LOOK_MS = 30            # how often a window asks whether what it waits for is ready


def let_go(opened):
    """What it was opened from can be deleted while it waits for an answer, and it goes with that."""
    if isValid(opened):
        opened.deleteLater()


class Menu(QMenu):
    def open_at(self, where):
        """``where``: a point of the screen, or the button it hangs under. Waits until it is closed."""
        self.exec(where if isinstance(where, QPoint) else where.mapToGlobal(where.rect().bottomLeft()))
        let_go(self)


class Modal(QDialog):
    """Margins and a heading, the rest goes to ``box``. What was typed can be read after ``exec``: the
    window itself goes with the next turn of the loop."""

    def __init__(self, parent, title):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.box = QVBoxLayout(self)
        gap = px("space_l")
        self.box.setContentsMargins(gap, gap, gap, gap)
        self.box.setSpacing(px("space_m"))
        self.box.addWidget(label(title, role="heading", wrap=True))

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
