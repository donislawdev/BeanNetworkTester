"""Numbers that change while a session runs: one large, or a list of them with their names."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QGridLayout, QWidget

from ..look.theme import theme
from .base import Icon, Value, label, pill, px, row, set_ink, set_tip
from .boxes import Card


class Share(QWidget):
    """How much of the work is done: a line that fills. The words beside it say the number."""

    def __init__(self):
        super().__init__()
        self.done = 0.0
        self.setFixedHeight(px("space_xs"))

    def put(self, done):
        """From 0 to 1."""
        done = max(0.0, min(1.0, done))
        if done != self.done:
            self.done = done
            self.setAccessibleName(f"{round(done * 100)}%")
            self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        whole = QRectF(self.rect())
        painter.setBrush(theme.color("control_hover"))
        pill(painter, whole)
        if self.done:                   # never shorter than it is high: less would not be a line
            whole.setWidth(max(whole.height(), whole.width() * self.done))
            painter.setBrush(theme.color("accent"))
            pill(painter, whole)


class Stat(Card):
    """One number, what it is, and since when."""

    def __init__(self, title, icon, since, tip=""):
        super().__init__()
        set_tip(self, tip, title if tip else "")
        self.value = Value("-", "font_figure", bold=True)
        self.put = self.value.put
        self.add(row(Icon(icon, "text_muted", "icon_small"), label(title, ink="soft"), gap="space_s", stretch_last=True))
        self.add(self.value)
        self.add(label(since, ink="muted", role="caption"))
        self.body.setSpacing(px("space_line"))


class Counters(Card):
    """Counters in groups. A zero is dimmed: what happened stands out from what did not."""

    def __init__(self, title, about, lines):
        """``lines``: (key, name, tip)."""
        super().__init__(title, about)
        self.lines = {}
        grid = QGridLayout()
        grid.setVerticalSpacing(px("space_xs"))
        for at, (key, name, tip) in enumerate(lines):
            value, caption = Value("0", ink="text_muted", right=True), label(name, ink="muted", tip=tip)
            grid.addWidget(caption, at, 0)
            grid.addWidget(value, at, 1)
            self.lines[key] = (caption, value)
        grid.setColumnStretch(0, 1)
        self.add(grid)
        self.body.addStretch(1)

    def put(self, stats):
        """``None`` = nothing was counted yet, which is not the same as zero."""
        for key, (caption, value) in self.lines.items():
            count = stats.get(key, 0) if stats is not None else 0
            value.put("-" if stats is None else f"{count:,}", "text" if count else "text_muted")
            set_ink(caption, "soft" if count else "muted")
