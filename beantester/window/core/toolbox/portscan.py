"""Port scan: which ports of another computer answer?

The name is looked up and the pace is chosen before anything is sent, so a scan that can take long is asked
about first, with how long.
"""
import time

from ....gui import csv_export
from ....gui.tool_job import duration_text
from ....i18n import T
from ....nettools import portscan
from ..specs import Ask, Table
from .base import PORTS, RUN, JobState, column

NAMES = {portscan.TCP: "tools.portscan.tcp", portscan.UDP: "tools.portscan.udp"}
INKS = {portscan.OPEN: "good", portscan.UNREACHABLE: "warn", portscan.DENIED: "warn", portscan.FAILED: "warn"}
# What these sentences say is true of every scan: a person who knows it does not have to read it again.
KNOWN = {f"tools.portscan.say.{name}" for name in ("tcp_silent", "again", "udp", "udp_no_closed", "udp_rate")}
ASK_OVER_S = 300                # every port of a computer behind a router takes about 1 h 42 min
TABLE = "port_scan"


def counted(text):
    """How many ports somebody has typed, said beside the field."""
    count = portscan.listed_count(text)
    return T("tools.portscan.ports_count", n=count) if count else ""


def _detail(row):
    if row.reply:
        return T("tools.portscan.detail.reply", bytes=row.reply)
    if row.code and row.state not in (portscan.CLOSED, portscan.SILENT):
        return T("tools.portscan.detail.code", code=row.code)
    return ""


class State(JobState):
    GO, BLAMES = "tools.portscan.scan", "address"
    BLAMES_FOR = dict.fromkeys((f"{portscan.REFUSALS}error_zero", f"{portscan.REFUSALS}error_none"), "ports")
    COPY_TIP, SAVE_TIP = "tips.tools_portscan_copy", "tips.tools_portscan_export"
    ASKS = (
        Ask("address", "tools.portscan.address", tip="tips.tools_portscan_address", hint="win.tool.address_hint"),
        Ask("ports", "tools.portscan.ports", portscan.COMMON_TEXT, tip="tips.tools_portscan_ports", echo=counted,
            ready=(("tools.portscan.common", "tips.tools_portscan_common", portscan.COMMON_TEXT),
                   ("tools.portscan.well_known", "tips.tools_portscan_well_known", portscan.WELL_KNOWN),
                   ("tools.portscan.all", "tips.tools_portscan_all", portscan.ALL_PORTS))),
        # UDP is slower and answers less: the help says why
        Ask(portscan.TCP, NAMES[portscan.TCP], True, tip="tips.tools_portscan_tcp", extra=True),
        Ask(portscan.UDP, NAMES[portscan.UDP], False, tip="tips.tools_portscan_udp", extra=True))

    def __init__(self, program, tool):
        super().__init__(program, tool)
        self.tables = (Table(
            TABLE, tool.title, (
                column(tool.id, "port", portscan.port_text, 110, says=PORTS),
                column(tool.id, "proto", lambda row: row.proto, 90, title="win.col.proto"),
                column(tool.id, "state", lambda row: T(f"tools.portscan.state.{row.state}"), 150,
                       ink=lambda row: INKS.get(row.state, ""),
                       says=tuple(f"tools.portscan.state.{state}" for state in portscan.STATES)),
                column(tool.id, "service", lambda row: row.service, 170),
                column(tool.id, "detail", _detail, 180)),
            row_key=lambda row: row.key, sort=portscan.DEFAULT_SORT[0], descending=portscan.DEFAULT_SORT[1],
            fills="detail", empty_title="win.tool.empty", empty_text="tools.portscan.empty"),)

    # -- the work ---------------------------------------------------------------------------------------- #
    def new_progress(self):
        return portscan.Progress()

    def begin(self):
        target = self.read("address", portscan.parse_target)
        matcher = self.read("ports", portscan.parse_ports)
        protocols = self.ticked(*portscan.PROTOCOLS)
        if not self.wrong:
            self.plan(lambda progress: portscan.plan(target, matcher, protocols, wanted=lambda: not progress.stopped))

    def planned(self, found):
        longest = portscan.estimate_s(found)
        self.left = longest > ASK_OVER_S and not self.program.desk.sure(
            T("tools.portscan.long_title"),
            T("tools.portscan.long_body", time=duration_text(longest), ports=len(found.ports),
              protocols=", ".join(found.protocols), address=found.target.address), T("tools.portscan.scan"), False)
        if not self.left:
            self.start(lambda progress: portscan.scan(found, progress))

    def doing(self, progress):
        if self.job.doing != RUN:
            return T("tools.portscan.planning")
        if progress.at is None:
            return T("tools.common.working")
        if progress.again:
            return T("tools.portscan.progress_again", count=progress.again, percent=progress.percent())
        proto, port = progress.at
        said = T("tools.portscan.progress", proto=T(NAMES[proto]), port=port, percent=progress.percent(),
                 opened=progress.opened)
        left = progress.left_s(time.monotonic())
        return said if left is None else f"{said} {T('tools.portscan.left', time=duration_text(left))}"

    def flows(self, result):
        return result.flows

    # -- what it says ------------------------------------------------------------------------------------- #
    def rows(self, table_id):
        return portscan.sort(self.result.rows, *self.order_of(table_id)) if self.result else ()

    def why_empty(self, _table_id):
        stopped = self.result is not None and self.result.stopped
        return (T("win.tool.empty"), T("tools.portscan.empty_stopped")) if stopped else None

    def outcome(self):
        if not self.done or not self.result.rows:       # stopped before the first port was asked
            return None
        found = portscan.counts(self.result)
        by_state = {state: sum(count for (_proto, one), count in found.items() if one == state)
                    for state in portscan.STATES}
        return "good" if by_state[portscan.OPEN] else "info", T(
            "tools.portscan.count", open=by_state[portscan.OPEN], silent=by_state[portscan.SILENT],
            total=sum(found.values()))

    def _said(self, known):
        found = portscan.conclusions(self.result) if self.done else ()
        return [T(key, **args) for key, args in found if (key in KNOWN) == known]

    def says(self):
        said, result = self._said(False), self.result
        if self.done and result.stopped:
            said.append(T("tools.portscan.note_stopped", made=result.made, planned=result.planned))
        if self.done and result.plan.skipped_zero:
            said.append(T("tools.portscan.note_zero"))
        return said

    def about(self, result):
        plan = result.plan
        return [T("tools.portscan.note_scanned", address=plan.target.address, ports=len(plan.ports),
                  protocols=", ".join(plan.protocols))]

    def explains(self):
        if not self.done:
            return ()
        plan = self.result.plan
        name = [T("tools.portscan.note_name", name=plan.target.typed)] if plan.target.name else []
        return [*self._said(True), *name, T(
            "tools.portscan.note_near" if plan.pace.near else "tools.portscan.note_far", at_once=plan.pace.at_once,
            rate=plan.pace.per_second, s=portscan.seconds_text(plan.pace.wait_s))]

    def report(self):
        return portscan.report(self.result)

    def save(self):
        csv_export.export_scan(self.program.app, self.rows(TABLE), self.result.plan.target.address, self.result.started)

    def help(self):
        return "tools.portscan.help_body", "tools.portscan.help_states", "tools.portscan.help_sends"
