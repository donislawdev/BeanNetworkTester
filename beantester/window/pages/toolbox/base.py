"""What the page of every tool has: the questions with the button, the answer, what it sends, the results.

A tool's own file says which tables and charts it shows and in which order. Everything it knows is in its
``State`` (``core/toolbox``), so the page can go and come back in the middle of the work.
"""
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ....i18n import T
from ....tool_registry import GROUPS, tools_in
from ...core.pages import tool_page
from ...core.tables import arrangement, keep_arrangement
from ...look.theme import theme
from ...widgets.asks import Asks
from ...widgets.base import Icon, Sentence, label, px, row
from ...widgets.boxes import BANNER, Banners, Card, Empty
from ...widgets.buttons import Button, Fold
from ...widgets.chart import Legend, LineChart
from ...widgets.figures import Figures, Share
from ...widgets.popup import Menu
from ...widgets.scroll import beside
from ...widgets.table import DataTable, table_card
from ...widgets.tiles import Favourite


def other_tools(program, button, own):
    """The way from one tool to another without the list: the favourites, then a menu for each group, so
    it stays short however many tools there are."""
    menu = Menu(button)

    def add(to, tool):
        drawn = theme.icon(tool.icon, "text_soft", button.devicePixelRatioF(), px("icon_small") + 2)
        line = to.addAction(drawn, T(tool.title), lambda: program.go(tool_page(tool.id)))
        line.setEnabled(tool.id != own)
    for tool in program.tools.favourites():
        add(menu, tool)
    menu.addSeparator()
    for group in GROUPS:
        inside = menu.addMenu(T(group.title))
        for tool in tools_in(group.id):
            add(inside, tool)
    return menu


class ToolStar(Favourite):
    """At the name of a tool: a person who works with it often says so here, not only in the list."""

    def __init__(self, program, tool):
        self.shelf, self.tool = program.tools.shelf, tool.id
        super().__init__(T(tool.title), self.shelf.is_favourite(tool.id), self._press)

    def _press(self):
        self.shelf.star(self.tool, not self.shelf.is_favourite(self.tool))
        self.put(self.shelf.is_favourite(self.tool))

    def showEvent(self, event):
        """The list can have changed it since."""
        super().showEvent(event)
        self.put(self.shelf.is_favourite(self.tool))


def head(program, tool, *own):
    """The buttons of the page of a tool: ``own`` are the ones it adds."""
    others = Button(T("win.tool.others"), "down", icon_last=True,
                    on_click=lambda: other_tools(program, others, tool.id).open_at(others))
    return (*own, others)


class NotHere(QWidget):
    """A tool that cannot be used: this system does not offer what it needs, or it did not open. The way to
    the other tools stays."""

    def __init__(self, program, tool, why):
        super().__init__()
        self.title_marks, self.head_actions = (ToolStar(program, tool),), head(program, tool)
        box = QVBoxLayout(self)
        box.setContentsMargins(px("space_xl"), 0, beside(), px("space_xl"))
        card = Card()
        card.add(Empty(tool.icon, T("win.tool.not_here"), why))
        box.addWidget(card)
        box.addStretch(1)


class ToolPage(QWidget):
    def __init__(self, window, tool):
        super().__init__()
        self.program, self.tool = window.program, tool
        self.state = state = self.program.tools.state(tool.id)
        self.tables, self.charts = {}, []           # id -> its table
        self.moves = {move.key: self._move(move) for move in state.MOVES}
        self.copy = Button(T(state.COPY) if state.COPY else "", "copy", tip=T(state.COPY_TIP), on_click=self._copy)
        self.save = Button(T("tools.common.export"), "save", tip=T(state.SAVE_TIP) if state.SAVE_TIP else "",
                           on_click=state.save)
        self.title_marks = (ToolStar(self.program, tool),)
        self.head_actions = head(self.program, tool,
                                 *(self.moves[move.key] for move in state.MOVES if move.head),
                                 *((self.copy,) if state.COPY else ()), *((self.save,) if state.SAVE_TIP else ()))
        self.notes = Banners()
        self.asks = Asks(state.ASKS, T(state.GO) if state.GO else "", T(state.STOP) if state.STOP else "",
                         *(self.moves[move.key] for move in state.MOVES if not move.head))
        self.asks.answered.connect(state.answer)
        self.asks.pressed.connect(self._press)
        self.asks.opened.connect(state.look_again)
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(px("space_xl"), 0, beside(), px("space_l"))
        self.box.setSpacing(px("space_m"))
        self.box.addWidget(self.notes)
        self.box.addWidget(self._question())
        self.build(self.box)
        self.stale, self.session = False, ""        # what the session did when this was drawn
        state.changed.connect(self._changed)
        self.draw()

    def _move(self, move):
        return Button(T(move.title), move.icon, tip=T(move.tip) if move.tip else "",
                      on_click=lambda: self.state.move(move.key))

    def _question(self):
        """The card with the question and its answer: a person's eyes never leave it."""
        card = Card()
        card.add(self.asks)
        self.sign, self.verdict = Icon("info", "accent_text"), Sentence()
        self.verdict.bold = True        # the answer: the first thing to read on the page
        self.figures = Figures()
        self.answer = QWidget()
        said = row(self.sign, self.verdict)
        said.setStretch(1, 1)
        self.answer.setLayout(said)
        self.more, self.status, self.share = Sentence(ink="text_soft"), Sentence(ink="text_muted"), Share()
        self.fold = Fold(T("win.tool.details"), (T("win.tool.details_hide"), T("win.tool.details_show")), self._fold,
                         quiet=True)
        self.details = Sentence(ink="text_muted")
        self.sends = label(T(self.tool.sending) if self.tool.sends else "", role="caption", ink="muted", wrap=True)
        said = row(self.fold, self.status, None, gap="space_m")     # the details open right under their button
        said.setStretch(1, 1)
        said.setStretch(2, 0)           # the room is the status's; without one the button keeps its own width
        card.body.setSpacing(px("space_m"))
        for part in (self.answer, self.figures, self.more, said, self.details, self.share, self.sends):
            card.add(part)
        return card

    def _fold(self, folded):
        self.state.unfolded = not folded
        self.draw_question()

    # -- of the tool ----------------------------------------------------------------------------------- #
    def build(self, box):
        """Puts the results under the question: the tables one under another, unless the tool has a page of
        its own."""
        for spec in self.state.tables:
            box.addWidget(self.add_table(spec), 0 if spec.most else 1)
        if all(spec.most for spec in self.state.tables):
            box.addStretch(1)

    def add_table(self, spec, chosen=False):
        """The card of one of the tool's tables. ``chosen``: the details of a chosen row stand beside it."""
        program, state = self.program, self.state
        table = DataTable(spec, program.copy, lambda: state.order(spec.id, table.sort_key, table.descending),
                          spec.icon or self.tool.icon, lambda item, *_where: state.actions(spec.id, item),
                          (lambda key: state.choose(spec.id, key)) if chosen else None)
        table.set_sort(*state.order_of(spec.id))
        table.arrange(arrangement(program, spec), lambda layout: keep_arrangement(program, spec, layout))
        self.tables[spec.id] = table
        return table_card(table)

    def add_chart(self, chart, points, title, about="", waiting=""):
        several = (Legend(chart),) if len(chart.series) > 1 else ()
        card = Card(title, about, *several)
        self.charts.append(card.add(LineChart(chart, points, waiting, "chart_least"), 1))
        return card

    # -- drawn ------------------------------------------------------------------------------------------- #
    def draw(self):
        self.stale, state = False, self.state
        self.session = self.program.session.state
        self.notes.put(state.notes())
        self.draw_question()
        self.draw_results()
        for key, button in self.moves.items():
            button.setEnabled(state.can(key))
        for button in (self.copy, self.save):
            button.setEnabled(state.done)

    def draw_question(self):
        """What is asked, what the tool does now and what it found, in words."""
        state = self.state
        self.asks.put(state.asked, state.faults, state.working, state.stopping, state.lists(), state.hidden())
        ink, words = state.verdict() or ("", "")
        self.answer.setVisible(bool(words))
        if words:
            icon, role = BANNER[ink][:2]
            self.sign.show_icon(icon, role)
            self.verdict.put(words)
        figures = state.figures()
        self.figures.setVisible(bool(figures))
        self.figures.put(figures)
        # What the tool sends is read before the first press. From then on the room is for what it found.
        begun = state.done or state.working
        self.sends.setVisible(self.tool.sends and not begun)
        details = state.details() if begun else ()
        self.fold.setVisible(bool(details))
        self.fold.put(not state.unfolded)
        for line, said in ((self.more, "\n".join(state.says())), (self.status, state.status()),
                           (self.details, "\n".join(details) if state.unfolded else "")):
            line.setVisible(bool(said))
            line.put(said)
        done = state.share()
        self.share.setVisible(done is not None)
        self.share.put(done or 0.0)

    def draw_results(self):
        state = self.state
        for name, table in self.tables.items():
            rows = state.rows(name)
            table.put(rows, None if rows else state.why_empty(name), state.steady(name))
            if state.chosen.get(name) is not None:
                table.choose(state.chosen[name])
        for chart in self.charts:
            chart.live = state.live
            chart.update()

    def _changed(self):
        """Not while another page is in front: it is drawn once, when it is looked at again."""
        self.stale = True
        if self.isVisible():
            self.draw()

    def tick(self):
        self.state.seen()
        if self.stale or self.session != self.program.session.state:
            self.draw()
        elif self.state.working:            # how far it is changes without a word from the worker
            self.draw_question()
            if self.state.FILLS:
                self.draw_results()

    def _press(self):
        state = self.state
        if state.working:
            if state.STOP:
                state.halt()
            return
        state.go()
        wrong = next((ask.key for ask in state.ASKS if ask.key in state.faults), None)
        if wrong:
            self.asks.to_field(wrong)

    def to_search(self):
        """The keyboard goes to the search of its rows, or to its first question."""
        self.asks.to_field("query")

    def _copy(self):
        self.program.copy(self.state.report(), T(self.tool.title))

    # -- the window is built again ------------------------------------------------------------------------- #
    def keep(self):
        return {name: table.keep() for name, table in self.tables.items()}

    def bring(self, kept):
        for name, state in kept.items():
            self.tables[name].bring(state)
