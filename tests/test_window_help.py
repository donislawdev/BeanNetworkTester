"""The help of the new window (F1 and the question mark at a title), without a screen: every page has words in every
language, the shortcuts are the ones that work now, and the guide on the website is the right one.

What it looks like is held by ``test_window_help_drawn.py``.
"""
import json
import os
import re
import sys
import webbrowser

import pytest
import window_rig as rig
from fakes import ROOT

from beantester import hotkeys
from beantester.appinfo import SITE_URL
from beantester.gui import links
from beantester.i18n import T, language_codes, set_language
from beantester.tool_registry import TOOL_BY_ID
from beantester.window.core import help as helps
from beantester.window.core.guide_paths import PATHS
from beantester.window.core.keys import FIXED, OPENS
from beantester.window.core.pages import PAGES, PLACES, tool_of, tool_page

sys.path.insert(0, os.path.join(ROOT, "tools"))
import window_guides  # noqa: E402


@pytest.fixture
def program(tmp_path):
    set_language("en")
    with rig.running(tmp_path) as made:
        yield made
        made.tools.closing()
    set_language("en")


def lacking(program):
    """The pages whose help is missing a text, or shows the place of a word instead of the word."""
    wrong = []
    for page in PAGES:
        said = helps.about(program, page)
        if len(said) < 20 or re.search("[{}]|(^|[ \n\"])(win|tools|buttons|app)[.][a-z_.]+", said):
            wrong.append((page, said[:60]))
    return wrong


def test_every_page_has_its_help_in_every_language(program):
    wrong = {}
    for code in language_codes():
        set_language(code)
        wrong[code] = lacking(program)
    assert {code: found for code, found in wrong.items() if found} == {}


def test_a_help_that_is_missing_would_be_found(program, monkeypatch):
    monkeypatch.setattr(helps, "T", lambda key, **_words: key)
    assert len(lacking(program)) == len(PAGES)
    monkeypatch.setattr(helps, "T", lambda key, **_words: "A sentence with {start} in it, and long enough.")
    assert len(lacking(program)) == len(PAGES)


def test_a_tool_that_cannot_be_opened_still_says_what_it_is_for(program, monkeypatch):
    def broken(_tool):
        raise ImportError("a file is missing")
    monkeypatch.setattr(program.tools, "state", broken)
    assert helps.about(program, tool_page("ping")) == T("tools.ping.help_body")


def test_a_tool_called_like_a_page_does_not_take_its_help(program, monkeypatch):
    monkeypatch.setitem(TOOL_BY_ID, "live", TOOL_BY_ID["ping"])
    assert tool_of("live") is None and tool_of(tool_page("live")) is TOOL_BY_ID["ping"]
    assert helps.about(program, "live").startswith(T("win.help.live")[:20])


def test_a_button_is_called_in_the_help_what_is_written_on_it(program):
    """Every name a text borrows is used, and in every language the whole text holds the words of that button."""
    for code in language_codes():
        set_language(code)
        said = "\n".join(helps.about(program, page) for page in PAGES)
        absent = [name for name, key in helps.BORROWS.items() if helps.bare(T(key)) not in said]
        assert absent == [], code


def test_the_shortcuts_are_the_ones_that_work_now(program):
    start, clock = (hotkeys.pref_key(name) for name in ("start_stop", "countdown_window"))
    first = dict(helps.shortcuts(program))
    assert first["F1"] == T("win.key.help")
    assert {one.keys[0] for one in FIXED if one.does} < set(first)
    pages = first[f"Ctrl+1 - {len(OPENS)}"]
    assert all(T(page.title) in pages for page in OPENS.values()), "one line for all of them"
    assert "Ctrl+Shift+K" not in first, "the page for the people who build the window"
    program.prefs.put(start, "Ctrl+Shift+B")
    program.prefs.put(clock, "")
    now = helps.shortcuts(program)
    said = dict(now)
    assert len(said) == len(now) and "" not in said, "every key once, and nothing without one"
    assert said["Ctrl+Shift+B"] == T("win.keys.start_stop") and T("win.keys.clock") not in said.values()
    program.prefs.put(clock, "Ctrl+2")
    said = dict(helps.shortcuts(program))
    assert said["Ctrl+2"] == T("win.keys.clock") and {"Ctrl+1", "Ctrl+3"} < set(said), "one of them does something else"


def test_keys_a_person_took_for_something_else_are_listed_once(program):
    """A file of an older version can hold keys that the window has used for itself since. The person's own win."""
    program.prefs.put(hotkeys.pref_key("clear_log"), "F1")
    said = [does for keys, does in helps.shortcuts(program) if keys == "F1"]
    assert len(said) == 1 and said != [T("win.key.help")]


# -- the guide on the website ---------------------------------------------------------------------------------------- #
def test_the_addresses_are_the_ones_of_the_website():
    """The slugs are written by hand in ``site/``. A guide that moved there would open an empty page from here."""
    wanted = set(helps.GUIDES.values()) | {helps.FIRST}
    with open(os.path.join(ROOT, window_guides.MODULE), encoding="utf-8", newline="") as file:
        now = file.read()
    assert now == window_guides.text(ROOT, wanted), "run python tools/window_guides.py"
    assert window_guides.main(["--check"]) == 0
    assert set(PATHS) == wanted
    with open(os.path.join(ROOT, "site", "site.json"), encoding="utf-8") as file:
        assert json.load(file)["base_url"].rstrip("/") == SITE_URL
    assert {page: set(language_codes()) - set(paths) for page, paths in PATHS.items() if set(language_codes()) - set(paths)} == {}


def test_a_guide_that_moved_is_noticed(monkeypatch, capsys):
    real = window_guides.paths
    monkeypatch.setattr(window_guides, "paths", lambda root: {
        page: {code: f"{path}-moved" for code, path in found.items()} for page, found in real(root).items()})
    assert window_guides.main(["--check"]) == 1
    assert "out of date" in capsys.readouterr().err


def test_a_page_leads_to_its_guide_in_the_language_of_the_window(program):
    urls = {}
    for code in ("en", "pl", "zh-Hant"):
        set_language(code)
        urls[code] = {page: helps.guide(page).url for page in PAGES}
        assert all(url.startswith(f"{SITE_URL}/") and url.endswith("/") and "//" not in url[8:] for url in urls[code].values())
    assert urls["en"]["settings"] == f"{SITE_URL}/", "a page without a guide of its own leads to the first page"
    assert urls["en"]["tools.ping"] == f"{SITE_URL}/{PATHS['ping']['en']}/"
    assert urls["pl"]["tools.ping"] == f"{SITE_URL}/{PATHS['ping']['pl']}/" != urls["en"]["tools.ping"]
    assert "/zh-hant/" in urls["zh-Hant"]["tools.ping"]


def test_the_help_opens_nothing_by_itself(program, monkeypatch):
    """The browser is started by a press on the button. Looking at the help asks nobody anything."""
    opened = []
    monkeypatch.setattr(webbrowser, "open_new_tab", lambda url: opened.append(url) or True)
    monkeypatch.setattr(links, "running_as_root", lambda: False)
    for page in PLACES:
        _title, what = helps.opened(program, page.id)
        assert opened == []
        words, tip, press = what["link"]
        assert words == T("win.help.guide") and helps.guide(page.id).url in tip
        assert press() == ""
        assert opened == [helps.guide(page.id).url]
        opened.clear()


@pytest.mark.parametrize("root, answer", [(False, False), (True, True)])
def test_a_browser_that_does_not_open_leaves_the_address(program, monkeypatch, root, answer):
    """As root none is started at all: it would run as root on the desktop of the person."""
    opened = []
    monkeypatch.setattr(webbrowser, "open_new_tab", lambda url: opened.append(url) or answer)
    monkeypatch.setattr(links, "running_as_root", lambda: root)
    said = program.follow(helps.guide("live"))
    program.settle()
    assert helps.guide("live").url in said and bool(opened) != root
    assert any(said in line for _time, line in program.log.lines), "the log can be read after the help is closed"
