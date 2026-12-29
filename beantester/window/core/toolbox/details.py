"""One thing at length, a line for each fact: the adapters and the connections of TCP health are shown so."""
from ....gui import field_actions
from ....i18n import T
from ....nettools.adapters import Words
from ..specs import Table
from .base import column


def say(part):
    """``Words`` in the language of the window, anything else as it is."""
    if isinstance(part, Words):
        return T(part.key, code=part.code)
    return "" if part is None else str(part)


def tables_in_words(tables):
    """"TCP IPv6, UDP IPv4": which lists of the system, from [(protocol, 4 or 6)]."""
    return ", ".join(T("tools.portcheck.table_name", proto=proto.upper(), family=f"IPv{version}")
                     for proto, version in tables)


def details_table(tool_id, table_id, empty_text, ink):
    """A table of ``nettools.adapters.Detail``. In the order they come: they are read like a page."""
    return Table(
        table_id, f"tools.{tool_id}.tab", (
            column(tool_id, "item", lambda one: say(one.item), 180),
            column(tool_id, "value", lambda one: say(one.value), 210),
            column(tool_id, "note", lambda one: ", ".join(map(say, one.note)), 130)),
        row_key=lambda one: one.key, ink=ink, fills="value", sorts=False, empty_title="win.tool.empty", empty_text=empty_text)


def limit_lines(program, address, logged):
    """Only this address is affected from now on. The port that a person set stays."""
    return [(T("tools.adapters.limit"), (lambda: field_actions.fill_field(program.app, "dst_ip", address, logged))
             if address and not program.form.locked("dst_ip") else None)]
