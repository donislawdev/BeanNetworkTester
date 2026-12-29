"""Port check: can a program on this computer use this port?

Checked when asked, never while a person types: every port is 262 140 questions to the system. Where Windows
writes each of them to its Security log a person is asked first.
"""
from typing import NamedTuple, Optional

from ....gui import csv_export
from ....i18n import T
from ....nettools import portcheck, portscan
from ..rows import program_lines
from ..specs import Ask, Table
from .base import PORTS, JobState, column
from .portscan import counted

TABLE = "port_check"
PROTOCOLS = {"TCP": "tools.portcheck.tcp", "UDP": "tools.portcheck.udp"}
FAMILIES = {4: "tools.portcheck.ipv4", 6: "tools.portcheck.ipv6"}
INKS = {portcheck.IN_USE: "bad", portcheck.UNSEEN: "bad", portcheck.RESERVED: "bad", portcheck.DENIED: "bad",
        portcheck.CLOSING: "warn", portcheck.FAILED: "warn", portcheck.UNREAD: "warn"}
PLACES = {portcheck.ANYWHERE: "tools.portcheck.listens.any", portcheck.THIS_COMPUTER: "tools.portcheck.listens.loopback",
          portcheck.CONNECTION: "tools.portcheck.listens.connection"}


class Wanted(NamedTuple):
    """What is to be checked, and what a person has to know first."""
    matcher: object
    protocols: tuple
    families: tuple
    logged: Optional[tuple]         # (how many ports, does Windows log them for sure?)


def _verdict(row):
    return T(f"tools.portcheck.verdict.{row.verdict}", code=row.code)


def _failed():
    return T("tools.portcheck.verdict.failed", code=10055)      # the codes of Windows have five digits


def _holder(pid, name):
    if name and pid is not None:
        return T("tools.portcheck.holder", name=name, pid=pid)
    return T("tools.portcheck.holder_pid", pid=pid) if pid is not None else name


def _versions(families):
    return ", ".join(T(FAMILIES[family]) for family in families)


class State(JobState):
    GO, STOP, SAVE_TIP = "tools.portcheck.check", "tools.portcheck.stop", "tips.tools_portcheck_export"
    COPY = ""
    ASKS = (
        Ask("ports", "tools.portcheck.ports", tip="tips.tools_portcheck_ports", hint="win.tool.ports_hint", echo=counted,
            ready=(("tools.portcheck.all", "tips.tools_portcheck_all", portcheck.ALL_PORTS),)),
        *(Ask(proto, title, True, tip="tips.tools_portcheck_protocol", extra=True) for proto, title in PROTOCOLS.items()),
        *(Ask(f"ipv{family}", title, True, tip="tips.tools_portcheck_family", extra=True)
          for family, title in FAMILIES.items()),
        Ask("hide_free", "tools.portcheck.hide_free", False, tip="tips.tools_portcheck_hide_free", extra=True, view=True))

    def __init__(self, program, tool):
        super().__init__(program, tool)
        self.tables = (Table(
            TABLE, tool.title, (
                column(tool.id, "port", portscan.port_text, 110, True, says=PORTS),
                column(tool.id, "proto", lambda row: row.proto, 80, title="conns.proto"),
                column(tool.id, "family", lambda row: T(FAMILIES[row.family]), 80),
                column(tool.id, "verdict", _verdict, 170, ink=lambda row: INKS.get(row.verdict, ""),
                       says=(*(f"tools.portcheck.verdict.{one}" for one in INKS if one != portcheck.FAILED), _failed)),
                column(tool.id, "holder", lambda row: ", ".join(filter(None, (_holder(*one) for one in row.owners))), 240),
                column(tool.id, "listens", self._listens, 180)),
            row_key=lambda row: row.key, sort=portcheck.DEFAULT_SORT[0], descending=portcheck.DEFAULT_SORT[1],
            fills="holder", empty_title="win.tool.empty", empty_text="tools.portcheck.empty"),)

    def _listens(self, row):
        """Where the holder waits: everywhere, at one adapter, on this computer only."""
        return ", ".join(T(PLACES[kind]) if kind in PLACES else value
                         for kind, value in portcheck.listens_on(row, self.result.names or {}))

    # -- the work ------------------------------------------------------------------------------------------- #
    def begin(self):
        matcher, protocols = self.read("ports", portcheck.parse), self.ticked(*PROTOCOLS)
        ticked = self.ticked(*(f"ipv{family}" for family in FAMILIES))
        if self.wrong:
            return
        families = tuple(family for family in FAMILIES if f"ipv{family}" in ticked)
        # asking Windows whether it logs them takes up to a tenth of a second
        self.plan(lambda _progress: Wanted(matcher, protocols, families,
                                           portcheck.audit_question(matcher, protocols, families)))

    def planned(self, found):
        self.left = found.logged is not None and not self._may_log(*found.logged)
        if not self.left:
            self.start(lambda progress: portcheck.with_adapter_names(
                portcheck.check(found.matcher, found.protocols, found.families, progress=progress)))

    def _may_log(self, ports, surely):
        title, text = (("tools.portcheck.audit_title", "tools.portcheck.audit_body") if surely else
                       ("tools.portcheck.audit_title_unknown", "tools.portcheck.audit_body_unknown"))
        return self.program.desk.sure(T(title), T(text, count=ports), T("tools.portcheck.check"), False)

    def doing(self, progress):
        if progress.at is None:
            return super().doing(progress)
        proto, family, port = progress.at
        return T("tools.portcheck.progress", proto=T(PROTOCOLS[proto]), family=T(FAMILIES[family]), port=port,
                 percent=progress.percent())

    def was_stopped(self, result):
        return result.stopped

    # -- what it says --------------------------------------------------------------------------------------------- #
    def rows(self, table_id):
        if self.result is None:
            return ()
        rows = portcheck.sort(self.result.rows, *self.order_of(table_id))
        return [row for row in rows if row.verdict != portcheck.FREE] if self.asked["hide_free"] else rows

    def why_empty(self, table_id):
        found = self.result
        if found is None or self.working:
            return super().why_empty(table_id)
        ended = "empty_stopped" if found.stopped else "empty_unavailable"
        return T("win.tool.nothing"), T(f"tools.portcheck.{'empty_all_free' if found.rows else ended}")

    def outcome(self):
        """One port gets a plain answer. Of many a person wants the number."""
        if not self.done or not self.result.rows:
            return None
        rows, asked = self.result.rows, self.result.asked.strip()
        taken, unknown = portcheck.not_free(rows), portcheck.unknown(rows)
        if asked.isdigit() and (taken or not unknown):
            return ("bad", self._who(asked, rows)) if taken else ("good", T("win.portcheck.free", port=asked))
        said = {"taken": taken, "total": portcheck.checked(rows)}
        if unknown:
            return "warn", T("tools.portcheck.count_unknown", unknown=unknown, **said)
        return "info" if taken else "good", T("tools.portcheck.count", **said)

    @staticmethod
    def _who(port, rows):
        """Of one port: for which protocols it is not free, and who uses it."""
        taken = [row for row in rows if row.verdict not in (portcheck.FREE, portcheck.UNREAD)]
        what = ", ".join(dict.fromkeys(row.proto for row in taken))
        name = next((name for row in taken for _pid, name in row.owners if name), "")
        return (T("win.portcheck.held", port=port, what=what, name=name) if name else
                T("win.portcheck.taken", port=port, what=what))

    def about(self, result):
        return [T("tools.portcheck.note_checked", ports=result.asked,
                  what=", ".join([*result.protocols, _versions(result.families)]))]

    def says(self):
        found, said = self.result, []
        if not self.done:
            return said
        if found.stopped:
            said.append(self._stopped(found))
        if found.skipped_zero:
            said.append(T("tools.portcheck.note_zero"))
        if found.unavailable:
            said.append(T("tools.portcheck.note_unavailable", families=_versions(found.unavailable)))
        if found.unread:
            tables = ", ".join(T("tools.portcheck.table_name", proto=T(PROTOCOLS[proto]), family=T(FAMILIES[family]))
                               for proto, family in found.unread)
            said.append(T("tools.portcheck.note_unread", tables=tables,
                          verdict=T(f"tools.portcheck.verdict.{portcheck.UNREAD}")))
        return said

    @staticmethod
    def _stopped(found):
        if found.stopped_at is None:
            return T("tools.portcheck.note_stopped_none")
        proto, family, port = found.stopped_at
        return T("tools.portcheck.note_stopped", made=found.made, planned=found.planned, proto=T(PROTOCOLS[proto]),
                 family=T(FAMILIES[family]), port=port)

    def actions(self, _table_id, row):
        return program_lines(self.program, next((name for _pid, name in row.owners if name), ""))

    def save(self):
        csv_export.export_ports(self.program.app, self.rows(TABLE), self.result.checked_at)
