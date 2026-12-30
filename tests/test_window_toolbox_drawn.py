"""The tools in the new window, drawn into memory: every tool with every answer it can have, in every language and
in the least window, the list they stand on, and what a person does with a mouse and a keyboard.

The answers are made up (``tool_answers.py``) and nothing reaches a network (``closed_world.py``).
"""
import threading

import pytest
import tool_answers
import window_rig as rig

rig.needs_qt()

import window_rulers as rulers  # noqa: E402
from closed_world import ClosedWorld  # noqa: E402
from PySide6.QtCore import QEvent, QObject, QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from beantester import capabilities, crashlog, tool_registry  # noqa: E402
from beantester.i18n import T, language_codes, set_language  # noqa: E402
from beantester.nettools import portcheck  # noqa: E402
from beantester.tool_registry import GROUPS, TOOLS  # noqa: E402
from beantester.window.core import toolbox as shelf_of_tools  # noqa: E402
from beantester.window.core.pages import FOOTER, HIDDEN, PLACES, tool_page  # noqa: E402
from beantester.window.look.theme import theme  # noqa: E402
from beantester.window.pages import tools as tools_page  # noqa: E402
from beantester.window.pages.toolbox import base as tool_pages  # noqa: E402
from beantester.window.pages.toolbox.base import NotHere, ToolPage  # noqa: E402
from beantester.window.shell.window import TICK_MS  # noqa: E402
from beantester.window.widgets.base import text_width  # noqa: E402
from beantester.window.widgets.buttons import Button  # noqa: E402
from beantester.window.widgets.popup import Menu  # noqa: E402

SMALLEST, DESIGNED = (800, 480), (1360, 860)
HOLD_S = 120                    # a stand-in that holds a worker waits longer than any test
EVERY_ANSWER = [(tool, name) for tool, (_make, names) in tool_answers.ANSWERS.items() for name in names]
# The answer with the most to say, for what is drawn many times.
FULLEST = {"ping": "patchy", "nat": "open", "portscan": "open", "devices": "home", "trouble": "line", "loadlag": "bad",
           "compare": "best", "sockets": "changed", "tcphealth": "watched", "portcheck": "many", "adapters": "home",
           "exprtest": "no_match", "diagnostics": "bad"}
# What a cell may cut: names, addresses and sentences of any length, whole in the tooltip of the cell.
MAY_BE_CUT = {"name", "description", "device", "program", "process", "proc", "address", "local", "remote", "local_ip",
              "remote_ip", "ipv4", "maker", "holder", "listens", "detail", "value", "note", "server", "service", "what",
              "item"}


@pytest.fixture
def world(monkeypatch):
    made = ClosedWorld(monkeypatch)
    yield made
    assert made.found == []


@pytest.fixture
def window(tmp_path, world):
    with rig.shown(tmp_path) as made:
        yield made


def open_tool(window, tool, answer=""):
    """The page of the tool, once what it reads at the first look has come."""
    window.program.go(tool_page(tool))
    rulers.wait()
    state = window.program.tools.state(tool)
    window.tick()
    rig.until(lambda: not (hasattr(state, "job") and state.job.busy()), rulers.turn)
    if answer:
        tool_answers.put(state, answer)
    rulers.wait()
    return window.pages[tool_page(tool)][0]


def cut_words_of_columns(view):
    """A cell that says one of a few things ("In use") has room for each of them. The rulers look at figures."""
    out = []
    for name, table in view.tables.items():
        for at, column in enumerate(table.table.columns):
            room = table.view.columnWidth(at) - 2 * table.cells.edge
            if column.key.rsplit(".", 1)[-1] in MAY_BE_CUT or table.view.isColumnHidden(at) or column.key == table.table.fills:
                continue
            said = {table.model.said(row)[at][0] for row in range(table.model.rowCount())}
            out += [f"{name}.{column.key}: {text!r}" for text in said if text_width(text) > room]
    return out


def faults(window, view):
    return rulers.faults(window) + cut_words_of_columns(view)


# -- nothing is cut ------------------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("size", [DESIGNED, SMALLEST])
def test_every_tool_fits_with_every_answer(tmp_path, world, size):
    with rig.shown(tmp_path, size) as window:
        wrong = {}
        for tool in TOOLS:
            view = open_tool(window, tool.id)
            wrong[tool.id, "opened"] = faults(window, view)
        for tool, answer in EVERY_ANSWER:
            view = open_tool(window, tool, answer)
            wrong[tool, answer] = faults(window, view)
        assert {name: found for name, found in wrong.items() if found} == {}
        assert len(wrong) > 40


@pytest.mark.parametrize("interface, text", [(80, 90), (150, 100), (100, 150)])
def test_every_tool_fits_at_other_sizes(tmp_path, world, interface, text):
    with rig.shown(tmp_path) as window:
        window.program.prefs.put("interface_size", interface)
        window.program.prefs.put("text_size", text)
        rulers.wait()
        window.resize(theme.size("window_min_width"), theme.size("window_min_height"))
        wrong = {tool: found for tool, answer in FULLEST.items()
                 if (found := faults(window, open_tool(window, tool, answer)))}
        window.program.go("tools")
        rulers.wait()
        assert wrong == {} and rulers.faults(window) == []


def test_every_tool_fits_in_every_language(tmp_path, world):
    with rig.shown(tmp_path, SMALLEST) as window:
        wrong = {}
        for code in language_codes():
            window.speak(code)
            for tool, answer in FULLEST.items():
                wrong[code, tool] = faults(window, open_tool(window, tool, answer))
        assert {name: found for name, found in wrong.items() if found} == {}


def test_a_word_that_is_cut_is_found(window):
    view = open_tool(window, "portcheck", "many")
    assert faults(window, view) == []
    table = view.tables["port_check"]
    at = [column.key.rsplit(".", 1)[-1] for column in table.table.columns].index("verdict")
    table.view.setColumnWidth(at, 40)
    assert any("verdict" in one for one in cut_words_of_columns(view))


# -- nothing opens beside the window ----------------------------------------------------------------------------------- #
class Strays(QObject):
    """Watches for a part that is shown before it has its place: the system opens it as a small window of its own,
    for a moment, and that one takes the keyboard."""

    def __init__(self, window):
        super().__init__()
        self.window, self.found = window, []
        QApplication.instance().installEventFilter(self)

    def eventFilter(self, one, event):
        if event.type() == QEvent.Type.Show and isinstance(one, QWidget) and one.isWindow() and one is not self.window:
            self.found.append((self.window.program.page, type(one).__name__))
        return False

    def end(self):
        QApplication.instance().removeEventFilter(self)
        return self.found


def test_no_part_of_a_page_opens_as_a_window_of_its_own(window):
    watch = Strays(window)
    for page in (*PLACES, *FOOTER, *HIDDEN):
        window.program.go(page.id)
        rulers.wait()
    for tool, answer in EVERY_ANSWER:
        open_tool(window, tool, answer)
    window.speak("de")
    rulers.wait()
    assert watch.end() == []
    canary = Strays(window)
    part = Button("Shown too early")
    part.setVisible(True)
    assert canary.end() == [(window.program.page, "Button")]
    rig.bury(part)


# -- the keyboard ----------------------------------------------------------------------------------------------------- #
def test_the_keyboard_reaches_everything_on_every_tool(window):
    window.activateWindow()
    wrong = {}
    for tool, answer in FULLEST.items():
        open_tool(window, tool, answer)
        _seen, wrong[tool] = rulers.walk(window)
    window.program.go("tools")
    rulers.wait()
    _seen, wrong["the list"] = rulers.walk(window)
    assert {name: found for name, found in wrong.items() if found} == {}


def test_enter_starts_and_a_second_one_does_not_stop(window, monkeypatch):
    begun, gate, stopped = threading.Event(), threading.Event(), []

    def check(*_args, progress, **_more):
        begun.set()
        assert gate.wait(HOLD_S)
        stopped.append(progress.stopped)
        return tool_answers.made_up("portcheck", "free")
    monkeypatch.setattr(portcheck, "check", check)
    monkeypatch.setattr(portcheck, "audit_question", lambda *_a: None)
    view = open_tool(window, "portcheck")
    window.activateWindow()
    field, button = view.asks.fields["ports"], view.asks.button
    field.setFocus()
    assert button.text() == T("tools.portcheck.check")
    QTest.keyClicks(field, "8080")
    assert view.state.asked["ports"] == "8080" and view.asks.named["ports"].echo.text() == T(
        "tools.portscan.ports_count", n=1)
    QTest.keyClick(field, Qt.Key.Key_Return)
    rig.until(begun.is_set, rulers.wait)
    assert button.text() == T("tools.portcheck.stop")
    assert QApplication.focusWidget() is button and not field.isEnabled(), "Space stops it, and nothing can be changed"
    assert not view.asks.fields["TCP"].isEnabled() and view.asks.fields["hide_free"].isEnabled()
    view.asks._entered()
    assert view.state.working and not view.state.progress.stopped
    QTest.keyClick(button, Qt.Key.Key_Space)
    rulers.wait()
    assert view.state.stopping and not button.isEnabled() and T("tools.common.stopping") == view.status.text
    gate.set()
    rig.until(lambda: view.state.done, rulers.turn)
    assert stopped == [True] and field.isEnabled() and button.text() == T("tools.portcheck.check")


def test_a_wrong_answer_is_said_at_its_field_and_the_keyboard_goes_there(window):
    view = open_tool(window, "portscan")
    window.activateWindow()
    QTest.mouseClick(view.asks.button, Qt.MouseButton.LeftButton)
    rulers.wait()
    field = view.asks.fields["address"]
    assert field.property("fault") is True and field.hasFocus() and view.answer.isVisible()
    assert view.verdict.text == view.state.faults["address"]
    QTest.keyClicks(field, "1")
    assert field.property("fault") is not True and not view.answer.isVisible()
    ports = view.asks.fields["ports"]

    def lit():
        return [chip.text() for chip, *_answer in view.asks.ready if chip.isChecked()]
    assert lit() == [T("tools.portscan.common")]
    ready = next(chip for chip, *_answer in view.asks.ready if chip.text() == T("tools.portscan.well_known"))
    ready.click()
    assert ports.text() == view.state.asked["ports"] == "1-1024" and lit() == [ready.text()]
    ready.click()
    assert lit() == [ready.text()], "a second press changes nothing in the field"
    QTest.keyClicks(ports, "5")
    assert lit() == [], "a person typed other ports"


def test_a_short_table_is_as_high_as_its_rows(window):
    """What stands below it gets the rest of the page."""
    view = open_tool(window, "trouble", "line")
    steps, rows = view.tables["trouble_steps"], len(view.state.rows("trouble_steps"))
    last = steps.view.visualRect(steps.model.index(rows - 1, 0)).bottom()
    left = steps.view.viewport().height() - last
    assert rows == 5 and 0 <= left <= theme.size("scroll_bar") + 2, left
    empty = open_tool(window, "loadlag").tables["loadlag"]
    assert empty.height() >= empty.empty.minimumSizeHint().height(), "the words of an empty one have room"


def test_the_numbers_of_an_answer_stay_where_they_are(window):
    """A run of pings changes them every second: what a person reads must not jump."""
    figures = open_tool(window, "ping", "patchy").figures
    places = [one.x() for one in figures.widgets]
    drawn = figures.drawn
    figures.put([one._replace(value="1") for one in drawn])
    assert [one.x() for one in figures.widgets] == places
    figures.put(drawn[:2])
    assert [one.isVisible() for one in figures.widgets] == [True, True, False, False, False]
    figures.put([one._replace(was="") for one in drawn])
    assert not any(one.was.isVisible() for one in figures.widgets) and len({one.y() for one in figures.widgets}) == 1


def test_search_goes_to_the_rows_of_a_list_or_to_the_first_question(window):
    window.activateWindow()
    for tool, field in (("sockets", "query"), ("ping", "address")):
        view = open_tool(window, tool)
        window.setFocus()
        QTest.keyClick(window, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier)
        rulers.wait()
        assert view.asks.fields[field].hasFocus(), tool


# -- a page comes and goes, the work stays --------------------------------------------------------------------------------- #
def test_a_question_of_a_tool_does_not_stop_the_clock_of_the_window(window, monkeypatch):
    """The clock may be the first to find out that a plan is ready. Asked from inside of it, the question holds
    it until a person answers: a session would run on without its time and without its end."""
    program, state, ticks, during = window.program, open_tool(window, "portscan").state, [], []
    window.timer.timeout.connect(lambda: ticks.append(1))
    program.session.start()
    rig.until(lambda: program.session.running, rulers.turn)

    def asks(_found):
        before = len(ticks)
        rulers.wait(4 * TICK_MS)
        during.append(len(ticks) - before)
    monkeypatch.setattr(state, "planned", asks)
    monkeypatch.setattr(state.job._model, "_done", None)        # so that only the clock can find it
    state.plan(lambda _progress: "a plan")
    rig.until(lambda: during, rulers.turn)
    assert during[0] >= 2


def test_another_language_in_the_middle_of_the_work_loses_nothing(window, monkeypatch):
    gate = threading.Event()

    def check(*_args, **_more):
        assert gate.wait(HOLD_S)
        return tool_answers.made_up("portcheck", "many")
    monkeypatch.setattr(portcheck, "check", check)
    monkeypatch.setattr(portcheck, "audit_question", lambda *_a: None)
    view = open_tool(window, "portcheck")
    view.asks.fields["ports"].setText("80")
    view.state.answer("ports", "80")
    view.asks.button.click()
    window.speak("pl")
    rulers.wait()
    again = window.pages[tool_page("portcheck")][0]
    assert again is not view and again.state is view.state and again.state.working
    assert again.asks.fields["ports"].text() == "80" and again.asks.button.text() == T("tools.portcheck.stop")
    gate.set()
    rig.until(lambda: again.state.done, rulers.turn)
    assert again.tables["port_check"].model.rowCount() == 6
    window.speak("en")
    rulers.wait()
    assert window.pages[tool_page("portcheck")][0].tables["port_check"].model.rowCount() == 6


def test_a_page_nobody_looks_at_is_drawn_once_when_it_is_looked_at(window, monkeypatch):
    view = open_tool(window, "compare", "best")
    drawn, really = [], ToolPage.draw
    monkeypatch.setattr(ToolPage, "draw", lambda page: (drawn.append(page.tool.id), really(page)))
    window.program.go("tools")
    rulers.wait()
    for _ in range(3):
        tool_answers.put(view.state, "none")
    assert drawn == [] and view.stale
    window.program.go(tool_page("compare"))
    rulers.wait()
    assert drawn == ["compare"] and view.tables["compare"].model.rowCount() == 2


def test_an_idle_tool_lets_the_window_sleep(window):
    for tool in ("compare", "adapters", "sockets"):
        open_tool(window, tool, FULLEST[tool])
        window.tick()
        assert not window.timer.isActive(), tool
    open_tool(window, "tcphealth", "watched")
    assert window.timer.isActive()
    window.program.go("live")
    rulers.wait()
    window.tick()
    assert not window.timer.isActive()


def test_what_a_person_arranged_in_a_table_stays_with_the_new_rows(window):
    view = open_tool(window, "compare", "best")
    table = view.tables["compare"]
    table._sort_by(0)
    assert [row.place.typed for row in view.state.rows("compare")][0] == "eu-central.example.com"
    table.view.selectRow(1)
    chosen = table.model.said(1)
    tool_answers.put(view.state, "best")
    rulers.wait()
    assert [index.row() for index in table.view.selectionModel().selectedRows()] == [1] and table.model.said(1) == chosen
    window.speak("de")
    rulers.wait()
    table = window.pages[tool_page("compare")][0].tables["compare"]
    assert table.model.rowCount() == 6 and [at.row() for at in table.view.selectionModel().selectedRows()] == [1]


def test_the_details_stand_for_the_row_that_is_chosen(window):
    view = open_tool(window, "adapters", "home")
    many, one = view.tables["adapters"], view.tables["adapter_details"]
    first = one.model.said(0)[1][0]
    assert first == "Ethernet"
    many.view.selectRow(0)
    rulers.wait()
    assert one.model.said(0)[1][0] != first


def test_the_menu_of_a_row_leads_to_another_tool(window, monkeypatch):
    offered = []

    def person(menu, _where):
        lines = {action.text(): action for action in menu.actions()}
        offered.append(list(lines))
        lines[T("menu.ping_address")].trigger()
        menu.deleteLater()
    monkeypatch.setattr(Menu, "open_at", person)
    view = open_tool(window, "devices", "home")
    table = view.tables["devices"]
    table.view.open_menu(table.model.index(0, 0), QPoint(5, 5))
    rulers.wait()
    assert offered and window.program.page == tool_page("ping")
    state = window.program.tools.state("ping")
    assert state.asked["address"] == "192.0.2.1"
    state.halt()


# -- a tool that is not there ------------------------------------------------------------------------------------------------- #
def test_a_tool_the_system_cannot_run_says_why_and_leads_to_the_others(window, monkeypatch):
    monkeypatch.setattr(capabilities.CAPABILITIES["devices"].module, "supported", lambda: False)
    window.program.go(tool_page("devices"))
    rulers.wait()
    view = window.pages[tool_page("devices")][0]
    assert isinstance(view, NotHere) and rulers.faults(window) == []
    assert view.findChild(Button) is None and len(view.head_actions) == 1
    marks = window.pages[tool_page("devices")][1].whole[0][1:]
    assert len(marks) == 2 and all(mark.isVisible() for mark in marks), "its help and its star"


def test_a_tool_that_does_not_open_leaves_the_others_alone(window, monkeypatch):
    noted = []
    monkeypatch.setattr(crashlog, "note", lambda error, where: noted.append((type(error), where)))
    monkeypatch.setattr(tool_pages.ToolPage, "_question", lambda _page: [][1])
    window.program.go(tool_page("compare"))
    rulers.wait()
    assert isinstance(window.pages[tool_page("compare")][0], NotHere)
    assert noted == [(IndexError, "window.toolbox.compare")]
    monkeypatch.undo()
    open_tool(window, "exprtest", "match")
    assert isinstance(window.pages[tool_page("exprtest")][0], ToolPage)


# -- the list of them ------------------------------------------------------------------------------------------------------------ #
def list_of(window):
    window.program.go("tools")
    rulers.wait()
    return window.pages["tools"][0]


def test_every_tool_opens_from_its_tile_and_the_way_back_is_there(window):
    page = list_of(window)
    assert set(page.tiles) == {tool.id for tool in TOOLS}
    for tool in TOOLS:
        list_of(window).tiles[tool.id].click()
        rulers.wait()
        assert window.program.page == tool_page(tool.id)
        assert isinstance(window.pages[window.program.page][0], (ToolPage, NotHere)), tool.id


def test_a_favourite_stands_once_and_first_and_the_menu_of_every_tool_knows_it(window):
    page = list_of(window)
    where = {name: tile.mapTo(page, QPoint()) for name, tile in page.tiles.items()}
    page.tiles["compare"].star.click()
    rulers.wait()
    assert page.tiles["compare"].star.on and where == {
        name: tile.mapTo(page, QPoint()) for name, tile in page.tiles.items()}, "nothing jumps under the pointer"
    open_tool(window, "ping")
    page = list_of(window)
    assert len(page.tiles) == len(TOOLS) and page.tiles["compare"].mapTo(page, QPoint()).y() < min(
        tile.mapTo(page, QPoint()).y() for name, tile in page.tiles.items() if name != "compare")
    view = open_tool(window, "ping")
    menu = tool_pages.other_tools(window.program, view.head_actions[-1], "ping")
    assert menu.actions()[0].text() == T("tools.compare.tab") and len(menu.actions()) == 2 + len(GROUPS)
    inside = [line for action in menu.actions() if action.menu() for line in action.menu().actions()]
    assert len(inside) == len(TOOLS) and [line.text() for line in inside if not line.isEnabled()] == [T("tools.ping.tab")]
    rig.bury(menu)


def test_the_star_on_the_page_of_a_tool_and_the_one_in_the_list_are_one(window):
    def stars():
        return view.title_marks[0].on, page.tiles["ping"].star.on
    page = list_of(window)
    view = open_tool(window, "ping")
    assert stars() == (False, False)
    view.title_marks[0].click()
    list_of(window)
    assert stars() == (True, True) and window.program.tools.shelf.is_favourite("ping")
    page.tiles["ping"].star.click()
    rulers.wait()
    open_tool(window, "ping")
    assert stars() == (False, False), "the page was built before the list took it back"


# -- what is read at once, and what waits --------------------------------------------------------------------------------------- #
def lines_of(view):
    return {name: line.isVisibleTo(view) for name, line in
            (("sends", view.sends), ("fold", view.fold), ("details", view.details))}


def test_what_a_tool_sends_is_read_before_the_press_and_later_on_request(window):
    view = open_tool(window, "portscan")
    assert lines_of(view) == {"sends": True, "fold": False, "details": False}
    view = open_tool(window, "portscan", "open")
    assert lines_of(view) == {"sends": False, "fold": True, "details": False}
    view.fold.click()
    rulers.wait()
    assert lines_of(view)["details"] and T("tools.portscan.sends") in view.details.text
    assert view.fold.toolTip() != "" and T("win.tool.details_hide") in view.fold.toolTip()
    view.fold.click()
    rulers.wait()
    assert not lines_of(view)["details"]


def test_details_a_person_opened_stay_open(window):
    """With the next results, on the way back from another page, and when the window is built again."""
    view = open_tool(window, "portscan", "open")
    view.fold.click()
    state = view.state
    for again in (lambda: tool_answers.put(state, "silent"), lambda: list_of(window), lambda: window.speak("de"),
                  lambda: window.speak("en")):
        again()
        view = open_tool(window, "portscan")
        assert lines_of(view)["details"] and not view.fold.folded
    assert not open_tool(window, "nat", "open").state.unfolded, "each tool has its own"


def test_a_search_finds_a_tool_and_enter_opens_the_best_one(window):
    page = list_of(window)
    window.activateWindow()
    page.to_search()
    QTest.keyClicks(page.search, "port sc")
    rig.until(lambda: list(page.tiles) == ["portscan"], rulers.turn)
    page.search.setText("no such tool")
    rig.until(lambda: not page.tiles, rulers.turn)
    assert rulers.faults(window) == []
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    assert window.program.page == "tools", "nothing was found, so nothing opens"
    page.search.setText("ping")
    QTest.keyClick(page.search, Qt.Key.Key_Return)
    assert window.program.page == tool_page("ping"), "Enter does not wait for the pause after a word"


def test_a_tool_at_work_is_marked_on_its_tile(window, monkeypatch):
    gate = threading.Event()
    monkeypatch.setattr(portcheck, "check", lambda *_a, **_k: gate.wait(HOLD_S) and tool_answers.made_up("portcheck", "free"))
    monkeypatch.setattr(portcheck, "audit_question", lambda *_a: None)
    page = list_of(window)
    state = window.program.tools.state("portcheck")
    state.asked["ports"] = "80"
    state.go()
    assert page.tiles["portcheck"].mark == T("win.tile.running") and page.tiles["ping"].mark == ""
    gate.set()
    rig.until(lambda: state.done, rulers.turn)
    assert page.tiles["portcheck"].mark == ""


class Another(tool_registry.Tool):
    """A tool that is not there yet, with the words of one that is."""
    title = property(lambda tool: f"tools.{tool.id.split('-')[0]}.tab")
    about = property(lambda tool: f"tools.{tool.id.split('-')[0]}.about")
    sending = property(lambda tool: f"tools.{tool.id.split('-')[0]}.sending")


@pytest.mark.parametrize("size", [DESIGNED, SMALLEST])
def test_a_hundred_tools_fit_as_well(tmp_path, world, monkeypatch, size):
    """The list grows for years."""
    many = tuple(Another(f"{one.id}-{at}", one.group, one.icon, one.sends, one.needs)
                 for at in range(100) for one in [TOOLS[at % len(TOOLS)]])
    monkeypatch.setattr(shelf_of_tools, "TOOLS", many)
    monkeypatch.setattr(tools_page, "tools_in", lambda group: [tool for tool in many if tool.group == group])
    monkeypatch.setattr(tool_pages, "tools_in", lambda group: [tool for tool in many if tool.group == group])
    with rig.shown(tmp_path, size) as window:
        page = list_of(window)
        assert len(page.tiles) == 100 and rulers.faults(window) == []
        page.search.setText(T(many[0].title))
        page.search.settle()
        rulers.wait()
        assert 1 <= len(page.tiles) < 100 and rulers.faults(window) == []


def test_the_words_of_a_tool_follow_the_language(window):
    set_language("en")
    english = open_tool(window, "loadlag", "bad").verdict.text
    window.speak("fr")
    rulers.wait()
    assert window.pages[tool_page("loadlag")][0].verdict.text not in ("", english)
