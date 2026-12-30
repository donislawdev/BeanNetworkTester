"""Every connection of the session: search, sort, hold still, copy, and act on one of them."""
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ...i18n import T
from ...utils import human_bytes
from ..core import files, rows
from ..core.session import STOPPED
from ..core.tables import arrangement, connection_table, keep_arrangement
from ..widgets.ask import HelpButton
from ..widgets.base import Icon, Sentence, Value, label, px, row
from ..widgets.buttons import Button, CheckBox
from ..widgets.inputs import SearchInput
from ..widgets.scroll import beside
from ..widgets.table import DataTable, table_card
from .covers import SETTING, Covers


class ConnectionsPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.program, self.listed = window.program, window.program.connections
        self.search = SearchInput(T("win.find.connections"), tip=T("tips.conn_search"))
        self.search.put(self.listed.query)
        self.search.asked.connect(self.listed.search)
        self.hold = CheckBox(T("win.conn.freeze"), T("tips.freeze"))
        self.hold.setChecked(self.listed.frozen)
        self.hold.clicked.connect(self.listed.freeze)       # by a person: the program lets the rows go by itself
        self.count = label("", ink="muted")
        self.spec = connection_table(self.program)
        self.table = DataTable(self.spec, self.program.copy, self._order, "nodes", self._actions)
        self.table.set_sort(self.listed.sort, self.listed.descending)
        self.table.arrange(arrangement(self.program, self.spec),
                           lambda layout: keep_arrangement(self.program, self.spec, layout))
        self.sums = Value("", ink="text_soft")
        self.covers = Covers(self.program)
        self.export = Button(T("win.conn.export"), "save", tip=T("tips.export_conns"),
                             on_click=lambda: files.save_connections(self.program))
        self.head_actions = (self.export,)
        gap = px("space_xl")
        box = QVBoxLayout(self)
        box.setContentsMargins(gap, 0, beside(), px("space_l"))
        box.setSpacing(px("space_m"))
        box.addLayout(row(self.search, HelpButton("dialogs.conn_search_help_title", "win.conn.help"), self.hold, None,
                          self.count, self.table.columns_button(), gap="space_m"))
        self.of_last = Sentence(T("win.conn.of_last"), ink="text_soft")
        said = row(Icon("info", "accent_text", "icon_small"), self.of_last)
        said.setStretch(1, 1)
        self.note = QWidget()
        said.setContentsMargins(0, 0, 0, 0)
        self.note.setLayout(said)
        box.addWidget(self.note)
        box.addWidget(table_card(self.table), 1)
        below = row(self.sums, self.covers, gap="space_l")
        below.setStretch(1, 1)
        box.addLayout(below)
        self.listed.changed.connect(self._changed)
        self.program.prefs.changed.connect(lambda key: self.listed.recount() if key == SETTING else None)
        self.program.session.changed.connect(self._say_whose)
        self.listed.ask()
        self._changed()

    def keep(self):
        self.search.settle()
        return self.table.keep()

    def bring(self, kept):
        self.table.bring(kept)

    def to_search(self):
        self.search.setFocus()
        self.search.selectAll()

    def tick(self):
        self.listed.tick()

    def _order(self):
        self.listed.order(self.table.sort_key, self.table.descending)

    def _actions(self, item, column, title, said):
        return rows.actions(self.program, item, column, title, said)

    def _changed(self):
        """The worker decided the rows, or a line of the row's menu wrote a search."""
        listed = self.listed
        self.hold.setChecked(listed.frozen)
        if listed.query != self.search.text() and not self.search.pause.isActive():
            self.search.put(listed.query)
        self.table.put(listed.rows, self._why_empty())
        self.export.setEnabled(bool(listed.total))
        self._say_whose()
        found, total, limit = len(listed.rows), listed.total, listed.limit
        limited = found == limit < listed.matched
        words = "conns.shown_of_limited" if limited else "conns.shown_of"
        self.count.setText(T(words, shown=f"{found:,}", total=f"{total:,}", limit=f"{limit:,}") if total else "")
        sums = listed.sums
        self.sums.put(T("conns.totals", down=human_bytes(sums["down"]), up=human_bytes(sums["up"]),
                        total=human_bytes(sums["total"])) if total else "")
        self.covers.refresh()

    def _say_whose(self):
        """The next session begins with an empty list: said while there is still time to save this one. Rows that
        stand still can be of an older session, and the next one leaves them."""
        listed = self.listed
        self.note.setVisible(bool(listed.total) and not listed.frozen and self.program.session.state == STOPPED)

    def _why_empty(self):
        if self.listed.total:
            return T("win.empty.no_connection"), T("win.empty.no_match")
        return (T("win.empty.connections"), T("win.empty.wait")) if self.program.session.running else None
