"""The details table under a tool's list: what its cells say, and its row menu.

The adapters tool brought it (T-4: item / value / note, ``nettools.adapters.Detail``),
its proxy row reused it, and TCP health has the same table under its own list - so
the words and the menu live here once, and a tool says only what is its own: the
log line "Limit to this IP address" writes.
"""
import tkinter as tk

from ...i18n import T
from ...nettools.adapters import Words
from ..field_actions import fill_field
from ..table_menu import CopyEntries, popup
from ..theme import style_menu


def say(part):
    """A cell's text: ``Words`` in the window's language, anything else as it is."""
    if isinstance(part, Words):
        return T(part.key, code=part.code)
    return "" if part is None else str(part)


def render_detail(detail):
    return (say(detail.item), say(detail.value), ", ".join(say(w) for w in detail.note))


class DetailsMenu:
    """Copying, and "Limit to this IP address", on a details table's row."""

    LIMIT = CopyEntries.COUNT

    def __init__(self, app, parent, table, limited_key, area):
        self.app, self.table, self.limited_key, self.area = app, table, limited_key, area
        self.menu = style_menu(tk.Menu(parent, tearoff=0))
        self.copying = CopyEntries(app, self.menu, table, area, value="value", name="item")
        self.menu.add_command(label=T("tools.adapters.limit"), command=self.limit)
        table.bind_row_menu(self.show)

    def selected(self):
        row = self.table.acting_row()
        return row.item if row is not None else None

    def show(self, x_root, y_root):
        detail = self.selected()
        popup(self.menu, {**self.copying.allowed(), self.LIMIT: bool(detail and detail.address)},
              x_root, y_root, self.area)

    def limit(self):
        """The row's address into the Control page's destination field - the address
        only: the port the person set there stays (the owner's decision, 2026-10-13;
        ``set_destination`` would have emptied it)."""
        detail = self.selected()
        if detail and detail.address:
            fill_field(self.app, "dst_ip", detail.address, self.limited_key)
