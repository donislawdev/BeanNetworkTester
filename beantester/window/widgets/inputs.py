"""What a person types into or chooses from. The form's own fields are made of these (``pages/fields.py``)."""
from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QComboBox, QLineEdit, QSizePolicy

from ..look.theme import theme
from .base import px, set_state, set_tip, text_width
from .floating import tips


class Sized:
    """A field as wide as its token says, and narrower only where there is no room for that."""

    def size_up(self, width):
        self.wanted = px(width)
        self.setMinimumWidth(min(self.wanted, px("number_width")))
        self.setMaximumWidth(self.wanted)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)

    def sizeHint(self):
        return QSize(self.wanted, super().sizeHint().height())

    def set_waits(self, on):
        """It was changed, and the running session does not have it yet."""
        set_state(self, "waits", on)


class Input(Sized, QLineEdit):
    """A line of text with an optional unit at its right end and a wrong/right state."""

    def __init__(self, unit="", width="text_width", placeholder="", name="", tip="", number=False):
        super().__init__()
        self.unit = unit
        self.size_up(width)
        self.setPlaceholderText(placeholder)
        self.setAccessibleName(name)
        self.name, self.tip = name, tip
        set_tip(self, tip, name)
        if unit:
            self.setTextMargins(0, 0, text_width(unit) + px("space_xs"), 0)
        if number:
            self.setAlignment(Qt.AlignmentFlag.AlignRight)

    def put(self, text):
        """Shows a text from the beginning; a field shows the end of one that is too long."""
        if text != self.text():
            self.setText(text)
            self.setCursorPosition(0)

    def set_fault(self, text):
        set_state(self, "fault", bool(text))
        set_tip(self, text or self.tip, self.name)

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.unit:
            painter = QPainter(self)
            painter.setPen(theme.color("text_muted" if self.isEnabled() else "text_disabled"))
            painter.drawText(self.rect().adjusted(0, 0, -px("space_s") - 1, 0),
                             Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, self.unit)


TYPING_MS = 250                 # a search waits for the end of a word


class SearchInput(Sized, QLineEdit):
    """Escape empties it: the way back to everything is the key a person tries first."""
    asked = Signal(str)         # the words, a moment after the last letter. An empty field says so at once

    def __init__(self, placeholder, width="text_width", tip=""):
        super().__init__()
        self.setProperty("look", "search")
        self.setPlaceholderText(placeholder)
        self.setAccessibleName(placeholder)
        self.setClearButtonEnabled(True)
        self.size_up(width)
        if tip:
            set_tip(self, tip, placeholder)
        self.pause = QTimer(self, singleShot=True, interval=TYPING_MS)
        self.pause.timeout.connect(self.ask)
        self.written = False            # by the program, just now
        self.textChanged.connect(self._changed)

    def _changed(self, text):
        if not self.written:
            self.pause.start() if text else self.ask()

    def ask(self):
        self.pause.stop()
        self.asked.emit(self.text())

    def settle(self):
        """Before the field goes away: what was typed a moment ago is asked for now."""
        if self.pause.isActive():
            self.ask()

    def put(self, text):
        """Written by the program: there is nothing to look for. The signals of Qt go on, because the cross
        at the end of the field lives by them."""
        self.pause.stop()
        self.written = True
        self.setText(text)
        self.written = False

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape and self.text():
            self.clear()
            return
        super().keyPressEvent(event)

    def paintEvent(self, event):
        super().paintEvent(event)
        side = px("icon") - 2
        QPainter(self).drawPixmap(px("space_s") + 2, (self.height() - side) // 2,
                                  theme.pixmap("search", "text_muted", side, self.devicePixelRatioF()))


class Choice(Sized, QComboBox):
    opening = Signal()          # before its list is shown: what stands there may be out of date

    def __init__(self, choices, name="", tip="", width="text_width"):
        super().__init__()
        # Qt would measure every line for a width that is ours anyway. One line in another writing, as in the
        # list of languages, then loads the fonts of that writing: 40 MB on Windows (measured 2026-12-29).
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.offer(choices)
        self.setAccessibleName(name)
        set_tip(self, tip, name if tip else "")
        self.size_up(width)
        self.setMaxVisibleItems(14)
        tips.watch(self.view().viewport())      # its lines may have tips of their own

    def offer(self, choices):
        """[(value, words)]; what was chosen stays chosen while it is still on the list. Tells nobody, and
        whoever asked for silence before still has it afterwards."""
        choices = list(choices)
        if choices == [(self.itemData(at), self.itemText(at)) for at in range(self.count())]:
            return
        now, shown = self.currentData(), self.view().isVisible()
        if shown:                       # the open list has room for the old lines
            self.hidePopup()
        blocked = self.blockSignals(True)
        self.clear()
        for value, text in choices:
            self.addItem(text, value)
        self.choose(now)
        self.blockSignals(blocked)
        if shown:
            super().showPopup()

    def showPopup(self):
        """The list is as wide as its longest line, so what the field had to shorten is read there whole."""
        self.opening.emit()
        self.view().setMinimumWidth(max(self.width(), self.view().sizeHintForColumn(0) + 2 * px("space_m")))
        super().showPopup()

    def initStyleOption(self, option):
        """Qt cuts words that are too long in the middle of a letter."""
        super().initStyleOption(option)
        room = self.width() - px("control_height") - px("space_m")
        option.currentText = self.fontMetrics().elidedText(option.currentText, Qt.TextElideMode.ElideRight, room)

    def choose(self, value):
        """Shows ``value`` and tells nobody; the first one when it is not on the list."""
        blocked = self.blockSignals(True)
        self.setCurrentIndex(max(0, self.findData(value)))
        self.blockSignals(blocked)

    def wheelEvent(self, event):
        event.ignore()                  # scrolling the page must not change a setting under the pointer

    def paintEvent(self, event):
        super().paintEvent(event)
        side = px("icon_small") + 2
        QPainter(self).drawPixmap(self.width() - side - px("space_s"), (self.height() - side) // 2,
                                  theme.pixmap("down", "text_soft", side, self.devicePixelRatioF()))
