"""What stands around a page: its heading, and above it what a person must know whatever they look at."""
from functools import partial

from PySide6.QtWidgets import QBoxLayout, QVBoxLayout, QWidget

from ...i18n import T
from ..core.warnings import WAYS
from ..widgets.base import label, px, row, text_width
from ..widgets.boxes import Banner, Flow
from ..widgets.buttons import Button
from ..widgets.scroll import Scroll


def _wide(parts):
    """A line of widgets, as ``row`` sets them."""
    return sum(part.sizeHint().width() for part in parts) + (len(parts) - 1) * px("space_s")


class PageFrame(QWidget):
    """The heading every page has, then the page. ``back``: (words, what it does) of the way to the page
    this one was opened from. ``marks`` stand right behind the title."""

    def __init__(self, page, body, actions=(), back=None, marks=()):
        super().__init__()
        self.setObjectName("page")
        box = QVBoxLayout(self)
        gap = px("space_xl")
        box.setContentsMargins(0, px("page_top"), 0, 0)
        box.setSpacing(px("space_l"))
        words = QVBoxLayout()
        words.setSpacing(px("space_line"))
        self.title, self.offers = label(T(page.title), role="title"), Flow(*actions, gap="space_s")
        self.whole = [(self.title, *marks)]     # the lines that are read whole, whatever stands beside them
        if back:
            self.whole.append((Button(back[0], "left", "back", on_click=back[1]),))
            words.addLayout(row(*self.whole[-1], stretch_last=True))
        words.addLayout(row(*self.whole[0], stretch_last=True))
        self.about = label(T(page.about), ink="muted", wrap=True)
        words.addWidget(self.about)
        self.head = row(words, *([self.offers] if actions else ()))
        self.head.setStretch(0, 1)
        self.head.setContentsMargins(gap, 0, gap, 0)
        box.addLayout(self.head)
        # A page that fills the window scrolls too, but only when the window is lower than it can be.
        self.area = Scroll(body, steady=not getattr(body, "scrolls", False))
        box.addWidget(self.area, 1)

    def resizeEvent(self, event):
        """In a low window the room is for the page: what it is for was read the first time. In a narrow one
        the buttons stand under the title, in as many lines as their words need in this language. So they do when
        the words beside them would be left with a strip."""
        super().resizeEvent(event)
        told = self.height() >= px("about_least")
        self.about.setVisible(told)
        words = min(text_width(self.about.text()), px("about_width")) if told else 0
        beside = px("space_s") + self.offers.sizeHint().width() if self.offers.widgets else 0
        needs = max(words, *map(_wide, self.whole)) + beside
        fits = needs <= self.width() - 2 * px("space_xl")
        self.head.setDirection(QBoxLayout.Direction.LeftToRight if fits else QBoxLayout.Direction.TopToBottom)


class Notices(QWidget):
    """The warnings of ``core/warnings.py``, each until it is no longer true."""

    def __init__(self, program):
        super().__init__()
        self.setObjectName("page")
        self.program, self.shown = program, {}
        self.box = QVBoxLayout(self)
        gap = px("space_xl")
        self.box.setContentsMargins(gap, px("space_m"), gap, 0)
        self.box.setSpacing(px("space_s"))
        self.refresh()

    def refresh(self):
        """After the warnings changed, or the page."""
        wanted = {name: (kind, words) for name, kind, words in self.program.warnings.on(self.program.page)}
        for name in [name for name, (said, _banner) in self.shown.items() if wanted.get(name) != said]:
            _said, banner = self.shown.pop(name)
            self.box.removeWidget(banner)
            banner.hide()
            banner.deleteLater()
        for at, (name, (kind, words)) in enumerate(wanted.items()):
            if name not in self.shown:
                banner = Banner(kind, words, **self._answer(name))
                self.box.insertWidget(at, banner)
                self.shown[name] = ((kind, words), banner)
        self.setVisible(bool(wanted))

    def _answer(self, name):
        """What a person can do about it. Only a fault is over once it was read: the others go away when
        their reason does. Two can be put away: "it reaches everything" may be just what is wanted, and one long
        wait in the driver marks the whole session."""
        program = self.program
        ways = [(T(words), partial(program.go, page, card)) for words, page, card in WAYS.get(name, ())]
        hide = {"on_close": lambda: program.warnings.close(name), "close_tip": T("win.warn.hide")}
        return {"fault": {"action": T("buttons.close"), "on_click": program.session.heard},
                "reach": {"action": T("win.sum.choose_program"),
                          "on_click": lambda: program.go("simulation", "target_process"), **hide},
                "engine": {"ways": ways}, "driver": {"ways": ways, **hide}}.get(name, {})
