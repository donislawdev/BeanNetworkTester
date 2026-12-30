"""Small windows: one asks for a name, one asks before something is lost, one says what went wrong."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QSizePolicy, QWidget

from ...i18n import T
from .base import label, px, row, set_ink
from .boxes import Banner, Card
from .buttons import Button, Sign
from .inputs import Input
from .keycaps import KeyLines
from .popup import Modal
from .reading import Reading
from .scroll import Scroll

CLOSE = "buttons.close"
UNBOUNDED = (1 << 24) - 1       # QWIDGETSIZE_MAX, which PySide6 does not name
OF_SCREEN = 0.9                 # the most of the screen a page of help takes


class Small(Modal):
    """Heading, words, whatever the question needs, the buttons on the right: Cancel, then the answer."""

    def __init__(self, parent, title, about):
        super().__init__(parent, title)
        self.setFixedWidth(px("dialog_width"))
        self.box.addWidget(label(about, ink="soft", wrap=True))

    def close_with(self, *buttons):
        self.box.addSpacing(px("space_xs"))
        self.box.addLayout(row(None, *buttons))

    def fit(self):
        """As high as the words need at this width: Qt asks for the height at another one."""
        self.resize(self.width(), self.box.totalHeightForWidth(self.width()))

    def exec(self):
        self.fit()
        return super().exec()


class AskName(Small):
    """``check(text)`` says (what is wrong or "", a word of warning or "", what the button does)."""
    ASKED = "win.ask.name"          # what the field is called for a screen reader
    LEAVES = "buttons.cancel"

    def __init__(self, parent, title, about, name, check, extra=""):
        super().__init__(parent, title, about)
        self.check = check
        self.field = Input(name=T(self.ASKED))
        self.field.setMaximumWidth(px("dialog_width"))
        self.field.setText(name)
        self.field.selectAll()
        self.field.textChanged.connect(self._look)
        self.note = label("", role="caption", wrap=True)
        self.yes = Button(T("win.ask.save"), "check", "go", on_click=self.accept)
        self.yes.setDefault(True)
        self.box.addWidget(self.field)
        self.box.addWidget(self.note)
        if extra:
            self.box.addWidget(Banner("info", extra))
        self.close_with(Button(T(self.LEAVES), on_click=self.reject), self.yes)
        self._look(name)
        self.field.setFocus()

    def _look(self, text):
        fault, warning, action = self.check(text)
        # an empty field is a beginning, not a mistake: the button waits and nothing turns red
        self.field.set_fault(fault if text.strip() else "")
        calm = "warn" if warning else "muted"
        set_ink(self.note, "bad" if fault and text.strip() else calm)
        self.note.setText(fault or warning or " ")
        self.yes.dress(text=action)
        self.yes.setEnabled(not fault)

    def answer(self):
        """What was typed, or None when the window was closed."""
        return self.field.text().strip() if self.exec() else None


class AskNote(AskName):
    """A line of a person's own words, which may stay empty too. Leaving takes nothing back, so it is not
    called "Cancel"."""
    ASKED, LEAVES = "win.note.what", CLOSE

    def __init__(self, parent, title, about, note, longest):
        super().__init__(parent, title, about, note, lambda text: (
            "", "", T("win.note.save" if text.strip() or not note else "win.note.remove")))
        self.field.setPlaceholderText(T("win.note.example"))
        self.field.setMaxLength(longest)


class AskFirst(Small):
    """Before something is lost, or before what takes long. Enter means Cancel: it needs a deliberate press."""

    def __init__(self, parent, title, about, action, icon="trash", look="danger"):
        super().__init__(parent, title, about)
        stay = Button(T("buttons.cancel"), on_click=self.reject)
        stay.setDefault(True)
        self.close_with(stay, Button(action, icon, look, on_click=self.accept))
        stay.setFocus()

    def answer(self):
        return bool(self.exec())


class Tell(Small):
    """What went wrong. It opens and nobody waits for it: the program behind it goes on."""

    def __init__(self, parent, title, text):
        super().__init__(parent, title, text)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        read = Button(T(CLOSE), look="go", on_click=self.accept)
        read.setDefault(True)
        self.close_with(read)
        read.setFocus()

    def show_now(self):
        self.resize(self.width(), self.box.totalHeightForWidth(self.width()))
        self.open()


class Trouble(QLabel):
    """Why a press led to nothing, below the words of a small window. It holds an address, so it can be copied."""

    def __init__(self):
        super().__init__(textFormat=Qt.TextFormat.PlainText, wordWrap=True)
        set_ink(self, "warn")
        self.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.hide()

    def put(self, words):
        self.setText(words)
        self.setVisible(bool(words))


class Offer(Small):
    """Something to take or to leave. It waits for nobody: Enter and Escape close it. ``link``: (words, tip, what
    it does), and that says "" or why there is nothing to see. ``after``: what is good to know but not the point."""

    def __init__(self, parent, title, about, link, after="", icon="heart"):
        super().__init__(parent, title, about)
        if after:
            self.box.addWidget(label(after, ink="muted", wrap=True))
        words, tip, self.go = link
        self.trouble = Trouble()
        self.box.addWidget(self.trouble)
        self.take = Button(words, icon, tip=tip, on_click=self._take)
        leave = Button(T(CLOSE), look="go", on_click=self.reject)
        leave.setDefault(True)
        self.close_with(self.take, leave)
        leave.setFocus()

    def _take(self):
        said = self.go()
        self.trouble.put(said)
        self.fit() if said else self.accept()


class KeysList(Card):
    """Shortcuts and what they do."""

    def __init__(self, title, lines):
        super().__init__(title)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Maximum)
        self.setFixedWidth(px("text_width"))
        self.add(KeyLines(lines))

    def height_now(self):
        """The words go on in a second line where they need to: Qt has to be asked for that."""
        return self.layout().totalHeightForWidth(self.width()) if self.layout().hasHeightForWidth() \
            else self.sizeHint().height()


class Explain(Modal):
    """A page of help, as high as its words need while the screen has room for that. ``read()`` instead of
    ``text`` = the words need a moment to be found. ``named``: see ``Reading``. ``keys``: (heading, [(keys, what
    they do)]), beside the words. ``link``: (words, tip, what it does) of the way to more of it. That says "" or why
    there is nothing to see."""

    def __init__(self, parent, title, text="", read=None, named=("", ""), keys=None, link=None):
        super().__init__(parent, title)
        self.view = view = Reading(text or T("win.pick.reading"), named)
        view.setAccessibleName(title)
        self.keys = KeysList(*keys) if keys else None
        self.main = view                        # it scrolls by itself, and with the keys beside it they scroll together
        if keys:
            both = QWidget()
            both.setLayout(row(gap="space_xl"))
            both.layout().setContentsMargins(0, 0, 0, 0)
            both.layout().addWidget(view, 1, Qt.AlignmentFlag.AlignTop)
            both.layout().addWidget(self.keys, 0, Qt.AlignmentFlag.AlignTop)
            view.stand_whole()
            self.main = Scroll(both)
        self.box.addWidget(self.main, 1)
        self.waits = read is not None
        close = Button(T(CLOSE), look="go", on_click=self.accept)
        close.setDefault(True)
        self.trouble = Trouble()
        self.box.addWidget(self.trouble)
        self.more = Button(link[0], "globe", tip=link[1], on_click=lambda: self.trouble.put(link[2]())) if link else None
        self.box.addLayout(row(*((self.more,) if link else ()), None, close))
        if read is not None:
            self.read_aside(read, lambda words, fault: view.put(fault or words))
        self.fit()

    def fit(self):
        """A short text in a high window looks as if something were missing."""
        wide = px("manual_width" if self.keys else "help_width")
        most = self.parentWidget().screen().availableGeometry() if self.parentWidget() else None
        if most is not None:
            wide = min(wide, most.width())
        self.setMinimumWidth(min(px("help_width"), wide))
        for part in self.findChildren(QWidget):
            part.ensurePolished()               # before that it does not know its letters
        inner = wide - 2 * px("space_l") - (self.keys.width() + px("space_xl") if self.keys else 0)
        words = px("dialog_height") if self.waits else self.view.height_at(inner)
        self.main.setFixedHeight(max(words, self.keys.height_now() if self.keys else 0))
        high = self.box.totalHeightForWidth(wide)       # with the heading, the buttons and the room between
        self.main.setMinimumHeight(px("facts_least"))   # from here on it takes the room there is, and scrolls
        self.main.setMaximumHeight(UNBOUNDED)
        self.resize(wide, high if most is None else min(high, round(most.height() * OF_SCREEN)))


class HelpButton(Sign):
    """A question mark beside a field whose tooltip is not enough."""

    def __init__(self, title, text):
        """Both are keys of texts. ``text`` can be several of them, a paragraph each."""
        parts = (text,) if isinstance(text, str) else text
        super().__init__("question", T(title),
                         lambda: Explain(self.window(), T(title), "\n\n".join(map(T, parts))).exec())
