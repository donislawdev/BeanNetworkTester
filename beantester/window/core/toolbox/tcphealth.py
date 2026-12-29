"""TCP health: what the system's own TCP measures for the connections a person chose.

They come here from the menu of a row: of the sockets, or of the connections of a session. Read once a second
while the page is looked at, or all the time when that is ticked. One worker run reads everything on the list,
and the next one starts after it has answered: a run waiting behind another is replaced by a newer one, and the
first request would be lost.
"""
import time
from functools import partial

from ....gui.tool_job import ToolJob
from ....i18n import T
from ....nettools import tcphealth
from ....nettools.sockets import CONNECTED
from ..specs import Ask, Chart, Move, Series, Table
from .base import ToolState, clock, column, failure, on_linux
from .details import details_table, limit_lines, say

LIST, DETAILS = "tcp_health", "tcp_health_details"
CYCLE = "cycle"
EVERY_S = 0.75                  # a beat comes twice a second, so this is every second one
REFUSED = {tcphealth.GONE: "tools.tcphealth.log_gone", tcphealth.AMBIGUOUS: "tools.tcphealth.log_ambiguous"}
COLUMNS = (("process", 180), ("local", 180), ("remote", 200), ("state", 130), ("rtt", 110), ("resent", 110))
OWN_ON_LINUX = ("state", "resent")
# Linux keeps no time of a single round trip, only the smoothed one
SERIES = (Series("smoothed", "tools.tcphealth.legend_smoothed", "chart_down"),
          Series("sample", "tools.tcphealth.legend_sample", "chart_up"))[:1 if on_linux() else 2]
CHART = Chart("tcp_health", SERIES, "ms")


def _ink(tagged):
    return "warn" if tagged else ""


class State(ToolState):
    GO, STOP = "win.tcphealth.choose", ""
    COPY, COPY_TIP, VIEW = "tools.tcphealth.copy_report", "tips.tools_tcphealth_copy", "tcphealth"
    MOVES = (Move("stop", "tools.tcphealth.stop",
                  "tips.tools_tcphealth_stop_linux" if on_linux() else "tips.tools_tcphealth_stop"),)
    ASKS = (Ask("background", "tools.tcphealth.background", False, tip="tips.tools_tcphealth_background", extra=True,
                view=True),)

    def __init__(self, program, tool):
        super().__init__(program, tool)
        self.job = ToolJob("tool-tcphealth", self.wake)
        self.list = tcphealth.Watchlist()
        self.asked_at = 0.0             # ``time.monotonic()`` of the last run
        self.blocker = tcphealth.blocker()      # a key: why nothing can be watched without more rights
        says = {"state": tuple(partial(say, word) for word in tcphealth.STATE_VOCABULARY), "rtt": (tcphealth.NO_RTT,)}
        self.tables = (
            Table(LIST, tool.title, tuple(
                column(tool.id, key, lambda watch, at=at: say(tcphealth.cells(watch)[at]), width, key in ("rtt", "resent"),
                       tip=f"tips.tools_tcphealth_col_{key}_linux" if on_linux() and key in OWN_ON_LINUX else "",
                       says=says.get(key, ()))
                for at, (key, width) in enumerate(COLUMNS)),
                row_key=lambda watch: watch.key, sort="", descending=False, fills="process",
                ink=lambda watch: _ink(tcphealth.tag_of(watch)),
                empty_title="win.tcphealth.nothing", empty_text="tools.tcphealth.empty"),
            details_table(tool.id, DETAILS, "tools.tcphealth.empty_details", lambda one: _ink(one.tag)))

    # -- the list ------------------------------------------------------------------------------------------ #
    def begin(self):
        """To where the connections are: one is taken from the menu of its row."""
        self.program.tools.open_with("sockets", show=CONNECTED)

    def ask(self, request):
        """From the menu of a row: ``tcphealth.Request``."""
        if request.connection is not None:
            self.chosen[LIST] = tcphealth.key_of(request.connection)
        if self.list.ask(request) == tcphealth.FULL:
            self.program.log.say(T("tools.tcphealth.log_full", n=tcphealth.MAX_WATCHED))
        self._read()
        self.tell()

    def can(self, _key):
        return self.watch is not None

    def move(self, _key):
        """The system goes on counting for it: another program may be watching it too."""
        self.list.remove(self.watch.key)
        self.tell()

    @property
    def watch(self):
        """The one whose details are shown: the first one until a person chose."""
        watches = self.list.watches
        return watches.get(self.chosen.get(LIST)) or next(iter(watches.values()), None)

    # -- the worker -------------------------------------------------------------------------------------------- #
    @property
    def beats(self):
        return self.list.busy() and bool(
            self.list.pending or self.asked["background"] or self.program.tools.shows(self.tool.id))

    def beat(self):
        if self.list.pending or time.monotonic() - self.asked_at >= EVERY_S:
            self._read()

    def _read(self):
        if self.job.busy() or not self.list.busy():
            return
        self.asked_at = time.monotonic()
        requests, connections = self.list.take(), self.list.to_read()
        self.job.run(CYCLE, lambda: tcphealth.cycle(requests, connections))

    def settle(self):
        outcome = self.job.collect()
        if outcome is None:
            return
        self.broken = failure(outcome) if outcome.error else None
        if outcome.error:
            for request in self.list.lost():
                self._not_added("tools.tcphealth.log_lost", request)
        else:
            before = set(self.list.watches)
            for request, kind in self.list.apply(outcome.value, outcome.finished):
                self._not_added(REFUSED.get(kind, "tools.tcphealth.log_unreadable"), request)
            self.chosen[LIST] = next((key for key in reversed(self.list.watches) if key not in before),
                                     self.chosen.get(LIST))
        if self.list.pending:
            self._read()
        self.tell()

    def _not_added(self, key, request):
        asked = request.target or request.connection
        self.program.log.say(T(key, address=f"{asked.remote_ip}:{asked.remote_port}"))

    # -- what it says --------------------------------------------------------------------------------------------- #
    @property
    def live(self):
        return self.watch is not None and self.watch.reading

    @property
    def done(self):
        return bool(self.list.watches)

    def points(self):
        """For the chart: (seconds, smoothed, the newest one), without the last on Linux."""
        return [point[:len(SERIES) + 1] for point in self.watch.history] if self.watch else []

    def rows(self, table_id):
        if table_id == DETAILS:
            return tcphealth.details(self.watch) if self.watch else ()
        watches, (by, descending) = list(self.list.watches.values()), self.order_of(LIST)
        at = next((at for at, (key, _width) in enumerate(COLUMNS) if key == by), None)
        return watches if at is None else sorted(watches, key=lambda watch: tcphealth.sort_key(watch, at),
                                                 reverse=descending)

    def status(self):
        return T("tools.tcphealth.status", time=clock(self.list.read_at)) if self.list.read_at else ""

    def notes(self):
        return [("warn", T(self.blocker))] if self.blocker else []

    def actions(self, table_id, item):
        return limit_lines(self.program, item.address, "tools.tcphealth.log_limited") if table_id == DETAILS else ()

    def report(self):
        return tcphealth.report(self.list)

    def help(self):
        return ("tools.tcphealth.help_linux" if on_linux() else "tools.tcphealth.help_body",)
