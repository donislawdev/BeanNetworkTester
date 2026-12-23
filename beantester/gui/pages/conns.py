"""Connections page: the live connection table.

Notable behaviour:

* the search box is debounced (it used to re-filter and re-sort 1000 rows on
  every keystroke) and ``Esc`` clears it - the old "Clear" BUTTON next to it
  only ever emptied the search field, which is not worth a button;
* "Freeze" stops the rows (sorted by traffic) from moving out from under the
  pointer;
* the context menu feeds a row straight back into the targeting fields, and
  ``Ctrl+C`` copies the selected row(s);
* the process name comes from the ENGINE, resolved when the packet was captured
  - looking the port up at display time meant that any socket which had since
  closed showed as "?", which was most of them;
* idle/duration freeze when the session stops (the tester is not running, so
  nothing should keep ticking);
* the header says out loud what the table COVERS - and which of the four answers
  it is depends on the session, not on this page (see ``gui/scope.py``). It used
  to claim "ALL captured connections ... targeting decides what gets broken, not
  what gets seen" unconditionally, which is the opposite of the truth once the
  driver's own filter has been narrowed to the destination.
"""

import functools
import time
import tkinter as tk
from tkinter import ttk

from ... import tcpreset
from ...i18n import T
from ...nettools.tcphealth import Request
from ...processes import port_process_map
from ...utils import human_bytes
from ...views import (average_speed, avg_packet_bytes, connection_proc, day_or_time,
                      filter_connections, loss_text, network_of, scope_share, share_text,
                      sort_connections, sum_traffic, term_for, with_term)
from .. import dialogs
from ..field_actions import (block_ip_address, can_reset, leave_process_alone,
                             reset_connection)
from ..model_worker import AsyncModel
from ..rates import rate_cell
from ..labels import sync_note, wrapping_label
from ..scaling import scaled
from .. import scope
from ..table_layouts import remember
from ..table_menu import CopyEntries, popup, short
from ..theme import CONN_COLORS, PAGE_WRAP_PAD, space, style_menu
from ..toolbox import ping as ping_tool
from ..toolbox import tcphealth
from ..tooltip import add_tooltip
from ..widgets import SortableTree
from ... import crashlog

NO_NAME = "?"         # the process cell of a row whose program is not known

# This page's wording for each coverage state (gui/scope.py insists on all four).
SCOPE_NOTES = scope.keys_for_states({
    scope.ALL: "conns.scope_note",
    scope.CAPTURE: "conns.scope_note_capture",
    scope.CAPTURE_PROCESS: "conns.scope_note_capture_process",
    scope.VIEW: "conns.scope_note_scoped",
})

SCOPE_TIPS = scope.keys_for_states({
    scope.ALL: "tips.scope_note",
    scope.CAPTURE: "tips.scope_note_capture",
    scope.CAPTURE_PROCESS: "tips.scope_note_capture",
    scope.VIEW: "tips.scope_note_scoped",
})

# The `kb` id outlived the unit it was named after (the traffic cells now carry
# whichever of B/KB/MB/GB fits the value). It stays: a column id is written into
# `ui.json` by every user who sorted this table or chose its columns, so renaming
# it would silently drop their layout and their sort on the next start. Internal
# ids are not shown to anybody - convention 2.
COLUMNS = {"proc": "conns.process", "pid": "conns.pid", "proto": "conns.proto",
           "ice": "conns.ice",
           "remote_ip": "conns.remote_ip", "net": "conns.net",
           "remote_port": "conns.remote_port",
           "local_port": "conns.local_port", "packets": "conns.packets",
           "scoped": "conns.scoped", "dropped": "conns.dropped", "loss": "conns.loss",
           "down": "conns.down", "up": "conns.up", "kb": "conns.kb",
           "down_seen": "conns.down_seen", "up_seen": "conns.up_seen",
           "avg": "conns.avg", "speed": "conns.speed",
           "dur": "conns.time", "idle": "conns.idle",
           "first": "conns.first", "last": "conns.last"}

# There for whoever asks (the button in the table's corner): all of them would push the
# columns most people read past the edge of the window. Owner's choice, 2026-12-23. None
# of them, nor "loss", is recorded by the engine: they are worked out from what a row
# holds anyway, so they cost the capture thread nothing (``views.DERIVED``).
OFF = ("net", "speed", "first", "last")

# Columns whose cells are numbers, right-aligned so their orders of magnitude
# line up (Carbon Design System, and Microsoft's typographic guidance). Declared
# beside the registry rather than derived in the widget, so a numeric column
# added here is aligned without anybody remembering that alignment exists.
#
# `remote_ip` is deliberately absent: an address is read left to right, group by
# group, and right-aligning it would ragged the leading octets. `scoped` is a
# word ("yes"/"no"), not a number.
NUMERIC = frozenset({"pid", "remote_port", "local_port", "packets", "dropped",
                     "loss", "down", "up", "kb", "down_seen", "up_seen", "avg",
                     "speed", "dur", "idle", "first", "last"})

# Centred, because each of them sits immediately after a number and holds values
# of one width. `proto` follows `pid` and `scoped` follows `packets`, and with the
# numbers moved right the first screenshot showed "67400 TCP" and "550 tak" -
# two columns reading as one value. Centring sets them apart, more than the padding
# every cell has, and on a column of equal-width values it costs nothing. `ice`
# follows `proto` and holds tokens of the same kind and width (ice.py), and `net` a word
# of a fixed few.
CENTERED = frozenset({"proto", "ice", "scoped", "net"})
# The words of the `net` column, by what ``views.network_of`` answers.
NETWORK_KEYS = {"pc": "conns.net_pc", "lan": "conns.net_lan",
                "multicast": "conns.net_multicast", "internet": "conns.net_internet"}

# The columns a layout saved before `conn_columns_known` existed could have known.
# A column that is not among them was added since: the user never saw it, so they
# cannot have chosen to hide it, and it is shown once (columns_to_show).
COLUMNS_BEFORE_KNOWN = ("proc", "pid", "proto", "remote_ip", "remote_port", "local_port",
                        "packets", "scoped", "dropped", "down", "up", "kb", "down_seen",
                        "up_seen", "avg", "dur", "idle")

MIN_CHARS = {"proc": 16, "pid": 7, "proto": 5, "ice": 5, "remote_ip": 18, "remote_port": 6,
             "local_port": 6, "packets": 7, "scoped": 7, "dropped": 8, "down": 8,
             "up": 8, "kb": 8, "down_seen": 11, "up_seen": 11,
             "avg": 7, "dur": 6, "idle": 6, "net": 9, "loss": 6, "speed": 10,
             "first": 9, "last": 9}

# One tooltip per COLUMN, shown next to its header. The old single tooltip hung
# on the whole tree, so it popped up over the rows and explained nothing about
# the column actually under the pointer.
COLUMN_TIPS = {"proc": "tips.col_process", "pid": "tips.col_pid",
               "proto": "tips.col_proto", "ice": "tips.col_ice",
               "remote_ip": "tips.col_remote_ip", "net": "tips.col_net",
               "remote_port": "tips.col_remote_port", "local_port": "tips.col_local_port",
               "packets": "tips.col_packets", "scoped": "tips.col_scoped",
               "dropped": "tips.col_dropped", "loss": "tips.col_loss",
               "down": "tips.col_down",
               "up": "tips.col_up", "kb": "tips.col_kb",
               "down_seen": "tips.col_down_seen", "up_seen": "tips.col_up_seen",
               "avg": "tips.col_avg", "speed": "tips.col_speed",
               "dur": "tips.col_dur", "idle": "tips.col_idle",
               "first": "tips.col_first", "last": "tips.col_last"}


def columns_to_show(saved, known):
    """The columns a layout saved before tables could be arranged opens with: what the user chose, plus
    every column added since that layout was saved - once. ``None`` when nothing was
    saved (every column shows). Asked until the table has a layout of the kind every
    table has now (``table_layouts.remember``).

    ``known`` is the list of columns that existed when the layout was saved (ui.json
    ``conn_columns_known``, written with it); a ui.json from before it existed knew
    ``COLUMNS_BEFORE_KNOWN``, and so does a ``known`` that is not a list of ids.
    Without this a new column stayed hidden from everyone who had ever chosen
    columns, because the table shows only what was saved.

    Only strings are column ids. ui.json is meant to be hand-edited and its cleaning
    checks only that these are lists, so a dict inside one reached a ``set`` and
    stopped the program from starting (unhashable).
    """
    if not isinstance(saved, list):
        return None
    saved = [column for column in saved if isinstance(column, str)]
    if not saved:
        return None
    if isinstance(known, list) and all(isinstance(column, str) for column in known):
        seen = set(known)
    else:
        seen = set(COLUMNS_BEFORE_KNOWN)
    return saved + [column for column in COLUMNS if column not in seen]


def port_cell(port):
    """Text for a port cell: empty for traffic that has no ports (ICMP).

    Without this the value goes to Tk as ``None`` and renders as the literal
    string "None" - the connection log carries portless rows since ping traffic
    started reaching it.
    """
    return "" if port is None else port


def show_health(app, row):
    """"Show TCP health" for a row: the Tools tab's TCP health on screen, the
    connection on its list. The row names no local address - it is looked up in the
    socket table on that tool's worker, the way a reset looks it up. Returns whether
    the row named a connection at all."""
    try:
        target = tcpreset.Target(int(row["local_port"]), str(row["remote_ip"]),
                                 int(row["remote_port"]))
    except (KeyError, TypeError, ValueError):
        return False
    pid = row.get("pid")
    tcphealth.watch_from(app, Request(str(row.get("proc") or ""), pid if pid else None,
                                      target=target))
    return True


SEARCH_DEBOUNCE_MS = 250
# The heavy part (filter + sort of the whole model) is throttled: the table is
# virtualised, so SCROLLING is free and instant no matter how big the model is,
# but re-sorting 200 000 rows on every 700 ms tick would burn ~15% of a core for
# nothing. A user-visible action (sorting, searching) always refreshes at once.
REBUILD_MS = 1000
# How often, while a session runs, the port -> process fallback is read again.
PROC_MAP_S = 3.0
# A timed rebuild may use at most 1/DUTY of the wall clock, and is never further
# apart than MAX_REBUILD_S (see rebuild_interval).
DUTY = 20
MAX_REBUILD_S = 5.0


def rebuild_interval(took):
    """Seconds until the next TIMED rebuild, after one that took ``took`` seconds.

    A fixed second was right for a small table and wrong for a big one: at
    200 000 rows a rebuild is ~140 ms of a worker sharing the interpreter with
    the capture thread, every second (performance review W-C1(c)). Scaled by
    DUTY, a big table refreshes every ~2.8 s and anything up to ~50 000 rows
    stays at the second it had. Wall time, not CPU: a rebuild that waited for the
    interpreter because packets were busy stretches the gap, which is the
    direction that gives way to the packets. Capped, so one rebuild slowed by
    something passing - a suspended machine - cannot park the table for minutes;
    the next one measures again. Sorting and searching do not wait for any of
    this (``refresh(force=True)``).
    """
    return min(MAX_REBUILD_S, max(REBUILD_MS / 1000.0, DUTY * took))


class ConnsPage:
    ID = "connections"
    LABEL = "app.tabs.connections"

    def __init__(self, app, parent):
        self.app = app
        self.frame = ttk.Frame(parent)
        self._search_job = None
        self._last_build = 0.0          # throttle for the heavy filter+sort
        self._took = 0.0                # how long the last rebuild took (worker)
        self._built_from = None         # what it was made from, once nothing moves
        self._proc_t = None             # when app.proc_map was last read (None: never)
        self._now = 0.0                 # session clock used by _render
        self._unit = app.pref("rate_unit")      # and the unit it writes speeds in
        self._scope_active = False      # True when a target is narrowing traffic now
        # the filter+sort runs OFF the UI thread (see gui/model_worker.py)
        self._model = AsyncModel(self._build_model, name="conns-model")
        self._poll_job = None           # the fast poll while a rebuild is in flight

        top = ttk.Frame(self.frame)
        top.pack(fill="x", padx=scaled(10), pady=scaled(8))
        ttk.Label(top, text=T("fields.search")).pack(side="left")
        self.search_var = tk.StringVar(value=app.conn_query)
        entry = ttk.Entry(top, textvariable=self.search_var, width=24)
        entry.pack(side="left", padx=(scaled(4), scaled(8)))
        entry.bind("<KeyRelease>", lambda e: self._schedule_search())
        entry.bind("<Escape>", lambda e: self._clear_search())
        add_tooltip(entry, "tips.conn_search", shortcut="Ctrl+F")
        self._search_entry = entry
        # Ctrl+F is what every table in every tool does, and this one had no way
        # in from the keyboard at all. Bound on the ROOT, not on the entry: a
        # shortcut that only works once the caret is already in the search box is
        # not a shortcut. It brings the page forward first, so the answer to
        # "find" is the same wherever the user was (WCAG 2.1.1 asks for the
        # keyboard path to exist; this is also just how people work).
        # Bound here rather than in App._bind_shortcuts because the search box
        # belongs to this page - and because app.py sits on the size ratchet.
        with crashlog.quiet("gui.pages.conns"):
            from . import focus_search as _dispatch      # one shortcut, two boxes
            app.root.bind("<Control-f>", lambda e: _dispatch(app))
            app.root.bind("<Control-F>", lambda e: _dispatch(app))
        # The same "?" affordance the expression fields use (gui/form.py): the search
        # box understands `port:443` and `ip:10.0.0.0/8`, and a cheat sheet you can
        # read is the only way anyone finds that out. A tooltip cannot be it - it
        # runs away from the pointer as soon as you click.
        dialogs.help_button(top, app.root, "dialogs.conn_search_help_title",
                            "dialogs.conn_search_help", "tips.conn_search_help").pack(
            side="left", padx=(0, scaled(8)))

        self.pause_var = tk.BooleanVar(value=False)
        pause = ttk.Checkbutton(top, text=T("buttons.freeze"), variable=self.pause_var,
                                command=lambda: self.refresh(force=True))
        pause.pack(side="left", padx=scaled(10))
        add_tooltip(pause, "tips.freeze")

        # Live only while the table has rows: an export of nothing reported success
        # and left an empty file (UX audit 2026-11-13, UX-GUI-007). See _apply.
        self.export_btn = ttk.Button(top, text=T("buttons.export_conns"),
                                     command=app.export_connections_csv)
        self.export_btn.pack(side="left", padx=scaled(10))
        self.export_btn.state(["disabled"])
        add_tooltip(self.export_btn, "tips.export_conns")

        self.count = ttk.Label(top, text="", style="Muted.TLabel")
        self.count.pack(side="right")

        # Same reasoning as on the Statistics page: the note says what the table
        # COVERS, so it renders the coverage verdict rather than one of its inputs.
        state = self.app.coverage().state
        note = wrapping_label(self.frame, T(SCOPE_NOTES[state]), pad=PAGE_WRAP_PAD)
        note.pack(anchor="w", padx=scaled(10), pady=(0, scaled(4)))
        add_tooltip(note, SCOPE_TIPS[state])
        self._scope_note = note
        self._scope_note_state = state

        # footer: summed traffic over the WHOLE filtered set (not just the rows the
        # display limit lets through), so the number the cap hides is still visible.
        # Packed to the bottom BEFORE the table: pack hands out height in call
        # order, and packed after it the footer got what the table left - nothing
        # at 1366x768 and 144 DPI (external review, NOWE-6-2).
        self.totals = ttk.Label(self.frame, text="", style="Muted.TLabel")
        self.totals.pack(side="bottom", fill="x", padx=space("page"), pady=(0, space("row")))

        holder = ttk.Frame(self.frame)
        holder.pack(fill="both", expand=True, padx=scaled(10), pady=(0, scaled(10)))
        # No stretch columns: a width the user drags is a width they keep (a stretch
        # column is recomputed by ttk on the next <Configure> and visibly snaps back).
        self.table = SortableTree(holder, COLUMNS, sort=app.conn_sort,
                                  on_sort=self._on_sort, height=18,
                                  tags=CONN_COLORS,
                                  min_chars=MIN_CHARS, tips=COLUMN_TIPS,
                                  numeric=NUMERIC, centered=CENTERED,
                                  empty_text="tables.no_conns_yet")
        self.table.sort.setdefault("default_reverse", True)
        self.table.header.keep_off(OFF)
        shown = columns_to_show(app.ui.get("conn_columns"), app.ui.get("conn_columns_known"))
        remember(app, "connections", self.table, hidden_before=None if shown is None else
                 [column for column in COLUMNS if column not in shown])
        self._build_menu()

    # -- context menu -------------------------------------------------------- #
    # Where the entries whose state or words change stand, after the copy entries.
    ONLY_INDEX = 5             # "Show only ..." (after "Copy IP address" and a line)
    HIDE_INDEX = 6             # "Hide ..." (after it)
    TARGET_INDEX = 8           # "Target this process" (after a line)
    RESET_INDEX = 12           # "Reset this connection" (after "Block this IP address")
    HEALTH_INDEX = 13          # "Show TCP health" (after it)
    PING_INDEX = 14            # "Ping this address" (after that)

    def _build_menu(self):
        self.menu = style_menu(tk.Menu(self.frame, tearoff=0))
        self.copying = CopyEntries(self.app, self.menu, self.table, "gui.pages.conns")
        self.menu.add_command(label=T("menu.copy_ip"), command=self._copy_ip)
        self.menu.add_separator()
        self.menu.add_command(label=T("menu.show_only"), command=lambda: self._narrow(False))
        self.menu.add_command(label=T("menu.hide_these"), command=lambda: self._narrow(True))
        self.menu.add_separator()
        self.menu.add_command(label=T("menu.target_process"), command=self._target_process)
        self.menu.add_command(label=T("menu.leave_process_alone"),
                              command=self._leave_process_alone)
        self.menu.add_command(label=T("menu.limit_dest"), command=self._limit_dest)
        self.menu.add_command(label=T("menu.block_ip"), command=self._block_ip)
        self.menu.add_command(label=T("menu.reset_connection"),
                              command=self._reset_connection)
        self.menu.add_command(label=T("menu.show_tcp_health"), command=self._show_health)
        self.menu.add_command(label=T("menu.ping_address"), command=self._ping)
        self.menu.add_separator()
        self.menu.add_command(label=T("menu.choose_columns"),
                              command=self.table.header.choose)
        self.menu.add_command(label=T("menu.reset_widths"),
                              command=self.table.header.reset_widths)
        # Right click and Shift+F10 / the menu key, with the refusals on an empty
        # table and an empty selection: the table's, shared with every table that
        # has row actions (``SortableTree.bind_row_menu``).
        self.table.bind_row_menu(self._show_menu)

    def _show_menu(self, x_root, y_root):
        # a row whose process could not be resolved (no admin rights) cannot be
        # targeted - grey the entry out instead of failing after the click
        selected = self._selected() or {}
        name = str(selected.get("proc") or "").strip()
        popup(self.menu, {
            **self.copying.allowed(), **self._narrowing(),
            self.TARGET_INDEX: bool(name and name != NO_NAME),
            self.RESET_INDEX: can_reset(selected),
            # TCP over both IPv4 and IPv6 (tcpestats has the IPv6 form).
            self.HEALTH_INDEX: tcphealth.offered(selected.get("proto"),
                                                 selected.get("remote_ip")),
            # Any one address on the other end, whatever the protocol.
            self.PING_INDEX: ping_tool.offered(selected.get("remote_ip")),
        }, x_root, y_root, "gui.pages.conns")
        return "break"

    def _term(self, hide, conns=()):
        """The search for the cell the menu is on; "" when there is nothing to search
        for, or no use: a frozen table does not answer the search box."""
        row = self.table.acting_row()
        if row is None or row.column is None or self.pause_var.get():
            return ""
        item = row.item
        if row.column == "proc":
            # The name the menu shows. A row captured without one is named from the socket
            # table, and by now its port may belong to another program.
            shown = self._searched_value(row)
            if shown == NO_NAME:
                return ""
            item = dict(item, proc=shown)
        return term_for(item, row.column, hide, conns, self.app.proc_map)

    def _narrowing(self):
        """Whether "Show only" and "Hide" can be used here - and the value they would
        name, so nobody has to guess which cell of the row is meant."""
        offered = bool(self._term(False))
        for index, named, plain in ((self.ONLY_INDEX, "menu.show_only_this", "menu.show_only"),
                                    (self.HIDE_INDEX, "menu.hide_this", "menu.hide_these")):
            label = T(plain)
            if offered:
                row = self.table.acting_row()
                label = T(named, value=short(self._searched_value(row)), column=T(COLUMNS[row.column]))
            with crashlog.quiet("gui.pages.conns"):
                self.menu.entryconfigure(index, label=label)
        return {self.ONLY_INDEX: offered, self.HIDE_INDEX: offered}

    @staticmethod
    def _searched_value(row):
        """What the search will look for, in words. The "impaired?" cell shows a share where
        the search knows only yes and no."""
        if row.column == "scoped":
            return T("conns.yes") if row.item.get("scoped") else T("conns.no")
        return row.values[list(COLUMNS).index(row.column)]

    def _narrow(self, hide):
        """Write the term into the search box, where it can be read, changed and cleared."""
        term = self._term(hide, self.app.engine.connections_snapshot(limit=None))
        if term:
            self.search_var.set(with_term(self.search_var.get(), term))
            self._run_search()

    def _selected(self):
        row = self.table.acting_row()
        if row is None:
            return None
        values = row.values
        keys = list(COLUMNS)
        # strict: the row and the column registry are the same length by
        # contract (tests/test_conns_columns.py pins it). Zipping leniently
        # would hand the menu a row with its last columns missing instead.
        return dict(zip(keys, values, strict=True))

    def _copy_ip(self):
        row = self._selected()
        if row:
            self.app.copy_to_clipboard(str(row.get("remote_ip", "")))

    def _target_process(self):
        row = self._selected()
        if not row:
            return
        name = str(row.get("proc") or "").strip()
        if not name or name == NO_NAME:
            self.app.log(T("log.no_process_for_row"))
            return
        self.app.set_target_expression(name)

    def focus_search(self, _event=None):
        """Ctrl+F: show this page and put the caret in its search box.

        Public and named the same on every page that has a box, because the
        dispatcher in `gui/pages/__init__.py` finds it by that name.
        """
        with crashlog.quiet("gui.pages.conns"):
            self.app.select_page(self.ID)
            self._search_entry.focus_set()
            self._search_entry.select_range(0, "end")
        return "break"

    def _leave_process_alone(self):
        row = self._selected()
        if not row:
            return
        leave_process_alone(self.app, str(row.get("proc") or "").strip())

    def _limit_dest(self):
        row = self._selected()
        if not row:
            return
        self.app.set_destination(str(row.get("remote_ip") or ""),
                                 str(row.get("remote_port") or ""))

    def _block_ip(self):
        row = self._selected()
        if not row:
            return
        block_ip_address(self.app, str(row.get("remote_ip") or ""))

    # A greyed-out entry still runs its command (theme.MENU_ENTRY_INERT), so each
    # of these asks the question the menu asked when it greyed the entry out.
    def _reset_connection(self):
        row = self._selected()
        if not row or not can_reset(row):
            return None
        return reset_connection(self.app, row)

    def _show_health(self):
        row = self._selected()
        if row and tcphealth.offered(row.get("proto"), row.get("remote_ip")):
            show_health(self.app, row)

    def _ping(self):
        row = self._selected()
        if row and ping_tool.offered(row.get("remote_ip")):
            ping_tool.ping_from(self.app, str(row["remote_ip"]))

    # -- search -------------------------------------------------------------- #
    def _schedule_search(self):
        if self._search_job is not None:
            try:
                self.frame.after_cancel(self._search_job)
            except Exception as _exc:
                crashlog.note(_exc, "gui.pages.conns")
        try:
            self._search_job = self.frame.after(SEARCH_DEBOUNCE_MS, self._run_search)
        except Exception:
            self._search_job = None
            self._run_search()

    def _run_search(self):
        self._search_job = None
        self.app.conn_query = self.search_var.get()
        self.refresh(force=True)          # a user action never waits for the throttle

    def _clear_search(self):
        self.search_var.set("")
        self._run_search()

    def _on_sort(self, sort):
        self.app.conn_sort = sort
        self.app.ui.set("conn_sort", {k: sort[k] for k in ("col", "reverse")})
        if self.pause_var.get():
            self._resort_frozen()
            return
        self.refresh(force=True)          # a user action never waits for the throttle

    def _resort_frozen(self):
        """Freeze keeps the rows; a header click puts THOSE rows in the new order.

        Under Freeze the arrow turned and nothing moved (external review,
        NOWE-6-3): refresh() stops at the pause, which is what Freeze is for. The
        rows on screen go to the worker as they are - no new data, and the count
        and the totals stay - and come back sorted. A list of pointers: 2.4 ms at
        500 000 rows (measured, see refresh), and the sort itself stays off this
        thread.
        """
        self._model.request({"frozen": list(self.table.items),
                             "sort": dict(self.table.sort), "now": self._now})
        self._poll_soon()

    # -- refresh ------------------------------------------------------------- #
    def _render(self, c):
        """Format ONE connection row. Called only for the rows on screen."""
        return self._row_text(self._now, self._unit, self.app.proc_map, c)

    def _render_as_of_now(self):
        """``_render`` that stays at this moment: rows copied together are idle since the
        same "now", in the same unit, however long the copying takes."""
        return functools.partial(self._row_text, self._now, self._unit, self.app.proc_map)

    def _row_text(self, now, unit, proc_map, c):
        last = c.get("last", now)
        idle = max(0.0, now - last)
        dur = max(0.0, last - c.get("first", now))
        packets = c.get("packets") or 0
        # The COLUMN is the session-long record "how much of this flow was in
        # impairment scope" (counted per packet as it passed), NOT a live lookup. A
        # closed or idle flow's ephemeral port has left the socket table, so a live
        # check flips every finished connection to "no" the instant it closes -
        # which read as "the tool caught almost nothing" even when it had impaired
        # them all while they were alive. "yes" is every packet, "no" none, and a
        # share in between: a call scope puts a call's checks in scope while its
        # media pass on the same flow, and the flag alone read "yes" for that.
        share = scope_share(c)
        scoped = (T("conns.yes") if share >= 1.0 else
                  T("conns.no") if share <= 0.0 else share_text(share))
        return (connection_proc(c, proc_map) or NO_NAME,
                c.get("pid") or "", c.get("proto", "IP"), c.get("ice") or "",
                c.get("remote_ip"),
                T(NETWORK_KEYS[network]) if (network := network_of(c)) else "",
                port_cell(c.get("remote_port")), port_cell(c.get("local_port")), packets,
                scoped, c.get("dropped", 0), loss_text(c),
                # delivered first (what the application got), captured after it -
                # the gap between the two pairs IS the damage this row suffered.
                # Each cell carries its own unit (utils.human_bytes): these five
                # columns were fixed at KB, which reads "5242880.0" for a 5 GB
                # flow and "0.0" for a 40-byte one. Per CELL rather than per
                # column, because the pairs that get compared ACROSS a row are
                # the same traffic before and after impairment and are therefore
                # close in size anyway, while down and up routinely differ by a
                # thousandfold and never share a reading.
                human_bytes(c.get("sent_in", 0)),
                human_bytes(c.get("sent_out", 0)),
                human_bytes(c.get("sent", 0)),
                human_bytes(c.get("bytes_in", 0)),
                human_bytes(c.get("bytes_out", 0)),
                # NOT human_bytes: a packet size lives between 40 and 65535 B,
                # so "1460" is the number a tester wants and "1.43 KB" is not.
                f"{avg_packet_bytes(c)}",
                rate_cell(average_speed(c), unit),
                f"{dur:.1f}", f"{idle:.1f}",
                self._clock(c.get("first")), self._clock(c.get("last")))

    def _clock(self, stamp):
        """A row's stamp as the time of day, "" before any session gave it one."""
        at = self.app.engine.row_clock.at(stamp)
        return "" if at is None else day_or_time(at)

    def _tag_of(self, c):
        """Colour a row EXACTLY when the "impaired?" column says anything but "no".

        Both read the stored per-flow record (the flag here, the count beside it in
        the column: the flag is set by the first packet the count counts), so the
        colour and the column can never disagree. They used to differ: the column read the stored
        record ("was this flow ever in impairment scope") while the highlight asked
        the engine LIVE ("is its port in the target set right now"). For a closed or
        idle flow those answer differently - the live check flips to "no" the moment
        the socket closes - so a row could be orange while its column said "no", and
        another could say "yes" with no colour. That mismatch is what read as "the
        table is wrong". One signal now, for both.

        Only when targeting actually narrows the traffic (``_scope_active``): with no
        target every flow counts as in scope, and colouring all of them is an alarm
        that means nothing.
        """
        return "impaired" if (self._scope_active and c.get("scoped")) else ""

    @staticmethod
    def _key_of(c):
        """Identity of a row, stable across sorts. MUST be unique per row.

        The protocol is part of it because portless rows (ICMP) have no ports to
        tell them apart: without it, ping and any other portless protocol to the
        same address - ESP or GRE to a VPN gateway, say - collapse to the same
        key, and the widget's key index is a dict, so selecting one would land on
        the other.
        """
        return (f"{c.get('proto')}|{c.get('local_port')}|"
                f"{c.get('remote_ip')}|{c.get('remote_port')}")

    def _sync_scope_note(self):
        """Re-word the note (and its bubble) when the coverage changed.

        The note states what the table COVERS, and both of its inputs can move
        while this page is already built: the preference is a checkbox, and the
        capture verdict lands when a session starts. A note describing the other
        state is the misleading sentence it exists to prevent.
        """
        sync_note(self, SCOPE_NOTES, SCOPE_TIPS, self.app.coverage().state,
                  "gui.pages.conns")

    def refresh(self, force=False):
        """Repaint always (cheap); rebuild off-thread (never blocks the UI).

        The table is virtualised, so a repaint costs a fraction of a millisecond
        whatever the model holds - it renders the rows ON SCREEN and nothing else.
        Re-measured 2026-08-18 on real Tk, 240 rows in the model, paired against
        the old formatter patched back in: giving each traffic cell its own unit
        made a repaint **1.9-2.1x** what it was - 0.28-0.43 ms against
        0.13-0.21 ms at a 23-slot viewport (DPI-unaware, six runs) and 0.21 ms
        against 0.10 ms at a 12-slot one (DPI-aware at 150%, two runs). Compare
        the PAIR, never these absolutes: they drifted by half again between runs
        on an idle machine, while the ratio held across both scalings. Once per
        700 ms tick that is nothing; it is written down because the sentence used
        to say "~0.1 ms", and a number in a comment is worth what its last
        measurement was worth.
        The filter and the sort are what grow - 361 ms at 500 000 rows,
        1.5 s at two million - and those now run on a worker (``AsyncModel``). The
        previous rows stay on screen while it works: a table that is one second
        stale is not a problem, a window that will not scroll or STOP is.
        """
        if self.pause_var.get():
            return
        app = self.app
        self._sync_scope_note()

        # 1) pick up a finished rebuild, if there is one (main thread, ~0 ms)
        result = self._model.poll()
        if result is not None:
            self._apply(result)

        # 2) the session clock, which STOPS when the session does: "idle" kept
        #    counting seconds on a stopped tester, which is simply not true
        self._now = app.engine.now_ref()
        self._unit = app.pref("rate_unit")
        self.table.repaint()            # ~0.1 ms: keeps idle/duration ticking over

        # 3) ask for a new rebuild, throttled - unless the user did something, in
        #    which case they get one now
        now = time.monotonic()
        self._refresh_proc_map(now)
        if not force and (now - self._last_build) < rebuild_interval(self._took):
            return
        made_from = self._settled_inputs()
        if not force and made_from is not None and made_from == self._built_from:
            return                      # the log is final and nothing else moved
        self._last_build = now
        self._model.request({
            # The ENGINE goes to the worker, not a snapshot of it - but NOT because
            # the copy is expensive. It is not: measured 2026-07-21 (Win11 AMD64,
            # CPython 3.14.6, median of 7) a pointer copy is 0.7 ms at the 200k cap
            # and 2.4 ms at 500k. This comment used to claim ~70 ms, which is wrong
            # by a factor of ~30 and would justify moving the call back here.
            # The real reason is the LOCK: connections_snapshot() acquires the
            # engine's _clock, the same lock the capture thread takes on every
            # logged packet. Taking the snapshot here would make the UI THREAD queue
            # behind the capture thread. On the worker that wait costs nobody a
            # frame, and the worker may call it safely for exactly that reason.
            "engine": app.engine,
            "query": app.conn_query,
            "sort": dict(self.table.sort),
            "limit": app.row_limit(),
            "now": self._now,
            # Not copied: proc_map is only ever REPLACED (_refresh_proc_map assigns
            # a new dict), never changed in place, so the one handed over describes
            # one moment for as long as the worker holds it. The CSV export has
            # always taken it the same way.
            "proc_map": app.proc_map,
            # Read on the UI thread and carried across, like every other input
            # here: the worker must not reach back into App (convention 26).
            "scoped_only": app.scoped_view(),
            # Handed back with the result: _apply remembers it only for a build
            # that actually finished (see _settled_inputs).
            "made_from": made_from,
        })
        # The tick is 700 ms apart, and a user who just hit a header or typed a
        # search should not wait that long to see the answer they asked for. Poll
        # the worker briskly until it lands, then stop.
        self._poll_soon()

    def _settled_inputs(self):
        """What a rebuild is made from - once nothing else can change it; else None.

        After STOP the rows cannot move, and the page still rebuilt the whole
        table every second: ~114 ms of a worker per second at 200 000 rows, for
        an answer already on screen (performance review W-C1(a)). Once the engine
        says its log is final (``connections_settled`` - NOT ``is_running``,
        which goes False before the stop's last writes to the rows), a rebuild
        from the same inputs is skipped. The inputs are everything the build
        reads besides the log; the clock is among them, and a stopped session's
        clock stands still. ``proc_map`` goes in as the dict itself, not its
        ``id()``: the tuple keeps it alive and ``==`` compares what it says.

        A request made while the log could still move carries None, so the first
        one after it is final always differs from what was built before; and only
        a build that FINISHED is remembered (``_apply``), so one that failed is
        simply asked for again.
        """
        app = self.app
        engine = app.engine
        if not engine.connections_settled():
            return None
        return (app.conn_query, self.table.sort.get("col"), self.table.sort.get("reverse"),
                app.row_limit(), app.scoped_view(), app.proc_map, self._now,
                engine.targeting_active())

    def _refresh_proc_map(self, now):
        """Read the port -> process fallback again, every ``PROC_MAP_S`` of a session.

        It lived in ``App._tick``, which built it on EVERY page - and only this
        page and the CSV export behind its button ever read it. Built here, it is
        built while somebody is looking at the rows it names, and the first
        refresh after coming back to the page reads it at once. ``refresh=False``:
        while a session runs, the engine's watchdog keeps the socket table fresh
        (see ``processes.port_process_map``).

        The FIRST refresh of the page reads it whatever the state. A session run
        entirely on another page and stopped before this one was opened left the
        map empty - ``App._tick`` used to fill it on every page - so every row
        captured without a name showed "?" (review of PR #251). After STOP the
        table holds the session's last walk, which is what the map always fell
        back to; later refreshes of a stopped session leave it alone.
        """
        app = self.app
        if self._proc_t is None or (app.running and now - self._proc_t > PROC_MAP_S):
            self._proc_t = now
            app.proc_map = port_process_map(refresh=False) or app.proc_map

    POLL_MS = 40

    def _poll_soon(self):
        """Main thread: check the worker often enough to feel instant, then stop."""
        if self._poll_job is not None:
            with crashlog.quiet("gui.pages.conns"):
                self.frame.after_cancel(self._poll_job)
            self._poll_job = None
        if not self._model.busy():
            return
        with crashlog.quiet("gui.pages.conns"):
            self._poll_job = self.frame.after(self.POLL_MS, self._drain_model)

    def teardown(self):
        """Put both timers away before the widgets they are scheduled on go.

        The worker is deliberately left alone: it touches no widget and hands its
        result to a queue nobody will read any more, so it finishes and is
        collected. Cancelling it would need a second mechanism to prove it stopped.
        """
        for name in ("_poll_job", "_search_job"):
            job = getattr(self, name, None)
            if job is not None:
                with crashlog.quiet("gui.pages.conns"):
                    self.frame.after_cancel(job)
                setattr(self, name, None)

    def _drain_model(self):
        self._poll_job = None
        result = self._model.poll()
        # A rebuild that was already on its way when the user pressed Freeze landed
        # here and changed the frozen table (external review, P3-25). Under Freeze
        # only the frozen rows re-sorted come through; fresh data waits for the next
        # one, which refresh() asks for once Freeze is off.
        if result is not None and ("frozen" in result or not self.pause_var.get()):
            self._apply(result)
            self.table.repaint()
        self._poll_soon()

    def _build_model(self, request):
        """Runs on the WORKER thread. Touches no widget, and must not raise."""
        if "frozen" in request:             # the rows on screen, in a new order
            return {"frozen": sort_connections(request["frozen"],
                                               request["sort"]["col"],
                                               request["sort"]["reverse"],
                                               now=request["now"])}
        started = time.perf_counter()       # the wall time rebuild_interval scales
        # limit=None: the raw rows, unsorted - the engine no longer sorts a table
        # this page is about to sort by the user's column anyway
        conns = request["engine"].connections_snapshot(limit=None)
        # "Show only the targeted traffic": drop the rows the targeting never
        # selected, BEFORE filtering, sorting and totalling, so the table, the
        # "shown X of Y" counter and the footer all describe the same set. The
        # flag is the row's own sticky `scoped` - once a flow has been in scope it
        # stays listed, which is the same answer the "impaired?" column gives and
        # deliberately NOT a live re-check (a finished flow would flip to "no" the
        # moment its port left the socket table; see engine._log_conn).
        if request.get("scoped_only"):
            conns = [c for c in conns if c.get("scoped")]
        # ONE filtering pass for both answers. It used to be two - the sort filtered
        # and then the footer's total filtered the whole table again, compiling the
        # query a second time - which is a doubled pass on the thread that exists to
        # keep the table cheap. MEASURED 2026-09-02 at 10k / 50k / 200k rows
        # (internal_tools/bench_conn_model.py): 1.83x to 2.00x faster with something
        # typed in the search box, and level with it empty, where the old second
        # pass was only a list copy.
        kept = filter_connections(conns, request["query"], request["proc_map"])
        # SUMMED BEFORE THE SORT, and that order is measured rather than tidy: the
        # sort reorders `kept` in place, and walking two hundred thousand dicts in
        # sorted order instead of allocation order costs enough to turn the whole
        # change NEGATIVE on an empty query (0.85x). Summing first, 1.04-1.14x.
        # Order does not matter to a sum, so this costs nothing to obey.
        #
        # Summed over the FILTERED set and not the limited `shown`: the footer must
        # count every matching flow, not only the rows the cap let through.
        totals = sum_traffic(kept)
        # the limit is passed IN, so it can bound the sort itself instead of only
        # trimming its result (see views.filter_sort_connections)
        shown = sort_connections(kept, request["sort"]["col"],
                                 request["sort"]["reverse"],
                                 now=request["now"], limit=request["limit"])
        # Whether a target is narrowing at all. With no target every flow is in
        # scope, so the whole-table tint would mean nothing - it fires only when
        # targeting is on (per-row scope is then checked live in _tag_of). One
        # cheap lock instead of the old O(n) any_scoped/any_unscoped scan.
        scope_active = request["engine"].targeting_active()
        return {"rows": shown, "total": len(conns), "limit": request["limit"],
                "totals": totals, "scope_active": scope_active,
                "made_from": request.get("made_from"),
                "took": time.perf_counter() - started}

    def _apply(self, result):
        """Main thread: swap the finished model in whole."""
        if "frozen" in result:              # the same rows: count and totals stay
            self.table.set_model(result["frozen"], render=self._render, key_of=self._key_of,
                                 tag_of=self._tag_of, as_of_now=self._render_as_of_now)
            return
        rows, total, limit = result["rows"], result["total"], result["limit"]
        self._scope_active = result.get("scope_active", False)
        self._built_from = result.get("made_from")
        self._took = result.get("took", self._took)
        # WHY it would be empty, before handing the rows over: an empty table
        # with nothing typed means no traffic yet, and telling that user that
        # "nothing matches what you are looking for" is a lie about a search
        # they never made.
        # ...and with no session, the one thing to do is START, which "as soon as
        # traffic goes through" did not say (UX audit 2026-11-13, UX-GUI-016)
        self.table.set_empty_text("tables.no_conns_match" if self.search_var.get().strip()
                                  else "tables.no_conns_yet" if self.app.running
                                  else "tables.no_conns_stopped")
        # LAZY: hand over the raw rows; _render runs for the visible ones only
        self.table.set_model(rows, render=self._render, key_of=self._key_of,
                             tag_of=self._tag_of, as_of_now=self._render_as_of_now)
        self.export_btn.state(["!disabled"] if rows else ["disabled"])
        if limit and len(rows) >= limit:
            text = T("conns.shown_of_limited", shown=len(rows), total=total, limit=limit)
        else:
            text = T("conns.shown_of", shown=len(rows), total=total)
        self.count.config(text=text)
        t = result.get("totals") or {"down": 0, "up": 0, "total": 0}
        # The footer sums the WHOLE filtered set, so it holds the largest numbers
        # on the page - it was the worst reader of the fixed KB unit, not an
        # afterthought to it. The unit now travels inside the value, so the
        # sentence no longer names one.
        self.totals.config(text=T("conns.totals",
                                  down=human_bytes(t["down"]),
                                  up=human_bytes(t["up"]),
                                  total=human_bytes(t["total"])))
