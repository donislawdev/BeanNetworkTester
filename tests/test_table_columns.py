"""The columns of a table: their order, which show, how wide - and that it is all kept.

Three layers, each tested where it can go wrong:

* the arithmetic (``widgets/columns.py``), as plain tables of cases;
* the header (``widgets/table_header.py``, ``header_drag.py``), by the events Tk sends it.
  The fake tkinter has no geometry, so ``HEADER`` gives the connections table one: the
  columns' own widths, from the left edge;
* the memory (``gui/table_layouts.py``): EVERY table the window can show, found by walking
  the program rather than from a list a new table could be left out of.

What the fake cannot say - that the marker is seen, that ttk does not sort after a drag -
was played on real Tk 9.0 and 8.6.
"""
import pytest

from beantester.gui.widgets.columns import (Layout, arranged, as_saved, drop_place, moved,
                                            read_layout, stepped)
from gui_harness import run_gui

ABCD = ("a", "b", "c", "d")


# -- the arithmetic ------------------------------------------------------------------- #
@pytest.mark.parametrize("order, wanted", [
    ([], ABCD),
    (["d", "c", "b", "a"], ("d", "c", "b", "a")),
    (["c", "a"], ("c", "d", "a", "b")),         # the rest beside the column each follows
    (["d"], ("a", "b", "c", "d")),
    (["b", "b", "gone", "a"], ("b", "c", "d", "a")),
])
def test_a_column_the_order_does_not_know_goes_beside_the_one_it_follows(order, wanted):
    assert arranged(ABCD, order) == wanted


@pytest.mark.parametrize("saved, wanted", [
    (None, Layout(ABCD, frozenset("d"), {})),
    ("garbage", Layout(ABCD, frozenset("d"), {})),
    ({}, Layout(ABCD, frozenset("d"), {})),
    ({"hidden": ["b"]}, Layout(ABCD, frozenset("bd"), {})),
    ({"shown": ["d"]}, Layout(ABCD, frozenset(), {})),
    ({"shown": ["d"], "hidden": ["d"]}, Layout(ABCD, frozenset("d"), {})),
    ({"shown": ["a", "gone", 7, None]}, Layout(ABCD, frozenset("d"), {})),
    ({"shown": {"d": 1}}, Layout(ABCD, frozenset("d"), {})),
    # every column hidden: the table as it comes, never one with nothing in it
    ({"hidden": ["a", "b", "c"]}, Layout(ABCD, frozenset("d"), {})),
    ({"hidden": list(ABCD), "order": ["b", "a"]}, Layout(("b", "c", "d", "a"), frozenset("d"), {})),
    # a broken part does not cost the good ones
    ({"order": ["b", {}, "a"], "hidden": 5, "widths": {"a": 90, "b": "wide", "c": True,
                                                       "d": -4, "gone": 80}},
     Layout(("b", "c", "d", "a"), frozenset("d"), {"a": 90})),
    ({"widths": {"a": 0, "b": 1e308, "c": 10_001, "d": 10_000}},
     Layout(ABCD, frozenset("d"), {"d": 10_000})),
])
def test_a_saved_layout_is_read_whatever_it_holds(saved, wanted):
    """``d`` is a column that comes hidden."""
    assert read_layout(saved, ABCD, frozenset("d")) == wanted


@pytest.mark.parametrize("layout, saved", [
    (Layout(ABCD, frozenset("d")), {}),
    (Layout(ABCD), {"shown": ["d"]}),
    (Layout(("b", "a", "c", "d"), frozenset("cd"), {"a": 90}),
     {"order": ["b", "a", "c", "d"], "hidden": ["c"], "widths": {"a": 90}}),
])
def test_only_what_a_person_changed_is_saved(layout, saved):
    off = frozenset("d")
    assert as_saved(layout, ABCD, off) == saved
    assert read_layout(saved, ABCD, off) == layout


def test_a_column_added_later_comes_the_way_the_new_version_wants_it():
    """Saved by a version that had only ``a`` and ``b``; ``c`` and ``d`` are new, and
    ``d`` comes hidden. Neither was chosen by anybody, so neither may be taken for one."""
    saved = as_saved(Layout(("b", "a"), frozenset()), ("a", "b"))
    assert read_layout(saved, ABCD, frozenset("d")) == Layout(("b", "c", "d", "a"), frozenset("d"), {})


@pytest.mark.parametrize("column, before, wanted", [
    ("a", "d", ("b", "c", "a", "d")), ("d", "a", ("d", "a", "b", "c")),
    ("a", None, ("b", "c", "d", "a")), ("a", "a", ABCD), ("a", "b", ABCD),
    ("gone", "a", ABCD), ("a", "gone", ("b", "c", "d", "a")),
])
def test_a_column_is_moved_in_front_of_another(column, before, wanted):
    assert moved(ABCD, column, before) == wanted


@pytest.mark.parametrize("hidden, column, step, wanted", [
    ("", "a", 1, ("b", "a", "c", "d")), ("", "b", -1, ("b", "a", "c", "d")),
    ("", "a", -1, ABCD), ("", "d", 1, ABCD),                # the edges
    ("bc", "a", 1, ("b", "c", "d", "a")),                   # over the hidden ones
    ("bc", "d", -1, ("d", "a", "b", "c")),
    ("a", "a", 1, ABCD),                                    # hidden itself
    ("bcd", "a", 1, ABCD),                                  # alone on screen
])
def test_a_step_is_counted_among_the_columns_on_screen(hidden, column, step, wanted):
    assert stepped(ABCD, frozenset(hidden), column, step) == wanted


@pytest.mark.parametrize("x, wanted", [
    (-500, ("a", 0)), (0, ("a", 0)), (49, ("a", 0)),
    (51, None), (149, None), (150, None), (249, None),      # over itself and both its sides
    (251, ("d", 300)), (349, ("d", 300)), (351, (None, 400)), (9999, (None, 400)),
])
def test_a_drop_says_where_the_column_lands_and_nothing_where_it_would_not_move(x, wanted):
    edges = [("a", 0, 100), ("b", 100, 100), ("c", 200, 100), ("d", 300, 100)]
    assert drop_place(edges, "b", x) == wanted
    assert drop_place(edges, "gone", x) is None


# -- the header, under a pointer -------------------------------------------------------- #
HEADER = """
        import types
        import fake_tk
        app.select_page("connections")
        table = app.pages["connections"].table
        header, tree = table.header, table.tree

        def at(x):
            for place, (column, left, width) in enumerate(header.edges(), 1):
                if left <= x < left + width:
                    return "#%d" % place
            return ""

        tree.identify_column = at
        tree.identify_region = lambda x, y: "heading" if y < 25 else "cell"
        told, call = [], fake_tk.INTERP.call        # what ttk was asked to forget, and when

        def listen(*args):
            if args[1:2] == ("heading",):
                told.append((args[1:], tuple(header.order)))
            return call(*args)
        fake_tk.INTERP.call = listen

        def fire(sequence, x=0, y=5):
            # as Tk does: the first handler that answers "break" is the last one called
            event = types.SimpleNamespace(x=x, y=y, x_root=x, y_root=y, state=0)
            for bound in tree.bindings[sequence]:
                if bound(event) == "break":
                    return "break"

        def middle(column):
            return next(left + width // 2 for name, left, width in header.edges()
                        if name == column)

        def marker():
            line = header.drag._marker
            return None if line is None else line.kw.get("place")
"""


def test_a_heading_dragged_to_another_place_moves_the_column_and_never_sorts():
    run_gui(HEADER + """
        before, sort = header.order, dict(table.sort)
        assert before[:3] == ("proc", "pid", "proto"), before
        fire("<Button-1>", middle("proto"))
        assert fire("<B1-Motion>", middle("proto") + 2) is None, "a shaking hand carries nothing"
        assert not header.drag.carrying and marker() is None
        assert fire("<B1-Motion>", middle("proc") - 9) == "break", "ttk would blink the heading"
        assert marker()["x"] == 0, marker()
        fire("<ButtonRelease-1>", middle("proc") - 9)
        assert header.order[:3] == ("proto", "proc", "pid"), header.order
        assert marker() is None and header.drag.column is None
        assert table.sort == sort, table.sort
        # ttk sorts on the release of a heading still marked as pressed: the mark was
        # taken off, by the column's own name, BEFORE the columns changed places
        assert told == [(("heading", "proto", "state", "!pressed"), before)], told
        assert app.ui.get("tables")["connections"]["order"][:3] == ["proto", "proc", "pid"]
    """)


def test_a_drag_that_ends_any_other_way_moves_nothing():
    """Escape, another window in front, a button released where nobody heard it, the
    table gone: each leaves the columns, the sort and no marker behind."""
    run_gui(HEADER + """
        before = header.order

        def carry():
            fire("<Button-1>", middle("proto"))
            fire("<B1-Motion>", middle("proc") - 9)
            assert header.drag.carrying and marker() is not None

        for sequence in ("<Escape>", "<FocusOut>", "<Motion>", "<Destroy>"):
            carry()
            fire(sequence, middle("packets"))
            assert not header.drag.carrying and marker() is None, sequence
            fire("<ButtonRelease-1>", middle("proc"))
            assert header.order == before, (sequence, header.order)
        assert "connections" not in app.ui.get("tables"), "nothing changed, nothing to keep"

        # Escape with nothing carried is not ours: it still clears the search
        assert fire("<Escape>") is None

        carry()                                     # carried away and back again
        fire("<B1-Motion>", middle("proto"))
        assert marker() is None, "nothing would move here, and no line says otherwise"
        fire("<ButtonRelease-1>", middle("proto"))
        assert header.order == before, header.order
    """)


def test_a_second_quick_press_begins_a_drag_and_on_the_line_fits_the_column():
    """Tk calls the second of two quick presses a double click. ttk treats it on a
    heading as one more press, and so must a drag; on the line between two headings it
    means "as wide as this needs"."""
    run_gui(HEADER + """
        wide = "a program with a rather long name.exe"
        cells = tuple(wide if c == "proc" else "" for c in table.columns)
        table.sync([("r", cells)])
        others = {c: int(tree.column(c, "width")) for c in table.columns if c != "proc"}

        fire("<Double-Button-1>", middle("proto"))
        fire("<B1-Motion>", middle("proc") - 9)
        fire("<ButtonRelease-1>", 0)
        assert header.order[0] == "proto", "the drag after a quick second press was lost"
        header.reset_columns()

        tree.identify_region = lambda x, y: "separator"
        assert fire("<Double-Button-1>", middle("proc")) == "break"
        from beantester.gui.scaling import cell_width
        need = cell_width(wide, table.cell_font())
        assert int(tree.column("proc", "width")) == min(need, header.max_width("proc"))
        assert {c: int(tree.column(c, "width")) for c in others} == others, "only that column"
        assert set(app.ui.get("tables")["connections"]["widths"]) == {"proc"}
    """)


def test_a_width_a_person_set_is_kept_and_a_wider_window_leaves_it_alone():
    run_gui(HEADER + """
        tree.identify_region = lambda x, y: "separator"
        fire("<Button-1>", 10)
        tree.column("pid", width=150)                   # what ttk does under the pointer
        tree.identify_region = lambda x, y: "nothing"   # let go away from the header
        fire("<ButtonRelease-1>", 4000, y=300)
        assert list(header.pinned) == ["pid"], header.pinned
        header.fit_columns(force=True)
        assert int(tree.column("pid", "width")) == 150, tree.column("pid", "width")

        app._build_ui()                                 # a restart, as the window sees it
        header = app.pages["connections"].table.header
        assert int(header.tree.column("pid", "width")) == 150
        header.reset_widths()
        assert int(header.tree.column("pid", "width")) == header.natural["pid"]
        assert "widths" not in app.ui.get("tables")["connections"], app.ui.get("tables")
    """)


def test_the_columns_follow_the_window_both_ways_and_stay_inside_the_border():
    """Growing only, they stayed as wide as the widest window there had been; filling the
    whole widget, they ran past its border. Either way a table that fits had to be
    scrolled sideways (measured on real Tk, 2026-12-23)."""
    run_gui(HEADER + """
        for column in list(header.order)[4:]:
            header.hide(column)
        total = lambda: sum(int(tree.column(c, "width")) for c in header.shown())
        header.laid_out((2, 25, 600, 24))
        widths = {}
        for room in (700, 900, 700):
            tree.winfo_width = lambda room=room: room
            header.fit_columns()
            assert total() == room - 4, (room, total())
            now = [int(tree.column(c, "width")) for c in header.shown()]
            assert widths.setdefault(room, now) == now, "the way there decided the widths"
    """)


def test_the_bar_below_a_table_is_there_only_while_something_is_out_of_sight():
    from beantester.gui.widgets.sortable_tree import bar_when_needed

    class Bar:
        def __init__(self):
            self.asked = []

        def set(self, *_ends):
            pass

        def grid(self):
            self.asked.append("shown")

        def grid_remove(self):
            self.asked.append("gone")

    bar = Bar()
    show = bar_when_needed(bar)
    for ends in (("0.0", "1.0"), ("0.0", "0.8"), ("0.2", "1.0"), ("0.0", "1.0")):
        show(*ends)
    assert bar.asked == ["gone", "shown", "gone"], bar.asked


def test_a_column_of_running_text_takes_all_the_room_that_is_left():
    from beantester.gui.widgets.columns import fitted_widths
    natural = {"t": 50, "desc": 100}
    assert fitted_widths(("t", "desc"), {"t", "desc"}, natural, natural, 900,
                         filler=("desc",)) == {"desc": 850}


def test_the_menu_on_a_heading_offers_only_what_can_be_done():
    run_gui(HEADER + """
        from beantester.gui.theme import MENU_ENTRY_LIVE
        from beantester.i18n import T

        def open_on(column):
            assert fire("<<ContextMenu>>", middle(column)) == "break", "the row's menu came too"
            menu = header._menu
            return menu, {at for at, look in menu.menu.entry_states.items()
                          if look == MENU_ENTRY_LIVE}

        menu, live = open_on("proc")
        assert menu.menu.commands[menu.HIDE]["label"] == T(
            "menu.hide_column", column=T("conns.process")), menu.menu.commands[menu.HIDE]
        assert live == {menu.HIDE, menu.RIGHT, menu.WIDTHS}, live
        run = lambda at: menu.menu.commands[at]["command"]()
        run(menu.LEFT)                                  # greyed out, and it still runs
        assert header.order == tuple(table.columns), "an entry that was greyed out acted"
        run(menu.RIGHT)
        assert header.order[:2] == ("pid", "proc")
        menu, live = open_on("proc")
        assert menu.COLUMNS in live and menu.LEFT in live
        run(menu.HIDE)
        assert "proc" not in header.shown()
        run(menu.COLUMNS)
        assert header.layout() == header.standard(), header.layout()

        # over a row the menu is the row's, and the header's stays shut
        header._menu.menu.posted = 0
        fire("<<ContextMenu>>", middle("pid"), y=200)
        assert header._menu.menu.posted == 0
    """)


# -- the "Columns" window ----------------------------------------------------------------- #
def test_the_columns_window_ticks_moves_and_gives_back_the_table_as_it_comes():
    run_gui("""
        from tkinter import ttk
        from beantester.gui.columns_dialog import ColumnsList
        from beantester.gui.widgets.columns import Layout
        labels = {"a": "first", "b": "second", "c": "third"}
        standard = Layout(("a", "b", "c"), frozenset("c"))

        def window(now):
            columns = ColumnsList(ttk.Frame(root), labels, now, standard, ("c", True))
            columns.ok = ttk.Button(root)
            columns.sync()
            return columns

        def live(columns):
            return {name for name, button in columns.buttons.items()
                    if button.instate(["!disabled"])}

        columns = window(standard)
        assert columns.answer() == (("a", "b", "c"), frozenset("c"))
        assert live(columns) == {"down", "all"}, live(columns)      # nothing to restore yet
        assert columns._label("c") == "third  \\u25bc", "a hidden column can carry the sort"

        columns.shift(1)
        columns.toggle()
        assert columns.answer() == (("b", "a", "c"), frozenset("ac")), columns.answer()
        assert live(columns) == {"up", "down", "all", "default"}, live(columns)
        columns.toggle("b")
        assert columns.ok.instate(["disabled"]), "a table with no columns can be chosen"
        columns.show_all()
        assert columns.ok.instate(["!disabled"]) and columns.answer()[1] == frozenset()
        columns.restore()
        assert columns.answer() == (("a", "b", "c"), frozenset("c")), "the one that comes hidden"
        assert "default" not in live(columns)
    """)


# -- every table there is ------------------------------------------------------------------ #
def test_every_table_in_the_window_remembers_how_it_was_arranged():
    """A table built without ``table_layouts.remember`` works - until the program is
    closed. So the tables are counted as they are BUILT, wherever they are, and each is
    changed the way a person changes it and looked at again after a restart."""
    run_gui("""
        from beantester import capabilities
        from beantester.gui.toolbox import TOOLS
        from beantester.gui.widgets import SortableTree
        capabilities.why_not = lambda *_: None      # every tool's table, on either system
        built, made = [], SortableTree.__init__

        def init(self, *a, **kw):
            made(self, *a, **kw)
            built.append(self)
        SortableTree.__init__ = init

        def every_table():
            del built[:]
            app.windows.close_all()
            app._build_ui()
            for tool in TOOLS:
                app.pages["tools"].select(tool.id)
            app.open_window("event_log")
            return list(built)

        tables, names = every_table(), []
        for table in tables:
            known, header = set(app.ui.get("tables")), table.header
            header.move(header.shown()[-1], header.shown()[0])
            header.hide(header.shown()[1])
            new = set(app.ui.get("tables")) - known
            assert len(new) == 1, ("a table nobody remembers, or two under one name",
                                   list(table.columns), new)
            names.extend(new)
        # the names are written into people's files: a new one is added here, none changes
        assert sorted(names) == sorted([
            "connections", "events", "event_log", "adapters", "adapter_details", "nat", "ping",
            "tcp_health", "tcp_health_details", "port_scan", "port_check", "sockets",
            "devices", "trouble_steps", "trouble_outages", "loadlag", "compare"]), names

        layouts = [table.header.layout() for table in tables]
        again = [table.header.layout() for table in every_table()]
        assert again == layouts, [pair for pair in zip(names, layouts, again) if pair[1] != pair[2]]

        # "Reset window layout" takes all of it back, an older version's choice included
        app.ui.set("conn_columns", ["proc"])
        from beantester.gui import dialogs
        dialogs.ask_yes_no = lambda *a, **k: True
        app.reset_ui_layout()
        for name, table in zip(names, every_table()):
            assert table.header.layout() == table.header.standard(), (name, table.header.layout())
    """)
