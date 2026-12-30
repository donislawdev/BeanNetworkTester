"""Words to read, from plain text: a page of help, the libraries, what the tools send."""
import math
import re

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QFont, QPainter, QTextBlockFormat, QTextCharFormat
from PySide6.QtWidgets import QFrame, QTextEdit

from ..look.theme import theme
from .base import px, text_width

COLUMNS = re.compile("[^ ] {3,}[^ ]")       # words that stand in columns
STEP = re.compile(r"\d+[.] ")               # how a step of a list begins
INDENT = 4                                  # signs of one step to the right in a text
LINE = 125                                  # percent of the height of a letter
SCROLLING = {Qt.Key.Key_Up, Qt.Key.Key_Down, Qt.Key.Key_PageUp, Qt.Key.Key_PageDown, Qt.Key.Key_Home, Qt.Key.Key_End}


class Reading(QTextEdit):
    """It can be copied from, and it scrolls. The text is never markup. A line that begins further to the right
    is a paragraph of its own there, so what goes on below stays under its beginning. The number of a step
    stands alone at the left, in a circle, and only a line with columns has letters of one width."""

    def __init__(self, text="", named=("", "")):
        """``named``: the two signs around a word that is written on a button. It stands out."""
        super().__init__(readOnly=True)
        self.setProperty("look", "help")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.document().setDocumentMargin(0)
        self.named, self.steps, self.whole = named, [], False
        self.put(text)

    def stand_whole(self):
        """As high as its words from now on, and whoever holds it scrolls it. Its own bar goes away: Qt left it
        standing beside words that were all to be seen, as if something were hidden below them."""
        self.whole = True
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

    def put(self, text):
        self.clear()
        self.steps = []                 # the blocks that begin with a number
        at = self.textCursor()
        for number, line in enumerate(text.splitlines()):
            words = line.lstrip(" ")
            step = STEP.match(words)
            hangs = self._circle() + px("space_s") if step else 0
            _block(at, new=number > 0, steps=(len(line) - len(words)) / INDENT, gap=not words, hangs=hangs)
            if step:            # the number stays a part of the text, to read aloud and to copy, and is drawn apart
                self.steps.append((at.block(), step[0].strip(" .")))
                at.insertText(step[0], _unseen(step[0], hangs))
                words = words[step.end():]
            fixed = COLUMNS.search(words) is not None
            for part, stands_out in self._parts(words):
                at.insertText(part, _letters(bold=stands_out, fixed=fixed))
        self.moveCursor(at.MoveOperation.Start)

    def _parts(self, words):
        """[(some words, are they the name of a button)]"""
        begins, ends = self.named
        if not begins:
            return [(words, False)]
        out = []
        for part in words.split(begins):
            name, closed, rest = part.partition(ends)
            out += [(name, True), (rest, False)] if closed else [(part, False)]
        return out

    def height_at(self, width):
        """How high all of it is when it is so wide."""
        self.document().setTextWidth(width)
        return math.ceil(self.document().size().height())

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.whole:
            self.setFixedHeight(self.height_at(event.size().width()))

    def wheelEvent(self, event):
        """What is as high as its words has nowhere to scroll: that is for whoever holds it."""
        if self.whole:
            event.ignore()
        else:
            super().wheelEvent(event)

    def keyPressEvent(self, event):
        if self.whole and event.key() in SCROLLING and not event.modifiers():
            event.ignore()
        else:
            super().keyPressEvent(event)

    @staticmethod
    def _circle():
        return px("font_body") + px("space_s")

    def paintEvent(self, event):
        super().paintEvent(event)
        if not self.steps:
            return
        painter, side = QPainter(self.viewport()), self._circle()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setFont(theme.font("font_caption", bold=True))
        down, layout = self.verticalScrollBar().value(), self.document().documentLayout()
        for block, number in self.steps:
            place, line = layout.blockBoundingRect(block), block.layout().lineAt(0)
            box = QRectF(place.left() + line.x(), place.top() - down + (line.height() - side) / 2, side, side)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(theme.color("accent_soft"))
            painter.drawEllipse(box)
            painter.setPen(theme.color("accent_text"))
            painter.drawText(box, Qt.AlignmentFlag.AlignCenter, number)


def _letters(role="font_body", bold=False, fixed=False):
    out = QTextCharFormat()
    out.setFont(theme.font(role, bold, fixed))
    return out


def _unseen(words, wide):
    """Letters without a colour that take so much room."""
    out = _letters()
    out.setForeground(Qt.GlobalColor.transparent)
    out.setFontLetterSpacingType(QFont.SpacingType.AbsoluteSpacing)
    out.setFontLetterSpacing((wide - text_width(words)) / len(words))
    return out


def _block(at, new=True, steps=0.0, gap=False, hangs=0):
    """The next paragraph, or how the first one looks. ``gap``: an empty line, lower than one with words.
    ``hangs``: how far its first line begins before the others."""
    how, kinds = QTextBlockFormat(), QTextBlockFormat.LineHeightTypes
    how.setLeftMargin(round(steps * px("space_l")) + hangs)
    how.setTextIndent(-hangs)
    if hangs:                           # the circle of the number is higher than a line
        how.setBottomMargin(px("space_xs"))
    if gap:
        how.setLineHeight(px("space_m"), kinds.FixedHeight.value)
    else:
        how.setLineHeight(LINE, kinds.ProportionalHeight.value)
    if new:
        at.insertBlock(how)
    else:
        at.setBlockFormat(how)
