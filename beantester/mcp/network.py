"""Run tests: the Tools tab's network checks, asked by an assistant.

Ping, Port scan and NAT and STUN are the three tools of the Tools tab that send
anything over the network, and these are the same three, through the same code
(``nettools.ping``, ``nettools.portscan``, ``nettools.nat``): what they send and
where is the promise the tab is held to, and nothing here sends any other way.
So they need the second switch, "run tests" (``gate.ACT``) - a check sends
packets to a computer the person may not own - and each one goes to the ONE
address or server the call names. Any address may be checked (the owner,
2026-12-07: "full functions, do not limit the AI").

They run in this process, with the rights of the assistant app that started it,
and say what that costs where it costs something (``rights.py``): Ubuntu 24.04
lets no person send a ping, and without administrator rights Windows hides a
closed UDP port from every program.

A check that takes longer than one call runs on as a job (``jobs.py``).

``clean_up_driver`` is the Diagnostics tool's cleanup, for the case a test will not
start because a crashed copy left the capture driver loaded.

What leaves the computer: the results go to the assistant app's AI service. The
NAT check's results are without this network's public address: it tells where
the person is, and nothing the assistant can do needs it - the person sees it in
the window's own NAT and STUN tool.
"""
import ipaddress
import threading
import time
from typing import Any, Dict, List, Optional

from .. import capabilities, driver, icmp
from ..nettools import Refused, diagnostics, nat, ping, portscan
from . import gate, jobs, rights
from .sessions import hide_home
from .tools import Call, Tool, english, failed, ok, problem_text

ADDRESS_LIMIT = 260         # a host name is at most 253 characters, an IPv6 one with a zone less
PORTS_LIMIT = 2000
ROW_LIMIT = 500
DEFAULT_COUNT = 4           # ping.exe's
HIDDEN = "<public address, not given to AI assistants>"
HIDDEN_OTHER = "<another public address>"


def _clock(when: float) -> str:
    return time.strftime("%H:%M:%S", time.localtime(when))


# -- ping ---------------------------------------------------------------------------- #

def _ping_words(result: ping.Result) -> str:
    """A ping's answer in the copied report's words (English)."""
    echo = result.echo
    kind = result.kind
    if kind != ping.FAILED:
        return ping.REPORT_WORDS[kind]
    if echo.said:
        return f"Linux answered {echo.said}"
    return ping.REPORT_WORDS.get(ping.STATUS_WORDS.get(echo.status, ""),
                                 f"Windows answered {echo.status}")


def _ping_row(result: ping.Result, target: ping.Target) -> Dict[str, Any]:
    echo = result.echo
    row: Dict[str, Any] = {"n": result.seq, "at": _clock(result.sent),
                           "result": _ping_words(result)}
    if echo.rtt_ms is not None:
        row["ms"] = echo.rtt_ms
    if echo.ttl is not None:
        row["ttl"] = echo.ttl
    if ping.answered_by_other(echo, target):
        row["from"] = echo.reply_from
    if not result.counted:
        row["in_no_part"] = True
    return row


def _stats(stats: ping.Stats) -> Dict[str, Any]:
    out: Dict[str, Any] = {"sent": stats.sent, "replies": stats.replies, "lost": stats.lost,
                           "lost_percent": round(stats.lost_pct(), 1)}
    if stats.lost:
        out["most_lost_in_a_row"] = stats.longest_loss
    if stats.changed:
        out["came_back_changed"] = stats.changed
    trips = stats.round_trips()
    if trips:
        low, average, high = trips
        out["round_trip_ms"] = {"lowest": low, "average": average, "highest": high,
                                "jitter": stats.jitter(), "p95": stats.p95()}
    return out


class _Ping:
    """One ping run as a job: ``ping.Run`` keeps the rows, the totals and the parts."""

    def __init__(self, target: ping.Target, every_s: float, wait_s: int, size: int,
                 count: int, mark=lambda: None, send=None):
        self.pings = ping.Run(target, every_s, wait_s, size=size, count=count)
        self.problem = ""
        self._mark = mark
        self._send = send or ping.send
        self._lock = threading.Lock()

    def run(self, job: jobs.Job) -> bool:
        try:
            target = ping.resolve(self.pings.target, wanted=lambda: not job.stopped)
        except Refused as exc:
            self.problem = problem_text(exc)
            return True
        if not target.address:          # stopped during the lookup
            return False
        with self._lock:
            self.pings.target = target
        while not job.stopped:
            mark = self._mark()
            sent_at, began = time.time(), time.monotonic()
            echo = self._send(target, self.pings.wait_s, size=self.pings.size)
            answered = self._mark()
            with self._lock:
                self.pings.add(sent_at, echo, mark, answered)
                if self.pings.done():
                    return True
            # One request out at a time, at the pace asked (``Run.next_at``).
            if job.pause(self.pings.every_s - (time.monotonic() - began)):
                break
        return False

    def progress(self) -> tuple:
        return (self.pings.sent, self.pings.count or None, "pings sent")

    def result(self, since: int, limit: int) -> Dict[str, Any]:
        with self._lock:
            run = self.pings
            target = run.target
            out: Dict[str, Any] = {"address": target.address or "(looking up the name)"}
            if target.name:
                out["name"] = target.typed
            out["asked"] = {"count": run.count or "until stopped", "every_s": run.every_s,
                            "wait_s": run.wait_s, "size": run.size}
            if self.problem:
                out["problem"] = self.problem
                return out
            out["pings"] = _stats(run.total)
            parts = run.parts
            if len(parts) > 1 or (parts and parts[0].mark is not None):
                out["parts"] = [dict({"from": _clock(p.started), "test": p.kind},
                                     **({"settings": p.settings} if p.settings else {}),
                                     **_stats(p.stats)) for p in parts]
            newer = [r for r in run.results if r.seq > since]
            out["rows"] = [_ping_row(r, target) for r in newer[:limit]]
            out["newest"] = run.sent
            if len(newer) > limit:
                out["more"] = True
            if len(run.results) < run.sent:
                out["rows_kept"] = f"the last {len(run.results)}"
        return out


def _ping(arguments: Dict[str, Any], call: Call) -> dict:
    lacking = capabilities.why_not("ping")
    if lacking:
        return failed(english(lacking))
    try:
        target = ping.parse(arguments["address"])
    except Refused as exc:
        return failed(problem_text(exc))
    registry = call.sessions
    work = _Ping(target, arguments.get("every_s", ping.DEFAULT_EVERY_S),
                 arguments.get("wait_s", ping.DEFAULT_WAIT_S),
                 arguments.get("size", icmp.SIZE), arguments.get("count", DEFAULT_COUNT),
                 mark=registry.mark)
    return jobs.run(call, "ping", gate.ACT, work, work.progress)


# -- port scan ------------------------------------------------------------------------ #

class _ScanProgress(portscan.Progress):
    """A scan's progress whose Stop is the job's."""

    def __init__(self, job: jobs.Job):
        self._job = job
        super().__init__()

    @property
    def stopped(self) -> bool:            # read by the scan before every port
        return self._job.stopped

    @stopped.setter
    def stopped(self, value: bool) -> None:
        if value:
            self._job.stop("stopped")


SHOW = ("open", "answered", "all")


def _scan_row(row: portscan.Row) -> Dict[str, Any]:
    out: Dict[str, Any] = {"ports": portscan.port_text(row), "protocol": row.proto,
                           "state": portscan.REPORT_STATES[row.state]}
    if row.service:
        out["usual_service"] = row.service
    if row.code and row.state in (portscan.DENIED, portscan.FAILED, portscan.UNREACHABLE):
        out["code"] = row.code
    if row.reply:
        out["replied_bytes"] = row.reply
    return out


def _shown(rows, show: str) -> List[portscan.Row]:
    if show == "open":
        return [r for r in rows if r.state == portscan.OPEN]
    if show == "answered":
        return [r for r in rows if r.state != portscan.SILENT]
    return list(rows)


class _Scan:
    """One port scan as a job: ``portscan.plan`` (the lookup), then ``portscan.scan``."""

    def __init__(self, target: ping.Target, matcher, protocols: tuple, show: str,
                 plan=portscan.plan, scan=portscan.scan):
        self.target, self.matcher, self.protocols, self.show = target, matcher, protocols, show
        self.problem = ""
        self.plan: Optional[portscan.Plan] = None
        self.done: Optional[portscan.Scan] = None
        self.scanning: Optional[portscan.Progress] = None
        self._plan, self._scan = plan, scan

    def run(self, job: jobs.Job) -> bool:
        try:
            self.plan = self._plan(self.target, self.matcher, self.protocols,
                                   wanted=lambda: not job.stopped)
        except Refused as exc:
            self.problem = problem_text(exc)
            return True
        if job.stopped or self.plan is None:
            return False
        self.scanning = _ScanProgress(job)
        self.done = self._scan(self.plan, self.scanning)
        return not self.done.stopped

    def progress(self) -> tuple:
        made = self.scanning
        return (made.made, made.planned or None, "port checks made") if made else (0, None,
                                                                                "looking up")

    @staticmethod
    def _plan_words(plan: portscan.Plan) -> Dict[str, Any]:
        pace = plan.pace
        out: Dict[str, Any] = {"address": plan.target.address}
        if plan.target.name:
            out["name"] = plan.target.typed
        out.update(protocols=list(plan.protocols), ports=len(plan.ports),
                   pace={"at_once": pace.at_once, "new_per_second": pace.per_second or "no limit",
                         "wait_s": pace.wait_s,
                         "network": "same network" if pace.near else "behind a router"},
                   longest_first_round_s=round(portscan.estimate_s(plan)))
        if plan.own:
            out["own_address"] = True
        return out

    def result(self, since: int, limit: int) -> Dict[str, Any]:
        if self.problem:
            return {"problem": self.problem}
        if self.plan is None:
            return {"address": self.target.address or "(looking up the name)"}
        out = self._plan_words(self.plan)
        done, progress = self.done, self.scanning
        if done is None:
            if progress is not None:
                left = progress.left_s(time.monotonic())
                out["so_far"] = {"port_checks": progress.made, "of": progress.planned,
                                 "open": [f"{proto} {port}" for proto, port in progress.found]}
                if left is not None:
                    out["so_far"]["seconds_left"] = round(left)
            return out
        shown = _shown(done.rows, self.show)
        out["port_checks"] = {"made": done.made, "of": done.planned}
        counts: Dict[str, Dict[str, int]] = {}
        for (proto, state), n in sorted(portscan.counts(done).items()):
            counts.setdefault(proto, {})[portscan.REPORT_STATES[state]] = n
        out["ports_by_state"] = counts
        out["rows"] = [_scan_row(r) for r in shown[:min(limit, ROW_LIMIT)]]
        out["rows_shown"] = self.show
        if len(shown) > min(limit, ROW_LIMIT):
            out["rows_complete"] = False
        out["what_it_means"] = [english(key, **args) for key, args in portscan.conclusions(done)]
        if done.stopped:
            out["stopped_at"] = " ".join(str(part) for part in done.stopped_at or ()) or "start"
        out["took_s"] = round(done.elapsed_s, 1)
        return out


def _port_scan(arguments: Dict[str, Any], call: Call) -> dict:
    try:
        target = portscan.parse_target(arguments["address"])
    except Refused as exc:
        return failed(problem_text(exc))
    try:
        matcher = portscan.parse_ports(str(arguments.get("ports", portscan.COMMON_TEXT)))
    except ValueError as exc:
        return failed(str(exc))
    protocols = tuple(p for p in portscan.PROTOCOLS
                      if p in arguments.get("protocols", [portscan.TCP]))
    work = _Scan(target, matcher, protocols, arguments.get("show", "answered"))
    return jobs.run(call, "port_scan", gate.ACT, work, work.progress)


# -- NAT and STUN ----------------------------------------------------------------------- #

def _is_global(text: str) -> bool:
    try:
        return ipaddress.ip_address(text).is_global
    except ValueError:
        return False


def _public(rows) -> set:
    """The public addresses a run's rows carry: the first answer's, the computer's
    own when it is one too (a computer with a public address of its own, behind a
    NAT that gives it another), and another one a server named for the mapping
    (``nat._endpoint`` writes it before the port)."""
    found = set()
    for row in rows:
        args = dict(row.args)
        if row.test == "public" and args.get("address"):
            found.add(str(args["address"]))
        if row.test == "public" and args.get("local") and _is_global(str(args["local"])):
            found.add(str(args["local"]))
        if row.test == "mapping":
            ends = (str(args.get(key, "")) for key in ("first", "second", "third"))
            found.update(end.split(" ", 1)[0] for end in ends if " " in end)
    return found


def hide_public(row: nat.Step, hidden: set) -> nat.Step:
    """``row`` with every public address in its words replaced (the module's note)."""
    args = []
    for key, value in row.args:
        text = str(value)
        if text in hidden:
            value = HIDDEN
        elif " " in text and text.split(" ", 1)[0] in hidden:
            value = f"{HIDDEN_OTHER} {text.split(' ', 1)[1]}"
        args.append((key, value))
    return row._replace(args=tuple(args))


class _Nat:
    """One NAT and STUN run as a job: ``nat.Run``, one of its jobs at a time."""

    def __init__(self, run: nat.Run):
        self.nat = run
        self.rows: List[nat.Step] = []
        self._lock = threading.Lock()

    def run(self, job: jobs.Job) -> bool:
        def wanted() -> bool:
            return not job.stopped
        while not self.nat.done():
            if job.stopped:
                self.nat.stop()
                break
            found = self.nat.step(wanted)
            with self._lock:
                self.rows.extend(found)
        if job.stopped:
            # A stop during the LAST job ends the loop as "done": stopped here too,
            # or the rows that job never gave are missing, not "not checked".
            self.nat.stop()
        return not job.stopped

    def progress(self) -> tuple:
        return (self.nat.next, len(self.nat.jobs), "checks done")

    def result(self, since: int, limit: int) -> Dict[str, Any]:
        run = self.nat
        with self._lock:
            rows = list(self.rows)
        if run.stopped:
            rows += list(run.not_checked())
        hidden = _public(rows)
        out: Dict[str, Any] = {
            "stun_server": run.stun.typed, "turn_server": run.turn.typed,
            "rows": [], "public_address": ("not given to AI assistants: the person sees it "
                                           "in the window's NAT and STUN tool"),
        }
        for row in rows:
            test, said, detail = nat.words(hide_public(row, hidden), "en")
            out["rows"].append({"check": test, "state": row.state, "result": said,
                                "detail": detail})
        out["conclusion"] = [english(key) for key in nat.conclusion(rows, run.transports)]
        return out


def _nat_check(arguments: Dict[str, Any], call: Call) -> dict:
    try:
        stun_server = nat.parse_server(arguments.get("stun_server", nat.DEFAULT_STUN), "stun")
        turn_server = nat.parse_server(arguments.get("turn_server", nat.DEFAULT_TURN), "turn")
    except Refused as exc:
        return failed(problem_text(exc))
    work = _Nat(nat.Run(stun_server, turn_server))
    return jobs.run(call, "nat_check", gate.ACT, work, work.progress)


# -- the driver cleanup ------------------------------------------------------------------ #

def _clean_up_driver(arguments: Dict[str, Any], call: Call) -> dict:
    blocker = diagnostics.cleanup_blocker()
    if blocker and not driver.is_windows():
        return ok({"cleaned_up": False, "said": [english(blocker)]})
    if blocker:
        return failed(rights.CLEANUP_NEEDS_ADMIN)
    live = call.sessions.live() if call.sessions is not None else None
    if live is not None:
        return failed(f"Not cleaned up: your test {live.id} is {live.state}, and the cleanup "
                      "would end it. Stop it with stop_session first.")
    if driver.in_use_elsewhere():
        return failed("Not cleaned up: another copy of Bean Network Tester has the capture "
                      "driver open (the window, the command line or a test helper), and a "
                      "test there may be running. Ask the person to close it first.")
    lines = [hide_home(line) for line in driver.cleanup_driver(yield_to_others=True)]
    return ok({"said": lines})


# -- the catalogue entries --------------------------------------------------------------- #

_ADDRESS = {"type": "string", "minLength": 1, "maxLength": ADDRESS_LIMIT}


def _tool(name: str, title: str, description: str, schema: dict, handler, *,
          destructive: bool = False, idempotent: bool = True,
          open_world: bool = True) -> Tool:
    # Not read-only: a check sends packets to another computer, so a client asks
    # the person before it, where it asks at all. ``open_world`` is exactly "sends
    # over the network" (tests/test_no_telemetry.py holds it to the Tools tab's
    # sending tools), so the driver cleanup, which sends nothing, says False.
    return Tool(name=name, title=title, description=description, input_schema=schema,
                output_schema=None, level=gate.ACT, handler=handler, read_only=False,
                destructive=destructive, idempotent=idempotent, open_world=open_world)


TOOLS = (
    _tool(
        "ping", "Ping an address",
        "Sends echo requests to ONE address or host name, as ping does, and gives each "
        "answer (ms, TTL, who answered), the totals (lost, round trip lowest, average, "
        "highest, jitter, 95th percentile) and - while a test of yours runs - the same "
        "numbers for each part of the run: before the test, after it started, after "
        "each update_session, after it stopped, so you see what the test changed. "
        "A ping goes through a test only when its target catches it: dst_ip set to "
        "this address does. count 0 runs until stop_job. A long run goes on as a job "
        "(job_status). Some Linux systems (Ubuntu 24.04) let only root send this ping, "
        "even where their own ping command works: the answer says how to allow it. On "
        "Windows, 0 ms means under 1 ms.",
        {"type": "object",
         "properties": {"address": _ADDRESS,
                        "count": {"type": "integer", "minimum": 0, "maximum": 100000},
                        "every_s": {"type": "number", "enum": list(ping.EVERY_S)},
                        "wait_s": {"type": "integer", "enum": list(ping.WAIT_S)},
                        "size": {"type": "integer", "minimum": 0, "maximum": ping.MAX_SIZE}},
         "required": ["address"], "additionalProperties": False},
        _ping, idempotent=False),
    _tool(
        "port_scan", "Scan the ports of a computer",
        "Asks ONE computer (address or host name) which of the listed ports answer, "
        "the way any program that connects would: TCP connects and closes at once, UDP "
        "sends one datagram per port. ports in the port language ('22, 80, 8000-8100'); "
        "without it, a list of about 70 common ports. At a computer behind a router it "
        "goes slowly on purpose (20 new ports a second, so the routers' tables do not "
        "fill up): all 65535 ports take about an hour, and run on as a job (job_status "
        "shows the open ports found so far). show: 'open', 'answered' (the default: "
        "all but no answer) or 'all'. Scan only computers the person may test. Without "
        "administrator rights on Windows a closed UDP port reads 'no answer'.",
        {"type": "object",
         "properties": {"address": _ADDRESS,
                        "ports": {"type": ["string", "integer"], "maxLength": PORTS_LIMIT},
                        "protocols": {"type": "array", "minItems": 1, "maxItems": 2,
                                      "items": {"type": "string",
                                                "enum": list(portscan.PROTOCOLS)}},
                        "show": {"type": "string", "enum": list(SHOW)}},
         "required": ["address"], "additionalProperties": False},
        _port_scan),
    _tool(
        "nat_check", "How this network's router treats a call",
        "The NAT and STUN check: asks a STUN server (stun.cloudflare.com by default) "
        "and a TURN server (turn.cloudflare.com by default) how the router maps this "
        "computer's UDP (independent or depends on the destination), whether it sends "
        "a datagram for its own public address back in (hairpin), and whether TURN "
        "answers over UDP, TCP and TLS - what decides whether a call app connects "
        "directly or through a relay. Usually 10 to 30 seconds. This network's public "
        "address is not given to you.",
        {"type": "object",
         "properties": {"stun_server": {"type": "string", "minLength": 1,
                                        "maxLength": ADDRESS_LIMIT},
                        "turn_server": {"type": "string", "minLength": 1,
                                        "maxLength": ADDRESS_LIMIT}},
         "additionalProperties": False},
        _nat_check),
    _tool(
        "clean_up_driver", "Unload a leftover capture driver",
        "Windows: unloads a capture driver (WinDivert) that a copy of Bean Network "
        "Tester left loaded, for example after a crash - when check_setup says so and "
        "a test will not start. Never while a test runs anywhere: it stands down then. "
        "Nothing is removed: the next test loads the driver again. Needs administrator "
        "rights; without them it says how the person can do it in the window.",
        {"type": "object", "properties": {}, "additionalProperties": False},
        _clean_up_driver, destructive=True, open_world=False),
)
