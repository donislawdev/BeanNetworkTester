"""The help of the new window, drawn into memory: F1 opens the one of the page on the screen, it fits in the least
window in every language, and what it shows is plain words.

What it says is held by ``test_window_help.py``.
"""
import webbrowser

import pytest
import window_rig as rig

rig.needs_qt()

import window_rulers as rulers  # noqa: E402
from PySide6.QtCore import QPoint, QPointF, Qt, QTimer  # noqa: E402
from PySide6.QtGui import QFontMetricsF  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QLabel  # noqa: E402

from beantester.gui import links  # noqa: E402
from beantester.i18n import T, language_codes, set_language  # noqa: E402
from beantester.window.core import help as helps  # noqa: E402
from beantester.window.core.pages import FOOTER, HIDDEN, PAGES, PLACES  # noqa: E402
from beantester.window.look.theme import theme  # noqa: E402
from beantester.window.widgets.base import px  # noqa: E402
from beantester.window.widgets.ask import Explain  # noqa: E402
from beantester.window.widgets.keycaps import KeyCaps, KeyLines  # noqa: E402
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
        keys = [one.text() for one in page.findChild(KeyLines).findChildren(QLabel)]
        seen.append((page.about, "\n".join([page.findChild(Reading).toPlainText(), *keys])))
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
    view = Reading("a [<i>name</i>] b", named=("[", "]"))
    assert view.toPlainText() == "a <i>name</i> b"
    lines = KeyLines([("F1", "<a href='x'>y</a>")])
    assert [one.textFormat() for one in lines.findChildren(QLabel)] == [Qt.TextFormat.PlainText]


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
    assert how[0].leftMargin() == how[1].leftMargin() > 0 and how[2].leftMargin() == 0, "3.5 is no step"
    assert view.toPlainText().startswith("1. a long") and "12. another" in view.toPlainText(), "it can be copied"
    view.resize(300, 300)
    view.show()
    rulers.wait()
    first = blocks(view)[0].layout()
    assert first.lineCount() > 1 and first.lineAt(1).x() > first.lineAt(0).x()
    words = first.lineAt(0).cursorToX(3)
    begins = words[0] if isinstance(words, tuple) else words
    assert abs(begins - first.lineAt(1).x()) <= 1, "the words of every line begin at one place"


@pytest.mark.parametrize("chord, keys", [("F1", ["F1"]), ("Ctrl+Shift+F", ["Ctrl", "Shift", "F"]), ("Ctrl++", ["Ctrl", "+"]),
                                         ("Ctrl+-", ["Ctrl", "-"]), ("Ctrl+1 - 4", ["Ctrl", "1 - 4"]), ("+", ["+"])])
def test_every_key_of_a_shortcut_is_drawn_apart(chord, keys):
    rig.app()
    caps = KeyCaps(chord)
    assert caps.keys == keys and caps.accessibleName() == chord
    caps.resize(caps.sizeHint())
    picture, begins = caps.grab().toImage(), 0
    scale, ink = picture.devicePixelRatio(), theme.color("text").lightness() - 40
    for wide in caps.widths():
        inside = range(int((begins + 3) * scale), int((begins + wide - 3) * scale))
        assert any(picture.pixelColor(x, y).lightness() > ink for x in inside
                   for y in range(int(3 * scale), int(picture.height() - 3 * scale))), "an empty key says nothing"
        begins += wide + px("space_xs")
    assert begins - px("space_xs") == caps.width()


def test_what_the_shortcuts_do_begins_at_one_place():
    rig.app()
    lines = KeyLines([("F1", "Help"), ("Ctrl+Shift+PageDown", "Something longer")])
    lines.show()
    rulers.wait()
    assert len({one.x() for one in lines.findChildren(QLabel)}) == 1
    rig.bury(lines)


def test_the_name_of_a_button_stands_out_and_loses_its_quotation_marks(window):
    for code in language_codes():
        set_language(code)
        for page in ("simulation", "live", "connections", "tools", "settings", "about"):
            text = helps.about(window.program, page)
            for sign in helps.NAMED:
                assert text.count(sign) == text.count(helps.NAMED[0]) > 0, (code, page)
            around = [text[at - 1] for at, one in enumerate(text) if at and one == helps.NAMED[0]]
            around += [text[at + 1] for at, one in enumerate(text[:-1]) if one == helps.NAMED[1]]
            assert not set(around) & set("\"\N{LEFT DOUBLE QUOTATION MARK}\N{RIGHT DOUBLE QUOTATION MARK}"
                                         "\N{DOUBLE LOW-9 QUOTATION MARK}\N{LEFT CORNER BRACKET}\N{RIGHT CORNER BRACKET}"
                                         "\N{LEFT-POINTING DOUBLE ANGLE QUOTATION MARK}"
                                         "\N{RIGHT-POINTING DOUBLE ANGLE QUOTATION MARK}"), (code, page)
    set_language("en")
    view = Reading("Press <Start> now", named=("<", ">"))
    parts = blocks(view)[0].begin()
    drawn = []
    while not parts.atEnd():
        drawn.append((parts.fragment().text(), parts.fragment().charFormat().fontWeight() > 500))
        parts += 1
    assert drawn == [("Press ", False), ("Start", True), (" now", False)]


def test_the_words_of_the_help_have_no_scroll_bar_when_all_of_them_are_seen(window):
    """A tester took a bar beside the whole text for a sign that more of it was hidden below."""
    seen = []

    def look(page):
        rulers.wait()               # the bar came with the second layout, after the window was shown
        words, bar = page.findChild(Reading), page.findChild(Reading).verticalScrollBar()
        seen.append((bar.isVisible(), words.height() >= words.height_at(words.viewport().width())))

    for page in ("simulation", "live"):
        window.program.go(page)
        read(window, window.help, look)
    assert seen == [(False, True)] * 2


@pytest.mark.parametrize("beside", [None, ("Keys", [("F1", "Help")])])
def test_a_page_of_help_scrolls_by_the_wheel_and_by_the_keys(window, beside):
    """With the shortcuts beside the words both scroll together, and the words must not keep the wheel to themselves."""
    made = Explain(window, "A", "A line of words.\n\n" * 60, keys=beside)
    made.show()
    made.resize(made.width(), px("dialog_height") // 2)
    made.activateWindow()
    rulers.wait(20)
    bar, seen = made.main.verticalScrollBar(), []
    # as from the system: a wheel event that is only sent to a widget goes to nobody above it
    over = made.view.viewport().mapTo(made, QPoint(20, 20))
    for act in (lambda: QTest.wheelEvent(made.windowHandle(), QPointF(over), QPoint(0, -120)),
                lambda: QTest.keyClick(made.view, Qt.Key.Key_PageDown),
                lambda: QTest.keyClick(made.view, Qt.Key.Key_Down)):
        bar.setValue(0)
        act()
        rulers.wait(5)
        seen.append(bar.value())
    assert min(seen) > 0, seen
    rig.bury(made)


def test_a_page_of_help_is_as_high_as_its_words_need(window):
    short, long = (Explain(window, "A", text) for text in ("One line.", "A line.\n\n" * 200))
    assert short.height() < long.height() <= window.screen().availableGeometry().height()
    for made in (short, long):
        made.show()
        rulers.wait()
    assert short.view.verticalScrollBar().maximum() == 0 and long.view.verticalScrollBar().maximum() > 0
    room = short.view.height() - short.view.height_at(short.view.viewport().width())
    assert 0 <= room <= px("facts_least"), "no empty half of a window"
    for made in (short, long):
        rig.bury(made)
