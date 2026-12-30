"""What a person presses: a button, a check box, a switch."""
from PySide6.QtCore import QEvent, QPointF, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QCheckBox, QPushButton, QSizePolicy

from ..look.theme import theme
from .base import KeyRing, pill, px, rounded, set_state, set_tip
from .floating import Glide


ICON_INK = {"give": "give", "primary": "on_accent", "go": "on_accent", "danger": "on_danger", "start": "on_start",
            "harm": "bad", "still": "text_muted",
            "link": "accent_text", "back": "accent_text", "inline": "accent_text", "star": "accent_text"}
# A button is made before it stands in a window, so with the density of the main screen. The one it is shown
# on, or moved to, can have another, and its icon would be a small picture made larger.
OTHER_SCREEN = (QEvent.Type.Show, QEvent.Type.DevicePixelRatioChange)


class Button(KeyRing, QPushButton):
    """``look``: start (the one of the whole program), primary (one per page), go (the same beside a field), danger,
    harm (an ordinary one that breaks something at once), "" (ordinary), quiet, link."""

    def __init__(self, text="", icon="", look="", tip="", on_click=None, icon_last=False):
        super().__init__(text)
        self._icon = icon
        self.setProperty("look", look)
        self._side, self._last = px("icon_small") + 2, icon_last
        self._make_room()
        if icon_last:
            self.setLayoutDirection(Qt.LayoutDirection.RightToLeft)
        # Tab reaches it and shows a ring; a click does not leave a ring behind.
        self.setFocusPolicy(Qt.FocusPolicy.TabFocus)
        if look in ("primary", "start", "danger"):
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        if tip:
            set_tip(self, tip)
        if not text:
            self.setAccessibleName(tip)
        if on_click:
            self.clicked.connect(lambda _checked=False: on_click())
        theme.changed.connect(self._draw_icon)
        self._draw_icon()

    def event(self, event):
        if event.type() in OTHER_SCREEN:
            self._draw_icon()
        return super().event(event)

    def set_ring(self, on):
        """The style sheet draws it, so it has to hear of it."""
        if on != self.ring:
            self.ring = on
            set_state(self, "ring", on)

    def _make_room(self):
        """Between the icon and the words, when there are any."""
        gap = px(6) if self.text() else 0
        self.setIconSize(QSize(self._side + gap, self._side))
        self._gap = -gap if self._last else gap

    def dress(self, look=None, icon=None, text=None):
        if text is not None and text != self.text():
            self.setText(text)
            self._make_room()
        if icon is not None:
            self._icon = icon
        if look is not None:
            set_state(self, "look", look)
        self._draw_icon()

    def _draw_icon(self):
        ink = ICON_INK.get(self.property("look"), "text_soft")
        icon = theme.icon(self._icon, ink, self.devicePixelRatioF(), self._side, self._gap) if self._icon else QIcon()
        if icon.cacheKey() != self.icon().cacheKey():
            self.setIcon(icon)


class Sign(Button):
    """Only a sign, small and square. ``tip`` says what it does, also to a screen reader."""

    def __init__(self, icon, tip="", on_click=None):
        super().__init__("", icon, "mini", tip, on_click)
        self.setFixedSize(px("mini"), px("mini"))


class Fold(Button):
    """A word that shows and hides what stands below it. ``tips``: what a press does while that is shown, and
    while it is hidden. ``on_fold(folded)``: a person pressed it. ``quiet``: no heading of a part, only a way
    to a few more words."""

    def __init__(self, title, tips, on_fold, quiet=False):
        super().__init__(title, "down", "inline" if quiet else "fold", icon_last=True, on_click=self._press)
        self.signs = ("up", "down") if quiet else ("down", "right")     # while it is shown, while it is hidden
        self.tips, self.on_fold, self.folded = tips, on_fold, False
        self.put(False)

    def _press(self):
        self.put(not self.folded)
        self.on_fold(self.folded)

    def put(self, folded):
        self.folded = folded
        self.dress(icon=self.signs[folded])
        set_tip(self, self.tips[folded])


TICK = ((0.24, 0.52), (0.43, 0.71), (0.77, 0.31))        # the corners of the tick, as parts of its box


def tick(painter, box, drawn, ink="on_accent"):
    """A tick drawn as a hand does it, ``drawn`` = how much of it is there. A line, not a picture: it is sharp at
    every size and on every screen."""
    corners = [QPointF(box.left() + x * box.width(), box.top() + y * box.height()) for x, y in TICK]
    path = QPainterPath(corners[0])
    short = 0.36                                        # of the whole line, up to its corner
    first = min(1.0, drawn / short)
    path.lineTo(corners[0] + (corners[1] - corners[0]) * first)
    if drawn > short:
        path.lineTo(corners[1] + (corners[2] - corners[1]) * ((drawn - short) / (1 - short)))
    pen = QPen(theme.color(ink), max(1.6, box.width() * 0.13))
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(path)


class CheckBox(KeyRing, QCheckBox):
    """A choice inside a form: it takes effect with Start or "Apply changes". Long words go on in a second line."""
    WRAP = Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap

    def __init__(self, text="", tip=""):
        super().__init__(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.waits = False
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.drawn = Glide(self)
        self.toggled.connect(self.drawn.go)
        if tip:
            set_tip(self, tip)

    def setChecked(self, on):
        """The tick is drawn also when the box is told to be quiet (``blockSignals``)."""
        super().setChecked(on)
        if self.signalsBlocked():
            self.drawn.go(on)

    def set_waits(self, on):
        """It was changed, and the running session does not have it yet."""
        if on != self.waits:
            self.waits = on
            self.update()

    def sizeHint(self):
        width = self.fontMetrics().horizontalAdvance(self.text())
        return QSize(px("icon") + px("space_s") + width + px(4), px("control_height"))

    def minimumSizeHint(self):
        return QSize(min(px("number_width"), self.sizeHint().width()), px("control_height"))

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        room = QRect(0, 0, max(1, width - px("icon") - px("space_s")), 10_000)
        return max(px("control_height"), self.fontMetrics().boundingRect(room, self.WRAP, self.text()).height()
                   + px("space_s"))

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        side, live, hot = px("icon"), self.isEnabled(), self.underMouse()
        box = QRectF(1, (self.height() - side) // 2 + 1, side - 2, side - 2)
        edge, full = ("text", "accent_hover") if hot else ("control_edge", "accent")
        if not live:
            edge = full = "text_disabled"
        painter.setPen(theme.color(edge))
        painter.setBrush(theme.color("input"))
        rounded(painter, box, "radius_small")
        if self.drawn.at:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(theme.color(full))
            painter.setOpacity(self.drawn.at)
            rounded(painter, box.adjusted(-0.5, -0.5, 0.5, 0.5), "radius_small")
            painter.setOpacity(1)
            tick(painter, box, self.drawn.at)
        if self.ring or self.waits and live:        # over the fill, so also around a ticked one
            painter.setPen(QPen(theme.color("focus" if self.ring else "warn"), 2))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            rounded(painter, box, "radius_small")
        painter.setPen(theme.color("text" if self.isEnabled() else "text_disabled"))
        painter.drawText(self.rect().adjusted(side + px("space_s"), 0, 0, 0), self.WRAP, self.text())


class Switch(KeyRing, QCheckBox):
    """On or off, at once. Settings use it; a form that waits for "Apply" uses CheckBox.

    ``on_change(on)`` is told of a person's press only: what the program sets by itself just moves the knob."""

    def __init__(self, name="", checked=False, on_change=None):
        super().__init__()
        self.setAccessibleName(name)
        self.setChecked(checked)
        self.knob = Glide(self, checked)
        self.toggled.connect(self.knob.go)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(px("switch_width"), px("switch_height"))
        if on_change:
            self.clicked.connect(lambda on: on_change(on))      # a "partial" gets no value from PySide

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        on, live = self.isChecked(), self.isEnabled()
        track = self.rect().adjusted(1, 1, -1, -1)
        edge, filled = "accent" if on else "control_edge", "accent" if live else "text_disabled"
        painter.setPen(theme.color("focus" if self.ring else edge))
        painter.setBrush(theme.color(filled if on else "input"))
        pill(painter, track)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(theme.color("on_accent" if on else "text_muted"))
        gap = px(4)
        side = track.height() - 2 * gap
        left = track.left() + gap + self.knob.at * (track.width() - side - 2 * gap)
        pill(painter, QRectF(left, track.top() + gap, side, side))
