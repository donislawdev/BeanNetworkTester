"""Diagnostics: what was checked, a line each. The sentences are long, so it is no table."""
from ...widgets.base import label, px
from ...widgets.boxes import Card
from ...widgets.checks import Checks
from .base import ToolPage


class View(ToolPage):
    def build(self, box):
        card = Card()
        card.body.setSpacing(px("space_l"))
        self.checks = card.add(Checks())
        self.folder = card.add(label("", role="caption", ink="muted", wrap=True))
        box.addWidget(card)
        box.addStretch(1)

    def draw_results(self):
        self.checks.put(self.state.checks())
        self.folder.setText(self.state.folder())
