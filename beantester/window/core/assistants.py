"""AI assistant apps on this computer: what they may do here, and how to tell one about this program."""
from ...gui import assistant_link
from ...i18n import T
from ...mcp import connect, gate

LEVELS = (gate.READ, gate.ACT)


def allow(program, level, on):
    """Turns a permission on or off. Returns why that was not kept, "" = it was.

    The assistants' side reads the settings file, so what counts is what the file says afterwards."""
    prefs = program.prefs
    wanted = {level: on}
    if level == gate.READ and not on:
        wanted[gate.ACT] = False            # it means nothing without the first one
    prefs.put_all(wanted)                   # in one write: half of it kept would be a permission nobody gave
    levels = gate.read_levels(program.ui.path)
    seen = {gate.READ: levels.read, gate.ACT: levels.act}
    kept = all(seen[key] == value for key, value in wanted.items())
    for key, value in seen.items():
        prefs.show(key, value)
    assistant_link.sync(program.app)
    return "" if kept else T("prefs.mcp_not_saved", problem=levels.problem or program.ui.problem or program.ui.path)


def reach(program):
    """Can an assistant run its tests in this window now, and if not, why. "" = it was not allowed to."""
    return assistant_link.card_text(program.app)


def apps():
    """[(id, name)] of the apps this program knows how to be added to."""
    return [(client.id, client.name or T("prefs.mcp_other")) for client in connect.CLIENTS]


def how_to_add(app_id):
    """(the text to add, where it goes)."""
    return connect.snippet(app_id, connect.server_argv()), T(connect.BY_ID[app_id].where)
