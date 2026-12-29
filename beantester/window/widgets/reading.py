"""Words to read, from plain text: a page of help, the libraries, what the tools send."""
import re

from PySide6.QtGui import QTextBlockFormat, QTextCharFormat, QTextFrameFormat, QTextTableFormat
from PySide6.QtWidgets import QFrame, QTextEdit

from ..look.theme import theme
from .base import px, text_width

COLUMNS = re.compile("[^ ] {3,}[^ ]")       # words that stand in columns
STEP = re.compile(r"\d+[.] ")               # how a step of a list begins
INDENT = 4                                  # signs of one step to the right in a text
LINE = 125                                  # percent of the height of a letter


class Reading(QTextEdit):
    """It can be copied from, and it scrolls. The text is never markup. A line that begins further to the right
    is a paragraph of its own there, so what goes on below stays under its beginning. The number of a step
    stands alone at the left, and only a line with columns has letters of one width."""

    def __init__(self, text=""):
        super().__init__(readOnly=True)
        self.setProperty("look", "help")
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.document().setDocumentMargin(0)
        self.put(text)

    def put(self, text, parts=()):
        """``parts``: [(a heading, [(name, what it is)])], drawn below the text in two columns."""
        self.clear()
        at = self.textCursor()
        for number, line in enumerate(text.splitlines()):
            words = line.lstrip(" ")
            step = STEP.match(words)
            _block(at, new=number > 0, steps=(len(line) - len(words)) / INDENT, gap=not words,
                   hangs=text_width(step[0]) if step else 0)
            at.insertText(words, _letters(fixed=COLUMNS.search(words) is not None))
        for heading, lines in parts:
            _block(at, gap=True)
            _block(at)
            at.insertText(heading, _letters("font_heading", bold=True))
            _columns(at, lines)
        self.moveCursor(at.MoveOperation.Start)


def _letters(role="font_body", bold=False, fixed=False):
    out = QTextCharFormat()
    out.setFont(theme.font(role, bold, fixed))
    return out


def _block(at, new=True, steps=0.0, gap=False, hangs=0):
    """The next paragraph, or how the first one looks. ``gap``: an empty line, lower than one with words.
    ``hangs``: how far its first line begins before the others."""
    how, kinds = QTextBlockFormat(), QTextBlockFormat.LineHeightTypes
    how.setLeftMargin(round(steps * px("space_l")) + hangs)
    how.setTextIndent(-hangs)
    if gap:
        how.setLineHeight(px("space_m"), kinds.FixedHeight.value)
    else:
        how.setLineHeight(LINE, kinds.ProportionalHeight.value)
    if new:
        at.insertBlock(how)
    else:
        at.setBlockFormat(how)


def _columns(at, lines):
    how = QTextTableFormat()
    how.setBorderStyle(QTextFrameFormat.BorderStyle.BorderStyle_None)
    how.setBorder(0)
    how.setCellSpacing(0)
    how.setCellPadding(px("space_line"))
    how.setTopMargin(px("space_s"))
    table = at.insertTable(len(lines), 2, how)
    for row, (name, what) in enumerate(lines):
        table.cellAt(row, 0).firstCursorPosition().insertText(name, _letters(bold=True))
        cell = table.cellAt(row, 1)
        aside = cell.format().toTableCellFormat()
        aside.setLeftPadding(px("space_l"))
        cell.setFormat(aside)
        cell.firstCursorPosition().insertText(what, _letters())
    at.movePosition(at.MoveOperation.End)
