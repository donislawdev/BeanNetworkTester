"""Checks that can outlast one call: a ping until stopped, a scan of every port.

A person's ping runs until Stop, and a scan of every port of a computer behind a
router takes about an hour at the pace that keeps routers' tables from filling
(``nettools.portscan.FAR``). An assistant app ends a call long before that (Codex
after 60 s), so every such check runs as a JOB: the call starts it and waits up to
``ANSWER_WITHIN_S``. Done by then, the call answers with the whole result; still
running, with what it has so far and the job's id, and the job goes on in the
background - ``job_status`` reads it, ``stop_job`` ends it.

What ends a job, each enough on its own:

* ``stop_job``, or the client cancelling the call that is still waiting for it;
* the end of the connection (``Jobs.close``, run by the server's close hooks): no
  check outlives the assistant that asked for it;
* a switch turned off: the session registry's watcher, which reads the person's
  switches once a second while a session or a job lives, stops the jobs of a
  level the person no longer allows (``Jobs.stop_level``).

A job's work object does the checking on the job's own thread and keeps its result
behind its own lock, so ``job_status`` can read it at any moment:
``run(job)`` returns True when it did all it was asked and False when
``job.stopped`` ended it first, and ``result(since, limit)`` gives the result so
far as data.
"""
import collections
import threading
import time
from typing import Any, Callable, Dict, List, Optional

from .. import crashlog
from . import gate
from .tools import Call, Tool, failed, ok

ANSWER_WITHIN_S = 20.0      # a call answers by then (``sessions.START_WAIT_S``'s reason)
KEPT_ENDED = 5              # ended jobs an assistant can still read
PROGRESS_EVERY_S = 0.5
DEFAULT_ROWS = 50
ROW_LIMIT = 500

RUNNING, DONE, STOPPED, FAILED = "running", "done", "stopped", "failed"


class Job:
    """One check: its state, why it ended, its thread and its work."""

    def __init__(self, jid: str, tool: str, level: str, work: Any,
                 log: Callable[[str], None], clock: Callable[[], float] = time.monotonic):
        self.id = jid
        self.tool = tool
        self.level = level
        self.work = work
        self.state = RUNNING
        self.why_stopped = ""
        self.error = ""
        self._log = log
        self._clock = clock
        self._started = clock()
        self._ended: Optional[float] = None
        self._stop = threading.Event()
        self._done = threading.Event()

    @property
    def stopped(self) -> bool:
        """Read by the work before each thing it sends: True once anything asked it to end."""
        return self._stop.is_set()

    @property
    def alive(self) -> bool:
        return self.state == RUNNING

    def elapsed(self) -> float:
        end = self._ended if self._ended is not None else self._clock()
        return round(end - self._started, 1)

    def stop(self, reason: str) -> None:
        if not self._stop.is_set():
            self.why_stopped = reason
            self._stop.set()

    def pause(self, seconds: float) -> bool:
        """Wait ``seconds`` unless the job is stopped first; True when it was."""
        return self._stop.wait(max(0.0, seconds))

    def wait(self, seconds: float, cancelled: Optional[threading.Event] = None,
             tick: Callable[[], None] = lambda: None) -> bool:
        """Until the job ends, ``seconds`` pass or the call is cancelled; True when it
        ended. ``tick`` runs every ``PROGRESS_EVERY_S`` meanwhile (progress)."""
        deadline = self._clock() + seconds
        while True:
            left = deadline - self._clock()
            if self._done.is_set():
                return True
            if left <= 0 or (cancelled is not None and cancelled.is_set()):
                return False
            if self._done.wait(min(left, PROGRESS_EVERY_S)):
                return True
            tick()

    def _run(self) -> None:
        try:
            finished = self.work.run(self)
        except Exception as exc:
            crashlog.note(exc, f"mcp.job.{self.tool}")
            self.error = f"{type(exc).__name__}: {exc}"
            self.state = FAILED
            self._log(f"job {self.id} ({self.tool}) failed: {self.error}")
        else:
            # A stop that came as the last answer arrived changes nothing: the work
            # says whether it did all it was asked.
            self.state = DONE if finished else STOPPED
            self._log(f"job {self.id} ({self.tool}) {self.state}"
                      + (f": {self.why_stopped}" if self.state == STOPPED else ""))
        finally:
            self._ended = self._clock()
            self._done.set()

    def answer(self, since: int = 0, limit: int = DEFAULT_ROWS) -> Dict[str, Any]:
        """What the job is and has found, as the tools return it."""
        out: Dict[str, Any] = {"job": self.id, "tool": self.tool, "state": self.state,
                               "elapsed_s": self.elapsed()}
        if self.state == STOPPED:
            out["why_stopped"] = self.why_stopped
        if self.state == FAILED:
            out["error"] = ("the check failed inside Bean Network Tester ("
                            f"{self.error}); the server's log says more")
        out.update(self.work.result(since, limit))
        if self.state == RUNNING:
            out["next"] = (f"It goes on in the background: job_status with job "
                           f"'{self.id}' reads it, stop_job ends it.")
        return out


def stops_with(job: Job, progress_class: Any) -> Any:
    """A check's own progress (``portcheck.Progress`` or one made from it) whose Stop is the
    job's: the check reads ``stopped`` before each thing it sends."""

    class Followed(progress_class):
        @property
        def stopped(self) -> bool:
            return job.stopped

        @stopped.setter
        def stopped(self, value: bool) -> None:
            if value:
                job.stop("stopped")

    return Followed()


class Jobs:
    """The jobs of one assistant connection. One running job per tool: a second
    ping while one runs would only halve both."""

    def __init__(self, log: Callable[[str], None] = lambda line: None,
                 clock: Callable[[], float] = time.monotonic,
                 on_start: Callable[[], None] = lambda: None):
        self._log = log
        self._clock = clock
        self._on_start = on_start
        self._jobs: "collections.OrderedDict[str, Job]" = collections.OrderedDict()
        self._next = 0
        self._lock = threading.Lock()
        self._closed = False

    def start(self, tool: str, level: str, work: Any) -> Job:
        """Start ``work`` on a thread of its own; ``RuntimeError`` naming why not."""
        with self._lock:
            if self._closed:
                raise RuntimeError("the connection is closing")
            running = next((j for j in self._jobs.values() if j.tool == tool and j.alive),
                           None)
            if running is not None:
                raise RuntimeError(f"job {running.id} ({tool}) is still running: one "
                                   f"{tool} at a time - stop it with stop_job, or read it "
                                   "with job_status")
            self._next += 1
            job = Job(f"j{self._next}", tool, level, work, self._log, self._clock)
            self._jobs[job.id] = job
            self._forget_old()
        self._log(f"job {job.id} ({tool}) started")
        threading.Thread(target=job._run, name=f"mcp-job-{tool}", daemon=True).start()
        self._on_start()
        return job

    def get(self, jid: str) -> Job:
        with self._lock:
            if jid not in self._jobs:
                known = ", ".join(self._jobs) or "none"
                raise KeyError(f"there is no job {jid!r} (this connection's jobs: {known})")
            return self._jobs[jid]

    def all(self) -> List[Job]:
        with self._lock:
            return list(self._jobs.values())

    def running(self, level: Optional[str] = None) -> bool:
        """Whether a job runs - of ``level`` only, when one is named."""
        with self._lock:
            return any(j.alive and (level is None or j.level == level)
                       for j in self._jobs.values())

    def stop_level(self, level: Optional[str], reason: str) -> None:
        """Stop the running jobs of ``level`` (every one when None)."""
        for job in self.all():
            if job.alive and (level is None or job.level == level):
                job.stop(reason)

    def close(self) -> None:
        with self._lock:
            self._closed = True
        self.stop_level(None, "the assistant closed the connection")

    def _forget_old(self) -> None:
        ended = [jid for jid, j in self._jobs.items() if not j.alive]
        for jid in ended[:max(0, len(ended) - KEPT_ENDED)]:
            del self._jobs[jid]


def _jobs_of(call: Call) -> Jobs:
    return call.sessions.jobs


def run(call: Call, tool: str, level: str, work: Any, describe_progress: Callable[[], tuple],
        within: float = ANSWER_WITHIN_S) -> dict:
    """Start ``work`` as a job and wait for it up to ``within`` seconds: the whole
    result when it is done by then, else the result so far and how to follow it.
    ``describe_progress()`` gives ``(done, total, message)`` for the client."""
    try:
        job = _jobs_of(call).start(tool, level, work)
    except RuntimeError as exc:
        return failed(f"Not started: {exc}.")

    def tick() -> None:
        call.progress(*describe_progress())

    job.wait(within, call.cancelled, tick)
    if call.cancelled.is_set():
        job.stop("the assistant cancelled the call")
        return failed("cancelled")
    return ok(job.answer(0, ROW_LIMIT))


# -- the tools -------------------------------------------------------------------- #

def _status(arguments: Dict[str, Any], call: Call) -> dict:
    jobs = _jobs_of(call)
    jid = arguments.get("job")
    if not jid:
        return ok({"jobs": [{"job": j.id, "tool": j.tool, "state": j.state,
                             "elapsed_s": j.elapsed()} for j in jobs.all()]})
    try:
        job = jobs.get(jid)
    except KeyError as exc:
        return failed(str(exc.args[0]))
    return ok(job.answer(arguments.get("since", 0), arguments.get("limit", DEFAULT_ROWS)))


def _stop(arguments: Dict[str, Any], call: Call) -> dict:
    try:
        job = _jobs_of(call).get(arguments["job"])
    except KeyError as exc:
        return failed(str(exc.args[0]))
    if job.alive:
        job.stop("the assistant stopped it")
        job.wait(ANSWER_WITHIN_S, call.cancelled)
    return ok(job.answer(0, DEFAULT_ROWS))


_JOB = {"type": "string", "maxLength": 20}

TOOLS = (
    Tool(
        name="job_status", title="A check that runs in the background",
        description=(
            "Reads a check that runs in the background: ping, port_scan, nat_check, "
            "tcp_health, network_devices, find_problem, compare_servers and "
            "lag_under_load answer within 20 seconds, and one that takes longer goes on as "
            "a job. Gives its state (running, done, stopped, failed) and what it has "
            "found so far, in the same form as the tool's own answer. For a ping, "
            "'since' (the last row number you read) gives only newer rows. Without "
            "'job': every job of this connection."),
        input_schema={"type": "object",
                      "properties": {"job": _JOB,
                                     "since": {"type": "integer", "minimum": 0},
                                     "limit": {"type": "integer", "minimum": 1,
                                               "maximum": ROW_LIMIT}},
                      "additionalProperties": False},
        output_schema=None, level=gate.READ, handler=_status),
    Tool(
        name="stop_job", title="Stop a check",
        description=(
            "Stops a check that runs in the background (see job_status) and gives what "
            "it found. A check that has ended only gives its result."),
        input_schema={"type": "object", "properties": {"job": _JOB},
                      "required": ["job"], "additionalProperties": False},
        output_schema=None, level=gate.READ, handler=_stop, read_only=False),
)
