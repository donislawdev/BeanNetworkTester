"""``decide()`` skips a phase the session arms nothing in - and skipping changes nothing.

``BeanCore.decide`` runs in three phases, and two of them stand behind a flag that
``BeanCore._re_arm`` derives from the settings. That is what makes an idle session cheap,
and it opens one way to fail that no other test would name: a setting the flags do not
know about says it is on and does nothing.

So the oracle here is the same core with both flags held on, which judges every packet the
long way round. The two must agree on every decision and draw from the random numbers the
same way.
"""
import ast
import inspect
import random

import pytest

from beantester import core as core_mod
from beantester.core import BeanCore
from beantester.fields import (BOOL, EXPR, FIELDS, IMPAIRING_KEYS, SCHEDULE, is_active,
                               off_value)
from beantester.settings import DEFAULT_SETTINGS, apply_settings
from fakes import check

PEERS = ("8.8.8.8", "192.168.1.5", "2001:db8::9", None)


class LongWayRound(BeanCore):
    """The oracle: no phase is ever skipped."""

    def _re_arm(self):
        self._gates_armed = self._link_armed = True


class ForgetsTheSpeedLimit(BeanCore):
    """The fault these tests exist for: flags that do not know about one setting."""

    def _re_arm(self):
        limits = self.rate_down, self.rate_up
        self.rate_down = self.rate_up = 0
        super()._re_arm()
        self.rate_down, self.rate_up = limits


def _on(key):
    """A value that switches ``key`` on, strong enough for a few hundred packets to show."""
    field = FIELDS[key]
    if field.kind == BOOL:
        return True
    if field.kind == EXPR:
        return "443" if "port" in key else "8.8.8.8"
    if field.kind == SCHEDULE:
        return "0.5:1:1"
    return {"nat_timeout": 0.2, "flap_period": 1.0, "max_size": 900,
            "down": 1, "up": 1}.get(key, 50)


def _alone(key):
    """The settings with ``key`` the only impairment on, and what it needs to act."""
    s = dict(DEFAULT_SETTINGS, **{key: _on(key)})
    s.update({"flap_period": {"flap_down": 50}, "spike_prob": {"spike_ms": 100},
              "spike_prob_up": {"spike_ms_up": 100}}.get(key, {}))
    if FIELDS[key].live_when:
        s[FIELDS[key].live_when] = True
    return s


def _packets(rng, count):
    now = 100.0
    for _ in range(count):
        now += rng.choice((0.0001, 0.001, 0.05, 0.3))
        tcp, flag, peer = rng.random() < 0.6, rng.random(), rng.choice(PEERS)
        yield now, (rng.choice((60, 800, 1400)), rng.random() < 0.5, rng.choice((5000, 5001))), {
            "remote_ip": peer, "remote_port": None if peer is None else rng.choice((443, 53)),
            "is_tcp": tcp, "is_syn": tcp and flag < 0.15, "is_synack": tcp and 0.15 <= flag < 0.25}


def _judge(cls, seed, changes, count=300):
    """Every decision ``cls`` makes about one seeded run of packets.

    ``changes`` maps a packet's number to what is done to the core before it.
    """
    core, rng, decisions = cls(), random.Random(seed), []
    core.reset_buckets(100.0)
    for number, (now, args, kwargs) in enumerate(_packets(random.Random(seed), count)):
        if number in changes:
            changes[number](core, now)
            core._sched_start = 100.0           # read from the wall clock: the same for both
        decisions.append(tuple(core.decide(*args, now, rng, **kwargs)))
    return decisions, rng.getstate()


def _apply(settings):
    return lambda core, now: apply_settings(core, settings)


@pytest.mark.parametrize("key", IMPAIRING_KEYS)
def test_each_impairment_alone_arms_its_phase(key):
    """One field on, the rest of the form cold - the run where nothing else covers for it."""
    check(f"the value this file uses for {key} switches it on", is_active(FIELDS[key], _on(key)))
    changes = {0: _apply(_alone(key))}
    fast, slow = _judge(BeanCore, 7, changes), _judge(LongWayRound, 7, changes)
    check(f"{key} alone: skipping a phase changes no decision", fast == slow)
    check(f"{key} alone does something to these packets (or the line above says nothing)",
          fast[0] != _judge(BeanCore, 7, {})[0])


def test_a_manual_reset_arms_its_phase():
    changes = {40: lambda core, now: core.reset_now(5.0, now=now)}
    fast, slow = _judge(BeanCore, 7, changes), _judge(LongWayRound, 7, changes)
    check("a manual reset cuts connections with every setting off",
          fast == slow and any(d[3] == "rst" for d in fast[0]))


def _random_changes(seed):
    """Settings switched on and off through a run, in no particular order."""
    rng, settings, changes = random.Random(seed), dict(DEFAULT_SETTINGS), {}
    for number in sorted(rng.sample(range(300), 12)):
        for key in rng.sample(IMPAIRING_KEYS, 3):
            settings[key] = _on(key) if rng.random() < 0.5 else off_value(FIELDS[key])
        settings["asym"] = rng.random() < 0.5
        changes[number] = _apply(dict(settings))
    return changes


@pytest.mark.parametrize("seed", range(25))
def test_settings_changed_mid_session_re_arm_the_phases(seed):
    changes = _random_changes(seed)
    check(f"seed {seed}: skipping a phase changes no decision",
          _judge(BeanCore, seed, changes) == _judge(LongWayRound, seed, changes))


def test_a_setting_the_flags_forgot_is_caught():
    """The canary of the comparison above, with a speed limit nobody arms."""
    changes = {0: _apply(_alone("down"))}
    check("a phase skipped by mistake shows as a different decision",
          _judge(ForgetsTheSpeedLimit, 7, changes) != _judge(LongWayRound, 7, changes))


# -- the setters, one by one ----------------------------------------------------- #
# ``apply_settings`` calls every setter, so a later one covers for an earlier one that
# forgot. A caller of one setter alone gets no such cover.
def _self_attributes(node, context):
    return {sub.attr for sub in ast.walk(node)
            if isinstance(sub, ast.Attribute) and isinstance(sub.value, ast.Name)
            and sub.value.id == "self" and isinstance(sub.ctx, context)}


def _writers_that_do_not_re_arm(source):
    """(fields ``_re_arm`` reads, methods that write one and leave the flags as they were)."""
    cls = next(n for n in ast.parse(source).body
               if isinstance(n, ast.ClassDef) and n.name == "BeanCore")
    methods = {m.name: m for m in cls.body if isinstance(m, ast.FunctionDef)}
    read = _self_attributes(methods["_re_arm"], ast.Load)
    calls = {name: _self_attributes(m, ast.Load) for name, m in methods.items()}
    re_arming = {"_re_arm"} | {name for name, called in calls.items() if "_re_arm" in called}
    return read, sorted(name for name, m in methods.items()
                        if _self_attributes(m, ast.Store) & read and name != "_re_arm"
                        and name not in re_arming and not re_arming & calls[name])


def test_every_setter_that_can_arm_a_phase_re_arms_it():
    source = inspect.getsource(core_mod)
    read, forgetful = _writers_that_do_not_re_arm(source)
    check("the scan found the fields the flags are derived from",
          {"lan_only", "_nat_on", "rst_prob", "max_size", "schedule", "_dir"} <= read, f"({read})")
    check("every method that writes one of them re-derives the flags", not forgetful,
          f"({forgetful} - end it with self._re_arm())")


def test_a_setter_that_forgets_to_re_arm_is_named():
    """The canary of the scan above."""
    kept = "            self.lan_only = bool(enabled)\n"
    source = inspect.getsource(core_mod)
    broken = source.replace(kept + "            self._re_arm()\n", kept)
    check("the canary has a line to break", broken != source)
    _, forgetful = _writers_that_do_not_re_arm(broken)
    check("the setter is named", forgetful == ["set_lan"], f"({forgetful})")
