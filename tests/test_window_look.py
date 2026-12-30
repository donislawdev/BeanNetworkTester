"""The look and the parts of the new window: themes that can be read, a chart that tells the truth, a table
that leaves no old cell, a catalogue with every part in it. And the rulers of ``window_rulers.py``, each
shown a planted fault.
"""
import ast
import dataclasses
import glob
import contextlib
import ctypes
import inspect
import os
import random
import re
import sys
import threading
from importlib import import_module
from types import SimpleNamespace

import pytest
import window_rig as rig
from fakes import ROOT

rig.needs_qt()

import window_rulers as rulers  # noqa: E402
from PySide6.QtCore import QEvent, QRect, Qt  # noqa: E402
from PySide6.QtGui import QColor, QFontDatabase, QHelpEvent, QImage, QPainter, QStandardItemModel  # noqa: E402
from PySide6.QtWidgets import QApplication, QComboBox, QScrollArea, QStyleOptionComboBox, QVBoxLayout, QWidget  # noqa: E402

from beantester.i18n import T, language_codes  # noqa: E402
from beantester.window.core.specs import Chart, Column, Series, Table  # noqa: E402
from beantester.window.look.palette import DEFAULT, read_themes  # noqa: E402
from beantester.window.look.theme import OWN_SIGNS, SYSTEM, theme  # noqa: E402
from beantester.window.widgets import chart as charts  # noqa: E402
from beantester.window.widgets import floating  # noqa: E402
from beantester.window.widgets import table as tables_widget  # noqa: E402
from beantester.window.widgets.base import (  # noqa: E402
    ElidedLabel,
    KeyRing,
    Sentence,
    Value,
    label,
    px,
    row,
    text_width,
    tip_html,
)
from beantester.window.widgets.buttons import Button, CheckBox, Switch  # noqa: E402
from beantester.window.widgets.inputs import Choice  # noqa: E402
from beantester.window.widgets.table import Rows, runs  # noqa: E402
from beantester.window.widgets.tiles import Tile  # noqa: E402

WINDOW = os.path.join(ROOT, "beantester", "window")

# -- can every theme be read? WCAG 2.2: 4.5 for text, 3.0 for edges and icons ------------------------------ #
SURFACES = ("window", "nav", "card", "card_alt", "input")
PAIRS = (
    [(ink, s, 4.5) for ink in ("text", "text_soft", "text_muted") for s in SURFACES]
    + [(c, s, 4.5) for c in ("accent_text", "good", "warn", "bad") for s in ("window", "card")]
    + [("control_edge", s, 3.0) for s in ("window", "card", "input")]
    + [("focus", s, 3.0) for s in ("window", "nav", "card")]
    + [("on_accent", s, 4.5) for s in ("accent", "accent_hover", "accent_down")]
    + [("on_danger", s, 4.5) for s in ("danger", "danger_hover")]
    + [("text", "selection", 4.5), ("accent_text", "selection", 4.5), ("accent_text", "accent_soft", 4.5)]
    + [(kind, kind + "_soft", 4.5) for kind in ("good", "warn", "bad")]
    + [("text", s, 4.5) for s in ("warn_soft", "bad_soft", "good_soft", "accent_soft", "control", "control_hover")]
    + [(c, "card", 3.0) for c in ("chart_down", "chart_up")]
    + [("text", "nav_on", 4.5), ("accent_text", "nav_on", 3.0), ("text_soft", "nav_hover", 4.5)]
    + [("tip_text", "tip", 7.0), ("tip_soft", "tip", 4.5), ("accent_text", "nav", 4.5)]
    + [(c, "tip", 3.0) for c in ("good", "warn")]
    + [("on_start", s, 4.5) for s in ("start", "start_hover", "start_down")]
    + [("start", s, 3.0) for s in ("window", "card")]
    + [("give", s, 4.5) for s in ("nav", "nav_hover", "control", "card")])
THEMES = read_themes()


def _luminance(value):
    parts = [int(value[at:at + 2], 16) / 255 for at in (1, 3, 5)]
    red, green, blue = (p / 12.92 if p <= 0.04045 else ((p + 0.055) / 1.055) ** 2.4 for p in parts)
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def weak(colors):
    out = []
    for one, two, least in PAIRS:
        low, high = sorted((_luminance(colors[one]), _luminance(colors[two])))
        if (high + 0.05) / (low + 0.05) < least:
            out.append(f"{one} on {two}")
    return out


@pytest.mark.parametrize("name", THEMES)
def test_every_theme_can_be_read(name):
    assert weak(THEMES[name]["colors"]) == []


def test_the_ruler_of_contrast_can_fail():
    dark = THEMES[DEFAULT]["colors"]
    assert "text on card" in weak({**dark, "text": dark["card"]})


@pytest.mark.parametrize("wrong", [
    {"colors": {"text": "red"}}, {"colors": {"text": "#12345"}}, {"colors": {"text": "#123456; border: 0"}},
    {"colors": {"new": "#123456"}}, {"font": "Comic Sans"}, {"corners": 3}, {"sheet": "QWidget {}"}])
def test_a_theme_file_can_only_set_what_a_theme_may(tmp_path, wrong):
    """Its words end up in the style sheet of the whole window."""
    import json
    base = THEMES[DEFAULT]
    (tmp_path / "dark.json").write_text(json.dumps(
        {"id": "dark", "title": "a", "colors": base["colors"], "scheme": "dark"}), encoding="utf-8")
    good = {"id": "mine", "title": "b", "based_on": "dark", "colors": {"text": "#FFFFFF"}}
    (tmp_path / "mine.json").write_text(json.dumps(good), encoding="utf-8")
    assert read_themes(tmp_path)["mine"]["colors"]["text"] == "#FFFFFF"
    (tmp_path / "mine.json").write_text(json.dumps({**good, **wrong}), encoding="utf-8")
    with pytest.raises(ValueError):
        read_themes(tmp_path)


def tips_nobody_draws(folder):
    """The files that give a thing a tip and never tell ``floating.tips`` to look at it. Qt would then show its own
    one: square, in the colours of the system."""
    found = set()
    for path in glob.glob(os.path.join(folder, "**", "*.py"), recursive=True):
        source = open(path, encoding="utf-8").read()
        if re.search(r"\bsetToolTip\(|if role == .*ToolTipRole", source) and "tips.watch(" not in source:
            found.add(os.path.basename(path))
    return found


def test_every_tip_is_a_card_of_ours(tmp_path):
    assert tips_nobody_draws(WINDOW) - {"floating.py"} == set()
    (tmp_path / "bad.py").write_text("button.setToolTip('Words')", encoding="utf-8")
    assert tips_nobody_draws(tmp_path) == {"bad.py"}
    rig.app()
    box = Choice([("a", "A")])
    box.setItemData(0, "What A does", Qt.ItemDataRole.ToolTipRole)
    # as the system asks, of what the list itself has told ``tips`` to watch: nothing here does it for it
    lines, at = box.view().viewport(), box.view().visualRect(box.model().index(0, 0)).center()
    QApplication.sendEvent(lines, QHelpEvent(QEvent.Type.ToolTip, at, lines.mapToGlobal(at)))
    try:
        assert "What A does" in floating.tips.balloon.text.toPlainText()
    finally:
        floating.tips.hide()
        rig.bury(box)


# -- views name no raw value ------------------------------------------------------------------------------- #
SIZES = {"setSpacing", "setHorizontalSpacing", "setVerticalSpacing", "setContentsMargins", "addSpacing", "setFixedWidth",
         "setFixedHeight", "setMinimumWidth", "setMinimumHeight", "setMaximumWidth", "setMaximumHeight", "px"}
TEXTS = {"label", "Button", "CheckBox", "Card", "Setting", "Banner", "Empty", "Value", "Sentence", "setText", "setWindowTitle"}


# Room around and between things. In the parts too: there one number is seen on every page.
ROOM = {"setSpacing", "setHorizontalSpacing", "setVerticalSpacing", "setContentsMargins", "addSpacing", "setTextMargins"}


def raw_room(source):
    """Margins and spacings that are a number and no name from ``sizes.json``. A margin of 1 is the line drawn
    around a box. What a part paints by hand has dots of its own, ``px(6)`` there is a detail of the drawing."""
    out = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Call) and getattr(node.func, "attr", "") in ROOM:
            numbers = [one.value for arg in node.args for one in ast.walk(arg)
                       if isinstance(one, ast.Constant) and type(one.value) in (int, float)]
            line = {0, 1} if node.func.attr == "setContentsMargins" else {0}
            out += [f"{node.lineno}: {node.func.attr}({number})" for number in numbers if number not in line]
    return out


def raw_values(source):
    """Numbers of dots, colours and sentences written into a view. 1 is a hairline."""
    out = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and node.value.startswith("#") \
                and len(node.value) in (4, 7, 9):
            out.append(f"{node.lineno}: colour {node.value}")
        if not isinstance(node, ast.Call):
            continue
        name = getattr(node.func, "id", getattr(node.func, "attr", ""))
        for arg in node.args:
            value = getattr(arg, "value", None) if isinstance(arg, ast.Constant) else None
            if name in SIZES and type(value) in (int, float) and value not in (0, 1):
                out.append(f"{node.lineno}: {name}({value})")
            if name in TEXTS and isinstance(value, str) and " " in value.strip():
                out.append(f"{node.lineno}: {name}({value!r}) is no T()")
    return out


def test_views_name_no_raw_value():
    files = [path for part in ("pages", "shell") for path in glob.glob(os.path.join(WINDOW, part, "*.py"))
             if os.path.basename(path) != "catalogue.py"]       # its samples are for us, not translated
    assert len(files) > 15
    found = {os.path.relpath(path, WINDOW): raw for path in files
             if (raw := raw_values(open(path, encoding="utf-8").read()))}
    assert found == {}


def test_the_room_between_things_has_names_in_the_parts_too():
    found = {}
    for path in glob.glob(os.path.join(WINDOW, "**", "*.py"), recursive=True):
        with open(path, encoding="utf-8") as handle:
            raw = raw_room(handle.read())
        if raw:
            found[os.path.relpath(path, WINDOW)] = raw
    assert found == {}


@pytest.mark.parametrize("line, count", [("box.setSpacing(px(2))", 1), ("box.setContentsMargins(4, 0, px(3), 0)", 2),
                                         ("box.setSpacing(1)", 1), ("box.setSpacing(px('space_s'))", 0),
                                         ("box.setContentsMargins(0, 1, 1, 1)", 0)])
def test_the_check_of_the_room_can_fail(line, count):
    assert len(raw_room(line)) == count


def test_the_check_of_raw_values_can_fail():
    assert len(raw_values('box.setSpacing(12)\npx(6)\nlabel("Some words")\nINK = "#FF0000"\nbox.setSpacing(0)')) == 4


# -- the catalogue ----------------------------------------------------------------------------------------- #
# Not on the page: a base that is not drawn by itself, or a part of one that is there.
PARTS = {"KeyRing", "Sized", "Heads", "Scroll", "TabItem", "Rows", "Cells", "View", "Names", "Small", "Modal", "KeysList",
         "TabbedPage", "Star", "Line", "Trouble", "Number", "Ready", "Glide", "Floating", "Balloon", "Tips",
         "ColumnsPanel", "OffersCopy", "CounterLine", "KeyCaps"}


def components():
    out = {}
    for path in glob.glob(os.path.join(WINDOW, "widgets", "[a-z]*.py")):
        module = import_module("beantester.window.widgets." + os.path.basename(path)[:-3])
        out.update({name: one for name, one in vars(module).items()
                    if inspect.isclass(one) and one.__module__ == module.__name__ and not name.startswith("_")})
    return out


def catalogue_names():
    source = open(os.path.join(WINDOW, "pages", "catalogue.py"), encoding="utf-8").read()
    return {node.func.id for node in ast.walk(ast.parse(source))
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)}


def test_the_catalogue_shows_every_component():
    known = components()
    assert PARTS <= set(known), "an exception for a component that is gone"
    assert set(known) - PARTS - catalogue_names() == set()


def test_every_control_drawn_by_hand_shows_where_the_keyboard_is():
    assert issubclass(CheckBox, KeyRing) and issubclass(Tile, KeyRing)


# -- the chart, read back from its picture ----------------------------------------------------------------- #
def read_off(points, at_s):
    """(the value where the line is drawn ``at_s`` seconds from the left, how many lines the grid has),
    measured against the drawn grid, whose top line is 200 for these points."""
    drawn = charts.LineChart(Chart("x", (Series("a", "stats.download", "chart_down"),), "KB/s", 60), lambda: points)
    drawn.resize(860, 320)
    picture, ratio = drawn.grab().toImage(), drawn.devicePixelRatioF()
    area = drawn.area

    def ink(x, y):
        return picture.pixelColor(x, y).getRgb()[:3]

    def far(one, two):
        return sum(abs(a - b) for a, b in zip(one, two, strict=True))

    clean = round((area.left() + 6) * ratio)            # the points begin later: here is only the grid
    grid = runs([y for y in range(round((area.bottom() + 3) * ratio)) if far(ink(clean, y), ink(clean, 2)) > 24])
    top, foot = (sum(run) / 2 for run in (grid[0], grid[-1]))
    here = round((area.left() + area.width() * at_s / 60) * ratio)
    line = [y for y in range(picture.height()) if far(ink(here, y), theme.color("chart_down").getRgb()[:3]) < 60]
    return (foot - (line[0] + line[-1]) / 2) / (foot - top) * 200, len(grid)


def chart_faults(told=1.0):
    """150 KB/s until the 40th second, then 75. ``told``: the planted fault, a wrong unit."""
    points = [(at / 2, (150 if at < 80 else 75) * told) for at in range(6, 121)]
    out = []
    for at_s, wanted in ((20, 150), (38, 150), (42, 75), (55, 75)):
        got, lines = read_off(points, at_s)
        if abs(got - wanted) > 1.5 or lines != 5:
            out.append(f"{got:.1f} at {at_s} s instead of {wanted}, {lines} lines")
    return out


def test_the_chart_shows_the_value_it_was_given():
    rig.app()
    assert chart_faults(1000 / 1024), "KB of 1000 bytes would look right"
    assert chart_faults() == []


def beside_the_chart(points):
    """How many dots are drawn left of the chart and under it, where the numbers and the times stand."""
    drawn = charts.LineChart(Chart("x", (Series("a", "stats.download", "chart_down"),), "KB/s", 60), lambda: points,
                             "nothing yet")
    drawn.resize(600, 300)
    picture, ratio = drawn.grab().toImage(), drawn.devicePixelRatioF()
    left, foot, empty = drawn.area.left() * ratio - 4, drawn.area.bottom() * ratio + 4, picture.pixelColor(0, 0)
    return sum(picture.pixelColor(x, y) != empty for x in range(picture.width()) for y in range(picture.height())
               if x < left or y > foot)


def test_a_chart_without_a_line_invents_no_numbers():
    rig.app()
    assert beside_the_chart([(1.0, 5.0), (2.0, 7.0)]) > 100, "a chart that never has numbers would look right"
    assert beside_the_chart([]) == beside_the_chart([(1.0, 5.0)]) == 0


def axis_faults(axis):
    dice, out = random.Random(3), []
    for peak in [0, 1, 4, 999, 1000, 1024, *(10 ** dice.uniform(-3, 7) for _ in range(2000))]:
        step, top, labels = axis(peak)
        said = [float(text.replace(",", "")) for text in labels]
        even = all(abs((b - a) - step) < step * 1e-6 for a, b in zip(said, said[1:], strict=False))
        if len(set(labels)) != len(labels) or not even or top < peak * 0.999 or not 3 <= len(labels) <= 7:
            out.append(f"{peak:g}: {labels}")
    return out


def test_the_numbers_of_the_axis_are_even_and_all_different():
    def rounded(peak):
        step, top, labels = charts.scale(peak)
        return step, top, [charts.figure(step * at) for at in range(len(labels))]
    assert axis_faults(rounded), "a rounded axis would look right"
    assert axis_faults(charts.scale) == []


def test_a_long_chart_does_not_shiver_and_keeps_its_peaks_and_its_gaps():
    long = [(at / 2, 20.0 + (at * 7919) % 101) for at in range(7300)]
    long[3001] = (long[3001][0], 0.0)               # half a second without traffic, in an hour
    long[5001] = (long[5001][0], 900.0)
    long[6001] = (long[6001][0], None)              # an answer that never came
    one, two = charts.shorten(long[:7000], 900, 3600), charts.shorten(long[1:7001], 900, 3600)
    assert set(one[2:-2]) <= set(two) and len(one) <= 902
    assert {long[3001], long[5001], long[6001]} <= set(one)
    assert one == sorted(one, key=lambda point: point[0]) and len({at for at, _value in one}) == len(one)


def test_a_peak_of_the_lower_line_is_not_hidden_by_the_higher_one():
    """Download at 500 all the time, and upload that jumped to 200 for half a second."""
    long = [(at / 2, 500.0 + at % 7, 3.0) for at in range(7200)]
    long[4001], long[5001] = (*long[4001][:2], 200.0), (long[5001][0], None, 90.0)
    some = charts.shorten(long, 900, 3600)
    assert {long[4001], long[5001]} <= set(some) and len(some) <= 903
    assert some == sorted(set(some), key=lambda point: point[0])


# -- the letters ------------------------------------------------------------------------------------------- #
def test_every_language_of_signs_gets_a_font_that_draws_them_its_way(monkeypatch, tmp_path):
    assert set(OWN_SIGNS) <= set(language_codes()), "a language written another way is never found"
    monkeypatch.setattr(QFontDatabase, "hasFamily", lambda name: name in {"Noto Sans CJK SC", "Malgun Gothic"})
    with rig.shown(tmp_path) as window:
        def written(code):
            window.speak(code)
            assert QApplication.font().families() == theme.font().families()
            return theme.font("font_title", bold=True).families()[1:]
        assert {code: written(code) for code in ("zh", "ko", "ja", "pl")} == {
            "zh": ["Noto Sans CJK SC"], "ko": ["Malgun Gothic"], "ja": [], "pl": []}


# -- the table --------------------------------------------------------------------------------------------- #
COLUMNS = Table("t", "stats.packets", tuple(
    Column(key, "stats.packets", lambda row, key=key: str(row[key]), 80) for key in ("n", "at", "ms")),
    row_key=lambda row: row["n"], sort="n", descending=True, fills="at", empty_title="stats.packets",
    empty_text="stats.packets")


def stale_cells(model, steps=900):
    """A view that keeps what it once drew, as Qt does, while rows change and a person scrolls."""
    dice, drawn, seen, wrong = random.Random(7), {}, (0, 5), 0
    columns = range(model.columnCount())

    def draw(at, start=0, end=None):
        for column in columns if end is None else range(start, end + 1):
            drawn[at, column] = model.data(model.index(at, column))

    model.dataChanged.connect(lambda one, two, *_: draw(one.row(), one.column(), two.column()))
    for _ in range(steps):
        rows = [{"n": dice.randint(1, 3), "at": dice.choice("ab"), "ms": dice.choice((None, 1.0))}
                for _ in range(dice.choice((0, 3, 8, 8, 8, 20)))]
        model.put(rows, *seen)
        for key in [key for key in drawn if key[0] >= len(rows)]:
            del drawn[key]                                  # Qt paints the room of a removed row empty
        for at in range(seen[0], min(seen[1], len(rows) - 1) + 1):
            wrong += sum(drawn.get((at, c)) != COLUMNS.columns[c].text(rows[at]) for c in columns)
        if dice.random() < 0.5:                             # a scroll: what comes into sight is drawn now
            top = dice.randint(0, 12)
            was, seen = seen, (top, top + 5)
            for at in range(top, min(top + 5, len(rows) - 1) + 1):
                if not was[0] <= at <= was[1]:
                    draw(at)
    return wrong


class Forgetful(Rows):
    """The planted fault: remembers what a row said before it left the screen."""

    def put(self, rows, first=0, last=-1):
        before = dict(self.told)
        super().put(rows, first, last)
        self.told = {**before, **self.told}


def test_the_table_leaves_no_old_cell_on_the_screen():
    rig.app()
    assert stale_cells(Forgetful(COLUMNS)), "a table that forgets a cell would look right"
    assert stale_cells(Rows(COLUMNS)) == 0


def test_a_cell_says_the_same_until_the_next_refresh():
    """The engine counts on in the rows it gave out, so a cell that asks the row again would move alone."""
    rig.app()
    model, rows = Rows(COLUMNS), [{"n": n, "at": "a", "ms": 1} for n in (3, 2, 1)]
    model.put(rows, 0, 2)
    before = [model.data(model.index(at, 0)) for at in range(3)]
    for one in rows:
        one["n"] += 100
    assert [model.data(model.index(at, 0)) for at in range(3)] == before == ["3", "2", "1"]


def test_a_row_that_moves_is_not_a_choice_of_a_person(holder):
    """Told as one, the row from before takes the place of the one the program has just asked for."""
    def rows(*numbers):
        return [{"n": n, "at": "a", "ms": 1} for n in numbers]
    told = []
    table = put(holder, tables_widget.DataTable(COLUMNS, print, on_choose=told.append), wide=500)
    table.put(rows(5, 4))
    table.choose(4)
    table.put(rows(9, 5, 4))
    table.put(rows(4))
    assert told == [] and table.chosen_keys() == {4}
    table.bring({"chosen": {4}, "row": 0})
    table.put(rows(9, 5, 4))
    table.view.selectRow(1)
    assert told == [5], "and what a person chooses is told"


# -- a table of thousands of rows, all of them chosen ------------------------------------------------------ #
MANY = 12_000


def big_table(copied):
    table = tables_widget.DataTable(COLUMNS, lambda text, _name: copied.append(text))
    table.resize(500, 300)
    table.show()
    table.put([{"n": n, "at": "a", "ms": 1} for n in range(MANY)])
    table.view.selectAll()
    rig.app().processEvents()
    return table


class Questioned(Rows):
    """Counts how often Qt asks how many columns there are, which it does for every place it looks at."""
    times = 0

    def columnCount(self, parent=None):
        self.times += 1
        return super().columnCount(parent)


def questions_of(table, work):
    before = table.model.times
    work()
    rig.app().processEvents()
    return table.model.times - before


def test_every_row_chosen_costs_no_more_than_one(monkeypatch):
    """Each of the chosen rows was asked about again on every refresh, and the window stood still."""
    rig.app()
    monkeypatch.setattr(tables_widget, "Rows", Questioned)
    table = big_table([])
    rows = list(table.model.rows)
    assert table.chosen_keys() == {row["n"] for row in rows}
    assert questions_of(table, lambda: table.put(list(rows))) < 1000
    assert len(table.chosen_rows()) == MANY, "a refresh lost the choice"
    # the check can fail: the headings follow the rows' own choice, as Qt sets it up
    table.view.horizontalHeader().setSelectionModel(table.view.selectionModel())
    assert questions_of(table, lambda: table.put(list(rows))) >= MANY


def test_a_choice_at_the_top_of_a_long_list_is_not_looked_for_to_its_end():
    rig.app()
    table, asked = big_table([]), []
    key = table.table.row_key
    table.table = dataclasses.replace(table.table, row_key=lambda row: asked.append(1) or key(row))
    table._choose({3, 5})
    assert len(asked) == 7 and table.chosen_rows() == [3, 5]
    table.model.rows = [{"n": n, "at": "a", "ms": 1} for n in (1, 1, 2, 2, 3)]
    assert list(table._where({1, 2})) == [0, 1, 2, 3], "rows that are alike are all of them chosen"
    assert list(table._where(set())) == [] and list(table._where({9})) == []


def test_a_cut_line_tells_the_whole_of_what_it_says_now(holder):
    line = ElidedLabel("short")
    put(holder, line, wide=120)
    assert line.toolTip() == ""
    line.setText("a sentence that is far too long for this line")
    assert "far too long" in line.toolTip()
    line.setText("short")
    assert line.toolTip() == ""


def test_a_sentence_is_measured_only_when_it_changes(monkeypatch):
    rig.app()
    line, measured = Sentence("one"), []
    monkeypatch.setattr(line, "refit", lambda: measured.append(1))
    for text in ("one", "two", "two", "three"):
        line.put(text)
    assert len(measured) == 2


def test_a_long_copy_is_written_in_parts_and_is_whole(monkeypatch):
    monkeypatch.setattr(tables_widget, "COPY_S", 0.001)
    rig.app()
    copied = []
    table = big_table(copied)
    table.copy_rows(header=True)
    table.put([])                                   # the list goes on changing meanwhile
    assert not copied, "all of it was written in one go"
    rig.until(lambda: copied, rig.app().processEvents, seconds=60)
    lines = copied[0].splitlines()
    assert len(copied) == 1 and len(lines) == MANY + 1
    assert [line.split("\t")[0] for line in lines[1:]] == [str(n) for n in range(MANY)]


# -- a check box has four alike edges ---------------------------------------------------------------------- #
def uneven_box(box):
    picture = box.grab().toImage()
    ratio, side = picture.devicePixelRatio(), theme.size("icon")
    top, paper = (box.height() - side) // 2, theme.color("card").lightness()
    whole = QRect(0, round(top * ratio), round(side * ratio), round(side * ratio))

    def ink(x, y):
        return abs(picture.pixelColor(x, y).lightness() - paper)

    x, y, deep = whole.center().x(), whole.center().y(), range(round(3 * ratio))
    edges = [sum(ink(whole.left() + at, y) for at in deep), sum(ink(whole.right() - at, y) for at in deep),
             sum(ink(x, whole.top() + at) for at in deep), sum(ink(x, whole.bottom() - at) for at in deep)]
    return min(edges) < 0.8 * max(edges)


class HalfBox(CheckBox):
    """The planted fault: an outline half a dot past the picture, so two of its edges are cut."""

    def paintEvent(self, _event):
        painter, side = QPainter(self), theme.size("icon")
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(theme.color("control_edge"))
        painter.setBrush(theme.color("input"))
        painter.drawRoundedRect(0.5, (self.height() - side) / 2 + 0.5, side - 1, side - 1, 4, 4)


def test_a_check_box_has_four_edges_alike():
    rig.app()
    assert uneven_box(HalfBox("x")), "a box with half an edge would look right"
    assert not uneven_box(CheckBox("x"))


class Asked(QStandardItemModel):
    """The lines of a list, and which of them somebody wanted to see."""

    def __init__(self):
        super().__init__()
        self.rows = set()

    def data(self, index, role=0):
        if role == Qt.ItemDataRole.DisplayRole:
            self.rows.add(index.row())
        return super().data(index, role)


def lines_read_before_it_opens(box):
    lines = Asked()
    box.setModel(lines)
    for words in ("English", "Polski", "Italiano", "Deutsch"):
        box.addItem(words)
    box.setCurrentIndex(0)
    lines.rows.clear()
    box.sizeHint(), box.minimumSizeHint()
    return lines.rows


def test_words_too_long_for_a_list_end_in_dots_and_are_whole_when_it_opens(holder):
    words = "All the traffic of this computer, loopback included (TCP, UDP, ICMP)"
    field = put(holder, Choice(((1, "Short"), (2, words)), "List"), wide=200)
    said = QStyleOptionComboBox()
    for value, shown in ((1, "Short"), (2, None)):
        field.choose(value)
        field.initStyleOption(said)
        assert said.currentText == shown or shown is None and said.currentText.endswith("…")
        assert text_width(said.currentText) < 200 - px("control_height")
    field.showPopup()
    assert field.view().width() >= text_width(words)
    field.hidePopup()


def test_a_closed_list_does_not_read_its_other_lines():
    """One line in another writing loads the fonts of that writing, 40 MB on Windows, for everybody who only
    looked at Settings."""
    rig.app()
    assert lines_read_before_it_opens(Choice([])) <= {0}
    assert lines_read_before_it_opens(QComboBox()) == {0, 1, 2, 3}, "the check itself sees nothing"


def test_the_letters_the_rulers_measure_are_real():
    rig.app()
    narrow, wide = text_width("iiii"), text_width("WWWW")
    assert 0 < narrow < wide / 2, f"one width for every letter: {narrow} and {wide}"


# -- the rulers -------------------------------------------------------------------------------------------- #
@pytest.fixture
def holder():
    rig.app()
    out = QWidget()
    out.resize(400, 300)
    out.show()
    yield out
    out.close()
    rig.bury(out)


class Tall(Tile):
    lines = 4


def put(holder, widget, wide=None, high=None):
    widget.setParent(holder)
    size = widget.sizeHint()
    widget.resize(wide or size.width(), high or size.height())
    widget.show()
    return widget


def test_the_rulers_of_words_can_fail(holder):
    put(holder, label("Some words"))
    put(holder, Value("0"))
    assert rulers.faults(holder) == []
    cut = put(holder, label("Some words"), wide=20)
    assert rulers.cut_words(holder)
    cut.hide()
    number = put(holder, Value("1,234,567"))
    number.setMinimumWidth(0)
    number.resize(20, number.height())
    assert rulers.cut_numbers(holder) == ["1,234,567"]
    number.hide()
    running = put(holder, Value(grows=False), wide=90)
    running.put("Session running: 0:06 so far", None, ("0:06",))
    assert running.says() == "0:06" and rulers.cut_numbers(holder) == []
    running.resize(text_width("0:06") - 1, running.height())
    assert running.says() != "0:06" and rulers.cut_numbers(holder) == [running.text]
    running.hide()
    long = put(holder, Sentence("one two three four five six seven eight nine ten"), wide=90)
    one_line = Value("x").height()
    assert long.height() > 2 * one_line and rulers.cut_numbers(holder) == []
    long.setFixedHeight(one_line)
    assert rulers.cut_numbers(holder) == [long.text]
    long.put("short")
    assert long.height() < 1.5 * one_line, "the room of the longer words stayed"
    long.hide()
    box = put(holder, CheckBox("Only the words of this one go on in a second line"), wide=150)
    box.setFixedHeight(box.heightForWidth(150))
    assert rulers.cut_words(holder) == []
    box.setFixedHeight(box.heightForWidth(150) - one_line // 2)
    assert rulers.cut_words(holder), "half of the second line would look right"


def test_the_ruler_of_cells_can_fail(holder):
    """The hour of every event ended in "..." and no ruler looked into a table."""
    table = put(holder, tables_widget.DataTable(COLUMNS, print), wide=500)
    table.put([{"n": 1234, "at": "a long name of a place", "ms": 1}])
    assert rulers.cut_cells(holder) == []
    table.view.setColumnWidth(table.keys.index("n"), 40)
    assert len(rulers.cut_cells(holder)) == 1
    table.view.setColumnWidth(table.keys.index("n"), 200)
    table.view.setColumnWidth(table.keys.index("at"), 60)
    assert rulers.cut_cells(holder) == [], "a name may be shortened"


def test_the_rulers_of_room_can_fail(holder):
    tight, lines = QWidget(), QVBoxLayout()
    tight.setLayout(lines)
    for _ in range(2):
        lines.addWidget(CheckBox("x"))
    put(holder, tight)
    assert rulers.squeezed(holder) == [] == rulers.sticks_out(holder)
    tight.setMinimumHeight(20)
    tight.resize(100, 20)
    assert rulers.squeezed(holder)
    put(holder, CheckBox("x")).setGeometry(390, 0, 100, 20)
    assert rulers.sticks_out(holder)
    wide, inside = QScrollArea(), QWidget()
    inside.setMinimumWidth(500)
    wide.setWidget(inside)
    put(holder, wide, 100, 40)
    assert rulers.sideways(holder)
    tile = Tall("A name", "Many words about what it does. " * 6, "globe")
    tile.setFixedHeight(40)
    put(holder, tile, 200)
    assert rulers.cut_tiles(holder)
    tile.setFixedHeight(tile.height_at(200))
    assert not rulers.cut_tiles(holder)


def test_a_tooltip_is_never_markup_from_outside(holder):
    box = put(holder, CheckBox("x"))
    box.setToolTip("plain text")
    assert rulers.bad_tips(holder), "it would be drawn as markup"
    box.setToolTip(tip_html("<b>x</b> " * 40, "<i>y</i>"))
    assert not rulers.bad_tips(holder)
    assert "<b>x" not in box.toolTip() and "<i>y" not in box.toolTip()


def test_the_ruler_of_the_keyboard_can_fail(holder):
    from PySide6.QtCore import Qt
    skipped = Button("three")
    skipped.setFocusPolicy(Qt.FocusPolicy.NoFocus)
    nameless = Button("")
    holder.setLayout(row(Button("one"), nameless, skipped))
    holder.activateWindow()
    rulers.wait()
    _seen, wrong = rulers.walk(holder)
    assert any("no name" in one for one in wrong) and any("does not reach" in one for one in wrong)
    skipped.setFocusPolicy(Qt.FocusPolicy.TabFocus)
    nameless.setText("two")
    assert rulers.walk(holder)[1] == []


def test_a_number_gets_the_room_of_its_signs_not_of_their_count(holder):
    """"11,111" and "88,888" are as long as each other only in some letters."""
    number = put(holder, Value("iiiiii"))
    number.put("WWWWWW")
    assert number.minimumWidth() >= text_width("WWWWWW", number.bold, number.role)


def test_a_switch_that_is_hidden_on_its_way_ends_where_it_is_told_to(holder):
    switch = put(holder, Switch("x"))
    switch.setChecked(True)
    assert switch.knob.state() == switch.knob.State.Running or theme.calm
    switch.hide()
    switch.setChecked(False)
    rulers.wait(400)
    assert switch.knob.at == 0.0


def test_a_list_filled_by_the_program_stays_silent_for_the_one_who_asked():
    rig.app()
    box, told = Choice([("a", "A"), ("b", "B")]), []
    box.currentIndexChanged.connect(told.append)
    box.blockSignals(True)
    box.offer([("b", "B"), ("c", "C")])
    assert box.signalsBlocked()
    box.blockSignals(False)
    box.offer([("c", "C")])
    assert told == [] and not box.signalsBlocked()


def test_a_theme_chosen_while_the_system_showed_it_stops_following_the_system():
    out = rig.app()
    asked = []
    theme.choose(out, SYSTEM)
    showing = theme.active["id"]

    class Hints:
        def __getattr__(self, name):
            return getattr(out.styleHints(), name)

        def setColorScheme(self, scheme):
            asked.append(scheme)

    theme.choose(SimpleNamespace(styleHints=Hints, setFont=out.setFont, setPalette=out.setPalette,
                                 setStyleSheet=out.setStyleSheet), showing)
    assert theme.chosen == showing and len(asked) == 1


def test_a_list_that_cannot_be_read_says_so_until_there_is_one(holder):
    from beantester.window.widgets.pick import PickNames

    def broken():
        raise OSError("no such list")
    window = PickNames(holder, "Choose", "About.", broken, "Find")
    assert window.note.text() == T("win.pick.reading")
    window.search.setText("a")
    assert window.note.text() == T("win.pick.reading"), "a search changed what is said"
    rig.until(lambda: "no such list" in window.note.text(), rulers.wait)
    window.search.setText("ab")
    rulers.wait(400)
    assert window.note.text() == T("win.pick.failed", problem="no such list")
    window.close()
    rig.bury(window)


def test_the_list_says_what_no_choice_means(holder):
    from beantester.window.widgets.pick import PickNames
    window = PickNames(holder, "Choose", "About.", lambda: ["a.exe", "b.exe"], "Find", chosen=lambda _names: ["a.exe"],
                       none="All of them.")
    rig.until(lambda: window.names.all, rulers.wait)
    assert window.note.text() == T("win.pick.chosen", n=1)
    window._flip(window.names.index(0))
    assert window.note.text() == "All of them." and window.use.isEnabled(), "taking the last one away is a choice too"
    window._flip(window.names.index(1))
    window.search.setText("nobody")
    rig.until(lambda: not window.names.shown, rulers.wait)
    assert window.note.text() == T("win.pick.no_match"), "an empty list with no word about it"
    window.close()
    rig.bury(window)


def test_the_list_is_there_before_what_is_known_about_its_names(holder, monkeypatch):
    from beantester.window.look import program_icons
    from beantester.window.widgets.pick import PickNames
    go, asked = threading.Event(), []
    picture = QImage(16, 16, QImage.Format.Format_ARGB32)
    picture.fill(QColor("#ff0000"))

    def read(path, _side):
        asked.append(path)
        return picture if path == "a" else None
    monkeypatch.setattr(program_icons, "read", read)

    def more(names):
        go.wait(120)
        return {name: ("about it", name[0], "one.exe, two.exe" if name == "a.exe" else "") for name in names if name != "gone"}
    names = ["a.exe", "b.exe", "gone", *(f"p{at:02}.exe" for at in range(40))]
    window = PickNames(holder, "Choose", "About.", lambda: names, "Find", more=more)
    window.show()
    rig.until(lambda: window.names.all, rulers.wait)
    window.view.grab()
    assert not window.names.notes and not window.names.icons
    go.set()
    rig.until(lambda: len(window.names.icons) == len(names) - 1, rulers.wait)
    first = window.names.index(0)
    assert window.names.icons["a.exe"] is not None and window.names.icons["b.exe"] is None and "gone" not in asked
    assert "about it" in window.names.data(first, Qt.ItemDataRole.AccessibleTextRole)
    tips = [window.names.data(window.names.index(at), Qt.ItemDataRole.ToolTipRole) for at in range(2)]
    assert "one.exe, two.exe" in tips[0] and tips[1] is None
    drawn = window.view.grab(window.view.visualRect(first)).toImage()
    assert any(drawn.pixelColor(x, drawn.height() // 2) == QColor("#ff0000") for x in range(drawn.width() // 4))
    window.close()
    rig.bury(window)


def test_the_icon_of_a_program_comes_from_its_file():
    from beantester.window.look import program_icons
    picture = program_icons.read(sys.executable, 24)
    assert (picture is not None and picture.width() == 24) == sys.platform.startswith("win")
    for path in ("", "C:/no such file.exe", __file__, "\\\\server\\share\\a.exe"):
        assert program_icons.read(path, 24) is None
    for name in ("", "../../x", "a/b", "[System Process]", "no-such-icon-anywhere"):
        assert program_icons.finished(name, None, 24, 1.0) is None


def test_a_file_on_another_computer_is_not_asked_for_an_icon(monkeypatch):
    from beantester.window.look import program_icons

    def ask(path, *_more):
        raise AssertionError(path)
    monkeypatch.setattr(program_icons, "user32", lambda: SimpleNamespace(PrivateExtractIconsW=ask))
    monkeypatch.setattr(program_icons.crashlog, "quiet", lambda _area: contextlib.nullcontext())
    assert program_icons.read("\\\\server\\share\\a.exe", 24) is None
    with pytest.raises(AssertionError):                     # the stand-in does notice a question
        program_icons.read("C:/a.exe", 24)


@pytest.mark.skipif(sys.platform != "win32", reason="the icons of files are read so on Windows only")
def test_a_windows_that_reads_no_icons_keeps_its_windows(monkeypatch):
    """Microsoft does not promise this function to a later Windows."""
    from beantester import winenv
    from beantester.window.look import program_icons

    class Later(ctypes.WinDLL):
        def __getattr__(self, name):
            if name == "PrivateExtractIconsW":
                raise AttributeError(name)
            return super().__getattr__(name)
    noted = []
    monkeypatch.setattr(ctypes, "WinDLL", Later)
    monkeypatch.setattr(winenv, "_USER32", [None])
    monkeypatch.setattr(winenv.crashlog, "note", lambda *said, **_more: noted.append(said))
    assert winenv.user32() is not None and winenv.user32().MessageBoxW.argtypes
    assert program_icons.read(sys.executable, 24) is None and noted == []


def test_a_copied_name_cannot_arrive_as_a_formula(holder):
    copied = []
    table = put(holder, tables_widget.DataTable(COLUMNS, lambda text, *_: copied.append(text) or True), wide=500)
    table.put([{"n": 1, "at": '=HYPERLINK("http://x")', "ms": 1}, {"n": 2, "at": "app.exe", "ms": 1}])
    table.view.selectAll()
    table.copy_rows()
    rig.until(lambda: copied, rulers.wait)
    lines = [line.split("\t") for line in copied[0].splitlines()]
    assert "'=HYPERLINK(\"http://x\")" in lines[-2] and "app.exe" in lines[-1]


def test_a_stand_in_theme_is_not_left_behind():
    """``app()`` gives the next test the first theme and sizes again."""
    out = rig.app()
    theme.set_scale(out, 1.5, 1.0)
    theme.choose(out, "light")
    rig.app()
    assert (theme.interface, theme.chosen) == (1.0, "dark")
    assert SimpleNamespace(size=theme.size("icon")).size == 18
