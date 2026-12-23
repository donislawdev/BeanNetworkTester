"""Dragging a column header to another place.

ttk has no such gesture, but its own header handling leaves room for one (measured on
Tk 8.6.17 and 9.0.5): a press marks the heading ``pressed``, and the release sorts only
while that mark is still there. So the mark is taken off before a drop, and a drag never
turns into a sort - not even one carried away and back. A press on the line between two
headings stays with ttk: that is resizing.

Everything here outlives surprises. A window that opens in the middle, a table that is
destroyed, a release that never comes: each ends the drag, removes the marker and leaves
the columns where they were. Rows may come and go meanwhile - a header does not care.
"""
import tkinter as tk

from ... import crashlog
from ..theme import ACC, size
from .columns import drop_place

SCROLL_MS = 120                 # how often a drag held at the edge scrolls the table
AREA = "gui.widgets.header_drag"


class HeaderDrag:
    """One table's header under the pointer: idle, pressed, or carrying a column."""

    def __init__(self, header):
        self.header, self.tree = header, header.tree
        self.column = None              # the heading pressed, until the button is let go
        self.carrying = False           # the pointer went far enough to mean it
        self.place = None               # (before, line) - see columns.drop_place
        self._start = self._x = 0
        self._marker = None
        self._job = None                # the scroll at the edge

    def press(self, column, x):
        self.cancel()
        self.column, self._start, self._x = column, x, x

    def motion(self, x):
        """The pointer moved with the button down. True while a column is carried."""
        if self.column is None:
            return False
        self._x = x
        if not self.carrying:
            if abs(x - self._start) < size("drag_start"):
                return False            # a shaking hand: still a click
            self.carrying = True
            self.header.hide_tip()
            with crashlog.quiet(AREA):
                self.tree.configure(cursor="fleur")
        self._aim()
        self._scroll_at_the_edge()
        return True

    def release(self):
        """The button was let go: put the column where the marker stands."""
        column, place, carried = self.column, self.place, self.carrying
        self.cancel()
        if carried and place is not None:
            self.header.move(column, place[0])

    def cancel(self):
        """Nothing is carried any more, and nothing moved."""
        if self.carrying:
            self._forget_the_press()
        self.column, self.carrying, self.place = None, False, None
        if self._job is not None:
            with crashlog.quiet(AREA):
                self.tree.after_cancel(self._job)
            self._job = None
        if self._marker is not None:
            with crashlog.quiet(AREA):
                self._marker.place_forget()

    def _forget_the_press(self):
        """Without its ``pressed`` mark ttk's release handler does not sort. By column
        id and BEFORE the order changes: ttk remembers the heading by position."""
        if self.header.alive():
            with crashlog.quiet(AREA):
                self.tree.tk.call(self.tree, "heading", self.column, "state", "!pressed")
                self.tree.configure(cursor="")

    def _aim(self):
        """The marker, moved only when the place changes: every move makes Tk draw the
        whole table again (68-117 ms, measured 2026-12-22)."""
        place = drop_place(self.header.edges(), self.column, self._x)
        if place == self.place:
            return
        self.place = place
        with crashlog.quiet(AREA):
            if place is None:
                if self._marker is not None:
                    self._marker.place_forget()
                return
            if self._marker is None:
                self._marker = tk.Frame(self.tree.master, background=ACC,
                                        width=size("drop_line"))
            widest = self.tree.winfo_width() - size("drop_line")
            self._marker.place(in_=self.tree, x=max(0, min(widest, place[1])), y=0,
                               relheight=1.0)

    def _scroll_at_the_edge(self):
        """Held near the left or right edge, the table scrolls towards it, so a column
        can be carried to a place that is not on the screen."""
        if self._job is not None or not self._towards():
            return
        with crashlog.quiet(AREA):
            self._job = self.tree.after(SCROLL_MS, self._scroll)

    def _towards(self):
        """-1, 0 or 1: which way the pointer asks the table to scroll."""
        with crashlog.quiet(AREA):
            first, last = self.tree.xview()
            edge = size("scroll_edge")
            if self._x < edge and first > 0.0:
                return -1
            if self._x > self.tree.winfo_width() - edge and last < 1.0:
                return 1
        return 0

    def _scroll(self):
        self._job = None
        if not self.carrying or not self.header.alive():
            return
        towards = self._towards()
        if towards:
            with crashlog.quiet(AREA):
                first, _last = self.tree.xview()
                step = size("scroll_step") / max(1, self.header.total_width())
                self.tree.xview_moveto(max(0.0, first + towards * step))
            self._aim()
            self._scroll_at_the_edge()
