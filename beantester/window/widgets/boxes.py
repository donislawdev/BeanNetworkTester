"""What holds other parts: cards, banners, grids and columns that follow the width."""
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import (QBoxLayout, QFrame, QGridLayout, QHBoxLayout, QScrollArea, QSizePolicy, QVBoxLayout,
                               QWidget)

from ...i18n import T
from ..look.theme import theme
from .base import ElidedLabel, Icon, label, px, rounded, row, set_ink
from .buttons import Button, Fold, Sign
from .tiles import Tile


class Card(QFrame):
    """A titled section. Everything on a page lives in one."""

    def __init__(self, title="", about="", trailing=None, padded=True):
        super().__init__()
        self.setProperty("kind", "card")
        gap = px("space_l")
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        if title:
            heading = QVBoxLayout()
            heading.setSpacing(px("space_line"))
            self.title = label(title, role="heading")
            heading.addWidget(self.title)
            if about:
                heading.addWidget(label(about, ink="muted", wrap=True))
            top = row(heading, gap="space_m")
            top.setStretch(0, 1)
            if trailing is not None:
                top.addWidget(trailing, 0, Qt.AlignmentFlag.AlignTop)
            top.setContentsMargins(gap, px("card_top"), gap, px("space_m" if about else "space_s"))
            outer.addLayout(top)
        self.body = QVBoxLayout()
        self.body.setSpacing(px("space_s"))
        if padded:
            self.body.setContentsMargins(gap, 0 if title else gap, gap, gap)
        outer.addLayout(self.body, 1)

    def add(self, item, stretch=0):
        if isinstance(item, QWidget):
            self.body.addWidget(item, stretch)
        else:
            self.body.addLayout(item, stretch)
        return item


BANNER = {"info": ("info", "accent_text", "accent_soft"), "good": ("check", "good", "good_soft"),
          "warn": ("alert", "warn", "warn_soft"), "bad": ("alert", "bad", "bad_soft")}


class Banner(QFrame):
    """A message that stays until it is no longer true. Colour, icon AND words."""

    def __init__(self, kind="info", text="", action="", on_click=None, below=False, on_close=None, close_tip="",
                 ways=()):
        """``on_close``: a cross at its end, for one a person may put away. ``ways``: [(words, what it does)] of
        several things a person can do about it, side by side under the words."""
        super().__init__()
        self.kind = kind
        # one line with a button beside it stands in the middle; a longer text begins beside its icon
        middle = Qt.AlignmentFlag.AlignVCenter if action and not below else Qt.AlignmentFlag.AlignTop
        self.icon = Icon(BANNER[kind][0], BANNER[kind][1])
        self.words = label(text, wrap=True)
        box = QHBoxLayout(self)
        box.setContentsMargins(px("space_m"), px("banner_top"), px("space_m"), px("banner_top"))
        box.setSpacing(px("space_m"))
        box.addWidget(self.icon, 0, middle)
        side = QVBoxLayout()
        side.setSpacing(0)
        if middle == Qt.AlignmentFlag.AlignVCenter:
            side.addStretch(1)
        side.addWidget(self.words)
        box.addLayout(side, 1)
        if action:                                  # below: the box is narrow, the words need its width
            self.go = Button(action, look="inline", on_click=on_click)
            (side if below else box).addWidget(self.go, 0, middle | Qt.AlignmentFlag.AlignLeft)
        if ways:
            side.addWidget(Flow(*(Button(words, look="inline", on_click=act) for words, act in ways), gap="space_l"))
        side.addStretch(1)
        if on_close:
            self.cross = Sign("cross", close_tip or T("buttons.close"), on_close)
            box.addWidget(self.cross, 0, middle)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.color(BANNER[self.kind][2]))
        rounded(painter, self.rect(), "radius_control")


class Banners(QWidget):
    """The messages that are true now. One that stays true is not drawn again, so a screen reader does not
    read it a second time."""

    def __init__(self):
        super().__init__()
        self.shown = {}                 # (kind, words) -> its banner
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(px("space_s"))
        self.hide()

    def put(self, messages):
        """[(kind, words)]"""
        for gone in [message for message in self.shown if message not in messages]:
            banner = self.shown.pop(gone)
            self.box.removeWidget(banner)
            banner.hide()
            banner.deleteLater()
        for at, message in enumerate(messages):
            if message not in self.shown:
                self.shown[message] = Banner(*message)
                self.box.insertWidget(at, self.shown[message])
        self.setVisible(bool(messages))


class Beside(QWidget):
    """Two parts beside each other, or one under another where the page is too narrow for both."""

    def __init__(self, first, second, shares=(3, 2)):
        super().__init__()
        self.box = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(px("space_m"))
        for part, share in zip((first, second), shares, strict=True):
            self.box.addWidget(part, share)

    def minimumSizeHint(self):
        """As narrow as the wider of the two: Qt would keep the page as wide as both."""
        return QSize(max(self.box.itemAt(at).minimumSize().width() for at in range(2)),
                     super().minimumSizeHint().height())

    def resizeEvent(self, event):
        way = QBoxLayout.Direction
        self.box.setDirection(way.LeftToRight if event.size().width() >= px("main_least") + px("text_width")
                              else way.TopToBottom)
        super().resizeEvent(event)


class Empty(QWidget):
    """What a table or a chart says before there is anything in it: what it is, and what to do."""

    def __init__(self, icon, title, text, action=None):
        super().__init__()
        box = QVBoxLayout(self)
        box.setSpacing(px("space_s"))
        box.addStretch(1)
        box.addWidget(Icon(icon, "text_muted", "action_height"), 0, Qt.AlignmentFlag.AlignHCenter)
        self.title, self.text = label(title, role="heading"), label(text, ink="muted", wrap=True)
        for line in (self.title, self.text):
            line.setAlignment(Qt.AlignmentFlag.AlignHCenter)
            box.addWidget(line)
        if action is not None:
            box.addSpacing(px("space_s"))
            box.addWidget(action, 0, Qt.AlignmentFlag.AlignHCenter)
        box.addStretch(2)

    def put(self, title, text):
        if (title, text) != (self.title.text(), self.text.text()):
            self.title.setText(title)
            self.text.setText(text)


class Together(QWidget):
    """Buttons beside each other, or one under another where their words need more room than there is:
    another language or another font is enough for that. The first one takes the room that is left."""

    def __init__(self, *widgets):
        super().__init__()
        self.widgets = widgets
        self.box = QBoxLayout(QBoxLayout.Direction.LeftToRight, self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(px("space_s"))
        for widget in widgets:
            self.box.addWidget(widget)
        self.box.setStretch(0, 1)

    def minimumSizeHint(self):
        return QSize(max(w.sizeHint().width() for w in self.widgets), super().minimumSizeHint().height())

    def resizeEvent(self, event):
        needed = sum(w.sizeHint().width() for w in self.widgets) + self.box.spacing() * (len(self.widgets) - 1)
        way = QBoxLayout.Direction
        self.box.setDirection(way.LeftToRight if needed <= event.size().width() else way.TopToBottom)
        super().resizeEvent(event)


class Flow(QWidget):
    """Widgets beside each other, going on in the next line where the width ends. As high as its lines."""

    def __init__(self, *widgets, gap="space_m", low=False):
        """``low``: they stand on the bottom of their line, not in the middle of it."""
        super().__init__()
        self.widgets, self.gap, self.low = widgets, px(gap), low
        for widget in widgets:
            widget.setParent(self)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.refit()

    def _shown(self):
        return [widget for widget in self.widgets if not widget.isHidden()]

    @staticmethod
    def _size(widget):
        """A button knows how wide its words are, and somebody may have asked for more."""
        return widget.sizeHint().expandedTo(widget.minimumSize())

    def sizeHint(self):
        shown = self._shown()
        wide = sum(self._size(widget).width() + self._after(widget) for widget in shown)
        return QSize(wide - self._after(shown[-1]) if shown else 0, self.height())

    def _after(self, widget):
        """The gap behind it. Wider behind what breaks something: a slip beside the next one must not press it."""
        return self.gap + (px("space_l") if widget.property("look") == "harm" else 0)

    def minimumSizeHint(self):
        return QSize(max((widget.minimumSizeHint().width() for widget in self._shown()), default=0), self.height())

    def _lines(self):
        """[[(widget, where it begins, its size)]], line by line."""
        lines, at = [[]], 0
        for widget in self._shown():
            size = self._size(widget)
            wide = min(size.width(), self.width())
            if lines[-1] and at + wide > self.width():
                lines.append([])
                at = 0
            lines[-1].append((widget, at, QSize(wide, size.height())))
            at += wide + self._after(widget)
        return lines

    def refit(self):
        for widget in self.findChildren(QWidget):
            widget.ensurePolished()         # before that it does not know its letters
        top = 0
        for line in self._lines():
            high = max((size.height() for _widget, _at, size in line), default=0)
            for widget, at, size in line:
                air = high - size.height()
                widget.setGeometry(at, top + (air if self.low else air // 2), size.width(), size.height())
            top += high + px("space_s")
        self.setFixedHeight(max(0, top - px("space_s")))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refit()


class Grid(QWidget):
    """Equal boxes in as many columns as fit: the number follows the width, never a constant."""

    def __init__(self, widgets, width, gap="space_m", balance=True, most=0):
        """``most`` columns, however wide the window: grids under each other share the number, so their
        boxes line up and fill the page."""
        super().__init__()
        self.widgets, self.width_wanted, self.most = list(widgets), px(width), most
        self.shown = self.widgets       # what a search left; the rest is hidden
        self.balance = balance          # off when several grids stand under each other
        self.box = QGridLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(px(gap))
        self._columns, self.blank = 0, []
        self._lay(4)

    def show_only(self, widgets):
        if widgets != self.shown:
            self.shown = widgets
            for widget in self.widgets:
                self.box.removeWidget(widget)
                widget.setVisible(widget in widgets)
            self._lay(self._columns, again=True)

    def _lay(self, columns, again=False):
        if columns == self._columns and not again:
            return
        for old in range(self._columns):
            self.box.setColumnStretch(old, 0)
        self._columns = columns
        for at, widget in enumerate(self.shown):
            self.box.addWidget(widget, at // columns, at % columns)
        # Qt gives no gap to an empty column, and grids under each other would not line up
        while len(self.blank) < columns - len(self.shown):
            self.blank.append(QWidget(self))
        for at, widget in enumerate(self.blank):
            self.box.removeWidget(widget)
            widget.setVisible(at < columns - len(self.shown))
            if at < columns - len(self.shown):
                self.box.addWidget(widget, 0, len(self.shown) + at)
        for at in range(columns):
            self.box.setColumnStretch(at, 1)

    def minimumSizeHint(self):
        return QSize(self.width_wanted, super().minimumSizeHint().height())

    def resizeEvent(self, event):
        gap = self.box.spacing()
        least = max([self.width_wanted, *(w.minimumSizeHint().width() for w in self.shown)])
        fit = max(1, (event.size().width() + gap) // (least + gap))
        fit = min(fit, self.most or fit)
        count = len(self.widgets)
        if self.balance and count <= 12:           # a small set fills its rows: 6 = 3 + 3, never 5 + 1
            fit = next((n for n in range(min(fit, count), 1, -1) if count % n == 0), fit)
        self._lay(fit)
        tall = [w for w in self.widgets if isinstance(w, Tile) and w.lines > 1]
        if tall:                                    # as high as the longest text needs at this width
            high = max(w.height_at((event.size().width() + gap) // fit - gap) for w in tall)
            for widget in tall:
                widget.setFixedHeight(high)
        super().resizeEvent(event)


class Group(QWidget):
    """Tiles under a heading that folds them away. Folded, the heading says what is chosen inside."""

    def __init__(self, mark, title, tiles, folded=False, on_fold=None, more=(), width="tile_width", most=0):
        """``on_fold(folded)``: a person pressed the heading. ``more``: what stands after it. ``width`` and
        ``most`` are those of its ``Grid``."""
        super().__init__()
        self.on_fold, self.more, self.chosen = on_fold, more, ""
        self.head = Fold(title, (T("win.group.fold"), T("win.group.unfold")), self._pressed)
        self.inside = ElidedLabel("", ink="accent")         # a person's own name can be long
        self.grid = Grid(tiles, width, gap="space_s", balance=False, most=most)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(px("space_xs"))
        heading = row(mark, self.head, *more, self.inside)
        heading.setStretchFactor(self.inside, 1)
        box.addLayout(heading)
        box.addWidget(self.grid)
        self.fold(folded)

    @property
    def folded(self):
        return self.head.folded

    def _pressed(self, folded):
        self.fold(folded)
        self.on_fold(folded)

    def fold(self, folded):
        self.head.put(folded)
        for part in (self.grid, *self.more):
            part.setVisible(not folded)
        self.say_chosen(self.chosen)

    def say_chosen(self, words):
        self.chosen = words
        self.inside.setText(words if self.folded else "")


class Folding(QWidget):
    """A part most people leave alone: one line until it is opened. The line says what is inside, and when
    something is set there, what. The inside is made when it is first opened."""

    def __init__(self, title, about, make, on_open, opened=False):
        """``make()``: the widget inside. ``on_open(opened)``: a person pressed the line."""
        super().__init__()
        self.about, self.make, self.on_open, self.inside = about, make, on_open, None
        self.head = Fold(title, (T("win.card.fold"), T("win.card.unfold")), self._pressed)
        self.words = ElidedLabel(about, ink="muted")
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(px("space_s"))
        line = row(self.head, self.words, gap="space_m")
        line.setStretch(1, 1)
        self.box.addLayout(line)
        self.head.put(True)
        if opened:
            self.open()

    @property
    def opened(self):
        return not self.head.folded

    def open(self, on=True):
        if on and self.inside is None:
            self.inside = self.make()
            self.inside.setCursor(Qt.CursorShape.ArrowCursor)
            self.box.addWidget(self.inside)
        self.head.put(not on)
        if self.inside is not None:
            self.inside.setVisible(on)

    def _pressed(self, folded):
        self.open(not folded)
        self.on_open(not folded)
        if not folded:                  # it can grow past the lower edge of the page
            QTimer.singleShot(0, self, self._into_sight)

    def _into_sight(self):
        at = self.parentWidget()
        while at is not None and not isinstance(at, QScrollArea):
            at = at.parentWidget()
        if at is not None:
            at.ensureWidgetVisible(self, 0, px("space_l"))

    def mouseReleaseEvent(self, event):
        """The whole line opens it, not only its first words."""
        if event.button() == Qt.MouseButton.LeftButton and event.position().y() < self.words.geometry().bottom():
            self.head.click()

    def say(self, words):
        """``words``: what is set inside, "" for nothing."""
        self.words.setText(words or self.about)
        set_ink(self.words, "accent" if words else "muted")


class Columns(QWidget):
    """Blocks of different heights, read down the first column, then the second. One column when
    the window is narrow, as many as fit when it is wide."""

    def __init__(self, widgets, width, most=2):
        super().__init__()
        self.widgets, self.width_wanted, self.most = list(widgets), px(width), most
        self.box = row(gap="space_m")
        self.setLayout(self.box)
        self.parts = []
        self._lay(1)

    def minimumSizeHint(self):
        return QSize(self.width_wanted, super().minimumSizeHint().height())

    def _lay(self, columns):
        if columns == len(self.parts):
            return
        for part in self.parts:
            # not takeAt: the entry it gives back lives on, and while it does, Qt remembers the height
            # of the widget's next entry for ever (rows on top of each other, 2026-12-28)
            for widget in self.widgets:
                part.removeWidget(widget)
            self.box.removeItem(part)
        self.parts = []
        for _ in range(columns):
            part = QVBoxLayout()
            part.setSpacing(px("space_m"))
            self.box.addLayout(part, 1)
            self.parts.append(part)
        tall = [w.sizeHint().height() for w in self.widgets]
        share, seen = sum(tall) / columns, 0
        for widget, height in zip(self.widgets, tall, strict=True):
            at = min(columns - 1, int((seen + height / 2) / share)) if share else 0
            self.parts[at].addWidget(widget)
            seen += height
        for part in self.parts:
            part.addStretch(1)

    def resizeEvent(self, event):
        gap = self.box.spacing()
        fit = (event.size().width() + gap) // (self.width_wanted + gap)
        self._lay(max(1, min(fit, self.most, len(self.widgets))))
        super().resizeEvent(event)
