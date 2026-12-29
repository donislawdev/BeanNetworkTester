"""Every page of the window, in the order a person meets them."""
from ...gui.links import DONATE, GITHUB
from .specs import Page

PLACES = (
    Page("simulation", "win.page.simulation", "win.page.simulation_about", "sliders", "simulation:SimulationPage"),
    Page("live", "win.page.live", "win.page.live_about", "chart", "live:LivePage", shows_session=True),
    Page("connections", "app.tabs.connections", "win.page.connections_about", "nodes",
         "connections:ConnectionsPage"),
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
PAGES = {page.id: page for page in (*PLACES, *FOOTER, *HIDDEN)}
