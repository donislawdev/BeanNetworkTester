"""Connections page columns added on top of the traffic split: pid, "impaired?",
dropped, avg, the impaired-row highlight tag, and the traffic-totals footer.

Driven through the real ConnsPage on the fake tkinter so the render tuple, the
column set, the tag callback and the footer label are exercised end to end - the
render tuple must stay the same length as COLUMNS or the table silently misaligns.
"""
from gui_harness import run_gui


def test_connection_columns_tag_and_footer():
    run_gui('''
        page = app.pages["connections"]
        app.engine.now_ref = lambda: 100.0
        # Target chrome's port only. svchost carries scoped=True from EARLIER in the
        # session (impaired before the target was narrowed) and its port is NOT in the
        # current target. The column and the row highlight are now ONE signal - the
        # stored scoped record - so they must AGREE: svchost reads "yes" AND is
        # highlighted. (Before, the column read the record while the highlight asked
        # the LIVE target, so svchost was "yes" with no colour - the exact mismatch
        # that read as "something is wrong with the connections table".)
        app.engine.core.set_target(True, {5000})
        rows = [
            dict(local_port=5000, remote_ip="1.1.1.1", remote_port=443, proto="TCP",
                 packets=10, bytes=10240, bytes_in=8192, bytes_out=2048,
                 sent=10240, sent_in=8192, sent_out=2048, dropped=3,
                 scoped=True, pid=1234, first=90.0, last=99.0, dir="out", proc="chrome.exe"),
            dict(local_port=5001, remote_ip="192.168.0.5", remote_port=80, proto="TCP",
                 packets=4, bytes=4096, bytes_in=0, bytes_out=4096,
                 sent=4096, sent_in=0, sent_out=4096, dropped=0,
                 scoped=True, pid=None, first=95.0, last=98.0, dir="out", proc="svchost.exe"),
            # A DNS answer: ninety bytes, in the same table as the kilobyte flows
            # above. Under the old fixed-KB rendering this row read "0.1" and
            # "0.0" - "nothing happened" on a row that exists because it did.
            dict(local_port=5002, remote_ip="8.8.8.8", remote_port=53, proto="UDP",
                 packets=2, bytes=90, bytes_in=90, bytes_out=0,
                 sent=90, sent_in=90, sent_out=0, dropped=0,
                 scoped=False, pid=777, first=97.0, last=99.0, dir="in", proc="dns.exe"),
            # A relay of a call (ice.py): its token in the ICE cell.
            dict(local_port=5003, remote_ip="1.0.0.1", remote_port=3478, proto="UDP",
                 packets=6, bytes=600, bytes_in=300, bytes_out=300,
                 sent=600, sent_in=300, sent_out=300, dropped=0, ice="TURN", ice_n=0,
                 scoped=False, pid=778, first=97.0, last=99.0, dir="in", proc="call.exe"),
        ]
        app.engine.connections_snapshot = lambda limit=None: rows
        req = {"engine": app.engine, "query": "", "sort": {"col": "dropped", "reverse": True},
               "limit": app.row_limit(), "now": 100.0, "proc_map": {}}
        page._apply(page._build_model(req))

        # the render tuple must line up with the columns
        assert len(page.table.columns) == 23, page.table.columns
        assert all(len(vals) == 23 for _key, vals, _tags in page.table.rows)
        model = {vals[0]: (dict(zip(page.table.columns, vals)), tags)
                 for _key, vals, tags in page.table.rows}

        chrome_vals, chrome_tags = model["chrome.exe"]
        svc_vals, svc_tags = model["svchost.exe"]
        dns_vals, _dns_tags = model["dns.exe"]
        call_vals, _call_tags = model["call.exe"]

        assert str(chrome_vals["pid"]) == "1234", chrome_vals
        assert chrome_vals["ice"] == "" and dns_vals["ice"] == "", dns_vals
        assert call_vals["ice"] == "TURN", call_vals
        assert chrome_vals["scoped"] == bnt.T("conns.yes"), chrome_vals
        assert str(chrome_vals["dropped"]) == "3", chrome_vals
        assert chrome_vals["loss"] == "30.0" and svc_vals["loss"] == "0", chrome_vals
        assert svc_vals["pid"] == "", svc_vals                       # pid None -> blank

        # where the address leads, and how fast the data came: 10 KB in 9 seconds
        assert chrome_vals["net"] == bnt.T("conns.net_internet"), chrome_vals
        assert svc_vals["net"] == bnt.T("conns.net_lan"), svc_vals
        assert chrome_vals["speed"] == "1 KB/s", chrome_vals
        assert dns_vals["speed"] == "<1 KB/s", "small is not nothing: %r" % (dns_vals,)

        # column and highlight AGREE for every row - one stored signal:
        assert chrome_vals["scoped"] == bnt.T("conns.yes") and "impaired" in chrome_tags, \
            (chrome_vals, chrome_tags)
        # svchost: stored "yes" AND highlighted, even though its port is out of the
        # current target (this is the fix - it used to be "yes" with an empty tag).
        assert svc_vals["scoped"] == bnt.T("conns.yes") and "impaired" in svc_tags, \
            (svc_vals, svc_tags)

        # Each traffic cell carries the unit that fits its OWN value, so the
        # kilobyte flows and the ninety-byte one are readable in one column.
        assert chrome_vals["down"] == "8.00 KB", chrome_vals
        assert chrome_vals["up"] == "2.00 KB", chrome_vals
        assert svc_vals["up"] == "4.00 KB", svc_vals
        assert dns_vals["down"] == "90 B" and dns_vals["up"] == "0 B", dns_vals
        assert dns_vals["kb"] == "90 B" and dns_vals["down_seen"] == "90 B", dns_vals
        # avg is a PACKET size and stays in bytes: "45", not "45 B" and not "0.04 KB"
        assert dns_vals["avg"] == "45", dns_vals

        # footer sums every filtered flow, including the one the old rendering
        # rounded away (down 8192 + 0 + 90 + 300 B, up 2048 + 4096 + 0 + 300 B)
        footer = page.totals.kw["text"]
        assert "8.38 KB" in footer and "6.29 KB" in footer, footer
        assert "14.7 KB" in footer, footer
    ''')


def test_a_portless_row_renders_empty_port_cells_and_is_not_searchable_as_none():
    """A ping row has no ports. Passed straight through, None reaches Tk and
    renders as the literal string "None" - and the search blob would read
    "8.8.8.8:none", making every ping row a hit for the term "none"."""
    run_gui('''
        page = app.pages["connections"]
        app.engine.now_ref = lambda: 100.0
        rows = [dict(local_port=None, remote_ip="8.8.8.8", remote_port=None, proto="ICMP",
                     packets=12, bytes=1176, bytes_in=588, bytes_out=588, dropped=0,
                     scoped=True, pid=None, first=90.0, last=99.0, dir="out", proc="")]
        app.engine.connections_snapshot = lambda limit=None: rows
        req = {"engine": app.engine, "query": "", "sort": {"col": "packets", "reverse": True},
               "limit": app.row_limit(), "now": 100.0, "proc_map": {}}
        page._apply(page._build_model(req))

        _key, vals, _tags = page.table.rows[0]
        cells = dict(zip(page.table.columns, vals))
        assert cells["proto"] == "ICMP", cells
        assert cells["remote_port"] == "" and cells["local_port"] == "", (
            "port cells must be blank", cells)
        assert "None" not in [str(v) for v in vals], vals

        from beantester.views import filter_sort_connections
        assert filter_sort_connections(rows, query="none") == [], "searching 'none' matched a ping row"
        assert len(filter_sort_connections(rows, query="8.8.8.8")) == 1, "the address must still match"
    ''')


def test_the_impaired_column_shows_the_share_of_a_split_connection():
    """A call scope splits ONE flow: a call's checks and its media share a port pair.
    With only the checks in scope the column read "yes" while the media all passed.

    "yes" is every packet, "no" none, a share is between them - rounded DOWN and
    never "100%" (that is "yes") nor "0%" (that is "no"). The sort is the order of
    what is shown, and a share is highlighted like "yes"."""
    run_gui('''
        page = app.pages["connections"]
        app.engine.now_ref = lambda: 100.0
        app.engine.core.set_call_parts(checks=True)
        def row(port, packets, scoped_packets, proc, **extra):
            return dict(dict(local_port=port, remote_ip="10.0.0.20", remote_port=50001,
                             proto="UDP", packets=packets, bytes=packets * 100,
                             bytes_in=0, bytes_out=packets * 100, sent=0, sent_in=0,
                             sent_out=0, dropped=0, scoped=scoped_packets > 0,
                             scoped_packets=scoped_packets, pid=1, first=90.0, last=99.0,
                             dir="out", proc=proc), **extra)
        rows = [row(5000, 400, 400, "all.exe"),
                row(5001, 4000, 3999, "almost.exe"),
                row(5002, 40, 39, "most.exe"),
                row(5003, 400, 1, "checks.exe"),
                row(5004, 400, 0, "none.exe"),
                # a row made by hand without the count: its flag answers
                {k: v for k, v in row(5005, 7, 7, "flag.exe").items()
                 if k != "scoped_packets"}]
        app.engine.connections_snapshot = lambda limit=None: rows
        req = {"engine": app.engine, "query": "", "sort": {"col": "scoped", "reverse": False},
               "limit": app.row_limit(), "now": 100.0, "proc_map": {}}
        page._apply(page._build_model(req))

        model = {vals[0]: (vals, tags) for _key, vals, tags in page.table.rows}
        place = list(page.table.columns).index("scoped")
        cell = {name: vals[place] for name, (vals, _tags) in model.items()}
        assert cell["all.exe"] == bnt.T("conns.yes"), cell
        assert cell["flag.exe"] == bnt.T("conns.yes"), cell
        assert cell["none.exe"] == bnt.T("conns.no"), cell
        assert cell["almost.exe"] == "99%", cell       # 99.975%: never "100%"
        assert cell["most.exe"] == "97%", cell         # 97.5%, rounded down
        assert cell["checks.exe"] == "<1%", cell       # 0.25%: never "0%"
        assert "impaired" in model["checks.exe"][1], model["checks.exe"]
        assert "impaired" not in model["none.exe"][1], model["none.exe"]

        order = [vals[0] for _key, vals, _tags in page.table.rows]
        assert order.index("none.exe") < order.index("checks.exe") < order.index("most.exe") \\
            < order.index("almost.exe") < order.index("all.exe"), order
    ''')


def test_the_columns_that_come_hidden_wait_to_be_asked_for():
    """Loss shows on a first start; the four others are in the "Columns" window. Shown
    once, they come back after a restart - and "Default columns" hides them again."""
    run_gui('''
        from beantester.gui.pages.conns import COLUMNS, OFF
        header = app.pages["connections"].table.header
        assert header.shown() == [c for c in COLUMNS if c not in OFF], header.shown()
        assert "loss" in header.shown() and OFF == ("net", "speed", "first", "last")
        header._rearrange(header.order, header.hidden - {"first", "net"})
        app._build_ui()
        header = app.pages["connections"].table.header
        assert header.hidden == {"speed", "last"}, header.hidden
        assert app.ui.get("tables")["connections"] == {"shown": ["net", "first"]}
        header.reset_columns()
        assert header.hidden == set(OFF) and app.ui.get("tables")["connections"] == {}
    ''')


def test_first_and_last_say_the_time_of_day_the_packets_came():
    run_gui('''
        import time
        from beantester.views import day_or_time
        page = app.pages["connections"]
        noon = time.mktime((2026, 3, 14, 12, 0, 0, 0, 0, -1))
        clock = app.engine.row_clock
        clock._known = ((), False)
        clock.note(1000.0, noon)
        row = dict(proc="a.exe", remote_ip="8.8.8.8", proto="TCP", packets=2, dropped=0,
                   first=1000.0, last=1090.0)
        cells = dict(zip(page.table.columns, page._render(row)))
        assert cells["first"] == day_or_time(noon) == "2026-03-14 12:00", cells["first"]
        assert cells["last"] == "2026-03-14 12:01", cells["last"]
        bare = {k: v for k, v in row.items() if k not in ("first", "last")}
        cells = dict(zip(page.table.columns, page._render(bare)))
        assert (cells["first"], cells["last"], cells["speed"]) == ("", "", ""), cells
    ''')


def test_the_speed_cell_uses_the_unit_the_statistics_use():
    run_gui('''
        page = app.pages["connections"]
        row = dict(proc="a.exe", remote_ip="8.8.8.8", proto="TCP", packets=2, dropped=0,
                   sent=3 * 1024 * 1024, first=0.0, last=2.0)
        place = list(page.table.columns).index("speed")
        assert page._render(row)[place] == "1536 KB/s", page._render(row)[place]
        app.set_pref("rate_unit", "mb")
        page.refresh(force=True)
        assert page._render(row)[place] == "1.50 MB/s", page._render(row)[place]
        assert page._render(dict(row, sent=10))[place] == "<0.01 MB/s"
        assert page._render(dict(row, sent=0))[place] == "0.00 MB/s"
    ''')


def test_two_portless_rows_to_one_address_keep_separate_identities():
    """The widget's key index is a dict, so two rows sharing a key means one of
    them cannot be selected or scrolled to. Portless rows have no ports to tell
    them apart, so the protocol has to be part of the identity - ping and, say,
    ESP to the same VPN gateway are two rows."""
    run_gui('''
        page = app.pages["connections"]
        app.engine.now_ref = lambda: 100.0
        rows = [dict(local_port=None, remote_ip="10.8.0.1", remote_port=None, proto="ICMP",
                     packets=5, bytes=490, bytes_in=245, bytes_out=245, dropped=0,
                     scoped=True, pid=None, first=90.0, last=99.0, dir="out", proc=""),
                dict(local_port=None, remote_ip="10.8.0.1", remote_port=None, proto="IP",
                     packets=9, bytes=900, bytes_in=400, bytes_out=500, dropped=0,
                     scoped=True, pid=None, first=91.0, last=99.0, dir="out", proc="")]
        app.engine.connections_snapshot = lambda limit=None: rows
        req = {"engine": app.engine, "query": "", "sort": {"col": "packets", "reverse": True},
               "limit": app.row_limit(), "now": 100.0, "proc_map": {}}
        page._apply(page._build_model(req))

        keys = [key for key, _vals, _tags in page.table.rows]
        assert len(set(keys)) == 2, ("both rows must have their own identity", keys)
        index = page.table._ensure_index()
        assert len(index) == 2, ("the key index collapsed a row", index)
    ''')


def test_numeric_columns_are_right_aligned_and_the_registry_is_honest():
    """Numbers line up by order of magnitude, which is why a column of them is
    worth reading down at all. Everything used to be anchored west, in one loop
    over the columns, so 9 and 1000000 started at the same pixel.

    Read from the page's NUMERIC registry rather than from a list retyped here:
    a test that repeats the answer cannot catch the registry drifting from the
    columns it describes, which is the failure this alignment had in the first
    place.
    """
    run_gui('''
        from beantester.gui.pages import conns

        page = app.pages["connections"]
        tree = page.table.tree

        assert conns.NUMERIC <= set(conns.COLUMNS), \
            "NUMERIC names columns that do not exist: %r" % (
                conns.NUMERIC - set(conns.COLUMNS))

        for col in conns.COLUMNS:
            want = ("e" if col in conns.NUMERIC
                    else "center" if col in conns.CENTERED else "w")
            got = tree.column(col, "anchor")
            assert got == want, "%s anchored %r, wanted %r" % (col, got, want)

        # A right-aligned cell sits on its column's right edge and a left-aligned
        # neighbour on its own left edge, so the two TOUCH - that is how the first
        # build after this change rendered "67400 TCP" and "550 tak" as one value.
        # ttk offers no per-cell padding, so nothing but alignment can fix it, and
        # nothing but this check can stop it coming back with the next column.
        cols = list(conns.COLUMNS)
        touching = [(a, b) for a, b in zip(cols, cols[1:])
                    if a in conns.NUMERIC and b not in conns.NUMERIC
                    and b not in conns.CENTERED]
        assert not touching,             "a number is left touching the text beside it: %r" % touching

        # the ones the audit named, spelled out so a shrinking registry is caught
        for col in ("pid", "packets", "dropped", "down", "up", "kb", "avg"):
            assert col in conns.NUMERIC, "%s stopped counting as a number" % col
        for col in ("proc", "proto", "remote_ip", "scoped"):
            assert col not in conns.NUMERIC, "%s is not a quantity" % col
    ''')


def test_an_impaired_row_is_not_marked_by_colour_alone():
    """WCAG 1.4.1 level A: colour may not be the only visual carrier.

    The text column "impaired?" used to be the other one - then the column
    chooser shipped (2026-08-02) and the user could hide it, which put the row
    back on colour alone. The second signal therefore has to be something no
    column setting can remove, which rules out a marker inside a cell: every
    cell belongs to a column and every column can be hidden.
    """
    run_gui('''
        from beantester.gui import theme

        style = theme.CONN_COLORS["impaired"]
        assert "foreground" in style, "the colour itself went missing"
        non_colour = set(style) - {"foreground", "background"}
        assert non_colour, \
            "impaired rows carry colour and nothing else: %r" % style

        page = app.pages["connections"]
        applied = page.table.tree.tag_styles.get("impaired", {})
        assert set(applied) - {"foreground", "background"}, \
            "the table did not apply the non-colour signal: %r" % applied
    ''')


def test_the_table_is_reachable_and_readable_without_a_mouse():
    """WCAG 2.1.1, and the way testers actually work.

    Two tables carry a search box and neither had Ctrl+F; the context menu hung
    on <Button-3> alone, so there was no keyboard path to it at all - while
    services.msc and the console have had Shift+F10 since forever.

    Ctrl+F is bound on the ROOT rather than on the entry: a shortcut that only
    works once the caret is already in the box is not a shortcut. It brings the
    page forward first, so "find" answers the same wherever the user was.
    """
    run_gui('''
        page = app.pages["connections"]
        app.select_page("control")

        root_binds = set(root.bindings)
        assert "<Control-f>" in root_binds, \
            "no Ctrl+F on the main window: %r" % sorted(root_binds)

        page.focus_search()
        assert app.current_page() is page, \
            "Ctrl+F did not bring the Connections page forward"
        assert root.focus_get() is page._search_entry, \
            "the caret did not land in the search box"

        # The menu key is spelled per platform and Tk RAISES on a spelling it
        # does not know, so the test has to ask for the same one the code binds -
        # asserting "<App>" everywhere is the Windows-only assumption that broke
        # the Linux render check in the first place.
        import sys as _sys
        tree_binds = set(page.table.tree.bindings)
        menu_key = "<App>" if _sys.platform == "win32" else "<Menu>"
        for seq in ("<Shift-F10>", menu_key):
            assert seq in tree_binds, "no keyboard route to the menu: %s" % seq

        # ...and it refuses when there is no row to act on, exactly as the mouse
        # route refuses on an empty table
        page.table.select_keys([])
        assert page.table.row_menu_from_keyboard() == "break"

        # What is BOUND, not only which handler exists: every route is fired
        # through the callback the widget holds, on a real row, and must post the
        # menu. Calling the handlers by name proved nothing about the bindings.
        values = ["-"] * len(page.table.columns)
        values[0] = "chrome.exe"
        page.table.sync([("r1", tuple(values))])

        class Ev:
            x = y = x_root = y_root = 10

        tree = page.table.tree
        for seq in ("<<ContextMenu>>", "<Shift-F10>", menu_key):
            page.menu.posted = 0
            tree.row_at = page.table._slots[0]
            page.table.select_keys(["r1"])
            for callback in tree.bindings[seq]:
                callback(Ev())
            assert page.menu.posted == 1, "%s did not open the menu" % seq
        # the middle button is not a context menu (Tk maps <<ContextMenu>> per platform)
        assert "<Button-2>" not in tree_binds, sorted(tree_binds)
    ''')


def test_an_empty_table_says_so_instead_of_showing_a_blank_rectangle():
    """The count underneath read "0 of N"; the table itself said nothing.

    A blank table is equally consistent with "nothing matched" and "something
    broke". Since the search box learned column qualifiers, the empty view is
    common rather than rare - a half-typed `port:44` on the way to `port:443`
    correctly matches nothing.
    """
    run_gui('''
        page = app.pages["connections"]
        table = page.table
        note = table._empty_note
        assert note is not None, "the Connections table declares no empty note"

        # nothing typed and no session: START is the one thing to do (UX audit
        # 2026-11-13, UX-GUI-016) - "as soon as traffic goes through" did not say it
        page.search_var.set("")
        page._apply({"rows": [], "total": 0, "limit": 0,
                     "totals": {"down": 0, "up": 0, "total": 0}, "scope_active": False})
        assert "place" in note.kw, "nothing was shown on an empty table"
        assert note.kw.get("text") == bnt.T("tables.no_conns_stopped"), \
            "wrong reason with no session: %r" % note.kw.get("text")

        # nothing typed, a session running: an empty table means no traffic YET,
        # and "nothing matches your search" to someone who never searched is a lie
        app.running = True
        page._apply({"rows": [], "total": 0, "limit": 0,
                     "totals": {"down": 0, "up": 0, "total": 0}, "scope_active": False})
        assert note.kw.get("text") == bnt.T("tables.no_conns_yet"),             "wrong reason with no search typed: %r" % note.kw.get("text")

        # ...and with a query typed, the other reason
        page.search_var.set("port:44")
        page._apply({"rows": [], "total": 9, "limit": 0,
                     "totals": {"down": 0, "up": 0, "total": 0}, "scope_active": False})
        assert note.kw.get("text") == bnt.T("tables.no_conns_match"),             "wrong reason with a search typed: %r" % note.kw.get("text")

        table.set_model([("k", ("a",) * len(table.columns))], render=lambda i: i[1],
                        key_of=lambda i: i[0])
        assert "place" not in note.kw, \
            "the note stayed over a table that has rows again"
    ''')


def test_columns_to_show_adds_only_what_the_saved_layout_never_knew():
    from beantester.gui.pages import conns

    # Every column added since: the ones that come hidden are taken out again by the
    # layout itself (``keep_off``), which is not this function's business.
    since = ["ice", "net", "loss", "speed", "first", "last"]
    cases = {
        "nothing saved: every column shows": (conns.columns_to_show(None, None), None),
        "an empty layout is no layout": (conns.columns_to_show([], list(conns.COLUMNS)), None),
        "a layout from before the list of known columns gets the new ones":
            (conns.columns_to_show(["proc", "pid"], None), ["proc", "pid", *since]),
        "a list that is not a list counts as that old layout":
            (conns.columns_to_show(["proc"], "garbage"), ["proc", *since]),
        "a layout that knew every column is left alone":
            (conns.columns_to_show(["proc"], list(conns.COLUMNS)), ["proc"]),
        # a hand-edited ui.json: a dict is unhashable, and it reached a set
        "a saved id that is not a string is left out":
            (conns.columns_to_show(["proc", {}, 7], list(conns.COLUMNS)), ["proc"]),
        "a layout of nothing but such ids is no layout":
            (conns.columns_to_show([{}], list(conns.COLUMNS)), None),
        "a known list with one in it counts as that old layout":
            (conns.columns_to_show(["proc"], ["proc", {}]), ["proc", *since]),
    }
    for name, (got, wanted) in cases.items():
        assert got == wanted, (name, got)
    # frozen: it is what a layout saved by those builds knew, whatever is added later
    assert len(conns.COLUMNS_BEFORE_KNOWN) == 17 and "ice" not in conns.COLUMNS_BEFORE_KNOWN, \
        "COLUMNS_BEFORE_KNOWN is the list the old layouts knew: never add to it"


def test_a_row_limit_no_number_can_hold_is_the_default_not_an_error():
    """``int(float("1e400"))`` raised on every refresh: the table stood still and the log
    said "internal error", while the field only looked half-typed."""
    run_gui("""
        from beantester import DEFAULT_SETTINGS
        page = app.pages["connections"]
        app.select_page("connections")
        limits = {}
        for text in ("inf", "1e400", "nan", "abc", "-5", "", "25"):
            app.vars["row_limit"].set(text)
            page.refresh(force=True)
            limits[text] = app.row_limit()
        default = DEFAULT_SETTINGS["row_limit"]
        assert limits == {"inf": default, "1e400": default, "nan": default, "abc": default,
                          "-5": 0, "": 0, "25": 25}, limits
    """)
