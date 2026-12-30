"""The new window itself, drawn into memory by its real toolkit: every page in every size a person can choose,
the keyboard, a change of size or language in the middle of work, a session from START to the end.
"""
import json
import re
import subprocess
import sys
import threading
import time

import pytest
import window_rig as rig
from fakes import ROOT
from fuzzing import finds, inputs
from hypothesis import given
from hypothesis import strategies as st

rig.needs_qt()

import window_rulers as rulers  # noqa: E402
from PySide6.QtCore import QEvent, QRect, QSize, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QKeySequence  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QLabel,
    QMenu,
    QPushButton,
    QToolButton,
    QWidget,
)
from shiboken6 import isValid  # noqa: E402
from window_rulers import alive  # noqa: E402

from beantester import desktop, globalkeys, hotkeys  # noqa: E402
from beantester.gui.global_shortcuts import ENABLED  # noqa: E402
from beantester.gui.links import DONATE, GITHUB  # noqa: E402
from beantester.i18n import T, current_language, language_codes, translate  # noqa: E402
from beantester.presets import PRESETS  # noqa: E402
from beantester.window import start  # noqa: E402
from beantester.window.core import assistants, counters, keys, prefs, programs, questions  # noqa: E402
from beantester.window.core.notify import Notifier  # noqa: E402
from beantester.window.core.pages import FOOTER, HIDDEN, PLACES  # noqa: E402
from beantester.window.core.state import CLOCK_WINDOW  # noqa: E402
from beantester.window.core.prefs import KNOWN  # noqa: E402
from beantester.window.look.theme import theme  # noqa: E402
from beantester.window.pages import fields  # noqa: E402
from beantester.window.pages import settings as settings_page  # noqa: E402
from beantester.window.pages import simulation as simulation_page  # noqa: E402
from beantester.window.pages.fields import LinkBlock  # noqa: E402
from beantester.window.pages.simulation import SimulationPage  # noqa: E402
from beantester.window.shell.screens import SETTLE_MS  # noqa: E402
from beantester.window.shell.window import Window  # noqa: E402
from beantester.window.widgets.ask import AskFirst, AskName, Explain, Offer  # noqa: E402
from beantester.window.widgets.base import ElidedLabel, text_width  # noqa: E402
from beantester.window.widgets.buttons import Button, Switch  # noqa: E402
from beantester.window.widgets.chords import sequences  # noqa: E402
from beantester.window.widgets.floating import inside, room_at  # noqa: E402
from beantester.window.widgets.inputs import Choice, Input  # noqa: E402
from beantester.window.widgets.pick import PickNames  # noqa: E402
from beantester.window.widgets.popup import Menu, Modal  # noqa: E402
from beantester.window.widgets.reading import Reading  # noqa: E402
from beantester.window.widgets.tiles import ThemeTile  # noqa: E402

OPEN = [page.id for page in (*PLACES, *FOOTER)]
EVERY = [*OPEN, *(page.id for page in HIDDEN)]
SMALLEST, DESIGNED = (800, 480), (1360, 860)
LEFT, MAIN, FRAME = "Small, on the left", "Full HD", 2     # window_screen.json, and the frame of a window there


def open_page(window, page):
    window.program.go(page)
    rulers.wait()
    return window.pages[page][0]


def every_view(window, pages=EVERY):
    """(name, what is on the screen) for every page and every tab of it."""
    for page in pages:
        view = open_page(window, page)
        if hasattr(view, "tabs"):
            for at, tab in enumerate(view.tabs.items):
                view.tabs.pick(at)
                rulers.wait()
                yield f"{page}, {tab.text()}", window
        else:
            yield page, window


def faults_of(window, pages=OPEN):
    return {name: found for name, shown in every_view(window, pages) if (found := rulers.faults(shown))}


# -- nothing is cut, wherever a person looks --------------------------------------------------------------- #
@pytest.mark.parametrize("size", [DESIGNED, SMALLEST])
def test_every_page_fits(tmp_path, size):
    with rig.shown(tmp_path, size) as window:
        # the catalogue puts the longest words side by side, so it is for a window of the designed size
        assert faults_of(window, EVERY if size == DESIGNED else OPEN) == {}


@pytest.mark.parametrize("interface, text", [(80, 90), (150, 100), (100, 150)])
def test_every_page_fits_at_other_sizes(tmp_path, interface, text):
    with rig.shown(tmp_path) as window:
        window.program.prefs.put("interface_size", interface)
        window.program.prefs.put("text_size", text)
        rulers.wait()
        window.resize(theme.size("window_min_width"), theme.size("window_min_height"))
        assert (theme.interface, theme.text) == (interface / 100, text / 100)
        assert faults_of(window) == {}


def test_every_page_fits_in_every_language_with_a_session_to_tell_about(tmp_path):
    """The least window with the most to say. English is short: three buttons of a page and the names of the
    session's facts had no room in eleven other languages."""
    with rig.shown(tmp_path, SMALLEST) as window:
        program = window.program
        program.choose_network("presets.cafe")
        program.session.start()
        open_page(window, "connections")
        rig.until(lambda: program.session.running and program.connections.rows
                  and counters.limit_explains(program.samples.stats), lambda: alive(window))
        wrong = {("en", name): found for name, found in faults_of(window).items()}
        program.session.stop()              # its facts stay, and the languages take a third of the time
        rig.until(lambda: not program.session.running, lambda: alive(window))
        for code in language_codes():
            window.speak(code)
            rulers.wait()
            wrong |= {(code, name): found for name, found in faults_of(window).items()}
        assert wrong == {}


def test_buttons_with_no_room_beside_each_other_go_on_in_the_next_line(tmp_path):
    """Found on Linux, where French with the font of that system is wider than here."""
    with rig.shown(tmp_path, SMALLEST) as window:
        open_page(window, "live")
        frame = window.pages["live"][1]

        def places(words):
            for button in frame.actions:
                button.setText(words)
            window.resize(window.width() + 1, window.height())
            rulers.wait()
            assert rulers.faults(window) == []
            return len({button.x() for button in frame.actions}), len({button.y() for button in frame.actions})
        many = len(frame.actions)
        assert places("Short") == (many, 1)
        assert places("Words of a language that says it at length, longer than half of this window")[1] == many
        page = window.pages["live"][0]
        page.tabs.pick(2)
        page.parts[2].report.setText("What a language that says things at length calls a report")
        window.resize(window.width() + 1, window.height())
        rulers.wait(100)
        assert rulers.faults(window) == [], "three buttons over the details made the page wider than the window"


# -- the keyboard ------------------------------------------------------------------------------------------ #
def test_the_keyboard_reaches_everything_and_is_never_caught(tmp_path):
    with rig.shown(tmp_path) as window:
        window.activateWindow()
        wrong, reached = {}, 0
        for name, _shown in every_view(window):
            seen, found = rulers.walk(window)
            reached += len(seen)
            if found:
                wrong[name] = found
        assert wrong == {}
        assert reached > 200


def test_search_is_one_key_away_on_every_page_that_has_one(tmp_path):
    with rig.shown(tmp_path) as window:
        window.activateWindow()
        asked = 0
        for name, _shown in every_view(window):
            view = window.pages[window.program.page][0]
            if hasattr(view, "search"):
                window.setFocus()
                QTest.keyClick(window, Qt.Key.Key_F, Qt.KeyboardModifier.ControlModifier)
                rulers.wait()
                assert view.search.hasFocus(), name
                asked += 1
        assert asked >= 2


# -- another size or language in the middle of work -------------------------------------------------------- #
def work(window):
    """A session runs, a table is searched, sorted another way, arranged and frozen, a wrong value stands in a
    field."""
    program = window.program
    program.choose_network("presets.cafe")
    program.session.start()
    program.form.put("latency", "abc")
    view = open_page(window, "simulation")
    view.tabs.pick(1)
    view = open_page(window, "connections")
    rig.until(lambda: len(program.connections.rows) > 3, lambda: alive(window))
    table = view.table
    table.view.horizontalHeader().sectionClicked.emit(table.keys.index("remote_ip"))
    table.view.setColumnHidden(3, True)
    table.view.horizontalHeader().moveSection(1, 4)
    listed = program.connections
    port = str(listed.rows[0]["remote_port"])
    view.search.setText(port)
    rig.until(lambda: listed.query == port and 0 < listed.matched < listed.total, lambda: alive(window))
    view.hold.click()
    rulers.wait(50)                     # what the worker was still deciding
    window.toggle_log()
    window.tick()


def seen(window):
    """What a person would notice, read from the window itself."""
    program = window.program
    out = {"page": program.page, "session": program.session.state, "log": window.log_open}
    view = open_page(window, "simulation")
    out["tab"], out["typed"], out["faults"] = view.tabs.at, program.form.typed.get("latency"), set(program.form.faults)
    view = open_page(window, "connections")
    table = view.table
    head = table.view.horizontalHeader()
    out["searched"], out["held"] = view.search.text(), program.connections.frozen
    out["sorted"] = table.sort_key, table.descending
    out["hidden"] = [table.view.isColumnHidden(at) for at in range(head.count())]
    out["order"] = [head.logicalIndex(at) for at in range(head.count())]
    out["rows"] = [table.model.said(at) for at in range(len(table.model.rows))]
    program.go(out["page"])
    rulers.wait()
    return out


def lost(window, change):
    before = seen(window)
    change()
    rulers.wait()
    now = seen(window)
    return [key for key in before if before[key] != now[key]]


def scale(window, interface, text=100):
    window.program.prefs.put("interface_size", interface)
    window.program.prefs.put("text_size", text)


def test_nothing_is_lost_when_the_size_changes_in_the_middle_of_work(tmp_path, monkeypatch):
    with rig.shown(tmp_path) as window:
        work(window)
        before = seen(window)
        assert before["session"] == "running" and before["rows"] and before["held"] and any(before["hidden"])
        assert "latency" in before["faults"] and before["log"]
        for interface, text in ((125, 100), (100, 150), (80, 90), (100, 100)):
            assert lost(window, lambda size=(interface, text): scale(window, *size)) == []
        monkeypatch.setattr(SimulationPage, "keep", lambda self: None)
        assert "tab" in lost(window, lambda: scale(window, 110)), "a forgotten tab would look right"


def test_another_language_at_once_and_in_the_middle_of_work(tmp_path):
    with rig.shown(tmp_path) as window:
        work(window)
        assert "Connections" in {b.text() for b in window.rail.findChildren(QPushButton)} | {
            b.accessibleName() for b in window.rail.findChildren(QPushButton)}
        changed = set(lost(window, lambda: window.speak("pl")))
        assert changed <= {"rows"}, "only the words may be others"
        names = {b.accessibleName() or b.text() for b in window.rail.findChildren(QPushButton)}
        assert "Connections" not in names and window.program.ui.get("language") == "pl"


def listeners(program):
    return sum(len(one._views) + len(one._stays) for one in (
        program.form.changed, program.networks.changed, program.session.changed, program.prefs.changed,
        program.scenario.changed, program.samples.taken, program.connections.changed, program.host.changed))


def grown(window, times, change=scale, one=110, two=100):
    """What there is more of after ``times`` changes there and back."""
    def count():
        rulers.wait(1)
        return len(QApplication.allWidgets()), listeners(window.program)
    change(window, two)
    before = count()
    for at in range(times):
        change(window, two if at % 2 else one)
        rulers.wait()
    now = count()
    return [what for what, was, more in zip(("widgets", "listeners"), before, now, strict=True)
            if more > (was if what == "listeners" else was * 1.02 + 2)]


def test_a_change_of_the_size_leaves_nothing_behind(tmp_path, monkeypatch):
    with rig.shown(tmp_path) as window:
        for page in EVERY:
            open_page(window, page)
            assert grown(window, 2) == [], page
        open_page(window, "simulation")
        assert grown(window, 2, lambda window, unit: window.program.prefs.put("rate_unit", unit), "mbit", "kb") == []
        monkeypatch.setattr(Notifier, "forget_views", lambda self: None)
        assert "listeners" in grown(window, 2), "views that are never forgotten would look right"


def test_the_layout_as_at_first(tmp_path):
    with rig.shown(tmp_path) as window:
        work(window)
        view = open_page(window, "connections")
        assert any(view.table.view.isColumnHidden(at) for at in range(5))
        window.program.desk.answer = False
        window.program.forget_layout()
        rulers.wait()
        assert any(window.pages["connections"][0].table.view.isColumnHidden(at) for at in range(5)), "asked, and told no"
        window.program.desk.answer = True
        window.program.forget_layout()
        rulers.wait()
        table = open_page(window, "connections").table
        head = table.view.horizontalHeader()
        assert [head.logicalIndex(at) for at in range(head.count())] == list(range(head.count()))
        shown = [column.key for at, column in enumerate(table.table.columns) if not table.view.isColumnHidden(at)]
        assert shown == [column.key for column in table.table.columns if column.shown]
        assert window.program.session.running, "the session is not a part of the layout"


# -- a session, as a person meets it ----------------------------------------------------------------------- #
def button(window, words):
    return next(b for b in window.findChildren(QPushButton) if b.isVisible() and b.text().startswith(words))


def shown_words(window):
    return {one.text() for one in window.findChildren(QLabel) if one.isVisible()}


def test_from_start_to_the_end_by_mouse(tmp_path):
    with rig.shown(tmp_path) as window:
        program = window.program
        window.tick()
        assert not window.timer.isActive(), "an idle window does not wake the processor"
        QTest.mouseClick(button(window, "Start"), Qt.MouseButton.LeftButton)
        rig.until(lambda: program.session.running, rulers.wait)
        assert window.timer.isActive() and "running" in window.windowTitle().lower()
        open_page(window, "live")
        rig.until(lambda: len(program.samples.history) > 1, lambda: alive(window))
        QTest.mouseClick(button(window, "Stop"), Qt.MouseButton.LeftButton)
        rig.until(lambda: program.session.state == "stopped", rulers.wait)
        window.tick()
        assert not window.timer.isActive() and program.desk.faults == []


def test_the_warning_leads_to_the_choice_of_a_program(tmp_path):
    with rig.shown(tmp_path) as window:
        program = window.program
        program.form.load_network("presets.lte")
        aside = window.pages["simulation"][0].aside
        assert aside.reach.isVisible() and not aside.note.isVisible()
        program.session.start()
        rig.until(lambda: "reach" in window.notices.shown, lambda: alive(window))
        assert not aside.reach.isVisible(), "the same warning twice on one page"
        assert T("buttons.apply") in aside.note.text() and aside.note.isVisible()
        for page in ("live", "simulation"):             # from another page, and from its own
            open_page(window, page)
            window.pages["simulation"][0].tabs.pick(0)
            QTest.mouseClick(window.notices.shown["reach"][1].go, Qt.MouseButton.LeftButton)
            assert program.page == "simulation" and window.pages["simulation"][0].tabs.at == questions.tab_of(
                "target_process")
        program.form.put("loss", "7")
        assert not aside.note.isVisible(), "the bar at the top says it now"


def test_live_before_a_session_and_in_one(tmp_path):
    with rig.shown(tmp_path) as window:
        program = window.program
        open_page(window, "live")
        live = window.pages["live"][0]
        overview = live.parts[0]

        def figures():
            lines = [value.text for group in overview.groups for _name, value in group.lines.values()]
            return lines + [stat.value.text for stat in overview.stats.values()]

        assert len(figures()) > 20 and set(figures()) == {"-"}, "a zero before a session would be a claim"
        assert not live.reset.isEnabled() and not live.mark.isEnabled()
        program.session.start()
        rig.until(lambda: program.samples.history, lambda: alive(window))
        assert "-" not in figures()
        broken = []
        program.session.engine.reset_now = broken.append
        QTest.mouseClick(live.reset, Qt.MouseButton.LeftButton)
        assert len(broken) == 1


def test_the_title_over_the_settings_is_whole_in_every_language(tmp_path):
    """It says whose values these are, beside a button. The font of another computer may be wider than ours."""
    with rig.shown(tmp_path) as window:
        window.program.form.put_all({"loss": 5, "latency": 40})
        rulers.wait()
        aside, cut = window.pages["simulation"][0].aside, []
        assert aside.clear.isVisible()
        for code in language_codes():
            aside.clear.dress(text=translate("win.sum.clear", code))
            for title in ("before", "pending", "next", "running"):
                aside.card.title.setText(translate(f"win.sum.{title}", code))
                rulers.wait()
                cut += [f"{code} {line}" for line in rulers.cut_words(aside.card)]
        assert cut == []


@pytest.mark.parametrize("language", ["en", "de"])
def test_the_speed_limit_of_every_network_is_readable_beside_the_form(tmp_path, language):
    """Whatever the letters are. A name can be shortened, its tooltip says it whole. The half of a number cannot."""
    with rig.shown(tmp_path, language=language) as window:
        aside = window.pages["simulation"][0].aside

        def cut():
            alive(window)
            lines = [line for part in aside.parts for line in part.lines if line.isVisible()]
            assert all(line.toolTip() for line in lines if line._rooms()[0] < text_width(line.said[0]))
            return [line.said[1] for line in lines if line._rooms()[1] < text_width(line.said[1], bold=True)]

        window.program.form.put("target", ", ".join(f"program{at}.exe" for at in range(40)))
        assert len(cut()) == 1, "forty programs cannot fit, so the check sees what is cut"
        window.program.form.put("target", "")
        faults = []
        for name in PRESETS:
            window.program.form.load_network(name)
            faults += cut()
        assert faults == []


def test_closing_asks_while_a_session_runs(tmp_path):
    with rig.shown(tmp_path) as window:
        program = window.program
        program.session.start()
        rig.until(lambda: program.session.running, lambda: alive(window))
        program.desk.answer = False
        assert not window.close() and window.isVisible() and program.session.running
        assert len(program.desk.asked) == 1
        program.desk.answer = True
        assert window.close() and not program.session.engine.is_running()


def test_a_fault_in_a_page_is_said_once_and_the_session_goes_on(tmp_path):
    with rig.shown(tmp_path) as window:
        program = window.program
        program.session.start()
        rig.until(lambda: program.session.running, lambda: alive(window))
        for _ in range(3):
            program.fault(RuntimeError("a planted fault"))
        rulers.wait()
        assert len(program.desk.faults) == 1 and program.session.running


# -- the settings, the fields and what they say ------------------------------------------------------------ #
LEFT_OUT = {"show_control_search"}      # it folded a search of the old window; the new one always has it


def test_every_preference_can_be_changed_somewhere():
    asked = {key for _title, names in settings_page.CARDS for key in names} | {*keys.HERE, *keys.EVERYWHERE}
    asked |= {hotkeys.profile_pref_key(slot) for slot in hotkeys.PROFILE_SLOTS} | {ENABLED, *assistants.LEVELS}
    from beantester.window.pages import settings_assistants, settings_keys
    words = "".join(open(module.__file__, encoding="utf-8").read() for module in (settings_assistants, settings_keys))
    missing = [key for key in KNOWN if key not in asked | LEFT_OUT and f'"{key}"' not in words]
    assert missing == []
    assert LEFT_OUT <= set(KNOWN), "an exception for a preference that is gone"


def test_a_fault_is_told_and_ctrl_c_closes_the_window(tmp_path, monkeypatch):
    """The program from its start to its end, as a person runs it: nothing else here calls ``start.main``."""
    rig.app()
    monkeypatch.setattr(sys, "excepthook", sys.excepthook)          # ``main`` puts its own there
    made, faults, order = [], [], []

    def windows(*given):
        made.append(Window(*given))
        made[0].program.desk = desk = rig.asked_desk(made[0])
        desk.faults = faults
        QTimer.singleShot(0, breaks)
        QTimer.singleShot(30_000, made[0], rig.app().quit)      # a test that broke must not wait for ever
        return made[0]

    def breaks():               # it is told a turn of the loop later, not from inside what broke
        QTimer.singleShot(0, lambda: told(time.monotonic() + 10))
        raise ValueError("a planted fault")

    def told(at_last):
        if not faults and time.monotonic() < at_last:
            QTimer.singleShot(10, lambda: told(at_last))
            return
        order.append(("told", len(faults), made[0].isVisible()))
        # called and not raised: Python ends a process that saw a real one as interrupted
        sys.excepthook(KeyboardInterrupt, KeyboardInterrupt(), None)
    monkeypatch.setattr(start, "Window", windows)
    with rig.running(tmp_path) as program:
        assert start.main(program) == 0
        order.append(("closed", len(faults), made[0].isVisible()))
        assert (rig.app().desktopFileName(), rig.app().applicationName()) == (desktop.ENTRY_ID, desktop.WINDOW_CLASS)
        assert any("a planted fault" in line[-1] for line in program.log.lines)
    rig.bury(made[0])
    assert order == [("told", 1, True), ("closed", 1, False)]


ONLY_SHOWS = "prefs.mcp_client"         # another recipe is shown, nothing is set


def pressed_in_vain(window, monkeypatch):
    """Every switch, theme and list of the settings gets a click. The ones after which no preference, field or
    language is another."""
    monkeypatch.setattr(globalkeys, "backend", lambda *_a, **_k: None)      # not on this computer's keyboard
    monkeypatch.setattr(sys, "excepthook", lambda *_: None)                 # a slot that raises did nothing, too
    program, vain = window.program, []

    def now():
        return repr((sorted(program.ui.data.items()), program.form.values, current_language()))
    view = open_page(window, "settings")
    for tab in range(len(view.tabs.items)):
        window.pages["settings"][0].tabs.pick(tab)
        rulers.wait()
        there = [(kind, one.accessibleName()) for kind in (Switch, ThemeTile, Choice)
                 for one in window.pages["settings"][0].findChildren(kind) if one.isVisible() and one.isEnabled()]
        for kind, name in there:
            one = next((w for w in window.pages["settings"][0].findChildren(kind)
                        if w.accessibleName() == name and w.isVisible() and w.isEnabled()), None)
            if one is None or kind is ThemeTile and one.isChecked():
                continue                    # another language renamed it, or it is the chosen one
            before, shows = now(), name == T(ONLY_SHOWS)
            if kind is Choice:
                free = [at for at in range(one.count()) if at != one.currentIndex() and one.model().item(at).isEnabled()]
                one.setCurrentIndex(free[0])
            else:
                QTest.mouseClick(one, Qt.MouseButton.LeftButton)
            rulers.wait(20)
            if now() == before and not shows:
                vain.append(name)
    return vain


def test_a_click_changes_every_setting(tmp_path, monkeypatch):
    with rig.shown(tmp_path / "well") as window:
        assert pressed_in_vain(window, monkeypatch) == []
    monkeypatch.setattr(prefs.Prefs, "put", lambda self, key, value: None)
    with rig.shown(tmp_path / "ill") as window:
        assert len(pressed_in_vain(window, monkeypatch)) > 8, "clicks that change nothing would look right"


def test_a_closed_window_or_menu_is_gone(tmp_path, monkeypatch):
    def left(window):
        return len(window.findChildren(Modal)) + len(window.findChildren(QMenu))
    monkeypatch.setattr(Menu, "exec", lambda menu, _where: None, raising=False)
    with rig.shown(tmp_path) as window:
        view = open_page(window, "connections")
        before = left(window)
        for opens in (lambda: view.table.column_menu(0, window).open_at(window),
                      lambda: AskFirst(window, "A", "b", "c").answer(), lambda: AskName(window, "A", "b", "", lambda _: ("", "", "Save")).answer(),
                      lambda: Explain(window, "A", "b").exec(), lambda: PickNames(window, "A", "b", lambda: ["x"], "c").picked()):
            QTimer.singleShot(0, lambda: [one.reject() for one in window.findChildren(Modal)])
            opens()
            rulers.wait(5)
            assert left(window) == before
        kept = AskFirst(window, "A", "b", "c")
        assert left(window) == before + 1, "a window that stays would look right"
        kept.deleteLater()


def test_an_offer_can_be_left_with_one_key_and_taken_with_one_press(tmp_path):
    """Escape and Enter close it. A press that leads to nothing leaves it open and says why."""
    with rig.shown(tmp_path, SMALLEST) as window:
        went, answers = [], ["", "Copy this address: https://example.invalid/a-long-way/to/somewhere", ""]

        def go():
            went.append(1)
            return answers.pop()
        for key in (Qt.Key.Key_Escape, Qt.Key.Key_Return):
            left = Offer(window, "A title", "Some words. " * 30, ("Go", "Where it leads", go))
            QTimer.singleShot(0, left, lambda one=left, press=key: QTest.keyClick(one, press))
            assert left.exec() == 0 and went == []
        taken = Offer(window, "A title", "Some words. " * 30, ("Go", "Where it leads", go))
        QTimer.singleShot(0, taken, taken.take.click)
        assert taken.exec() == 1 and went == [1]
        again = Offer(window, "A title", "Some words. " * 30, ("Go", "Where it leads", go))
        again.fit()
        again.show()
        low = again.height()
        again.take.click()
        rulers.wait()
        assert again.isVisible() and again.trouble.isVisible() and again.height() > low
        assert rulers.faults(again) == [], "the words that came later have no room"
        again.reject()
        again.deleteLater()


def test_the_window_is_free_only_with_nothing_over_it(tmp_path):
    with rig.shown(tmp_path) as window:
        window.activateWindow()
        rulers.wait()
        assert window.program.desk.free()
        over = Offer(window, "A title", "Words", ("Go", "Where", lambda: ""))
        over.open()
        rulers.wait()
        assert not window.program.desk.free()
        over.reject()
        over.deleteLater()
        window.activateWindow()
        rulers.wait()
        assert window.program.desk.free()


def test_the_left_panel_folds_to_its_icons_and_stays_so(tmp_path):
    """More room for the page. Nothing loses its name: a tooltip and a screen reader still say it."""
    with rig.shown(tmp_path) as window:
        window.activateWindow()
        wide, room = window.rail.width(), window.stack.width()
        names = [item.accessibleName() or item.text() for item in window.rail.items.values()]
        assert names[0] == T("win.page.simulation")
        QTest.keySequence(window, QKeySequence("Ctrl+B"))
        rulers.wait()
        assert window.rail.width() < wide and window.stack.width() == room + wide - window.rail.width()
        assert [item.accessibleName() or item.text() for item in window.rail.items.values()] == names
        assert all(name in item.toolTip() for name, item in zip(names, window.rail.items.values(), strict=True))
        assert T("win.rail.unfold") in window.rail.folder.toolTip() and rulers.faults(window) == []
        scale(window, 150)                          # built again
        rulers.wait()
        assert window.rail.items["simulation"].folded and rulers.faults(window) == []
        _seen, wrong = rulers.walk(window)
        assert wrong == []
        window.rail.folder.click()
        assert not window.rail.items["simulation"].folded and T("win.rail.fold") in window.rail.folder.toolTip()
        window.rail.folder.click()
    with rig.shown(tmp_path) as again:              # the next start
        assert again.rail.items["simulation"].folded and again.rail.width() < wide


@pytest.mark.parametrize("held, folded", [(True, True), (False, False), ("yes", False), (1, False), (None, False)])
def test_an_odd_value_for_the_panel_opens_it(tmp_path, held, folded):
    with open(tmp_path / rig.UI_FILE, "w", encoding="utf-8") as file:
        json.dump({"folded_rail": held}, file)
    with rig.shown(tmp_path) as window:
        assert window.rail.items["simulation"].folded is folded


def test_the_heart_in_the_panel_tells_the_program(tmp_path, monkeypatch):
    """Whoever opened the support page by themselves is not asked later."""
    followed = []
    with rig.shown(tmp_path) as window:
        monkeypatch.setattr(window.program, "follow", lambda page: followed.append(page) or "")
        for item in window.rail.links:
            item.click()
        assert followed == [DONATE, GITHUB]


def test_what_takes_time_is_read_beside_the_window(tmp_path):
    held, beside = threading.Event(), []

    def slow():
        beside.append(threading.current_thread() is not threading.main_thread())
        held.wait(120)
        return "found"

    def broken():
        raise OSError("no list here")
    with rig.shown(tmp_path) as window:
        page = Explain(window, "A", read=slow)          # it is open while the answer is still held back
        words = page.findChild(Reading)
        rig.until(lambda: beside, rulers.wait)
        assert beside == [True] and "found" not in words.toPlainText()
        gone = Explain(window, "A", read=slow)          # closed before the answer: nobody is told
        gone.deleteLater()
        rulers.wait()
        held.set()
        rig.until(lambda: words.toPlainText() == "found", rulers.wait)
        failed = Explain(window, "A", read=broken).findChild(Reading)
        rig.until(lambda: failed.toPlainText() == "no list here", rulers.wait)


def test_what_a_page_may_offer_is_not_a_name_of_qt():
    """The window asks a page whether it has these. "find" was one of them, and every widget of Qt has a find."""
    offers = ("tick", "keep", "bring", "to_search", "head_actions", "title_marks", "tabs", "scrolls", "search")
    assert [name for name in offers if hasattr(QWidget, name)] == []
    assert hasattr(QWidget, "find"), "nothing would be found"


def test_a_wrong_value_is_said_at_the_field_and_blocks_the_start(tmp_path):
    with rig.shown(tmp_path) as window:
        program = window.program
        open_page(window, "simulation")
        program.form.put("latency", "abc")
        rulers.wait()
        said = program.form.faults["latency"]
        assert said in shown_words(window)
        assert not button(window, "Start").isEnabled()
        assert any(said in text for text in {one.text() for one in window.bar.findChildren(ElidedLabel)})
        program.session.start()             # by a shortcut
        rulers.wait()
        assert program.session.state == "stopped" and said in program.session.fault


def test_a_speed_limit_is_the_same_in_every_unit(tmp_path):
    """The fields are in KB/s. In another unit the same limits stand beside them, and they are the same."""
    from beantester.gui.rates import UNIT_FACTOR
    with rig.shown(tmp_path) as window:
        program = window.program
        view, link = open_page(window, "simulation"), [at for at, tab in enumerate(questions.TABS) if "link" in tab.sections]
        view.tabs.pick(link[0])
        program.form.put_all({"down": 256.0, "up": 96.0})
        assert len(UNIT_FACTOR) > 2
        for unit, factor in UNIT_FACTOR.items():
            program.prefs.put("rate_unit", unit)
            rulers.wait()
            assert {program.form.settings()[key] for key in ("down", "up")} == {256, 96}
            words, about = next(block.speeds for block in window.findChildren(LinkBlock)
                                if block.speeds and block.isVisible())
            told = [float(n) for n in re.findall("[0-9]+[.]?[0-9]*", words.text().replace(about, "").replace(",", ""))]
            if factor == 1:
                assert told == []
            else:
                assert [abs(n - limit * factor) < 0.006 for n, limit in zip(told, (256, 96), strict=False)] == [
                    True, True], (unit, words.text())


def field_of(window, key):
    """The field of one setting of the link, with the keyboard in it."""
    view = open_page(window, "simulation")
    view.tabs.pick(next(at for at, tab in enumerate(questions.TABS) if "link" in tab.sections))
    field = next(one.widget for block in window.findChildren(LinkBlock) for one in block.bound
                 if getattr(one, "key", "") == key)
    window.activateWindow()
    field.setFocus()
    field.selectAll()
    rulers.wait()
    assert field.hasFocus()
    return field


def test_a_field_never_shows_another_value_than_the_one_a_start_would_use(tmp_path):
    """A click on a button leaves the keyboard in the field, so the field went on showing what was typed."""
    with rig.shown(tmp_path) as window:
        form = window.program.form
        for typed in ("500", "abc"):
            field = field_of(window, "latency")
            QTest.keyClicks(field, typed)
            assert field.text() == typed and form.raw()["latency"] in (500.0, "abc")
            form.clear()
            assert field.hasFocus() and field.text() == "0" and field.property("fault") != "true"
        form.clear()
        field = field_of(window, "latency")
        QTest.keyClicks(field, "1.")
        form.changed.emit({"latency"})
        assert field.text() == "1.", "the dot went away under the hands of the person"
        QTest.keyClicks(field, "5")
        assert form.values["latency"] == 1.5


def looked_for(window, view, words):
    """Typed letter by letter. How many times the page looked for something."""
    times = []
    view.search.asked.connect(times.append)
    window.activateWindow()
    view.search.setFocus()
    QTest.keyClicks(view.search, words)
    rig.until(lambda: times, rulers.wait)
    view.search.asked.disconnect(times.append)
    return len(times)


def test_a_search_for_a_setting_waits_for_the_end_of_a_word(tmp_path):
    """One common letter finds nearly every card, and to build them takes a sixth of a second."""
    with rig.shown(tmp_path) as window:
        view = open_page(window, "simulation")
        assert looked_for(window, view, "lat") == 1
        assert view.built[simulation_page.FOUND] and view.tabs.at == -1
        window.program.prefs.put("rate_unit", "mbit")
        assert view.search.text() == "lat" and view.tabs.at == -1, "another unit ended the search"
        QTest.keyClick(view.search, Qt.Key.Key_Escape)
        assert view.tabs.at == 0 and view.stack.currentIndex() == 0
        assert view.built[simulation_page.FOUND] is None, "cards nobody sees are still kept up to date"
        QTest.keyClicks(view.search, "los")
        view.tabs.pick(1)
        rulers.wait(400)
        assert view.tabs.at == 1 and view.search.text() == "", "the search came back over the chosen tab"
        cross = view.search.findChild(QToolButton)
        rig.until(lambda: not cross.isVisible(), rulers.wait)       # a cross in an empty field takes nothing back
        view.search.put("los")
        rig.until(cross.isVisible, rulers.wait)
        rulers.wait(400)
        assert view.tabs.at == 1, "the program wrote it, nobody looked for it"


def test_only_a_walk_through_the_pages_goes_on_while_the_keys_are_held(tmp_path):
    with rig.shown(tmp_path) as window:
        program, held = window.program, set()
        for action in hotkeys.WINDOW_ACTIONS:
            for keys_of in sequences(program.prefs[hotkeys.pref_key(action.id)]):
                one = next(one for one in window.keymap.own if one.key() == keys_of)
                held |= {action.id} if one.autoRepeat() else set()
        assert held == {"next_tab", "prev_tab"}
        assert not any(one.autoRepeat() for one in window.keymap.fixed.values())


def test_the_small_clock_speaks_the_language_of_the_window(tmp_path):
    with rig.shown(tmp_path) as window:
        program = window.program
        program.prefs.put(CLOCK_WINDOW, True)
        program.session.start()
        rig.until(lambda: window.small is not None, lambda: alive(window))
        first, high = window.small, window.small.height()
        window.speak("pl")
        assert window.small is not first and window.small.isVisible()
        assert window.small.stop.text() == T("win.bar.stop") != "Stop"
        scale(window, 150)
        rulers.wait()
        assert window.small.height() > high * 1.3
        program.session.stop()
        rig.until(lambda: program.session.state == "stopped", lambda: alive(window))
        assert window.small is None


def test_a_place_in_the_settings_is_kept_and_the_open_tab_is_kept_up_to_date(tmp_path, monkeypatch):
    with rig.shown(tmp_path, size=SMALLEST) as window:
        view = open_page(window, "settings")
        bar = view.parts[0].verticalScrollBar()
        assert bar.maximum() > 100
        bar.setValue(bar.maximum())
        view.tabs.pick(1)
        window.speak("pl")
        rulers.wait(400)
        view = window.pages["settings"][0]
        assert view.tabs.at == 1
        view.tabs.pick(0)
        rulers.wait(400)
        bar = view.parts[0].verticalScrollBar()
        assert bar.value() > bar.maximum() * 0.9, "the first tab begins at its top again"
        view.tabs.pick(2)
        monkeypatch.setattr(assistants, "reach", lambda _program: "the channel broke")
        open_page(window, "live")
        open_page(window, "settings")
        assert "the channel broke" in shown_words(window)


def test_a_place_in_a_tab_nobody_opened_again_is_kept_too(tmp_path):
    """The size changed twice, and between the two a person looked only at the first tab."""
    with rig.shown(tmp_path, size=(1360, 600)) as window:
        page = open_page(window, "simulation")
        page.tabs.pick(1)
        rulers.wait(300)
        bar = page.stack.widget(1).verticalScrollBar()
        assert bar.maximum() > 0, "nothing to scroll, so nothing to lose"
        bar.setValue(bar.maximum())
        page.tabs.pick(0)
        for size in (110, 100):
            scale(window, size)
            rulers.wait(300)
        page = window.pages["simulation"][0]
        assert page.shown == 0
        page.tabs.pick(1)
        rulers.wait(300)
        bar = page.stack.widget(1).verticalScrollBar()
        assert bar.value() > 0.8 * bar.maximum()


def test_a_table_nobody_opened_again_keeps_what_it_had(tmp_path):
    with rig.shown(tmp_path) as window:
        page = open_page(window, "live")
        page.tabs.pick(1)
        page.tabs.pick(0)
        page.bring((0, {1: "of the events"}))
        assert page.keep()[1][1] == "of the events", "what the part shows now, nobody chose"


@pytest.mark.parametrize("language", ["pl", "de"])
def test_the_keyboard_stays_where_it_was_in_another_language(tmp_path, language):
    """There the control has another name."""
    with rig.shown(tmp_path) as window:
        open_page(window, "live")
        page = open_page(window, "settings")
        switch = page.findChildren(Switch)[2]
        switch.setFocus()
        assert window.focusWidget() is switch
        window.speak(language)
        rulers.wait(50)
        page = window.pages["settings"][0]
        assert window.focusWidget() is page.findChildren(Switch)[2]


def test_the_keyboard_on_the_bar_of_the_session_stays_there(tmp_path):
    with rig.shown(tmp_path) as window:
        window.bar.main.setFocus()
        window.speak("pl")
        rulers.wait(50)
        assert window.focusWidget() is window.bar.main


def test_a_screen_of_another_density_gets_icons_of_its_own(tmp_path, monkeypatch):
    """The window goes from a screen of 100% to a 4K one of 200%, where a small picture made larger is blurred.
    A screen in memory does not tell about a move, so the test says what the system would."""
    def blurred():
        return [button.text() for button in window.findChildren(Button) if button.isVisible() and button._icon
                and button.icon().pixmap(QSize(500, 500), 1.0).height() < 2 * button.iconSize().height()]
    with rig.shown(tmp_path) as window:
        assert blurred(), "the ruler sees nothing"
        monkeypatch.setattr(Button, "devicePixelRatioF", lambda button: 2.0 if button.window() is window else 1.0)
        QApplication.sendEvent(window.windowHandle(), QEvent(QEvent.Type.DevicePixelRatioChange))
        rulers.wait()
        assert blurred() == [], "moved to the other screen"
        open_page(window, "connections")
        assert blurred() == [], "a page made on the other screen"


def left_at(x, y, w, h, **more):
    return json.dumps({"main_window": {"x": x, "y": y, "w": w, "h": h, **more}}).encode()


@pytest.mark.parametrize("saved, opened, screen", [
    (left_at(-1200, 300, 900, 500), (-1200, 300, 900, 500), LEFT),
    (left_at(-400, 300, 900, 500), (0, 300, 900, 500), MAIN),               # its middle decides, and it is whole
    (left_at(-1270, 160, 1900, 1000), (-1280, 240, 1280, 680), LEFT),       # larger than the small screen
    (left_at(200, -10, 900, 500), (200, 40, 900, 500), MAIN),               # the title would be above the edge
    (left_at(5000, 300, 900, 500), None, MAIN),                             # that screen is gone
    (left_at(-1200, -900, 900, 500), None, MAIN),
])
def test_a_window_opens_on_the_screen_it_was_left_on_and_whole(tmp_path, saved, opened, screen):
    with rig.shown(tmp_path, size=None, ui=saved) as window:
        assert window.screen().name() == screen
        box, room = window.geometry(), window.screen().availableGeometry()
        assert room.adjusted(0, 40, FRAME, FRAME).contains(box)
        if opened:
            assert all(0 <= now - then <= FRAME for now, then in zip(box.getRect(), opened, strict=True))
        else:
            assert abs(box.center().x() - room.center().x()) <= 1


def test_a_window_left_maximized_on_the_second_screen_is_maximized_there(tmp_path):
    with rig.shown(tmp_path, size=None, ui=left_at(-1200, 300, 900, 500, max=True)) as window:
        assert window.isMaximized() and window.screen().name() == LEFT


def test_the_least_size_is_that_of_the_screen_the_window_is_moved_to(tmp_path):
    with rig.shown(tmp_path) as window:
        window.program.prefs.put("interface_size", 175)
        rulers.wait()
        assert window.minimumHeight() > 720, "the test needs a window that is too high for the small screen"
        window.move(-1200, 250)
        rulers.wait()
        assert window.screen().name() == LEFT and window.minimumHeight() == 720 - 40, "the small one"
        window.move(100, 100)
        rulers.wait()
        assert window.minimumHeight() > 720


def test_what_stood_on_a_screen_that_is_gone_comes_back(tmp_path, monkeypatch):
    """A screen in memory cannot be unplugged, so the windows are put where one was."""
    with rig.shown(tmp_path) as window:
        window.program.prefs.put(CLOCK_WINDOW, True)
        window.program.session.start()
        rig.until(lambda: window.small is not None, lambda: alive(window))
        app = QApplication.instance()
        for part in (window, window.small):
            part.move(-900, 400)
        rulers.wait()
        app.screenRemoved.emit(app.primaryScreen())
        rulers.wait(SETTLE_MS + 200)
        assert max(window.x(), window.small.x()) < -800, "they are still on a screen, so they stay"
        for part in (window, window.small):
            part.move(9000, 4000)
        rulers.wait()
        assert room_at(window.geometry().center()) is None
        for signal in (app.screenRemoved, app.primaryScreenChanged):
            signal.emit(app.primaryScreen())
        rulers.wait(SETTLE_MS + 200)
        for part in (window, window.small):
            room = room_at(part.geometry().center())
            assert room.adjusted(0, 0, FRAME, FRAME).contains(part.geometry()), type(part).__name__


BOXES = st.builds(QRect, *[st.integers(-5000, 5000)] * 2, *[st.integers(1, 5000)] * 2)


def moved_well(put, box, room):
    out = put(box, room)
    assert room.contains(out)
    assert (out.width(), out.height()) == (min(box.width(), room.width()), min(box.height(), room.height()))
    assert out.left() in (box.left(), room.left()) or out.right() == room.right()
    assert out.top() in (box.top(), room.top()) or out.bottom() == room.bottom()
    assert not room.contains(box) or out == box


@inputs(300)
@given(box=BOXES, room=BOXES)
def test_a_box_is_moved_no_further_than_it_takes(box, room):
    moved_well(inside, box, room)


def test_a_box_that_is_cut_instead_of_moved_is_found():
    finds(lambda box, room: moved_well(lambda one, other: one.intersected(other), box, room), box=BOXES, room=BOXES)


def test_a_limit_with_a_fraction_shows_what_is_kept(tmp_path):
    with rig.shown(tmp_path) as window:
        page = open_page(window, "settings")
        field = next(one for one in page.findChildren(Input) if one.text() == f"{window.program.prefs['log_lines']:g}")
        field.setFocus()
        field.selectAll()
        field.insert("700.9")
        assert window.program.prefs["log_lines"] == 700
        QTest.keyClick(field, Qt.Key.Key_Return)
        assert field.text() == "700"


def test_a_list_that_stands_still_is_let_go_when_other_connections_are_wanted(tmp_path):
    with rig.shown(tmp_path) as window:
        page = open_page(window, "connections")
        page.hold.click()
        assert window.program.connections.frozen and page.hold.isChecked()
        window.program.prefs.put("scope_view_to_target", True)
        rig.until(lambda: not page.hold.isChecked(), lambda: (window.program.settle(), rulers.wait()))
        assert not window.program.connections.frozen


def test_a_search_in_the_events_is_not_lost_with_the_window(tmp_path):
    """Typed a moment before the size changed: the search waits for the end of a word."""
    with rig.shown(tmp_path) as window:
        page = open_page(window, "live")
        page.tabs.pick(1)
        field = page.parts[1].search
        field.setFocus()
        field.insert("bug")
        assert window.program.events.query == ""
        scale(window, 110)
        rulers.wait()
        assert window.program.events.query == "bug"
        assert window.pages["live"][0].parts[1].search.text() == "bug"


def test_an_own_network_is_replaced_only_when_a_person_says_so(tmp_path, monkeypatch):
    asked, answer = [], [False]
    monkeypatch.setattr(AskFirst, "answer", lambda _window: asked.append(1) or answer[0])
    with rig.shown(tmp_path) as window:
        program = window.program
        program.form.put("latency", "70")
        program.networks.save("Mine", program.form.settings())
        first = dict(program.networks.get("Mine"))
        program.form.put("latency", "90")
        own = simulation_page.NetworksCard(program).own
        own._replace("Mine")
        assert asked == [1] and program.networks.get("Mine") == first
        answer[0] = True
        own._replace("Mine")
        assert 90.0 in program.networks.get("Mine").values() and 90.0 not in first.values()


def test_saving_a_network_says_what_it_leaves_out(tmp_path, monkeypatch):
    """The window has names of its own for some settings."""
    said = []
    monkeypatch.setattr(AskName, "__init__", lambda _self, *args: said.append(args[-1]))
    monkeypatch.setattr(AskName, "answer", lambda _self: "")
    with rig.shown(tmp_path) as window:
        window.program.form.put_all({"target": "example.exe", "filter": "udp"})
        simulation_page.NetworksCard(window.program).own.save()
        for key in ("target", "filter"):
            assert questions.item_name(key) in said[0], said


def test_a_program_is_ticked_once_and_enter_adds_it(tmp_path):
    with rig.shown(tmp_path) as window:
        pick = PickNames(window, "A", "b", lambda: ["a.exe", "b.exe"], "c")
        pick.show()
        rig.until(lambda: pick.names.all, rulers.wait)
        pick.view.activated.emit(pick.names.index(0))       # what one click is too on some desktops
        assert pick.names.chosen == set()
        spot = pick.view.visualRect(pick.names.index(0)).center()
        QTest.mouseClick(pick.view.viewport(), Qt.MouseButton.LeftButton, pos=spot)
        assert pick.names.chosen == {"a.exe"}
        pick.activateWindow()
        pick.view.setFocus()
        pick.view.setCurrentIndex(pick.names.index(1))
        rulers.wait()
        QTest.keyClick(pick.view, Qt.Key.Key_Space)
        assert pick.names.chosen == {"a.exe", "b.exe"} and pick.isVisible()
        QTest.keyClick(pick.view, Qt.Key.Key_Return)
        assert not pick.isVisible() and pick.result() == 1, "Enter closed the list as Cancel does"
        rig.bury(pick)


def test_the_list_of_programs_opens_with_what_the_field_names(tmp_path, monkeypatch):
    monkeypatch.setattr(programs, "running", lambda: ["a.exe", "b.exe", "z.exe"])
    with rig.shown(tmp_path) as window:
        form = window.program.form
        form.put("target", "Z.exe,!steam.exe")
        button = fields.PickPrograms(window.program, "target")
        seen = []

        def person(pick):
            rig.until(lambda: pick.names.all, rulers.wait)
            seen.append((list(pick.names.shown), set(pick.names.chosen), pick.use.isEnabled()))
            pick.names.flip(pick.names.index(0))
            pick.names.flip(pick.names.index(1))
            pick._count()
            assert pick.use.isEnabled()
            return True
        monkeypatch.setattr(PickNames, "exec", person)
        button._pick()
        assert seen == [(["z.exe", "a.exe", "b.exe"], {"z.exe"}, False)], "the chosen one first, nothing to use yet"
        assert form.raw()["target"] == "!steam.exe,a.exe"
        monkeypatch.setattr(PickNames, "exec", lambda _pick: False)
        button._pick()
        assert form.raw()["target"] == "!steam.exe,a.exe", "Cancel changed the field"
        rig.bury(button.widget)


def test_a_menu_whose_page_is_gone_ends_quietly(tmp_path, monkeypatch):
    with rig.shown(tmp_path) as window:
        page = QWidget(window)
        menu = Menu(page)
        monkeypatch.setattr(Menu, "exec", lambda _menu, _where: rig.bury(page), raising=False)
        menu.open_at(window)
        assert not isValid(menu)


# -- what a start costs: the command line is there too, for 0.8 MB (measured 2026-12-28) ------------------- #
def test_the_window_starts_without_the_old_toolkit_and_what_it_does_not_use():
    code = ("import os, sys, tempfile; sys.path[:0] = ['tests', '.']; import window_rig as rig;"
            "folder = tempfile.mkdtemp(); made = rig.shown(folder); window = made.__enter__();"
            "bad = [m for m in ('tkinter', 'PySide6.QtNetwork', 'PySide6.QtQml', 'PySide6.QtOpenGL')"
            " if m in sys.modules];"
            "made.__exit__(None, None, None); print('LOADED', bad)")
    out = subprocess.run([sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True, timeout=120)
    assert "LOADED []" in out.stdout, out.stdout[-500:] + out.stderr[-1500:]
