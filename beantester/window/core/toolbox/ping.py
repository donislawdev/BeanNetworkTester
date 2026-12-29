"""Ping: does the latency and the loss of the session really reach the traffic?

It goes on whatever page is open, until Stop: "start it, change the latency, come back and look" is what it
is for. One request is out at a time, so an answer always belongs to the row it is shown on.
"""
import time
from collections import deque
from typing import NamedTuple

from .... import crashlog
from ....i18n import T
from ....nettools import Refused, ping
from ..specs import Ask, Chart, Column, Series, Table
from .base import AREA, Stream, ToolState, clock, why
from .details import say

# What the engine's own log says of the ping just answered -> what to say about the session.
SESSION = {None: "tools.ping.session.not_captured", True: "tools.ping.session.impaired",
           False: "tools.ping.session.outside"}
INKS = {ping.REPLY: "", ping.CHANGED: "warn", ping.LOST: "bad", ping.FAILED: "bad"}
TABLE = "ping"
CHART = Chart("ping", (Series("rtt", "tools.ping.legend_rtt", "chart_down"),), "ms", dots=True)


def pace(seconds):
    """"200 ms" under a second, "2 s" from one."""
    if seconds < 1:
        return T("tools.ping.ms", n=round(seconds * 1000))
    return T("tools.ping.seconds", n=f"{seconds:g}")


def _paces(values):
    return lambda: [(value, pace(value)) for value in values]


def _counts():
    return [(count, T("tools.ping.count_n", n=count) if count else T("tools.ping.count_endless"))
            for count in ping.COUNTS]


def _numbers(head, stats, short=False):
    """``head``, the longest run of losses (one lost ping is no run), the times, and what came back changed.
    ``short`` leaves the lowest and the highest time to the copied results."""
    words = [head]
    if stats.longest_loss >= 2:
        words.append(T("tools.ping.summary_streak", n=stats.longest_loss))
    trips = stats.round_trips()
    if trips:
        low, avg, high = (ping.rtt_number(value) for value in trips)
        jitter = stats.jitter()
        said = {"avg": avg, "jitter": "-" if jitter is None else ping.rtt_number(jitter),
                "p95": ping.rtt_number(stats.p95())}
        words.append(T("tools.ping.part.rtt", **said) if short
                     else T("tools.ping.summary_rtt", low=low, high=high, **said))
    if stats.changed:
        words.append(T("tools.ping.summary_changed", n=stats.changed))
    return " ".join(words)


def _against(now, before):
    """How the time since the session changed differs from the time before. "" = nothing to compare yet."""
    if not now.stats.sent or not before.stats.sent:
        return ""
    said = {"what": T(f"tools.ping.part.{before.kind}"),
            "d_loss": f"{now.stats.lost_pct() - before.stats.lost_pct():+.1f}"}
    averages = now.stats.average(), before.stats.average()
    if None in averages:
        return T("tools.ping.part.against_loss", **said)
    return T("tools.ping.part.against", d_rtt=f"{round(averages[0] - averages[1]):+d}", **said)


def numbers(run):
    """The numbers of a run; of its last part once the session changed, because an average across the
    change says nothing about either side of it."""
    if len(run.parts) < 2:
        total = run.total
        return _numbers(T("tools.ping.summary", sent=total.sent, replies=total.replies, lost=total.lost,
                          pct=f"{total.lost_pct():.1f}"), total)
    now, before = run.parts[-1], run.parts[-2]
    head = T("tools.ping.part.now", time=clock(now.started), what=T(f"tools.ping.part.{now.kind}"),
             sent=now.stats.sent, lost=now.stats.lost, pct=f"{now.stats.lost_pct():.1f}")
    return f"{_numbers(head, now.stats, short=True)} {_against(now, before)}".rstrip()


class Answered(NamedTuple):
    """One request of a run, as the worker hands it over."""
    target: ping.Target
    echo: object
    mark: object                # of the session, when the request went
    mark_after: object          # and when the answer came
    sent_at: float              # the time of day it went
    began: float                # the same moment on ``time.monotonic()``
    session: str                # what the session did to it, a key


class State(ToolState):
    GO, VIEW = "tools.ping.start", "ping"
    ASKS = (
        Ask("address", "tools.ping.address", tip="tips.tools_ping_address", hint="win.tool.address_hint"),
        Ask("every", "tools.ping.every", ping.DEFAULT_EVERY_S, _paces(ping.EVERY_S), "tips.tools_ping_every",
            width="number_width", extra=True),
        Ask("wait", "tools.ping.wait", ping.DEFAULT_WAIT_S, _paces(ping.WAIT_S), "tips.tools_ping_wait",
            width="number_width", extra=True),
        Ask("size", "tools.ping.size", str(ping.DEFAULT_SIZE), tip="tips.tools_ping_size", unit="tools.ping.bytes",
            width="number_width", extra=True),
        Ask("count", "tools.ping.count", ping.DEFAULT_COUNT, _counts, "tips.tools_ping_count",
            width="choice_width", extra=True))

    def __init__(self, program, tool):
        super().__init__(program, tool)
        self.stream = Stream("tool-ping", self.wake)
        self.run = None                     # ``ping.Run``, the last one started
        self.session = ""                   # what the session did to the last ping, a key
        self.line = deque(maxlen=ping.KEPT)     # (seconds, milliseconds or None) for the chart
        self.tables = (Table(
            TABLE, "tools.ping.tab", (
                Column("seq", "tools.ping.col.seq", lambda one: str(one.seq), 64, True, "tips.tools_ping_col_seq"),
                Column("sent", "tools.ping.col.sent", lambda one: clock(one.sent), 100, tip="tips.tools_ping_col_sent"),
                Column("rtt", "tools.ping.col.rtt", self._time, 110, True, "tips.tools_ping_col_rtt"),
                Column("ttl", "tools.ping.col.ttl", lambda one: say(one.echo.ttl), 64, True, "tips.tools_ping_col_ttl"),
                Column("result", "tools.ping.col.result", self._result, 160, tip="tips.tools_ping_col_result",
                       ink=lambda one: INKS[one.kind])),
            row_key=lambda one: (id(self.run), one.seq), sort="seq", fills="result",
            empty_title="win.tool.empty", empty_text="tools.ping.empty"),)

    # -- the run ------------------------------------------------------------------------------------- #
    @property
    def working(self):
        return self.stream.running

    def begin(self):
        target, size = self.read("address", ping.parse), self.read("size", ping.parse_size)
        if self.wrong:
            return
        run = self.run = ping.Run(target, self.asked["every"], self.asked["wait"], size=size, count=self.asked["count"])
        self.line.clear()
        self.session = ""
        self.stream.start(lambda tell, halt: self._send(run, tell, halt))

    def stop(self):
        self.stream.stop()

    def _send(self, run, tell, halt):
        """WORKER. A name is looked up once, before the first request. Nothing of the run is changed here:
        the window reads it."""
        target, sent = run.target, 0
        while not halt.is_set():
            one = self._send_one(run, target, halt)
            if one is None:                 # Stop came before it went: nothing was sent
                return
            tell(one)
            target, sent = one.target, sent + 1
            if sent == run.count:
                return
            halt.wait(max(0.0, run.next_at(one.began, time.monotonic()) - time.monotonic()))

    def _send_one(self, run, target, halt):
        """WORKER. One request and what came of it."""
        engine, before = self.program.session.engine, []

        def going(found):
            before.extend((engine.session_mark(), time.time(), time.monotonic(), self._captured(found)))
        target, echo = ping.start_and_send(target, run.wait_s, wanted=lambda: not halt.is_set(), size=run.size,
                                           going=going)
        if echo is None:
            return None
        mark, sent_at, began, captured = before
        return Answered(target, echo, mark, engine.session_mark(), sent_at, began,
                        SESSION[ping.impaired_between(captured, self._captured(target))])

    def _captured(self, target):
        """WORKER. What the session has captured and impaired of the pings to ``target`` so far."""
        with crashlog.quiet(AREA):
            return self.program.session.engine.flow_packets(("ICMP", target.address.split("%")[0]))
        return None

    def settle(self):
        if self.stream.take(self._answered, self._over):
            self.tell()

    def _answered(self, one):
        run, self.session = self.run, one.session
        run.target = one.target
        result = run.add(one.sent_at, one.echo, one.mark, one.mark_after)
        self.line.append((one.began, one.echo.rtt_ms if result.kind in (ping.REPLY, ping.CHANGED) else None))

    def _over(self, fault):
        if isinstance(fault, Refused):      # only the lookup of a name refuses: nothing was sent
            self.wrong["address"] = why(fault)
        elif fault is not None:
            self.failed(fault)

    # -- what it says ---------------------------------------------------------------------------------- #
    def _time(self, one):
        return "" if one.echo.rtt_ms is None else f"{ping.rtt_number(one.echo.rtt_ms)} ms"

    def _result(self, one):
        words = say(ping.result_words(one.echo))
        if ping.answered_by_other(one.echo, self.run.target):
            return T("tools.ping.result.from", result=words, address=one.echo.reply_from)
        return words

    KEYS = {"seq": lambda one: one.seq, "sent": lambda one: one.sent, "rtt": lambda one: one.echo.rtt_ms,
            "ttl": lambda one: one.echo.ttl, "result": lambda one: one.kind}

    def rows(self, table_id):
        return self.ordered(table_id, self.run.results, self.KEYS) if self.run else ()

    def named(self):
        """Who is pinged: a name with the address that was found for it."""
        target = self.run.target
        if target.name and target.address:
            return T("tools.ping.named", name=target.typed, address=target.address)
        return target.typed

    def outcome(self):
        run = self.run
        if run is None or not run.sent:
            return None
        said = {"target": self.named(), "sent": run.sent, "lost": run.lost}
        if not run.lost:
            return "good", T("tools.ping.verdict.all", **said)
        return ("warn", T("tools.ping.verdict.some", **said)) if run.replies else ("bad", T("tools.ping.verdict.none", **said))

    def status(self):
        run = self.run
        if run is None:
            return ""
        if run.sent:
            return numbers(run)
        if not self.working:
            return ""
        return (T("tools.ping.status_running", target=self.named(), every=pace(run.every_s), time=clock(run.started))
                if run.target.address else T("tools.ping.status_lookup", name=run.target.typed))

    def notes(self):
        known = self.session and self.working and self.program.session.running
        return [("info", T(self.session))] if known else super().notes()

    @property
    def done(self):
        return bool(self.run and self.run.sent)

    def report(self):
        return ping.report(self.run)

    def help(self):
        return ("tools.ping.help_body", *ping.platform_help(), "tools.ping.help_end")
