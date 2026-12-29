"""The pages of the tools. Most need no file here: the tables of the tool one under another. A tool whose
results stand in another way names its file with ``VIEW``."""
import importlib

from .... import crashlog
from ....i18n import T
from ...core.pages import tool_of
from .base import NotHere, ToolPage


def open_tool(window):
    """The page of the tool the program is on. One that cannot be opened says so in its place, and the
    others go on working."""
    program = window.program
    tool = tool_of(program.page)
    why = program.tools.missing(tool.id)
    if why:
        return NotHere(program, tool, why)
    try:
        own = program.tools.state(tool.id).VIEW
        page = importlib.import_module(f".{own}", __package__).View if own else ToolPage
        return page(window, tool)
    except Exception as error:
        crashlog.note(error, f"window.toolbox.{tool.id}")
        return NotHere(program, tool, T("tools.unavailable"))
