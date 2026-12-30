"""Choose a network, choose who it touches, press Start. Fine tuning is below and beside."""
from PySide6.QtWidgets import QStackedWidget, QVBoxLayout, QWidget

from ...i18n import T
from ..core import questions, summary
from ..widgets.base import label, px, row
from ..widgets.boxes import Card, Columns
from ..widgets.inputs import SearchInput
from ..widgets.scroll import Scroll, beside
from ..widgets.tabs import Tabs, tab_line
from .aside import Aside
from .fields import FormGrid, LinkGrid, Rare
from .networks import FoundCard, NetworksCard, TilesCard
from .scenario import ScenarioCard

SUMMARY, FOUND = len(questions.TABS), len(questions.TABS) + 1       # after the tabs of the form


class LinkCard(Card):
    def __init__(self, program, opened=False):
        self.grid = LinkGrid(program, opened)
        super().__init__(T("win.card.link"), T("win.card.link_about"), self.grid.asym.widget)
        self.add(self.grid)
        self.refresh = self.grid.refresh


class SectionCard(Card):
    """Any card of the registry, drawn from its entry."""

    def __init__(self, program, section_id):
        super().__init__(*map(T, questions.CARDS[section_id]))
        self.form_grid = self.add(FormGrid(program, questions.section_items(section_id)))
        self.refresh = self.form_grid.refresh


class RareCard(Card):
    """The same, folded away until a person needs it."""

    def __init__(self, program, section_id, opened=False):
        super().__init__()
        side, air = px("space_l"), px("space_m")
        self.body.setContentsMargins(side, air, side, air)
        items = questions.section_items(section_id)
        self.part = self.add(Rare(program, section_id, list(map(T, questions.CARDS[section_id])),
                                  [key for item in items for key in questions.item_keys(item)],
                                  lambda: FormGrid(program, items), opened))
        self.refresh, self.open = self.part.refresh, self.part.open

    @property
    def form_grid(self):
        return self.part.inside


def card_of(program, section_id, opened):
    """``opened``: also a card that is folded for most people. Somebody looks for it by its name."""
    if section_id in questions.RARE:
        return RareCard(program, section_id, opened)
    if section_id == "link":
        return LinkCard(program, opened)
    shaped = {"profiles": NetworksCard, "scenario": ScenarioCard}
    return shaped[section_id](program) if section_id in shaped else SectionCard(program, section_id)


class SimulationPage(QWidget):
    scrolls = True                      # its columns do, each by itself

    def __init__(self, window):
        super().__init__()
        self.program, self.form = window.program, window.program.form
        self.search = SearchInput(T("win.find.simulation"), "aside_width")
        self.search.asked.connect(self._look_for)
        self.head_actions = (self.search,)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(px("space_s"))
        self.tabs = Tabs([*(T(tab.title) for tab in questions.TABS), T("win.tab.summary")])
        self.tabs.items[SUMMARY].hide()
        self.tabs.layout().setContentsMargins(0, 0, 0, 0)
        outer.addLayout(tab_line(self.tabs))
        self.stack = QStackedWidget()
        self.built = [None] * (len(questions.TABS) + 2)          # + the summary, + what a search found
        self.left_at = {}               # tab not built yet -> how far down a person left it
        for _ in self.built:
            self.stack.addWidget(QWidget())
        self.aside, self.narrow, self.shown = Aside(self.program, self.tabs.pick), None, 0
        self.room = QWidget()               # where the summary stands on a narrow page
        QVBoxLayout(self.room).setContentsMargins(0, 0, 0, 0)
        self._put(SUMMARY, Scroll(self.room))
        self.body = row(self.stack, gap="space_l")
        self.body.setStretch(0, 1)
        outer.addLayout(self.body, 1)
        self._arrange(False)
        self.tabs.picked.connect(self._show)
        self.form.changed.connect(self._changed)
        self.program.networks.changed.connect(self._networks_changed)
        self.program.last_programs.changed.connect(lambda: self._changed({"target"}))
        self.program.scenario.changed.connect(lambda: self._changed(frozenset()))
        self.program.session.changed.connect(lambda: self._changed(None))     # what is locked, and what waits for it
        self.program.prefs.changed.connect(self._pref_changed)
        self.tabs.pick(0)
        self._counts()

    # -- beside the form, or a tab of its own ------------------------------------ #
    def resizeEvent(self, event):
        super().resizeEvent(event)
        beside = 2 * px("space_xl") + px("main_least") + px("space_l") + px("aside_width")
        self._arrange(event.size().width() < beside or event.size().height() < px("aside_least"))

    def _arrange(self, narrow):
        if narrow == self.narrow:
            return
        self.narrow = narrow
        self.tabs.items[SUMMARY].setVisible(narrow)
        gap = px("space_xl")
        self.body.setContentsMargins(gap, 0, beside(own=True) if narrow else gap, 0)
        if narrow:
            self.aside.setMinimumWidth(0)
            self.aside.setMaximumWidth(px("form_width"))
            self.room.layout().addWidget(self.aside)
        else:
            self.aside.setFixedWidth(px("aside_width"))
            self.body.addWidget(self.aside)
            self.aside.show()
            if self.tabs.at == SUMMARY:
                self.tabs.pick(0)

    def _put(self, at, widget):
        old, now = self.stack.widget(at), self.stack.currentIndex()
        self.stack.insertWidget(at, widget)
        if old is not widget:
            self.stack.removeWidget(old)
            old.deleteLater()
        self.stack.setCurrentIndex(now)

    # -- kept while the window is built again -------------------------------------- #
    def keep(self):
        return self.shown, self.search.text(), {**self.left_at, **{at: self.stack.widget(at).keep()
                                                for at, cards in enumerate(self.built) if cards and at != FOUND}}

    def bring(self, kept):
        shown, text, self.left_at = kept
        self.tabs.pick(min(shown, SUMMARY - 1) if not self.narrow else shown)
        if text:
            self.search.put(text)
            self._look_for(text)
        self._to_where_it_was(shown)            # the page has opened its first tab by itself, before this

    def _to_where_it_was(self, at):
        """Not before it is on the screen: a hidden part does not know its length yet."""
        if self.built[at] and at in self.left_at:
            self.stack.widget(at).bring(self.left_at.pop(at))

    # -- the parts, each built when it is first looked at ---------------------- #
    def _show(self, at):
        if at < 0:
            return
        self.shown = at
        self.search.put("")             # a tab was chosen while the finds of a search were on screen
        if self.built[FOUND] is not None:
            self.built[FOUND] = None
            self._put(FOUND, QWidget())
        if self.built[at] is None and at != SUMMARY:
            self.built[at] = self._column(at, self._cards(questions.TABS[at].sections))
        self.stack.setCurrentIndex(at)
        self._to_where_it_was(at)

    def _cards(self, sections, opened=False):
        return [card_of(self.program, one, opened) for one in sections]

    def _column(self, at, cards):
        inner = QWidget()
        box = QVBoxLayout(inner)
        box.setContentsMargins(0, 0, px("space_s"), px("space_xl"))
        box.setSpacing(px("space_m"))
        wide = [card for card in cards if isinstance(card, (TilesCard, LinkCard))]
        for card in wide:
            box.addWidget(card)
        rest = [card for card in cards if card not in wide]
        if rest:
            box.addWidget(Columns(rest, "form_width"))
        if not cards:
            box.addWidget(label(T("win.find.nothing"), ink="muted"))
        box.addStretch(1)
        self._put(at, Scroll(inner, steady=True))
        return cards

    # -- after a change ----------------------------------------------------------- #
    def _changed(self, keys):
        """``keys``: of the settings that changed, None = look at every one."""
        for cards in self.built:
            for card in cards or ():
                card.refresh(keys)
        self._counts()

    def _networks_changed(self):
        """A person saved, renamed or deleted one of their own."""
        found = self.built[FOUND]
        if found is not None and any(isinstance(card, FoundCard) for card in found) != bool(self._found_networks()):
            self._look_for(self.search.text())          # the first one a search finds, or the last one is gone
            if not self._found_networks():
                self.search.setFocus()                  # and the keyboard was at that one
        for card in [card for cards in self.built for card in cards or () if isinstance(card, TilesCard)]:
            card.fill()

    def _pref_changed(self, key):
        if key == "rate_unit":          # the speeds under the names of the networks and beside the fields
            searching = self.stack.currentIndex() == FOUND
            self.left_at = self.keep()[2]
            self.built = [None] * len(self.built)
            self._look_for(self.search.text()) if searching else self._show(self.shown)
            self._counts()

    def _counts(self):
        self.aside.refresh()
        counts, wrong = summary.counts(self.aside.found), questions.tabs_of(self.form.faults)
        waits = {fact.tab for fact in self.aside.found if fact.waits}
        waits |= {SUMMARY} if waits else set()
        for at, (item, count) in enumerate(zip(self.tabs.items, (*counts, sum(counts)), strict=True)):
            said = T("win.tab.waits_here") if at in waits else T("win.tab.set_here", n=count)
            item.set_count(count, T("win.tab.wrong_here") if at in wrong else said, at in wrong, at in waits)

    # -- finding a setting ------------------------------------------------------ #
    def open_card(self, section):
        """Somebody elsewhere in the window named a card: its tab."""
        at = questions.tab_of(section)
        self.tabs.pick(at)
        if section in questions.RARE:
            self.built[at][questions.TABS[at].sections.index(section)].open()

    def to_search(self):
        self.search.setFocus()
        self.search.selectAll()

    def _found_networks(self):
        return self.program.networks.found(self.search.text().casefold().split())

    def _look_for(self, text):
        words = text.casefold().split()
        if not words:
            self.tabs.pick(self.shown)
            return
        self.tabs.pick(-1)
        cards = self._cards(questions.found_cards(words), opened=True)
        if self._found_networks():
            cards.insert(0, FoundCard(self.program, self._found_networks))
        self.built[FOUND] = self._column(FOUND, cards)
        self.stack.setCurrentIndex(FOUND)
