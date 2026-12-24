"""Run tests: what is in this network, where the connection breaks, which server is best and
how the line behaves under load - the Tools tab's Devices, Where is the problem?, Compare
servers and Lag under load, asked by an assistant.

The same code as in the window (``nettools.devices``, ``trouble``, ``compare``, ``loadlag``)
sends the same packets to the same places, so all of it needs "run tests" (``gate.ACT``).

What an assistant does NOT get, because its answers go to an AI service: hardware (MAC)
addresses, which a map service can turn into a place, this network's public addresses
(those of its devices too, where it has such) and those of the provider's equipment, and the
names the person gave to their devices. A scan
made here changes nothing the window remembers either: a device an assistant saw first is
still new to the person.
"""
import time
from typing import Any, Dict, Optional

from .. import capabilities, makers
from ..nettools import Refused, adapters, compare, devices, loadlag, reach, trouble
from . import gate, jobs
from .network import ADDRESS_LIMIT, HIDDEN, act_tool, is_global
from .tools import Call, english, failed, problem_text

DEFAULT_ROUNDS = 10             # of the problem finder: five seconds
# Read again later, when that test may be over: so it says when, not "now".
SESSION_NOTE = ("A test of yours was running when this check started: it changes these numbers "
                "for whatever its target catches.")


def _notes(call: Call) -> list:
    live = call.sessions.live() if call.sessions is not None else None
    return [SESSION_NOTE] if live is not None else []


class _Work:
    """One check as a job: its progress, whose Stop is the job's, and its answer."""

    def __init__(self, progress_class, notes=()):
        self._class, self._notes = progress_class, list(notes)
        self.going: Any = None          # the check's progress, once it runs
        self.answer: Any = None
        self.problem = ""

    def check(self, progress) -> Any:
        raise NotImplementedError

    def words(self, answer) -> Dict[str, Any]:
        raise NotImplementedError

    def so_far(self, _going) -> Dict[str, Any]:
        return {}

    def run(self, job: jobs.Job) -> bool:
        self.going = jobs.stops_with(job, self._class)
        try:
            self.answer = self.check(self.going)
        except (Refused, adapters.Unreadable) as exc:
            self.problem = problem_text(exc)
        except OSError as exc:          # no neighbour table, no socket
            self.problem = f"{type(exc).__name__}: {exc}"
        return bool(self.problem) or not job.stopped

    def result(self, _since: int, _limit: int) -> Dict[str, Any]:
        """The whole answer each time: it is not a list that grows, read from where one was."""
        if self.problem:
            return {"problem": self.problem}
        out: Dict[str, Any] = {}
        if self.answer is not None:
            out = self.words(self.answer)
        elif self.going is not None:
            out = self.so_far(self.going)
        return {**out, **({"notes": self._notes} if self._notes else {})}


# -- the devices of a network ------------------------------------------------------------ #

def shown_network(network: str) -> str:
    """A network as an assistant is given it: a public one (a server, a company with
    addresses of its own) says whose it is, like a public address does."""
    return HIDDEN if is_global(network.split("/", 1)[0]) else network


class _Devices(_Work):
    def __init__(self, wanted: str, notes=(), networks=devices.networks, scan=devices.scan):
        super().__init__(devices.Progress, notes)
        self.wanted, self._networks, self._scan = wanted, networks, scan
        self.listed: tuple = ()

    def check(self, progress):
        self.listed = self._networks()
        chosen = next((n for n in self.listed if self.wanted in ("", n.network)), None)
        if chosen is None:
            names = ", ".join(shown_network(n.network) for n in self.listed)
            self.problem = (f"This computer is not in {self.wanted}. Its networks: {names}."
                            if names else english("tools.devices.no_network"))
            return None
        return self._scan(chosen, progress)

    def progress(self) -> tuple:
        going = self.going
        return ((going.made, going.planned or None, "addresses decided") if going is not None
                else (0, None, "reading the networks"))

    def so_far(self, going):
        return {"so_far": {"addresses_decided": going.made, "of": going.planned,
                           "devices": going.found}}

    def words(self, answer):
        out: Dict[str, Any] = {
            "network": shown_network(answer.network.network), "adapter": answer.network.adapter,
            "devices": [self._row(d, answer.pinged) for d in answer.rows],
            "what_it_means": [english(key, **{name: shown_network(value) if isinstance(value, str)
                                              else value for name, value in args.items()})
                              for key, args in devices.conclusions(answer)],
            "addresses_asked": answer.asked, "took_s": round(answer.elapsed_s, 1)}
        others = [shown_network(n.network) for n in self.listed if n.network != answer.network.network]
        if others:
            out["other_networks_of_this_computer"] = others
        return out

    @staticmethod
    def _row(device, pinged) -> Dict[str, Any]:
        row: Dict[str, Any] = {"address": device.address}
        if is_global(device.address):
            row["address"] = HIDDEN
        if device.role:
            row["is"] = devices.ROLES[device.role]
        if device.role == devices.THIS:
            return row
        if device.host and row["address"] != HIDDEN:    # its name in the DNS spells it out
            row["name"] = device.host
        if device.maker:
            row["network_card_made_by"] = device.maker
        elif makers.is_random(device.mac):
            row["random_hardware_address"] = True
        if pinged:
            row["ping_ms"] = device.rtt_ms if device.rtt_ms is not None else "no answer"
        if device.more:
            row["answers_for_more_addresses"] = device.more
        return row


def _network_devices(arguments: Dict[str, Any], call: Call) -> dict:
    lacking = capabilities.why_not("devices")
    if lacking:
        return failed(english(lacking))
    work = _Devices(arguments.get("network", "").strip(), _notes(call))
    return jobs.run(call, "network_devices", gate.ACT, work, work.progress)


# -- where the problem is ------------------------------------------------------------------ #

STEP_NAMES = {trouble.COMPUTER: "this computer", trouble.ROUTER: "router",
              trouble.PROVIDER: "the internet provider's network", trouble.INTERNET: "internet",
              trouble.NAMES: "DNS server", trouble.SITE: "the typed server"}
_KNOWN = {address for addresses in trouble.OUTSIDE.values() for address in addresses}


def shown_address(step) -> str:
    """The step's address, or ``HIDDEN`` where it tells whose network this is."""
    if step.name in (trouble.INTERNET, trouble.SITE) or step.address in _KNOWN:
        return step.address
    return HIDDEN if is_global(step.address) else step.address


def _clock(when: float) -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(when))


class _Trouble(_Work):
    def __init__(self, site: Optional[reach.Place], rounds: int, notes=(), system=None):
        super().__init__(trouble.Progress, notes)
        self.site, self.rounds, self._system = site, rounds, system

    def check(self, progress):
        return trouble.Check(self.site, progress, self._system).run(self.rounds)

    def progress(self) -> tuple:
        look = self.going.look if self.going is not None else None
        return (look.rounds if look else 0, self.rounds or None, "rounds made")

    def so_far(self, going):
        return self.words(going.look) if going.look is not None else {}

    def words(self, answer):
        count, down, longest = trouble.total(answer)
        out: Dict[str, Any] = {
            "verdict": english(f"tools.trouble.verdict.{answer.verdict}"),
            "worth_knowing": [english(key) for key in trouble.hints(answer)],
            "path": [self._step(step) for step in answer.steps],
            "rounds": answer.rounds, "from": _clock(answer.started), "to": _clock(answer.at),
            "outages": {"count": count}}
        if count:
            out["outages"].update(
                seconds_in_total=round(down), longest_s=round(longest),
                latest=[{"from": _clock(o.started),
                         "to": _clock(o.ended) if o.ended else "still going on",
                         "what": trouble.VERDICTS[o.verdict]} for o in answer.outages[:-21:-1]])
        return out

    @staticmethod
    def _step(step) -> Dict[str, Any]:
        row: Dict[str, Any] = {"place": STEP_NAMES[step.name], "state": step.state}
        if step.address:
            row["address"] = shown_address(step)
        if step.ms is not None:
            row["ms"] = step.ms
        if step.stats is not None:
            row.update(lost_percent=round(step.stats.lost_pct(), 1), jitter_ms=step.stats.jitter())
        return row


def _find_problem(arguments: Dict[str, Any], call: Call) -> dict:
    lacking = capabilities.why_not("ping")
    if lacking:
        return failed(english(lacking))
    try:
        site = reach.parse(arguments["server"]) if arguments.get("server", "").strip() else None
    except Refused as exc:
        return failed(problem_text(exc))
    work = _Trouble(site, arguments.get("rounds", DEFAULT_ROUNDS), _notes(call))
    return jobs.run(call, "find_problem", gate.ACT, work, work.progress)


# -- several servers together ---------------------------------------------------------------- #

class _Compare(_Work):
    def __init__(self, places: tuple, rounds: int, notes=(), run=compare.compare):
        super().__init__(compare.Progress, notes)
        self.places, self.rounds, self._run = places, rounds, run

    def check(self, progress):
        return self._run(self.places, self.rounds, progress)

    def progress(self) -> tuple:
        return (self.going.made if self.going is not None else 0, self.rounds, "rounds made")

    def so_far(self, going):
        return {"so_far": {"rounds": going.made, "of": self.rounds,
                           "servers": [self._row(row) for row in going.rows]}}

    def words(self, answer):
        key, args = compare.conclusion(answer)
        return {"servers": [self._row(row) for row in answer.rows], "rounds": answer.rounds,
                "what_it_means": english(key, **args), "took_s": round(answer.elapsed_s, 1)}

    @staticmethod
    def _row(row) -> Dict[str, Any]:
        out: Dict[str, Any] = {"server": row.place.typed}
        if row.problem:
            key, args = row.problem
            return {**out, "problem": english(key, **args)}
        if row.place.target.name:
            out["address"] = row.place.address
        if row.score is None:
            return {**out, "result": "no answer"}
        low, average, high = row.stats.round_trips()
        return {**out, "score": row.score, "average_ms": average, "lowest_ms": low,
                "highest_ms": high, "jitter_ms": row.stats.jitter() or 0,
                "lost_percent": round(row.stats.lost_pct(), 1),
                "measured_by": "ping" if row.how == reach.PING else f"TCP port {row.port}"}


def _compare_servers(arguments: Dict[str, Any], call: Call) -> dict:
    lacking = capabilities.why_not("ping")
    if lacking:
        return failed(english(lacking))
    try:
        places = compare.parse(" ".join(arguments["servers"]))
    except Refused as exc:
        return failed(problem_text(exc))
    work = _Compare(places, arguments.get("rounds", compare.DEFAULT_ROUNDS), _notes(call))
    return jobs.run(call, "compare_servers", gate.ACT, work, work.progress)


# -- lag under load ---------------------------------------------------------------------------- #

DO_NOW = {loadlag.QUIET: "measuring the quiet line: nothing should download yet",
          loadlag.WAITING: "waiting for a large download: ask the person to start one on this "
                           "computer NOW (a game, a big file, a speed test) and let it run",
          loadlag.LOADED: "measuring while the line is busy: the download has to go on"}


class _LoadLag(_Work):
    def __init__(self, notes=(), measure=loadlag.measure):
        super().__init__(loadlag.Progress, notes)
        self._measure = measure

    def check(self, progress):
        return self._measure(progress)

    def progress(self) -> tuple:
        going = self.going
        return ((round(going.share * 100), 100, DO_NOW[going.phase]) if going is not None
                else (0, 100, "starting"))

    def so_far(self, going):
        return {"now": DO_NOW[going.phase], "download_mbit_s": loadlag.mbps(going.speed.down),
                "upload_mbit_s": loadlag.mbps(going.speed.up)}

    def words(self, answer):
        out: Dict[str, Any] = {
            "verdict": loadlag.VERDICTS[loadlag.verdict(answer)], "pinged": answer.address,
            "quiet": self._part(answer.quiet, answer.quiet_speed),
            "under_load": self._part(answer.loaded, answer.loaded_speed)}
        if answer.extra_ms is not None:
            out["extra_ms_under_load"] = answer.extra_ms
        if loadlag.verdict(answer) in loadlag.LAGS:
            out["what_helps"] = english("tools.loadlag.advice")
        if loadlag.was_busy_before(answer):
            out["busy_before"] = ("the line was busy in the quiet part already, so the result can "
                                  "look better than it is: measure again")
        return out

    @staticmethod
    def _part(stats, speed) -> Dict[str, Any]:
        if not stats.sent:
            return {"measured": False}
        return {"pings": stats.sent, "median_ms": stats.percentile(0.5), "p95_ms": stats.p95(),
                "lost_percent": round(stats.lost_pct(), 1),
                "download_mbit_s": loadlag.mbps(speed.down), "upload_mbit_s": loadlag.mbps(speed.up)}


def _lag_under_load(arguments: Dict[str, Any], call: Call) -> dict:
    lacking = capabilities.why_not("ping")
    if lacking:
        return failed(english(lacking))
    work = _LoadLag(_notes(call))
    return jobs.run(call, "lag_under_load", gate.ACT, work, work.progress)


# -- the catalogue entries ----------------------------------------------------------------------- #

_SERVER = {"type": "string", "minLength": 1, "maxLength": ADDRESS_LIMIT}
_ROOT = ("Some Linux systems (Ubuntu 24.04) let only root send the pings it needs: the answer "
         "says how to allow it.")

TOOLS = (
    act_tool(
        "network_devices", "What else is in this network",
        "Lists the devices of ONE of this computer's own networks: asks every address "
        "whether a device is there (also those that do not answer ping), then gives each "
        "one's address, name if the network knows it, the maker of its network card and its "
        "ping. Without 'network': the one the internet goes through; the answer names the "
        "others. About 10 seconds for a home network; at most 1022 addresses, a bigger "
        "network is scanned around this computer. Hardware (MAC) addresses, public "
        "addresses and the names the person gave to devices are not given to you. Scan only networks the person may "
        "test: security software at a company sees it.",
        {"type": "object",
         "properties": {"network": {"type": "string", "maxLength": 50}},
         "additionalProperties": False},
        _network_devices),
    act_tool(
        "find_problem", "Where a connection problem is",
        "Tells whether the trouble is this computer, the router, the internet provider, the "
        "DNS server, the internet or ONE server: asks each of them in turn, every round, and "
        "says in a sentence where it breaks. 'server' (address, host name or host:port) adds "
        "the one that does not work. 10 rounds by default, about 5 seconds; rounds 0 runs "
        "until stop_job and lists every outage with its times, to catch a connection that "
        "drops now and then (job_status). It asks the router, 1.1.1.1 and 8.8.8.8, and "
        "looks up one.one.one.one or dns.google. Public addresses of this network and of "
        "the provider are not given to you. " + _ROOT,
        {"type": "object",
         "properties": {"server": {"type": "string", "maxLength": ADDRESS_LIMIT},
                        "rounds": {"type": "integer", "minimum": 0, "maximum": 100000}},
         "additionalProperties": False},
        _find_problem, idempotent=False),
    act_tool(
        "compare_servers", "Which of these servers is best from here",
        "Measures up to 20 servers (address, host name or host:port) side by side in the "
        "same seconds and puts the best first: average answer time, jitter, lost answers and "
        "a score (average ms + jitter ms + 10 for every percent lost; lower is better). A "
        "server that answers no ping is measured by TCP connections to port 443 or 80, or to "
        "the port typed. 20 rounds by default, two a second. For game servers, regions, DNS "
        "servers or mirrors. " + _ROOT,
        {"type": "object",
         "properties": {"servers": {"type": "array", "minItems": 1, "maxItems": compare.MOST,
                                    "items": _SERVER},
                        "rounds": {"type": "integer", "enum": list(compare.ROUNDS)}},
         "required": ["servers"], "additionalProperties": False},
        _compare_servers),
    act_tool(
        "lag_under_load", "Whether the line lags while it is busy",
        "Measures the answer time of 1.1.1.1 or 8.8.8.8 on a quiet line and again while a "
        "large download runs, and says how much longer answers take then (bufferbloat: games "
        "and calls stutter while somebody downloads). It downloads nothing itself: after the "
        "quiet part it waits up to 3 minutes for a download on this computer, so tell the "
        "person beforehand that they will have to start one, and to stop it afterwards. It "
        "runs on as a job: job_status says what it waits for now. " + _ROOT,
        {"type": "object", "properties": {}, "additionalProperties": False},
        _lag_under_load),
)
