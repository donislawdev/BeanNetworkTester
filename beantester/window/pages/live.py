"""The session: the speed now and what was damaged, what happened when, the facts for a report of a bug."""
from functools import partial

from PySide6.QtWidgets import QVBoxLayout, QWidget

from ...i18n import T
from ...utils import human_bytes
from ..core import counters, export, files, report
from ..core.tables import arrangement, events_table, keep_arrangement
from ..widgets.base import Icon, Sentence, label, px, row
from ..widgets.boxes import Card, Flow, Grid
from ..widgets.buttons import Button
from ..widgets.chart import Legend, LineChart
from ..widgets.copying import Facts
from ..widgets.figures import Counters, Stat
from ..widgets.inputs import SearchInput
from ..widgets.popup import MenuButton
from ..widgets.table import DataTable, table_card
from ..widgets.tabs import TabbedPage
from .covers import Covers

EMPTY = "-"

MOST_BUGS = 20                  # on the card of the details. The Events tab has all of them


class Overview(QWidget):
    """Large numbers, the chart, the counters."""

    def __init__(self, program):
        super().__init__()
        self.program, self.samples = program, program.samples
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(px("space_m"))
        self.stats = {name: Stat(T(title), icon, T(since), T(tip) if tip else "", program.copy)
                      for name, title, icon, since, tip in counters.LARGE}
        box.addWidget(Grid(self.stats.values(), "stat_width"))
        self.why, self.covers = Sentence(ink="text_soft"), Covers(program)
        said = row(Icon("info", "accent_text", "icon_small"), self.why)
        said.setStretch(1, 1)
        box.addLayout(said)
        box.addWidget(self.covers)
        self.legend = Legend(counters.THROUGHPUT)
        chart = Card(T("win.live.speed"), T("win.live.speed_about"), self.legend)
        self.chart = chart.add(LineChart(counters.THROUGHPUT, lambda: self.samples.history, T("win.live.no_line")), 1)
        box.addWidget(chart, 1)
        self.groups = [Counters(T(title), T(about), [(key, T(name), T(counters.tip(tip))) for key, name, tip in lines],
                                program.copy)
                       for title, about, lines in counters.groups()]
        box.addWidget(Grid(self.groups, "aside_width"))
        program.prefs.changed.connect(lambda _key: self._units())
        self._units()

    def _units(self):
        prefs = self.program.prefs
        self.chart.read_in(prefs.unit, prefs.factor, prefs.figure, prefs["chart_seconds"])
        self.tick()

    def tick(self):
        samples, prefs, session = self.samples, self.program.prefs, self.program.session
        live = self.chart.live = session.running
        now = [prefs.speed(value) for value in samples.rates() or ()] if live else []
        now = now or ["", ""]
        self.chart.update()
        self.legend.put(*now)
        began = bool(samples.stats)
        said = {"down": now[0], "up": now[1], "queue": f"{samples.stats.get('queue', 0):,}" if live else ""}
        if began:
            said |= {"seen": f"{samples.count('seen'):,}", "lost": f"{counters.lost_percent(samples.stats):.1f}%",
                     "data": human_bytes(samples.count("bytes_in") + samples.count("bytes_out"))}
        for name, stat in self.stats.items():
            stat.put(said.get(name) or EMPTY)       # nothing is going on "now" after a session
        self.why.put(self._why(began))
        self.covers.refresh()
        for group in self.groups:
            group.put(samples.stats if began else None)

    def _why(self, began):
        stats = self.samples.stats
        why = counters.why_lost(stats)
        if not why:
            return T("win.live.all_through" if began else "win.live.no_session")
        said = T("win.live.why", why=why)
        return f"{said} {T('win.live.why_limit')}" if counters.limit_explains(stats) else said


class Details(QWidget):
    """What a person puts into a report of a bug: each value to copy, and all of it at once."""

    def __init__(self, program):
        super().__init__()
        self.program = program
        named = {name: (name, T(title), T(tip) if tip else "") for name, title, _said, tip in counters.all_facts(program)}
        self.network = Facts(T("win.story.title"), (), program.copy)
        self.bugs = Facts(T("win.story.bugs"), (), program.copy, "bug_name", ("pen", T("win.note.write"), self._write))
        self.cards = [Facts(T(title), [named[name] for name in names], program.copy) for title, names in counters.FACTS]
        self.report = Button(T("buttons.save_repro"), "save", tip=T("tips.save_repro"),
                             on_click=lambda: files.save_report(program))
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(px("space_m"))
        box.addWidget(Flow(Button(T("win.live.copy_all"), "copy", tip=T("win.live.copy_tip"),
                                  on_click=lambda: program.copy(counters.as_text(program), T("win.live.details"))),
                           Button(T("buttons.copy_cli"), "code", tip=T("tips.copy_cli"),
                                  on_click=lambda: files.copy_command(program)), self.report, gap="space_s"))
        box.addWidget(Grid([self.network, self.bugs, *self.cards], "details_width", balance=False))
        box.addStretch(1)
        program.prefs.changed.connect(lambda _key: self.tick())
        program.host.changed.connect(self.tick)
        self.tick()

    def _write(self, name):
        """A note for the bug of this line."""
        event = self.program.story.named(name)
        if event is not None:
            self.program.events.write(event)

    def tick(self):
        self.program.host.look()
        said = {name: words for name, _title, words, _tip in counters.all_facts(self.program)}
        for card in self.cards:
            card.put(said)
        story = self.program.story
        self.network.tell(story.simulated())
        bugs, more = story.marked(MOST_BUGS)
        left = T("win.bug.more", n=more) if more else ""
        self.bugs.tell(bugs, left if bugs else T("win.bug.none", button=T("win.bug.mark")))
        self.report.setEnabled(self.program.session.engine.effective_seed() is not None)


class EventList(QWidget):
    """What happened when, with a search."""

    def __init__(self, program):
        super().__init__()
        self.program, self.events = program, program.events
        self.search = SearchInput(T("win.find.events"))
        self.search.put(self.events.query)
        self.search.asked.connect(self._look_for)
        self.count = label("", ink="muted")
        spec = events_table(program)
        self.table = DataTable(spec, program.copy, self._order, "list", self._actions)
        self.table.view.selectionModel().selectionChanged.connect(lambda *_: self._chosen())
        self.note = Button(T("win.note.write"), "pen", tip=T("win.note.write_tip"), on_click=self._write)
        self.table.set_sort(self.events.sort, self.events.descending)
        self.table.arrange(arrangement(program, spec), lambda layout: keep_arrangement(program, spec, layout))
        self.table.view.doubleClicked.connect(self._twice)
        box = QVBoxLayout(self)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(px("space_m"))
        box.addLayout(row(self.search, self.note, None, self.count, self.table.columns_button(), gap="space_m"))
        box.addWidget(table_card(self.table), 1)
        self.shown = None
        self.tick()
        self._chosen()

    def _marked(self):
        """The bug that is chosen, or the last one: right after it was seen nobody should have to look for its row."""
        chosen, story = self.table.chosen_rows(), self.program.story
        if chosen:
            event = self.table.model.rows[chosen[0]]        # for a moment also one of the session before
            return event if len(chosen) == 1 and story.about(event) else None
        bugs = story.bugs()
        return bugs[-1] if bugs else None

    def _twice(self, index):
        event = self.table.model.rows[index.row()]
        if self.program.story.about(event):
            self._write(event)

    def _chosen(self):
        event, words = self._marked(), T("win.note.write")
        self.note.setEnabled(event is not None)
        self.note.dress(text=words if event is None else f"{words} · {self.program.story.name(event)}")

    def _actions(self, event, _column, _title, _said):
        return ((T("win.note.write"), lambda: self._write(event)),) if self.program.story.about(event) else ()

    def _write(self, event=None):
        event = event or self._marked()
        if event is not None:
            self.events.write(event)

    def _look_for(self, text):
        self.events.query = text
        self.tick()

    def _order(self):
        self.events.order(self.table.sort_key, self.table.descending)
        self.tick()

    def to_search(self):
        self.search.setFocus()
        self.search.selectAll()

    def keep(self):
        self.search.settle()
        return self.table.keep()

    def bring(self, kept):
        self.table.bring(kept)

    def tick(self):
        rows = self.events.look()
        if rows is not self.shown:
            self.shown = rows
            nothing = (T("win.empty.no_event"), T("win.empty.no_match")) if self.events.total else None
            self.table.put(rows, nothing)
            self._chosen()
            self.count.setText(T("conns.shown_of", shown=f"{len(rows):,}", total=f"{self.events.total:,}")
                               if self.events.total else "")


class LivePage(TabbedPage):
    def __init__(self, window):
        program = self.program = window.program
        super().__init__(((T("win.live.overview"), partial(Overview, program)),
                          (T("app.subtabs.events"), partial(EventList, program)),
                          (T("win.live.details"), partial(Details, program))))
        self.reset = Button(T("win.card.reset_now"), "cut", "harm", T("tips.reset_now"), program.session.reset_now)
        self.report = Button(T("win.report.copy"), "copy", tip=T("win.report.tip"), on_click=partial(report.copy, program))
        self.export = MenuButton(T("buttons.export_csv"), self._exports, tip=T("win.export.tip"))
        self.head_actions = (self.reset, self.report, self.export)
        self.tabs.pick(0)

    def _exports(self):
        """Every kind there is, those without anything to save yet greyed out."""
        program = self.program
        return [*((T(f"win.export.{kind}"), partial(export.save, program, kind) if export.there_is(program, kind) else None)
                  for kind in export.KINDS),
                None, (T("win.export.append", file=files.STATS_FILE), partial(files.add_counters, program))]

    def to_search(self):
        self.tabs.pick(1)
        self.parts[1].to_search()

    def tick(self):
        self.reset.setEnabled(self.program.session.running)
        self.report.setEnabled(report.there_is(self.program))
        self.export.setEnabled(bool(self.program.samples.stats))
        super().tick()
