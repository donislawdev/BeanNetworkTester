"""Shortcuts drawn as the keys a person presses, and what they do."""
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QGridLayout, QSizePolicy, QWidget

from ..look.theme import theme
from .base import label, px, rounded, text_width


def keys_of(chord):
    """"Ctrl+Shift+F" -> ["Ctrl", "Shift", "F"], and "Ctrl++" -> ["Ctrl", "+"]: the last one can be the plus."""
    first, plus, last = chord.rpartition("+")
    if plus and not last:
        first, last = first.removesuffix("+"), "+"
    return [key for key in first.split("+") if key] + [last]


class KeyCaps(QWidget):
    def __init__(self, chord):
        super().__init__()
        self.keys = keys_of(chord)
        self.setAccessibleName(chord)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)

    def widths(self):
        """Each as wide as its name, and one with a single letter about as wide as it is high."""
        return [max(px("key_cap"), text_width(key, role="font_caption") + 2 * px("space_row")) for key in self.keys]

    def sizeHint(self):
        return QSize(sum(self.widths()) + px("space_xs") * (len(self.keys) - 1), px("key_cap"))

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(theme.font("font_caption"))
        at = 0
        for key, wide in zip(self.keys, self.widths(), strict=True):
            box = QRectF(at + 0.5, 0.5, wide - 1, self.height() - 1)
            painter.setPen(theme.color("control_edge"))
            painter.setBrush(theme.color("control"))
            rounded(painter, box, "radius_small")
            painter.setPen(theme.color("text"))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, key)
            at += wide + px("space_xs")


class KeyLines(QWidget):
    """[(keys, what they do)] under each other. What they do begins at one place in every line."""

    def __init__(self, lines):
        super().__init__()
        grid = QGridLayout(self)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(px("space_l"))
        grid.setVerticalSpacing(px("space_row"))
        grid.setColumnStretch(1, 1)
        for at, (chord, does) in enumerate(lines):
            words = label(does, ink="soft", wrap=True)
            words.setMinimumHeight(px("key_cap"))       # one line stands in the middle of its keys
            grid.addWidget(KeyCaps(chord), at, 0, Qt.AlignmentFlag.AlignTop)
            grid.addWidget(words, at, 1)
