"""The places of the program, down the left side: always all in sight."""
from PySide6.QtCore import QRectF, QSize, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QFrame, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from ...i18n import T
from ..look.theme import theme
from ..widgets.base import KeyRing, pill, px, rounded, set_tip, text_width


class RailItem(KeyRing, QPushButton):
    """A place to go: icon, name, a bar beside the one you are in, a dot when something runs there.
    A link to a web page looks the same and is never the place you are in."""

    def __init__(self, name, icon, about, on_click, keys="", ink="text_soft", place=True):
        super().__init__(name)
        self.icon_name, self.ink, self.live = icon, ink, False
        self.setCheckable(place)
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        self.setMinimumHeight(px("rail_item_least"))        # in a low window the places move together
        self.setMaximumHeight(px("rail_item"))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        set_tip(self, about, f"{name}  ({keys})" if keys else name)
        self.clicked.connect(lambda: on_click())

    def sizeHint(self):
        return QSize(text_width(self.text(), True, "font_caption") + 2 * px("space_line"), px("rail_item"))

    def minimumSizeHint(self):
        return QSize(0, px("rail_item_least"))

    def set_live(self, on):
        if on != self.live:
            self.live = on
            self.update()

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        on, side, middle = self.isChecked(), px("rail_icon"), self.width() / 2
        if on or self.underMouse() or self.ring:
            painter.setPen(theme.color("focus") if self.ring else Qt.PenStyle.NoPen)
            painter.setBrush(theme.color("nav_on" if on else "nav_hover"))
            rounded(painter, self.rect().adjusted(1, 1, -1, -1), "radius_tile")
        painter.setPen(Qt.PenStyle.NoPen)
        if on:
            painter.setBrush(theme.color("accent"))
            pill(painter, QRectF(1, (self.height() - px("rail_mark")) / 2, px("rail_mark_width"), px("rail_mark")))
        gap = px("space_xs")
        air = max(1, (self.height() - side - gap - painter.fontMetrics().height()) // 2)
        painter.drawPixmap(round(middle - side / 2), air, theme.pixmap(
            self.icon_name, "accent_text" if on else self.ink, side, self.devicePixelRatioF()))
        if self.live:
            painter.setBrush(theme.color("good"))
            painter.drawEllipse(QRectF(middle + side / 2 + 1, max(1, air - 1), px("dot"), px("dot")))
        painter.setFont(theme.font("font_caption", bold=on))
        painter.setPen(theme.color("text" if on else self.ink))
        words = self.rect().adjusted(px("space_line"), 0, -px("space_line"), -max(1, air - 1))
        painter.drawText(words, Qt.AlignmentFlag.AlignHCenter | Qt.AlignmentFlag.AlignBottom,
                         painter.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, words.width()))


class Logo(QWidget):
    """The icon of the program, drawn for the screen it is on."""

    def __init__(self, icon):
        super().__init__()
        self.icon = icon
        self.setFixedSize(px("logo"), px("logo"))

    def paintEvent(self, _event):
        self.icon.paint(QPainter(self), self.rect())


class Rail(QFrame):
    """The few places of the program. Tools have a page of their own, so this list stays short however
    many of them there are."""

    def __init__(self, places, footer, on_open, logo, links=()):
        """``links``: (web page, icon, role of its colour, what a click does), above the footer."""
        super().__init__()
        self.setObjectName("rail")
        self.items = {}
        box = QVBoxLayout(self)
        gap = self.gap()
        box.setContentsMargins(gap, px("rail_top"), gap, px("space_s"))
        box.setSpacing(px("space_xs"))
        box.addWidget(Logo(logo), 0, Qt.AlignmentFlag.AlignHCenter)
        box.addSpacing(px("space_m"))
        for at, page in enumerate(places, 1):
            box.addWidget(self._item(page, on_open, f"Ctrl+{at}"))
        box.addStretch(1)
        self.links = [RailItem(T(web.label), icon, T(web.tip), call, ink=ink, place=False)
                      for web, icon, ink, call in links]
        for item in self.links:
            box.addWidget(item)
        for page in footer:
            box.addWidget(self._item(page, on_open))
        self.setFixedWidth(self.width_for(item.text() for item in (*self.items.values(), *self.links)))

    @staticmethod
    def gap():
        return px("space_row")

    @classmethod
    def width_for(cls, names):
        """As wide as its longest name in this language needs, never narrower than the token."""
        longest = max(text_width(name, bold=True, role="font_caption") for name in names)
        return max(px("rail_width"), longest + 2 * px("space_line") + 2 * cls.gap() + 2)

    def _item(self, page, on_open, keys=""):
        self.items[page.id] = RailItem(T(page.title), page.icon, T(page.about), lambda: on_open(page.id), keys)
        return self.items[page.id]

    def mark(self, page_id):
        for name, item in self.items.items():
            item.setChecked(name == page_id)
