"""The "Columns" window: which columns a table shows, and in what order.

One list, ticked and moved in place, as the file managers do it. Everything works from
the keyboard: the arrows choose a column, Space ticks it, Alt with an arrow moves it.
Nothing changes in the table until OK, so Cancel and Escape really do cancel.
"""
from tkinter import ttk

from .. import crashlog
from ..i18n import T
from . import dialogs
from .theme import ROWS, check_images, space, wrap

AREA = "gui.columns_dialog"
UP, DOWN = "\u25b2", "\u25bc"


class ColumnsList:
    """The list and its buttons, filled into the dialog's ``body``."""

    def __init__(self, body, labels, now, standard, sort):
        self.labels, self.standard = labels, standard
        self.order, self.ticked = list(now.order), set(now.order) - now.hidden
        self.sort = sort
        self.off, self.on = check_images()
        ttk.Label(body, text=T("dialogs.choose_columns"), wraplength=wrap("dialog"),
                  justify="left").pack(anchor="w")
        middle = ttk.Frame(body)
        middle.pack(fill="both", expand=True, pady=(space("page"), 0))
        self.buttons = self._build_buttons(middle)
        self.ok = None                      # the dialog's, once it is made
        rows = min(len(self.order), ROWS["columns"])
        self.list = ttk.Treeview(middle, show="tree", style="Columns.Treeview",
                                 selectmode="browse", height=rows)
        if len(self.order) > rows:
            bar = ttk.Scrollbar(middle, orient="vertical", command=self.list.yview)
            bar.pack(side="right", fill="y")
            self.list.configure(yscrollcommand=bar.set)
        self.list.pack(side="left", fill="both", expand=True)
        for column in self.order:
            self.list.insert("", "end", iid=column, text=self._label(column),
                             image=self._image(column))
        for sequence, act in (("<space>", self.toggle), ("<Alt-Up>", lambda: self.shift(-1)),
                              ("<Alt-Down>", lambda: self.shift(1))):
            self.list.bind(sequence, lambda _event, act=act: self._key(act))
        self.list.bind("<Button-1>", self._on_click)
        self.list.bind("<Double-Button-1>", self._on_double)
        self.list.bind("<<TreeviewSelect>>", lambda _event: self.sync())
        self.choose(self.order[0])

    def _build_buttons(self, middle):
        side = ttk.Frame(middle)
        side.pack(side="right", fill="y", padx=(space("page"), 0))
        made = {}
        for name, key, act in (("up", "buttons.move_up", lambda: self.shift(-1)),
                               ("down", "buttons.move_down", lambda: self.shift(1)),
                               ("all", "buttons.select_all_columns", self.show_all),
                               ("default", "buttons.default_columns", self.restore)):
            made[name] = ttk.Button(side, text=T(key), command=act)
            made[name].pack(fill="x", pady=(0, space("tight")))
        return made

    # -- what a row says --------------------------------------------------------- #
    def _label(self, column):
        """The heading's words, with the arrow it wears: a hidden column may still be
        the one the rows are sorted by, and here is where that can be seen."""
        name, descending = self.sort
        if column != name:
            return self.labels[column]
        return self.labels[column] + "  " + (DOWN if descending else UP)

    def _image(self, column):
        return self.on if column in self.ticked else self.off

    # -- acting ------------------------------------------------------------------ #
    def chosen(self):
        picked = next(iter(self.list.selection() or ()), None)
        return picked if picked in self.labels else None

    def choose(self, column):
        self.list.selection_set(column)
        with crashlog.quiet(AREA):
            self.list.focus(column)
            self.list.see(column)
        self.sync()

    def _key(self, act):
        act()
        return "break"                      # ttk would open and close the row

    def toggle(self, column=None):
        column = column or self.chosen()
        if column is not None:
            self.ticked ^= {column}
            self.list.item(column, image=self._image(column))
            self.sync()

    def shift(self, step):
        column = self.chosen()
        if column is None:
            return
        to = self.order.index(column) + step
        if 0 <= to < len(self.order):
            self.order.remove(column)
            self.order.insert(to, column)
            self.list.move(column, "", to)
            self.choose(column)

    def show_all(self):
        self.ticked = set(self.order)
        self._redraw()

    def restore(self):
        self.order = list(self.standard.order)
        self.ticked = set(self.order) - self.standard.hidden
        self._redraw()

    def _redraw(self):
        for at, column in enumerate(self.order):
            self.list.move(column, "", at)
            self.list.item(column, image=self._image(column))
        self.sync()

    def _on_click(self, event):
        """On the box: tick. On the name: only choose the row, so that picking a column
        to move does not hide it."""
        with crashlog.quiet(AREA):
            column = self.list.identify_row(event.y)
            if column and "image" in str(self.list.identify_element(event.x, event.y)):
                self.choose(column)
                self.toggle(column)

    def _on_double(self, event):
        with crashlog.quiet(AREA):
            column = self.list.identify_row(event.y)
            if column:
                self.toggle(column)
        return "break"

    def sync(self):
        """Only what can be done now is live - and OK only with a column to show: a table
        without columns shows nothing and offers no way back."""
        column = self.chosen()
        at = self.order.index(column) if column is not None else None
        live = {"up": at is not None and at > 0,
                "down": at is not None and at < len(self.order) - 1,
                "all": len(self.ticked) < len(self.order),
                "default": self.answer() != self.standard[:2]}
        for name, button in self.buttons.items():
            button.state(["!disabled"] if live[name] else ["disabled"])
        if self.ok is not None:
            self.ok.state(["!disabled"] if self.ticked else ["disabled"])

    def answer(self):
        return tuple(self.order), frozenset(self.order) - self.ticked


def choose(parent, labels, now, standard, sort):
    """Ask; ``(order, hidden)`` as the table's header takes them, or None (cancelled).

    ``labels`` is ``{column: heading text}``, ``now`` the ``Layout`` on screen, ``standard``
    the one the table comes with, ``sort`` the ``(column, descending)`` its rows are in.
    """
    def build(_win, body, close):
        columns = ColumnsList(body, labels, now, standard, sort)
        bar = ttk.Frame(body)
        bar.pack(fill="x", pady=(space("bar"), 0))
        cancel = ttk.Button(bar, text=T("buttons.cancel"), command=lambda: close(None))
        cancel.pack(side="right")
        ok = ttk.Button(bar, text=T("buttons.ok"), style="Accent.TButton",
                        command=lambda: close(columns.answer()))
        ok.pack(side="right", padx=(0, space("inline")))
        columns.ok = ok
        columns.sync()
        return [cancel, ok, *columns.buttons.values()], ok, columns.list

    return dialogs.modal(parent, T("dialogs.choose_columns_title"), build)
