"""The help of the new window, drawn into memory: F1 opens the one of the page on the screen, it fits in the least
window in every language, and what it shows is plain words.

What it says is held by ``test_window_help.py``.
"""
import webbrowser

import pytest
import window_rig as rig

rig.needs_qt()

import window_rulers as rulers  # noqa: E402
from PySide6.QtCore import Qt, QTimer  # noqa: E402
from PySide6.QtGui import QFontMetricsF, QTextTable  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from beantester.gui import links  # noqa: E402
from beantester.i18n import T, language_codes, set_language  # noqa: E402
from beantester.window.core import help as helps  # noqa: E402
from beantester.window.core.pages import FOOTER, HIDDEN, PAGES, PLACES  # noqa: E402
from beantester.window.look.theme import theme  # noqa: E402
from beantester.window.widgets.ask import Explain  # noqa: E402
from beantester.window.widgets.reading import Reading  # noqa: E402

SMALLEST = (800, 480)


@pytest.fixture
def window(tmp_path):
    with rig.shown(tmp_path) as made:
        yield made


def read(window, press, look=lambda page: None):
    """Presses, looks at the help that opens and closes it as a person does: (its title, its words)."""
    seen, waits = [], QTimer(window, interval=1)

    def at_it():
        page = window.findChild(Explain)
        if page is None:
            return
        waits.stop()
        seen.append((page.windowTitle(), page.findChild(Reading).toPlainText()))
        look(page)
        QTest.keyClick(page, Qt.Key.Key_Escape)
    waits.timeout.connect(at_it)
    waits.start()
    press()
    waits.stop()
    rulers.wait(5)
    assert window.findChild(Explain) is None, "a help that stays would be there for ever"
    return seen[0]


def f1(window):
    window.activateWindow()
    rulers.wait()                   # a shortcut is for the window in front
    QTest.keyClick(window, Qt.Key.Key_F1)


def test_f1_and_the_question_mark_open_the_help_of_the_page_on_the_screen(window):
    said = {}
    for page in (*PLACES, *FOOTER, *HIDDEN, PAGES["tools.ping"], PAGES["tools.nat"]):
        window.program.go(page.id)
        rulers.wait()
        title, words = said[page.id] = read(window, lambda: f1(window))
        assert T(page.title) in title and T("win.key.help") in words
        mark = window.pages[page.id][1].whole[0][1]
        assert mark.accessibleName() == T("win.help.tip")
        assert read(window, mark.click) == (title, words)
    assert len({words for _title, words in said.values()}) == len(said), "one text for two pages"


def test_f1_answers_while_a_person_types(window):
    """That is when the question comes. No field takes the key for itself."""
    window.program.go("tools.portscan")
    rulers.wait()
    window.pages["tools.portscan"][0].asks.fields["ports"].setFocus()
    assert T(PAGES["tools.portscan"].title) in read(window, lambda: f1(window))[0]


def faults_of(page):
    """The words go on below each other. To the side nothing may go out."""
    side = page.findChild(Reading).horizontalScrollBar().maximum()
    return rulers.faults(page) + ([f"wider than its window by {side}"] if side else [])


def test_the_help_fits_in_every_language(tmp_path):
    with rig.shown(tmp_path, SMALLEST) as window:
        wrong = {}
        for code in language_codes():
            set_language(code)
            for page in ("simulation", "connections", "tools", "tools.portscan", "tools.nat"):
                title, what = helps.opened(window.program, page)
                made = Explain(window, title, **what)
                made.show()
                rulers.wait()
                wrong[code, page] = faults_of(made)
                made.reject()
                made.deleteLater()
        set_language("en")
        assert {name: found for name, found in wrong.items() if found} == {}


@pytest.mark.parametrize("interface, text", [(80, 90), (200, 150)])
def test_the_help_fits_at_other_sizes(window, interface, text):
    window.program.prefs.put("interface_size", interface)
    window.program.prefs.put("text_size", text)
    rulers.wait()
    title, what = helps.opened(window.program, "tools.nat")
    made = Explain(window, title, **what)
    made.show()
    rulers.wait()
    assert faults_of(made) == []


def test_a_browser_that_does_not_open_leaves_the_address_to_copy(window, monkeypatch):
    opened = []
    monkeypatch.setattr(webbrowser, "open_new_tab", lambda url: opened.append(url) or len(opened) > 1)
    monkeypatch.setattr(links, "running_as_root", lambda: False)

    def press(page):
        assert not page.trouble.isVisible() and opened == []
        page.more.click()
        assert page.trouble.isVisible() and helps.guide("simulation").url in page.trouble.text()
        assert page.trouble.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByMouse
        rulers.wait()
        assert faults_of(page) == []
        page.more.click()
        assert not page.trouble.isVisible(), "the second press worked"
    window.program.go("simulation")
    read(window, lambda: f1(window), press)
    assert opened == [helps.guide("simulation").url] * 2


# -- how words are drawn ------------------------------------------------------------------------------------------------- #
def blocks(view):
    block, out = view.document().begin(), []
    while block.isValid():
        out.append(block)
        block = block.next()
    return out


def test_a_text_is_never_markup():
    rig.app()
    view = Reading("<b>bold</b> <img src='http://example.invalid/a.png'> &amp;")
    assert view.toPlainText() == "<b>bold</b> <img src='http://example.invalid/a.png'> &amp;"
    view.put("a", [("<h1>x</h1>", [("<i>F1</i>", "<a href='x'>y</a>")])])
    assert "<i>F1</i>" in view.toPlainText() and "<a href='x'>" in view.toPlainText()


def test_what_stands_further_to_the_right_in_a_text_stands_there_on_the_screen():
    rig.app()
    view = Reading("One\n\n    a step\n        two steps\n    10.0.0.0/8      with columns")
    lines = blocks(view)            # they are of its document, so it has to stay
    step = theme.size("space_l")
    assert [line.blockFormat().leftMargin() for line in lines] == [0, 0, step, 2 * step, step]
    assert [line.text() for line in lines][2:4] == ["a step", "two steps"]
    assert lines[1].blockFormat().lineHeight() < theme.size("space_xl"), "a line of nothing is lower than one with words"
    letters = [QFontMetricsF(line.begin().fragment().charFormat().font()) for line in lines if line.text()]
    assert [one.horizontalAdvance("iii") == one.horizontalAdvance("mmm") for one in letters] == [False, False, False, True]


def test_the_number_of_a_step_stands_alone_at_the_left():
    rig.app()
    view = Reading("1. " + "a long step " * 20 + "\n12. another\n3.5 of them\n    2. inside")
    how = [line.blockFormat() for line in blocks(view)]
    assert [one.leftMargin() + one.textIndent() for one in how] == [0, 0, 0, theme.size("space_l")]
    assert how[0].leftMargin() < how[1].leftMargin() and how[2].leftMargin() == 0, "3.5 is no step"
    view.resize(300, 300)
    view.show()
    rulers.wait()
    first = blocks(view)[0].layout()
    assert first.lineCount() > 1 and first.lineAt(1).x() > first.lineAt(0).x()


def test_the_shortcuts_stand_in_two_columns():
    rig.app()
    view = Reading()
    view.put("Text", [("Keys", [("F1", "Help"), ("Ctrl+F", "Search")])])
    tables = [one for one in view.document().rootFrame().childFrames() if isinstance(one, QTextTable)]
    assert [(one.rows(), one.columns()) for one in tables] == [(2, 2)]
    assert tables[0].cellAt(1, 0).firstCursorPosition().block().text() == "Ctrl+F"
    view.put("Other words")
    assert view.toPlainText() == "Other words"
