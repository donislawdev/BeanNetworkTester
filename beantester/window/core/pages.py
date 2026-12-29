"""Every page of the window, in the order a person meets them."""
from ...gui.links import DONATE, GITHUB
from ...tool_registry import TOOL_BY_ID, TOOLS
from .specs import Page

LISTED = "tools"                  # the page that lists the tools

PLACES = (
    Page("simulation", "win.page.simulation", "win.page.simulation_about", "sliders", "simulation:SimulationPage"),
    Page("live", "win.page.live", "win.page.live_about", "chart", "live:LivePage", shows_session=True),
    Page("connections", "app.tabs.connections", "win.page.connections_about", "nodes",
         "connections:ConnectionsPage"),
    Page(LISTED, "app.tabs.tools", "win.page.tools_about", "tool", "tools:ToolsPage", False,
         back="win.tool.all"),
)
FOOTER = (
    Page("settings", "buttons.settings", "win.page.settings_about", "gear", "settings:SettingsPage", False),
    Page("about", "buttons.about", "win.page.about_about", "info", "about:AboutPage", False),
)
# opened by a shortcut only: every part of the window in every state, for the people who build it
HIDDEN = (Page("catalogue", "win.page.catalogue", "win.page.catalogue_about", "columns",
               "catalogue:CataloguePage", False),)
# (the web page, its icon, the role of its colour), between the places and the footer
LINKS = ((DONATE, "heart", "give"), (GITHUB, "code", "text_soft"))


def tool_page(tool_id):
    """The id of the page of one tool."""
    return f"{LISTED}.{tool_id}"


def tool_of(page_id):
    """The tool whose page this is, or None."""
    under, _dot, tool_id = page_id.partition(".")
    return TOOL_BY_ID.get(tool_id) if under == LISTED else None


TOOL_PAGES = tuple(Page(tool_page(tool.id), tool.title, tool.about, tool.icon, "toolbox:open_tool", False, under=LISTED)
                   for tool in TOOLS)
PAGES = {page.id: page for page in (*PLACES, *FOOTER, *HIDDEN, *TOOL_PAGES)}


def place_of(page_id):
    """The place of the rail a page belongs to: its own, or the one it was opened from."""
    return PAGES[page_id].under or page_id
