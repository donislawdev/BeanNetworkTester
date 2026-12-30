"""Looks at a drawn window for the faults a person would see: cut words, boxes on top of each other, a
control the keyboard cannot reach. Each ruler gives a list of what is wrong, empty = nothing.

``test_window_look.py`` shows every ruler a planted fault first. They measure with the font of the
computer they run on, so they hold on any system.
"""
from PySide6.QtCore import QEventLoop, Qt, QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (QAbstractButton, QApplication, QComboBox, QLabel, QLineEdit, QScrollArea, QTableView,
                               QWidget)

from beantester.window.widgets.base import ElidedLabel, Sentence, Value, text_width
from beantester.window.widgets.buttons import CheckBox
from beantester.window.widgets.table import DataTable
from beantester.window.widgets.tiles import Tile

CONTROLS = (QAbstractButton, QLineEdit, QComboBox, QTableView)
QT_OWN = ("QTableCornerButton", "QToolButton")          # parts Qt puts into its own widgets


# A sentence, and how many dots it takes as the title of a column in Segoe UI, which the window is designed in
SENTENCE, IN_SEGOE = "The quick brown fox jumps over the lazy dog", 239


def wider_letters():
    """How much wider this computer writes the title of a column than Windows does, 1 when not wider. A table may
    need that much more room there, and no more."""
    return max(1.0, text_width(SENTENCE, True, "font_caption") / IN_SEGOE)


def wait(ms=0):
    """Lets the window work: 0 = only what is already waiting."""
    if not ms:
        for _ in range(3):
            QApplication.processEvents()
        return
    loop = QEventLoop()
    QTimer.singleShot(ms, loop, loop.quit)      # without the object named, PySide 6.12.1 keeps a piece of every call
    loop.exec()


def turn():
    """The loop of the toolkit gets its turn, timers too: between two looks at something that is awaited."""
    wait(5)


def alive(window):
    """One tick, and the loop of the toolkit gets its turn, as in a window that is looked at."""
    window.tick()
    turn()


class Look:
    """Everything under ``root``, asked of Qt once for all the rulers: that is most of what they cost."""

    def __init__(self, root):
        self.every = [root, *root.findChildren(QWidget)]
        self.seen = [widget for widget in self.every[1:] if widget.isVisible()]


def _look(root):
    return root if isinstance(root, Look) else Look(root)


def _seen(root, kind=QWidget):
    return [widget for widget in _look(root).seen if isinstance(widget, kind)]


def _name(widget):
    said = getattr(widget, "title", "") or getattr(widget, "text", "")
    said = said() if callable(said) else said
    return f"{type(widget).__name__} {said[:40]!r}" if isinstance(said, str) else type(widget).__name__


def cut_numbers(root):
    """A number with its end missing reads as another number. A shorter sentence in its place is whole."""
    def cut(one):
        if isinstance(one, Sentence):
            return one.height() < one.needs()
        return all(text_width(words, one.bold, one.role) > one.width() for words in (one.text, *one.shorter))
    return [one.text for one in _seen(root, Value) if cut(one)]


def cut_words(root):
    """Words that got less room than they need. One shortened on purpose has "..." and a tooltip."""
    out = []
    for widget in _seen(root):
        if isinstance(widget, ElidedLabel) or not isinstance(widget, (QLabel, QAbstractButton)) or not widget.text():
            continue
        words = isinstance(widget, QLabel)
        wraps = words and widget.wordWrap() or isinstance(widget, CheckBox)     # its words go on in a second line
        needs = widget.heightForWidth(widget.width()) if wraps else widget.sizeHint().height() if words else 0
        # a tile shows less of its facts and never less than its name
        narrow = not wraps and not isinstance(widget, Tile) and widget.width() < widget.sizeHint().width()
        if widget.height() < needs or narrow:
            out.append(f"{widget.text()[:40]!r} has {widget.width()}x{widget.height()}, needs "
                       f"{widget.sizeHint().width()}x{max(needs, widget.sizeHint().height())}")
    return out


def cut_cells(root):
    """A figure or a date without its end, in the width a column has by itself. A name or an address may be
    shortened: the tooltip of the cell says it whole."""
    out = []
    for table in _seen(root, DataTable):
        keys, view = table.table.columns, table.view
        for row in range(min(table.model.rowCount(), 40)):
            for at, (text, _ink) in enumerate(table.model.said(row)):
                whole = keys[at].number or not any(sign.isalpha() for sign in text)
                room = view.columnWidth(at) - 2 * table.cells.edge
                if whole and not view.isColumnHidden(at) and text_width(text) > room:
                    out.append(f"{keys[at].key}: {text!r} needs {text_width(text)} and has {room}")
    return out[:5]


def cut_tiles(root):
    """A tile with several lines must be high enough for all of them."""
    return [f"{_name(w)} is {w.height()} high, needs {w.height_at(w.width())}" for w in _seen(root, Tile)
            if w.lines > 1 and w.height() < w.height_at(w.width())]


def sideways(root):
    """Where a person would have to scroll to the side to read a line."""
    return [f"{type(w.widget()).__name__} {w.widget().minimumSizeHint().width()} wide in {w.viewport().width()}"
            for w in _seen(root, QScrollArea) if w.horizontalScrollBar().maximum()]


def squeezed(root):
    """Boxes lower than their contents need, so the contents lie on top of each other."""
    look = _look(root)
    return [f"{_name(w)} is {w.height()} high, needs {w.layout().minimumSize().height()}"
            for w in [look.every[0], *look.seen]
            if w.layout() and w.height() < w.layout().minimumSize().height() - 1]


def sticks_out(root):
    """Something wider than the box it stands in: its right end cannot be seen."""
    return [f"{_name(w)} sticks out of {type(w.parentWidget()).__name__} by "
            f"{w.geometry().right() - w.parentWidget().width()}" for w in _seen(root)
            if not w.isWindow() and w.geometry().right() > w.parentWidget().width()]


def bad_tips(root):
    """Words that did not go through ``base.tip_html`` could be markup from outside. How wide the card gets is
    measured on the card, in ``test_window_takes.py``."""
    return [widget.toolTip()[:60] for widget in _look(root).every
            if widget.toolTip() and not widget.toolTip().startswith("<p ")]


RULERS = (cut_numbers, cut_words, cut_cells, cut_tiles, sideways, squeezed, sticks_out, bad_tips)


def faults(root):
    look = Look(root)
    return [f"{ruler.__name__}: {found}" for ruler in RULERS for found in ruler(look)]


# -- the keyboard ------------------------------------------------------------------------------------------ #
def called(widget):
    """What a screen reader says. What is typed in a field is not its name."""
    return widget.accessibleName() or (widget.text() if isinstance(widget, QAbstractButton) else "")


def walk(window, most=300):
    """Tab from the start until it comes round: (what it reached in order, what is wrong)."""
    seen, wrong = [], []
    for _ in range(most):
        QTest.keyClick(QApplication.focusWidget() or window, Qt.Key.Key_Tab)
        at = QApplication.focusWidget()
        if at is None or (seen and at is seen[0]):
            break
        if at in seen:
            wrong.append(f"Tab cannot leave {called(at)!r}")
            break
        seen.append(at)
    else:
        wrong.append("Tab never comes round")
    wrong += [f"no name: {type(w).__name__}" for w in seen if not called(w)]
    wanted = [w for kind in CONTROLS for w in _seen(window, kind) if w.isEnabled() and w.window() is window
              and w.metaObject().className() not in QT_OWN]
    return seen, wrong + [f"Tab does not reach {type(w).__name__} {called(w)!r}" for w in wanted if w not in seen]
