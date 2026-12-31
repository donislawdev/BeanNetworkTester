"""What floats over the new window and what a person takes away from it, drawn into memory: the sign that copies one
value, the word "Copied" at the pointer, the tips, the panel with the columns of a table, the menu of an export.
"""
from types import SimpleNamespace

import pytest
import window_rig as rig

rig.needs_qt()

import window_rulers as rulers  # noqa: E402
from PySide6.QtCore import QEvent, QPoint, QPointF, QRect, QSize, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QCursor, QEnterEvent, QHelpEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from beantester.i18n import T  # noqa: E402
from beantester.window.core import counters, export  # noqa: E402
from beantester.window.widgets import floating  # noqa: E402
from beantester.window.widgets.ask import Explain  # noqa: E402
from beantester.window.look.theme import theme  # noqa: E402
from beantester.window.widgets.base import text_width, tip_html  # noqa: E402
from beantester.window.widgets.buttons import Button, CheckBox  # noqa: E402
from beantester.window.widgets.columns_panel import ColumnsPanel  # noqa: E402
from beantester.window.widgets.copying import Facts  # noqa: E402
from beantester.window.widgets.figures import CounterLine, Stat  # noqa: E402
from beantester.window.widgets.floating import Balloon, say_here, tips  # noqa: E402

LEFT = Qt.MouseButton.LeftButton


@pytest.fixture
def window(tmp_path):
    with rig.shown(tmp_path) as made:
        yield made
    tips.hide()


def running(window):
    program = window.program
    program.session.start()
    rig.until(lambda: program.samples.history and program.samples.stats.get("seen"), rulers.wait)
    return program


def live(window, tab):
    window.program.go("live")
    window.pages["live"][0].tabs.pick(tab)
    rulers.wait(50)
    return window.pages["live"][0]


def balloons():
    return [one for one in QApplication.topLevelWidgets() if isinstance(one, Balloon) and one.isVisible()]


def point_at(widget, on=True):
    at = QPointF(5, 5)
    QApplication.sendEvent(widget, QEnterEvent(at, at, at) if on else QEvent(QEvent.Type.Leave))


# -- one value -------------------------------------------------------------------------------------------------------- #
def cards_of(window):
    live(window, 2)
    return [card for card in window.findChildren(Facts) if card.isVisible()]


def test_each_detail_of_the_session_can_be_copied_alone(window):
    program = running(window)
    network, _bugs, *cards = cards_of(window)
    story = {name: words for name, _title, words, _tip in program.story.simulated()}
    assert {name: value.text for name, value in network.values.items()} == story and len(story) >= 2
    assert all(sign.isVisible() for sign in network.signs.values())
    assert len(cards) == len(counters.FACTS)
    said = {name: words for name, _title, words, _tip in counters.all_facts(program)}
    for card, (_title, names) in zip(cards, counters.FACTS, strict=True):
        assert set(card.signs) == set(names) <= set(card.values)
        for name, sign in card.signs.items():
            words = card.values[name].text
            assert sign.isVisible() == (words not in ("", "-")), name
            if name in ("host", "seed", "start"):
                QTest.mouseClick(sign, LEFT)
                assert QApplication.clipboard().text() == words == said[name]
    assert rulers.faults(window) == []


def test_the_big_numbers_and_the_counters_offer_a_copy_to_who_points_at_them(window):
    running(window)
    live(window, 0)
    stat = next(one for one in window.findChildren(Stat) if one.isVisible() and one.value.text not in ("", "-"))
    where = stat.value.geometry()
    assert not stat.sign.isVisible(), "a sign at each of twenty numbers would be all a person sees"
    point_at(stat)
    assert stat.sign.isVisible() and stat.rect().contains(stat.sign.geometry()) and stat.value.geometry() == where
    QTest.mouseClick(stat.sign, LEFT)
    assert QApplication.clipboard().text() == stat.value.text
    point_at(stat, on=False)
    assert not stat.sign.isVisible()
    line = next(one for one in window.findChildren(CounterLine) if one.isVisible())
    line.value.put("1,234,567")
    point_at(line)
    line.sign.take()
    assert QApplication.clipboard().text() == "1234567", "a spreadsheet takes it for a number"
    assert not line.sign.geometry().intersects(QRect(line.width() - 60, 0, 60, line.height())), "it covers no digit"


# -- "Copied" ---------------------------------------------------------------------------------------------------------- #
def test_the_word_that_it_is_copied_appears_and_goes_by_itself(window, monkeypatch):
    monkeypatch.setattr(floating, "SAID_MS", 60)
    window.program.copy("x", "A value")
    (balloon,) = balloons()
    assert T("win.copied") in balloon.text.toPlainText() and balloon.icon == "check"
    assert window.frameGeometry().contains(balloon.geometry().center())
    assert balloon.windowFlags() & Qt.WindowType.WindowTransparentForInput, "a press goes to what is under it"
    rulers.wait(250)
    assert balloons() == []


def test_one_word_at_a_time(window):
    for _press in range(3):
        window.program.copy("x", "A value")
    assert len(balloons()) == 1, "three on top of each other have the shadow of three"


def test_where_nothing_can_be_seen_through_the_card_is_a_plain_box(window, monkeypatch):
    """X11 without a compositor. What should be clear around round corners would come out black."""
    soft = Balloon(window, tip_html("Copied"))
    monkeypatch.setattr(theme, "blends", False)
    plain = Balloon(window, tip_html("Copied"))
    assert not plain.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    assert soft.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground) and plain.width() < soft.width()
    picture = plain.grab().toImage()
    corners = {picture.pixelColor(x, y).name() for x in (0, picture.width() - 1) for y in (0, picture.height() - 1)}
    assert corners == {theme.color("tip_line").name()}
    panel = ColumnsPanel(table_of(window))
    assert not panel.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    for made in (soft, plain, panel):
        rig.bury(made)


def test_what_went_wrong_does_not_look_like_a_success(window, monkeypatch):
    monkeypatch.setattr(window.program.desk, "copy", lambda _text: False)
    window.program.copy("x", "A value")
    (balloon,) = balloons()
    assert balloon.icon == "alert" and T("win.log.not_copied")[:12] in balloon.text.toPlainText()


@pytest.mark.parametrize("corner", ["topLeft", "topRight", "bottomLeft", "bottomRight"])
def test_a_card_at_the_edge_of_the_screen_stays_on_it(window, corner):
    room = window.screen().availableGeometry()
    spot = getattr(room, corner)()
    for above in (True, False):
        for size in ((40, 20), (500, 300)):
            made = QRect(floating.beside(QSize(*size), QRect(spot, spot), above), QSize(*size))
            assert room.contains(made)


# -- the tips ------------------------------------------------------------------------------------------------------------ #
def ask_tip(widget, at=None):
    at = at or widget.rect().center()
    QApplication.sendEvent(widget, QHelpEvent(QEvent.Type.ToolTip, at, widget.mapToGlobal(at)))


def test_a_tip_is_a_card_of_ours_and_goes_when_the_pointer_does(window):
    button = window.bar.main
    button.setToolTip(tip_html("What it does.", "Its name"))
    tips.watch(button)
    ask_tip(button)
    (balloon,) = balloons()
    assert "What it does." in balloon.text.toPlainText() and tips.balloon is balloon
    ask_tip(button)
    assert balloons() == [balloon], "asked again over the same thing it does not blink"
    point_at(button, on=False)
    assert balloons() == [] and tips.balloon is None
    button.setToolTip("")
    ask_tip(button)
    assert balloons() == []


@pytest.mark.parametrize("words, title", [("One line", ""), ("One line", "Its name"), ("Many words of a tip " * 30, "Its name"),
                                          ("x" * 400, ""), ("", "Only a name"), ("first\nsecond\nthird", "")])
def test_a_tip_is_as_wide_as_the_eye_can_follow_and_as_high_as_its_words(window, words, title):
    balloon = Balloon(window, tip_html(words, title))
    assert balloon.width() <= theme.size("tip_width") + 2 * balloon.shadow() + 2 * theme.size("space_m")
    longest = max(text_width(line, role="font_tip") for line in (words or title).split("\n"))
    lines = max(1, longest / theme.size("tip_width"), words.count("\n") + 1)
    assert balloon.text.size().height() >= lines * theme.font("font_tip").pixelSize()
    if longest < theme.size("tip_width"):
        assert balloon.text.size().width() < longest + 60, "a short one has a short card"
    rig.bury(balloon)


def test_the_words_stand_in_the_middle_of_their_card(window):
    """Measured on the picture. Letters without ends above or below the line, so the ink is lower by a part of it."""
    balloon = Balloon(window, tip_html("HHHH"))
    balloon.seen.at = 1.0
    picture, ratio = balloon.grab().toImage(), balloon.devicePixelRatioF()
    ink, middle = theme.color("tip_text").lightness(), balloon.height() * ratio / 2
    rows = [y for y in range(picture.height()) if any(
        abs(picture.pixelColor(x, y).lightness() - ink) < 40 for x in range(picture.width()))]
    assert rows and abs((rows[0] + rows[-1]) / 2 - middle) <= 1.5 * ratio
    rig.bury(balloon)


def test_a_tip_does_not_outlive_the_page_it_is_about(window):
    button = Button("A")
    button.setParent(window)
    button.setToolTip("Words")
    tips.watch(button)
    button.show()
    ask_tip(button)
    assert len(balloons()) == 1
    rig.bury(button)
    rulers.wait(3 * floating.LOOK_MS)
    assert balloons() == []


def test_the_heading_of_a_column_has_its_own_tip(window):
    window.program.go("connections")
    rulers.wait(50)
    head = window.pages["connections"][0].table.view.horizontalHeader()
    said = set()
    for column in range(3):
        at = QPoint(head.sectionViewportPosition(column) + 8, head.height() // 2)
        ask_tip(head.viewport(), at)
        said |= {one.text.toPlainText() for one in balloons()}
    assert len(said) >= 2


# -- the columns of a table ----------------------------------------------------------------------------------------------- #
def table_of(window):
    window.program.go("connections")
    rulers.wait(50)
    return window.pages["connections"][0].table


def test_the_panel_of_the_columns_stays_open_while_one_is_ticked_after_another(window):
    table = table_of(window)
    panel = ColumnsPanel(table)
    panel.open_at(window.mapToGlobal(QPoint(300, 200)))
    rulers.wait(50)
    hidden = set(table.layout_now().hidden)
    for key in ("pid", "net"):
        QTest.mouseClick(panel.boxes[key], LEFT)
    assert panel.isVisible() and set(table.layout_now().hidden) == hidden ^ {"pid", "net"}
    assert all(isinstance(one, CheckBox) for one in panel.boxes.values()), "drawn like every other tick, and as sharp"
    room = window.screen().availableGeometry()
    assert room.contains(panel.geometry()) and rulers.faults(panel) == []
    for key, box in panel.boxes.items():
        if key not in table.layout_now().hidden and box.isEnabled():
            QTest.mouseClick(box, LEFT)
    shown = [key for key in panel.boxes if key not in table.layout_now().hidden]
    assert len(shown) == 1 and not panel.boxes[shown[0]].isEnabled(), "a table without columns shows nothing"
    table.as_at_first()
    panel.refresh()
    assert set(table.layout_now().hidden) == set(table.off)
    panel.close()


def test_a_right_click_on_a_heading_is_a_short_menu_about_that_column(window):
    table = table_of(window)
    menu = table.column_menu(1, QPoint(300, 200))
    words = [action.text() for action in menu.actions() if not action.isSeparator()]
    assert T("menu.choose_columns") in words and any(table.title_of(table.keys[1]) in one for one in words)
    assert len(words) <= 7, "the list of every column has a panel of its own"
    key = table.keys[1]
    menu.actions()[0].trigger()
    assert key in table.layout_now().hidden
    outside = table.column_menu(-1, QPoint(300, 200))
    assert T("menu.choose_columns") == outside.actions()[0].text()
    rig.bury(menu)
    rig.bury(outside)


# -- the menu of the export, the list of the last session ------------------------------------------------------------------ #
def test_the_export_asks_what_to_save_and_greys_out_what_is_not_there(window):
    button = live(window, 0).export
    lines = button.lines()
    assert [words for words, _work in filter(None, lines)][:3] == [T(f"win.export.{kind}") for kind in export.KINDS]
    assert dict(filter(None, lines))[T("win.export.speed")] is None, "there has been no session"
    running(window)
    lines = dict(filter(None, live(window, 1).export.lines()))
    assert lines[T("win.export.speed")] is not None, "the same choice on every tab"
    menu = button.menu_now()
    assert [action.isEnabled() for action in menu.actions() if not action.isSeparator()].count(True) >= 3
    rig.bury(menu)


def test_who_looks_at_the_last_session_is_told_that_the_next_one_empties_the_table(window):
    window.program.go("connections")
    page = window.pages["connections"][0]
    rulers.wait(50)
    assert not page.note.isVisible(), "there is nothing to lose"
    program = running(window)
    rig.until(lambda: page.listed.total, rulers.wait)
    assert not page.note.isVisible(), "the session goes on"
    program.session.stop()
    rig.until(lambda: program.session.state == "stopped", rulers.wait)
    rulers.wait(50)
    assert page.note.isVisible() and rulers.faults(window) == []


# -- the ring of the keyboard ------------------------------------------------------------------------------------------------ #
def test_the_ring_is_for_the_keyboard_only(window):
    window.activateWindow()
    rulers.wait()
    button = window.bar.main
    button.setFocus(Qt.FocusReason.MouseFocusReason)
    assert button.hasFocus() and not button.ring
    window.setFocus()
    button.setFocus(Qt.FocusReason.TabFocusReason)
    assert button.ring and button.property("ring") in (True, "true")
    window.setFocus()
    button.setFocus(Qt.FocusReason.PopupFocusReason)
    assert not button.ring, "back from a menu that a click opened"


def test_after_the_help_was_opened_by_a_click_the_question_mark_has_no_ring(window):
    window.activateWindow()
    rulers.wait()
    page = window.program.page
    mark = window.pages[page][1].whole[0][1]
    waits = QTimer(window, interval=5)

    def close_it():
        opened = window.findChild(Explain)
        if opened is not None and opened.isVisible():
            waits.stop()
            QTest.keyClick(opened, Qt.Key.Key_Escape)
    waits.timeout.connect(close_it)
    waits.start()
    QTest.mouseClick(mark, LEFT)
    rulers.wait(50)
    assert not mark.ring


def test_words_are_said_in_the_window_when_the_pointer_is_elsewhere(window, monkeypatch):
    monkeypatch.setattr(QCursor, "pos", staticmethod(lambda: QPoint(-5000, -5000)))
    made = say_here(window, tip_html("Copied"))
    assert window.frameGeometry().contains(made.geometry().center())
    rig.bury(made)


def test_the_panel_of_the_columns_fits_a_low_screen_and_says_what_a_column_is(window):
    table = table_of(window)
    panel = ColumnsPanel(table)
    panel.fit(10_000)
    whole = panel.sizeHint().height()
    panel.fit(whole - 150)
    assert panel.sizeHint().height() == whole - 150 and panel.area.widget() is panel.list
    assert all(bool(tick.toolTip()) == bool(table.tip_of(key)) for key, tick in panel.boxes.items())
    assert panel.boxes["ice"].toolTip()
    rig.bury(panel)


def test_rows_that_stand_still_are_not_said_to_go_with_the_next_session(window):
    table_of(window)
    page = window.pages["connections"][0]
    page.listed = SimpleNamespace(total=5, frozen=False)
    page._say_whose()
    assert not page.note.isHidden()
    page.listed.frozen = True
    page._say_whose()
    assert page.note.isHidden()
