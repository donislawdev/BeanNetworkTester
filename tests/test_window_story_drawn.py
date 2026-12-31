"""The way of a bug through the drawn window: marked from any page, told in the details, copied for a tracker. And the
warnings about a program that does not keep up, with their two ways out."""
import pytest
import window_rig as rig

rig.needs_qt()

import window_rulers as rulers  # noqa: E402
from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from beantester import capture_backend  # noqa: E402
from beantester.i18n import T  # noqa: E402
from beantester.window.core import report  # noqa: E402
from beantester.window.core.events import note_of  # noqa: E402
from beantester.window.core.pages import PLACES  # noqa: E402
from beantester.window.core.warnings import LESS_WORK  # noqa: E402
from beantester.window.pages.live import MOST_BUGS  # noqa: E402
from beantester.window.shell.desk import WindowDesk  # noqa: E402
from beantester.window.shell.frame import PageFrame  # noqa: E402
from beantester.window.widgets.ask import Tell  # noqa: E402
from beantester.window.widgets.base import px  # noqa: E402
from beantester.window.widgets.boxes import Card, Grid  # noqa: E402
from beantester.window.widgets.buttons import Button, Sign  # noqa: E402

LEFT, WEAK, SLOW = Qt.MouseButton.LeftButton, "presets.weak_wifi", "presets.3g"


def press(widget, twice=False):
    assert widget.isVisible() and widget.isEnabled(), "a person cannot press it"
    (QTest.mouseDClick if twice else QTest.mouseClick)(widget, LEFT)
    rulers.wait()


def play(window, network=WEAK):
    window.program.choose_network(network)
    window.program.session.start()
    rig.until(lambda: window.program.session.running, rulers.wait)
    rulers.wait()


def end(window):
    window.program.session.stop()
    window.program.session.wait()
    rulers.wait()


@pytest.fixture
def answers(monkeypatch):
    """What a person writes into each question about a bug, one after another; None = they close it."""
    words, asked = [], []

    def note(_desk, title, _text, now, _longest):
        asked.append((title, now))
        return words.pop(0) if words else None
    monkeypatch.setattr("beantester.window.shell.desk.WindowDesk.note", note)
    return words, asked


def live(window, tab):
    window.program.go("live")
    page = window.pages["live"][0]
    page.tabs.pick(tab)
    rulers.wait()
    return page.parts[tab]


def place(widget, window):
    return widget.mapTo(window, QPoint()), widget.size()


# -- the button at the top ------------------------------------------------------------------------------------ #
def test_a_bug_is_marked_from_any_page_and_the_button_never_moves(tmp_path, answers):
    with rig.shown(tmp_path) as window:
        program, bar = window.program, window.bar
        assert not bar.mark.isVisible(), "there is nothing to mark without a session"
        play(window)
        stood = place(bar.mark, window), place(bar.main, window)
        for at, page in enumerate(PLACES, 1):
            program.go_to_place(page.id)
            program.form.put("loss", str(10 + at))           # a change that waits brings two more buttons
            rulers.wait()
            assert bar.apply.isVisible() and bar.back.isVisible()
            assert (place(bar.mark, window), place(bar.main, window)) == stood, page.id
            press(bar.mark)
            assert len(program.story.bugs()) == at
        end(window)
        assert not bar.mark.isVisible() and rulers.faults(window) == []


def test_a_slip_beside_the_mark_does_not_end_the_session(tmp_path):
    with rig.shown(tmp_path) as window:
        play(window)
        bar = window.bar
        window.program.form.put("loss", "3")
        rulers.wait()
        room = bar.main.x() - bar.mark.geometry().right() - 1
        assert room >= px("space_m") + px("space_s") > bar.mark.x() - bar.apply.geometry().right() - 1


def test_the_keys_of_the_mark_work_on_every_page_and_are_told(tmp_path, answers):
    with rig.shown(tmp_path) as window:
        window.activateWindow()
        program = window.program
        QTest.keyClick(window, Qt.Key.Key_M, Qt.KeyboardModifier.ControlModifier)
        rulers.wait()
        assert program.story.bugs() == [], "no session, no bug"
        play(window)
        for at, page in enumerate(("simulation", "live", "settings"), 1):
            program.go(page)
            rulers.wait()
            QTest.keyClick(window, Qt.Key.Key_M, Qt.KeyboardModifier.ControlModifier)
            rulers.wait()
            assert len(program.story.bugs()) == at, page
        assert "Ctrl+M" in window.bar.mark.toolTip()


# -- the details ------------------------------------------------------------------------------------------------ #
def test_the_details_begin_with_the_network_and_its_bugs(tmp_path, answers):
    words, asked = answers
    with rig.shown(tmp_path) as window:
        program, details = window.program, live(window, 2)
        assert details.findChild(Grid).shown == [details.network, details.bugs, *details.cards]
        assert details.bugs.nothing.isVisible() and T("win.bug.mark") in details.bugs.nothing.text()
        play(window)
        rulers.alive(window)
        said = {key: value.text for key, value in details.network.values.items()}
        assert said["network"] == "Weak WiFi" and said["latency"] == "80 ms" and "changes" not in said
        words[:] = ["the photo did not load"]
        press(window.bar.mark)
        rulers.alive(window)
        assert [value.text for value in details.bugs.values.values()] == ["the photo did not load"]
        assert not details.bugs.nothing.isVisible() and rulers.faults(window) == []
        words[:] = ["the photo did not load, twice"]
        pens = [one for one in details.bugs.findChildren(Sign) if one.accessibleName().startswith(T("win.note.write"))]
        press(pens[0])
        assert len(pens) == 1 and asked[-1][0].startswith("Bug 1. ") and asked[-1][1] == "the photo did not load"
        assert [value.text for value in details.bugs.values.values()] == ["the photo did not load, twice"], "at once"
        lines = details.network.under, details.bugs.under
        rulers.alive(window)
        assert (details.network.under, details.bugs.under) == lines, "drawn anew with every tick, under the pointer"
        program.choose_network(SLOW)
        program.session.apply()
        rulers.alive(window)
        said = {key: value.text for key, value in details.network.values.items()}
        assert said["network"] == "3G network" and said["latency"] == "90 ms" and said["changes"] == "1"
        assert [value.text for value in details.bugs.values.values()] == ["the photo did not load, twice · Weak WiFi"], \
            "the network beside it is not the one of the bug any more"
        details.network.signs["latency"].click()
        assert QApplication.clipboard().text() == "90 ms"
        assert rulers.faults(window) == []


def test_a_session_full_of_bugs_does_not_fill_the_page(tmp_path):
    with rig.shown(tmp_path) as window:
        play(window)
        story, events = window.program.story, [
            (at / 10, "2026-12-30 12:00:00", "BUG", f"seen {at}") for at in range(MOST_BUGS + 5)]
        story.bugs = lambda: events
        for event in events:
            story.mark(event)
        details = live(window, 2)
        said = [value.text for value in details.bugs.values.values()]
        assert said == [f"seen {at}" for at in range(5, MOST_BUGS + 5)], "the last ones"
        assert T("win.bug.more", n=5) == details.bugs.nothing.text() and details.bugs.nothing.isVisible()
        assert rulers.faults(window) == []


def test_what_breaks_connections_stands_apart_from_what_copies(tmp_path):
    with rig.shown(tmp_path) as window:
        live(window, 0)
        page = window.pages["live"][0]
        ends = [one.mapTo(window, one.rect().topRight()).x() for one in (page.reset, page.report)]
        begins = [one.mapTo(window, QPoint()).x() for one in (page.report, page.export)]
        harm, usual = (begin - end - 1 for end, begin in zip(ends, begins, strict=True))
        assert usual == px("space_s") and harm == px("space_s") + px("space_l")


def test_the_text_for_a_report_is_one_press_away_during_a_session_and_after_it(tmp_path, answers):
    with rig.shown(tmp_path) as window:
        live(window, 0)
        page = window.pages["live"][0]
        assert not page.report.isEnabled()
        play(window)
        press(window.bar.mark)
        for running in (True, False):
            if not running:
                end(window)
            QApplication.clipboard().clear()
            press(page.report)
            text = QApplication.clipboard().text()
            assert text == report.for_bug(window.program) and "Weak WiFi" in text and "Bug 1" in text


# -- a note without looking for its row ------------------------------------------------------------------------ #
def test_a_note_is_for_the_chosen_bug_or_for_the_last_one(tmp_path, answers):
    words, asked = answers
    with rig.shown(tmp_path) as window:
        program, events = window.program, live(window, 1)
        assert not events.note.isEnabled(), "there is no bug"
        play(window)
        for _ in range(2):
            QTest.qWait(20)
            press(window.bar.mark)
        end(window)
        assert not events.table.chosen_rows() and events.note.isEnabled()
        assert events.note.text() == "Write a note · Bug 2", "which one it is for"
        words[:] = ["the last one"]
        press(events.note)
        assert asked[-1][0].startswith("Bug 2. ")
        rows = {event[2]: at for at, event in reversed(list(enumerate(events.table.model.rows)))}     # the first of a kind
        view = events.table.view

        def twice(row):
            at = view.visualRect(events.table.model.index(row, 3)).center()
            QTest.mouseClick(view.viewport(), LEFT, pos=at)
            QTest.mouseDClick(view.viewport(), LEFT, pos=at)
            rulers.wait()
        before = len(asked)
        twice(rows["START"])
        assert len(asked) == before and not events.note.isEnabled(), "a start takes no note"
        words[:] = ["the first one"]
        assert events.note.text() == "Write a note"
        twice(rows["BUG"])
        assert events.note.text() == "Write a note · Bug 1"
        assert asked[-1][0].startswith("Bug 1. ")
        assert [note_of(event) for event in program.story.bugs()] == ["the first one", "the last one"]


def test_a_note_written_after_the_end_is_in_the_list_at_once(tmp_path, answers, monkeypatch):
    """The session can run out while a person types, and nothing ticks after it."""
    words, asked = answers
    with rig.shown(tmp_path) as window:
        program, events = window.program, live(window, 1)
        play(window)
        plain = WindowDesk.note

        def slowly(desk, *asks):
            end(window)
            window.timer.stop()
            return plain(desk, *asks)
        words[:] = ["the first words", "better words"]
        with monkeypatch.context() as patch:
            patch.setattr(WindowDesk, "note", slowly)
            press(window.bar.mark)
        at = next(at for at, event in enumerate(events.table.model.rows) if event[2] == "BUG")
        assert "the first words" in events.table.model.said(at)[3][0]
        press(events.note)
        assert asked[-1][1] == "the first words" and note_of(program.story.bugs()[0]) == "better words"
        assert "better words" in events.table.model.said(at)[3][0] and not program.desk.window.findChildren(Tell)


def test_a_question_opens_when_the_click_that_asked_for_it_is_over(tmp_path, answers):
    """While it is open the session can end, and the button that was pressed goes with it."""
    _words, asked = answers
    with rig.shown(tmp_path) as window:
        window.program.prefs.put("countdown_window", True)
        details = live(window, 2)
        play(window)
        rig.until(lambda: window.small is not None, lambda: rulers.alive(window))
        window.program.session.mark()
        rulers.alive(window)
        pen = next(one for one in details.bugs.findChildren(Sign) if one.accessibleName().startswith(T("win.note.write")))
        for button in (pen, window.small.write):
            before = len(asked)
            button.click()
            assert len(asked) == before, "asked inside the click"
            rulers.wait()
            assert len(asked) == before + 1


def test_the_small_window_asks_for_the_words_when_a_person_has_time(tmp_path, answers):
    words, asked = answers
    with rig.shown(tmp_path) as window:
        program = window.program
        program.prefs.put("countdown_window", True)
        play(window)
        rig.until(lambda: window.small is not None, lambda: rulers.alive(window))
        small = window.small
        assert not small.write.isEnabled(), "there is no bug yet"
        stood = small.mark.geometry(), small.stop.geometry()
        press(small.mark)
        assert asked == [], "it must not take the keyboard from a game"
        assert small.write.isEnabled() and (small.mark.geometry(), small.stop.geometry()) == stood
        words[:] = ["written at once"]
        press(small.write)
        assert asked[0][0].startswith("Bug 1. ") and note_of(program.story.bugs()[0]) == "written at once"
        program.prefs.put("countdown_window", False)
        rulers.wait()
        assert window.small is None


# -- after a session ------------------------------------------------------------------------------------------------ #
def test_after_stop_the_bar_says_that_it_is_over_and_the_network_is_normal(tmp_path):
    with rig.shown(tmp_path) as window:
        bar = window.bar
        assert bar.state.text == T("win.bar.stopped")
        play(window)
        end(window)
        assert bar.state.text == window.program.session.ended_after() != ""
        assert bar.what.text().startswith(T("win.bar.normal")) and "Weak WiFi" in bar.what.text(), "and what a start does"
        assert bar.main.text() == T("win.bar.start") and rulers.faults(window) == []


@pytest.mark.parametrize("language", ["en", "de", "fr", "ru"])
def test_the_words_of_a_page_are_no_strip_beside_its_buttons(tmp_path, language):
    """Three buttons with long names stood beside the words of Live, and those took six lines of three words."""
    with rig.shown(tmp_path, (800, 560), language) as window:
        window.program.go("live")
        rulers.wait()
        frame = next(one for one in window.findChildren(PageFrame) if one.isVisible())
        for wide in range(800, 1361, 40):
            window.resize(wide, 560)
            rulers.wait()
            assert frame.about.isVisible(), "the window is high enough for it"
            lines = frame.about.height() / frame.about.fontMetrics().lineSpacing()
            assert lines < 3.5, f"{wide}: {lines:.1f} lines"
            assert rulers.faults(window) == [], wide


# -- the program does not keep up ---------------------------------------------------------------------------------- #
@pytest.mark.parametrize("stats", [{"drop_overflow": 3}, {"driver_wait_peak_ms": 5000.0}])
def test_both_ways_to_give_the_program_less_to_do_are_one_press_away(tmp_path, monkeypatch, stats):
    with rig.shown(tmp_path) as window:
        program = window.program
        monkeypatch.setattr(capture_backend.current(), "counts_overload", False)      # as on Windows
        monkeypatch.setattr(program.samples, "stats", stats)
        program.warnings.look()
        rulers.wait()
        _said, banner = window.notices.shown["engine" if "drop_overflow" in stats else "driver"]
        ways = [one for one in banner.findChildren(Button) if one.text()]
        assert [one.text() for one in ways] == [T(words) for words, _page, _card in LESS_WORK]
        assert rulers.faults(window) == []
        press(ways[1])
        settings = window.pages["settings"][0]
        line = settings.parts[0].lines["narrow_filter"]
        assert program.page == "settings" and settings.tabs.at == 0
        assert line.control.hasFocus() and not line.visibleRegion().isEmpty()
        inside = line.mapTo(settings.parts[0].viewport(), QPoint())
        assert 0 <= inside.y() and inside.y() + line.height() <= settings.parts[0].viewport().height(), "it is not whole"
        press(ways[0])
        assert program.page == "simulation"
        shown = [one for one in window.pages["simulation"][0].findChildren(Card)
                 if one.isVisible() and getattr(one, "title", None) is not None
                 and one.title.text() == T("win.card.traffic")]
        assert len(shown) == 1, "the card the button names"


def test_the_way_to_a_setting_also_works_when_the_page_was_left_elsewhere(tmp_path):
    with rig.shown(tmp_path, (800, 480)) as window:
        program = window.program
        program.go("settings")
        window.pages["settings"][0].tabs.pick(1)
        program.go("live")
        program.go("settings", "narrow_filter")
        rulers.wait()
        settings = window.pages["settings"][0]
        assert settings.tabs.at == 0 and not settings.parts[0].lines["narrow_filter"].visibleRegion().isEmpty()
