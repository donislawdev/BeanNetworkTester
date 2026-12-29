"""Sockets: which ports are open on this computer, and which program holds them?

Read when the page is first looked at and then when asked, or by itself while its box is ticked - and by itself
ONLY while the page is looked at. The time between two reads grows with what one read costs, so a computer with a
hundred thousand sockets is not kept busy by a table (``sockets.read_every_ms``).

One request at a time: the worker keeps only the last one that waits, so a search sent behind a read would be
answered for the table before it. What was typed meanwhile is asked for when the answer lands.
"""
import time
from collections import deque

from ....gui import csv_export, field_actions
from ....gui.tool_job import ToolJob
from ....i18n import T
from ....nettools import sockets
from ....nettools.tcphealth import Request, key_of
from ....tcprow import Connection
from ....views import day_or_time
from ..rows import address_lines, health_line, program_lines, server_lines
from ..specs import Ask, Move, Table
from .base import A_PID, AN_IPV4, ToolState, clock, column, failure
from .details import tables_in_words

READ, MARK, VIEW = "read", "mark", "view"
TABLE = "sockets"
AFTER_MS = 250                  # after the last letter of a search
BEAT_MS = 250                   # a beat comes twice a second: the one nearest to the moment is taken
SHOWS = {sockets.ALL: "tools.sockets.show_all", sockets.LISTENING: "tools.sockets.show_listening",
         sockets.CONNECTED: "tools.sockets.show_connected", sockets.SINCE_MARK: "tools.sockets.show_mark"}
INKS = {sockets.NEW: "good", sockets.CLOSED: "text_muted"}


def _process(one):
    """A service host with the service it runs, as Resource Monitor writes it."""
    return T("tools.sockets.proc_service", proc=one.proc, service=one.service) if one.service and one.proc else one.proc


def _opened(one):
    """When it was opened. Where the system does not say, "~" and the read that saw it first."""
    if one.created is not None:
        return day_or_time(one.created)
    return "" if one.seen_at is None else T("tools.sockets.opened_seen", time=day_or_time(one.seen_at))


def _change(one):
    if one.change == sockets.NEW:
        return T("tools.sockets.new")
    return T("tools.sockets.closed_at", time=clock(one.at)) if one.change == sockets.CLOSED else ""


def _closed():
    return T("tools.sockets.closed_at", time=clock(0))


def _long_ago():
    return T("tools.sockets.opened_seen", time=day_or_time(0))


def _longest_state():
    return "ESTABLISHED"            # the longest one a connection spends any time in


def _said(value):
    return "" if value is None else str(value)


class State(ToolState):
    GO, STOP, COPY, SAVE_TIP = "tools.sockets.refresh", "", "", "tips.tools_sockets_export"
    MOVES = (Move("mark", "tools.sockets.mark", "tips.tools_sockets_mark"),)
    ASKS = (
        Ask("query", "fields.search", tip="tips.tools_sockets_search", hint="win.sockets.hint", view=True),
        Ask("show", "tools.sockets.show", sockets.ALL, lambda: [(which, T(SHOWS[which])) for which in sockets.SHOWS],
            "tips.tools_sockets_show", width="choice_width", view=True),
        Ask("live", "tools.sockets.live", False, tip="tips.tools_sockets_live", extra=True, view=True),
        Ask("every", "tools.sockets.every", sockets.DEFAULT_EVERY_S,
            lambda: [(seconds, T("tools.sockets.seconds", n=seconds)) for seconds in sockets.EVERY_S],
            "tips.tools_sockets_every", width="number_width", extra=True, view=True))

    def __init__(self, program, tool):
        super().__init__(program, tool)
        self.job = ToolJob("tool-sockets", self.wake)
        self.quiet = False              # the read that is out was nobody's wish: no button waits for it
        self.due = ""                   # READ or MARK, asked for while such a read was out
        self.same = True                # the rows are the answer to the same search as before
        self.tried = self.failed = None # the search, the order and the choice of the last work, and of one that broke
        self.read_at = None             # ``time.monotonic()`` of the last read
        self.took = deque(maxlen=2)     # what the last reads cost, in ms
        self.failures, self.gave_up = 0, False      # reads that failed in a row
        self.resets = []                # the workers of the resets the table was not read after
        self.typed = 0                  # which letter of the search it was
        self.tables = (Table(
            TABLE, tool.title, (
                column(tool.id, "proc", _process, 190, title="win.col.program"),
                column(tool.id, "pid", lambda one: _said(one.pid), 64, True, title="conns.pid", says=A_PID),
                column(tool.id, "proto", lambda one: one.proto, 84, title="win.col.proto"),
                column(tool.id, "local_ip", lambda one: one.local_ip, 130, says=AN_IPV4),
                column(tool.id, "local_port", lambda one: str(one.local_port), 90, True, title="win.col.local_port"),
                column(tool.id, "state", lambda one: one.state, 110, says=(_longest_state,)),
                column(tool.id, "opened", _opened, 110, falls=True, says=(_long_ago,)),
                column(tool.id, "change", _change, 110, falls=True, says=("tools.sockets.new", _closed)),
                column(tool.id, "remote_ip", lambda one: one.remote_ip, 150, title="win.col.remote_ip", says=AN_IPV4),
                column(tool.id, "remote_port", lambda one: _said(one.remote_port), 90, True, title="win.col.remote_port")),
            row_key=lambda one: one.key, sort=sockets.DEFAULT_SORT[0], descending=sockets.DEFAULT_SORT[1],
            ink=lambda one: INKS.get(one.change, ""), fills="proc",
            empty_title="win.tool.nothing", empty_text="tools.sockets.empty"),)

    # -- asked by a person -------------------------------------------------------------------------------- #
    def answer(self, key, value):
        super().answer(key, value)
        if key == "query":
            self.typed += 1
            now = self.typed
            self.program.desk.later(AFTER_MS, lambda: self._look() if now == self.typed else None)
        elif key == "show":
            self._look()
        else:
            self.failures, self.gave_up = 0, False
            if key == "live" and value:
                self.read_at = None     # ticked: the first read is now
            self.seen()
        self.tell()

    def fill(self, **answers):
        filled = super().fill(**answers)
        self._look()
        return filled

    def order(self, table_id, by, descending):
        super().order(table_id, by, descending)
        self._look()

    def hidden(self):
        return () if self.asked["live"] else ("every",)

    def begin(self):
        self._want(READ)

    def move(self, _key):
        """"Mark now": a read of its own, because the last one may be minutes old."""
        self.asked["show"] = sockets.SINCE_MARK
        self.broken = None
        self._want(MARK)
        self.tell()

    def _want(self, kind):
        """A read that a person waits for. While the table reads for itself it comes right after."""
        if self.job.busy():
            self.due, self.quiet = kind, False
        else:
            self._ask(kind)

    # -- the worker ------------------------------------------------------------------------------------------ #
    @property
    def latest(self):
        """``sockets.View``: the newest answer, whichever kind of work gave it."""
        return max(self.job.value.values(), key=lambda view: view.made, default=None)

    def _inputs(self):
        return self.asked["query"], self.order_of(TABLE), self.asked["show"]

    def _look(self):
        """The rows for the search, the order and the choice as they are now. Nothing is read."""
        latest = self.latest
        if latest is None or self.job.busy() or self._inputs() in ((latest.query, latest.sort, latest.show), self.failed):
            return
        self._ask(VIEW, quiet=True)

    def _ask(self, kind, quiet=False):
        self.tried = query, (by, descending), show = self._inputs()
        before, self.quiet = self.latest.snapshot if self.latest else None, quiet
        if kind == VIEW:
            self.job.run(VIEW, lambda: sockets.table(before, query, by, descending, show=show))
        else:
            self.job.run(READ, lambda: sockets.table(None, query, by, descending, before, not quiet, show, kind == MARK))

    def settle(self):
        outcome = self.job.collect()
        if outcome is None:
            return
        if outcome.kind == READ:
            self._read_ended(outcome)
        self.failed = self.tried if outcome.error else None
        last = outcome if outcome.error else self.job.last.get(READ)
        self.broken = failure(last) if last is not None and last.error else None
        self.same = outcome.kind == READ
        kind, self.due = self.due, ""
        if kind:
            self._ask(kind)
        else:
            self.quiet = False
            self._look()                # what was typed or chosen while it was out
        self.tell()

    def _read_ended(self, outcome):
        self.read_at = time.monotonic()
        self.took.append(outcome.elapsed_ms)
        self.failures = self.failures + 1 if outcome.error else 0
        if self.failures >= sockets.FAILURES_TO_STOP and self.asked["live"]:
            self.asked["live"], self.gave_up = False, True

    # -- by itself, while it is looked at ------------------------------------------------------------------------ #
    @property
    def beats(self):
        return bool(self.asked["live"] or self.resets) and self.program.tools.shows(self.tool.id)

    def seen(self):
        if self.job.busy():
            return
        if READ not in self.job.last:
            self.go()
        elif self.resets and not any(worker.is_alive() for worker in self.resets):
            self.resets = []            # so the row of a connection that was reset says it is closed
            self.go()
        elif self.asked["live"] and self._waited():
            self._ask(READ, quiet=True)

    def _every_ms(self):
        return sockets.read_every_ms(self.asked["every"], min(self.took, default=0), self.failures)

    def _waited(self):
        return self.read_at is None or (time.monotonic() - self.read_at) * 1000 + BEAT_MS >= self._every_ms()

    # -- what it says -------------------------------------------------------------------------------------------------- #
    @property
    def working(self):
        return self.job.busy() and not self.quiet

    @property
    def done(self):
        return bool(self.latest and self.latest.rows)

    def rows(self, _table_id):
        return self.latest.rows if self.latest else ()

    def steady(self, _table_id):
        return self.same

    def why_empty(self, table_id):
        latest = self.latest
        if latest is None:
            return super().why_empty(table_id) or (T("win.tool.nothing"), T("tools.sockets.empty_failed"))
        if not latest.snapshot.sockets:
            return None
        return T("win.tool.nothing"), T("tools.sockets.empty_since_mark" if latest.show == sockets.SINCE_MARK
                                        and not latest.query else "tools.sockets.empty_match")

    def status(self):
        read, latest = self.job.last.get(READ), self.latest
        if self.working or read is None:
            return T("tools.common.working")
        if latest is None:
            return ""
        shown = T("conns.shown_of", shown=len(latest.rows), total=latest.total)
        if read.error:
            return " ".join((T("tools.sockets.note_stale", time=clock(latest.snapshot.read_at)), shown))
        at, ms, chosen, every = clock(read.finished), read.elapsed_ms, self.asked["every"], self._every_ms() / 1000
        said = T("tools.sockets.status_read", time=at, ms=ms)
        if self.asked["live"]:
            slow = round(every, 1) > chosen
            said = T("tools.sockets.status_live_slow" if slow else "tools.sockets.status_live", time=at, ms=ms,
                     every=f"{round(every, 1):g}", chosen=chosen)
        return " ".join((said, f"{shown}."))

    def says(self):
        latest, said = self.latest, []
        if self.gave_up:
            said.append(T("tools.sockets.note_live_stopped", n=sockets.FAILURES_TO_STOP))
        if latest is None:
            return said
        snapshot = latest.snapshot
        mark = snapshot.carry.mark if snapshot.carry is not None else None
        if mark is not None and self.asked["show"] == sockets.SINCE_MARK:
            said.append(T("tools.sockets.note_mark" if mark.asked else "tools.sockets.note_since_first",
                          time=clock(mark.at)))
            if mark.dropped:
                said.append(T("tools.sockets.note_mark_dropped", n=mark.dropped, max=sockets.MAX_CLOSED))
        unnamed = sockets.without_owner(snapshot)
        if unnamed:
            said.append(T(sockets.no_owner_note(), count=unnamed))
        return said

    def notes(self):
        failed = [name.split("/v") for name in (self.latest.snapshot.failed if self.latest else ())]
        return [("warn", T("win.sockets.missing", tables=tables_in_words(failed)))] if failed else []

    # -- the menu of a row ------------------------------------------------------------------------------------------------ #
    def actions(self, _table_id, one):
        ip = one.remote_ip.split("%")[0]        # a field of the settings takes no zone, a ping needs it
        return [*program_lines(self.program, one.proc), *server_lines(self.program, ip, _said(one.remote_port)),
                (T("menu.reset_connection"), (lambda: self._reset(one)) if self._can_reset(one) else None), None,
                self._health(one), *address_lines(self.program, one.remote_ip)]

    @staticmethod
    def _as_logged(one):
        """The row in the words of the log of connections, which the reset reads."""
        return {"proto": one.proto, "local_port": one.local_port, "remote_ip": one.remote_ip,
                "remote_port": one.remote_port}

    def _can_reset(self, one):
        """Not one that is closed, nor one nobody holds any more: Windows refuses that one (TIME_WAIT)."""
        return bool(one.change != sockets.CLOSED and one.pid != 0 and one.remote_ip and one.remote_port is not None
                    and field_actions.can_reset(self._as_logged(one)))

    def _reset(self, one):
        worker = field_actions.reset_connection(self.program.app, self._as_logged(one))
        if worker is not None:
            self.resets.append(worker)
            self.tell()

    def _health(self, one):
        """A closed connection only while it is watched already: its numbers are there."""
        connection = Connection(one.local_ip, one.local_port, one.remote_ip, one.remote_port)
        line = health_line(self.program, one.proto, one.remote_ip, one.state,
                           lambda: Request(one.proc, one.pid, connection=connection))
        watcher = self.program.tools.states.get("tcphealth")
        gone = one.change == sockets.CLOSED and (watcher is None or key_of(connection) not in watcher.list.watches)
        return (line[0], None) if gone else line

    def save(self):
        csv_export.export_sockets(self.program.app, list(self.latest.rows))
