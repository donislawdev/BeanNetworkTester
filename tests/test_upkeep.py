"""A session's chores (``beantester/upkeep.py``) and what must not wait for them.

They ran on the watchdog until 2026-12-23, so a read of the socket table that took seconds
kept a session running past its ``--duration`` for as long, with the network still impaired
(old review R03, reproduced on Windows and Linux). Two things are pinned here: a chore may
be late without the session noticing, and moving them off the watchdog did not cost what
running on one thread gave for free - a stop that is asked for once and never lost, and a
chore that does not work on somebody else's session.
"""
import threading
import time

import pytest

from beantester.engine import WATCHDOG_TICK_S, BeanEngine
from beantester.i18n import T
from beantester.upkeep import Upkeep
from fakes import QuietDivert, check

# Every chore the engine hands over, as (what to hold, where it lives).
CHORES = {"the socket table": ("_owners", "keep_fresh"),
          "trimming the log": ("_conns_log", "trim"),
          "freeing retired flows": ("core", "drain_retired"),
          "the ICE timeline": ("_conns_log", "ice_tick"),
          "the driver's counters": ("_driver_wait", "watch_overflow")}


def _until(ready, timeout=30):
    end = time.monotonic() + timeout
    while not ready() and time.monotonic() < end:
        time.sleep(0.01)
    return ready()


class _Held:
    """Stands in for one chore: blocks its first caller until let go."""

    def __init__(self, monkeypatch, owner, name):
        self.entered, self.gate, self.callers = threading.Event(), threading.Event(), []
        real = getattr(owner, name)

        def chore(*args, **kwargs):
            self.callers.append(threading.current_thread())
            self.entered.set()
            self.gate.wait(120)
            return real(*args, **kwargs)

        monkeypatch.setattr(owner, name, chore)


@pytest.mark.parametrize("chore", CHORES)
def test_a_slow_chore_does_not_hold_up_the_deadline(chore, monkeypatch):
    owner, name = CHORES[chore]
    eng, divert = BeanEngine(), QuietDivert()
    eng.JOIN_S = 0.2                        # the chore outlives the join, as in real life
    held = _Held(monkeypatch, getattr(eng, owner), name)
    try:
        eng.start("test", divert=divert)
        # Entered first: a chore that is never called would pass everything below.
        check(f"{chore} is held", held.entered.wait(30))
        eng._deadline = time.monotonic()            # it passes now, with the chore held
        check("the session still ended at its deadline",
              _until(lambda: not eng.is_running(), 3.0), f"(running={eng.is_running()})")
        check("the reason is the deadline", _until(lambda: eng.stop_reason == "duration"), f"({eng.stop_reason})")
        check("and the network is free", _until(lambda: divert.closed))
        check("while the chore was still held", not held.gate.is_set())
    finally:
        held.gate.set()
        eng.stop()


def test_a_slow_chore_does_not_hide_a_dead_worker(monkeypatch):
    """The other thing the watchdog looks at. The capture thread ends without a word."""
    eng, divert = BeanEngine(), QuietDivert()
    eng.JOIN_S = 0.2
    held = _Held(monkeypatch, eng._owners, "keep_fresh")
    # It ends once the chore is held: sooner, the session could be over before the chore ran.
    monkeypatch.setattr(eng, "_capture_loop", lambda session: held.entered.wait(120))
    try:
        eng.start("test", divert=divert)
        check("the chore is held", held.entered.wait(30))
        check("the session was stopped", _until(lambda: not eng.is_running(), 3.0))
        check("as a fault", _until(lambda: eng.stop_reason == "fault"), f"({eng.stop_reason}, {eng.fault})")
        check("and the network is free", _until(lambda: divert.closed))
    finally:
        held.gate.set()
        eng.stop()


@pytest.mark.parametrize("ended_by", ["deadline", "dead worker"])
def test_a_stop_asked_for_while_a_chore_holds_the_lock_is_not_lost(ended_by, monkeypatch):
    """Retiring a dead socket map takes ``_stop_lock`` on the upkeep thread. A watchdog that
    found it taken used to bow out - right against a STOP, which is closing the divert
    already, and here it would leave the session running with nobody left to end it."""
    lines = []
    eng, divert = BeanEngine(log_fn=lines.append), QuietDivert()
    taken, release = threading.Event(), threading.Event()
    if ended_by == "dead worker":
        monkeypatch.setattr(eng, "_capture_loop", lambda session: taken.wait(120))

    def keep_fresh():
        with eng._stop_lock:
            taken.set()
            release.wait(120)

    monkeypatch.setattr(eng._owners, "keep_fresh", keep_fresh)
    try:
        eng.start("test", divert=divert)
        check("the chore holds the lock", taken.wait(30))
        if ended_by == "deadline":
            eng._deadline = time.monotonic()        # it passes now, not before the lock is held
        time.sleep(WATCHDOG_TICK_S * 4)     # the watchdog has met the lock by now
        check("so nothing could stop the session yet", eng.is_running())
        release.set()
        check("the stop came as soon as the lock was free", _until(lambda: not eng.is_running()))
        check("and the network is free", _until(lambda: divert.closed))
        check("the session said it is over", _until(lambda: lines[-1:] == [T("log.stop")]), f"({lines})")
        check("why is said once, just before that", len(lines) == 3, f"({lines})")
    finally:
        release.set()
        eng.stop()


def test_a_chore_that_outlives_its_session_leaves_the_next_one_alone(monkeypatch):
    """Held past STOP's join, it comes back into the next session - and the chores after it
    in the list must not run for a session that is over."""
    eng = BeanEngine()
    eng.JOIN_S = 0.2
    held = _Held(monkeypatch, eng._conns_log, "trim")       # the first in the list
    reads = []
    monkeypatch.setattr(eng._owners, "keep_fresh",          # the last
                        lambda: reads.append(threading.current_thread()))
    try:
        eng.start("test", divert=QuietDivert())
        check("the chore is held", held.entered.wait(30))
        old = held.callers[0]
        eng.stop()
        check("it outlived the STOP", old.is_alive())
        eng.start("test", divert=QuietDivert())
        held.gate.set()
        old.join(30)
        check("the old thread ended", not old.is_alive())
        check("the new session has a thread of its own", _until(lambda: reads))
        check("and only that one read the sockets", old not in reads)
        check("the running session is untouched", eng.is_running() and eng.fault is None)
    finally:
        held.gate.set()
        eng.stop()


def test_a_chore_that_fails_costs_the_others_nothing(monkeypatch):
    from beantester import crashlog
    noted = []
    monkeypatch.setattr(crashlog, "record", lambda exc, **kw: noted.append(kw.get("subsystem")))

    class _Session:
        live, woken, divert, guard = True, threading.Event(), None, None

    session, ran = _Session(), []
    session.woken.set()

    class _Parts:
        """Every part of the engine at once: each chore says it ran, and fails."""

        def __getattr__(self, name):
            def fails(*_args):
                ran.append(name)
                if name == "keep_fresh":            # the last one
                    session.live = False
                raise RuntimeError(name)
            return fails

    parts = _Parts()
    Upkeep(parts, parts, parts, parts).run(session, parts.retire, parts.log_event)
    check("every chore ran although each before it failed",
          ran == ["trim", "ice_tick", "watch_overflow", "keep_fresh"], f"({ran})")
    check("and each failure is on record under its own name",
          noted == ["engine", "engine.ice", "engine.overflow", "engine.ports"], f"({noted})")


@pytest.mark.clock
def test_a_stop_ends_the_chores_at_once(monkeypatch):
    """STOP joins this thread: asleep in its tick it would add the tick to every STOP."""
    import beantester.upkeep as upkeep
    monkeypatch.setattr(upkeep, "UPKEEP_TICK_S", 5.0)
    eng = BeanEngine()
    eng.start("test", divert=QuietDivert())
    chores = eng._upkeep.thread
    began = time.monotonic()
    eng.stop()
    took = time.monotonic() - began
    check("the thread has ended with the session", not chores.is_alive())
    check("and nobody waited out its tick", took < 1.0, f"({took:.2f} s)")
