"""The two CSV exports: the connection snapshot (App.export_connections_csv) and
the appended session stats (App.export_csv).

Nothing exercised either export before this. The connection export is guarded so its
contract - the columns mirroring the table, the raw byte split, and honouring the
current search and sort - cannot silently drift. The stats export is guarded for its
append-and-rotate behaviour: a changed column set must roll the old file aside instead
of misaligning rows against a stale header.
"""
import re
from types import SimpleNamespace

from beantester.gui import csv_export
from beantester.i18n import T
from gui_harness import run_gui


def test_export_connections_csv_writes_the_current_view():
    run_gui('''
        import os, tempfile, csv
        import beantester.gui.csv_export as m
        path = os.path.join(tempfile.mkdtemp(), "conns.csv")
        m.CONNECTIONS_CSV_FILE = path
        m.ask_path = lambda app, default: default   # "Save as" answers with the path the test chose

        app.engine.now_ref = lambda: 10.0
        app.engine.connections_snapshot = lambda limit=None: [
            # chrome was impaired: it offered 2048 down and only 1024 arrived
            # ...and only 3 of its 4 packets were in scope: the target came after one
            dict(local_port=51000, remote_ip="1.1.1.1", remote_port=443, proto="TCP",
                 packets=4, bytes=3072, bytes_in=2048, bytes_out=1024,
                 sent=2048, sent_in=1024, sent_out=1024, dropped=3,
                 scoped=True, scoped_packets=3, pid=1234, first=2.0, last=9.0, dir="in",
                 proc="chrome.exe"),
            # svchost was untouched: delivered == captured
            dict(local_port=51001, remote_ip="8.8.8.8", remote_port=53, proto="UDP",
                 packets=2, bytes=600, bytes_in=100, bytes_out=500,
                 sent=600, sent_in=100, sent_out=500, dropped=0, ice="STUN", ice_n=0,
                 scoped=False, pid=None, first=5.0, last=8.0, dir="out", proc="svchost.exe"),
        ]
        app.conn_query = ""
        app.conn_sort = {"col": "up", "reverse": True}     # sort by upload, desc
        app.export_connections_csv().join(20)   # the export runs off-thread now
        app._logview.drain()   # ...and a worker's log line lands on the next tick

        rows = list(csv.reader(open(path, newline="", encoding="utf-8")))
        # the header mirrors the table's columns
        assert rows[0] == ["process", "pid", "proto", "remote_ip", "remote_port",
                           "local_port", "packets", "impaired", "dropped",
                           "delivered_down_bytes", "delivered_up_bytes",
                           "delivered_total_bytes",
                           "captured_down_bytes", "captured_up_bytes",
                           "captured_total_bytes",
                           "avg_bytes", "duration_s", "idle_s", "ice",
                           "packets_in_scope"], rows[0]
        # sorted by delivered upload desc: chrome (1024) before svchost (500)
        assert rows[1][0] == "chrome.exe" and rows[2][0] == "svchost.exe", rows
        chrome, svc = rows[1], rows[2]
        assert chrome[1] == "1234", chrome            # pid
        assert chrome[7] == "yes" and chrome[8] == "3", chrome   # impaired, dropped
        assert svc[1] == "" and svc[7] == "no" and svc[8] == "0", svc
        # delivered first, then captured - and for chrome they DIFFER, which is
        # the whole point: 2048 B were offered downstream, 1024 B arrived
        assert chrome[9:12] == ["1024", "1024", "2048"], chrome
        assert chrome[12:15] == ["2048", "1024", "3072"], chrome
        # an untouched flow has the two pairs equal
        assert svc[9:12] == ["100", "500", "600"], svc
        assert svc[12:15] == ["100", "500", "600"], svc
        # avg_bytes is CAPTURED bytes per captured packet (3072 / 4 = 768)
        assert chrome[15] == "768", chrome
        assert chrome[16] == "7.0" and chrome[17] == "1.0", chrome
        # the ICE token after the columns above, blank where the flow carried no STUN
        assert chrome[18] == "" and svc[18] == "STUN", (chrome, svc)
        # the packets in scope LAST: "impaired" stays yes/no, the count says how much.
        # svchost's row has no count (made by hand), so its flag answers: none.
        assert chrome[7] == "yes" and chrome[19] == "3", chrome
        assert svc[19] == "0", svc
        # atomic overwrite leaves no temp file behind
        left = os.listdir(os.path.dirname(path))
        assert left == ["conns.csv"], left
    ''')


def test_a_failed_connections_export_leaves_no_tmp_file_behind():
    """The export writes a temp file beside the real one and renames it. When the
    write blew up, the temp file stayed on disk for the user to find and wonder
    about - and the next export silently overwrote it, so the litter was not even
    stable. `jsonfile.write_json` has cleaned up after itself for a while; this is
    the same guarantee for the same reason.

    The failure is forced from inside the row loop (a row whose timestamps cannot
    be subtracted), so the temp file definitely exists by the time it happens.
    """
    run_gui('''
        import os, tempfile
        import beantester.gui.csv_export as m
        path = os.path.join(tempfile.mkdtemp(), "conns.csv")
        m.CONNECTIONS_CSV_FILE = path
        m.ask_path = lambda app, default: default   # "Save as" answers with the path the test chose

        app.engine.now_ref = lambda: 10.0
        app.engine.connections_snapshot = lambda limit=None: [
            dict(local_port=51000, remote_ip="1.1.1.1", remote_port=443, proto="TCP",
                 packets=4, bytes=3072, bytes_in=2048, bytes_out=1024, dropped=0,
                 scoped=False, pid=None, first="not a number", last="boom",
                 dir="in", proc="chrome.exe"),
        ]
        app.conn_query = ""
        app.conn_sort = {"col": "packets", "reverse": True}
        app.export_connections_csv().join(20)   # the export runs off-thread now
        app._logview.drain()   # ...and a worker's log line lands on the next tick

        left = os.listdir(os.path.dirname(path))
        assert left == [], ("no half-written temp file, and no real file either", left)
        assert any("csv" in line.lower() or "błąd" in line.lower()
                   for line in app._log_lines), app._log_lines[-3:]
    ''', allow_faults=("unsupported operand type(s) for -",))


def test_export_connections_csv_writes_a_portless_row_with_empty_port_cells():
    """A ping row reaches the export with both ports None. The columns must come
    out EMPTY, not "None" and not shifted - a misaligned row here is silent."""
    run_gui('''
        import os, tempfile, csv
        import beantester.gui.csv_export as m
        path = os.path.join(tempfile.mkdtemp(), "conns.csv")
        m.CONNECTIONS_CSV_FILE = path
        m.ask_path = lambda app, default: default   # "Save as" answers with the path the test chose

        app.engine.now_ref = lambda: 10.0
        app.engine.connections_snapshot = lambda limit=None: [
            dict(local_port=None, remote_ip="8.8.8.8", remote_port=None, proto="ICMP",
                 packets=6, bytes=588, bytes_in=294, bytes_out=294, dropped=0,
                 scoped=True, pid=None, first=2.0, last=9.0, dir="out", proc=""),
        ]
        app.conn_query = ""
        app.conn_sort = {"col": "packets", "reverse": True}
        app.export_connections_csv().join(20)   # the export runs off-thread now
        app._logview.drain()   # ...and a worker's log line lands on the next tick

        rows = list(csv.reader(open(path, newline="", encoding="utf-8")))
        assert len(rows) == 2, rows
        row = rows[1]
        assert len(row) == len(rows[0]), ("row is misaligned against the header", row)
        assert row[2] == "ICMP", row
        assert row[4] == "" and row[5] == "", ("port cells must be empty", row)
        assert "None" not in row, row
        assert row[6] == "6", row                    # packets still line up after them
    ''')


def test_export_connections_csv_honours_the_search():
    run_gui('''
        import os, tempfile, csv
        import beantester.gui.csv_export as m
        path = os.path.join(tempfile.mkdtemp(), "conns.csv")
        m.CONNECTIONS_CSV_FILE = path
        m.ask_path = lambda app, default: default   # "Save as" answers with the path the test chose

        app.engine.now_ref = lambda: 10.0
        app.engine.connections_snapshot = lambda limit=None: [
            dict(local_port=1, remote_ip="1.1.1.1", remote_port=443, proto="TCP",
                 packets=1, bytes=10, bytes_in=10, bytes_out=0,
                 first=0.0, last=1.0, dir="in", proc="chrome.exe"),
            dict(local_port=2, remote_ip="8.8.8.8", remote_port=53, proto="UDP",
                 packets=1, bytes=10, bytes_in=0, bytes_out=10,
                 first=0.0, last=1.0, dir="out", proc="svchost.exe"),
        ]
        app.conn_query = "chrome"                          # only one row matches
        app.conn_sort = {"col": "up", "reverse": True}
        app.export_connections_csv().join(20)   # the export runs off-thread now
        app._logview.drain()   # ...and a worker's log line lands on the next tick

        rows = list(csv.reader(open(path, newline="", encoding="utf-8")))
        assert len(rows) == 2, rows            # header + the single matching row
        assert rows[1][0] == "chrome.exe", rows
    ''')


def test_export_connections_csv_avg_matches_the_table_rounding():
    """Regression: the avg column floored in the CSV but rounded in the table.

    A flow at 3070 B over 4 packets is 767.5 B/pkt: the table showed 768, the
    export wrote 767. Both now round through ``views.avg_packet_bytes``.
    """
    run_gui('''
        import os, tempfile, csv
        import beantester.gui.csv_export as m
        from beantester.views import avg_packet_bytes
        path = os.path.join(tempfile.mkdtemp(), "conns.csv")
        m.CONNECTIONS_CSV_FILE = path
        m.ask_path = lambda app, default: default   # "Save as" answers with the path the test chose

        app.engine.now_ref = lambda: 10.0
        row = dict(local_port=1, remote_ip="1.1.1.1", remote_port=443, proto="TCP",
                   packets=4, bytes=3070, bytes_in=3070, bytes_out=0,
                   first=0.0, last=1.0, dir="in", proc="chrome.exe")
        app.engine.connections_snapshot = lambda limit=None: [row]
        app.conn_query = ""
        app.conn_sort = {"col": "bytes", "reverse": True}
        app.export_connections_csv().join(20)   # the export runs off-thread now
        app._logview.drain()   # ...and a worker's log line lands on the next tick

        rows = list(csv.reader(open(path, newline="", encoding="utf-8")))
        avg = rows[0].index("avg_bytes")
        assert rows[1][avg] == "768", rows[1]                 # rounded, not floored 767
        assert rows[1][avg] == str(avg_packet_bytes(row)), rows[1]
    ''')


def test_export_csv_stats_appends_then_rotates_on_a_column_change():
    run_gui('''
        import os, tempfile, csv
        import beantester.gui.csv_export as m
        path = os.path.join(tempfile.mkdtemp(), "stats.csv")
        m.CSV_FILE = path

        # first two exports share a column set: header once, then two data rows.
        # `capture_narrowed` comes from the SESSION, not the counters, and sits
        # between the timestamp and them - it says which world the row's numbers
        # were measured in (see csv_export.CSV_SESSION_COLUMNS).
        app.engine.stats_snapshot = lambda: {"seen": 100, "drop_loss": 5, "queue": 2}
        app.export_csv()
        app.export_csv()
        rows = list(csv.reader(open(path, newline="", encoding="utf-8")))
        assert rows[0] == ["time", "capture_narrowed",
                           "packets_seen", "dropped_loss", "queue_len"], rows[0]
        assert len(rows) == 3, rows                      # header + two rows
        assert rows[1][1:] == ["no", "100", "5", "2"], rows[1]

        # a changed column set must NOT append into the old header - it rolls the
        # old file aside and starts a fresh one
        app.engine.stats_snapshot = lambda: {"seen": 7, "corrupted": 3}
        app.export_csv()
        rows = list(csv.reader(open(path, newline="", encoding="utf-8")))
        assert rows[0] == ["time", "capture_narrowed", "packets_seen", "corrupted"], rows[0]
        assert len(rows) == 2, rows                      # fresh header + one row
        backups = [n for n in os.listdir(os.path.dirname(path))
                   if n != "stats.csv" and n.endswith(".csv")]
        assert len(backups) == 1, backups                # the old file was kept aside
    ''')


def test_both_exports_tell_the_user_the_whole_path():
    """The name alone stopped being an answer when the files left the exe's folder.

    Both exports used to log ``os.path.basename(...)``, which was enough while the
    file landed next to the executable the user had just double-clicked. It is not
    enough now, and nothing else on screen names the directory.
    """
    run_gui('''
        import os, tempfile
        import beantester.gui.csv_export as m
        folder = tempfile.mkdtemp()
        m.CSV_FILE = os.path.join(folder, "stats.csv")
        m.CONNECTIONS_CSV_FILE = os.path.join(folder, "conns.csv")
        m.ask_path = lambda app, default: default   # "Save as" answers with the path the test chose

        lines = []
        app.log = lambda text: lines.append(str(text))

        app.engine.stats_snapshot = lambda: {"seen": 1}
        app.export_csv()

        app.engine.connections_snapshot = lambda limit=None: []
        app.conn_query = ""
        app.conn_sort = {"col": "up", "reverse": True}
        app.export_connections_csv().join(20)   # the export runs off-thread now
        app._logview.drain()   # ...and a worker's log line lands on the next tick

        for name in ("stats.csv", "conns.csv"):
            said = [l for l in lines if name in l]
            assert said, (name, lines)
            assert any(folder in l for l in said), (name, said)
    ''')


def test_a_process_name_cannot_arrive_as_a_spreadsheet_formula():
    """The export is written to be SHARED, and it carries names we did not choose.

    Excel and LibreOffice run a cell that starts with `=`, `+`, `-` or `@`, and
    those are all legal first characters for a Windows file name. So a process
    called `=HYPERLINK("http://...")` turns this file into a payload for whoever
    opens it - which, for a CSV that goes into bug reports and measurements, is
    usually not the person whose machine produced it (CWE-1236).

    The other half matters just as much: the numeric columns must stay numeric.
    They are written as ints and floats, so nothing quotes them - a spreadsheet
    that reads `packets` as text would make the export useless for the one job it
    has.
    """
    run_gui('''
        import os, tempfile, csv
        import beantester.gui.csv_export as m
        path = os.path.join(tempfile.mkdtemp(), "conns.csv")
        m.CONNECTIONS_CSV_FILE = path
        m.ask_path = lambda app, default: default   # "Save as" answers with the path the test chose

        app.engine.now_ref = lambda: 10.0
        app.engine.connections_snapshot = lambda limit=None: [
            dict(local_port=51000, remote_ip="1.1.1.1", remote_port=443, proto="TCP",
                 packets=4, bytes=3072, bytes_in=2048, bytes_out=1024,
                 sent=2048, sent_in=1024, sent_out=1024, dropped=3,
                 scoped=True, pid=1234, first=2.0, last=9.0, dir="in",
                 proc='=HYPERLINK("http://evil.example","click")'),
        ]
        app.conn_query = ""
        app.conn_sort = {"col": "up", "reverse": True}
        app.export_connections_csv().join(20)   # the export runs off-thread now
        app._logview.drain()   # ...and a worker's log line lands on the next tick

        rows = list(csv.reader(open(path, newline="", encoding="utf-8")))
        name = rows[1][0]
        assert name.startswith("'="), "a formula reached the file unquoted: %r" % name
        assert "HYPERLINK" in name, "the name itself must survive: %r" % name
        assert rows[1][6] == "4", "packets stopped being a number: %r" % rows[1][6]
        assert rows[1][8] == "3", "dropped stopped being a number: %r" % rows[1][8]
    ''')


def test_a_second_export_is_refused_while_the_first_is_still_writing():
    """Two clicks, one snapshot - definition of done, point 9.

    It was one fixed path, so two workers racing to `os.replace` it would publish
    whichever finished last and silently discard the other; the person names the
    file now, and a double click still must not write the same snapshot twice. The
    write is off the UI thread, so the window stays responsive during it, which
    makes the second click EASIER than it used to be.

    The lock is held by the test rather than by a real first export, so this asks
    the question without racing to ask it.
    """
    run_gui('''
        import os, tempfile
        import beantester.gui.csv_export as m
        # Redirected BEFORE anything runs: the second half of this test does a real
        # export, and without this it writes to the shipped default path - which
        # left a stray CSV in the repository the first time it ran.
        m.CONNECTIONS_CSV_FILE = os.path.join(tempfile.mkdtemp(), "conns.csv")
        m.ask_path = lambda app, default: default   # "Save as" answers with the path the test chose

        assert m._EXPORT_LOCK.acquire(blocking=False), "the lock must start free"
        try:
            worker = app.export_connections_csv()
        finally:
            m._EXPORT_LOCK.release()
        app._logview.drain()

        assert worker is None, "a refused export must not start a second worker"
        assert any(bnt.T("log.conns_export_busy") in line
                   for line in app._log_lines), app._log_lines[-3:]

        # ...and the refusal does not poison the next one.
        again = app.export_connections_csv()
        assert again is not None, "the export must work again once the first is done"
        again.join(20)
    ''')


def test_the_connection_export_does_not_run_on_the_ui_thread():
    """The whole point of S-08, asked directly rather than through a stopwatch.

    Everything after the snapshot is unbounded work on a table that may hold
    200 000 flows: a full filter and sort with NO row cap, then a row-by-row CSV
    write. On the UI thread that is a frozen window, and a frozen window is a STOP
    button the user cannot press on a machine whose networking they deliberately
    broke. `gui/model_worker.py` moved the table's own rebuild off that thread for
    exactly this reason and this path was left behind.

    A timing assertion would be the flaky way to ask the same thing.
    """
    run_gui('''
        import os, tempfile, threading
        import beantester.gui.csv_export as m
        path = os.path.join(tempfile.mkdtemp(), "conns.csv")
        m.CONNECTIONS_CSV_FILE = path
        m.ask_path = lambda app, default: default   # "Save as" answers with the path the test chose

        where = {}
        real = m.filter_sort_connections
        def spy(*a, **k):
            where["thread"] = threading.current_thread()
            return real(*a, **k)
        m.filter_sort_connections = spy

        app.engine.now_ref = lambda: 10.0
        app.engine.connections_snapshot = lambda limit=None: [
            dict(local_port=51000, remote_ip="1.1.1.1", remote_port=443, proto="TCP",
                 packets=4, bytes=3072, bytes_in=2048, bytes_out=1024, dropped=0,
                 scoped=True, pid=7, first=0.0, last=5.0, dir="in", proc="chrome.exe",
                 sent=3072, sent_in=2048, sent_out=1024),
        ]
        app.conn_query = ""
        app.conn_sort = {"col": "packets", "reverse": True}

        app.export_connections_csv().join(20)

        assert where.get("thread") is not None, "the writer never ran"
        assert where["thread"] is not threading.main_thread(), \
            "the export is back on the UI thread"
        assert os.path.exists(path), "and it still has to produce the file"
    ''')


def test_a_csv_is_written_under_a_name_of_its_own_and_never_through_a_link(tmp_path):
    """Both exports' one write (``csv_export._replace_csv``). The temp file was
    ``<file>.tmp``, a name known in advance: a link put there sent the write -
    root's, under sudo - wherever it pointed. Now the name is made by the call
    (``mkstemp``) and written through its own descriptor. A failure keeps the
    previous export whole and leaves nothing beside it."""
    import os

    import pytest

    from beantester.gui import csv_export as m
    path = tmp_path / "conns.csv"
    victim = tmp_path / "victim.txt"
    victim.write_text("keep", encoding="utf-8")
    try:
        os.symlink(victim, str(path) + ".tmp")
    except (OSError, NotImplementedError):
        planted = []                            # no right to make links here (Windows)
    else:
        planted = ["conns.csv.tmp"]
    m._replace_csv(str(path), ["a", "b"], iter([["1", "2"]]))
    assert path.read_bytes() == b"a,b\r\n1,2\r\n", path.read_bytes()
    assert victim.read_text(encoding="utf-8") == "keep", "written through the link"
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(
        ["conns.csv", "victim.txt", *planted])

    def broken():
        yield ["3", "4"]
        raise ValueError("a row that cannot be written")

    with pytest.raises(ValueError):
        m._replace_csv(str(path), ["a", "b"], broken())
    assert path.read_bytes() == b"a,b\r\n1,2\r\n", "the previous export was touched"
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(
        ["conns.csv", "victim.txt", *planted]), "a half-written file was left"


def test_a_second_sockets_export_is_refused_and_a_failed_one_frees_the_next(tmp_path,
                                                                          monkeypatch):
    """Save CSV twice: the second is refused out loud while the first writes, the
    way the connections export refuses (two workers onto one file publish whichever
    ends last). A write that fails says so and does not keep the lock."""
    from types import SimpleNamespace

    from beantester.gui import csv_export as m
    from beantester.i18n import T
    lines = []
    app = SimpleNamespace(log=lambda text: lines.append(str(text)))
    monkeypatch.setattr(m, "SOCKETS_CSV_FILE", str(tmp_path / "sockets.csv"))
    monkeypatch.setattr(m, "ask_path", lambda app, default: default)  # "Save as" answers with the path the test chose
    assert m._SOCKETS_LOCK.acquire(blocking=False), "the lock must start free"
    try:
        refused = m.export_sockets(app, [])
    finally:
        m._SOCKETS_LOCK.release()
    assert refused is None and lines == [T("log.conns_export_busy")], lines

    monkeypatch.setattr(m, "SOCKETS_CSV_FILE", str(tmp_path / "no such folder" / "s.csv"))
    m.export_sockets(app, []).join(20)
    assert lines[-1].startswith(T("log.csv_error")), lines
    monkeypatch.setattr(m, "SOCKETS_CSV_FILE", str(tmp_path / "sockets.csv"))
    worker = m.export_sockets(app, [])
    assert worker is not None, "a failed export kept the lock"
    worker.join(20)
    assert (tmp_path / "sockets.csv").read_text(encoding="utf-8").startswith("process,")


def test_a_socket_row_says_when_it_was_first_seen_and_when_it_closed():
    """The window's "new" is no column - it lasts seconds and a file is read later -
    but when the socket was first seen and when it was found closed are."""
    import time

    import beantester.gui.csv_export as m
    from beantester.nettools import sockets as sk

    def stamp(at):
        return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(at))

    s = sk.Socket("k", "TCP", 4, "10.0.0.2", 50000, "93.184.216.34", 443, "ESTABLISHED",
                  1234, "chrome.exe")
    assert m.SOCKETS_CSV_HEADER[-2:] == ["first_seen", "closed_at"]
    assert m._socket_cells(s)[-2:] == ["", ""], "there at the first read, still open"
    seen, gone = 1_700_000_000.0, 1_700_000_100.0
    new = m._socket_cells(s._replace(change=sk.NEW, at=seen, seen_at=seen))
    assert new[-2:] == [stamp(seen), ""], new
    closed = m._socket_cells(s._replace(change=sk.CLOSED, at=gone, seen_at=seen))
    assert closed[-2:] == [stamp(seen), stamp(gone)], closed


def test_a_table_export_asks_where_and_offers_a_name_with_the_date_and_time():
    """UX audit 2026-11-13 (UX-GUI-007), the owner's choice: every export of a
    table went to one fixed file in the data folder - the second destroyed the
    first, and only a line in the log said where it was. It asks now, offers a name
    with the date and time in the folder the last one went to, and a cancel writes
    nothing and holds nothing. The stats export stays the one appended file."""
    run_gui('''
        import os, re, tempfile
        import tkinter.filedialog as fd
        import beantester.gui.csv_export as m
        asked, answers = [], []

        def save_as(**kw):
            asked.append(kw)
            return answers.pop(0)
        fd.asksaveasfilename = save_as
        # a temp "data folder": code that does not ask (the old one) writes there,
        # never into the tree this runs from
        m.CONNECTIONS_CSV_FILE = os.path.join(tempfile.mkdtemp(), "bean_network_tester_connections.csv")
        data = os.path.dirname(m.CONNECTIONS_CSV_FILE)
        app.engine.now_ref = lambda: 3.0
        app.engine.connections_snapshot = lambda limit=None: [
            dict(local_port=5000, remote_ip="1.1.1.1", remote_port=443, proto="TCP",
                 packets=1, scoped=False, first=1.0, last=2.0)]
        stamp = "_[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{2}-[0-9]{2}-[0-9]{2}[.]csv"

        answers.append("")                              # cancelled
        assert app.export_connections_csv() is None
        assert asked[-1]["initialdir"] == data, asked[-1]
        assert re.fullmatch("bean_network_tester_connections" + stamp,
                            asked[-1]["initialfile"]), asked[-1]
        assert asked[-1]["parent"] is app.root, asked[-1]

        folder = tempfile.mkdtemp()
        answers.append(os.path.join(folder, "mine.csv"))   # the cancel freed the lock
        app.export_connections_csv().join(20)
        assert open(os.path.join(folder, "mine.csv"), encoding="utf-8").read().startswith(
            "process,"), "the file the person named was not written"

        # the next one starts where that one went - for any table
        for export, name in ((lambda: m.export_sockets(app, []), "sockets"),
                             (lambda: m.export_ports(app, [], 0.0), "ports"),
                             (lambda: m.export_scan(app, [], "127.0.0.1", 0.0), "port_scan")):
            answers.append("")
            assert export() is None, name
            assert asked[-1]["initialdir"] == folder, (name, asked[-1])
            assert re.fullmatch("bean_network_tester_" + name + stamp,
                                asked[-1]["initialfile"]), asked[-1]
        print("asked-done")
    ''')


def test_the_connections_export_is_off_while_the_table_is_empty():
    """An export of an empty table reported success and left an empty file."""
    run_gui('''
        page = app.pages["connections"]
        assert page.export_btn.instate(["disabled"]), "live over an empty table"
        page._apply({"rows": [dict(proto="TCP")], "total": 1, "limit": 0,
                     "totals": None, "scope_active": False})
        assert page.export_btn.instate(["!disabled"]), "off over a table with a row"
        page._apply({"rows": [], "total": 1, "limit": 0,
                     "totals": None, "scope_active": False})
        assert page.export_btn.instate(["disabled"]), "live over a search matching nothing"
    ''')


def test_a_window_of_another_toolkit_asks_with_a_dialog_of_its_own(tmp_path, monkeypatch):
    """No tkinter and no ``root``: the title, the folder, a name with the date and the ending are handed over."""
    monkeypatch.setitem(csv_export._LAST_FOLDER, "path", "")
    asked, answers = [], ["", str(tmp_path / "there" / "mine.csv"), ""]

    def ask_save_path(*what):
        asked.append(what)
        return answers.pop(0)

    app, default = SimpleNamespace(ask_save_path=ask_save_path), str(tmp_path / "data" / "conns.csv")
    assert [csv_export.ask_path(app, default) for _ in range(3)] == ["", str(tmp_path / "there" / "mine.csv"), ""]
    assert [folder for _title, folder, _name, _ext in asked] == [str(tmp_path / one) for one in ("data", "data", "there")]
    for title, _folder, name, ext in asked:
        assert title == T("dialogs.save_csv") and ext == ".csv"
        assert re.fullmatch("conns_[0-9]{4}-[0-9]{2}-[0-9]{2}_[0-9]{2}-[0-9]{2}-[0-9]{2}[.]csv", name), name
