"""The last thing that happened, and the whole log one click away."""
from PySide6.QtWidgets import QFrame, QPlainTextEdit, QVBoxLayout

from ...i18n import T
from ..widgets.base import ElidedLabel, px, row
from ..widgets.buttons import Button


class LogPanel(QFrame):
    """The log is opened by a person, so it is built when they first ask for it."""

    def __init__(self, log, is_open, on_toggle):
        super().__init__()
        self.log, self.view, self.shown = log, None, -1
        self.words = ElidedLabel("", ink="muted", role="caption")
        self.toggle = Button(T("win.log.name"), "up", "link", on_click=on_toggle, tip=T("win.log.tip"))
        line = QFrame()
        line.setObjectName("status")
        line.setFixedHeight(px("status_bar"))
        box = row(self.words, self.toggle, gap="space_s")
        box.setStretch(0, 1)
        box.setContentsMargins(px("space_xl"), 0, px("space_l"), 0)
        line.setLayout(box)
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(0, 0, 0, 0)
        self.box.setSpacing(0)
        self.box.addWidget(line)
        self.open(is_open)

    def open(self, on):
        if on and self.view is None:
            self.view = QPlainTextEdit(readOnly=True)
            self.view.setProperty("look", "log")
            self.view.setFixedHeight(px("log_height"))
            self.view.setAccessibleName(T("win.log.name"))
            self.box.insertWidget(0, self.view)
        if self.view is not None:
            self.view.setVisible(on)
        self.toggle.dress(icon="down" if on else "up")
        self.is_open, self.shown = on, -1
        self.refresh()

    def refresh(self):
        """The new lines go under the old ones. A person who scrolled up to read is left there."""
        lines, log = self.log.lines, self.log
        self.words.setText("  ".join(lines[-1]) if lines else "")
        if not self.is_open:
            return
        bar = self.view.verticalScrollBar()
        at_the_end, fresh = bar.value() >= bar.maximum(), log.count - self.shown
        self.view.setMaximumBlockCount(log.keep())
        if self.shown < 0 or fresh >= len(lines) or not lines:
            self.view.setPlainText("\n".join(map("  ".join, lines)))
            at_the_end = True
        elif fresh:
            self.view.appendPlainText("\n".join(map("  ".join, list(lines)[-fresh:])))
        self.shown = log.count
        if at_the_end:
            bar.setValue(bar.maximum())
