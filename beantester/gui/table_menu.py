"""The menu on a table's row: opening one, and the three ways to copy every table has.

A menu acts on the row it was OPENED on, as it was then (``SortableTree.acting_row``).
The table goes on refreshing under an open menu - measured on Windows, 2026-12-22 - so by
the time an entry is chosen the row may be gone, or another one may stand in its place.
"""
import tkinter as tk

from .. import crashlog
from ..i18n import T
from .clipboard import copy_confirmed
from .theme import CHARS, set_menu_entry_available, style_menu


def popup(menu, allowed, x_root, y_root, area):
    """Open ``menu`` at the pointer, each entry in ``allowed`` (index -> bool) live
    or greyed out, and let the pointer go again however it ends."""
    for index, available in allowed.items():
        with crashlog.quiet(area):
            set_menu_entry_available(menu, index, available)
    try:
        menu.tk_popup(x_root, y_root)
    finally:
        with crashlog.quiet(area):
            menu.grab_release()


def short(text):
    """A cell's text as a menu entry can show it: one line, cut where it gets long."""
    text = " ".join(str(text).split())
    limit = CHARS["menu_value"]
    return text if len(text) <= limit else text[:limit - 3] + "..."


class CopyEntries:
    """"Copy this value", "Copy row" and "Copy with headers", the first three entries of
    a row's menu. In a table of names and values "Copy this value" means the ``value``
    column whatever cell was clicked, and the log calls it what the ``name`` column does."""

    VALUE, ROW, WITH_HEADERS = range(3)
    COUNT = 3

    def __init__(self, app, menu, table, area, value=None, name=None):
        self.app, self.menu, self.table, self.area = app, menu, table, area
        self._column, self._name = value, name
        menu.add_command(label=T("menu.copy_value"), command=self.copy_value)
        menu.add_command(label=T("menu.copy_row"), command=self.copy_rows)
        menu.add_command(label=T("menu.copy_with_headers"),
                         command=lambda: self.copy_rows(header=True))

    def _value(self):
        """``(column, text)`` of the cell the menu is on; no text when it is on none -
        opened from the keyboard, say, which points at a row and not at a cell."""
        row = self.table.acting_row()
        column = self._column or (row.column if row is not None else None)
        if row is None or column is None:
            return None, ""
        return column, self._cell(row, column)

    def _cell(self, row, column):
        value = row.values[list(self.table.columns).index(column)]
        return "" if value is None else str(value)

    def allowed(self):
        """Which of the three can be used on this row, for ``popup`` - and the words
        that say what each will copy."""
        _column, text = self._value()
        several = len(self.table.selected_keys()) > 1
        with crashlog.quiet(self.area):
            self.menu.entryconfigure(self.VALUE, label=T("menu.copy_this", value=short(text))
                                     if text else T("menu.copy_value"))
            self.menu.entryconfigure(self.ROW, label=T("menu.copy_rows" if several
                                                       else "menu.copy_row"))
        there = self.table.acting_row() is not None
        return {self.VALUE: bool(text), self.ROW: there, self.WITH_HEADERS: there}

    def copy_value(self):
        """The log names the COLUMN, never the value: the log is what goes with a bug
        report, and a value can be somebody's address."""
        column, text = self._value()
        if text:
            named = (self._cell(self.table.acting_row(), self._name) if self._name
                     else T(self.table.columns[column]))
            copy_confirmed(self.app, text, named, self.area)

    def copy_rows(self, header=False):
        """Every selected row still in the table - or, when all of them have left since
        the menu was opened, the row it was opened on."""
        row = self.table.acting_row()
        if not self.table.copy(self.app.copy_to_clipboard, header) and row is not None:
            self.app.copy_to_clipboard(self.table.copying.text_of([row.values], header))


class CopyMenu:
    """The whole menu of a table whose rows have no actions of their own."""

    def __init__(self, app, parent, table, area):
        self.menu = style_menu(tk.Menu(parent, tearoff=0))
        self.copying = CopyEntries(app, self.menu, table, area)
        self.area = area
        table.bind_row_menu(self.show)

    def show(self, x_root, y_root):
        popup(self.menu, self.copying.allowed(), x_root, y_root, self.area)
