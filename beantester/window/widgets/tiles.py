"""Choices with a picture: a tile, a theme drawn as a small window, a meter."""
from PySide6.QtCore import QRect, QRectF, QSize, Qt
from PySide6.QtGui import QColor, QFontMetrics, QPainter
from PySide6.QtWidgets import QPushButton, QSizePolicy, QWidget

from ...i18n import T
from ..look.theme import theme
from .base import KeyRing, pill, px, rounded, set_tip, show_tip, text_width, tip_html
from .buttons import Sign


class Favourite(Sign):
    """Is this one a favourite? A press makes it one, or takes that back."""

    def __init__(self, name, on, press):
        super().__init__("star", T("win.net.star"), press)
        self.setCheckable(True)
        self.setAccessibleName(T("win.net.star_of", name=name))
        self.put(on)

    def put(self, on):
        self.on = on
        self.setChecked(on)
        self.dress("star" if on else "mini", "star_on" if on else "star")
        set_tip(self, T("win.net.unstar" if on else "win.net.star"))


class Star(Favourite):
    """In the corner of a tile. A favourite shows it always, another one while a person is at its tile."""

    def __init__(self, tile, on, press):
        super().__init__(tile.title, on, press)
        self.setParent(tile)

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.parent().show_star()


class Tile(KeyRing, QPushButton):
    """A choice: icon and name, facts below. One widget, painted, so a hundred cost little."""

    tall, width_wanted, lines = "tile_height", "tile_width", 1

    def __init__(self, title, facts, icon, checkable=True, menu=None, star=None):
        """``menu()`` builds what the three dots in the corner open; without it there are no dots.
        ``star``: (is it a favourite, what a press on the star does)."""
        super().__init__()
        self.title, self.facts, self.icon_name = title, facts, icon
        self.dots = None
        if menu is not None:
            self.dots = Sign("more", T("win.tile.menu", name=title), lambda: menu().open_at(self.dots))
            self.dots.setParent(self)
        self.star = Star(self, *star) if star else None
        self.show_star()
        self.said = title
        self.mark = ""                  # a word in the corner: something is going on there
        self.setCheckable(checkable)
        self.setAccessibleName(title)
        self.setAccessibleDescription(facts)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(px(self.tall))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self):
        return QSize(px(self.width_wanted), px(self.tall))

    def parts(self):
        """What of it can have the keyboard."""
        return {"tile": self, "star": self.star, "dots": self.dots}

    def show_star(self):
        if self.star is not None:
            wanted = self.star.on or self.underMouse() or self.hasFocus() or self.star.hasFocus()
            if wanted == self.star.isHidden():
                self.star.setVisible(wanted)
                self.update()

    def enterEvent(self, event):
        super().enterEvent(event)
        self.show_star()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.show_star()

    def focusInEvent(self, event):
        super().focusInEvent(event)
        self.show_star()

    def focusOutEvent(self, event):
        super().focusOutEvent(event)
        self.show_star()

    def _facts_top(self):
        return px(9) + px("icon") + px(2) + px(3)

    def _facts_end(self, width):
        """Where its facts end. The room of the star is kept while it is not there, or the words would jump."""
        return width - (self.star.width() + px("space_xs") if self.star else px("space_m"))

    def height_at(self, width):
        """What a tile with several lines of facts needs when it is this wide."""
        room = QRect(0, 0, self._facts_end(width) - px("space_m"), 10_000)
        words = QFontMetrics(theme.font("font_caption")).boundingRect(room, Qt.TextFlag.TextWordWrap, self.facts)
        return max(px(self.tall), self._facts_top() + words.height() + px(9))

    def set_mark(self, text):
        if text != self.mark:
            self.mark = text
            self.setAccessibleDescription(f"{text}. {self.facts}" if text else self.facts)
            self.refit()
            self.update()

    def _mark_room(self):
        return text_width(self.mark, role="font_caption") + px("space_s") if self.mark else 0

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self.refit()

    def refit(self):
        room = self.width() - 2 * px("space_m")
        if self.dots:
            self.dots.move(self.width() - self.dots.width() - px("space_xs"), px("space_xs"))
            room -= self.dots.width() - px("space_xs")
        room -= self._mark_room()
        cut = text_width(self.title, bold=True) > room - px("icon") - px("space_s")
        self.said = self.title.split(" (")[0] if cut else self.title
        room = self.width() - 2 * px("space_m")
        if self.star:
            self.star.move(self.width() - self.star.width() - px("space_xs"),
                           self.height() - self.star.height() - px("space_xs"))
            room = self._facts_end(self.width()) - px("space_m")
        cut = cut or self.lines == 1 and text_width(self.facts, role="font_caption") > room
        show_tip(self, tip_html(self.facts, self.title) if cut else "")

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        on, hot = self.isChecked(), self.underMouse()
        pen = painter.pen()
        pen.setColor(theme.color(self.edge(on)))
        pen.setWidthF(2 if on or self.ring else 1)
        painter.setPen(pen)
        ground = "control" if hot else "card_alt"
        painter.setBrush(theme.color("accent_soft" if on else ground))
        rounded(painter, self.rect().adjusted(1, 1, -1, -1), "radius_tile")
        gap, side, top, middle = px("space_m"), px("icon"), px(9), Qt.AlignmentFlag.AlignVCenter
        painter.drawPixmap(gap, top + 1, theme.pixmap(self.icon_name, "accent_text" if on else "text_soft",
                                                      side, self.devicePixelRatioF()))
        words = QRectF(gap + side + px("space_s"), top, self.width() - 2 * gap - side - px("space_s"), side + px(2))
        if self.dots:
            words.setRight(self.dots.x())
        painter.setFont(theme.font("font_caption"))
        if self.mark:
            painter.setPen(theme.color("good"))
            painter.drawText(words, Qt.AlignmentFlag.AlignRight | middle, self.mark)
            words.setWidth(words.width() - self._mark_room())
        painter.setPen(theme.color("text_soft" if on or self.lines > 1 else "text_muted"))
        below = QRectF(gap, self._facts_top(), self._facts_end(self.width()) - gap,
                       self.height() - self._facts_top() - px(6))
        if self.lines > 1:
            painter.drawText(below, Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, self.facts)
        else:
            painter.drawText(below, middle, painter.fontMetrics().elidedText(
                self.facts, Qt.TextElideMode.ElideRight, int(below.width())))
        painter.setFont(theme.font(bold=True))
        painter.setPen(theme.color("text"))
        painter.drawText(words, middle, painter.fontMetrics().elidedText(
            self.said, Qt.TextElideMode.ElideRight, int(words.width())))


class ThemeTile(KeyRing, QPushButton):
    """A theme as a small window in its own colours, with its name. ``looks`` = one theme, or two
    drawn side by side."""

    def __init__(self, title, *looks, tip=""):
        super().__init__()
        self.title, self.looks = title, looks
        set_tip(self, tip, title)
        self.setCheckable(True)
        self.setAccessibleName(title)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedHeight(px("theme_height"))
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

    def sizeHint(self):
        return QSize(px("theme_width"), px("theme_height"))

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        on, hot, words = self.isChecked(), self.underMouse(), px("mini") - 2
        pen = painter.pen()
        pen.setColor(theme.color(self.edge(on, hot)))
        pen.setWidthF(2 if on or self.ring else 1)
        painter.setPen(pen)
        painter.setBrush(theme.color("card_alt"))
        rounded(painter, self.rect().adjusted(1, 1, -1, -1), "radius_tile")
        inner = QRectF(self.rect()).adjusted(px(6), px(6), -px(6), -words)
        for at, look in enumerate(self.looks):
            part = QRectF(inner)
            part.setWidth(inner.width() / len(self.looks))
            part.moveLeft(inner.left() + at * part.width())
            painter.setClipRect(part)
            self._small_window(painter, inner, look)
        painter.setClipping(False)
        painter.setFont(theme.font("font_caption", bold=on))
        painter.setPen(theme.color("text" if on else "text_soft"))
        below = QRectF(px("space_s"), self.height() - words, self.width() - 2 * px("space_s"), words - 2)
        if on:
            side = px("icon_small")
            painter.drawPixmap(round(below.right() - side), round(below.center().y() - side / 2),
                               theme.pixmap("check", "accent_text", side, self.devicePixelRatioF()))
            below.setWidth(below.width() - side)
        painter.drawText(below, Qt.AlignmentFlag.AlignVCenter,
                         painter.fontMetrics().elidedText(self.title, Qt.TextElideMode.ElideRight, int(below.width())))

    @staticmethod
    def _small_window(painter, box, look):
        """Rail, a card with two lines of text, the main button: the colours a person will live with."""
        color = lambda role: QColor(look["colors"][role])
        soft = 0 if look["corners"] == "square" else px("radius_small")
        painter.setPen(color("line"))
        painter.setBrush(color("window"))
        painter.drawRoundedRect(box, soft, soft)
        painter.setPen(Qt.PenStyle.NoPen)
        rail = QRectF(box.x() + 1, box.y() + 1, box.width() * 0.16, box.height() - 2)
        painter.fillRect(rail, color("nav"))
        painter.setPen(color("line_soft"))
        painter.setBrush(color("card"))
        card = QRectF(rail.right() + px(6), box.y() + px(7), box.right() - rail.right() - px(13), box.height() - px(14))
        painter.drawRoundedRect(card, soft, soft)
        painter.setPen(Qt.PenStyle.NoPen)
        for role, left, top, wide, tall in (("text", 0.08, 0.18, 0.52, 3), ("text_muted", 0.08, 0.42, 0.72, 3),
                                            ("accent", 0.08, 0.66, 0.34, 7), ("chart_up", 0.52, 0.66, 0.2, 7)):
            tall = px(tall)
            painter.setBrush(color(role))
            painter.drawRoundedRect(QRectF(card.x() + card.width() * left, card.y() + card.height() * top,
                                           card.width() * wide, tall), min(soft, tall / 2), min(soft, tall / 2))


class Meter(QWidget):
    """How good, on a scale of 3: how many bars AND what colour, so neither has to be guessed."""
    INK = {1: "bad", 2: "warn", 3: "good"}

    def __init__(self, level):
        super().__init__()
        self.level = level
        self.setFixedSize(px("icon"), px("icon"))

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        part = self.width() / 18            # drawn on a square of 18
        for bar in range(3):
            tall = 6 + 4 * bar
            painter.setBrush(theme.color(self.INK[self.level] if bar < self.level else "control_hover"))
            pill(painter, QRectF(bar * 6 * part, self.height() - (2 + tall) * part, 4 * part, tall * part))
