"""The small window above every other program: a session runs, how long, and the button that stops it.

It is there for a person who plays or tests in another window, so it never takes the keyboard.
"""
from PySide6.QtCore import QPoint, QRect, Qt, QTimer
from PySide6.QtWidgets import QFrame

from ...i18n import T
from ..widgets.base import Icon, Value, px, row
from ..widgets.buttons import Button, Sign
from ..widgets.floating import inside, main_room, room_at

PLACE = "overlay.pos"
MARKED_MS = 1500                # how long the button says that it was done


class ClockWindow(QFrame):
    def __init__(self, program, on_note):
        """``on_note()``: a person wants to write about the bug marked last."""
        flags = (Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                 | Qt.WindowType.WindowDoesNotAcceptFocus)
        super().__init__(None, flags)
        self.setObjectName("clock")
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.program, self.grip = program, None
        self.setWindowTitle(T("win.bar.running"))
        self.words = Value(program.session.clock(), "font_heading", bold=True)
        self.mark = Button(T("win.bug.mark"), "target", "big", T("win.clock.mark_tip"), program.session.mark)
        self.stop = Button(T("win.bar.stop"), "stop", "danger", on_click=program.session.stop)
        self.write = Sign("pen", T("win.clock.note"), on_note)
        self.write.setEnabled(bool(program.story.bugs()))       # grey, not hidden: nothing here may move
        for button in (self.mark, self.write, self.stop):
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.done = QTimer(self, singleShot=True, interval=MARKED_MS)
        self.done.timeout.connect(lambda: self.mark.dress("big", "target", T("win.bug.mark")))
        box = row(Icon("dot", "good"), self.words, self.mark, self.write, self.stop, gap="space_m")
        gap = px("space_m")
        box.setContentsMargins(gap, px("space_s"), gap, px("space_s"))
        self.setLayout(box)
        self.adjustSize()
        self.move(self._place())

    def refresh(self):
        self.words.put(self.program.session.clock())
        self.adjustSize()

    def say_marked(self):
        """The press was heard, whether it was the button or the keys. The button keeps its width."""
        self.mark.setMinimumWidth(self.mark.width())
        self.mark.dress("big", "check", T("win.clock.marked"))
        self.write.setEnabled(True)
        self.done.start()

    def _place(self):
        """Where it was left, if a screen is still there. Otherwise the middle of the top edge."""
        saved = self.program.ui.get(PLACE)
        try:
            spot = QPoint(int(saved[0]), int(saved[1]))
        except (TypeError, ValueError, IndexError, KeyError, OverflowError):
            spot = None
        there = room_at(spot) if spot else None
        room = there or main_room()
        if there is None:
            spot = QPoint(room.center().x() - self.width() // 2, room.top() + px("space_l"))
        return inside(QRect(spot, self.size()), room).topLeft()

    def come_back(self):
        """The screen it was on may be gone."""
        if room_at(self.geometry().center()) is None:
            self.move(self._place())

    def mousePressEvent(self, event):
        self.grip = event.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, event):
        if self.grip is not None:
            self.move(event.globalPosition().toPoint() - self.grip)

    def mouseReleaseEvent(self, _event):
        if self.grip is not None:
            self.grip = None
            self.program.ui.set(PLACE, [self.x(), self.y()])
