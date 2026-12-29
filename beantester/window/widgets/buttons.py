"""What a person presses: a button, a check box, a switch."""
from PySide6.QtCore import Property, QEvent, QPropertyAnimation, QRect, QRectF, QSize, Qt
from PySide6.QtGui import QIcon, QPainter
from PySide6.QtWidgets import QCheckBox, QPushButton, QSizePolicy

from ..look.theme import theme
from .base import KeyRing, pill, px, rounded, set_tip


ICON_INK = {"give": "give", "primary": "on_accent", "go": "on_accent", "danger": "on_danger",
            "link": "accent_text", "back": "accent_text", "inline": "accent_text", "star": "accent_text"}
# A button is made before it stands in a window, so with the density of the main screen. The one it is shown
# on, or moved to, can have another, and its icon would be a small picture made larger.
OTHER_SCREEN = (QEvent.Type.Show, QEvent.Type.DevicePixelRatioChange)


class Button(QPushButton):
    """``look``: primary (one per page), go (the same beside a field), danger, "" (ordinary), quiet, link."""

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
        if look in ("primary", "danger"):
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
        if look is not None and look != self.property("look"):
            self.setProperty("look", look)
            self.style().unpolish(self)
            self.style().polish(self)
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


class CheckBox(KeyRing, QCheckBox):
    """A choice inside a form: it takes effect with Start or "Apply changes". Long words go on in a second line."""
    WRAP = Qt.AlignmentFlag.AlignVCenter | Qt.TextFlag.TextWordWrap

    def __init__(self, text="", tip=""):
        super().__init__(text)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        if tip:
            set_tip(self, tip)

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
        side, on = px("icon"), self.isChecked()
        top = (self.height() - side) // 2
        free = "text" if self.underMouse() else "control_edge"
        edge = "accent" if on else free
        if not self.isEnabled():
            edge = "text_disabled"
        painter.setPen(theme.color("focus" if self.ring else edge))
        painter.setBrush(theme.color(edge if on else "input"))
        rounded(painter, QRectF(1, top + 1, side - 2, side - 2), "radius_small")
        if on:
            inset = px(3)
            painter.drawPixmap(inset, top + inset, theme.pixmap(
                "check", "on_accent", side - 2 * inset, self.devicePixelRatioF()))
        painter.setPen(theme.color("text" if self.isEnabled() else "text_disabled"))
        painter.drawText(self.rect().adjusted(side + px("space_s"), 0, 0, 0), self.WRAP, self.text())


class Switch(KeyRing, QCheckBox):
    """On or off, at once. Settings use it; a form that waits for "Apply" uses CheckBox.

    ``on_change(on)`` is told of a person's press only: what the program sets by itself just moves the knob."""

    def __init__(self, name="", checked=False, on_change=None):
        super().__init__()
        self.setAccessibleName(name)
        self.setChecked(checked)
        self._at = float(checked)
        self._move = QPropertyAnimation(self, b"knob", self)
        self._move.setDuration(px("motion_ms"))
        self.toggled.connect(self._slide)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFixedSize(px("switch_width"), px("switch_height"))
        if on_change:
            self.clicked.connect(lambda on: on_change(on))      # a "partial" gets no value from PySide

    def _slide(self, on):
        self._move.stop()               # first: a slide still under way would end where it was going
        if theme.calm or not self.isVisible():
            self.knob = float(on)
            return
        self._move.setEndValue(float(on))
        self._move.start()

    def _get(self):
        return self._at

    def _set(self, value):
        self._at = value
        self.update()

    knob = Property(float, _get, _set)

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
        left = track.left() + gap + self._at * (track.width() - side - 2 * gap)
        pill(painter, QRectF(left, track.top() + gap, side, side))
