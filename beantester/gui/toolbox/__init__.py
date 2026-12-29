"""The Tools tab's registry: which panel shows each tool of ``beantester/tool_registry.py``.

The Tools PAGE (``gui/pages/toolbox.py``) is a renderer of these tables, the way the
main notebook renders ``pages.PAGES``: one tab per GROUP, and in each group one tab
per tool, in the registry's order. Everything that walks the tabs reads them from
here: the page, the GUI render check in CI (``tools/ci_gui_render.py::surfaces``,
through the page's ``SUBPAGES``), the smoke test and ``tests/test_toolbox.py``. What a
tool IS - its group, whether it sends, what it needs - is said once, in the registry,
which the new window reads too.

The ``id`` is stored in ``ui.json`` (the tab that was open). The ORDER is free to
change: the remembered tab is found by id, never by position. A group is never
stored: the page finds it from the tool, so moving a tool to another group changes no
file a person has on disk.

One row of tool tabs held seven, on the narrower sub-tabs (``Sub.TNotebook`` in
``gui/theme.py``): in Polish on Linux it asked 678 px of 728 with Noto Sans and about
704 with DejaVu Sans (2026-10-26, a 760 px window, which is also the narrowest it
gets), and ``tools/ci_gui_render.py`` fails on a row of tabs that does not fit. Hence
the groups.

``sends`` has three readers. The page puts the tool's own sentence of what it sends
(``tools.<id>.sends``) above it. ``tests/test_no_telemetry.py`` holds the README
promise to it: the tools marked here are the ones whose code may send, and the
promise names each of them. And ``stop_sending`` stops each of them when the window
closes, through the panel class's ``stop_window(app)``.

``needs`` is the capability (``beantester/capabilities.py``) a tool cannot work
without. Its reader is the page, which builds the tool's panel only where the system
offers it and the shared "not available on this system" panel everywhere else - so a
panel never asks the question itself. ``tests/test_capabilities.py`` checks each name
against the capabilities and each tool against the system modules its logic imports.
"""
from typing import NamedTuple

from ... import tool_registry
from ...tool_registry import COMPUTER, HOME, NETWORK, PROGRAM
from .adapters import AdaptersPanel
from .compare import ComparePanel
from .devices import DevicesPanel
from .diagnostics import DiagnosticsPanel
from .exprtest import ExprTestPanel
from .loadlag import LoadLagPanel
from .nat import NatPanel
from .ping import PingPanel
from .portcheck import PortCheckPanel
from .portscan import PortScanPanel
from .sockets import SocketsPanel
from .tcphealth import TcpHealthPanel
from .trouble import TroublePanel


class Group(NamedTuple):
    id: str             # stable within the code; never stored
    label: str          # i18n key of the group's tab


GROUPS = tuple(Group(group.id, group.title) for group in tool_registry.GROUPS)


class Tool(NamedTuple):
    id: str             # stable: ui.json and the i18n prefix tools.<id>.*
    label: str          # i18n key of the sub-tab
    factory: type       # the panel class: factory(app, parent) -> .frame
    group: str          # a GROUPS id; no default (see the module's docstring)
    sends: bool = False  # puts something on the network (see the module's docstring)
    needs: str = ""     # a capability (beantester/capabilities.py); "" = works everywhere


PANELS = {panel.ID: panel for panel in (
    PingPanel, NatPanel, PortScanPanel, DevicesPanel, TroublePanel, LoadLagPanel, ComparePanel, SocketsPanel,
    TcpHealthPanel, PortCheckPanel, AdaptersPanel, ExprTestPanel, DiagnosticsPanel)}
TOOLS = tuple(Tool(tool.id, tool.title, PANELS[tool.id], tool.group, tool.sends, tool.needs)
              for tool in tool_registry.TOOLS)

TOOL_BY_ID = {tool.id: tool for tool in TOOLS}


def tools_in(group_id, tools=None):
    """The tools of one group, in the registry's order."""
    return tuple(tool for tool in (TOOLS if tools is None else tools) if tool.group == group_id)


def stop_sending(app, tools=None):
    """The window is closing (``App.on_close``): every tool that sends stops now. A
    tool's run belongs to the window and its worker is a daemon thread, which lives
    until the process ends - without this, a job in the middle of a run would go on
    sending after the window is gone."""
    for tool in TOOLS if tools is None else tools:
        if tool.sends:
            tool.factory.stop_window(app)


__all__ = ["COMPUTER", "GROUPS", "Group", "HOME", "NETWORK", "PROGRAM", "TOOLS", "TOOL_BY_ID",
           "Tool", "stop_sending", "tools_in"]
