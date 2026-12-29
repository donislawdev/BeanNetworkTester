"""Small windows: one asks for a name, one asks before something is lost, one says what went wrong."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPlainTextEdit

from ...i18n import T
from ..look.theme import theme
from .base import label, px, row, set_ink
from .boxes import Banner
from .buttons import Button
from .inputs import Input
from .popup import Modal

CLOSE = "buttons.close"


class Small(Modal):
    """Heading, words, whatever the question needs, the buttons on the right: Cancel, then the answer."""

    def __init__(self, parent, title, about):
        super().__init__(parent, title)
        self.setFixedWidth(px("dialog_width"))
        self.box.addWidget(label(about, ink="soft", wrap=True))

    def close_with(self, *buttons):
        self.box.addSpacing(px("space_xs"))
        self.box.addLayout(row(None, *buttons))

    def exec(self):
        """As high as the words need at this width: Qt asks for the height at another one."""
        self.resize(self.width(), self.box.totalHeightForWidth(self.width()))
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


class Explain(Modal):
    """A page of help, with its examples in columns. It can be copied from, and it scrolls.
    ``read()`` instead of ``text`` = the words need a moment to be found."""

    def __init__(self, parent, title, text="", read=None):
        super().__init__(parent, title)
        self.resize(px("help_width"), px("dialog_height"))
        view = QPlainTextEdit(text or T("win.pick.reading"), readOnly=True)
        view.setProperty("look", "help")
        view.setFont(theme.font(fixed=True))
        view.setAccessibleName(title)
        self.box.addWidget(view, 1)
        close = Button(T(CLOSE), look="go", on_click=self.accept)
        close.setDefault(True)
        self.box.addLayout(row(None, close))
        if read is not None:
            self.read_aside(read, lambda words, fault: view.setPlainText(fault or words))


class HelpButton(Button):
    """A question mark beside a field whose tooltip is not enough."""

    def __init__(self, title, text):
        """Both are keys of texts. ``text`` can be several of them, a paragraph each."""
        parts = (text,) if isinstance(text, str) else text
        super().__init__("", "question", "mini", tip=T(title),
                         on_click=lambda: Explain(self.window(), T(title), "\n\n".join(map(T, parts))).exec())
        self.setFixedSize(px("mini"), px("mini"))
