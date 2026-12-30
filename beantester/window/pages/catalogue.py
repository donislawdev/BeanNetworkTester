"""Every component in every state on one hidden page (Ctrl+Shift+K), with the longest words and odd values.

For the people who build the window, so its samples are not translated. A new component lands here too:
``tests/test_window_look.py`` compares this page with ``widgets/``.
"""
from types import SimpleNamespace

from PySide6.QtWidgets import QGridLayout, QVBoxLayout, QWidget

from ...hotkeys import ChordError
from ..core import keys
from ..core.counters import THROUGHPUT
from ..core.specs import Ask, Chart, Series
from ..core.tables import events_table
from ..look.icons import FILL, STROKE
from ..look.theme import theme
from ..widgets.ask import AskFirst, AskName, AskNote, Explain, HelpButton, Offer, Tell
from ..widgets.asks import Asks, Named
from ..widgets.base import ElidedLabel, Icon, Sentence, Value, label, px, row, tip_html
from ..widgets.boxes import (
    BANNER,
    Banner,
    Banners,
    Beside,
    Card,
    Columns,
    Empty,
    Flow,
    Folding,
    Grid,
    Group,
    Together,
)
from ..widgets.buttons import Button, CheckBox, Fold, Sign, Switch
from ..widgets.chart import Legend, LineChart
from ..widgets.checks import Checks
from ..widgets.chips import Chips
from ..widgets.chords import KeyBox
from ..widgets.copying import CopySign, Facts
from ..widgets.facts import Fact
from ..widgets.figures import Counters, Figures, Share, Stat
from ..widgets.floating import say_here
from ..widgets.inputs import Choice, Input, SearchInput
from ..widgets.keycaps import KeyLines
from ..widgets.pick import PickNames
from ..widgets.popup import Menu, MenuButton
from ..widgets.reading import Reading
from ..widgets.scroll import FitScroll
from ..widgets.setting import Code, Setting
from ..widgets.table import DataTable
from ..widgets.tabs import Tabs
from ..widgets.tiles import Favourite, Meter, ThemeTile, Tile
from .tools import ToolTile

LINK = "+30 ms"
LONG = "A very long text that takes even more room in another language and still has to fit"
PATH = "/a/path/without/a/single/space" * 6
WAITS = "Not applied yet"
LONGEST_KEYS = "Ctrl+Shift+PageDown"
ANSWERS = Chart("answers", (Series("ms", "win.live.waiting", "chart_down"),), "ms", dots=True)
LOOKS = ("start", "primary", "big", "go", "", "quiet", "link", "back", "give", "inline", "danger", "harm")
QUESTIONS = (Ask("address", "Address", hint="A name or an address"),
             Ask("ports", "Ports", echo=lambda text: f"{len(text)} letters", ready=(("Usual ones", "", "80, 443"),)),
             Ask("list", LONG, 1, lambda: ((1, "First"), (2, LONG)), width="choice_width"),
             Ask("seconds", "Seconds", "10", unit="s", width="number_width", extra=True),
             Ask("tick", "A tick", True, extra=True), Ask("view", "Also while it works", False, extra=True, view=True))


def _off(widget):
    widget.setEnabled(False)
    return widget


class CataloguePage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.program = window.program
        box = QVBoxLayout(self)
        box.setContentsMargins(px("space_xl"), 0, px("space_xl"), px("space_xl"))
        box.setSpacing(px("space_m"))
        for title, build in (("Buttons", self._buttons), ("Fields", self._inputs), ("Choices", self._choices),
                             ("Settings", self._settings), ("Messages", self._banners),
                             ("Buttons together", self._together), ("Questions", self._questions),
                             ("Results of a check", self._checks), ("Tiles", self._tiles),
                             ("Figures", self._figures), ("Texts", self._texts), ("Windows", self._windows),
                             ("Charts", self._charts), ("A table with nothing in it", self._tables),
                             ("Icons", self._icons)):
            card = Card(title, LONG if title == "Buttons" else "")
            build(card)
            box.addWidget(card)

    def _buttons(self, card):
        grid = QGridLayout()
        grid.setHorizontalSpacing(px("space_m"))
        for line, look in enumerate(LOOKS):
            grid.addWidget(label(look or "ordinary", ink="muted"), line, 0)
            for at, button in enumerate((Button("Save", "file", look), Button("No icon", look=look),
                                         Button("Icon last", "down", look, icon_last=True),
                                         _off(Button("Disabled", "file", look))), 1):
                grid.addWidget(button, line, at)
        grid.setColumnStretch(5, 1)
        card.add(grid)
        tips = "Hides what is below", "Shows what is below"
        folded = Fold("Hidden", tips, lambda _folded: None)
        folded.put(True)
        card.add(row(Sign("question", "Help"), _off(Sign("cross", "Disabled")), Favourite("Not one", False, lambda: None),
                     Favourite("A favourite", True, lambda: None), Fold("Shown", tips, lambda _folded: None), folded,
                     Fold("A few more words", tips, lambda _folded: None, quiet=True),
                     CopySign(self.program.copy, "A value", lambda: "42"),
                     MenuButton("With a menu", lambda: [("A line", lambda: None), None, (LONG, None)]),
                     stretch_last=True))
        card.add(row(*(Button(words, on_click=lambda words=words, good=good: say_here(self.window(), tip_html(words), good))
                       for words, good in (("Copied", True), (LONG, False))), stretch_last=True))

    @staticmethod
    def _inputs(card):
        wrong = Input("ms", "number_width", name="Wrong", number=True)
        wrong.setText("abc")
        wrong.set_fault("This must be a number.")
        good = Input("ms", "number_width", name="Right", number=True)
        good.setText("999999.99")
        late, later = Input("ms", "number_width", name=WAITS, number=True), Choice(((1, WAITS),), "List")
        late.setText("300")
        for one in (late, later):
            one.set_waits(True)
        text = Input(placeholder="A hint in an empty field", name="Empty")
        long = Input(name="Long")
        long.put(LONG)
        card.add(row(good, late, wrong, _off(Input("KB/s", "number_width", name="Disabled")), stretch_last=True, gap="space_m"))
        card.add(row(text, long, SearchInput("Find"), stretch_last=True, gap="space_m"))
        card.add(row(Choice(((1, "First"), (2, LONG)), "List"), later, _off(Choice(((1, "Disabled"),), "List")),
                     HelpButton("dialogs.match_help_title", "dialogs.match_help"), stretch_last=True, gap="space_m"))
        said = label("", ink="bad")
        box = KeyBox("Keys", "", lambda chord: chord and keys.hotkeys.check_window(chord),
                     lambda error: said.setText(keys.words(error)))
        box.put(LONGEST_KEYS)
        none = KeyBox("No keys", "", None, None)
        card.add(row(box, _off(none), said, stretch_last=True, gap="space_m"))
        said.setText(keys.words(ChordError("win_key")))
        for title, words in (("", ("5 min", "15 min", "30 min")), ("Used lately:", ("a.exe", LONG, *"bcdefghi"))):
            chips = Chips(lambda _value: None, title, Sign("cross", "Forget") if title else None)
            chips.put([(word, word) for word in words], words[1])
            card.add(chips)
        off = Chips(lambda _value: None)
        off.put([(1, "Disabled"), (2, "Disabled and chosen")], 2)
        card.add(_off(off))

    @staticmethod
    def _choices(card):
        on = CheckBox("Ticked", LONG + ". " + LONG + ".")
        late = CheckBox(WAITS), CheckBox("Ticked, not applied yet")
        for one in late:
            one.set_waits(True)
        for one in (on, late[1]):
            one.setChecked(True)
        card.add(row(CheckBox("Empty"), *late, _off(CheckBox("Disabled")), on, stretch_last=True, gap="space_xl"))
        card.add(CheckBox(LONG + ". " + LONG + ". " + LONG))
        tabs = Tabs(["Active", "Something is set", "Something is wrong", "Something waits", "Ordinary"])
        tabs.items[1].set_count(4, "4 settings")
        tabs.items[2].set_count(1, "Wrong", wrong=True)
        tabs.items[3].set_count(0, WAITS, waits=True)
        tabs.pick(0)
        card.add(tabs)

    @staticmethod
    def _settings(card):
        wrong = Setting("With a mistake", LONG, Input("s", "number_width", name="Seconds", number=True))
        wrong.tell("This must be a number.")
        half = [Setting("On", "One line.", Switch("On", True)), Setting(LONG, LONG, Switch("Off")), wrong,
                Setting("With help", "", _off(Switch("Off")), mark=HelpButton("dialogs.match_help_title",
                                                                             "dialogs.match_help")),
                Setting("Disabled", "", _off(Switch("On", True)))]
        code = Code("A text to copy")
        code.put(PATH + "\n" + LONG)
        card.add(Columns([*half, code], "form_width"))

    @staticmethod
    def _banners(card):
        for kind in BANNER:
            card.add(Banner(kind, f"{kind}: {LONG}.", "Action"))
        card.add(Banner("info", f"{LONG}.", "The action below", below=True, on_close=lambda: None))
        card.add(Banner("warn", f"It can be put away: {LONG}.", "Action", on_close=lambda: None))
        card.add(Banner("bad", f"Several things can be done: {LONG}.", on_close=lambda: None,
                        ways=[("One way", lambda: None), (LONG, lambda: None), ("Another", lambda: None)]))
        several = Banners()
        card.add(several)               # first its place: what is shown without one opens as a window
        several.put([("info", "Two that are true"), ("warn", f"at the same time: {LONG}.")])

    @staticmethod
    def _together(card):
        for words in ("Save", "The words of another language"):
            line = Together(Button(words, "bookmark"), Button("Beside it, or under it", "down", icon_last=True))
            line.setMaximumWidth(px("aside_width"))
            card.add(line)

    @staticmethod
    def _questions(card):
        """The questions of a tool: before the work, with wrong answers, in the middle of it, at its end."""
        answers = {ask.key: ask.start for ask in QUESTIONS} | {"address": "example.com"}
        for faults, working, stopping in (({}, False, False), ({"address": LONG, "seconds": "Not a number."}, False, False),
                                          ({}, True, False), ({}, True, True)):
            asks = Asks(QUESTIONS, "Start", "Stop", Button("One more"))
            asks.put(answers, faults, working, stopping)
            card.add(asks)
        for done in (0.0, 0.01, 0.4, 1.0):
            line = Share()
            line.put(done)
            card.add(line)
        card.add(Flow(*(Named(f"Field {at}", Input(name=f"Field {at}"), at % 2 == 0) for at in range(6)), low=True))

    @staticmethod
    def _checks(card):
        checks = Checks()
        checks.put([SimpleNamespace(look=kind, state=kind, name=f"what {kind} is", detail=words)
                    for kind, words in zip(BANNER, ("fine", LONG + ". " + LONG, PATH, ""), strict=True)])
        card.add(checks)

    def _tiles(self, card):
        tiles = [Tile("Ordinary", LINK, "wifi"), Tile("Chosen", "+30 ms · 3% loss", "bars"), Tile(LONG, LONG, "train"),
                 Tile("With a menu", LINK, "bookmark", menu=lambda: Menu(self)),
                 Tile(LONG, LONG, "bookmark", menu=lambda: Menu(self)),
                 Tile("A favourite", LINK, "wifi", star=(True, lambda: None)),
                 Tile("Star when pointed at", LINK, "wifi", star=(False, lambda: None)),
                 Tile(LONG, LONG, "bookmark", menu=lambda: Menu(self), star=(True, lambda: None)),
                 *(self._two_lines(words) for words in ("Two lines", LONG))]
        tiles[1].setChecked(True)
        tiles[0].set_mark("Running")
        card.add(Grid(tiles, "tile_width"))
        card.add(Beside(Tile("Beside", LINK, "wifi"), Tile("Under it when it is narrow", LINK, "wifi")))
        for title, folded in (("A group", False), ("A folded group", True), (LONG, True)):
            group = Group(Icon("bookmark"), title, [Tile("Inside", LINK, "wifi")], folded, lambda _folded: None)
            group.say_chosen("Chosen inside" if title is not LONG else LONG)
            card.add(group)
        for title, opened, words in (("A part that is folded", False, ""), ("Something is set inside", False, LONG),
                                     ("An open one", True, "120 ms"), (LONG, False, LONG)):
            part = Folding(title, LONG, lambda: label("What is inside"), lambda _opened: None, opened)
            part.say(words)
            card.add(part)
        looks = [ThemeTile(name, one) for name, one in theme.themes.items()] + [
            ThemeTile(LONG, theme.themes["light"], theme.themes["dark"])]
        looks[0].setChecked(True)
        card.add(Grid(looks, "theme_width", gap="space_s", balance=False))

    @staticmethod
    def _two_lines(words):
        tile = ToolTile(words, LONG + ". " + LONG, "target", checkable=False, star=(False, lambda: None))
        tile.set_mark("Running")
        return tile

    def _figures(self, card):
        stats = [Stat("Ordinary", "arrow_down", "now", copy=self.program.copy), Stat("Nothing", "queue", "since the start"),
                 Stat(LONG, "file", LONG)]
        stats[0].put("1,234,567 KB/s")
        stats[2].put("99,999,999.99 MB/s")
        card.add(Grid(stats, "stat_width"))
        for before in ("", "7 of 30 (23.3%)"):
            figures = Figures()
            card.add(figures)
            figures.put([("Lost", "9 of 30 (30.0%)", before, "What it is"), ("Average", "-", "", ""),
                         (LONG, LONG, before and LONG, ""), ("The next one", "2 ms", "", "")])
        counted = Counters("Counters", LONG, [("some", "Some", ""), ("none", "None", ""), ("many", LONG, LONG)],
                           self.program.copy)
        counted.put({"some": 7, "many": 123_456_789_012})
        facts = Facts("Values to take away", [("one", "A name", "What it is"), ("none", "Nothing", ""), ("long", LONG, "")],
                      self.program.copy)
        facts.put({"one": "192.0.2.1", "long": LONG})
        told, untold = (Facts("Lines that come and go", (), self.program.copy, "bug_name",
                              ("pen", "Write a note", lambda _key: None)) for _ in range(2))
        told.tell([("one", "Bug 1  ·  0:11", LONG, ""), ("two", "Bug 2  ·  1:02:03", "No note", "")], "Earlier ones: 5.")
        untold.tell((), "There is nothing here yet, and this says what to do about it.")
        card.add(Grid([counted, facts, told, untold], "facts_width"))
        card.add(Sentence("Words that change while a session runs. " * 4))
        for wide in ("aside_width", "number_width"):        # the same words with room and without
            running = Value(grows=False)
            running.put("Session running: 0:06 so far", "good", ("0:06 so far",))
            running.setFixedWidth(px(wide))
            card.add(running)
        card.add(row(*(Meter(level) for level in (3, 2, 1)), Value("1,234", "font_figure", bold=True), gap="space_l",
                     stretch_last=True))

    @staticmethod
    def _texts(card):
        help_page = Reading(f"{LONG}.\n\n    A step to the right - {LONG}. {LONG}.\n        Two steps - {PATH}\n\n"
                            f"1. <A name> stands out. {LONG}. {LONG}.\n2. The second step.\n\n"
                            "    10.0.0.0/16     with 10.0.5.7    letters of one width", named=("<", ">"))
        help_page.setAccessibleName("Words to read")
        help_page.setFixedHeight(px("dialog_height"))
        card.add(help_page)
        for role in ("title", "heading", "strong", "", "caption", "figure"):
            card.add(label(f"{role or 'ordinary'}: Zażółć gęślą jaźń, Ünïcode 0123456789", role=role))
        card.add(row(*(label(ink or "text", ink=ink) for ink in ("", "soft", "muted", "accent", "good", "warn", "bad")),
                     stretch_last=True, gap="space_l"))
        card.add(KeyLines([("F1", "Help"), ("Ctrl++", "The plus is a key too"), (LONGEST_KEYS, LONG)]))
        card.add(ElidedLabel(LONG + ". " + LONG + ". " + LONG + "."))
        card.add(FitScroll(label("Words in room that scrolls when it is low. " + LONG, wrap=True), "facts_least"))
        for said in (("Latency", "120 ms"), ("Changed", "9 %", (), True), (LONG, "1 ms"), ("Programs", LONG),
                     ("Latency", "120 ms", (), True, "30 ms"), ("Taken away", "0%", (), True, "3%", False),
                     ("No room for the old value", "120 ms", (), True, "↓ 30  ↑ 60 ms"),
                     ("Fixed until Stop", "443", (), False, "", True, LONG)):
            line = Fact(lambda _keys, _on: None)
            line.setFixedWidth(px("aside_width"))
            line.put(*said)
            card.add(line)

    def _windows(self, card):
        def show(read, more=None):
            return lambda: PickNames(self.window(), "Choose programs", LONG + ".", read, "Find", more=more,
                                     none="None: every program.").picked()

        def notes(names):
            return {name: ("5 processes" if at % 2 else LONG, "", LONG if at else "") for at, name in enumerate(names)}

        def broken():
            raise OSError("The list could not be read.")

        def check(text):
            return "Too long." if len(text) > 9 else "", "It is there already." if text == "a" else "", "Save"
        card.add(row(Button("A list", on_click=show(lambda: [LONG, *(f"program{n}.exe" for n in range(300))], notes)),
                     Button("An empty list", on_click=show(list)), Button("A list that fails", on_click=show(broken)),
                     Button("A name", on_click=lambda: AskName(
                         self.window(), "Save as your own network", LONG + ".", "", check, LONG).answer()),
                     Button("A note", on_click=lambda: AskNote(
                         self.window(), "What happened?", LONG + ".", LONG, 500).answer()),
                     Button("Before a loss", on_click=lambda: AskFirst(
                         self.window(), "Delete this network?", LONG + ".", "Delete").answer()),
                     Button("An offer", on_click=lambda: Offer(
                         self.window(), "Something to take or to leave", LONG + ".",
                         ("Go there", LONG, lambda: f"It did not open: {PATH}"), LONG + ".").exec()),
                     Button("A page of help", on_click=lambda: Explain(
                         self.window(), "What it is for", f"1. {LONG}.\n2. {LONG}.",
                         keys=("Shortcuts", [("F1", "Help"), (LONGEST_KEYS, LONG)])).exec()),
                     Button("A fault", on_click=lambda: Tell(self.window(), "It did not work", LONG + ".").show_now()),
                     stretch_last=True))

    @staticmethod
    def _charts(card):
        for legend, chart in (
                (Legend(THROUGHPUT), LineChart(THROUGHPUT, lambda: [(n, 200 + n % 7 * 9, 80 + n % 5 * 4)
                                                                    for n in range(60)])),
                (None, LineChart(ANSWERS, lambda: [(n, None if n % 9 == 4 else 20 + n % 7 * 3) for n in range(30)])),
                (None, LineChart(THROUGHPUT, lambda: [], "Nothing to draw yet."))):
            if legend is not None:
                legend.put("254 KB/s", "96 KB/s")
                card.add(legend)
            card.add(chart)

    def _tables(self, card):
        table = DataTable(events_table(self.program), self.program.copy)
        table.setFixedHeight(px("chart_height"))
        card.add(row(table.columns_button(), stretch_last=True))
        card.add(table)
        card.add(Empty("chart", "Nothing here yet", LONG, Button("What to do", look="go")))

    @staticmethod
    def _icons(card):
        names = [*STROKE, *FILL]
        for start in range(0, len(names), 18):
            card.add(row(*(Icon(name, "text_soft", "icon", name) for name in names[start:start + 18]),
                         stretch_last=True, gap="space_m"))
