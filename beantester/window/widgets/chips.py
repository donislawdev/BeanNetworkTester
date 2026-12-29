"""A few ready values under a field, each one press away."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QFontMetrics
from PySide6.QtWidgets import QSizePolicy, QWidget

from ..look.theme import theme
from .base import label, px, set_tip
from .buttons import Button


class Chips(QWidget):
    """One line, the most useful value first: what does not fit is left out. A second line would move the
    whole form for values a person can type as well."""

    def __init__(self, picked, title="", tail=None):
        """``picked(value)``: a person pressed one. ``tail``: a button that always has room at the end."""
        super().__init__()
        self.picked, self.choices, self.now, self.chips = picked, (), None, []
        self.title, self.tail = label(title, role="caption", ink="muted") if title else None, tail
        for part in filter(None, (self.title, tail)):
            part.setParent(self)
        self.setFixedHeight(px("mini"))
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def put(self, choices, now=None):
        """[(value, its words)] and which of them is chosen now."""
        choices = tuple(choices)
        if choices != self.choices:
            for chip in self.chips:
                chip.hide()
                chip.deleteLater()
            self.choices, self.chips = choices, [self._chip(value, words) for value, words in choices]
            self.updateGeometry()
            self.refit()
        self.light(now)

    def _chip(self, value, words):
        metrics = QFontMetrics(theme.font("font_caption"))
        short = metrics.elidedText(words, Qt.TextElideMode.ElideRight, px("chip_most"))
        out = Button(short.replace("&", "&&"), look="chip", on_click=lambda: self._press(value))
        out.setParent(self)
        out.setCheckable(True)
        out.setAccessibleName(words)
        if short != words:
            set_tip(out, words)
        return out

    def _press(self, value):
        self.picked(value)
        self.light(self.now)            # Qt lights a pressed one by itself, whatever came of the press

    def light(self, now):
        self.now = now
        for (value, _words), chip in zip(self.choices, self.chips, strict=True):
            chip.setChecked(value == now)

    # -- the room ---------------------------------------------------------------------------------- #
    def _wide(self, parts):
        return sum(part.sizeHint().width() for part in parts) + px("space_row") * max(0, len(parts) - 1)

    def _parts(self):
        return [part for part in (self.title, *self.chips, self.tail) if part is not None]

    def sizeHint(self):
        return QSize(self._wide(self._parts()), px("mini"))

    def minimumSizeHint(self):
        return QSize(px("number_width"), px("mini"))

    def refit(self):
        gap, at = px("space_row"), 0
        end = self.width() - (self._wide([self.tail]) + gap if self.tail else 0)
        for part in self._parts():
            wide, last = part.sizeHint().width(), part is self.tail
            fits = last or at + wide <= end
            part.setVisible(fits)
            if fits:
                part.setGeometry(at, 0, wide, self.height())
                at += wide + gap
            else:
                end = 0                 # nothing after the first that has no room: the order says which is best

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refit()
