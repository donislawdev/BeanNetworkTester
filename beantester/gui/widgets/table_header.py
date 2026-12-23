"""The header of a table: which columns show, in what order and how wide, and their tips.

``SortableTree`` owns the rows and the sort; everything about COLUMNS is here. A person
arranges them four ways, and all four end in the same few methods below:

* a heading dragged to another place (``header_drag.py``);
* the menu under the right button on a heading;
* the small button in the table's corner, which opens the "Columns" window - the way
  that needs no mouse and no knowledge that a header has a menu;
* the line between two headings: dragged it sets a width, double-clicked it fits the
  column to what is on screen.

The model, the render callback and the recycled slots never learn of any of it: they deal
in the full row, and ttk's ``displaycolumns`` picks what is drawn. So hiding or moving a
column costs one redraw whatever the number of rows, and nothing about virtualisation
depends on it.
"""
import tkinter as tk
from tkinter import ttk

from ... import crashlog
from ...i18n import T
from .. import columns_dialog
from ..icon import make_columns_icon
from ..scaling import cell_width, column_width, scaled, unscaled
from ..table_menu import popup
from ..theme import FG, size, space, style_menu
from ..tooltip import add_tooltip, make_bubble
from .columns import MAX_WIDTH_FACTOR, Layout, fitted_widths, moved, stepped
from .header_drag import HeaderDrag

ASC, DESC = "\u25b2", "\u25bc"
AREA = "gui.widgets.table_header"


class TableHeader:
    """The columns of one ``SortableTree``."""

    TIP_DELAY = 350                         # ms of hovering a header before the tip

    def __init__(self, table, tips=None, min_chars=None, stretch=()):
        self.table, self.tree, self.columns = table, table.tree, table.columns
        self.tips = dict(tips or {})        # column id -> i18n key of its tooltip
        self.order = tuple(self.columns)
        self.off = frozenset()              # hidden until asked for (keep_off)
        self.hidden = frozenset()
        self.pinned = {}                    # widths a PERSON set, in design pixels
        self.on_change = None               # who remembers the layout (table_layouts)
        self._min_chars = dict(min_chars or {})
        self._stretch = frozenset(stretch)  # ttk sets these widths, nobody else
        self.natural = {}                   # column id -> width it was born with
        # What the last width fit was computed FOR: (room for columns, visible columns).
        # The memo is not an optimisation, it is the rule that keeps a fit from
        # fighting the user: a column the user drags narrower changes neither of
        # those two things, so nothing re-fits and the width they chose stands.
        # Only hiding/showing a column or resizing the widget asks again.
        self._fitted_for = None
        self._edge = 0                      # the border on each side, once Tk drew it
        self._widths_before = None          # while a separator is held: the widths then
        self._tip_window = None
        self._tip_column = None
        self._tip_job = None
        self._menu = None
        for column, key in self.columns.items():
            width = column_width(T(key) + "  " + DESC, self._min_chars.get(column, 6))
            self.natural[column] = width
            # The heading stands over its own cells: centred over numbers that sit on
            # the right, it read as the name of the column beside them.
            self.tree.heading(column, anchor=table.anchor_for(column))
            self.tree.column(column, anchor=table.anchor_for(column),
                             stretch=column in self._stretch, width=width,
                             minwidth=size("column_least"))
        self.drag = HeaderDrag(self)
        self._build_picker()
        self._bind_events()

    def _build_picker(self):
        """The button in the corner over the scrollbar: every table's way to its columns
        that can be seen, and reached with Tab."""
        frame = self.table.frame
        self._icon = make_columns_icon(size("columns_icon"), FG)    # Tk keeps no hold on it
        # The words are not drawn; they are the button's name for whatever reads the window.
        self.picker = ttk.Button(frame, style="Columns.TButton", image=self._icon,
                                 text=T("menu.choose_columns"), compound="image",
                                 command=self.choose)
        self.picker.grid(row=0, column=1, sticky="nsew")
        add_tooltip(self.picker, "tips.choose_columns")

    def _bind_events(self):
        # Header tooltips only. The old code hung ONE tooltip on the whole tree,
        # so it popped up over the rows (covering them and the buttons below) and
        # said nothing useful about the column under the pointer.
        for sequence, handler in (
                ("<Motion>", self._on_motion), ("<Leave>", self.hide_tip),
                ("<ButtonPress>", self.hide_tip), ("<Destroy>", self._on_destroy),
                ("<Button-1>", self._on_press), ("<B1-Motion>", self._on_drag),
                ("<ButtonRelease-1>", self._on_release),
                ("<Double-Button-1>", self._on_double),
                ("<Escape>", self._on_escape), ("<FocusOut>", self._on_focus_out),
                ("<<ContextMenu>>", self._on_context)):
            self.tree.bind(sequence, handler, add="+")

    def alive(self):
        """Is the table still there? Its window can close while a dialog or a drag that
        began on it goes on."""
        try:
            return bool(self.tree.winfo_exists())
        except tk.TclError:                 # the whole program is closing
            return False

    # -- the layout ------------------------------------------------------------ #
    def shown(self):
        """The columns on screen, in screen order."""
        return [column for column in self.order if column not in self.hidden]

    def keep_off(self, columns):
        """These columns come hidden: they are there for whoever asks for them, in the
        "Columns" window. Told once, by the page, before the layout is read."""
        self.off = frozenset(columns)

    def standard(self):
        """The table as it comes, before anybody arranged it."""
        return Layout(tuple(self.columns), self.off)

    def layout(self):
        return Layout(self.order, self.hidden, dict(self.pinned))

    def set_layout(self, layout):
        """Arrange the table as ``layout`` says (a saved one: nobody is told)."""
        self.pinned = {column: width for column, width in layout.widths.items()
                       if column in self.columns and column not in self._stretch}
        self._write_widths()
        self._arrange(layout.order, layout.hidden)

    def _arrange(self, order, hidden):
        """Show these columns in this order.

        **At least one column always survives.** A table without columns shows nothing
        and has no header left to right-click. Done with ``displaycolumns`` rather than
        by rebuilding the tree with fewer columns, and that is what keeps it cheap.
        """
        hidden = frozenset(hidden)
        self.order = tuple(order)
        self.hidden = hidden if len(hidden) < len(self.order) else self.off
        self.hide_tip()                     # it may be about a column that just left
        with crashlog.quiet(AREA):
            self.tree.configure(displaycolumns=tuple(self.shown()))
        # Hiding columns leaves the rest at their own widths and the remainder of
        # the table as bare background - 871 px of it with 2 of 17 columns shown.
        self.fit_columns()

    def _rearrange(self, order, hidden):
        """The same, when a person asked - and only then is it remembered."""
        if not self.alive() or (tuple(order), frozenset(hidden)) == (self.order, self.hidden):
            return
        self._arrange(order, hidden)
        self._changed()

    def _changed(self):
        if self.on_change is not None:
            with crashlog.quiet(AREA):
                self.on_change()

    def can_hide(self, column):
        shown = self.shown()
        return column in shown and len(shown) > 1

    def hide(self, column):
        if self.can_hide(column):
            self._rearrange(self.order, self.hidden | {column})

    def can_step(self, column, step):
        return stepped(self.order, self.hidden, column, step) != self.order

    def step(self, column, step):
        """One place left (-1) or right (+1) among the columns on screen."""
        self._rearrange(stepped(self.order, self.hidden, column, step), self.hidden)

    def move(self, column, before):
        """In front of the column ``before``; ``None`` puts it last."""
        self._rearrange(moved(self.order, column, before), self.hidden)

    def reset_columns(self):
        """The table as it comes. Widths are ``reset_widths``' business."""
        standard = self.standard()
        self._rearrange(standard.order, standard.hidden)

    def choose(self):
        """The "Columns" window: what shows, and in what order."""
        if not self.alive():                # chosen from a menu that outlived the table
            return
        self.hide_tip()
        sort = self.table.sort
        answer = columns_dialog.choose(
            self.tree.winfo_toplevel(), {column: T(key) for column, key in self.columns.items()},
            self.layout(), self.standard(), (sort["col"], sort["reverse"]))
        # The answer can come after the table: its window was closed, or the person
        # switched the language, while the question stood.
        if answer is not None and self.alive():
            self._rearrange(*answer)

    # -- widths ---------------------------------------------------------------- #
    def _width(self, column):
        return int(self.tree.column(column, "width") or 0)

    def total_width(self):
        """Pixels all the columns on screen take together, past the edge included."""
        return sum(self._width(column) for column in self.shown())

    def edges(self):
        """``[(id, left, width)]`` of the columns on screen, in the widget's own x."""
        with crashlog.quiet(AREA):
            widths = [(column, self._width(column)) for column in self.shown()]
            left = -round(self.tree.xview()[0] * sum(width for _column, width in widths))
            out = []
            for column, width in widths:
                out.append((column, left, width))
                left += width
            return out
        return []                           # a dying widget has no columns

    def max_width(self, column):
        return int(self.natural.get(column, size("column_unknown")) * MAX_WIDTH_FACTOR)

    def _bounded(self, column, width):
        return max(size("column_least"), min(self.max_width(column), int(width)))

    def clamp_widths(self):
        """Cap every column at its maximum. Never widens one, never touches a
        column the user did not drag past the limit.

        (The lower bound is ttk's own ``minwidth``; enforcing a floor here as well
        made columns *other* than the dragged one jump, which is the second half
        of "the resize behaves oddly".)
        """
        for column in self.columns:
            with crashlog.quiet(AREA):
                limit = self.max_width(column)
                if self._width(column) > limit:
                    self.tree.column(column, width=limit)

    def make_room(self, column, width):
        """A column's words need ``width``: from now on that is what it is born with."""
        if width > self.natural.get(column, 0):
            self.natural[column] = width
            self.tree.column(column, width=width)

    def _write_widths(self):
        """Every column at the width a person set, or the one it was born with."""
        for column, natural in self.natural.items():
            width = (self._bounded(column, scaled(self.pinned[column]))
                     if column in self.pinned else natural)
            with crashlog.quiet(AREA):
                self.tree.column(column, width=width)

    def fit_columns(self, force=False):
        """Make the visible columns fill the tree. See ``fitted_widths``.

        Asked on two occasions only - the visible set changed, or the widget was
        resized - and the memo below is what enforces that. Calling it after a
        column drag would undo the drag.

        A column nobody set starts from the width it was born with, not from the last
        fit: the widths follow the window both ways. Growing only, they stayed as wide as
        the widest window there had been, and a table that fits had to be scrolled.
        """
        try:
            room = int(self.tree.winfo_width() or 0) - 2 * self._edge
            shown = self.shown()
            token = (room, frozenset(shown))
            if not force and token == self._fitted_for:
                return
            now = {column: self._width(column) for column in shown}
        except Exception as _exc:      # a dying widget answers nothing
            crashlog.note(_exc, AREA)
            return
        self._fitted_for = token
        start = {column: now[column] if column in self.pinned else self.natural[column]
                 for column in shown}
        wanted = start | fitted_widths(self.order, shown, self.natural, start, room,
                                       pinned=self.pinned, filler=self._stretch)
        for column, value in wanted.items():
            if value != now[column]:
                with crashlog.quiet(AREA):
                    self.tree.column(column, width=value)

    def reset_widths(self):
        """Back to the widths derived from the header text and the current DPI."""
        self.pinned = {}
        self._write_widths()
        self.fit_columns(force=True)
        self._changed()

    def fit_one(self, column):
        """As wide as its heading and the cells ON SCREEN need: the rows somebody is
        looking at, and a cost that does not grow with the table."""
        if column is None or column in self._stretch:
            return
        font = self.table.cell_font()
        need = max([column_width(T(self.columns[column]) + "  " + DESC),
                    *(cell_width(text, font) for text in self.table.texts_on_screen(column))])
        self._keep_widths({column: self._bounded(column, need)})

    def _keep_widths(self, widths):
        """A person set these widths, in screen pixels: hold them, and remember them."""
        for column, width in widths.items():
            with crashlog.quiet(AREA):
                self.tree.column(column, width=width)
            self.pinned[column] = unscaled(width)
        if widths:
            self._changed()

    def laid_out(self, first_box):
        """Where Tk put the first row, on every resize. The corner button is exactly as
        tall as the headings, and the columns have what lies inside the border: filling
        the widget's whole width, they ran 4 px past it and every table had something to
        scroll sideways (measured 2026-12-23)."""
        left, top = int(first_box[0]), int(first_box[1])
        self.table.frame.rowconfigure(0, minsize=top)
        if self.tree.xview()[0] <= 0:       # scrolled sideways, the row starts elsewhere
            self._edge = max(0, left)

    # -- the pointer ------------------------------------------------------------ #
    def _region(self, event):
        with crashlog.quiet(AREA):
            return self.tree.identify_region(event.x, event.y)
        return None

    def column_at(self, x):
        """Column id under the pointer, or None.

        `identify_column` answers with a DISPLAY position - "#2" is the second
        column CURRENTLY ON SCREEN, not the second in `self.columns`. Counting it
        against the full list was right only while every column was shown: hide
        one and every header to its right described somebody else's column, which
        is a tooltip lying about the thing the pointer is on. Measured on real Tk
        (2026-08-18): with `displaycolumns=("a", "c")`, hovering "c" reports "#2",
        and the old arithmetic answered "b".

        So Tk is asked to do the translation - `column(spec, "id")` returns the
        identifier for a display spec and stays correct whatever is hidden or moved.
        """
        with crashlog.quiet(AREA):
            spec = self.tree.identify_column(x)       # "#1", "#2", ... (display)
            identifier = self.tree.column(spec, "id") if spec else None
            return identifier if identifier in self.columns else None
        return None

    def _on_press(self, event):
        region = self._region(event)
        self._widths_before = None
        if region == "separator":
            self.drag.cancel()
            with crashlog.quiet(AREA):
                self._widths_before = {column: self._width(column) for column in self.shown()}
        elif region == "heading":
            self.hide_tip()
            column = self.column_at(event.x)
            if column is not None:
                self.drag.press(column, event.x)
        else:
            self.drag.cancel()

    def _on_drag(self, event):
        # "break" while a column is carried: ttk would only blink the heading.
        return "break" if self.drag.motion(event.x) else None

    def _on_release(self, _event=None):
        """The end of a resize or of a drag. Which one is known from the PRESS: by now
        the pointer may stand anywhere, and a width dragged past its limit with the
        pointer let go over the rows used to keep it."""
        before, self._widths_before = self._widths_before, None
        if before is not None:
            self.clamp_widths()
            with crashlog.quiet(AREA):
                # Every width that moved: ttk pushes the neighbours of a column
                # squeezed past its least width, and that was the person's drag too.
                self._keep_widths({column: self._width(column) for column in before
                                   if column not in self._stretch
                                   and self._width(column) != before[column]})
        self.drag.release()

    def _on_double(self, event):
        """On the line between two headings: fit the column. Anywhere else the second press
        is a press like any other, as in ttk itself - it may be the start of a drag."""
        if self._region(event) == "separator":
            self.fit_one(self.column_at(event.x))
            return "break"
        return self._on_press(event)

    def _on_escape(self, _event=None):
        if self.drag.carrying:
            self.drag.cancel()
            return "break"
        return None

    def _on_focus_out(self, _event=None):
        self.drag.cancel()                  # another window came up in the middle

    def _on_destroy(self, _event=None):
        self.drag.cancel()
        self.hide_tip()

    def _on_context(self, event):
        """Right button on a heading: its menu. Anywhere else it is the row's."""
        if self._region(event) not in ("heading", "separator"):
            return None
        self.drag.cancel()
        self.hide_tip()
        column = self.column_at(event.x)
        if column is not None:
            if self._menu is None:
                self._menu = HeaderMenu(self)
            self._menu.show(column, event.x_root, event.y_root)
        return "break"

    # -- tooltips --------------------------------------------------------------- #
    def _on_motion(self, event):
        # <Motion> comes only with no button down (with one it is <B1-Motion>), so a
        # column still carried here is one whose release never arrived.
        if self.drag.column is not None:
            self.drag.cancel()
        column = self.column_at(event.x) if self._region(event) == "heading" else None
        if column is None or column not in self.tips:
            self.hide_tip()
            return
        if column == self._tip_column:
            return                                    # already showing/queued
        self.hide_tip()
        self._tip_column = column
        with crashlog.quiet(AREA):
            self._tip_job = self.tree.after(
                self.TIP_DELAY,
                lambda c=column, x=event.x_root, y=event.y_root: self._show_tip(c, x, y))

    def _show_tip(self, column, x_root, y_root):
        self._tip_job = None
        if column != self._tip_column:
            return
        self._tip_window = make_bubble(self.tree, T(self.tips[column]),
                                       x_root, y_root, height=space("window"))

    def hide_tip(self, _=None):
        self._tip_column = None
        if self._tip_job is not None:
            with crashlog.quiet(AREA):
                self.tree.after_cancel(self._tip_job)
            self._tip_job = None
        if self._tip_window is not None:
            with crashlog.quiet(AREA):
                self._tip_window.destroy()
            self._tip_window = None


class HeaderMenu:
    """The menu on a heading. Its column is the one it was opened on, and every command
    asks again whether it may: a greyed-out entry still runs its command."""

    HIDE, LEFT, RIGHT, _LINE, CHOOSE, COLUMNS, WIDTHS = range(7)

    def __init__(self, header):
        self.header, self.column = header, None
        self.menu = style_menu(tk.Menu(header.table.frame, tearoff=0))
        self.menu.add_command(label="", command=lambda: header.hide(self.column))
        self.menu.add_command(label=T("menu.column_left"),
                              command=lambda: header.step(self.column, -1))
        self.menu.add_command(label=T("menu.column_right"),
                              command=lambda: header.step(self.column, 1))
        self.menu.add_separator()
        self.menu.add_command(label=T("menu.choose_columns"), command=header.choose)
        self.menu.add_command(label=T("menu.reset_columns"), command=header.reset_columns)
        self.menu.add_command(label=T("menu.reset_widths"), command=header.reset_widths)

    def show(self, column, x_root, y_root):
        header, self.column = self.header, column
        with crashlog.quiet(AREA):
            self.menu.entryconfigure(
                self.HIDE, label=T("menu.hide_column", column=T(header.columns[column])))
        popup(self.menu, {
            self.HIDE: header.can_hide(column),
            self.LEFT: header.can_step(column, -1),
            self.RIGHT: header.can_step(column, 1),
            self.COLUMNS: (header.order, header.hidden) != header.standard()[:2],
            self.WIDTHS: True}, x_root, y_root, AREA)
