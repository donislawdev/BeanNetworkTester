"""Numbers that change while a session runs: one large, or a list of them with their names."""
from PySide6.QtCore import QPoint, QRectF, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ...i18n import T
from ..look.theme import theme
from .base import Icon, Value, label, pill, px, row, set_ink, set_tip, text_width
from .boxes import Card, Flow
from .copying import OffersCopy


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


class Stat(OffersCopy, Card):
    """One number, what it is, and since when. ``copy(text, name)`` puts the number on the clipboard."""

    def __init__(self, title, icon, since, tip="", copy=None):
        super().__init__()
        set_tip(self, tip, title if tip else "")
        self.value = Value("-", "font_figure", bold=True)
        self.put = self.value.put
        self.add(row(Icon(icon, "text_muted", "icon_small"), label(title, ink="soft"), gap="space_s", stretch_last=True))
        self.add(self.value)
        self.add(label(since, ink="muted", role="caption"))
        self.body.setSpacing(px("space_line"))
        if copy is not None:
            self.offer(copy, title, lambda: self.value.text)


class Number(QWidget):
    """A number of an answer: its name above it, and below it what it was before something changed."""

    def __init__(self):
        super().__init__()
        self.name, self.value = Value(role="font_caption", ink="text_muted"), Value(role="font_heading", bold=True)
        self.was = Value(role="font_caption", ink="text_muted")
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(px("space_line"))
        for part in (self.name, self.value, self.was):
            box.addWidget(part)

    def put(self, name, value, was, tip):
        said = T("win.figure.before", value=was) if was else ""
        self.name.put(name)
        self.value.put(value)
        self.was.put(said)
        self.setAccessibleName(f"{name}: {value}" + (f". {said}" if said else ""))
        set_tip(self, tip, name if tip else "")


class Figures(Flow):
    """The few numbers a person came for, beside each other. They change while the work goes on, so a place
    that is there stays: only a longer number moves the ones after it."""

    def __init__(self):
        super().__init__(gap="space_xl")
        self.drawn = ()

    def put(self, figures):
        """[(name, value, what it was before or "", tip)]"""
        figures = tuple(figures)
        if figures == self.drawn:
            return
        self.drawn = figures
        while len(self.widgets) < len(figures):
            one = Number()
            one.setParent(self)
            self.widgets = (*self.widgets, one)
        compared = any(was for _name, _value, was, _tip in figures)
        for at, one in enumerate(self.widgets):
            one.setVisible(at < len(figures))
            one.was.setVisible(compared)        # in all of them, or the numbers would not stand in one line
        for one, figure in zip(self.widgets, figures, strict=False):
            one.put(*figure)
        self.refit()


class CounterLine(OffersCopy, QWidget):
    """A name and its number, at the two ends of a line."""

    def __init__(self, name, tip, copy=None):
        super().__init__()
        self.caption, self.value = label(name, ink="muted", tip=tip), Value("0", ink="text_muted", right=True)
        box = row(self.caption, self.value, gap="space_s")
        box.setStretch(1, 1)
        self.setLayout(box)
        if copy is not None:
            self.offer(copy, name, lambda: self.value.text.replace(",", ""))

    def sign_at(self):
        """Before the number, where there is nothing else."""
        used = text_width(self.value.text)
        return QPoint(self.width() - used - self.sign.width() - px("space_xs"), (self.height() - self.sign.height()) // 2)


class Counters(Card):
    """Counters in groups. A zero is dimmed: what happened stands out from what did not."""

    def __init__(self, title, about, lines, copy=None):
        """``lines``: (key, name, tip)."""
        super().__init__(title, about)
        self.lines = {}
        self.body.setSpacing(px("space_xs"))
        for key, name, tip in lines:
            line = self.add(CounterLine(name, tip, copy))
            self.lines[key] = (line.caption, line.value)
        self.body.addStretch(1)

    def put(self, stats):
        """``None`` = nothing was counted yet, which is not the same as zero."""
        for key, (caption, value) in self.lines.items():
            count = stats.get(key, 0) if stats is not None else 0
            value.put("-" if stats is None else f"{count:,}", "text" if count else "text_muted")
            set_ink(caption, "soft" if count else "muted")
