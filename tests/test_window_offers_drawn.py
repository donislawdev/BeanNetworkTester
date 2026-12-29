"""The same offers as in ``test_window_offers.py``, in the drawn window: what a press on them does, what the
keyboard reaches, what stays where it was. Tiles that change their place must not take the keyboard away.
"""
import contextlib
import json
import os
import threading

import pytest
import window_rig as rig

rig.needs_qt()

import window_rulers as rulers  # noqa: E402
from PySide6.QtCore import QEvent, QPoint, QPointF, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QEnterEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QLabel  # noqa: E402

from beantester.i18n import T  # noqa: E402
from beantester.window.core import networks, questions  # noqa: E402
from beantester.window.core.events import MARKED  # noqa: E402
from beantester.window.core.pages import tool_page  # noqa: E402
from beantester.window.pages import about  # noqa: E402
from beantester.window.pages.fields import ReadyValues, RecentPrograms  # noqa: E402
from beantester.window.pages.networks import NetworksCard  # noqa: E402
from beantester.window.shell import desk  # noqa: E402
from beantester.window.shell.session_bar import SessionBar  # noqa: E402
from beantester.window.widgets.base import px, text_width  # noqa: E402
from beantester.window.widgets.buttons import Button  # noqa: E402
from beantester.window.widgets.chips import Chips  # noqa: E402
from beantester.window.widgets.facts import Fact  # noqa: E402
from beantester.window.widgets.tiles import Tile  # noqa: E402

LEFT = Qt.MouseButton.LeftButton


def press(widget):
    assert widget.isVisible(), "a person cannot press what is not there"
    QTest.mouseClick(widget, LEFT)
    rulers.wait()


def page(window):
    return window.pages["simulation"][0]


def card(window):
    return next(one for one in page(window).built[0] if isinstance(one, NetworksCard))


def chips_of(window, section, kind):
    """The chips under a field, on the tab of ``section``."""
    page(window).open_card(section)
    rulers.wait()
    grids = [one.form_grid for one in page(window).built[page(window).shown] if hasattr(one, "form_grid")]
    return next(one.widget for grid in grids for one in grid.bound if isinstance(one, kind))


def point_at(widget, on=True):
    at = QPointF(5, 5)
    QApplication.sendEvent(widget, QEnterEvent(at, at, at) if on else QEvent(QEvent.Type.Leave))


# -- networks ------------------------------------------------------------------------------------------------- #
def test_the_star_is_there_for_a_hand_and_for_the_keyboard(tmp_path):
    with rig.shown(tmp_path) as window:
        window.activateWindow()
        tile = card(window).tiles["presets.lte"]
        assert not tile.star.isVisible(), "seventeen stars would shout over the names"
        point_at(tile)
        assert tile.star.isVisible()
        point_at(tile, on=False)
        assert not tile.star.isVisible()
        tile.setFocus(Qt.FocusReason.TabFocusReason)
        QTest.keyClick(tile, Qt.Key.Key_Tab)
        assert tile.star.hasFocus() and tile.star.isVisible()
        QTest.keyClick(tile.star, Qt.Key.Key_Space)
        rulers.wait()
        now = card(window).tiles["presets.lte"]
        assert window.program.networks.favourites() == ["presets.lte"]
        assert now is not tile and now.star.hasFocus(), "the keyboard went along with the network"
        QTest.keyClick(now.star, Qt.Key.Key_Space)
        rulers.wait()
        assert window.program.networks.favourites() == [] and card(window).tiles["presets.lte"].star.hasFocus()


def test_a_favourite_stands_once_and_on_top(tmp_path):
    with rig.shown(tmp_path) as window:
        window.program.choose_network("presets.cafe")
        point_at(card(window).tiles["presets.cafe"])
        press(card(window).tiles["presets.cafe"].star)
        first, names = card(window).inside[0]
        assert names == ["presets.cafe"] and first.head.text() and card(window).tiles["presets.cafe"].isChecked()
        assert sum("presets.cafe" in inside for _group, inside in card(window).inside) == 1
        assert rulers.faults(window) == []


def test_a_folded_group_says_what_is_chosen_in_it(tmp_path):
    with rig.shown(tmp_path) as window:
        window.program.choose_network("presets.cafe")
        group = next(group for group, names in card(window).inside if "presets.cafe" in names)
        assert group.inside.text() == "", "the network itself can be seen"
        press(group.head)
        assert not group.grid.isVisible() and "Cafe" in group.inside.text()
        window.program.choose_network("presets.terrible")
        assert group.inside.text() == ""
        assert rulers.faults(window) == []
        window._put_away()
        window._build_again()
        rulers.wait()
        assert [group.folded for group, _names in card(window).inside] == [False, True, False]


def test_the_keyboard_goes_to_the_heading_of_a_folded_group_its_network_went_into(tmp_path):
    ui = json.dumps({networks.FOLDED: ["favourites"], networks.FAVOURITES: ["presets.lte"]}).encode()
    with rig.shown(tmp_path, ui=ui) as window:
        window.activateWindow()
        tile = card(window).tiles["presets.cafe"]
        tile.setFocus(Qt.FocusReason.TabFocusReason)
        QTest.keyClick(tile, Qt.Key.Key_Tab)
        QTest.keyClick(tile.star, Qt.Key.Key_Space)
        rulers.wait()
        group, names = card(window).inside[0]
        assert set(names) == {"presets.lte", "presets.cafe"} and group.folded and group.head.hasFocus()
        QTest.keyClick(group.head, Qt.Key.Key_Space)
        rulers.wait()
        assert card(window).tiles["presets.cafe"].isVisible(), "one press away"


def test_a_long_name_in_a_folded_heading_does_not_push_the_page_wide(tmp_path):
    name = "A network of our own with a name as long as it may be, 60 li"
    assert len(name) == networks.LONGEST
    with rig.shown(tmp_path, (800, 700)) as window:
        window.program.networks.save(name, {**window.program.form.values, "loss": 7})
        window.program.choose_network(name)
        rulers.wait()
        wide = card(window).minimumSizeHint().width()
        group = next(group for group, names in card(window).inside if name in names)
        press(group.head)
        assert group.inside.text() == name and card(window).minimumSizeHint().width() == wide
        group.setFixedWidth(group.head.width() + group.inside.fontMetrics().horizontalAdvance(name) // 2)
        rulers.wait()
        assert name in group.inside.toolTip(), "what is cut can be read in the tip"
        assert rulers.faults(window) == []


def test_a_search_finds_a_network_in_a_folded_group_and_can_mark_it(tmp_path):
    ui = json.dumps({networks.FOLDED: ["level_1", "level_2", "level_3"]}).encode()
    with rig.shown(tmp_path, ui=ui) as window:
        page(window).search.setText("cafe")
        rulers.wait(400)
        found = page(window).built[-1][0]
        tile = found.tiles["presets.cafe"]
        assert tile.isVisible()
        point_at(tile)
        press(tile.star)
        assert found.tiles["presets.cafe"].star.on and page(window).search.text() == "cafe"
        assert window.program.networks.favourites() == ["presets.cafe"]


def test_the_found_networks_go_and_come_back_with_their_names(tmp_path):
    with rig.shown(tmp_path) as window:
        own = window.program.networks
        own.save("Lab one", window.program.form.values)
        page(window).search.setText("lab")
        rulers.wait(400)
        assert set(page(window).built[-1][0].tiles) == {"Lab one"}
        own.rename("Lab one", "Office")
        rulers.wait()
        assert page(window).built[-1] == [], "a heading over nothing"
        said = [one.text() for one in page(window).stack.currentWidget().findChildren(QLabel) if one.isVisible()]
        assert said == [T("win.find.nothing")], "an empty page would look broken"
        assert window.focusWidget() is page(window).search, "the next word can be typed at once"
        own.save("Lab two", window.program.form.values)
        rulers.wait()
        assert set(page(window).built[-1][0].tiles) == {"Lab two"}
        assert page(window).search.text() == "lab" and rulers.faults(window) == []


def test_all_own_networks_are_there_whatever_is_marked(tmp_path):
    with rig.shown(tmp_path) as window:
        program = window.program
        for at in range(12):
            program.networks.save(f"Own {at:02}", {**program.form.values, "loss": at})
        program.networks.star("Own 11", True)
        program.choose_network("Own 10")
        rulers.wait()
        assert {"Own 11", "Own 10"} <= set(card(window).tiles) and "Own 09" not in card(window).tiles
        press(next(more for group, _names in card(window).inside for more in group.more))
        assert {f"Own {at:02}" for at in range(12)} <= set(card(window).tiles)


# -- own values back, the bar that was read ------------------------------------------------------------------------ #
def test_own_values_come_back_with_one_press(tmp_path):
    with rig.shown(tmp_path) as window:
        form, aside = window.program.form, page(window).aside
        assert not aside.lost.isVisible()
        form.put("latency", "33")
        press(card(window).tiles["presets.cafe"])
        assert aside.lost.isVisible() and "Cafe" in aside.lost.words.text()
        press(aside.lost.go)
        assert form.values["latency"] == 33 and not aside.lost.isVisible()
        press(card(window).tiles["presets.cafe"])
        press(aside.lost.cross)
        assert not aside.lost.isVisible() and form.profile == "presets.cafe"


def test_the_bar_over_the_pages_can_be_put_away_for_this_session(tmp_path):
    with rig.shown(tmp_path) as window:
        program = window.program
        program.form.put("latency", "33")
        program.session.start()
        rig.until(lambda: "reach" in window.notices.shown, lambda: rulers.alive(window))
        press(window.notices.shown["reach"][1].cross)
        window.tick()
        assert "reach" not in window.notices.shown and not window.notices.isVisible()


# -- what the session has -------------------------------------------------------------------------------------------- #
def test_a_change_has_a_way_back_and_the_rest_a_cross(tmp_path):
    with rig.shown(tmp_path) as window:
        program, form = window.program, window.program.form
        form.put("latency", "30")
        form.put("loss", "3")
        program.session.start()
        rig.until(lambda: program.session.running, rulers.wait)
        form.put("latency", "120")
        form.put("loss", "0")
        rulers.wait()
        lines = {line.said[0]: line for part in page(window).aside.parts for line in part.lines if line.isVisible()}
        assert "30 ms" in lines["Latency"].accessibleName() and "120 ms" in lines["Latency"].accessibleName()
        assert rulers.faults(window) == []
        press(lines["Loss"].cross)
        assert form.values["loss"] == 3
        assert "(30 ms)" in lines["Latency"].cross.accessibleName(), "it says what the press brings back"
        press(lines["Latency"].cross)
        assert form.values["latency"] == 30 and not form.pending(), "back to what the session has, not to nothing"
        assert lines["Latency"].cross.accessibleName() == T("win.fact.remove", name="Latency")
        press(lines["Latency"].cross)
        assert form.values["latency"] == 0, "a cross means: not at all"


def test_the_card_of_the_running_network_says_so_while_another_is_chosen(tmp_path):
    with rig.shown(tmp_path) as window:
        program, tiles = window.program, card(window).tiles
        marked = lambda: [name for name, tile in tiles.items() if tile.mark]
        chosen = lambda: [name for name, tile in tiles.items() if tile.isChecked()]
        program.choose_network("presets.cafe")
        rulers.wait()
        assert marked() == [] and chosen() == ["presets.cafe"], "it is only chosen yet"
        program.session.start()
        rig.until(lambda: program.session.running, rulers.wait)
        press(tiles["presets.lte"])
        assert marked() == ["presets.cafe"] and chosen() == ["presets.lte"]
        assert T("win.tile.running") in tiles["presets.cafe"].accessibleDescription(), "also for a screen reader"
        assert networks.shown_name("presets.cafe") in window.bar.what.text()
        assert rulers.faults(window) == []
        press(window.bar.apply)
        assert marked() == chosen() == ["presets.lte"]
        program.session.stop()
        rig.until(lambda: program.session.state == "stopped", rulers.wait)
        assert marked() == []


def test_a_name_that_gives_way_to_the_mark_can_be_read_in_the_tip():
    rig.app()
    tile = Tile("A network with a name", "120 ms", "wifi")
    tile.resize(text_width("A network with a name", bold=True) + 2 * px("space_m") + px("icon") + px("space_s") + 4,
                tile.height())
    tile.show()
    assert tile.toolTip() == "", "there is room for all of it"
    tile.set_mark("Running")
    assert "A network with a name" in tile.toolTip()
    tile.set_mark("")
    assert tile.toolTip() == ""
    rig.bury(tile)


def test_start_is_the_loud_button_only_when_it_would_do_something(tmp_path):
    with rig.shown(tmp_path) as window:
        program, bar, aside = window.program, window.bar, page(window).aside
        look = lambda: bar.main.property("look")
        assert look() != "primary" and aside.note.text() == T("win.sum.empty")
        program.form.put("target", "chrome.exe")
        rulers.wait()
        assert look() != "primary" and aside.note.text() == T("win.sum.not_enough") and bar.main.isEnabled()
        program.choose_network("presets.cafe")
        rulers.wait()
        assert look() == "primary" and not aside.note.isVisible()


# -- ready values under a field ---------------------------------------------------------------------------------------- #
@pytest.mark.parametrize("wide", range(150, 420, 30))
def test_in_a_narrow_line_the_old_value_goes_first_and_whole(wide):
    rig.app()
    line = Fact(lambda _keys, _on: None)
    line.put("Latency", "120 ms", (), True, "↓ 30  ↑ 60 ms")
    line.resize(wide, line.height())
    line.show()                                     # a hidden one is not told of its new size
    (name, value, before), wanted = line._rooms(), line._wanted()
    assert name + value + before <= wide - line.cross.width(), "one is drawn over another"
    assert value == wanted[1] and before in (0, wanted[2])
    assert name == wanted[0] or not before, "the name was cut for a value that is over"
    assert bool(line.toolTip()) == ((name, value, before) != wanted)
    rig.bury(line)


def test_the_bar_says_that_a_tool_needs_no_session(tmp_path):
    """Whoever came for a tool sees the big button above it. While a session runs its own words matter more."""
    with rig.shown(tmp_path) as window:
        program, said = window.program, window.bar.what.text
        for page in ("tools", tool_page("ping")):
            program.go(page)
            assert said() == T("win.bar.tools_alone"), page
        for page in ("settings", "simulation"):
            program.go(page)
            assert said() == T("win.bar.would_watch"), page
        play(window)
        program.go("tools")
        assert said() == T("win.bar.watches")


def test_the_folder_of_the_person_opens_with_one_press(tmp_path, monkeypatch):
    """Windows hides the folder it lies in, so its path alone does not lead there. An address that only looks
    like one of the web stays a place on this computer."""
    opened = []
    monkeypatch.setattr(desk.QDesktopServices, "openUrl", lambda url: opened.append(url) or True)
    own = tmp_path / "a b#c%20d"
    own.mkdir()
    with rig.shown(own) as window:
        window.program.go("about")
        words = T("win.about.open_folder")
        press(next(one for one in window.findChildren(Button) if one.text() == words))
        assert [os.path.normcase(url.toLocalFile()) for url in opened] == [os.path.normcase(own.as_posix())]
        assert not window.program.desk.open_folder(str(tmp_path / "gone")) and len(opened) == 1


def test_root_gets_no_window_for_files_on_the_desktop_of_a_person(tmp_path, monkeypatch):
    monkeypatch.setattr(about, "running_as_root", lambda: True)
    with rig.shown(tmp_path) as window:
        window.program.go("about")
        assert not [one for one in window.findChildren(Button) if one.text() == T("win.about.open_folder")]


def test_the_buttons_of_the_bar_give_way_one_after_another_and_stay_so(tmp_path):
    """First the words of the way back, then the icons. What went does not come and go on every tick."""
    with rig.shown(tmp_path) as window:
        play(window)
        window.program.form.put("loss", "3")
        bar = SessionBar(window.program)
        bar.show()
        seen = []
        for wide in range(900, 400, -10):
            bar.resize(wide, window.bar.height())
            looks = set()
            for _tick in range(3):
                bar.clock()
                rulers.wait()
                looks.add((bool(bar.back.text()), not bar.apply.icon().isNull(), not bar.main.icon().isNull()))
            assert len(looks) == 1, f"{wide}: the bar changes on every tick"
            now = looks.pop()
            seen += [now] if now not in seen else []
            whole = bar.state.says() in (bar.state.text, *bar.state.shorter)
            assert whole or now == (False, False, False), f"{wide}: the time is cut, and a button has room to give"
            assert bar.state.says() != bar.state.shorter[2] or not now[0], f"{wide}: words of the time went first"
        assert seen == [(True, True, True), (False, True, True), (False, False, False)]
        bar.hide()
        rig.bury(bar)


def test_a_ready_time_is_one_press_and_a_second_one_takes_it_back(tmp_path):
    with rig.shown(tmp_path) as window:
        form, chips = window.program.form, chips_of(window, "session", ReadyValues)
        for chip, seconds in zip(chips.chips, questions.READY["duration"], strict=True):
            press(chip)
            assert form.values["duration"] == seconds and chip.isChecked()
        press(chips.chips[-1])
        assert form.values["duration"] == 0 and not any(chip.isChecked() for chip in chips.chips)
        form.put("duration", "0:15:00")
        assert [chip.isChecked() for chip in chips.chips] == [False, True, False, False], "whoever wrote it"
        form.put("duration", "15x")
        assert not any(chip.isChecked() for chip in chips.chips), "what stands in the field is none of them"
        press(chips.chips[1])
        assert form.values["duration"] == questions.READY["duration"][1], "none was lit, so none is taken back"
        assert not form.faults and chips.chips[1].isChecked()


def test_while_the_driver_opens_the_bar_offers_no_apply(tmp_path):
    with rig.shown(tmp_path) as window:
        program, bar, opens = window.program, window.bar, threading.Event()
        start = program.session.engine.start
        program.session.engine.start = lambda *args, **named: opens.wait(120) and start(*args, **named)
        program.choose_network("presets.cafe")
        program.session.start()
        program.form.put("latency", "222")
        try:
            assert program.session.state == "starting" and program.form.pending()
            assert bar.apply.isHidden() and bar.back.isHidden(), "nothing could take them yet"
            assert T("win.bar.imitates_waits", what="", names="").split(":")[0] not in bar.what.text()
        finally:
            opens.set()
        program.session.wait()
        assert not bar.apply.isHidden(), "and now they wait for it"


def test_a_last_program_is_one_press_and_the_same_one_again_changes_nothing(tmp_path):
    with rig.shown(tmp_path) as window:
        program, chips = window.program, chips_of(window, "target_process", RecentPrograms)
        assert not chips.isVisible(), "nothing yet, so no empty line"
        for target in ("chrome.exe", "msedge.exe, slack.exe"):
            program.last_programs.note(target)
        rulers.wait()
        assert [chip.text() for chip in chips.chips] == ["msedge.exe, slack.exe", "chrome.exe"]
        for _twice in range(2):
            press(chips.chips[1])
            assert program.form.values["target"] == "chrome.exe" and chips.chips[1].isChecked()
        press(chips.tail)
        assert not chips.isVisible() and program.last_programs.targets == []
        assert program.form.values["target"] == "chrome.exe"


@pytest.mark.parametrize("wide", [40, 160, 300, 900])
def test_chips_leave_out_what_has_no_room_and_never_cut_a_word(wide):
    rig.app()
    chips = Chips(lambda _value: None, "Recent:", Button("", "cross", "mini", tip="Forget"))
    chips.put(enumerate(("a name & more", "a name & more " * 9, "b", "c", "d")), 1)     # short ones after a long one
    chips.resize(wide, chips.height())
    chips.show()
    rulers.wait()
    seen = [chip for chip in chips.chips if chip.isVisible()]
    assert seen == chips.chips[:len(seen)], "the first ones are the best"
    assert all(chip.geometry().right() < chips.tail.x() for chip in seen) and chips.tail.isVisible()
    assert all(chip.width() >= chip.sizeHint().width() for chip in seen)
    assert "&&" in chips.chips[0].text(), "one alone would underline a letter"
    assert chips.childAt(QPoint(chips.tail.x() + 3, 5)) is chips.tail
    rig.bury(chips)


# -- the moment of a bug --------------------------------------------------------------------------------------- #
@contextlib.contextmanager
def in_the_question(act):
    """While the body presses something that asks: ``act(window that asks)``, once it is open. Whatever comes of
    it, the question is closed, because the press waits for that."""
    broke, over = [], []

    def look():
        if over:            # never one that a later part of the test opens
            return None
        asking = QApplication.activeModalWidget()
        if asking is None:
            return QTimer.singleShot(5, look)
        try:
            act(asking)
        except BaseException as error:          # told below: Qt would only print it
            broke.append(error)
        finally:
            if asking.isVisible():
                asking.reject()
    QTimer.singleShot(0, look)
    try:
        yield
    finally:
        over.append(1)
    if broke:
        raise broke[0]


def play(window):
    window.program.session.start()
    rig.until(lambda: window.program.session.running, rulers.wait)


def test_the_moment_is_marked_at_once_and_the_words_come_after(tmp_path):
    with rig.shown(tmp_path) as window:
        program = window.program
        program.go("live")
        live = window.pages["live"][0]
        assert not live.mark.isEnabled()
        play(window)
        seen = []

        def write(asking):
            seen.append([event for event in program.events.look() if event[2] == "BUG"])
            assert asking.focusWidget() is asking.field and asking.field.text() == ""
            QTest.keyClicks(asking.field, "the photo did not load")
            QTest.keyClick(asking.field, Qt.Key.Key_Return)
        with in_the_question(write):
            press(live.mark)
        with in_the_question(lambda asking: QTest.keyClick(asking, Qt.Key.Key_Escape)):
            press(live.mark)
        assert len(seen[0]) == 1, "it stood in the list before a letter was typed"
        assert sorted(event[3] for event in program.events.look() if event[2] == "BUG") == [
            MARKED, "the photo did not load"], "closing the question loses nothing"


def test_a_note_can_be_written_changed_and_taken_away_in_the_list(tmp_path):
    with rig.shown(tmp_path) as window:
        program = window.program
        play(window)
        program.session.mark()
        program.session.stop()
        program.session.wait()
        program.go("live")
        live = window.pages["live"][0]
        live.tabs.pick(1)
        rulers.wait()
        events = live.parts[1]
        assert not events.note.isEnabled(), "no row is chosen"
        rows = events.table.model.rows
        at = next(at for at, event in enumerate(rows) if event[2] == "BUG")
        events.table.view.selectRow(0 if at else 1)
        assert not events.note.isEnabled(), "only a bug moment takes a note"
        events.table.view.selectRow(at)
        for typed in ("late", "very late", ""):
            with in_the_question(lambda asking, typed=typed: (asking.field.setText(typed), press(asking.yes))):
                press(events.note)
            event = next(event for event in program.events.look() if event[2] == "BUG")
            assert event[3] == (typed or MARKED)
            assert events.table.chosen_rows() == [at] and events.note.isEnabled(), "the row stays chosen"
        lines = [action.text() for action in events.table.row_menu(events.table.model.index(at, 0)).actions()]
        others = [action.text() for action in events.table.row_menu(events.table.model.index(not at, 0)).actions()]
        assert events.note.text() in lines and events.note.text() not in others


def test_a_note_for_a_session_that_is_over_is_given_back_not_lost(tmp_path):
    with rig.shown(tmp_path) as window:
        program = window.program
        program.go("live")
        play(window)

        def slow(asking):
            for step in (program.session.stop, program.session.wait, program.session.start, program.session.wait):
                step()
            asking.field.setText("written slowly")
            press(asking.yes)
        with in_the_question(slow):
            press(window.pages["live"][0].mark)
        title, text = window.program.desk.faults[-1]
        assert "written slowly" in text and title
        assert not [event for event in program.events.look() if event[2] == "BUG"]


def test_the_small_window_marks_without_taking_the_keyboard_and_says_so(tmp_path):
    with rig.shown(tmp_path) as window:
        program = window.program
        program.prefs.put("countdown_window", True)
        play(window)
        rig.until(lambda: window.small is not None, lambda: rulers.alive(window))
        small = window.small
        words, wide = small.mark.text(), small.mark.width()
        press(small.mark)
        assert len([event for event in program.events.look() if event[2] == "BUG"]) == 1
        assert small.mark.text() != words and small.mark.width() == wide, "it does not move away from the hand"
        assert small.mark.focusPolicy() == small.stop.focusPolicy() == Qt.FocusPolicy.NoFocus
        rig.until(lambda: small.mark.text() == words, rulers.wait)
        program.prefs.put("countdown_window", False)
        program.session.mark()                          # nobody is there to say it


# -- how many connections it touches --------------------------------------------------------------------------- #
@pytest.mark.parametrize("language", ["en", "de", "fr", "ru", "ro"])
def test_the_smallest_window_says_that_a_session_runs_beside_its_buttons(tmp_path, language, monkeypatch):
    """The words of these languages are long: the time had no room left in five of nineteen. A larger text is no
    case of its own, the smallest window grows with it."""
    with rig.shown(tmp_path, (800, 480), language) as window:
        bar, program = window.bar, window.program
        play(window)
        times = {bare: program.session.clock(bare) for bare in (False, True)}      # it stands still: compared below
        monkeypatch.setattr(program.session, "clock", lambda bare=False: times[bare])
        program.form.put("loss", "3")
        rulers.wait()
        assert bar.back.isVisible() and bar.apply.isVisible() and bar.main.isVisible()
        clock, bare = program.session.clock(), program.session.clock(bare=True)
        assert bar.state.shorter[1:] == (clock, bare) and bare in clock
        assert bare in bar.state.says(), "nothing on the bar says that a session runs"
        assert bar.back.accessibleName() == T("win.bar.discard") and (bar.back.text() or not bar.back.icon().isNull())
        for wide in range(800, 1921, 56):           # up to Full HD
            window.resize(wide, 480)
            rulers.wait()
            program.samples.affected = 1_234_567        # each time: a tick of the session counts anew
            bar.clock()
            said = bar.state.says()
            assert said in (bar.state.text, *bar.state.shorter), f"{wide}: a number without its end"
        assert "1,234,567" in said and bar.back.text() == T("win.bar.discard"), "there is room for all of it now"
        press(bar.back)
        assert not program.form.pending() and rulers.faults(window) == []


def test_the_bar_counts_the_connections_and_warns_while_there_are_none(tmp_path):
    with rig.shown(tmp_path) as window:
        program = window.program
        play(window)
        rig.until(lambda: program.samples.stats.get("seen"), lambda: rulers.alive(window))
        assert "connections" not in window.bar.state.text, "it only watches"
        program.form.put("loss", "3")
        program.session.apply()
        rig.until(lambda: "connections affected: " in window.bar.state.text, lambda: rulers.alive(window))
        assert rulers.faults(window) == []
        program.form.put("dst_ip", "203.0.113.77")
        program.session.apply()
        program.session._aimed = (-1e9, program.session.engine.stats_snapshot()["scoped_seen"] + 10 ** 9)
        rulers.alive(window)
        rulers.wait()
        assert "unused" in window.notices.shown and "connections" not in window.bar.state.text
        assert rulers.faults(window) == []
