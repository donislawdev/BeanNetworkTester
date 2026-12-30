"""What a person changed while a session runs and has not applied yet: seen at the field, on the tab and in its tip,
and gone as soon as the session has it. And what stands on a page only where a person can answer it.
"""
import json

import pytest
import window_rig as rig

rig.needs_qt()

import window_rulers as rulers  # noqa: E402
from PySide6.QtCore import QPoint  # noqa: E402
from PySide6.QtGui import QImage  # noqa: E402
from window_rulers import alive  # noqa: E402

from beantester.i18n import T, language_codes  # noqa: E402
from beantester.window.core import questions  # noqa: E402
from beantester.window.look.theme import theme  # noqa: E402
from beantester.window.pages.fields import FormGrid, LinkBlock, LinkGrid  # noqa: E402
from beantester.window.pages.simulation import SUMMARY  # noqa: E402
from beantester.window.widgets.buttons import CheckBox  # noqa: E402
from beantester.window.widgets.tiles import Tile  # noqa: E402


def open_page(window, page):
    window.program.go(page)
    rulers.wait()
    return window.pages[page][0]


def ink_of(widget, role):
    """Is this colour of the theme anywhere on it?"""
    image = widget.grab().toImage().convertToFormat(QImage.Format.Format_RGB32)
    wanted = theme.color(role).rgb()
    return any(image.pixel(x, y) == wanted for y in range(image.height()) for x in range(image.width()))


def bound(window, key):
    """(the control of a setting, the tab it stands on)."""
    view = window.pages["simulation"][0]
    at = min(questions.tabs_of({key}))
    view.tabs.pick(at)
    rulers.wait()
    return next(one.widget for block in (*window.findChildren(FormGrid), *window.findChildren(LinkBlock)) for one in block.bound
                if key in one.keys and hasattr(one.widget, "set_waits")), at


CHANGES = {"latency": "300", "lan_mode": True, "nat_filter": True}


def test_what_waits_to_be_applied_is_seen_at_its_field_and_on_its_tab(tmp_path):
    with rig.shown(tmp_path) as window:
        program = window.program
        view, form = window.pages["simulation"][0], program.form
        form.load_network("presets.cafe")
        fields = {key: bound(window, key) for key in CHANGES}

        def marked():
            rulers.wait()
            out = set()
            for key, (widget, at) in fields.items():
                view.tabs.pick(at)
                rulers.wait()
                if ink_of(widget, "warn"):
                    out.add(key)
                assert view.tabs.items[at].waits == any(
                    form.unapplied(one) for one, (_field, tab) in fields.items() if tab == at)
            assert view.tabs.items[SUMMARY].waits == bool(out)
            return out

        for key, value in CHANGES.items():
            form.put(key, value)
        assert marked() == set(), "nothing runs, so nothing waits for it"
        for key, value in {"latency": "120", "lan_mode": False, "nat_filter": False}.items():
            form.put(key, value)
        program.session.start()
        rig.until(lambda: program.session.running, lambda: alive(window))
        assert marked() == set()
        for key, value in CHANGES.items():
            form.put(key, value)
        assert marked() == set(CHANGES)
        field, at = fields["latency"]
        assert T("win.field.waits", was="120 ms") in field.toolTip()
        assert T("win.tab.waits_here") in view.tabs.items[at].toolTip()
        form.put("latency", "120")
        assert marked() == set(CHANGES) - {"latency"}, "the same as the session has"
        assert T("win.field.waits", was="120 ms") not in field.toolTip()
        form.put("latency", "300")
        program.session.apply()
        assert marked() == set(), "the session has it now"
        form.put("latency", "400")
        assert marked() == {"latency"}
        program.session.stop()
        rig.until(lambda: program.session.state == "stopped", lambda: alive(window))
        assert marked() == set(), "the next start takes them all"


def test_a_value_that_is_wrong_is_told_as_wrong_and_not_as_waiting(tmp_path):
    with rig.shown(tmp_path) as window:
        program = window.program
        program.session.start()
        rig.until(lambda: program.session.running, lambda: alive(window))
        program.form.put("latency", "abc")
        field, _at = bound(window, "latency")
        assert ink_of(field, "bad") and not ink_of(field, "warn")
        assert field.toolTip() and T("win.field.waits", was="") not in field.toolTip()


def test_a_control_that_sleeps_takes_its_words_with_it(tmp_path):
    """The name beside a grey field was as bright as every other one."""
    with rig.shown(tmp_path) as window:
        field, _at = bound(window, "rst_cooldown")
        words = next(words for block in window.findChildren(FormGrid)
                     for control, words in block.around if control is field)
        assert words and not field.isEnabled() and not any(one.isEnabled() for one in words)
        window.program.form.put("rst_prob", "5")
        rulers.wait()
        assert field.isEnabled() and all(one.isEnabled() for one in words)


def test_a_ticked_box_shows_that_it_waits():
    """The fill of a ticked one lies over its edge."""
    rig.app()
    for ticked in (False, True):
        box = CheckBox("Words")
        box.setChecked(ticked)
        box.resize(box.sizeHint())
        assert not ink_of(box, "warn")
        box.set_waits(True)
        assert ink_of(box, "warn"), ticked
        box.setEnabled(False)
        assert not ink_of(box, "warn"), "nobody can change it, so nothing of it waits"
        rig.bury(box)


# -- a warning where it can be answered ------------------------------------------------------------------------ #
def test_the_warning_about_every_program_takes_no_room_where_it_cannot_be_answered(tmp_path):
    with rig.shown(tmp_path) as window:
        program = window.program
        program.form.load_network("presets.lte")
        program.session.start()
        rig.until(lambda: "reach" in window.notices.shown, lambda: alive(window))
        for page in ("live", "connections", "tools"):
            open_page(window, page)
            assert "reach" not in window.notices.shown and window.bar.what.property("ink") == "warn", page
        open_page(window, "simulation")
        assert "reach" in window.notices.shown
        program.form.put("target", "beanprobe.exe")
        program.session.apply()
        rig.until(lambda: "reach" not in window.notices.shown, lambda: alive(window))
        assert window.bar.what.property("ink") != "warn", "one program was chosen, so there is nothing to warn of"


# -- nothing cut, nothing to scroll for --------------------------------------------------------------------------- #
@pytest.mark.parametrize("language", sorted(language_codes()))
def test_the_connections_need_no_scrolling_to_the_side(tmp_path, language):
    """In the size the window is designed for. Six dots too much gave a second scroll bar under every table."""
    with rig.shown(tmp_path, language=language) as window:
        program = window.program
        program.session.start()
        page = open_page(window, "connections")
        rig.until(lambda: len(program.connections.rows) > 20, lambda: alive(window))
        rulers.wait(50)
        view = page.table.view
        assert view.verticalScrollBar().maximum(), "without this bar the room is not the usual one"
        room, hidden = view.viewport().width(), view.horizontalScrollBar().maximum()
        assert room + hidden <= room * rulers.wider_letters(), f"{hidden} dots stand outside of {room}"


def last_line(tile):
    """How far down its words go, on the picture itself."""
    rulers.wait()
    image = tile.grab().toImage().convertToFormat(QImage.Format.Format_RGB32)
    left, right = 0, image.width() - 1
    ground = image.pixel(QPoint(image.width() // 2, image.height() - 8))
    for y in range(image.height() - 8, 0, -1):
        if any(image.pixel(x, y) != ground for x in range(left + 12, right - 40)):
            return y
    return 0


def test_a_tile_with_a_star_is_high_enough_for_all_its_words():
    """Its words get less width than the tile has, because the star keeps its room. The height was reckoned
    without that, and the last line of some was not there."""
    class Tall(Tile):
        lines = 3
    rig.app()
    words = "Shows the addresses, gateways, DNS servers and speed of every network adapter, and the proxy."
    checked = 0
    for width in range(200, 360, 7):
        tile = Tall("A name", words, "globe", checkable=False, star=(False, lambda: None))
        needs = tile.height_at(width)
        tile.setFixedSize(width, needs)
        fitted = last_line(tile)
        tile.setFixedSize(width, needs + 80)
        assert last_line(tile) == fitted > needs // 2, width
        checked += 1
        rig.bury(tile)
    assert checked > 20


def test_a_speed_is_also_said_as_the_networks_say_it(tmp_path):
    """The card of a network says "4 MB/s" and the field under it "4096 KB/s"."""
    with rig.shown(tmp_path) as window:
        bound(window, "down")
        block = next(block for block in window.findChildren(LinkBlock) if block.speeds)
        words, about = block.speeds
        for down, up, said in ((4096.0, 512.0, "4 MB/s"), (256.0, 96.0, ""), (0.0, 0.0, "")):
            window.program.form.put_all({"down": down, "up": up})
            rulers.wait()
            assert (words.text() != about) == bool(said) and said in words.text(), (down, up, words.text())


@pytest.mark.parametrize("card, key, value, other", [("link_more", "jitter", "40", "55"),
                                                     ("flapping", "flap_period", "20", "35")])
def test_the_mark_goes_from_a_field_in_a_folded_card_as_well(tmp_path, card, key, value, other):
    """The inside of a card that folds away is made late, and it has to hear of the session like everything else."""
    ui = json.dumps({"open_cards": [card]}).encode()
    with rig.shown(tmp_path, ui=ui) as window:
        program = window.program
        program.form.put(key, value)
        field, _at = bound(window, key)
        program.session.start()
        rig.until(lambda: program.session.running, lambda: alive(window))
        assert not ink_of(field, "warn")
        program.form.put(key, other)
        assert ink_of(field, "warn"), "changed, and the session does not have it"
        program.session.apply()
        assert not ink_of(field, "warn"), "the session has it now"
        program.form.put(key, value)
        assert ink_of(field, "warn")
        program.session.stop()
        rig.until(lambda: program.session.state == "stopped", lambda: alive(window))
        assert not ink_of(field, "warn"), "nothing runs, so nothing waits"


def test_a_box_that_is_set_without_a_word_is_drawn_as_it_is():
    """The box of a scenario that repeats looked empty: whoever set it had asked for silence."""
    rig.app()
    box = CheckBox("Words")
    box.resize(box.sizeHint())
    for on in (True, False):
        box.blockSignals(True)
        box.setChecked(on)
        box.blockSignals(False)
        assert ink_of(box, "accent") == on


def test_the_upload_fields_and_what_stands_in_their_place_are_never_both_there(tmp_path):
    with rig.shown(tmp_path) as window:
        form = window.program.form
        for separate in (False, True):
            form.put("asym", separate)
            block = LinkBlock(window.program, questions.LINK_MORE, headed=False)
            assert block.same and all((field.widget.isHidden(), words.isHidden()) == (not separate, separate)
                                      for field, words in block.same)
            rig.bury(block)


def test_a_folded_part_says_what_the_values_mean_now(tmp_path):
    with rig.shown(tmp_path) as window:
        form, more = window.program.form, window.findChild(LinkGrid).more
        for key, value in {"asym": True, "jitter": "10", "jitter_up": "30"}.items():
            form.put(key, value)
        both = more.words.text()
        form.put("asym", False)
        assert "30" in both and "30" not in more.words.text() and "10" in more.words.text()


def test_an_upload_value_that_was_not_used_is_not_said_to_be_what_the_session_has(tmp_path):
    with rig.shown(tmp_path) as window:
        program = window.program
        for key, value in {"asym": True, "latency": "120", "latency_up": "300", "asym ": False}.items():
            program.form.put(key.strip(), value)
        program.session.start()
        rig.until(lambda: program.session.running, lambda: alive(window))
        program.form.put("asym", True)
        program.form.put("latency_up", "200")
        field = next(one.widget for block in window.findChildren(LinkBlock) for one in block.bound
                     if getattr(one, "key", "") == "latency_up")
        assert T("win.field.waits", was="120 ms") in field.toolTip()
