"""Room that scrolls."""
from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import QScrollArea, QSizePolicy, QWidget

from .base import px


class Scroll(QScrollArea):
    """Room that scrolls, with the page's own background showing through. Sideways only when the window
    is smaller than the narrowest layout.

    It brings its own viewport: asking Qt for the ready one (``viewport()``) hands Python an object
    of an unknown type, and to name it PySide6 builds a class for every widget there is
    (56 classes, measured 2026-12-28).
    """

    def __init__(self, inner, steady=False):
        super().__init__()
        self.setViewport(QWidget())
        self.setWidgetResizable(True)
        if steady:      # the bar's place is kept when there is nothing to scroll: cards keep their width from tab to tab
            self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.setWidget(inner)
        inner.setAutoFillBackground(False)      # setWidget switches it on
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)     # Tab goes to what is inside, and it scrolls along

    def keep(self):
        """How far down it is, as a part of the whole: another size of the letters makes another length."""
        bar = self.verticalScrollBar()
        return bar.value() / (bar.maximum() or 1)

    def bring(self, part):
        bar = self.verticalScrollBar()
        scroll_back(bar, lambda: part * bar.maximum())


def beside(own=False):
    """The margin at the end of a page, so that its cards end where the heading does: the bar stands in
    that margin. ``own``: a part of the page scrolls by itself, with a gap before its bar."""
    return px("space_xl") - px("scroll_bar") - (px("space_s") if own else 0)


SETTLES_MS = 250


def scroll_back(bar, place):
    """To where a person left it: ``place()`` says the value. A page that was just built finds its length
    in a few steps, so for a moment the place is found again with every one of them."""
    find = lambda *_: bar.setValue(round(place()))
    bar.rangeChanged.connect(find)
    find()
    QTimer.singleShot(SETTLES_MS, bar, lambda: bar.rangeChanged.disconnect(find))


class FitScroll(Scroll):
    """As high as what is inside, while there is room; lower, and scrolling, when there is not."""

    def __init__(self, inner, least):
        super().__init__(inner)
        self.inner, self.least = inner, px(least)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Maximum)

    def sizeHint(self):
        return QSize(self.inner.sizeHint().width(), self.inner.sizeHint().height())

    def minimumSizeHint(self):
        return QSize(0, min(self.least, self.inner.sizeHint().height()))
