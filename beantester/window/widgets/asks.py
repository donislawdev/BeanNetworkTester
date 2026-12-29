"""What a tool asks before it starts, drawn from its list of questions (``core/specs.Ask``)."""
from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ...i18n import T
from ..words import bare
from .base import label, px, row
from .boxes import Flow
from .buttons import Button, CheckBox
from .inputs import Choice, Input


class Named(QWidget):
    """A field with its name: above it, or before it where many stand in one line. ``echo`` stands at the
    other end of the name: how the program reads what was typed."""

    def __init__(self, name, field, above):
        super().__init__()
        self.name, self.field = label(name, ink="muted", role="caption" if above else ""), field
        self.echo = label("", ink="muted", role="caption")
        self.name.setBuddy(field)
        if above:
            box = QVBoxLayout(self)
            box.setContentsMargins(0, 0, 0, 0)
            box.setSpacing(px("space_xs"))
            box.addLayout(row(self.name, None, self.echo))
            box.addWidget(field)
        else:
            self.setLayout(row(self.name, field))


class Ready(Button):
    """A chip that fills a field with an answer many people need, lit while it stands there."""

    def __init__(self, words, tip, on_click):
        super().__init__(words, look="chip", tip=tip, on_click=on_click)
        self.setCheckable(True)

    def sizeHint(self):
        return QSize(super().sizeHint().width(), px("mini"))


class Asks(QWidget):
    """The main questions with the button that starts the work right after them, and the smaller ones, which
    have a good answer already, in a line below."""
    answered = Signal(str, object)      # the key of a question, what a person typed or chose
    pressed = Signal()                  # the button, or Enter in a field while nothing works
    opened = Signal(str)                # the list of this question is about to be shown

    def __init__(self, asks, go, stop, *more):
        """``go`` and ``stop``: what the button says before the work and during it. Without ``go`` there is no
        button, without ``stop`` it waits for the end of the work. ``more`` buttons stand after it."""
        super().__init__()
        self.asks, self.go, self.stop, self.working = asks, go, stop, False
        self.fields = {ask.key: self._field(ask) for ask in asks}
        self.button = Button(go, look="go", on_click=self.pressed.emit)
        self.button.setMinimumWidth(px("big_button"))
        if not go:                      # never "show" here: with no parent yet it would open as a window
            self.button.hide()
        self.named = {ask.key: self._named(ask, not ask.extra) for ask in asks}
        self.ready = [(self._ready(ask, title, tip, answer), ask.key, answer)
                      for ask in asks for title, tip, answer in ask.ready]
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(px("space_m"))
        self.lines = [Flow(*(self.named[ask.key] for ask in asks if not ask.extra), self.button, *more, low=True)]
        chips = [Flow(*(chip for chip, *_answer in self.ready), gap="space_row")] if self.ready else []
        below = [*chips, *(self.named[ask.key] for ask in asks if ask.extra)]
        if below:
            self.lines.append(Flow(*below, gap="space_l"))
        for line in self.lines:
            box.addWidget(line)

    def _field(self, ask):
        name, tip = bare(T(ask.title)), T(ask.tip) if ask.tip else ""
        if isinstance(ask.start, bool):
            field = CheckBox(name, tip)
            field.clicked.connect(lambda on: self.answered.emit(ask.key, on))
        elif ask.choices:
            field = Choice(ask.choices(), name, tip, ask.width)
            field.currentIndexChanged.connect(lambda _at: self.answered.emit(ask.key, field.currentData()))
            field.opening.connect(lambda: self.opened.emit(ask.key))
        else:
            field = Input(T(ask.unit) if ask.unit else "", ask.width, T(ask.hint) if ask.hint else "", name, tip,
                          number=bool(ask.unit))
            field.textEdited.connect(lambda text: (self.answered.emit(ask.key, text), self._say_back(ask, text)))
            field.returnPressed.connect(self._entered)
        return field

    def _ready(self, ask, title, tip, answer):
        def fill():
            self._show(self.fields[ask.key], answer)
            self.answered.emit(ask.key, answer)
            self._say_back(ask, answer)
        return Ready(T(title), T(tip), fill)

    def _say_back(self, ask, answer):
        """What the program makes of the answer that stands in the field now, whoever put it there."""
        for chip, key, ready in self.ready:
            if key == ask.key:
                chip.setChecked(ready == answer)
        if ask.echo:
            self.named[ask.key].echo.setText(ask.echo(answer))

    def _named(self, ask, above):
        field = self.fields[ask.key]
        return field if isinstance(field, CheckBox) else Named(bare(T(ask.title)), field, above)

    def _entered(self):
        """Enter starts and never stops: a second press of it is a habit, not a wish to end the work."""
        if not self.working:
            self.pressed.emit()

    def put(self, answers, faults, working, stopping=False, lists=None, hidden=()):
        """What stands in the fields, what is wrong with it, and whether the tool works now: then it cannot
        be changed, or the results would not be the answer to what the fields say. ``lists``: {question: its
        choices now}; ``hidden``: the questions that mean nothing with the other answers."""
        started, self.working = working and not self.working, working
        for key, choices in (lists or {}).items():
            self.fields[key].offer(choices)
        for ask in self.asks:
            self._put_one(ask, answers[ask.key], faults.get(ask.key, ""))
            self.named[ask.key].setVisible(ask.key not in hidden)
        for chip, *_answer in self.ready:
            chip.setEnabled(not working)
        self._put_button(started, stopping)
        for line in self.lines:         # another word or another question has another length
            line.refit()

    def _put_one(self, ask, answer, fault):
        field = self.fields[ask.key]
        self._show(field, answer)
        self._say_back(ask, answer)
        if isinstance(field, Input):
            field.set_fault(fault)
        field.setEnabled(ask.view or not self.working)

    def _put_button(self, started, stopping):
        ends = self.working and self.stop
        self.button.dress(look="" if ends else "go", icon="stop" if ends else "", text=self.stop if ends else self.go)
        self.button.setEnabled(not self.working or bool(self.stop) and not stopping)
        if started and ends:            # the field that had the keyboard is locked now
            self.button.setFocus(Qt.FocusReason.OtherFocusReason)

    @staticmethod
    def _show(field, value):
        if isinstance(field, CheckBox):
            field.setChecked(value)
        elif isinstance(field, Choice):
            field.choose(value)
        else:
            field.put(value)

    def to_field(self, key=None):
        """The keyboard goes to this question, or to the first one."""
        field = self.fields.get(key) or next(iter(self.fields.values()), self.button)
        field.setFocus(Qt.FocusReason.OtherFocusReason)
        if isinstance(field, Input):
            field.selectAll()
