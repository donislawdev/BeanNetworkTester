"""Rows of a table as text, for the clipboard - without holding the window still.

Writing a connection out costs about 50 us, and Ctrl+A takes every row there is: 50 000
at the default limit stopped the window for two and a half seconds, STOP button included
(measured 2026-12-23). So a big copy is made in short slices between the window's other
work, with the busy cursor over the table until the text is on the clipboard. Anything a
person selects by hand fits in the first slice and is there at once.
"""
import time

from ... import crashlog
from ...i18n import T
from .. import clipboard

AT_ONCE = 1000                  # rows made without asking the clock
SLICE_S = 0.03                  # then as much as nobody notices, and the window has its turn
AREA = "gui.widgets.row_copy"


class RowCopy:
    """One table's copying. The rows are the ones selected when it was asked for, in the
    columns shown then: a refresh or a header moved in the middle changes nothing. Something
    else copied in the middle, anywhere in the program, ends it: the later one is the one
    the person wants to paste."""

    def __init__(self, table):
        self.table, self.tree = table, table.tree
        self._lines = self._put = self._job = None
        self._made, self._turn = [], None
        self.tree.bind("<Destroy>", self.cancel, add="+")
        for sequence in ("<Control-c>", "<Control-C>", "<Control-Insert>"):
            self.tree.bind(sequence, self._on_keys, add="+")

    def text_of(self, rows, header=False):
        """``rows`` (values of every column) as they look on screen."""
        return "\n".join(self._written(rows, header))

    def start(self, rows, put, header=False):
        """Hand ``put`` the text of ``rows`` once it is made: before this returns, or some
        slices later. A copy asked for later replaces one under way."""
        self.cancel()
        self._lines, self._put = self._written(rows, header), put
        self._turn = clipboard.take_turn()
        self._go_on(AT_ONCE)

    def _on_keys(self, _event=None):
        self.table.copy(self._to_clipboard)
        return "break"

    def _to_clipboard(self, text):
        if not text:                    # one row with nothing in the columns shown
            return
        with crashlog.quiet(AREA):
            self.tree.clipboard_clear()
            self.tree.clipboard_append(text)

    def cancel(self, _event=None):
        """Nothing under way any more - and nothing of it kept."""
        if self._job is not None:
            with crashlog.quiet(AREA):
                self.tree.after_cancel(self._job)
            with crashlog.quiet(AREA):
                self.tree.configure(cursor="")
        self._lines = self._put = self._job = None
        self._made = []

    def _go_on(self, rows=0):
        if not clipboard.is_latest(self._turn):
            self.cancel()
            return
        try:
            more = self._make_some(rows)
        except Exception:               # a row that cannot be written: no busy cursor for ever
            self.cancel()
            raise
        if more:
            if self._job is None:
                self.tree.configure(cursor="watch")
            self._job = self.tree.after(1, self._go_on)
            return
        put, text = self._put, "\n".join(self._made)
        self.cancel()
        put(text)

    def _make_some(self, rows):
        """At least ``rows`` lines, then until the slice is over. True when more are left."""
        until = time.perf_counter() + SLICE_S
        for line in self._lines:
            self._made.append(line)
            if len(self._made) >= rows and time.perf_counter() > until:
                return True
        return False

    def _written(self, rows, header):
        """The lines: the visible columns, in their order on screen."""
        shown = self.table.header.shown()
        names = list(self.table.columns)
        at = [names.index(column) for column in shown]
        if header:
            yield "\t".join(T(self.table.columns[column]) for column in shown)
        for row in rows:
            cells = ["" if row[i] is None else str(row[i]) for i in at]
            line = "\t".join(cells)
            # A tab or a line break INSIDE a cell becomes a space, or the row would fall
            # apart into other cells where it is pasted. Asked of the whole line first:
            # nearly none has one, and there may be fifty thousand.
            if line.count("\t") >= len(cells) or line.splitlines() != [line]:
                line = "\t".join(" ".join(cell.splitlines()).replace("\t", " ") for cell in cells)
            yield line
