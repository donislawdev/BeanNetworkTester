"""Taking one value away: a small sign beside it, and the same under the right button."""
from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QGridLayout

from ...i18n import T
from .base import Sentence, label, px
from .boxes import Card
from .buttons import Sign
from .popup import Menu

EMPTY = "-"             # what stands where there is no value: nobody wants to copy that


class CopySign(Sign):
    """Copies ``value()``, whatever that is at the moment of the press. ``copy(text, name)`` says what was done."""

    def __init__(self, copy, name, value):
        super().__init__("copy", T("menu.copy_value"), self.take)
        self.copy, self.name, self.value = copy, name, value
        self.setAccessibleName(f"{T('menu.copy_value')}: {name}")

    def there_is(self):
        return self.value() not in ("", None, EMPTY)

    def take(self):
        if self.there_is():
            self.copy(self.value(), self.name)

    def menu_at(self, where):
        menu = Menu(self.window())
        menu.put([(T("menu.copy_value"), self.take if self.there_is() else None)])
        menu.open_at(where)


class OffersCopy:
    """For a widget that shows one value of its own. The sign is there while the pointer is on the widget: with
    twenty of them on a page, twenty signs would be all a person sees. It lies over the widget and moves nothing."""
    sign = None

    def offer(self, copy, name, value):
        self.sign = CopySign(copy, name, value)
        self.sign.setParent(self)
        self.sign.setFocusPolicy(Qt.FocusPolicy.NoFocus)        # by the keys: the button that copies everything
        self.sign.hide()

    def sign_at(self):
        """In the corner, unless the widget knows a better place."""
        return QPoint(self.width() - self.sign.width() - px("space_s"), px("space_s"))

    def enterEvent(self, event):
        super().enterEvent(event)
        if self.sign is not None and self.sign.there_is():
            self.sign.move(self.sign_at())
            self.sign.show()
            self.sign.raise_()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        if self.sign is not None:
            self.sign.hide()

    def contextMenuEvent(self, event):
        if self.sign is not None:
            self.sign.menu_at(event.globalPos())


class Facts(Card):
    """Names, their values and a sign that copies each, line by line. The signs are always there: this card is
    what a person opens to take something away from it."""

    def __init__(self, title, lines, copy):
        """``lines``: (id, name, tip)."""
        super().__init__(title)
        self.values, self.signs = {}, {}
        grid = QGridLayout()
        grid.setHorizontalSpacing(px("space_m"))
        grid.setVerticalSpacing(px("space_line"))
        grid.setColumnStretch(1, 1)
        top = Qt.AlignmentFlag.AlignTop
        for at, (key, name, tip) in enumerate(lines):
            value = self.values[key] = Sentence(EMPTY)
            caption = label(name, ink="muted", tip=tip, wrap=True)
            caption.setFixedWidth(px("fact_name"))
            sign = self.signs[key] = CopySign(copy, name, lambda value=value: value.text)
            sign.dress(look="still")    # a column of them would be louder than the values
            room = sign.sizePolicy()
            room.setRetainSizeWhenHidden(True)      # a value that appears moves nothing
            sign.setSizePolicy(room)
            grid.addWidget(caption, at, 0, Qt.AlignmentFlag.AlignVCenter)
            grid.addWidget(value, at, 1, Qt.AlignmentFlag.AlignVCenter)
            grid.addWidget(sign, at, 2, top)
        self.add(grid)
        self.body.addStretch(1)

    def put(self, said):
        """{id: its value}"""
        for key, words in said.items():
            if key in self.values:
                self.values[key].put(words)
                self.signs[key].setVisible(self.signs[key].there_is())
