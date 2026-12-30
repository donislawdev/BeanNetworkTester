"""Taking one value away: a small sign beside it, and the same under the right button."""
from functools import partial

from PySide6.QtCore import QPoint, Qt, QTimer
from PySide6.QtWidgets import QGridLayout, QWidget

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

    def __init__(self, title, lines, copy, names="fact_name", act=None):
        """``lines``: (id, name, tip). A card whose lines change is made without any and told them by ``tell``.
        ``names``: the size of the column of the names. ``act``: (icon, words, what it does with the id of its line)
        of a second sign in every line."""
        super().__init__(title)
        self.names, self.act = px(names), act
        self.copy, self.values, self.signs, self.lines, self.under = copy, {}, {}, None, None
        self.nothing = label("", ink="muted", wrap=True)
        self._lay(tuple(lines))
        self.add(self.nothing)
        self.nothing.hide()
        self.body.addStretch(1)

    def _lay(self, lines):
        """The lines, new. A list as it was stays: it is told again with every tick."""
        if lines == self.lines:
            return
        self.lines, self.values, self.signs = lines, {}, {}
        old, self.under = self.under, QWidget()
        grid = QGridLayout(self.under)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(px("space_m"))
        grid.setVerticalSpacing(px("space_line"))
        grid.setColumnStretch(1, 1)
        top = Qt.AlignmentFlag.AlignTop         # a name, a long value and its sign begin in one line
        for at, (key, name, tip) in enumerate(lines):
            value = self.values[key] = Sentence(EMPTY)
            caption = label(name, ink="muted", tip=tip, wrap=True)
            caption.setFixedWidth(self.names)
            sign = self.signs[key] = CopySign(self.copy, name, lambda value=value: value.text)
            sign.dress(look="still")    # a column of them would be louder than the values
            room = sign.sizePolicy()
            room.setRetainSizeWhenHidden(True)      # a value that appears moves nothing
            sign.setSizePolicy(room)
            grid.addWidget(caption, at, 0, top)
            grid.addWidget(value, at, 1, top)
            grid.addWidget(sign, at, 3, top)
            if self.act:
                icon, words, call = self.act
                # after the click: it can open a question, and the lines can be laid anew while that is open
                more = Sign(icon, words, partial(QTimer.singleShot, 0, self, partial(call, key)))
                more.setAccessibleName(f"{words}: {name}")
                more.dress(look="still")
                grid.addWidget(more, at, 2, top)
        if old is None:
            self.add(self.under)
        else:
            self.body.replaceWidget(old, self.under)
            old.hide()
            old.deleteLater()
        self.under.setVisible(bool(lines))

    def tell(self, lines, below=""):
        """``lines``: (id, name, what it says, tip). ``below``: a sentence under them, or instead of them."""
        self._lay(tuple((key, name, tip) for key, name, _said, tip in lines))
        self.put({key: said for key, _name, said, _tip in lines})
        self.nothing.setText(below)
        self.nothing.setVisible(bool(below))

    def put(self, said):
        """{id: its value}"""
        for key, words in said.items():
            if key in self.values:
                self.values[key].put(words)
                self.signs[key].setVisible(self.signs[key].there_is())
