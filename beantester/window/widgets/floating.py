"""What floats over the window for a moment: the words about the thing a person points at, the word that
something was done, a panel of choices. All of them are one card with round corners and a shadow.

Qt has a tooltip of its own, a square one that only its style sheet can touch. This one is asked for in the
same way (``setToolTip``, the ``ToolTipRole`` of a model), so nothing that has a tip knows about it.
"""
import math

from PySide6.QtCore import QEvent, QObject, QPoint, QRect, QRectF, QTimer, QVariantAnimation, Qt
from PySide6.QtGui import QColor, QCursor, QFontMetricsF, QGuiApplication, QPainter, QTextDocument, QTextOption
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QWidget
from shiboken6 import isValid

from ..look.theme import theme

SAID_MS = 1600                  # how long "Copied" stays
LOOK_MS = 120                   # how often a tip asks whether the pointer is still there
SHADOW = 10                     # dots around the card
LEADING = 130                   # how high a line of a tip is, in percent of its letters
GONE = {QEvent.Type.Leave, QEvent.Type.MouseButtonPress, QEvent.Type.Wheel, QEvent.Type.KeyPress, QEvent.Type.Hide,
        QEvent.Type.WindowDeactivate}


def room_at(spot):
    """What a window can use of the screen this point is on. None = no screen is there."""
    screen = QGuiApplication.screenAt(spot)
    return screen and screen.availableGeometry()


def main_room():
    return QGuiApplication.primaryScreen().availableGeometry()


def inside(box, room):
    """``box`` within ``room``: moved no further than it takes, and smaller only where it has no room."""
    wide, high = min(box.width(), room.width()), min(box.height(), room.height())
    return QRect(max(room.left(), min(box.left(), room.left() + room.width() - wide)),
                 max(room.top(), min(box.top(), room.top() + room.height() - high)), wide, high)


def beside(size, anchor, above=False):
    """Where a card of this size stands: under ``anchor`` and in its middle, or over it, and on the other side
    where the screen ends."""
    room, gap = room_at(anchor.center()) or main_room(), theme.size(4)
    over, under = anchor.top() - gap - size.height(), anchor.bottom() + gap
    fits_over, fits_under = over >= room.top(), under + size.height() <= room.bottom()
    top = over if (above and fits_over) or not fits_under else under
    return inside(QRect(QPoint(anchor.center().x() - size.width() // 2, top), size), room).topLeft()


class Glide(QVariantAnimation):
    """A number on its way between 0 and 1: how far a tick is drawn, a knob pushed, a card faded in. It is there
    at once where the system asks for less motion, and where nobody can see it."""

    def __init__(self, owner, at=0.0):
        super().__init__(owner)
        self.owner, self.at = owner, float(at)
        self.setDuration(theme.size("motion_ms"))
        self.valueChanged.connect(self._step)

    def _step(self, value):
        self.at = float(value)
        self.owner.update()

    def go(self, to):
        self.stop()                     # first: one still under way would end where it was going
        if theme.calm or not self.owner.isVisible():
            self._step(to)
            return
        self.setStartValue(self.at)
        self.setEndValue(float(to))
        self.start()


class Floating(QWidget):
    """The card. What is on it begins ``edge()`` dots from the side of the window."""

    def __init__(self, parent, flags):
        super().__init__(parent, flags | Qt.WindowType.FramelessWindowHint | Qt.WindowType.NoDropShadowWindowHint)
        if theme.blends:
            self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.fill, self.line = "tip", "tip_line"
        self.seen = Glide(self)

    @staticmethod
    def shadow():
        return theme.size(SHADOW) if theme.blends else 0

    def appear(self, anchor, above=False):
        """Beside ``anchor``, a part of the screen."""
        self.adjustSize()
        far = self.shadow()             # the shadow is a part of the window, not of the card
        around = anchor.adjusted(0, far, 0, -far) if anchor.height() > 2 * far else anchor
        self.move(beside(self.size(), around, above))
        self.show()
        self.seen.go(1)

    def paintEvent(self, _event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        if not theme.blends:            # a plain box: round corners and a shadow would stand on black
            painter.fillRect(self.rect(), theme.color(self.line))
            painter.fillRect(self.rect().adjusted(1, 1, -1, -1), theme.color(self.fill))
            self.draw(painter, QRectF(self.rect()))
            return
        painter.setOpacity(self.seen.at)
        far, side = self.shadow(), theme.corner("radius_tile")
        card = QRectF(self.rect()).adjusted(far, far, -far, -far)
        painter.setPen(Qt.PenStyle.NoPen)
        shade = QColor(theme.color("shadow"))
        for ring in range(far, 0, -1):          # many faint cards, each a little smaller than the one before
            shade.setAlpha(round(16 * (1 - ring / (far + 1))) + 2)
            painter.setBrush(shade)
            painter.drawRoundedRect(card.adjusted(-ring, 2 - ring, ring, 2 + ring), side + ring, side + ring)
        painter.setPen(theme.color(self.line))
        painter.setBrush(theme.color(self.fill))
        painter.drawRoundedRect(card.adjusted(0.5, 0.5, -0.5, -0.5), side, side)
        self.draw(painter, card)

    def draw(self, painter, card):
        """What stands on the card, for one that is painted."""


class Balloon(Floating):
    """Words on a card. It takes neither the keyboard nor a press: whatever is under it still gets them."""

    def __init__(self, parent, words, icon="", ink="good"):
        """``words``: what ``base.tip_html`` makes of a text."""
        super().__init__(parent, Qt.WindowType.ToolTip | Qt.WindowType.WindowTransparentForInput
                         | Qt.WindowType.WindowDoesNotAcceptFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self.words, self.icon, self.ink = words, icon, ink
        self.text = QTextDocument(self)
        self.text.setDocumentMargin(0)
        self.text.setDefaultFont(theme.font("font_tip"))
        self.text.setDefaultStyleSheet(f"* {{ color: {theme.active['colors']['tip_text']} }}"
                                       f".said {{ color: {theme.active['colors']['tip_soft']} }}")
        how = self.text.defaultTextOption()     # an address or a path has no spaces to be broken at
        how.setWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.text.setDefaultTextOption(how)
        self.text.setHtml(words)
        self.text.setTextWidth(min(math.ceil(self.text.idealWidth()), theme.size("tip_width")))
        # Qt puts the room between the lines under each of them, so one line would stand too high on its card
        self.down = QFontMetricsF(self.text.defaultFont()).height() * (LEADING - 100) / 200
        self.lead = theme.size("icon_small") + theme.size("space_s") if icon else 0
        around, size = 2 * self.shadow(), self.text.size()
        self.setFixedSize(round(size.width()) + self.lead + 2 * theme.size("space_m") + around,
                          round(size.height()) + 2 * theme.size("space_s") + around)

    def draw(self, painter, card):
        left, side = card.left() + theme.size("space_m"), theme.size("icon_small")
        if self.icon:
            painter.drawPixmap(round(left), round(card.center().y() - side / 2),
                               theme.pixmap(self.icon, self.ink, side, self.devicePixelRatioF()))
        painter.translate(left + self.lead, card.top() + theme.size("space_s") + self.down)
        self.text.drawContents(painter)


class Tips(QObject):
    """Shows the tip of the thing under the pointer. ``watch`` a widget, or the viewport of a list or a table."""

    def __init__(self):
        super().__init__()
        self.balloon, self.about, self.anchor = None, None, QRect()
        self.looks = QTimer(self, interval=LOOK_MS)     # a page built again takes its widgets away without a word
        self.looks.timeout.connect(self._look)

    def watch(self, thing):
        thing.installEventFilter(self)

    def eventFilter(self, thing, event):
        kind = event.type()
        if kind == QEvent.Type.ToolTip:
            words, anchor = self._of(thing, event.pos())
            if words:
                self._show(thing, words, anchor, event.globalPos())
            return bool(words)          # without one it goes on to what the thing stands in
        if kind in GONE and self.balloon is not None:
            self.hide()
        return False

    @staticmethod
    def _of(thing, at):
        """(its words, the part of the screen they are about). A list has other ones in every line."""
        view, role = thing.parent(), Qt.ItemDataRole.ToolTipRole
        if thing.toolTip() or not isinstance(view, QAbstractItemView):
            return thing.toolTip(), QRect(thing.mapToGlobal(QPoint()), thing.size())
        if isinstance(view, QHeaderView):
            column = view.logicalIndexAt(at)
            box = QRect(view.sectionViewportPosition(column), 0, view.sectionSize(column), thing.height())
            words = view.model().headerData(column, view.orientation(), role) if column >= 0 else ""
        else:
            index = view.indexAt(at)
            box, words = view.visualRect(index), index.data(role) if index.isValid() else ""
        return words or "", QRect(thing.mapToGlobal(box.topLeft()), box.size())

    def _show(self, thing, words, anchor, pointer):
        if self.balloon is not None and (self.about, self.anchor, self.balloon.words) == (thing, anchor, words):
            return
        self.hide()
        self.about, self.anchor = thing, anchor
        self.balloon = Balloon(thing.window(), words)
        near = QRect(anchor)
        if anchor.width() > self.balloon.width():       # a long line: in the middle of it nobody looks
            near.setLeft(pointer.x())
            near.setWidth(1)
        if anchor.height() > 3 * theme.size("control_height"):
            near.setTop(pointer.y())
            near.setHeight(theme.size("space_xl"))
        self.balloon.appear(near)
        self.looks.start()

    def _look(self):
        if not isValid(self.about) or not self.about.isVisible() or not self.anchor.contains(QCursor.pos()):
            self.hide()

    def hide(self):
        self.looks.stop()
        balloon, self.balloon, self.about = self.balloon, None, None
        if balloon is not None and isValid(balloon):    # it goes with the window it stood over
            balloon.hide()
            balloon.deleteLater()


tips = Tips()


def say_here(window, words, good=True):
    """A word about what a press has just done, where the person looks: at the pointer, or in the middle of the
    window when the keys did it and the pointer is somewhere else."""
    tips.hide()
    for said in window.findChildren(Balloon, options=Qt.FindChildOption.FindDirectChildrenOnly):
        said.hide()                     # the word before this one, which waits for its end
    pointer = QCursor.pos()
    pressed = window.childAt(window.mapFromGlobal(pointer))
    if pressed is not None and pressed.focusPolicy() != Qt.FocusPolicy.NoFocus \
            and pressed.height() <= 2 * theme.size("control_height"):
        anchor = QRect(pressed.mapToGlobal(QPoint()), pressed.size())       # a button: over it, not over its words
    elif window.frameGeometry().contains(pointer):
        anchor = QRect(pointer, pointer)
    else:
        anchor = QRect(window.mapToGlobal(window.rect().center()), window.mapToGlobal(window.rect().center()))
    balloon = Balloon(window, words, "check" if good else "alert", "good" if good else "warn")
    balloon.appear(anchor, above=True)
    QTimer.singleShot(SAID_MS, balloon, balloon.deleteLater)
    return balloon
