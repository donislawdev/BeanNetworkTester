"""The tables of the window: which columns, what a cell says, what an empty one says."""
from ...gui.widgets.columns import as_saved, read_layout
from ...i18n import T
from ...utils import human_bytes
from ...views import (average_speed, avg_packet_bytes, connection_proc, day_or_time, event_cells, loss_share,
                      loss_text, network_of, scope_share, share_text)
from .events import event_key
from .specs import Column, Table

NO_NAME = "?"                   # the program of a connection the system would not name
NETWORKS = {"pc": "conns.net_pc", "lan": "conns.net_lan", "multicast": "conns.net_multicast",
            "internet": "conns.net_internet"}
MUCH = 0.5                      # more than this share of a connection's packets lost: in colour


TABLES = "tables"               # in ui.json: how a person arranged the columns, table by table
OWN_TABLES = "window."          # before the names of the tables of this window


def _off(table):
    return frozenset(column.key for column in table.columns if not column.shown)


def _entry(table):
    """The old window measures its columns in other letters, so the same table has an entry of its own."""
    return OWN_TABLES + table.id


def arrangement(program, table):
    """How a person left the columns of this table."""
    return read_layout(program.ui.get(TABLES).get(_entry(table)), [column.key for column in table.columns], _off(table))


def keep_arrangement(program, table, layout):
    saved = as_saved(layout, [column.key for column in table.columns], _off(table))
    program.ui.set(TABLES, {**program.ui.get(TABLES), _entry(table): saved})


def connection_key(row):
    return row.get("proto"), row.get("local_port"), row.get("remote_ip"), row.get("remote_port")


def program_name(row, names):
    return connection_proc(row, names) or NO_NAME


def _named(row, names):
    name = program_name(row, names)
    return T("win.col.unknown") if name == NO_NAME else name


def port_text(row, key):
    """"" where there are no ports, as in ICMP. Port 0 is one."""
    return "" if row.get(key) is None else str(row[key])


def _share(row):
    share = scope_share(row)
    if 0.0 < share < 1.0:
        return share_text(share)
    return T("conns.yes" if share else "conns.no")


def connection_table(program):
    """``program`` is asked while a cell is drawn: for the clock, the unit and the names of the programs."""
    listed, prefs, engine = program.connections, program.prefs, program.session.engine

    def clock(stamp):
        at = engine.row_clock.at(stamp)
        return "" if at is None else day_or_time(at)

    def network(row):
        place = network_of(row)
        return T(NETWORKS[place]) if place else ""

    def lasted(row):
        last = row.get("last", listed.now)
        return f"{max(0.0, last - row.get('first', listed.now)):.1f} s"

    def silent(row):
        return f"{max(0.0, listed.now - row.get('last', listed.now)):.1f} s"

    return Table(
        "connections", "app.tabs.connections", (
            Column("proc", "win.col.program", lambda row: _named(row, listed.names), 108, tip="win.col.program_tip"),
            Column("pid", "conns.pid", lambda row: str(row.get("pid") or ""), 74, True, "tips.col_pid", False),
            Column("proto", "win.col.proto", lambda row: str(row.get("proto", "IP")), 84, tip="tips.col_proto"),
            Column("ice", "conns.ice", lambda row: str(row.get("ice") or ""), 70, tip="tips.col_ice", shown=False),
            Column("remote_ip", "win.col.remote_ip", lambda row: str(row.get("remote_ip") or ""), 132,
                   tip="tips.col_remote_ip"),
            Column("net", "win.col.net", network, 100, tip="tips.col_net", shown=False),
            Column("remote_port", "win.col.remote_port", lambda row: port_text(row, "remote_port"), 90, True,
                   "tips.col_remote_port"),
            Column("local_port", "win.col.local_port", lambda row: port_text(row, "local_port"), 90, True,
                   "tips.col_local_port"),
            Column("packets", "stats.packets", lambda row: f"{row.get('packets') or 0:,}", 84, True, "tips.col_packets"),
            Column("scoped", "win.col.scoped", _share, 80, tip="tips.col_scoped"),
            Column("dropped", "win.col.dropped", lambda row: f"{row.get('dropped') or 0:,}", 90, True, "tips.col_dropped"),
            Column("loss", "win.col.loss", lambda row: f"{loss_text(row)}%", 100, True, "tips.col_loss",
                   ink=lambda row: "warn" if loss_share(row) > MUCH else ""),
            Column("down", "win.col.down", lambda row: human_bytes(row.get("sent_in", 0)), 92, True, "tips.col_down"),
            Column("up", "win.col.up", lambda row: human_bytes(row.get("sent_out", 0)), 92, True, "tips.col_up"),
            Column("kb", "win.col.total", lambda row: human_bytes(row.get("sent", 0)), 96, True, "tips.col_kb", False),
            Column("down_seen", "win.col.down_seen", lambda row: human_bytes(row.get("bytes_in", 0)), 110, True,
                   "tips.col_down_seen", False),
            Column("up_seen", "win.col.up_seen", lambda row: human_bytes(row.get("bytes_out", 0)), 110, True,
                   "tips.col_up_seen", False),
            Column("avg", "win.col.avg", lambda row: f"{avg_packet_bytes(row)} B", 110, True, "tips.col_avg", False),
            Column("speed", "win.col.speed", lambda row: prefs.cell(average_speed(row)), 110, True, "tips.col_speed",
                   False),
            Column("dur", "win.col.time", lasted, 90, True, "tips.col_dur", False),
            Column("idle", "win.col.idle", silent, 90, True, "tips.col_idle", False),
            Column("first", "win.col.first", lambda row: clock(row.get("first")), 110, True, "tips.col_first", False),
            Column("last", "win.col.last", lambda row: clock(row.get("last")), 110, True, "tips.col_last", False)),
        row_key=connection_key, sort=listed.sort, descending=listed.descending, fills="proc",
        # the rows a session touches, when it touches only some: the column "Affected" says the same in words
        ink=lambda row: "accent" if listed.targeting and row.get("scoped") else "",
        empty_title="win.empty.connections", empty_text="win.empty.press_start")


# red is for what a person looks for here, blue for what they did, yellow for what the program warns of
EVENT_INKS = {"BUG": "bad", "START": "good", "STOP": "text_muted", "RESET": "accent", "CHANGE": "accent",
              "WARN": "warn"}


def _event(at):
    return lambda event: str(event_cells(event)[at])


def events_table(program):
    return Table(
        "events", "app.subtabs.events", (
            Column("t", "win.col.event_t", _event(0), 90, True, "tips.col_event_t"),
            Column("time", "win.col.event_time", _event(1), 185, tip="tips.col_event_time"),
            Column("type", "win.col.event_type", _event(2), 110, tip="tips.col_event_type",
                   ink=lambda event: EVENT_INKS.get(str(event[2]), "")),
            Column("desc", "win.col.event_desc", program.events.said, 420, tip="tips.col_event_desc")),
        row_key=event_key, sort="t", descending=False, fills="desc",
        empty_title="win.empty.events", empty_text="win.empty.events_text")
