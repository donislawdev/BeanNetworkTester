"""What a table does when something goes away - or turns up - under a person's hand.

The program's timers run while a menu is open and while a window waits for an answer
(measured on real Tk), so between a click and the choice that follows it a row can leave
the table, another can take its place, a column can go, the whole table can be destroyed.
One rule for all of it: a command acts on what the person was LOOKING AT, or does nothing
- never on whatever stands in that place by then.

A drag of a heading that is cut short is in ``test_table_columns.py``, a layout naming
columns that are gone or new too.
"""
import textwrap

from gui_harness import run_gui
from test_toolbox import ADAPT, SOCK

CONNECTIONS = """
        import types
        app.select_page("connections")
        page = app.pages["connections"]
        table = page.table
        header, tree, menu = table.header, table.tree, page.menu
        names = list(table.columns)

        def conn(port, proc="chrome.exe", ip="198.51.7.9", **more):
            return dict({"key": f"k{port}", "proc": proc, "pid": 10, "proto": "TCP", "remote_ip": ip,
                         "remote_port": port, "local_port": 50000, "packets": 4, "dropped": 0,
                         "bytes": 40, "bytes_in": 20, "bytes_out": 20, "sent": 40, "sent_in": 20,
                         "sent_out": 20, "scoped": True, "scoped_packets": 4, "first": 1.0,
                         "last": 3.0, "dir": "out"}, **more)

        def show(*conns, **how):
            table.set_model(list(conns), render=page._render, key_of=lambda c: c["key"],
                            tag_of=page._tag_of, as_of_now=page._render_as_of_now, **how)
            app.engine.connections_snapshot = lambda limit=None: list(conns)

        def right_click(slot, column):
            tree.row_at = table._slots[slot]
            tree.identify_column = lambda x: "#%d" % (header.shown().index(column) + 1)
            tree.identify_region = lambda x, y: "cell"
            event = types.SimpleNamespace(x=10, y=60, x_root=10, y_root=60)
            for bound in tree.bindings["<<ContextMenu>>"]:
                if bound(event) == "break":
                    break
            return {at for at, look in menu.entry_states.items() if look["foreground"] == LIVE}

        from beantester.gui.theme import MENU_ENTRY_LIVE
        LIVE = MENU_ENTRY_LIVE["foreground"]
        run = lambda at: menu.commands[at]["command"]()
"""


def test_a_menu_acts_on_the_row_it_was_opened_on_when_the_row_has_left():
    run_gui(CONNECTIONS + """
        show(conn(443), conn(80, proc="game.exe", ip="198.51.7.1"))
        live = right_click(0, "remote_port")
        assert {page.ONLY_INDEX, page.HIDE_INDEX, page.TARGET_INDEX} <= live, live
        assert "443" in menu.commands[page.ONLY_INDEX]["label"]

        show(conn(80, proc="game.exe", ip="198.51.7.1"))        # it left; another is first now
        run(page.copying.ROW)
        assert "443" in root.clipboard_get() and "game.exe" not in root.clipboard_get()
        run(page.copying.VALUE)
        assert root.clipboard_get() == "443", root.clipboard_get()
        run(3)                                                  # "Copy IP address"
        assert root.clipboard_get() == "198.51.7.9", root.clipboard_get()
        run(page.TARGET_INDEX)
        assert app.vars["target"].get() == "chrome.exe", app.vars["target"].get()
        run(page.ONLY_INDEX)
        assert page.search_var.get() == "port:443", page.search_var.get()

        show()                                                  # and the table empty altogether
        run(page.HIDE_INDEX)
        assert page.search_var.get() == "port:!443", page.search_var.get()
    """)


def test_a_menu_opened_on_nothing_forgets_the_row_before():
    """The old row must not come back: a press on another row, or below the last one,
    ends what the menu was about."""
    run_gui(CONNECTIONS + """
        show(conn(443), conn(80))
        right_click(0, "remote_port")
        assert table.acting_row().key == "k443"
        tree.row_at = table._slots[1]
        press = types.SimpleNamespace(x=10, y=60, state=0)
        for bound in tree.bindings["<Button-1>"]:
            bound(press)
        assert table.acting_row().key == "k80", table.acting_row()
        right_click(0, "remote_port")
        tree.row_at = None                                      # below the last row
        for bound in tree.bindings["<Button-1>"]:
            bound(press)
        assert table.acting_row() is None, table.acting_row()
    """)


def test_the_details_menu_never_limits_to_the_adapter_that_took_the_place():
    """The worst of them: an address read on one adapter, the adapter unplugged, and the
    session limited to the address of the next one."""
    run_gui(ADAPT + textwrap.dedent("""
        panel = open_adapters()
        settle(panel)
        assert panel.table.selected_keys() == ["eth"]
        panel.details.select_keys(["gateway|0"])
        panel.details._menu_row = panel.details._row_as_it_is("gateway|0", "value")
        panel.details_menu.show(0, 0)

        ROWS[1] = ROWS[1]._replace(key="usb", gateways=("10.9.9.1",))   # another one instead
        panel.read()
        settle(panel)
        panel.table.select_keys(["usb"])
        panel._on_select()
        assert details(panel)["gateway|0"].address == "10.9.9.1", "the other one is not shown"
        panel.details_menu.limit()
        assert app.vars["dst_ip"].get() == "192.168.1.1", app.vars["dst_ip"].get()
    """))


def test_what_is_selected_is_only_what_the_person_selected_and_is_still_there():
    run_gui(CONNECTIONS + """
        show(conn(1), conn(2), conn(3))
        for bound in tree.bindings["<Control-a>"]:
            assert bound(None) == "break"
        assert table.selected_keys() == ["k1", "k2", "k3"]
        show(conn(2), conn(3), conn(4), conn(5))                # one left, two came
        assert table.selected_keys() == ["k2", "k3"], table.selected_keys()
        assert len(table.copy_text().splitlines()) == 2

        root.clipboard_clear()
        root.clipboard_append("what was there")
        show(conn(4))                                           # none of them is left
        for bound in tree.bindings["<Control-c>"]:
            bound(None)
        assert root.clipboard_get() == "what was there", "nothing to copy, nothing taken away"
    """)


BIG_COPY = CONNECTIONS + """
        from beantester.gui.widgets import row_copy
        row_copy.SLICE_S = -1.0                                 # each turn: as little as it can
        waiting = {}                                            # the window's timers, by hand
        tree.after = lambda _ms, act: waiting.update({len(told) + 1: act}) or told.append(1) or len(told)
        tree.after_cancel = lambda job: waiting.pop(job, None)
        told, copied = [], []

        def turn():
            job, act = waiting.popitem()
            act()

        rows = [conn(port) for port in range(1, row_copy.AT_ONCE + 6)]
        show(*rows)
        table.select_all()
"""


def test_a_big_copy_is_made_in_turns_and_is_what_was_selected_when_asked():
    """Ctrl+A and Ctrl+C on fifty thousand rows held the window for seconds. Made in turns
    now - so rows leave, columns move and the selection changes before it is done."""
    run_gui(BIG_COPY + """
        assert table.copy(copied.append, header=True)
        assert not copied and len(waiting) == 1 and tree.cget("cursor") == "watch"
        show(conn(9))
        header.reset_columns()
        header.hide("proc")
        table.select_keys(["k9"])
        turns = 0
        while waiting:
            turn()
            turns += 1
        lines = copied[0].splitlines()
        assert turns >= 4 and len(copied) == 1 and len(lines) == len(rows) + 1, (turns, len(lines))
        assert lines[1].startswith("chrome.exe") and lines[-1].count("\t") == lines[0].count("\t")
        assert tree.cget("cursor") == ""

        # a few rows chosen by hand: there before the key is let go
        table.copy(copied.append)
        assert not waiting and len(copied) == 2 and len(copied[1].splitlines()) == 1
    """)


def test_something_copied_later_is_what_stays_on_the_clipboard():
    """While fifty thousand rows are being written out, a person copies an address from the
    menu, or a report from another page. The rows used to land on top of it a second later."""
    run_gui(BIG_COPY + """
        for later in (lambda: run(page.copying.VALUE), page._copy_ip,
                      lambda: app.copy_to_clipboard("a report")):
            show(*rows)
            table.select_all()
            for bound in tree.bindings["<Control-c>"]:
                bound(None)
            assert waiting and tree.cget("cursor") == "watch"
            right_click(0, "remote_ip")
            later()
            wanted = root.clipboard_get()
            while waiting:
                turn()
            assert root.clipboard_get() == wanted and len(wanted) < 40, wanted[:80]
            assert tree.cget("cursor") == "" and not table.copying._made

        table.copy(copied.append)               # and the later of two tables wins as well
        other = row_copy.RowCopy(table)
        other.start(iter([("x",) * len(names)]), copied.append)
        while waiting:
            turn()
        assert len(copied) == 1 and copied[0].startswith("x"), copied
    """)


def test_rows_copied_together_are_idle_since_the_same_moment():
    run_gui(BIG_COPY + """
        page._now = 10.0
        header.set_layout(header.layout()._replace(hidden=frozenset(names) - {"idle"}))
        table.copy(copied.append)
        while waiting:
            page._now += 5.0                    # the window's clock goes on between the turns
            turn()
        assert set(copied[0].splitlines()) == {"7.0"}, set(copied[0].splitlines())
    """)


def test_a_row_with_nothing_in_the_columns_shown_takes_nothing_from_the_clipboard():
    run_gui(CONNECTIONS + """
        show(conn(443, ice=""))
        header.set_layout(header.layout()._replace(hidden=frozenset(names) - {"ice"}))
        table.select_all()
        root.clipboard_clear()
        root.clipboard_append("what was there")
        for bound in tree.bindings["<Control-c>"]:
            assert bound(None) == "break"
        assert root.clipboard_get() == "what was there", root.clipboard_get()
    """)


def test_a_menu_searches_for_what_it_says_whatever_the_row_became():
    """The capture goes on writing to the row, and a port can go to another program."""
    run_gui(CONNECTIONS + """
        app.proc_map = {443: "chrome.exe"}
        row = conn(443, proc="", local_port=443, scoped=False, scoped_packets=0)
        show(row)
        right_click(0, "proc")
        assert "chrome.exe" in menu.commands[page.ONLY_INDEX]["label"]
        app.proc_map = {443: "python.exe"}
        run(page.ONLY_INDEX)
        assert page.search_var.get() == "proc:chrome.exe", page.search_var.get()

        page.search_var.set("")
        right_click(0, "scoped")
        row["scoped"] = True
        run(page.ONLY_INDEX)
        assert page.search_var.get() == "scoped:no", page.search_var.get()
    """)


def test_a_name_is_told_apart_among_all_the_connections():
    """Not among the newest two hundred: an older ``svchost.exe`` was hidden with ``host.exe``."""
    run_gui(CONNECTIONS + """
        newest = [conn(port, proc="host.exe") for port in range(1, 300)]
        show(*newest)
        everything = [*newest, conn(9000, proc="svchost.exe")]
        app.engine.connections_snapshot = lambda limit=200: everything[:limit]
        right_click(0, "proc")
        run(page.HIDE_INDEX)
        assert page.search_var.get().startswith("proc:!re:^host"), page.search_var.get()
    """)


def test_a_copy_that_meets_a_row_it_cannot_write_gives_the_pointer_back():
    run_gui(BIG_COPY + """
        table.copy(copied.append)
        assert tree.cget("cursor") == "watch"
        table.copying._lines = (1 / 0 for _ in range(1))
        try:
            turn()
            raise SystemExit("the fault was swallowed")
        except ZeroDivisionError:
            pass
        assert tree.cget("cursor") == "" and not waiting and not copied and not table.copying._made
    """)


def test_a_copy_under_way_ends_with_the_next_one_or_with_the_table():
    run_gui(BIG_COPY + """
        table.copy(lambda text: copied.append("the first"))
        first = dict(waiting)
        table.select_keys(["k5"])
        table.copy(copied.append)
        assert not waiting and len(copied) == 1 and copied[0] != "the first", copied
        table.select_all()
        table.copy(copied.append)
        assert len(waiting) == 1
        for bound in tree.bindings["<Destroy>"]:
            bound(None)
        assert not waiting and len(copied) == 1 and not table.copying._made, "it went on for a dead table"
    """)


def test_a_drag_goes_on_when_the_rows_leave():
    run_gui(CONNECTIONS + """
        show(conn(443), conn(80))
        header.drag.press("proto", 300)
        edge = header.edges()[0][1]
        assert header.drag.motion(edge) and header.drag.carrying
        show()
        header.drag.release()
        assert header.order[0] == "proto", header.order
    """)


def test_a_row_that_turns_up_above_the_view_turns_no_stripe_over():
    """The view stays on the row it was on (``keep_view``) - and so does each background:
    a stripe is a mark a person follows across the table."""
    run_gui(CONNECTIONS + """
        rows = [conn(port) for port in range(1, 200)]
        show(*rows)
        table.set_offset(40)

        def striped():
            return {table.items[table.offset + at]["key"]: "stripe" in tree.tags[slot]
                    for at, slot in enumerate(table._slots) if table.offset + at < len(table.items)}

        before = striped()
        assert set(before.values()) == {True, False}, "there are no stripes to compare"
        show(conn(900), *rows, keep_view=True)
        after = striped()
        assert table.offset == 41 and len(set(before) & set(after)) > 5
        assert {k: after[k] for k in before if k in after} == {k: v for k, v in before.items() if k in after}
    """)


def test_a_tip_about_a_column_goes_with_the_column():
    run_gui(CONNECTIONS + """
        tree.identify_region = lambda x, y: "heading"
        tree.identify_column = lambda x: "#1"
        over = types.SimpleNamespace(x=5, y=5, x_root=5, y_root=5)
        for bound in tree.bindings["<Motion>"]:
            bound(over)
        assert header._tip_column == header.shown()[0]
        header._show_tip(header._tip_column, 5, 5)
        assert header._tip_window is not None
        header.hide(header.shown()[0])
        assert header._tip_window is None, "the tip outlived its column"
        header._show_tip("proc", 5, 5)                          # its timer, a moment late
        assert header._tip_window is None, "a tip about a column nobody points at"
    """)


def test_an_answer_that_comes_after_its_table_is_dropped():
    """The "Columns" window waits; behind it the language changes or the tool's window
    closes, and only then comes OK."""
    run_gui(CONNECTIONS + """
        from beantester.gui import columns_dialog

        def table_goes_first(*_args):
            app._build_ui()
            return tuple(reversed(names)), frozenset()

        columns_dialog.choose = table_goes_first
        was = header.order
        header.choose()
        assert not header.alive() and header.order == was
        assert "connections" not in app.ui.get("tables"), app.ui.get("tables")
        fresh = app.pages["connections"].table.header
        assert fresh.layout() == fresh.standard()

        # and everything else a late event can ask of the dead one does nothing
        event = types.SimpleNamespace(x=5, y=5, x_root=5, y_root=5, state=0)
        for sequence in ("<Button-1>", "<B1-Motion>", "<ButtonRelease-1>", "<Double-Button-1>",
                         "<Motion>", "<Escape>", "<FocusOut>", "<<ContextMenu>>"):
            for bound in tree.bindings[sequence]:
                bound(event)
        header.reset_columns()
        header.hide("proc")
        header.move("pid", "proc")
        asked = []
        columns_dialog.choose = lambda *a, **k: asked.append(1)
        header.choose()
        assert not asked, "a window about the columns of a table that is gone"
        assert "connections" not in app.ui.get("tables"), app.ui.get("tables")
    """)


def test_the_heading_menu_asks_again_whether_it_may():
    """Open on a column while the "Columns" window or another way hides the rest: the
    entry was live when the menu was drawn, and must still not hide the last column."""
    run_gui(CONNECTIONS + """
        from beantester.gui.widgets.table_header import HeaderMenu
        opened = HeaderMenu(header)
        opened.show("proc", 5, 5)
        assert opened.menu.entry_states[opened.HIDE]["foreground"] == LIVE
        header.set_layout(header.layout()._replace(hidden=frozenset(names) - {"proc"}))
        opened.menu.commands[opened.HIDE]["command"]()
        opened.menu.commands[opened.RIGHT]["command"]()
        assert header.shown() == ["proc"], header.shown()

        opened.show("proc", 5, 5)                               # and its own column gone
        header.set_layout(header.standard()._replace(hidden=frozenset({"proc"})))
        for entry in (opened.HIDE, opened.LEFT, opened.RIGHT):
            opened.menu.commands[entry]["command"]()
        assert header.hidden == {"proc"} and header.order == tuple(names)
    """)


def test_hiding_everything_that_was_on_screen_says_so():
    """"Hide" on the only program there: the rows are gone because of the search, and the
    empty table says that and not that nothing was captured."""
    run_gui(CONNECTIONS + """
        from beantester.i18n import T
        show(conn(443), conn(80))
        right_click(0, "proc")
        run(page.HIDE_INDEX)
        assert page.search_var.get() == "proc:!chrome.exe", page.search_var.get()
        request = {"engine": app.engine, "query": page.search_var.get(), "now": 5.0, "proc_map": {},
                   "sort": dict(table.sort), "limit": app.row_limit()}
        page._apply(page._build_model(request))
        assert not table.items and table._empty_text == "tables.no_conns_match", table._empty_text
    """)


def test_a_cell_with_nothing_in_it_offers_nothing_to_search_for():
    run_gui(CONNECTIONS + """
        show(conn(443, proc="", pid=None, proto="ICMP", remote_port=None, local_port=None))
        both = {page.ONLY_INDEX, page.HIDE_INDEX}
        for column in ("proc", "pid", "remote_port", "packets"):
            assert not both & right_click(0, column), column
            run(page.ONLY_INDEX)                                # greyed out, and it still runs
            assert page.search_var.get() == "", (column, page.search_var.get())
        assert both <= right_click(0, "proto")
        assert page.copying.VALUE in right_click(0, "proto")
        assert page.copying.VALUE not in right_click(0, "remote_port")
        page.pause_var.set(True)
        assert not both & right_click(0, "proto"), "a frozen table does not answer the search"
    """)


def test_a_socket_that_left_is_still_the_one_the_menu_is_about():
    run_gui(SOCK + textwrap.dedent("""
        panel = open_sockets()
        settle(panel)
        select_port(panel, 50001)
        panel.table._menu_row = panel.table._row_as_it_is(panel.table.selected_keys()[0], "pid")
        panel._show_menu(0, 0)
        panel.table.set_model([], render=panel.table._render, key_of=panel.table._key_of)
        panel._limit()
        limited = (app.vars["dst_ip"].get(), app.vars["dst_port"].get())
        assert limited == ("fe80::5", "443"), limited
        panel._target()
        assert app.vars["target"].get() == "chrome.exe", app.vars["target"].get()
    """))
