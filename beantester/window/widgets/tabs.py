"""The parts of one page."""
from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QPushButton, QSizePolicy, QVBoxLayout, QWidget

from ..look.theme import theme
from .base import KeyRing, pill, px, rounded, row, set_tip, text_width
from .scroll import beside


class Tabs(QWidget):
    """The parts of one page. A tab can carry a dot, so what is set elsewhere is never hidden."""
    picked = Signal(int)

    def __init__(self, titles):
        super().__init__()
        self.items = [TabItem(title) for title in titles]
        box = row(*self.items, gap="space_xs", stretch_last=True)
        self.setLayout(box)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        for at, item in enumerate(self.items):
            item.clicked.connect(lambda _c=False, at=at: self.pick(at))
        self.at = -1

    def pick(self, at):
        """-1 = none of them: something else is on screen, such as what a search found."""
        for number, item in enumerate(self.items):
            item.setChecked(number == at)
        if at != self.at:
            self.at = at
            self.picked.emit(at)


class TabItem(KeyRing, QPushButton):
    def __init__(self, title):
        super().__init__(title)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.count, self.wrong, self.waits = 0, False, False

    def set_count(self, count, tip, wrong=False, waits=False):
        """``wrong``: something in there needs a correction, and that matters more than how much is set. ``waits``:
        something in there was changed and is not applied yet, also when nothing is set any more."""
        if (count, wrong, waits) != (self.count, self.wrong, self.waits):
            self.count, self.wrong, self.waits = count, wrong, waits
            set_tip(self, tip if count or wrong or waits else "")
            self.update()

    def sizeHint(self):
        """With room for a mark also when there is none: the tabs after it must not jump."""
        return QSize(text_width(self.text(), bold=True) + 2 * px("space_m") + px("icon_small"),
                     px("control_height") + px(6))

    minimumSizeHint = sizeHint

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        on = self.isChecked()
        area = self.rect()
        if self.ring or (self.underMouse() and not on):
            painter.setPen(theme.color("focus") if self.ring else Qt.PenStyle.NoPen)
            painter.setBrush(theme.color("control") if not on else Qt.BrushStyle.NoBrush)
            rounded(painter, area.adjusted(1, 1, -1, -px(5)), "radius_control")
        painter.setFont(theme.font(bold=on))
        painter.setPen(theme.color("text" if on else "text_soft"))
        words = area.adjusted(px("space_m"), 0, 0, -px(4))
        painter.drawText(words, Qt.AlignmentFlag.AlignVCenter, self.text())
        used = painter.fontMetrics().horizontalAdvance(self.text())
        if self.wrong:
            side = px("icon_small")
            painter.drawPixmap(words.left() + used + px(6), words.center().y() - side // 2 + 1,
                               theme.pixmap("alert", "bad", side, self.devicePixelRatioF()))
        elif self.count or self.waits:      # no number: "7" beside "Network" was read as seven networks
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(theme.color("warn" if self.waits else "accent"))
            side = px("dot")
            pill(painter, QRectF(words.left() + used + px(6), words.center().y() - side // 2 + 1, side, side))
        if on:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(theme.color("accent"))
            pill(painter, QRectF(px("space_m"), self.height() - px(3), used, px(3)))


def tab_line(tabs):
    """The tabs with the letters of the first one on the edge of the cards below."""
    line = row(tabs)
    line.setContentsMargins(px("space_xl") - px("space_m"), 0, 0, 0)
    return line


class TabbedPage(QWidget):
    """A page in parts, each built when it is first opened. A part may ``tick()``, ``keep()``,
    ``bring(kept)`` and ``to_search()``."""

    def __init__(self, parts, to_edge=False):
        """``parts``: (title, what builds it). ``to_edge``: they scroll by themselves, down to the edge."""
        super().__init__()
        self.builders, self.parts = [build for _title, build in parts], [None] * len(parts)
        self.kept = {}                  # what a part showed before the window was built again, until it is opened
        self.tabs = Tabs([title for title, _build in parts])
        gap, self.scrolls = px("space_xl"), to_edge
        self.room = QVBoxLayout()       # hidden parts take no room here, which a QStackedWidget gives them
        self.room.setContentsMargins(gap, 0, beside(own=to_edge), 0 if to_edge else gap)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(px("space_s"))
        box.addLayout(tab_line(self.tabs))
        box.addLayout(self.room, 1)
        self.tabs.picked.connect(self._show)

    def _show(self, at):
        if self.parts[at] is None:
            self.parts[at] = self.builders[at]()
            self.room.addWidget(self.parts[at])
        for number, part in enumerate(self.parts):
            if part is not None and number != at:
                part.hide()
        self.parts[at].show()
        self._bring_back(at)
        self.tick()

    def _bring_back(self, at):
        """Not before it is on the screen: a hidden part does not know its length yet."""
        state = self.kept.pop(at, None)
        if state is not None:
            self._ask(self.parts[at], "bring", state)

    def _ask(self, part, name, *given):
        call = getattr(part, name, None)
        return call(*given) if call is not None else None

    def tick(self):
        self._ask(self.parts[self.tabs.at], "tick")

    def keep(self):
        """A part nobody opened since the last time still waits for what it had: that is what a person left there,
        not the beginning it shows now."""
        now = {at: self._ask(part, "keep") for at, part in enumerate(self.parts) if part is not None}
        return self.tabs.at, {**now, **self.kept}

    def bring(self, kept):
        at, self.kept = kept
        self.tabs.pick(at)
        self._bring_back(at)            # the page has opened its first part by itself, before this
