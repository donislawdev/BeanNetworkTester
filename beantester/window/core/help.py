"""The help of a page: the same words behind the question mark at its title and under F1.

What a page is for, then the shortcuts, then the way to the guide on the website. The words are in the program,
so they are there without the internet too, and the browser is opened by a press on the button only.
"""
from ... import crashlog, hotkeys
from ...appinfo import SITE_URL
from ...gui.links import Page
from ...i18n import T, current_language
from ..words import bare
from .guide_paths import PATHS
from .keys import FIXED, OPENS, chord, name, own
from .pages import HIDDEN, PAGES, tool_of, tool_page

# Which guide of the website (its id in ``site/pages``) tells more about a page. The others: the first page.
FIRST = "home"
OF_TOOLS = {"ping": "ping", "nat": "nat", "portscan": "port-scanner", "sockets": "ports", "portcheck": "ports",
            "exprtest": "syntax", "diagnostics": "faq"}
GUIDES = {"simulation": "reference", "live": "stats", "connections": "stats", "about": "faq",
          **{tool_page(tool): guide for tool, guide in OF_TOOLS.items()}}
# What a text borrows from the window, so that a button is called there what is written on it, in every language.
BORROWS = {"start": "win.bar.start", "stop": "win.bar.stop", "apply": "buttons.apply", "network": "win.tab.network",
           "target": "win.tab.target", "block": "win.tab.block", "session": "app.subtabs.session",
           "summary": "win.tab.summary", "now": "win.live.now", "lost": "win.live.lost", "events": "app.subtabs.events",
           "mark": "buttons.mark_bug", "reset": "win.card.reset_now", "columns": "win.table.columns",
           "freeze": "win.conn.freeze", "simulation": "win.page.simulation", "general": "win.set.general",
           "keys": "win.set.keys", "assistants": "prefs.group_assistants", "running": "win.tile.running",
           "tools": "app.tabs.tools", "diagnostics": "tools.diagnostics.tab", "sends": "win.about.sends_what"}


def about(program, page_id):
    """What the page is for and how it is used."""
    tool = tool_of(page_id)
    if PAGES[page_id] in HIDDEN:
        return T(PAGES[page_id].about)
    if tool is None:
        return T(f"win.help.{page_id}", **{word: bare(T(key)) for word, key in BORROWS.items()})
    keys = (f"tools.{tool.id}.help_body",)
    if not program.tools.missing(tool.id):
        with crashlog.quiet("window.help"):         # a tool that cannot be opened still says what it is for
            keys = program.tools.state(tool.id).help()
    return "\n\n".join(map(T, keys))


def shortcuts(program):
    """[(keys, what they do)] of this window as they are now, in the order they are needed."""
    chosen = [(chord(program, action.id), name(hotkeys.pref_key(action.id))) for action in hotkeys.WINDOW_ACTIONS]
    fixed = [(one.keys[0], T(one.does)) for one in FIXED if one.does]
    opens = [(keys, T("win.keys.opens", page=T(page.title))) for keys, page in OPENS.items()]
    taken = own(program)
    return [line for line in chosen if line[0]] + [line for line in (*fixed, *opens) if line[0] not in taken]


def guide(page_id):
    """The guide on the website in the language of the window, for ``links.open_page``."""
    paths = PATHS[GUIDES.get(page_id, FIRST)]
    url = f"{SITE_URL}/{paths.get(current_language(), paths['en'])}".rstrip("/") + "/"
    return Page(url, "win.help.guide", "win.help.guide_tip", "win.help.opened", "")


def opened(program, page_id):
    """What the help window of a page shows: its title and the rest of what ``widgets/ask.Explain`` takes."""
    page = guide(page_id)
    return T(PAGES[page_id].title), {
        "text": about(program, page_id), "parts": [(T("win.set.keys"), shortcuts(program))],
        "link": (T(page.label), T(page.tip, address=page.url), lambda: program.follow(page))}
