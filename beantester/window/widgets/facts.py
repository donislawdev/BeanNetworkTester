"""A line of a summary: a name, its value and a cross that takes it back."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from ...i18n import T
from ..look.theme import theme
from .base import px, row, set_tip, text_width, tip_html
from .buttons import Button


FIGURE, NAME = 0.8, 0.6         # parts of the line: the most a figure takes, and the most a name keeps beside a list


class Fact(QWidget):
    """One thing Start will do, with a cross that takes it back. Painted: there can be fifty of them."""

    def __init__(self, undo):
        super().__init__()
        self.said, self.why = ("", "", (), False), ""
        self.cross = Button("", "cross", "mini", on_click=lambda: undo(self.said[2]))
        self.cross.setFixedSize(px("mini"), px("mini"))
        self.setFixedHeight(px("mini"))
        line = row(None, self.cross)
        self.setLayout(line)

    def put(self, *said, why=""):
        """``why``: it cannot be taken back now, and the cross says so."""
        if (said, why) == (self.said, self.why):
            return
        self.said, self.why = said, why
        name, value = said[:2]
        self.setAccessibleName(f"{name}: {value}")
        remove = T("win.fact.remove", name=name)
        set_tip(self.cross, why or remove)
        self.cross.setAccessibleName(remove)
        self.cross.setEnabled(not why)
        self.refit()
        self.update()

    def _rooms(self):
        """(for the name, for the value). A figure is always whole, because the half of one reads as another: the
        name gives way to it. What is longer than any figure, a list of forty programs, gives way itself."""
        name, value = text_width(self.said[0]), text_width(self.said[1], bold=True)
        room = self.width() - self.cross.width() - 2 * px("space_xs") - px("space_s")
        if name + value <= room:
            return name, value
        name = room - value if value <= room * FIGURE else min(name, round(room * NAME))
        return name, room - name

    def refit(self):
        cut = self._rooms() != (text_width(self.said[0]), text_width(self.said[1], bold=True))
        self.setToolTip(tip_html(self.said[1], self.said[0]) if cut else "")

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refit()

    def paintEvent(self, _event):
        painter, (name, value) = QPainter(self), self._rooms()
        box, middle, dots = QRectF(self.rect()), Qt.AlignmentFlag.AlignVCenter, Qt.TextElideMode.ElideRight
        painter.setFont(theme.font())
        painter.setPen(theme.color("text_soft"))
        painter.drawText(box, middle, painter.fontMetrics().elidedText(self.said[0], dots, name + 1))
        painter.setFont(theme.font(bold=True))
        painter.setPen(theme.color("warn" if self.said[3] else "text"))
        box.setRight(self.width() - self.cross.width() - px("space_xs"))
        painter.drawText(box, middle | Qt.AlignmentFlag.AlignRight,
                         painter.fontMetrics().elidedText(self.said[1], dots, value + 1))
