"""Every table's column layout, kept in ui.json between runs.

One key, ``tables``, with an entry per table a person has arranged::

    {"connections": {"order": ["proc", "remote_ip", ...], "hidden": ["pid"],
                     "shown": ["speed"], "widths": {"proc": 180}}}

What an entry may hold and how a broken one is read is ``widgets/columns.py``; this file
only carries it between a table and the store. The table's id is written into people's
files, so it is a contract: it never changes, even when the tool it belongs to is renamed.
"""
from .widgets.columns import as_saved, read_layout

KEY = "tables"
# What the versions before arranged tables kept for Connections, the only one with a choice then.
# Read once (``pages/conns.py``) and left in the file: an older version opened later
# still finds the layout it knows.
BEFORE_TABLES = ("conn_columns", "conn_columns_known")


def remember(app, table_id, table, hidden_before=None):
    """Arrange ``table`` as it was left, and keep whatever the person changes from now on.

    Asked right after the table is built and its words have had their room, before anything
    is shown. ``hidden_before`` is what an older version's file hid, for a table that has
    no entry of its own yet.
    """
    saved = app.ui.get(KEY)
    entry = saved.get(table_id)
    if entry is None and hidden_before:
        entry = {"hidden": list(hidden_before)}
    header = table.header
    header.set_layout(read_layout(entry, table.columns, header.off))

    def keep():
        # A NEW dict each time: the stored one may be the default the next start reads.
        app.ui.set(KEY, {**app.ui.get(KEY), table_id: as_saved(
            header.layout(), table.columns, header.off)})

    header.on_change = keep


def forget(ui):
    """"Reset window layout": every table as it comes, an older version's choice too."""
    ui.set(KEY, {})
    for key in BEFORE_TABLES:
        ui.data.pop(key, None)
