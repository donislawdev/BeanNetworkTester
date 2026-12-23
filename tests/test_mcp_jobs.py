"""``--mcp``'s background checks (beantester/mcp/jobs.py): a call answers in time,
the check goes on, and every way it must end ends it.

The work is a stand-in that counts until it is told to stop, so what is tested is
the job's life - not a ping or a scan, which ``test_mcp_network.py`` covers.
"""
import threading
import time

import pytest

from beantester.mcp import catalogue, gate, jobs, sessions, tools
from fakes import check, wait_until

EVERYTHING = gate.Levels(True, True, "", "en")


class Counting:
    """Counts every 10 ms until ``steps`` are done (None: until stopped)."""

    def __init__(self, steps=None, raises=None):
        self.steps = steps
        self.raises = raises
        self.count = 0
        self._lock = threading.Lock()

    def run(self, job):
        if self.raises is not None:
            raise self.raises
        while self.steps is None or self.count < self.steps:
            if job.pause(0.01):
                return False
            with self._lock:
                self.count += 1
        return True

    def result(self, since, limit):
        with self._lock:
            return {"count": self.count, "since": since, "limit": limit}


def _registry(levels=lambda: EVERYTHING):
    return sessions.Registry(read_levels=levels, watch_every=0.05)


def _call(registry, cancelled=None, progress=tools.no_progress, levels=EVERYTHING):
    return tools.Call(levels, cancelled or threading.Event(), "t", progress, registry)


def _start(registry, tool="ping", level=gate.ACT, work=None, within=0.2, **call):
    work = work or Counting()
    out = jobs.run(_call(registry, **call), tool, level, work, lambda: (work.count, None, ""),
                   within=within)
    return out, work


def _tool(name, arguments, registry):
    return catalogue.BY_NAME[name].handler(arguments, _call(registry))


def test_a_quick_check_answers_whole_in_the_call():
    registry = _registry()
    try:
        out, work = _start(registry, work=Counting(steps=3), within=5)
        body = out["structuredContent"]
        check("it is done", body["state"] == jobs.DONE, f"({body})")
        check("with the whole result", body["count"] == 3, f"({body})")
        check("and no hint to follow it", "next" not in body)
    finally:
        registry.close()


@pytest.mark.clock
def test_a_long_check_answers_in_time_and_goes_on():
    registry = _registry()
    ticks = []
    try:
        started = time.monotonic()
        out, work = _start(registry, within=1.2,
                           progress=lambda done, total=None, message="": ticks.append(done))
        took = time.monotonic() - started
        body = out["structuredContent"]
        check("the call answers by the time it was given", took < 3, f"({took:.1f} s)")
        check("it is still running", body["state"] == jobs.RUNNING, f"({body})")
        check("and says how to follow it", "job_status" in body["next"], f"({body})")
        check("the client heard progress meanwhile", ticks, "(no progress)")
        seen = work.count
        check("it goes on after the answer", wait_until(lambda: work.count > seen + 5))
        later = _tool("job_status", {"job": body["job"]}, registry)["structuredContent"]
        check("job_status reads it", later["state"] == jobs.RUNNING
              and later["count"] > seen, f"({later})")
        stopped = _tool("stop_job", {"job": body["job"]}, registry)["structuredContent"]
        check("stop_job ends it", stopped["state"] == jobs.STOPPED, f"({stopped})")
        check("and says who", stopped["why_stopped"] == "the assistant stopped it")
        count = work.count
        time.sleep(0.1)                 # "never again" has no event to wait for
        check("a stopped check does nothing more", work.count == count)
    finally:
        registry.close()


def test_one_running_check_per_tool():
    registry = _registry()
    try:
        first, _ = _start(registry)
        again, work = _start(registry)
        check("a second of the same tool is refused", again.get("isError"), f"({again})")
        text = again["content"][0]["text"]
        check("naming the running one and the way out",
              first["structuredContent"]["job"] in text and "stop_job" in text, f"({text})")
        check("and nothing ran for it", work.count == 0)
        other, _ = _start(registry, tool="port_scan")
        check("another tool may run beside it", not other.get("isError"), f"({other})")
    finally:
        registry.close()


def test_cancelling_the_call_stops_the_check():
    registry = _registry()
    cancelled = threading.Event()
    threading.Timer(0.2, cancelled.set).start()
    try:
        out, work = _start(registry, within=5, cancelled=cancelled)
        check("the call ends as cancelled", out.get("isError")
              and out["content"][0]["text"] == "cancelled", f"({out})")
        job = registry.jobs.all()[-1]
        check("the check ends with it", wait_until(lambda: not job.alive))
        check("said why", job.why_stopped == "the assistant cancelled the call",
              f"({job.why_stopped})")
    finally:
        registry.close()


def test_closing_the_connection_stops_every_check_and_starts_no_more():
    registry = _registry()
    _start(registry)
    _start(registry, tool="tcp_health", level=gate.READ)
    registry.close()
    for job in registry.jobs.all():
        check(f"{job.tool} ends", wait_until(lambda job=job: not job.alive))
        check(f"{job.tool} says why", job.why_stopped == "the assistant closed the connection",
              f"({job.why_stopped})")
    out, work = _start(registry, tool="nat_check")
    check("no check starts after", out.get("isError")
          and "closing" in out["content"][0]["text"], f"({out})")


def test_turning_a_switch_off_stops_the_checks_it_allowed():
    levels = {"now": EVERYTHING}
    registry = _registry(levels=lambda: levels["now"])
    try:
        _start(registry)                                        # ping: run_tests
        _start(registry, tool="tcp_health", level=gate.READ)    # reads only
        sending, reading = registry.jobs.all()
        time.sleep(0.3)                     # six reads of the switches
        check("canary: with both on, both run on", sending.alive and reading.alive)
        levels["now"] = gate.Levels(True, False, "", "en")
        check("run_tests off stops the check that sends",
              wait_until(lambda: not sending.alive))
        check("and says so", "turned off running tests" in sending.why_stopped,
              f"({sending.why_stopped})")
        time.sleep(0.3)
        check("a check that only reads goes on", reading.alive)
        levels["now"] = gate.Levels(False, False, "", "en")
        check("reading off stops it too", wait_until(lambda: not reading.alive))
        check("and says so", "turned off AI assistants" in reading.why_stopped,
              f"({reading.why_stopped})")
    finally:
        registry.close()


def test_switches_that_cannot_be_read_stop_the_checks_after_a_while():
    # The full grace (5 s), passed by moving the registry's clock ahead: shrunk to
    # 0.6 s of real time, a runner that stalled between two reads made "a while"
    # pass before the first check looked. The clock still runs, as the jobs' own
    # waits need it to.
    ahead = {"s": 0.0}
    levels, reads = {"now": EVERYTHING}, {"n": 0}

    def read():
        reads["n"] += 1
        return levels["now"]
    registry = sessions.Registry(read_levels=read, watch_every=0.05,
                                 clock=lambda: time.monotonic() + ahead["s"])
    try:
        _start(registry, tool="tcp_health", level=gate.READ)
        job = registry.jobs.all()[0]
        levels["now"] = gate.Levels(False, False, "locked by another program", "")
        seen = reads["n"]
        check("the watcher reads it a few times", wait_until(lambda: reads["n"] >= seen + 3))
        check("bad reads within the grace do not stop a check", job.alive)
        ahead["s"] += sessions.UNREADABLE_STOP_S
        check("a file unreadable for a while does", wait_until(lambda: not job.alive))
        check("naming the problem", "locked by another program" in job.why_stopped,
              f"({job.why_stopped})")
    finally:
        registry.close()


def test_the_watcher_starts_for_a_check_alone():
    """No session at all: the check itself must start the switch watcher, or a
    switch turned off would leave it running."""
    levels = {"now": EVERYTHING}
    registry = _registry(levels=lambda: levels["now"])
    try:
        _start(registry)
        job = registry.jobs.all()[0]
        levels["now"] = gate.Levels(False, False, "", "en")
        check("the switch turned off stops it", wait_until(lambda: not job.alive))
    finally:
        registry.close()


def test_the_newest_ended_checks_are_kept():
    registry = _registry()
    try:
        for _ in range(jobs.KEPT_ENDED + 2):
            out, _work = _start(registry, work=Counting(steps=1), within=5)
            check("each ends in the call", out["structuredContent"]["state"] == jobs.DONE)
        listed = _tool("job_status", {}, registry)["structuredContent"]["jobs"]
        ids = [row["job"] for row in listed]
        check("the oldest is forgotten, the rest kept",
              ids == [f"j{n}" for n in range(2, jobs.KEPT_ENDED + 3)], f"({ids})")
        gone = _tool("job_status", {"job": "j1"}, registry)
        check("a forgotten one is an error that lists the jobs there are",
              gone.get("isError") and "j2" in gone["content"][0]["text"], f"({gone})")
    finally:
        registry.close()


def test_a_check_that_breaks_is_failed_with_its_error(monkeypatch):
    noted = []
    monkeypatch.setattr(jobs.crashlog, "note", lambda exc, where, message="":
                        noted.append(where))
    registry = _registry()
    try:
        out, _work = _start(registry, work=Counting(raises=ValueError("bad row")), within=5)
        body = out["structuredContent"]
        check("it is failed", body["state"] == jobs.FAILED, f"({body})")
        check("saying what broke", "ValueError: bad row" in body["error"], f"({body})")
        check("noted in the crash log", noted == ["mcp.job.ping"], f"({noted})")
        again, _ = _start(registry, work=Counting(steps=1), within=5)
        check("the tool can run again", not again.get("isError"), f"({again})")
    finally:
        registry.close()


@pytest.mark.parametrize("name", ["job_status", "stop_job"])
def test_reading_or_stopping_a_check_needs_only_the_first_switch(name):
    """Stopping must work with run_tests off - the person turns it off to stop things."""
    check(f"{name} is Level 1", catalogue.BY_NAME[name].level == gate.READ)
