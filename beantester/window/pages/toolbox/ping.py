"""Ping: every answer in the table, its time in the chart beside it."""
from ....i18n import T
from ...core.toolbox.ping import CHART
from ...widgets.boxes import Beside
from .base import ToolPage


class View(ToolPage):
    def build(self, box):
        state = self.state
        box.addWidget(Beside(self.add_table(*state.tables),
                             self.add_chart(CHART, lambda: state.line, T("win.ping.chart"), T("win.ping.chart_about"),
                                            T("win.ping.no_line"))), 1)
