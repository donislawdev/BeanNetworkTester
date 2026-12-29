"""What every part of the window is made of: sizes by name, tooltips, labels, icons, rows."""
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QFontMetrics, QPainter
from PySide6.QtWidgets import QFrame, QGridLayout, QHBoxLayout, QLabel, QSizePolicy, QWidget

from ..look.theme import theme


def px(name):
    """A size by its name, or px(6): six dots of a drawing at 100%. Only a hairline is a bare 1."""
    return theme.size(name)


def text_width(text, bold=False, role="font_body"):
    return QFontMetrics(theme.font(role, bold)).horizontalAdvance(text)


SAFE = str.maketrans({"&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "\n": "<br>"})


def tip_html(text, title=""):
    """A tooltip a person can read: the name in bold, then lines of a width the eye can follow.

    Qt wraps only rich text, and draws plain text as one line as long as the screen. Every sign
    with a meaning in HTML is replaced, because a text can come from the network.
    """
    if not text and not title:
        return ""
    longest = max(text_width(line, role="font_tip") for line in (text or title).split("\n"))
    longest = max(longest, text_width(title, True, "font_tip"))
    name = f'<p style="margin:0 0 {px(4)}px 0"><b>{title.translate(SAFE)}</b></p>' if title and text else ""
    body = (text or title).translate(SAFE)
    return (f'<table cellspacing="0" cellpadding="0" width="{min(longest + px(6), px("tip_width"))}"><tr><td>'
            f'{name}<p style="margin:0;line-height:130%">{body}</p></td></tr></table>')


def set_tip(widget, text, title=""):
    """The one way to give anything a tooltip. A screen reader gets the plain words."""
    widget.setToolTip(tip_html(text, title))
    widget.setAccessibleDescription(text)


def rounded(painter, box, radius):
    """Every box with round corners is drawn here: one theme has none."""
    side = theme.corner(radius)
    painter.drawRoundedRect(QRectF(box), side, side)


def pill(painter, box):
    rounded(painter, box, min(box.width(), box.height()) / 2)


def label(text="", role="", ink="", wrap=False, tip=""):
    out = QLabel(text)
    out.setTextFormat(Qt.TextFormat.PlainText)      # a name from the network is never markup
    if role:
        out.setProperty("role", role)
    if ink:
        out.setProperty("ink", ink)
    if wrap:
        out.setWordWrap(True)
    if tip:
        set_tip(out, tip)
    return out


def set_ink(widget, ink):
    """Another role of colour, at the cost of a restyle only when it really changes."""
    if widget.property("ink") != ink:
        widget.setProperty("ink", ink)
        widget.style().unpolish(widget)
        widget.style().polish(widget)


class Value(QWidget):
    """A number that changes while a session runs. Painted, because a QLabel asks the whole page for
    a new layout every time its text changes."""

    def __init__(self, text="", role="font_body", bold=False, ink="text", right=False, grows=True):
        super().__init__()
        self.role, self.bold, self.ink = role, bold, ink
        self.grows = grows          # off for a sentence: it gets shorter instead of widening the window
        self.shorter = ()           # what to say instead when the whole has no room, the longest first
        self.side = Qt.AlignmentFlag.AlignRight if right else Qt.AlignmentFlag.AlignLeft
        self.text = None
        self.setFixedHeight(QFontMetrics(theme.font(role, bold)).height())
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.put(text)

    def put(self, text, ink=None, shorter=()):
        ink = ink or self.ink
        if (text, ink, shorter) != (self.text, self.ink, self.shorter):
            self.text, self.ink, self.shorter = text, ink, shorter
            self.setAccessibleName(text)
            if self.grows:              # its room only grows, so the layout moves a few times, not always
                self.setMinimumWidth(max(self.minimumWidth(), text_width(text, self.bold, self.role) + 2))
            self.update()

    def says(self):
        """What is drawn. A shorter sentence comes before "...", because the half of a number reads as another."""
        whole = (self.text, *self.shorter)
        metrics = QFontMetrics(theme.font(self.role, self.bold))
        fits = (words for words in whole if self.grows or metrics.horizontalAdvance(words) <= self.width())
        return next(fits, None) or metrics.elidedText(whole[-1], Qt.TextElideMode.ElideRight, self.width())

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setFont(theme.font(self.role, self.bold))
        painter.setPen(theme.color(self.ink))
        painter.drawText(self.rect(), self.side | Qt.AlignmentFlag.AlignVCenter, self.says())


class Sentence(Value):
    """Words that change while a session runs, as many lines of them as they need. The page is laid out
    anew only when the number of lines is another one."""
    WRAP = Qt.TextFlag.TextWordWrap | Qt.AlignmentFlag.AlignLeft

    def __init__(self, text="", ink="text"):
        super().__init__(text, ink=ink, grows=False)

    def needs(self):
        """The height of all its lines at the width it has."""
        metrics = QFontMetrics(theme.font(self.role, self.bold))
        return max(metrics.height(), metrics.boundingRect(0, 0, max(1, self.width()), 1 << 20, self.WRAP,
                                                          self.text).height())

    def refit(self):
        high = self.needs()
        if high != self.height():
            self.setFixedHeight(high)

    def put(self, text, ink=None, shorter=()):
        other = text != self.text
        super().put(text, ink, shorter)
        if other:
            self.refit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if event.size().width() != event.oldSize().width():
            self.refit()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setFont(theme.font(self.role, self.bold))
        painter.setPen(theme.color(self.ink))
        painter.drawText(self.rect(), self.WRAP, self.text)


class ElidedLabel(QLabel):
    """One line that ends in "..." when it does not fit, with the whole text in its tooltip. Where only a
    few letters would fit it says nothing: "S..." is a riddle."""
    FEW = 9

    def __init__(self, text="", **kw):
        super().__init__(text)
        self.setTextFormat(Qt.TextFormat.PlainText)
        for name, value in kw.items():
            self.setProperty(name, value)
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setPen(self.palette().color(self.foregroundRole()))
        text = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, self.width())
        if text == self.text() or len(text) > self.FEW:
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, text)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refit()

    def setText(self, text):
        super().setText(text)
        self.refit()

    def refit(self):
        cut = self.fontMetrics().horizontalAdvance(self.text()) > self.width()
        set_tip(self, self.text() if cut else "")


class Icon(QWidget):
    def __init__(self, name, role="text_muted", size="icon", tip=""):
        super().__init__()
        self.name, self.role = name, role
        side = px(size)
        self.setFixedSize(side, side)
        if tip:
            set_tip(self, tip)

    def show_icon(self, name, role):
        if (name, role) != (self.name, self.role):
            self.name, self.role = name, role
            self.update()

    def paintEvent(self, _event):
        QPainter(self).drawPixmap(0, 0, theme.pixmap(self.name, self.role, self.width(),
                                                     self.devicePixelRatioF()))


class KeyRing:
    """The ring around what has the keyboard - only when the keyboard put it there."""
    ring = False

    def edge(self, on, hot=False):
        """The name of the colour of a tile's line: the keyboard first, then the choice, then the pointer."""
        if self.ring:
            return "focus"
        if on:
            return "accent"
        return "text_muted" if hot else "line"

    def focusInEvent(self, event):
        self.ring = event.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason,
                                       Qt.FocusReason.ShortcutFocusReason)
        super().focusInEvent(event)

    def focusOutEvent(self, event):
        self.ring = False
        super().focusOutEvent(event)


def row(*widgets, gap="space_s", stretch_last=False):
    box = QHBoxLayout()
    box.setContentsMargins(0, 0, 0, 0)
    box.setSpacing(px(gap))
    for widget in widgets:
        if widget is None:
            box.addStretch(1)
        elif isinstance(widget, QWidget):
            box.addWidget(widget)
        else:
            box.addLayout(widget)
    if stretch_last:
        box.addStretch(1)
    return box


def pairs(rows, gap="space_l"):
    """Two columns that belong together, line by line: (name, widget with its value). A name longer than
    names may be goes on in a second line, so the value always has room."""
    out = QWidget()
    grid = QGridLayout(out)
    grid.setContentsMargins(0, 0, 0, 0)
    grid.setHorizontalSpacing(px(gap))
    grid.setColumnStretch(1, 1)
    wide = min(px("label_most"), max(name.sizeHint().width() for name, _value in rows))
    for line, (name, value) in enumerate(rows):
        name.setWordWrap(True)
        name.setFixedWidth(wide)
        grid.addWidget(name, line, 0, Qt.AlignmentFlag.AlignTop)
        grid.addWidget(value, line, 1)
    return out


def rule():
    line = QFrame()
    line.setProperty("kind", "rule")
    return line
