"""One setting of the program itself: what it is on the left, the control on the right."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QPlainTextEdit, QSizePolicy, QVBoxLayout, QWidget

from ..look.theme import theme
from .base import label, px, row, set_ink


class Setting(QWidget):
    """A name, a line about it, a control. ``tell`` says below them what is wrong, or what it means now."""

    def __init__(self, name, about, control, tip="", mark=None):
        """``mark``: a question mark beside the name, for what does not fit in a line."""
        super().__init__()
        self.control = control
        words = QVBoxLayout()
        words.setSpacing(px("space_line"))
        title = label(name, wrap=mark is None, tip=tip)
        words.addLayout(row(title, mark, stretch_last=True, gap="space_xs") if mark is not None else row(title))
        if about:
            words.addWidget(label(about, ink="muted", role="caption", wrap=True))
        self.note = label("", role="caption", wrap=True)
        self.note.hide()
        words.addWidget(self.note)
        line = row(words, control, gap="space_xl")
        line.setStretch(0, 1)
        line.setAlignment(control, Qt.AlignmentFlag.AlignVCenter)
        line.setContentsMargins(0, px("space_xs"), 0, px("space_xs"))
        self.setLayout(line)

    def tell(self, text, ink="bad"):
        self.note.setText(text)
        set_ink(self.note, ink)
        self.note.setVisible(bool(text))


class Code(QPlainTextEdit):
    """A text to copy into another program, as high as its lines are. It breaks anywhere: a path has no spaces."""

    def __init__(self, name):
        super().__init__(readOnly=True)
        self.setProperty("look", "code")
        self.setAccessibleName(name)
        self.setFont(theme.font(fixed=True))
        self.setWordWrapMode(self.wordWrapMode().WrapAnywhere)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setTabChangesFocus(True)

    def put(self, text):
        self.setPlainText(text)
        self._fit()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def _fit(self):
        around = self.height() - self.viewport().height() + 2 * round(self.document().documentMargin())
        wanted = round(self.document().size().height()) * self.fontMetrics().lineSpacing() + around
        if wanted != self.height():
            self.setFixedHeight(wanted)
