"""What Enter answers in a small window, what a column says to the pointer, and names that would hide a method of Qt.

Qt gives a small window an answer to Enter by itself: its first button. And a widget that keeps something under
the name of a Qt method takes that method away from everything that asks the widget for it.
"""
import ast
import importlib
import inspect
import pkgutil
import textwrap

import pytest
import window_rig as rig

rig.needs_qt()

import window_rulers as rulers  # noqa: E402
from PySide6.QtCore import QEvent, QPoint, Qt  # noqa: E402
from PySide6.QtGui import QHelpEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton, QTableView  # noqa: E402

from beantester import window as package  # noqa: E402
from beantester.i18n import T  # noqa: E402
from beantester.window.core.state import FOLDED_RAIL, LAYOUT  # noqa: E402
from beantester.window.pages.networks import AllNetworks  # noqa: E402
from beantester.window.widgets.ask import AskName  # noqa: E402
from beantester.window.widgets.buttons import Button  # noqa: E402
from beantester.window.widgets.floating import tips  # noqa: E402
from beantester.window.widgets.popup import Modal  # noqa: E402


# -- names --------------------------------------------------------------------------------------------- #
def hidden_methods(cls):
    """The names a class keeps something under although its Qt class has a method called so."""
    qt = [base for base in cls.__mro__ if base.__module__.startswith("PySide6")]
    tree = ast.parse(textwrap.dedent(inspect.getsource(cls)))
    kept = {node.attr for node in ast.walk(tree) if isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store)
            and isinstance(node.value, ast.Name) and node.value.id == "self"}
    return {name for name in kept if any(hasattr(base, name) for base in qt)}


def classes_of_the_window():
    for found in pkgutil.walk_packages(package.__path__, package.__name__ + "."):
        module = importlib.import_module(found.name)
        yield from (one for one in vars(module).values() if inspect.isclass(one) and one.__module__ == found.name)


class Hides(QPushButton):
    def __init__(self):
        super().__init__()
        self.text, self.words = "a", "b"


def test_no_part_of_the_window_hides_a_method_of_qt():
    assert hidden_methods(Hides) == {"text"}, "this check finds nothing"
    every = list(classes_of_the_window())
    assert len(every) > 100
    assert {one.__qualname__: hidden for one in every if (hidden := hidden_methods(one))} == {}


# -- the columns ----------------------------------------------------------------------------------------- #
def rest_on(view, column):
    """The pointer rests on the title of a column. What the balloon says then, "" without one."""
    head = view.horizontalHeader()
    view.scrollTo(view.model().index(0, column))
    at = QPoint(head.sectionViewportPosition(column) + head.sectionSize(column) // 2, head.height() // 2)
    QApplication.sendEvent(head.viewport(), QHelpEvent(QEvent.Type.ToolTip, at, head.viewport().mapToGlobal(at)))
    words = tips.balloon.words if tips.balloon is not None else ""
    tips.hide()
    return words


@pytest.mark.parametrize("page, tab", [("connections", None), ("live", 1)])
def test_the_title_of_a_column_says_what_the_column_is(tmp_path, page, tab):
    with rig.shown(tmp_path) as window:
        window.program.go(page)
        if tab is not None:
            window.pages[page][0].tabs.pick(tab)
        rulers.wait()
        views = window.pages[page][0].findChildren(QTableView)
        assert views
        for view in views:
            model = view.model()
            for column in range(model.columnCount()):
                if view.isColumnHidden(column):
                    continue
                wanted = model.headerData(column, Qt.Orientation.Horizontal, Qt.ItemDataRole.ToolTipRole) or ""
                assert rest_on(view, column) == wanted
            assert any(model.headerData(at, Qt.Orientation.Horizontal, Qt.ItemDataRole.ToolTipRole)
                       for at in range(model.columnCount()))
        assert not window.program.desk.faults


# -- Enter ------------------------------------------------------------------------------------------------- #
def opened(window):
    window.show()
    rulers.wait()
    return window


@pytest.mark.parametrize("key", [Qt.Key.Key_Return, Qt.Key.Key_Enter])
def test_enter_in_an_empty_search_chooses_no_network(tmp_path, key):
    with rig.shown(tmp_path) as window:
        form = window.program.form
        form.put("latency", "70")
        made, before = opened(AllNetworks(window, window.program)), dict(form.values)
        QTest.keyClick(made.search, key)
        rulers.wait()
        assert made.isVisible() and form.values == before, "nobody asked for a network"
        made.search.setText("satell")
        QTest.keyClick(made.search, key)
        rulers.wait()
        assert not made.isVisible() and form.values != before, "the first one that was found"
        rig.bury(made)


def test_enter_answers_only_with_the_button_a_window_names(tmp_path):
    with rig.shown(tmp_path) as window:
        pressed = []
        plain = Modal(window, "Two ways")
        for name in ("first", "second"):
            plain.box.addWidget(Button(name, on_click=lambda name=name: pressed.append(name)))
        opened(plain)
        plain.hide()
        opened(plain)            # brought back, as after it was minimised
        QTest.keyClick(plain, Qt.Key.Key_Return)
        assert pressed == [], "the first button is not an answer because it is the first"
        plain.findChildren(QPushButton)[1].setFocus(Qt.FocusReason.TabFocusReason)
        QTest.keyClick(plain.focusWidget(), Qt.Key.Key_Return)
        assert pressed == ["second"], "a person went to that one with the keyboard"
        rig.bury(plain)
        named = opened(AskName(window, "Name", "About", "Mine", lambda text: ("", "", "Save")))
        QTest.keyClick(named.field, Qt.Key.Key_Return)
        assert named.result() == 1, "its own button still answers"
        rig.bury(named)


# -- the layout as at first --------------------------------------------------------------------------------- #
def test_the_panel_opens_again_when_the_layout_is_reset(tmp_path):
    assert FOLDED_RAIL in LAYOUT
    with rig.shown(tmp_path) as window:
        window.toggle_rail()
        assert window.rail.items["live"].folded
        rig.asked_desk(window).answer = True
        window.program.forget_layout()
        rulers.wait()
        assert not window.rail.items["live"].folded and FOLDED_RAIL not in window.program.ui.data
        assert T("win.rail.fold") in window.rail.folder.toolTip()
