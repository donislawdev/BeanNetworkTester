"""What the numbers of a page are of, and the way to see the chosen traffic alone, or all of it again."""
from PySide6.QtWidgets import QWidget

from ...i18n import T
from ..core import counters
from ..widgets.base import Icon, Sentence, row
from ..widgets.buttons import Button

SETTING = "scope_view_to_target"


class Covers(QWidget):
    """No words while the numbers simply are of everything there is."""

    def __init__(self, program):
        super().__init__()
        self.program = program
        self.words = Sentence(ink="text_muted")
        self.turn = Button(" ", look="inline", tip=T("win.set.scope_view_about"), on_click=self._turn)
        line = row(Icon("info", "text_muted", "icon_small"), self.words, self.turn)
        line.setStretch(1, 1)
        self.setLayout(line)
        self.refresh()

    def _turn(self):
        self.program.prefs.put(SETTING, not self.program.prefs[SETTING])

    def refresh(self):
        said = counters.covers(self.program)
        self.words.put(said)
        self.turn.dress(text=T("win.covers.count_all" if self.program.samples.targeted else "win.covers.count_chosen"))
        self.turn.setVisible(bool(said) and counters.can_choose(self.program))
        self.setVisible(bool(said))
