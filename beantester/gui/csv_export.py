"""The CSV exports: the appended session stats, and the connection, socket, port
check, port scan and device snapshots.

Carved out of ``gui/app.py`` when it sat at the size ceiling (convention 32b says
split rather than raise the number). They still read the App - the engine snapshot,
the current view, the log - so they take it as an argument instead of pretending to
be independent, and ``App.export_csv`` / ``App.export_connections_csv`` stay as the
names every caller already uses.

Where they go (owner decision 2026-11-13, UX audit UX-GUI-007): a table's snapshot
asks, through "Save as", with a name carrying the date and time in the folder the
last one went to (the data folder the first time). Each used to overwrite one fixed
file in the data folder, so a second export destroyed the first, and the only word
of where it went was a line in the log. The stats export does NOT ask: it is an
append log, one row per click, and a spreadsheet of a session's evolution is its
whole point - it stays one file in the data folder (``CSV_FILE``).

The column tables live here too, and they are the source the README guard reads.
"""
import csv
import functools
import os
import threading
import time

from .. import crashlog, makers
from ..i18n import T
from ..nettools.sockets import CLOSED
from ..paths import (CONNECTIONS_CSV_FILE, CSV_FILE, DEVICES_CSV_FILE, PORT_SCAN_CSV_FILE,
                     PORTS_CSV_FILE, SOCKETS_CSV_FILE, hand_back, write_atomically)
from ..utils import formula_safe
from ..views import (avg_packet_bytes, connection_proc, filter_sort_connections,
                     scoped_packets)

# the name a failed write is noted under in the crash log
NOTED = "gui.csv_export"

# Internal stat keys are engine-speak ("seen"); a CSV is read by people and
# by spreadsheets, so it gets column names that mean something.
CSV_COLUMNS = {"seen": "packets_seen", "scoped_seen": "packets_in_scope",
               "drop_loss": "dropped_loss", "loss_bursts": "loss_runs",
               "reordered": "packets_reordered",
               "drop_overflow": "dropped_overflow", "drop_syn": "dropped_syn",
               "drop_mtu": "dropped_mtu", "drop_nat": "dropped_nat",
               "drop_nat_filter": "dropped_nat_filter",
               "drop_rst": "dropped_rst", "rst_reset": "connections_reset",
               # Next to connections_reset on purpose, and named apart from it: one
               # is a conversation cut off mid-flight, the other a connection that
               # was never allowed to start.
               "block_rejected": "connections_refused",
               "drop_lan": "dropped_lan",
               "drop_internet_only": "dropped_local_network",
               "drop_block": "dropped_block",
               "drop_flap": "dropped_link_outage", "flap_held": "held_link_outage",
               "drop_rate": "dropped_rate_limit",
               "drop_shutdown": "dropped_at_stop",
               "drop_send": "dropped_send_failed",
               "queue": "queue_len",
               "peak_queue": "queue_peak",
               # The stats CSV deliberately does NOT follow the "show only the
               # targeted traffic" preference: it is an APPEND log, and a file
               # whose columns mean one thing in some rows and another in the
               # rest is worse than useless for the spreadsheet it exists for.
               # It gains both totals instead, so the reader can do the
               # narrowing themselves and see which is which.
               "bytes_in_scoped": "delivered_in_scope_bytes_down",
               "bytes_out_scoped": "delivered_in_scope_bytes_up"}

# Columns that come from the SESSION rather than the counters: they say which
# world the counters were measured in. The comment above explains why this
# file must not follow the view preference - a column meaning one thing in
# some rows and another in the rest is useless to the spreadsheet it exists
# for. Capture narrowing is the STRONGER version of that problem and had no
# column at all: it does not pick between two totals, it changes `seen`
# itself, so a narrowed row and a wide row were indistinguishable while
# counting completely different traffic. The CLI has carried the same fact in
# its JSON summary (`capture_narrowed`) since narrowing shipped, and the repro
# report carries the whole `session_info` - only this file could not say.
# Keyed by session_info() key, like CSV_COLUMNS is keyed by counter key.
CSV_SESSION_COLUMNS = {"narrowed": "capture_narrowed"}


def session_value(key, info):
    """One session cell. Booleans as yes/no in English, like `impaired` in the
    connections export - a CSV is read by scripts and spreadsheets, so it does
    not follow the interface language."""
    value = info.get(key)
    return ("yes" if value else "no") if isinstance(value, bool) else value


# The folder the last snapshot was saved to, for this run of the program only - a
# path of the user's is not written into ui.json for a convenience.
_LAST_FOLDER = {"path": ""}


def ask_path(app, default):
    """Where a table's snapshot goes: "Save as", offering ``default``'s name with the
    date and time in it, in the folder the last export went to - ``default``'s own
    (the data folder) the first time. "" when the person cancelled.

    UI thread only (a dialog). The writers stay on their workers and take the
    answer as plain data, like everything else they are handed.

    A window of another toolkit brings its own dialog: ``app.ask_save_path(title, folder, name, ext)``.
    """
    stem, ext = os.path.splitext(os.path.basename(default))
    folder = _LAST_FOLDER["path"] or os.path.dirname(default)
    name = f"{stem}_{time.strftime('%Y-%m-%d_%H-%M-%S')}{ext}"
    ask = getattr(app, "ask_save_path", None) or functools.partial(_ask_with_tk, app.root)
    path = ask(T("dialogs.save_csv"), folder, name, ext)
    if path:
        _LAST_FOLDER["path"] = os.path.dirname(path)
    return path


def _ask_with_tk(parent, title, folder, name, ext):
    from tkinter import filedialog
    return filedialog.asksaveasfilename(
        parent=parent, title=title, initialdir=folder, initialfile=name, defaultextension=ext,
        filetypes=[("CSV", "*" + ext), (T("dialogs.all_files"), "*.*")])


def export_stats(app):
    """True = the line is in the file."""
    snap = app.engine.stats_snapshot()
    info = app.engine.session_info()
    session_cells = [session_value(k, info)
                     for k in CSV_SESSION_COLUMNS]
    header = ["time", *CSV_SESSION_COLUMNS.values(),
              *(CSV_COLUMNS.get(k, k) for k in snap)]
    try:
        write_header = not os.path.exists(CSV_FILE)
        if not write_header:
            with open(CSV_FILE, newline="", encoding="utf-8") as f:
                existing = next(csv.reader(f), [])
            if existing != header:
                # the stat columns changed between versions: appending would
                # silently misalign rows against the old header
                backup = CSV_FILE[:-4] + time.strftime(".%Y%m%d-%H%M%S.csv")
                os.replace(CSV_FILE, backup)
                app.log(f"{T('log.csv_rotated')} {os.path.basename(backup)}")
                write_header = True
        with open(CSV_FILE, "a", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            if write_header:
                writer.writerow(header)
            writer.writerow([formula_safe(v) for v in
                             (time.strftime("%Y-%m-%d %H:%M:%S"),
                              *session_cells, *snap.values())])
        hand_back(CSV_FILE)             # a window run with sudo: the file stays theirs
        # The WHOLE path, not just the file name: these files no longer sit next to
        # the executable, so the name alone would leave the user hunting for them.
        app.log(f"{T('log.stats_saved_to')} {CSV_FILE}")
        return True
    except Exception as e:
        app.log(f"{T('log.csv_error')}: {e}")
        return False

# Mirrors the table's columns so the export is the table, on disk. Raw bytes,
# not KB: a CSV is read by a spreadsheet or a script, where exact, summable
# integers beat the one-decimal KB the table shows for people. `impaired` is
# "yes"/"no" in English, like the headers - the CSV is language-independent.
# delivered_* is what reached the application; captured_* is what the tool
# saw offered. The old download_bytes/upload_bytes/total_bytes held CAPTURED
# under names every other surface uses for delivered, so they are renamed
# rather than reused - a column that quietly changes meaning is worse than one
# that disappears.
CONN_CSV_HEADER = ["process", "pid", "proto", "remote_ip", "remote_port",
                   "local_port", "packets", "impaired", "dropped",
                   "delivered_down_bytes", "delivered_up_bytes",
                   "delivered_total_bytes",
                   "captured_down_bytes", "captured_up_bytes",
                   "captured_total_bytes",
                   "avg_bytes", "duration_s", "idle_s",
                   # LAST, not beside "proto" where the table shows it: a reader that
                   # takes the columns by position keeps working (owner, 2026-11-04)
                   "ice",
                   # after it for the same reason. "impaired" keeps its yes/no (any
                   # packet in scope): a third value there would change what an
                   # existing reader of that column gets
                   "packets_in_scope"]


# One export at a time. It protected the FILE while every export went to one fixed
# path; the person picks the file now, and one at a time still keeps a double click
# from writing the same snapshot twice.
_EXPORT_LOCK = threading.Lock()
PATIENCE_S = 10


class Writer(threading.Thread):
    """One CSV file on its way to the disk."""


def wait_for_files(most_s=PATIENCE_S):
    """The window is closed and the program ends: the files a person asked for are finished first. A disk that
    does not answer holds it no longer than ``most_s``."""
    until = time.monotonic() + most_s
    for one in threading.enumerate():
        if isinstance(one, Writer):
            one.join(max(0.0, until - time.monotonic()))


def export_connections(app):
    """Write the CURRENT connection view (search + sort) to a CSV snapshot.

    The display row-limit is a rendering cap, not part of what the user asked
    to see, so the export carries every filtered row - sorted the same way the
    table is. The file is written whole or not at all (``replace_csv``): it is a
    snapshot of "the connections as they are now", not an append log like the
    stats CSV. Where: the person says (``ask_path``).

    OFF THE UI THREAD, because everything after the snapshot is unbounded work on
    a table that may hold 200 000 flows: a full filter and sort with no row cap,
    then a row-by-row CSV write. This is the one path that stayed on the UI thread
    after `gui/model_worker.py` moved the table's own rebuild off it, and its
    docstring says why that matters - a frozen window is a STOP button the user
    cannot press, on a machine whose networking they have deliberately broken.

    What is read from the App is read HERE, on the UI thread, and handed over as
    plain data - the same shape `ConnsPage.refresh` uses. The worker touches no
    widget. It calls `app.log`, which is thread-safe by contract.

    Returns the worker thread so a caller that needs the file on disk before it
    goes on can join it. The GUI does not. ``None`` back means an export was
    already running and this click was refused, or the person cancelled.
    """
    if not _EXPORT_LOCK.acquire(blocking=False):
        # Two clicks, one snapshot. Refusing out loud beats two workers writing
        # the same rows, the first of them into a file nobody asked for twice.
        app.log(T("log.conns_export_busy"))
        return None
    try:
        # the question first, the snapshot after: the rows are the ones on
        # screen when the person said where, not when they started to choose
        path = ask_path(app, CONNECTIONS_CSV_FILE)
        if not path:
            _EXPORT_LOCK.release()
            return None
        payload = dict(_connections_payload(app), path=path)
    except BaseException:
        _EXPORT_LOCK.release()
        raise
    worker = Writer(target=_write_connections, args=(app, payload),
                    name="conns-csv", daemon=True)
    worker.start()
    return worker


def _connections_payload(app):
    """UI thread: everything the writer needs, as plain data."""
    now = app.engine.now_ref()
    snapshot = app.engine.connections_snapshot(limit=None)
    # The export follows the view: what you exported and what you were looking
    # at have to be the same set, or the file quietly disagrees with the screen
    # that produced it.
    if app.scoped_view():
        snapshot = [c for c in snapshot if c.get("scoped")]
    return {"now": now, "snapshot": snapshot, "query": app.conn_query,
            "sort": dict(app.conn_sort), "proc_map": app.proc_map}


def _write_connections(app, payload):
    """Worker thread: filter, sort and write. Touches no widget."""
    try:
        _write_connections_now(app, payload)
    finally:
        _EXPORT_LOCK.release()


def _write_connections_now(app, payload):
    now, proc_map = payload["now"], payload["proc_map"]
    rows = filter_sort_connections(
        payload["snapshot"], payload["query"],
        payload["sort"]["col"], payload["sort"]["reverse"],
        now=now, proc_map=proc_map, limit=0)
    path = payload["path"]
    try:
        replace_csv(path, CONN_CSV_HEADER, (_connection_cells(c, now, proc_map) for c in rows))
    except Exception as e:
        crashlog.note(e, NOTED)
        _written(app, f"{T('log.csv_error')}: {e}", str(e) or type(e).__name__)
        return
    _written(app, f"{T('log.conns_saved_to')} {path} ({len(rows)})")


def _connection_cells(c, now, proc_map):
    """One connection's cells, in ``CONN_CSV_HEADER`` order."""
    last = c.get("last", now)
    packets = c.get("packets", 0) or 0
    return [formula_safe(v) for v in (
        connection_proc(c, proc_map) or "?",
        c.get("pid") or "",
        c.get("proto", "IP"), c.get("remote_ip", ""),
        c.get("remote_port", ""), c.get("local_port", ""),
        packets, "yes" if c.get("scoped") else "no",
        c.get("dropped", 0),
        c.get("sent_in", 0), c.get("sent_out", 0), c.get("sent", 0),
        c.get("bytes_in", 0), c.get("bytes_out", 0), c.get("bytes", 0),
        avg_packet_bytes(c),
        f"{max(0.0, last - c.get('first', now)):.1f}",
        f"{max(0.0, now - last):.1f}",
        c.get("ice") or "", scoped_packets(c))]


def _written(app, line, fault=""):
    """Worker thread: how an export ended. The log has the line, and the window that can say more than that
    (``window/core/shared.py``) hears of it too."""
    app.log(line)
    tell = getattr(app, "exported", None)
    if tell is not None:
        tell(fault)


def write_aside(app, path, header, rows, line):
    """``rows``, ready made, to ``path`` on a worker of its own: a slow disk must not hold the window. ``line``
    is what the log says when they are there. Returns the worker."""
    def work():
        try:
            replace_csv(path, header, rows)
        except Exception as e:
            crashlog.note(e, NOTED)
            _written(app, f"{T('log.csv_error')}: {e}", str(e) or type(e).__name__)
        else:
            _written(app, line)
    worker = Writer(target=work, name="live-csv", daemon=True)
    worker.start()
    return worker


def replace_csv(path, header, rows):
    """Put a CSV of ``header`` and ``rows`` at ``path`` whole, or leave the one
    there as it was. Raises what went wrong, with nothing left behind.

    The connections and sockets exports' one write, through the program's one
    atomic write (``paths.write_atomically``, which is where this way of writing
    started). The old ``<file>.tmp`` was a name known in advance: a link put there
    by anyone who may write in that folder sent the write - root's, under sudo -
    wherever it pointed. The previous export is untouched by a failure: a
    half-written file left beside it was the connections export's litter for a
    while, overwritten by the next export.
    """
    def write(f):
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)

    write_atomically(path, write, newline="")


# The socket table (Tools > Sockets), its columns in the table's own words where
# a spreadsheet can take them, times as "YYYY-MM-DD HH:MM:SS" in this computer's
# time zone. `opened` is when the socket was bound, as the system says it - empty on
# Linux, which does not say. `first_seen` is the read that first saw it (empty for
# one there at the window's first read), and `closed_at` the read that found it
# gone. The window's "new" is not a column: it lasts seconds, and a file is read later.
SOCKETS_CSV_HEADER = ["process", "service", "pid", "proto", "local_ip", "local_port",
                      "remote_ip", "remote_port", "state", "opened", "first_seen",
                      "closed_at"]

# One export of the socket table at a time - its own table, so its own lock.
_SOCKETS_LOCK = threading.Lock()


def export_sockets(app, rows):
    """Write the socket table's rows - as the window shows them: its search, its
    "Show" and its order - to the CSV the person names, like the connections
    snapshot, and on a worker for its reason. ``rows`` are the window's own
    ``nettools.sockets.Socket`` values, which nothing changes once made, so they
    are handed over as they are. Returns the worker, or None when an export was
    already running or the person cancelled."""
    return _start(app, _SOCKETS_LOCK, SOCKETS_CSV_FILE, _write_sockets, (app, list(rows)),
                  "sockets-csv")


def _start(app, lock, default, write, args, name):
    """Run one Tools-tab export on a worker of its own, one at a time per table,
    into the file the person names (``ask_path``, offering ``default``'s name): the
    worker, or None when one was already running (said in the log) or the person
    cancelled. ``write`` takes the path last and releases ``lock`` when it is done."""
    if not lock.acquire(blocking=False):
        app.log(T("log.conns_export_busy"))
        return None
    try:
        path = ask_path(app, default)
        if not path:
            lock.release()
            return None
        worker = Writer(target=write, args=(*args, path), name=name, daemon=True)
        worker.start()
    except BaseException:
        lock.release()
        raise
    return worker


def _write_table(app, lock, saved_key, header, items, cells, path):
    """Worker thread: one Tools-tab table to its file, a row of ``cells(item)`` each, and the
    log line that says so. The connections snapshot's write (``replace_csv``), so a failure
    leaves a file that was there whole. The rows are made in here too: one that cannot be is
    said in the log like any other failure, and the lock is let go."""
    try:
        rows = [cells(item) for item in items]
        replace_csv(path, header, rows)
        _written(app, f"{T(saved_key)} {path} ({len(rows)})")
    except Exception as e:
        crashlog.note(e, NOTED)
        _written(app, f"{T('log.csv_error')}: {e}", str(e) or type(e).__name__)
    finally:
        lock.release()


def _stamp(at):
    return "" if at is None else time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(at))


def _socket_cells(s):
    """One socket's cells, in ``SOCKETS_CSV_HEADER`` order."""
    return [formula_safe(v) for v in (
        s.proc, s.service, "" if s.pid is None else s.pid, s.proto,
        s.local_ip, s.local_port, s.remote_ip,
        "" if s.remote_port is None else s.remote_port, s.state,
        _stamp(s.created), _stamp(s.seen_at), _stamp(s.at if s.change == CLOSED else None))]


def _write_sockets(app, rows, path):
    _write_table(app, _SOCKETS_LOCK, "log.sockets_saved_to", SOCKETS_CSV_HEADER,
                 rows, _socket_cells, path)


# The port check (Tools > Port check), one row per row of its table: ports next to
# each other that answered the same are one row, first_port to last_port. Words a
# spreadsheet can filter on whatever the window's language: `verdict` is the
# program's own word (in_use, reserved...), `code` what the system answered (0 when
# the port could be had). `listens_on` is the addresses the holders wait on, as the
# system lists them, "connection" when only connections hold the port.
PORTS_CSV_HEADER = ["first_port", "last_port", "proto", "ip_version", "verdict", "code",
                    "holders", "listens_on", "checked_at"]
_PORTS_LOCK = threading.Lock()


def export_ports(app, rows, checked_at):
    """Write the port check's rows - as the window shows them: "Hide free ports" and
    the order - to the CSV the person names. ``rows`` are the check's own
    ``nettools.portcheck.Row`` values; ``checked_at`` the time of that check. Returns
    the worker, or None when an export was already running or the person cancelled."""
    return _start(app, _PORTS_LOCK, PORTS_CSV_FILE, _write_ports, (app, list(rows), checked_at),
                  "ports-csv")


def _holders_text(owners):
    return "; ".join(f"{name} ({pid})" if name and pid is not None else
                     (name or ("" if pid is None else str(pid))) for pid, name in owners)


def _port_cells(row, checked_at):
    """One row's cells, in ``PORTS_CSV_HEADER`` order."""
    listens = " ".join(row.listens) if row.listens else ("connection" if row.owners else "")
    return [formula_safe(v) for v in (
        row.port, row.last, row.proto, row.family, row.verdict, row.code,
        _holders_text(row.owners), listens, _stamp(checked_at))]


def _write_ports(app, rows, checked_at, path):
    _write_table(app, _PORTS_LOCK, "log.ports_saved_to", PORTS_CSV_HEADER,
                 rows, lambda row: _port_cells(row, checked_at), path)


# The port scan (Tools > Port scan), one row per row of its table, folded the same
# way. `state` is the program's own word (open, closed, silent, unreachable, denied,
# failed), `code` the system's error number (0 for an answer, or for silence),
# `reply_bytes` the size of a UDP reply, `service` the port's usual service from the
# tool's own table - a name, not something the scan checked.
PORT_SCAN_CSV_HEADER = ["address", "first_port", "last_port", "proto", "state", "code",
                        "service", "reply_bytes", "scanned_at"]
_SCAN_LOCK = threading.Lock()


def export_scan(app, rows, address, scanned_at):
    """Write the port scan's rows - as the window shows them, in its order - to their
    CSV the person names. ``address`` is the one the scan asked. Returns the
    worker, or None when an export was already running or the person cancelled."""
    return _start(app, _SCAN_LOCK, PORT_SCAN_CSV_FILE, _write_scan,
                  (app, list(rows), address, scanned_at), "port-scan-csv")


def _scan_cells(row, address, scanned_at):
    """One row's cells, in ``PORT_SCAN_CSV_HEADER`` order."""
    return [formula_safe(v) for v in (
        address, row.port, row.last, row.proto, row.state, row.code, row.service, row.reply,
        _stamp(scanned_at))]


def _write_scan(app, rows, address, scanned_at, path):
    _write_table(app, _SCAN_LOCK, "log.port_scan_saved_to", PORT_SCAN_CSV_HEADER,
                 rows, lambda row: _scan_cells(row, address, scanned_at), path)


# The devices of a network (Tools > Devices), one row per device. `name` is the person's
# own name for it, or the one the network gave; `role` the program's own word (router,
# this) or empty; `state` is `new` for one first seen in this network in the last 24 hours,
# `away` for one known from an earlier scan that did not answer now, else `here`. `ping_ms` is empty
# for one that does not answer ping, `random_mac` says the hardware address is made up by
# the device, so it names no maker.
DEVICES_CSV_HEADER = ["name", "address", "mac", "random_mac", "maker", "ping_ms", "role", "state",
                      "last_seen", "network"]
_DEVICES_LOCK = threading.Lock()


def export_devices(app, entries, network):
    """Write the device list as the window shows it, in its order, to the CSV the person
    names. ``entries`` are ``nettools.devicebook.Entry`` values, ``network`` the scanned
    network's addresses. Returns the worker, or None (see ``_start``)."""
    return _start(app, _DEVICES_LOCK, DEVICES_CSV_FILE, _write_devices,
                  (app, list(entries), network), "devices-csv")


def _device_cells(entry, network):
    """One device's cells, in ``DEVICES_CSV_HEADER`` order."""
    d = entry.device
    return [formula_safe(v) for v in (
        entry.name, d.address, d.mac, "yes" if makers.is_random(d.mac) else "", d.maker,
        "" if d.rtt_ms is None else d.rtt_ms, d.role, entry.state, _stamp(entry.last), network)]


def _write_devices(app, entries, network, path):
    """Worker thread."""
    _write_table(app, _DEVICES_LOCK, "log.devices_saved_to", DEVICES_CSV_HEADER,
                 entries, lambda entry: _device_cells(entry, network), path)
