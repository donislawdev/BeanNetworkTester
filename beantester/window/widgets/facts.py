"""A line of a summary: a name, its value and a small button that takes it back."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from ...i18n import T
from ..look.theme import theme
from .base import px, row, set_tip, text_width, tip_html
from .buttons import Button


FIGURE, NAME = 0.8, 0.6         # parts of the line: the most a figure takes, and the most a name keeps beside a list
TO = " → "


class Fact(QWidget):
    """One thing Start will do, with a cross that takes it away. Painted: there can be fifty of them.

    A change that waits says both values, "30 ms → 120 ms", and has an arrow back to the first one instead:
    a cross there would take away the 30 ms too."""

    def __init__(self, undo):
        """``undo(keys, back)``: the button of a line was pressed. ``back``: to what the session has."""
        super().__init__()
        self.said = ("", "", (), False, "", True, "")
        self.cross = Button("", "cross", "mini", on_click=lambda: undo(self.said[2], self.said[3]))
        self.cross.setFixedSize(px("mini"), px("mini"))
        self.setFixedHeight(px("mini"))
        line = row(None, self.cross)
        self.setLayout(line)

    def put(self, name, value, keys=(), waits=False, was="", on=True, why=""):
        """``why``: it cannot be taken back now, and the cross says so."""
        said = (name, value, keys, waits, was, on, why)
        if said == self.said:
            return
        self.said = said
        self.setAccessibleName(f"{name}: {self._whole()}")
        does = T("win.fact.bring_back" if waits else "win.fact.remove", name=f"{name} ({was})" if was else name)
        self.cross.dress(icon="back" if waits else "cross")
        set_tip(self.cross, why or does)
        self.cross.setAccessibleName(does)
        self.cross.setEnabled(not why)
        self.refit()
        self.update()

    def _whole(self):
        return self.said[4] + TO + self.said[1] if self.said[4] else self.said[1]

    def _wanted(self):
        """What the name, the value and the value before it take."""
        before = text_width(self.said[4] + TO) if self.said[4] else 0
        return text_width(self.said[0]), text_width(self.said[1], bold=True), before

    def _rooms(self):
        """(for the name, for the value, for the one before it). The one before gives way first, whole: half of
        an old value says nothing. A figure is always whole too, because the half of one reads as another: the name
        gives way to it. What is longer than any figure, a list of forty programs, gives way itself."""
        name, value, before = self._wanted()
        room = self.width() - self.cross.width() - 2 * px("space_xs") - px("space_s")
        if name + value > room:
            name = room - value if value <= room * FIGURE else min(name, round(room * NAME))
            return name, room - name, 0
        return name, value, before if name + value + before <= room else 0

    def refit(self):
        cut = self._rooms() != self._wanted()
        self.setToolTip(tip_html(self._whole(), self.said[0]) if cut else "")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refit()

    def paintEvent(self, _event):
        painter, (name, value, before) = QPainter(self), self._rooms()
        box, middle, dots = QRectF(self.rect()), Qt.AlignmentFlag.AlignVCenter, Qt.TextElideMode.ElideRight
        painter.setFont(theme.font())
        painter.setPen(theme.color("text_soft"))
        painter.drawText(box, middle, painter.fontMetrics().elidedText(self.said[0], dots, name + 1))
        box.setRight(self.width() - self.cross.width() - px("space_xs"))
        if before:
            painter.setPen(theme.color("text_muted"))
            painter.drawText(box.adjusted(0, 0, -value, 0), middle | Qt.AlignmentFlag.AlignRight, self.said[4] + TO)
        painter.setFont(theme.font(bold=True))
        painter.setPen(theme.color("warn" if self.said[3] else "text"))
        painter.drawText(box, middle | Qt.AlignmentFlag.AlignRight,
                         painter.fontMetrics().elidedText(self.said[1], dots, value + 1))
