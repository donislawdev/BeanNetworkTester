"""Settings model, config file round-trips and timeline scenarios.

Ported 1:1 from the original monolithic suite; every ``check(...)`` from the
270-assertion baseline is preserved as a pytest assertion.
"""
import json
import random

from beantester import BeanEngine
from fakes import check



def test_config_file_roundtrip():
    from beantester import save_config_file, load_config_file, apply_settings, DEFAULT_SETTINGS
    import tempfile, os as _os
    s = dict(DEFAULT_SETTINGS)
    s.update(loss=5, latency=200, down=100, rst_prob=10, nat_timeout=30,
             spike_prob=20, spike_ms=250, rate_schedule="1:100:0,2:400:128", dst_ip="10.0.0.9")
    path = _os.path.join(tempfile.gettempdir(), "ns_cfg_test.json")
    save_config_file(path, s)
    loaded = load_config_file(path)
    check("config: save+load consistent", loaded["rate_schedule"] == "1:100:0,2:400:128"
          and loaded["rst_prob"] == 10 and loaded["dst_ip"] == "10.0.0.9")
    sh = BeanEngine()
    apply_settings(sh, loaded, log=lambda *_: None)
    c = sh.core
    ok = (abs(c.loss - 0.05) < 1e-9 and abs(c.rst_prob - 0.10) < 1e-9
          and abs(c.nat_timeout_s - 30) < 1e-9 and abs(c.spike_s - 0.25) < 1e-9
          and len(c.schedule) == 2 and c.dst_active and c.dst_ip == "10.0.0.9")
    check("config: apply_settings restores the engine", ok)


# --- tests: reproducibility (seed) and scenarios --------------------------- #


def test_parse_schedule():
    from beantester import parse_schedule
    steps = parse_schedule("1:100:0, 2:400:128")
    check("parse_schedule: 2 steps", len(steps) == 2, f"({steps})")
    check("parse_schedule: values", steps[0] == (1.0, 100, 0) and steps[1] == (2.0, 400, 128), f"({steps})")
    check("parse_schedule: empty = []", parse_schedule("") == [] and parse_schedule(None) == [])
    bad = False
    try:
        parse_schedule("1:2")           # too few fields
    except ValueError:
        bad = True
    check("parse_schedule: invalid format raises ValueError", bad)


def test_apply_settings_maps_engine():
    from beantester import BeanEngine, apply_settings
    sh = BeanEngine()
    s = dict(loss=10, corrupt=5, dup=2, latency=100, jitter=20, down=100, up=50,
             syn_drop=30, max_size=1000, spike_prob=40, spike_ms=250, nat_timeout=5,
             rst_prob=15, rst_cooldown=3, flap_period=8, flap_down=25,
             dst_ip="1.2.3.4", dst_port=443, lan_mode=True, rate_schedule="", target="",
             block_ip="203.0.113.0/24", block_port="8080")
    apply_settings(sh, s)
    c = sh.core
    check("apply: loss", abs(c.loss - 0.10) < 1e-9, f"({c.loss})")
    check("apply: corrupt", abs(c.corrupt - 0.05) < 1e-9)
    check("apply: dup", abs(c.dup - 0.02) < 1e-9)
    check("apply: latency_s", abs(c.latency_s - 0.1) < 1e-9)
    check("apply: jitter_s", abs(c.jitter_s - 0.02) < 1e-9)
    check("apply: rate_down (B/s)", c.rate_down == 100 * 1024, f"({c.rate_down})")
    check("apply: rate_up (B/s)", c.rate_up == 50 * 1024)
    check("apply: syn_drop", abs(c.syn_drop - 0.30) < 1e-9)
    check("apply: max_size", c.max_size == 1000)
    check("apply: spike_prob", abs(c.spike_prob - 0.40) < 1e-9)
    check("apply: spike_s", abs(c.spike_s - 0.25) < 1e-9)
    check("apply: nat_timeout_s", c.nat_timeout_s == 5)
    check("apply: rst_prob", abs(c.rst_prob - 0.15) < 1e-9)
    check("apply: rst_cooldown_s", c.rst_cooldown_s == 3)
    check("apply: flap_enabled", c.flap_enabled is True)
    check("apply: flap_down", abs(c.flap_down - 0.25) < 1e-9)
    # dst_ip/dst_port are filter expressions now; a legacy int port still works
    check("apply: dst_active/ip/port", c.dst_active and c.dst_ip == "1.2.3.4"
          and c.dst_port == "443" and c.dst_port_matcher.matches(443))
    check("apply: lan_only", c.lan_only is True)
    check("apply: block_active/ip/port", c.block_active
          and c.block_ip == "203.0.113.0/24" and c.block_port == "8080"
          and c.block_ip_matcher.matches("203.0.113.9")
          and c.block_port_matcher.matches(8080))


def test_a_packet_decided_during_an_apply_never_sees_half_of_it():
    """The setters used to take and release the core's lock ONE AT A TIME.

    So a packet judged in the middle of an apply was judged by a mixture: the new
    loss with the old destination gate, a new rate limit with the old schedule.
    It matters in two places in particular - a scenario step, where the mixed
    window falls exactly where the tester is looking, and reproducibility under
    ``--seed``, where the mixture is in no seed.

    The pair of settings is chosen so that a MIXTURE IS VISIBLE, which is most of
    the difficulty here: the two dicts move a gate and an impairment in opposite
    directions, so their halves make four distinct answers of which only two are
    legal.

        A: no destination gate, loss 100            ->  (scoped=True,  drop=True)
        B: gate on 10/8 (our packet is not), loss 0 ->  (False, False)
        a blend of the two                          ->  (True, False)

    🔴 And the interleaving is FORCED, not raced, because racing it does not work:
    the first version of this test ran a reader thread flat out against 300
    applies and the mutation that removes the batch SURVIVED it. The window is the
    ~5 us an apply spends on its assignments, and a thread that holds the GIL for
    that whole stretch never lets the reader into it. So the reader is released
    from INSIDE the apply, right after the loss has changed and before the gate
    has - the one instant at which a mixture exists at all - and the applier waits
    there to give it every chance. With the batch the reader blocks on the core's
    lock and samples a finished configuration; without it, it walks straight in.
    """
    import threading

    from beantester import BeanEngine, apply_settings

    both_halves_on = dict(loss=100, dst_ip="", dst_port="", target="")
    both_halves_off = dict(loss=0, dst_ip="10.0.0.0/8", dst_port="", target="")
    legal = {(True, True), (False, False)}

    sh = BeanEngine()
    apply_settings(sh, both_halves_on)
    rng = random.Random(4321)
    take, sampled, seen = threading.Event(), threading.Event(), []

    def reader():
        take.wait(timeout=120)
        d = sh.core.decide(1400, True, 50000, 1000.0, rng,
                           remote_ip="93.184.216.34", remote_port=443, is_tcp=True)
        seen.append((d.scoped, d.drop))
        sampled.set()

    t = threading.Thread(target=reader, daemon=True)
    t.start()

    # set_loss_burst is the third setter an apply calls: the loss is already new
    # and the destination gate is still old, so this is exactly where a mixture
    # lives. Shadowed on the instance, so nothing global is touched.
    real = sh.set_loss_burst

    def let_the_reader_in(*a, **kw):
        real(*a, **kw)
        take.set()
        sampled.wait(timeout=0.5)       # returns False when the lock holds it out

    sh.set_loss_burst = let_the_reader_in
    try:
        apply_settings(sh, both_halves_off)
    finally:
        del sh.set_loss_burst
        take.set()
        t.join(timeout=30)

    check("the reader was let in from inside the apply", seen, "(it never sampled)")
    check("no packet was judged by a configuration neither dict describes",
          set(seen) <= legal, f"(saw {sorted(set(seen))})")


def test_an_apply_holds_the_core_lock_over_assignments_only():
    """What the batch may NOT contain, pinned as a property.

    Whatever the batch holds, the capture thread waits for (convention 20).
    Compiling a filter expression is the one part of an apply that can take real
    time - a pathological ``re:`` pattern is why ``matchers`` carries a time
    budget at all - so it happens before the lock is taken, not inside it.
    Measured 2026-09-03: two benign expressions cost 19.5 us median against 5.3 us
    for every assignment in an apply put together.

    The probe is the matcher factory itself: it records whether the core's lock
    was already held by THIS thread at the moment it was asked to compile, which
    is what being inside a batch means.

    ``_is_owned()`` and not ``acquire(blocking=False)``: an RLock grants itself
    again to the thread that already holds it, so an acquire would succeed inside
    a batch and prove nothing. The first draft of this test asked for ``_count``
    instead - which the PYTHON RLock has and the C one shipped by CPython does
    not, so ``getattr(..., None)`` made every reading False and the guard passed
    without looking at anything.

    What is counted is a REAL compilation, not every call to the factory: the
    setters still call it from inside the batch, with matchers the caller already
    compiled, and ``parse_matcher`` hands those straight back. That passthrough is
    exactly what lets the setters keep one signature, so this pins it too - remove
    it and these calls become real compilations under the lock, and this goes red.
    """
    from beantester import BeanEngine, apply_settings
    from beantester import core as core_mod
    from beantester.matchers import Matcher

    sh = BeanEngine()
    compiled = []
    real_parse = core_mod.parse_matcher

    def watching_parse(text, *a, **kw):
        if not isinstance(text, Matcher):
            compiled.append(sh.core._lock._is_owned())
        return real_parse(text, *a, **kw)

    core_mod.parse_matcher = watching_parse
    try:
        apply_settings(sh, dict(loss=5, dst_ip="10.0.0.0/8", dst_port="80,443",
                                block_ip="203.0.113.0/24", block_port="8080",
                                payload_udp="64-1472", target=""))
        # Each of the pair left EMPTY once, on purpose: an empty matcher is falsy,
        # and a setter that tested it with `or` turned it back into text and
        # compiled it a second time, under the lock.
        apply_settings(sh, dict(loss=5, payload_tcp="!0", target=""))
    finally:
        core_mod.parse_matcher = real_parse

    check("the apply really compiled something", compiled, "(nothing was compiled)")
    check("no expression was compiled while the core's lock was held",
          not any(compiled), f"({compiled})")


def test_apply_settings_bad_schedule_fallback():
    from beantester import apply_settings
    logs = []
    sh = BeanEngine()
    apply_settings(sh, dict(loss=5, rate_schedule="1:2"), log=logs.append)
    check("apply: invalid schedule -> empty (no exception)", sh.core.schedule == [])
    check("apply: invalid schedule logged", any("armonogram" in m for m in logs),
          f"({logs})")
    check("apply: remaining settings applied despite the error", abs(sh.core.loss - 0.05) < 1e-9)


def test_a_misspelled_setting_in_a_config_file_is_an_error_not_a_silent_default(tmp_path):
    """A typo used to be dropped in silence - the worst possible outcome.

    ``{"loss": 10, "latancy": 300}`` loaded clean, ``--dry-run`` answered
    "Configuration is valid", and the run then went out with latency 0. In a
    pipeline that is a green job that impaired less than it was asked to, and
    nothing anywhere says so. The scenario loader closed exactly this hole for
    step keys and settings names; the config file is the same rule one file over,
    and it is the one people hand-write (README recipe 2 exists to validate them).

    This REPLACES ``test_config_file_unknown_keys_ignored``, which pinned the old
    behaviour - and whose own check message already called it "rejected" while
    the code was ignoring it.
    """
    from beantester import DEFAULT_SETTINGS, load_config_file
    path = tmp_path / "typo.json"
    path.write_text(json.dumps({"loss": 10, "latancy": 300}), encoding="utf-8")
    raised = ""
    try:
        load_config_file(str(path))
    except ValueError as e:
        raised = str(e)
    check("config: a misspelled setting is an error", raised, "(loaded clean)")
    check("config: the error names the offending key", "latancy" in raised,
          f"({raised!r})")
    check("config: and points at the key that was meant", "latency" in raised,
          f"({raised!r})")

    many = tmp_path / "many.json"
    many.write_text(json.dumps({"loss": 7, "zzz": 1, "evil": "x"}), encoding="utf-8")
    raised = ""
    try:
        load_config_file(str(many))
    except ValueError as e:
        raised = str(e)
    check("config: every unknown key is listed, not just the first",
          "zzz" in raised and "evil" in raised, f"({raised!r})")

    good = tmp_path / "good.json"
    good.write_text(json.dumps({"loss": 7}), encoding="utf-8")
    loaded = load_config_file(str(good))
    check("config: a valid partial file still fills the rest with defaults",
          set(loaded) == set(DEFAULT_SETTINGS) and loaded["loss"] == 7)


def test_every_file_this_tool_writes_still_loads(tmp_path):
    """The strictness above must never reject the tool's own output.

    ``save_config_file`` writes exactly the ``DEFAULT_SETTINGS`` key set, so this
    holds by construction today - and this test is what keeps it holding when a
    setting is renamed or dropped, which is the one way the new rule could bite
    a user who did nothing wrong.
    """
    from beantester import (DEFAULT_SETTINGS, load_config_file,
                            save_config_file)
    path = str(tmp_path / "written.json")
    save_config_file(path, dict(DEFAULT_SETTINGS))
    loaded = load_config_file(path)
    check("config: a file this tool wrote round-trips",
          set(loaded) == set(DEFAULT_SETTINGS), f"({sorted(loaded)})")


def test_load_missing_files_raise():
    from beantester import load_config_file, load_scenario_file
    for fn, name in ((load_config_file, "config"), (load_scenario_file, "scenario")):
        raised = False
        try:
            fn("/nie/istnieje/plik_%s.json" % name)
        except (FileNotFoundError, OSError):
            raised = True
        check(f"load_{name}_file: missing file raises an exception", raised)


def test_a_scenario_step_rejects_a_bad_duration():
    """``duration`` reached the engine straight off the unvalidated dict.

    ``scenario_runner`` does ``float(step.get("duration", 3.0))`` on the SCENARIO
    THREAD, so a string killed the timeline mid-run while the session carried on
    - the file looked ignored rather than broken. A negative value was a reset
    that reset nothing.
    """
    import pytest
    from beantester.scenario import parse_scenario
    for bad in ("soon", -5, None, [3]):
        with pytest.raises(ValueError):
            parse_scenario([{"at": 1, "action": "reset_tcp", "duration": bad}])
    ok = parse_scenario([{"at": 1, "action": "reset_tcp", "duration": 8}])
    check("scenario: a valid duration still passes", ok.steps[0]["duration"] == 8)


def test_a_reset_that_lasts_no_time_or_an_hour_and_more_is_refused():
    """Owner decision D-26: more than 0 s and at most 3600 s.

    ``0`` passed and reset nothing, while the file said it did (external review
    NOWE-2-3). No upper bound meant a reset that outlived its session and cut the
    next one's connections too (P3-3). 3600 is the RST cooldown field's bound -
    the other number that says how long a reset lasts - so the two agree.
    """
    import pytest
    from beantester.scenario import MAX_ACTION_S, parse_scenario
    from beantester.fields import FIELDS
    check("the cap is the RST cooldown field's", MAX_ACTION_S == FIELDS["rst_cooldown"].bounds[1],
          f"({MAX_ACTION_S})")
    for bad in (0, 0.0, "0", 3600.5, 7200):
        with pytest.raises(ValueError) as exc:
            parse_scenario([{"at": 1, "action": "reset_tcp", "duration": bad}])
        check(f"duration={bad!r}: the message gives the range", "3600" in str(exc.value),
              f"({exc.value})")
    for good in (0.5, 3600):
        sc = parse_scenario([{"at": 1, "action": "reset_tcp", "duration": good}])
        check(f"duration={good!r} still loads", sc.steps[0]["duration"] == good)


def test_a_step_setting_what_a_step_cannot_change_loads_and_says_so():
    """External review P3-12: silently ignored, and the README invited it.

    ``apply_settings`` does not apply ``filter``, ``duration``, ``narrow_filter``,
    ``row_limit`` or ``seed`` - a session takes them at START, and ``row_limit``
    only the window's tables read - so a step carrying one changed nothing. Refusing would break users' files (owner decision D-27),
    so the file loads and the warning names the step and the keys.
    """
    from beantester.scenario import parse_scenario
    from beantester.settings import NOT_APPLIED_LIVE
    check("the five, read from the registry",
          sorted(NOT_APPLIED_LIVE) == ["duration", "filter", "narrow_filter", "row_limit", "seed"],
          f"({NOT_APPLIED_LIVE})")
    sc = parse_scenario([{"at": 0, "settings": {"loss": 1}},
                         {"at": 5, "settings": {"filter": "udp", "seed": 7, "loss": 2}}])
    check("one warning, for the one step", len(sc.warnings) == 1, f"({sc.warnings})")
    check("it names the step and both keys",
          "2" in sc.warnings[0] and "filter, seed" in sc.warnings[0], f"({sc.warnings})")
    check("the step itself still loads, whole", sc.steps[1]["settings"]["loss"] == 2)
    clean = parse_scenario([{"at": 0, "settings": {"loss": 1, "rate_schedule": "1:100:0"}}])
    check("a step of live settings says nothing", clean.warnings == [], f"({clean.warnings})")


def test_a_scenario_step_rejects_a_duration_with_nothing_to_apply_to():
    import pytest
    from beantester.scenario import parse_scenario
    with pytest.raises(ValueError):
        parse_scenario([{"at": 1, "settings": {"loss": 5}, "duration": 8}])


def test_a_misspelled_scenario_key_is_an_error_not_a_silent_default():
    """The failure this whole validation exists for: a typo did NOTHING visible.

    ``"duraton"`` left the reset on its 3 s default and ``"lop"`` turned looping
    off, both without a word. Unknown SETTINGS names have been a hard error since
    this module was written; these are the same rule one level up.
    """
    import pytest
    from beantester.scenario import parse_scenario
    with pytest.raises(ValueError) as bad_step:
        parse_scenario([{"at": 1, "action": "reset_tcp", "duraton": 8}])
    check("scenario: the misspelled key is named in the message",
          "duraton" in str(bad_step.value), f"({bad_step.value})")

    with pytest.raises(ValueError) as bad_file:
        parse_scenario({"steps": [{"at": 1, "settings": {"loss": 5}}], "lop": True})
    check("scenario: the misspelled file key is named too",
          "lop" in str(bad_file.value), f"({bad_file.value})")


def test_a_step_cannot_change_what_a_session_takes_at_start():
    """A step's traffic filter, seed, run time... are warned about on loading and
    ignored (D-27), so ``settings_at`` keeps them at the base the session STARTED
    with. Carried through, they made every reader describe a filter the driver never
    opened - the filter warnings, and the event log's step summary."""
    from beantester import Scenario
    from beantester.settings import DEFAULT_SETTINGS, NOT_APPLIED_LIVE
    changed = dict(filter="udp", seed=7, duration=30, narrow_filter=True, row_limit=5)
    check("the step below tries every key a step cannot change",
          set(changed) == set(NOT_APPLIED_LIVE), f"({sorted(NOT_APPLIED_LIVE)})")
    sc = Scenario([{"at": 0, "settings": dict(changed, latency=200)}])
    now = sc.settings_at(1, dict(DEFAULT_SETTINGS))
    for key in changed:
        check(f"a step leaves {key} at what the session started with",
              now[key] == DEFAULT_SETTINGS[key], f"({now[key]!r})")
    check("a live setting in the same step still applies", now["latency"] == 200)


def test_scenario_settings_at():
    from beantester import Scenario
    sc = Scenario([{"at": 0, "settings": {"loss": 0, "latency": 0}},
                   {"at": 5, "settings": {"latency": 200}},
                   {"at": 10, "settings": {"loss": 50}}])
    base = {"loss": 0, "latency": 0}
    check("scenario: t=3 initial state", sc.settings_at(3, base) == {"loss": 0, "latency": 0})
    check("scenario: t=7 latency 200", sc.settings_at(7, base)["latency"] == 200)
    r = sc.settings_at(12, base)
    check("scenario: t=12 cumulative (lat200 + loss50)", r["latency"] == 200 and r["loss"] == 50)


def test_scenario_block_step_applies_and_clears():
    """A scenario can turn a block on, then a later step clears it (cumulative
    settings): this is exactly what the shipped blocked-endpoint.json does."""
    from beantester import Scenario, DEFAULT_SETTINGS
    sc = Scenario([{"at": 0, "settings": {"latency": 10}},
                   {"at": 20, "settings": {"block_ip": "203.0.113.0/24"}},
                   {"at": 40, "settings": {"block_ip": ""}}])
    base = dict(DEFAULT_SETTINGS)
    check("scenario: no block before its step", sc.settings_at(10, base)["block_ip"] == "")
    check("scenario: block active mid-run",
          sc.settings_at(30, base)["block_ip"] == "203.0.113.0/24")
    check("scenario: block cleared by a later step", sc.settings_at(45, base)["block_ip"] == "")


def test_scenario_events():
    from beantester import Scenario
    sc = Scenario([{"at": 10, "action": "reset_tcp", "duration": 3}])
    check("scenario: action within (9,11]", len(sc.events_between(9, 11)) == 1)
    check("scenario: no action before", len(sc.events_between(0, 9)) == 0)
    check("scenario: no action after", len(sc.events_between(11, 20)) == 0)


def test_scenario_file_roundtrip():
    from beantester import load_scenario_file
    import tempfile, os as _os, json as _json
    data = {"loop": True, "steps": [{"at": 0, "settings": {"latency": 0}},
                                    {"at": 5, "settings": {"latency": 300}},
                                    {"at": 10, "action": "reset_tcp", "duration": 2}]}
    path = _os.path.join(tempfile.gettempdir(), "ns_scen.json")
    with open(path, "w") as f:
        _json.dump(data, f)
    sc = load_scenario_file(path)
    check("scenario file: loaded with loop", sc.loop and len(sc.steps) == 3 and sc.duration == 10)


def test_scenario_unsorted_and_empty():
    from beantester import Scenario
    sc = Scenario([{"at": 10, "settings": {"loss": 50}},
                   {"at": 0, "settings": {"loss": 0}},
                   {"at": 5, "settings": {"latency": 200}}])
    ats = [float(s["at"]) for s in sc.steps]
    check("scenario: steps sorted by time", ats == [0, 5, 10], f"({ats})")
    check("scenario: duration = last step", sc.duration == 10)
    empty = Scenario([])
    base = {"loss": 1}
    check("scenario: empty has duration 0 and returns a base copy",
          empty.duration == 0.0 and empty.settings_at(5, base) == base
          and empty.settings_at(5, base) is not base)


def test_scenario_events_boundaries():
    from beantester import Scenario
    sc = Scenario([{"at": 10, "action": "reset_tcp"}])
    check("scenario: t0 exclusive - (10,11] misses at=10, (9,10] catches it",
          len(sc.events_between(10, 11)) == 0 and len(sc.events_between(9, 10)) == 1)


def test_scenario_file_list_format():
    from beantester import load_scenario_file
    import tempfile, os as _os, json as _json
    path = _os.path.join(tempfile.gettempdir(), "ns_scen_list.json")
    with open(path, "w", encoding="utf-8") as f:
        _json.dump([{"at": 0, "settings": {"loss": 1}}, {"at": 3, "settings": {"loss": 9}}], f)
    sc = load_scenario_file(path)
    _os.remove(path)
    check("scenario file: list format supported (no loop)",
          len(sc.steps) == 2 and sc.loop is False and sc.duration == 3)


# --- filter expressions in the settings model ------------------------------ #


def test_config_roundtrip_keeps_expressions():
    from beantester import save_config_file, load_config_file, DEFAULT_SETTINGS
    import tempfile, os as _os
    s = dict(DEFAULT_SETTINGS)
    s.update(target="chrome,!chromedriver", dst_ip="10.0.0.1-10.0.0.50,!10.0.0.7",
             dst_port="80,443,8000-8100",
             block_ip="203.0.113.0/24", block_port="8080,9090")
    path = _os.path.join(tempfile.mkdtemp(), "cfg.json")
    save_config_file(path, s)
    loaded = load_config_file(path)
    ok = (loaded["target"] == s["target"] and loaded["dst_ip"] == s["dst_ip"]
          and loaded["dst_port"] == s["dst_port"]
          and loaded["block_ip"] == s["block_ip"] and loaded["block_port"] == s["block_port"])
    check("config: expressions survive save/load unchanged", ok, f"({loaded})")


def test_config_accepts_a_legacy_numeric_port():
    from beantester import load_config_file
    import tempfile, os as _os, json as _json
    path = _os.path.join(tempfile.mkdtemp(), "legacy.json")
    _json.dump({"dst_ip": "1.2.3.4", "dst_port": 443}, open(path, "w"))
    loaded = load_config_file(path)
    check("config: an old int port becomes its expression", loaded["dst_port"] == "443",
          f"({loaded['dst_port']})")
    _json.dump({"dst_port": 0}, open(path, "w"))
    check("config: the old 0 sentinel still means 'no port'",
          load_config_file(path)["dst_port"] == "")


def test_apply_settings_with_expressions():
    from beantester import BeanEngine, apply_settings
    sh = BeanEngine()
    apply_settings(sh, dict(dst_ip="192.168.1.0/24", dst_port="!53", target=""))
    c = sh.core
    check("apply: dst expressions reach the core", c.dst_active is True)
    check("apply: IP CIDR matches", c.dst_ip_matcher.matches("192.168.1.9"))
    check("apply: port exclusion matches", not c.dst_port_matcher.matches(53))


def test_a_bad_destination_at_apply_leaves_the_previous_one_in_place():
    """Rewritten on purpose (external review, P3-13).

    This test used to be "a bad expression DISABLES destination targeting" - and a
    destination switched off means impairing every connection, so a field that
    could not be read widened the session to the whole machine. It asserted that on
    a fresh engine only, where "off" and "left as it was" look the same.
    """
    from beantester import BeanEngine, apply_settings
    from beantester.i18n import T
    sh = BeanEngine()
    lines = []
    apply_settings(sh, dict(dst_ip="999.1.1.1"), lines.append)
    check("apply: on a fresh engine a bad expression leaves it off",
          sh.core.dst_active is False)
    check("apply: the problem is logged, not silently ignored", lines, f"({lines})")

    apply_settings(sh, dict(dst_ip="10.0.0.1"))
    lines.clear()
    apply_settings(sh, dict(dst_ip="999.1.1.1"), lines.append)
    check("apply: a bad expression does not widen the session to everything",
          sh.core.dst_active is True)
    check("apply: the destination it had is still the one in force",
          sh.core.dst_ip_matcher.matches("10.0.0.1")
          and not sh.core.dst_ip_matcher.matches("10.0.0.2"))
    check("apply: and the log says so", any(T("log.filter_skipped") in line
                                              for line in lines), f"({lines})")


def test_a_bad_block_at_apply_leaves_the_previous_one_in_place():
    """Same rule as the destination above: what could not be read is left as it
    was, mode included, instead of being switched off or guessed at."""
    from beantester import BeanEngine, apply_settings
    sh = BeanEngine()
    lines = []
    apply_settings(sh, dict(block_ip="999.1.1.1"), lines.append)
    check("apply: on a fresh engine a bad block leaves blocking off, not a crash",
          sh.core.block_active is False)
    check("apply: the block problem is logged", lines, f"({lines})")

    apply_settings(sh, dict(block_ip="203.0.113.0/24", block_reject=True))
    apply_settings(sh, dict(block_ip="999.1.1.1", block_reject=False))
    check("apply: a bad block keeps the block it had",
          sh.core.block_active is True
          and sh.core.block_ip_matcher.matches("203.0.113.9"))
    check("apply: and its mode", sh.core.block_reject is True)


def test_apply_settings_with_block_expressions():
    from beantester import BeanEngine, apply_settings
    sh = BeanEngine()
    apply_settings(sh, dict(block_ip="203.0.113.0/24", block_port="!53", target=""))
    c = sh.core
    check("apply: block expressions reach the core", c.block_active is True)
    check("apply: block IP CIDR matches", c.block_ip_matcher.matches("203.0.113.9"))
    check("apply: block port exclusion matches", not c.block_port_matcher.matches(53))


def test_validate_settings_rejects_bad_expressions():
    import pytest
    from beantester import validate_settings, DEFAULT_SETTINGS
    s = dict(DEFAULT_SETTINGS)
    check("validate: a clean settings dict passes", validate_settings(s))
    s["dst_port"] = "80,abc"
    with pytest.raises(ValueError):
        validate_settings(s)
    s = dict(DEFAULT_SETTINGS)
    s["block_ip"] = "999.1.1.1"
    with pytest.raises(ValueError):
        validate_settings(s)


def test_build_matchers_covers_every_filter_field():
    from beantester import MATCH_FIELDS, build_matchers, DEFAULT_SETTINGS
    keys = {k for k, _, _, _ in MATCH_FIELDS}
    check("every filter field is declared in MATCH_FIELDS",
          keys == {"target", "dst_ip", "dst_port", "payload_udp", "payload_tcp",
                   "block_ip", "block_port"}, f"({keys})")
    matchers = build_matchers(dict(DEFAULT_SETTINGS))
    check("build_matchers compiles one matcher per field", set(matchers) == keys)
    check("empty defaults compile to empty matchers",
          all(m.is_empty for m in matchers.values()))


def test_a_misspelled_scenario_setting_gets_the_same_help_as_a_config_one():
    """One class of mistake, one quality of answer.

    ``load_config_file`` has suggested a correction for a near-miss setting name
    since it learned to (``difflib``, settings.py); the scenario loader, reading
    the same names out of the same kind of JSON file, said only "unknown
    setting" - and which loader helped you depended on which one was written
    first. The unknown ACTION message had the matching gap: it named what you
    typed without naming what exists, and there is exactly one action to name.

    Both halves are asserted, because a suggestion that fires for EVERY typo is
    its own bug: a name close to nothing must still fail plainly.
    """
    import pytest
    from beantester.scenario import parse_scenario
    with pytest.raises(ValueError) as near:
        parse_scenario([{"at": 0, "settings": {"losss": 10}}])
    check("scenario: a near-miss setting is offered the correction",
          "loss" in str(near.value) and "?" in str(near.value), f"({near.value})")

    with pytest.raises(ValueError) as far:
        parse_scenario([{"at": 0, "settings": {"zzzzzzzz": 10}}])
    check("scenario: a name close to nothing still fails plainly",
          "zzzzzzzz" in str(far.value) and "?" not in str(far.value),
          f"({far.value})")

    with pytest.raises(ValueError) as action:
        parse_scenario([{"at": 0, "action": "reset_tpc"}])
    check("scenario: an unknown action names the ones that exist",
          "reset_tcp" in str(action.value), f"({action.value})")


def test_a_scenario_value_is_checked_when_the_file_is_opened():
    """The names were checked; the VALUES were not, and that is the half that hurt.

    A step's ``settings`` went from the file into ``apply_settings`` untouched, on
    the runner's background thread. Measured 2026-08-26: an out-of-range number
    was applied to the engine as it stood, a nested object was applied as an
    object, and a string where a number belongs raised on that thread - killing
    the timeline while the session kept impairing traffic.

    A scenario file and a typed-in value are two doors into the same engine. This
    asserts they now answer the same way, and that the answer arrives when the
    file is OPENED - naming the step - rather than in the fifth minute of a run.
    """
    import pytest
    from beantester.scenario import parse_scenario

    hostile = (
        ("a string where a number belongs", {"loss": "abc"}),
        ("a number outside the field's range", {"loss": 1e9}),
        ("a nested object", {"dst_port": {"nope": 1}}),
        ("a value the form would refuse", {"latency": -5}),
    )
    for label, patch in hostile:
        with pytest.raises(ValueError) as bad:
            parse_scenario([{"at": 0, "settings": patch}])
        check(f"scenario: {label} is refused at load", "1" in str(bad.value),
              f"(message does not name the step: {bad.value})")

    # ...and the values that are FINE keep working, in the shape the engine wants.
    sc = parse_scenario([{"at": 0, "settings": {"loss": "10"}}])
    check("scenario: a legitimate value survives, converted",
          sc.steps[0]["settings"] == {"loss": 10.0}, f"({sc.steps[0]!r})")
    check("scenario: and the step stays a PATCH, not a full settings dict",
          list(sc.steps[0]["settings"]) == ["loss"], f"({sc.steps[0]['settings']!r})")

    # The empty patch is the same rule at its limit, and the one that would do the
    # most damage if it were got wrong: `{}` becoming a full dict of defaults means
    # a step that says nothing would reset every setting the run had built up.
    empty = parse_scenario([{"at": 0, "settings": {}}, {"at": 1, "action": "reset_tcp"}])
    check("scenario: a step with no settings patches nothing",
          empty.steps[0]["settings"] == {}, f"({empty.steps[0]['settings']!r})")


def test_a_scenario_step_cannot_be_scheduled_at_infinity():
    """``at`` was the last number in the program that skipped ``parse_number``.

    ``float("Infinity")`` passed the ``>= 0`` check, so the step validated cleanly
    and then never fired: ``t0 < at <= t1`` is false for every t. A scenario that
    looked right and quietly did not do what it said. ``duration`` had the same
    hole - an ``Infinity`` there is a reset that never ends.
    """
    import pytest
    from beantester.scenario import parse_scenario

    for label, step in (("at=Infinity", {"at": float("inf"), "settings": {"loss": 1}}),
                        ("at=NaN", {"at": float("nan"), "settings": {"loss": 1}}),
                        ("duration=Infinity",
                         {"at": 0, "action": "reset_tcp", "duration": float("inf")})):
        with pytest.raises(ValueError):
            parse_scenario([step])
        check(f"scenario: {label} is refused", True)

    sc = parse_scenario([{"at": "2,5", "settings": {"loss": 1}}])
    check("scenario: a plain number still works, comma included",
          sc.steps[0]["at"] == 2.5, f"({sc.steps[0]['at']!r})")


def test_a_config_value_says_what_the_setting_takes(tmp_path):
    """"Invalid value for 'loss'" said the value was wrong and stopped there.

    The bounds are in the registry and the form has always used them ("must be
    between 0 and 100"). The config loader described the same rejected value
    with the word "invalid" and nothing else, so the interface that could not
    show you the field was also the one that would not tell you the range.
    """
    import json
    import pytest
    from beantester.settings import load_config_file
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"loss": "abc"}), encoding="utf-8")
    with pytest.raises(ValueError) as e:
        load_config_file(str(path))
    message = str(e.value)
    check("config: the message names the setting", "loss" in message, f"({message})")
    check("config: it names what the setting takes",
          "0" in message and "100" in message, f"({message})")
    check("config: it quotes back what was actually given",
          "abc" in message, f"({message})")


def _config(tmp_path, text):
    """Load a config file whose CONTENT is ``text`` (raw, so 1e400 can be written)."""
    from beantester.settings import load_config_file
    path = tmp_path / "config.json"
    path.write_text(text if isinstance(text, str) else json.dumps(text), encoding="utf-8")
    return load_config_file(str(path))


def _refused(load, *args):
    """The message ``load(*args)`` refuses with (the test fails if it loads)."""
    import pytest
    with pytest.raises(ValueError) as refused:
        load(*args)
    return str(refused.value)


def _step(patch):
    from beantester.scenario import parse_scenario
    return parse_scenario([{"at": 0, "settings": patch}])


def test_a_switch_in_a_file_is_true_or_false_and_nothing_else(tmp_path):
    """"false" in a config file turned the switch ON (external review P1-2).

    ``bool("false")`` is True, so ``{"lan_mode": "false"}`` enabled the mode that
    cuts all public traffic while --dry-run called the file valid; a scenario step
    and a scenario's "loop" did the same. Owner decision D-21: true / false, or the
    numbers 0 and 1. Any string is refused, naming the setting and the rule.
    """
    from beantester.scenario import parse_scenario

    for given, meant in ((True, True), (False, False), (1, True), (0, False), (1.0, True)):
        got = _config(tmp_path, {"lan_mode": given})["lan_mode"]
        check(f"config: lan_mode {given!r} means {meant}", got is meant, f"({got!r})")
    for bad in ("false", "true", "0", "no", "", None, 2, []):
        message = _refused(_config, tmp_path, {"lan_mode": bad})
        check(f"config: lan_mode {bad!r} is refused, named, with the rule",
              "lan_mode" in message and "true" in message and repr(bad) in message,
              f"({message})")
    for bad in ("0", "no", "false"):
        message = _refused(_step, {"internet_only": bad})
        check(f"step: internet_only {bad!r} is refused at load, naming the step",
              "1" in message and "true" in message, f"({message})")
    check("step: a real switch still loads",
          _step({"internet_only": True}).steps[0]["settings"] == {"internet_only": True})
    steps = [{"at": 0, "action": "reset_tcp"}]
    for bad in ("false", 2):
        message = _refused(parse_scenario, {"loop": bad, "steps": steps})
        check(f"scenario: loop {bad!r} is refused", "loop" in message
              and repr(bad) in message, f"({message})")
    check("scenario: loop 0 does not loop", parse_scenario({"loop": 0, "steps": steps}).loop
          is False)


def test_the_filter_in_a_file_is_one_the_program_knows(tmp_path):
    """Any text was a traffic filter (external review P2-4).

    ``"tcpp"`` passed --dry-run and failed at the driver, ``null`` became the text
    "None", and ``"outbound"`` went to WinDivert as a raw filter nobody documented.
    Now it is one of the --filter choices, or an error that lists them.
    """
    for given, meant in (("udp", "udp"), (" tcp ", "tcp"), ("loopback", "loopback")):
        got = _config(tmp_path, {"filter": given})["filter"]
        check(f"config: filter {given!r} loads as {meant!r}", got == meant, f"({got!r})")
    for bad in ("tcpp", "outbound", "TCP", "", None, 5):
        message = _refused(_config, tmp_path, {"filter": bad})
        check(f"config: filter {bad!r} is refused, listing the choices",
              "filter" in message and "both" in message and "loopback" in message,
              f"({message})")
    message = _refused(_step, {"filter": "bogus"})
    check("step: an unknown filter is refused at load", "1" in message and "both" in message,
          f"({message})")


def test_a_seed_in_a_file_is_a_whole_number(tmp_path):
    """A seed of 42 came back as 42.0, and 1.9 became 1 in silence (external review P2-5).

    The float blocked START in the window (the seed field refuses "42.0"), and a
    fraction or a float past 2**53 cannot repeat the run it names. Owner decision
    D-22: a whole number, also when written 42.0; null and -1 mean random.
    """
    for given, meant in ((42, 42), (42.0, 42), (-1.0, -1), (None, -1), ("42", 42),
                         (2 ** 70, 2 ** 70)):
        got = _config(tmp_path, {"seed": given})["seed"]
        check(f"config: seed {given!r} loads as the whole number {meant}",
              got == meant and type(got) is int, f"({got!r})")
    for bad in (1.9, True, 1e300, "abc", "42.5", []):
        message = _refused(_config, tmp_path, {"seed": bad})
        check(f"config: seed {bad!r} is refused", "seed" in message and "-1" in message,
              f"({message})")


def test_a_seed_the_tool_saved_loads_back_as_the_same_number(tmp_path):
    """--save-config wrote whatever it had loaded, so 42 became 42.0 on disk
    (external review NOWE-3-2). What is loaded is typed now, so what is saved is
    too - and a file that already says 42.0 still loads, as 42."""
    from beantester.settings import save_config_file
    loaded = _config(tmp_path, {"seed": 42.0, "filter": " udp ", "lan_mode": 1})
    target = tmp_path / "saved.json"
    save_config_file(str(target), loaded)
    written = json.loads(target.read_text(encoding="utf-8"))
    check("save: the seed is written as a whole number",
          written["seed"] == 42 and type(written["seed"]) is int, f"({written['seed']!r})")
    check("save: the filter and the switch are written in their own type",
          written["filter"] == "udp" and written["lan_mode"] is True,
          f"({written['filter']!r}, {written['lan_mode']!r})")


def test_a_number_too_large_for_a_float_is_refused_not_a_crash(tmp_path):
    """A 400-digit number crashed the config loader (OverflowError, exit 1), and
    JSON's 1e400 read as infinity went everywhere a number could: a target named
    "inf", a switch turned on, a seed that crashed the start (external review P3-11,
    NOWE-3-1). Each is a refusal naming the setting now, in a file and in a step."""
    message = _refused(_config, tmp_path, json.dumps({"loss": 10 ** 400}))
    check("config: a 400-digit loss is refused, named", "loss" in message, f"({message})")
    from beantester.settings import settings_from_raw
    message = _refused(settings_from_raw, _config(tmp_path, {"block_port": 10 ** 400}))
    check("config: a 400-digit port is refused as out of range", "65535" in message, f"({message[-80:]})")
    for key in ("target", "dst_port", "lan_mode", "seed"):
        message = _refused(_config, tmp_path, '{"%s": 1e400}' % key)
        check(f"config: {key} = 1e400 is refused, named", key in message, f"({message})")
    for key in ("target", "block_ip", "internet_only"):
        message = _refused(_step, {key: float("inf")})
        check(f"step: {key} = inf is refused at load", "1" in message, f"({message})")


def test_a_schedule_step_is_a_real_time_and_real_speeds():
    """``float()`` was the whole check (external review P2-2, owner decision D-23).

    NaN and infinity passed --dry-run and then crashed the run or the scenario
    thread; a negative speed became 0 - NO limit - in silence; a time of 0 or less
    became a 10 ms step. A step lasts more than 0 and at most a day, and its speeds
    are what --down / --up take, 0 meaning no limit.
    """
    from beantester import parse_schedule
    for good in ("2:100:0, 2:500:0", "0.5:0:0", "86400:10000000:10000000"):
        check(f"schedule: {good!r} is a schedule", len(parse_schedule(good)) >= 1)
    for bad in ("1:nan:0", "1:1e999:0", "10:-100:0", "1:0:-5", "-5:100:100", "0:100:100",
                "nan:1:1", "inf:1:1", "1:99999999999:0", "86401:1:1"):
        message = _refused(parse_schedule, f"2:100:0, {bad}")
        check(f"schedule: {bad!r} is refused, quoted", bad in message, f"({message})")


def test_both_lan_switches_at_once_are_allowed_and_said_out_loud():
    """LAN mode plus "Internet only" is the union of two impairments, so it is a
    legal request - and it cuts everything except loopback, which looks far more
    like a broken tool than like a tool doing as it was told.

    Refusing it was rejected: a run somebody meant would die on validation. Saying
    it once per apply is the same answer the shared-port warning gives, and the
    same one the engine gives for a destination frozen by a narrowed filter.
    """
    from beantester import DEFAULT_SETTINGS, apply_settings
    from beantester.i18n import T

    warning = T("log.lan_and_internet_only")

    def lines_for(**overrides):
        said = []
        apply_settings(BeanEngine(), dict(DEFAULT_SETTINGS, **overrides), said.append)
        return said

    check("both on: the run says so",
          warning in lines_for(lan_mode=True, internet_only=True))
    check("LAN mode alone: nothing to warn about",
          warning not in lines_for(lan_mode=True))
    check("Internet only alone: nothing to warn about",
          warning not in lines_for(internet_only=True))
    check("neither: nothing to warn about", warning not in lines_for())


def test_internet_only_reaches_the_engine_through_apply_settings():
    """The setting has to arrive at the core, not merely be stored."""
    from beantester import DEFAULT_SETTINGS, apply_settings
    engine = BeanEngine()
    apply_settings(engine, dict(DEFAULT_SETTINGS, internet_only=True),
                   lambda *_: None)
    check("internet only: armed on the core", engine.core.internet_only is True)
    apply_settings(engine, dict(DEFAULT_SETTINGS), lambda *_: None)
    check("internet only: disarmed again", engine.core.internet_only is False)


def test_a_one_way_filter_under_asymmetry_is_said_out_loud():
    """The one trap asymmetry brings that no counter would reveal.

    The traffic filter's ``out`` and ``in`` variants are applied IN THE DRIVER
    (``filters.FILTER_DEFS``), so the other direction is never handed to this
    process at all. Half the values the user just typed then describe traffic the
    session cannot see - and nothing would say so: the summary would still list
    them, the counters would show one direction's work, and the whole thing would
    read as the tool ignoring its own form.

    Said once per apply rather than refused, which is the answer the two LAN
    switches and the address-family pair already give: refusing would break a run
    somebody meant, and impairing one direction on purpose is a legitimate ask.
    """
    from beantester import DEFAULT_SETTINGS, apply_settings
    from beantester.i18n import T

    warning = T("log.asym_one_way_filter")

    def lines_for(**overrides):
        said = []
        apply_settings(BeanEngine(), dict(DEFAULT_SETTINGS, **overrides), said.append)
        return said

    for one_way in ("out", "in"):
        check(f"asymmetry with a {one_way}-only filter says so",
              warning in lines_for(asym=True, filter=one_way, latency=200,
                                   latency_up=20))
    check("a one-way filter WITHOUT asymmetry has nothing to warn about",
          warning not in lines_for(filter="out", latency=200))
    check("asymmetry with the default two-way filter is silent",
          warning not in lines_for(asym=True, latency=200, latency_up=20))
    # A protocol filter is not a direction, and warning there would be noise on a
    # perfectly ordinary run.
    check("a protocol filter is not a one-way filter",
          warning not in lines_for(asym=True, filter="tcp", latency_up=20))


def test_the_loopback_filter_says_that_everything_is_upload():
    """External review, P2-13: the driver hands over both directions of a loopback
    conversation as outbound, so with the loopback filter Download, NAT timeout and
    the download side of asymmetry did nothing, Upload held both directions to one
    budget, and a target process was affected only in what it sent - in silence.

    Said only when something that depends on direction is set: loss or latency
    with no separate upload values acts on both packets, and warning there would
    be noise on the one run this filter is meant for.
    """
    from beantester import DEFAULT_SETTINGS, apply_settings
    from beantester.i18n import T

    warning = T("log.loopback_all_upload")

    def lines_for(**overrides):
        said = []
        apply_settings(BeanEngine(), dict(DEFAULT_SETTINGS, **overrides), said.append)
        return said

    for name, value in (("down", 100), ("up", 100), ("asym", True), ("nat_timeout", 5),
                        ("rate_schedule", "1:100:0"), ("target", "app.exe")):
        check(f"loopback with {name} set says so",
              warning in lines_for(filter="loopback", **{name: value}))
    check("loopback with direction-free values is silent",
          warning not in lines_for(filter="loopback", loss=10, latency=200))
    check("a download limit on the default filter is silent",
          warning not in lines_for(down=100))


def test_every_state_is_each_moment_as_settings_at_gives_it():
    """``every_state`` walks the steps once; each state must still be what
    ``settings_at`` gives at that moment - several steps at one moment, steps
    without settings, and the keys a running session cannot take included."""
    from beantester.scenario import Scenario, every_state
    from beantester.settings import DEFAULT_SETTINGS
    rng = random.Random(20261209)
    base = dict(DEFAULT_SETTINGS, target="app-under-test.exe", loss=1)
    keys = ("loss", "latency", "target", "dst_port", "duration")
    for _round in range(200):
        steps = []
        for _n in range(rng.randrange(0, 12)):
            step = {"at": rng.choice((0, 1, 1, 2.5, 5, 5, 9))}
            if rng.random() < 0.8:
                step["settings"] = {key: rng.randrange(100) for key in
                                    rng.sample(keys, rng.randrange(1, 3))}
            else:
                step.update(action="reset_tcp", duration=1)
            steps.append(step)
        scen = Scenario(steps)
        moments = sorted({float(s["at"]) for s in scen.steps if "settings" in s})
        expected = [("the settings", base)] + [
            (f"the scenario step at {at:g} s", scen.settings_at(at, base)) for at in moments]
        got = every_state(base, scen)
        check(f"round {_round}: the same states, in the same order", got == expected,
              f"({steps})")
    check("no scenario: the settings alone", every_state(base) == [("the settings", base)])
