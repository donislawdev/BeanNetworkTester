"""A list of what was looked at and how it is: a sign, a word, a name, and a sentence as long as it needs to be."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QGridLayout, QWidget

from .base import Icon, label, px
from .boxes import BANNER


class Checks(QWidget):
    def __init__(self):
        super().__init__()
        self.shown = []
        self.lines = None
        self.box = QGridLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)

    def put(self, checks):
        """``checks``: things with ``look`` (a kind of a message), ``state``, ``name`` and ``detail``."""
        if checks == self.shown:            # drawn again, it would be read aloud again
            return
        if self.lines is not None:
            self.box.removeWidget(self.lines)
            self.lines.hide()
            self.lines.deleteLater()
        self.shown, self.lines = list(checks), QWidget()
        grid = QGridLayout(self.lines)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(px("space_m"))
        grid.setVerticalSpacing(px("space_m"))
        grid.setColumnStretch(3, 1)
        top = Qt.AlignmentFlag.AlignTop
        for at, check in enumerate(checks):
            grid.addWidget(Icon(*BANNER[check.look][:2]), at, 0, top)
            grid.addWidget(label(check.state), at, 1, top)
            grid.addWidget(label(check.name), at, 2, top)
            grid.addWidget(label(check.detail, ink="muted", wrap=True), at, 3, top)
        self.box.addWidget(self.lines)
