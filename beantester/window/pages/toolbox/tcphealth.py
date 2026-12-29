"""TCP health: the list above, the chosen connection below it with its round trips in a chart beside."""
from ....i18n import T
from ...core.toolbox.tcphealth import CHART
from ...widgets.boxes import Beside
from .base import ToolPage


class View(ToolPage):
    def build(self, box):
        many, one = self.state.tables
        box.addWidget(self.add_table(many, chosen=True), 2)
        self.one = Beside(self.add_table(one),
                          self.add_chart(CHART, self.state.points, T("tools.tcphealth.chart"),
                                         waiting=T("win.tcphealth.no_line")), (1, 1))
        box.addWidget(self.one, 3)

    def draw_results(self):
        super().draw_results()
        self.one.setVisible(self.state.done)        # without a connection there is nothing to say about one
        if self.state.watch is not None:
            self.tables[self.state.tables[0].id].choose(self.state.watch.key)
