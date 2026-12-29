"""A list, and the details of the row that is chosen in it beside the list."""
from ...widgets.boxes import Beside
from .base import ToolPage


class View(ToolPage):
    def build(self, box):
        many, one = self.state.tables
        box.addWidget(Beside(self.add_table(many, chosen=True), self.add_table(one), (5, 6)), 1)
