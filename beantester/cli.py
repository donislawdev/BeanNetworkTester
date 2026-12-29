"""Command-line mode (always English) and the GUI/CLI entry-point dispatcher.

Designed to be driven by CI/CD, which means three promises:

  * **every outcome has its own exit code** (``exitcodes.py``) - a missing
    scenario file or a run that impaired nothing can no longer end green,
  * **channels are separated**: human logs (``[bean] ...``) go to stderr, data
    goes to stdout - as text lines, or as NDJSON with ``--format json``,
  * **the run is deterministic**: ``--duration`` stops at the deadline (not at
    the next report tick), and ``--seed`` makes the whole session reproducible.

``run_cli`` takes its clock and its sleep function as arguments so the report
loop can be unit-tested in milliseconds instead of wall-clock seconds.
"""
import json
import math
import re
import sys
import time

from . import appinfo, capture_backend, clilog, desktop, driver, exitcodes, linuxenv, winenv
from .appinfo import command_name
from .cliargs import CliError, build_arg_parser, config_from_args, fail
from .clilog import CliLog
from . import clicontrol, clisignals, crashlog, mcp, person_helper, window
from .engine import BeanEngine
from .i18n import T
from .paths import is_frozen, user_data_dir
from .repro import REPORT_CONNECTIONS, save_repro_report, session_command
from .scenario import load_scenario_file
from .settings import (apply_settings, build_matchers, save_config_file,
                       setting_expression, warn_at_start)
from .synthetic import SyntheticDivert
from .utils import bytes_to_mb


def _read_scenario(path, log):
    """The scenario file, or SCENARIO(4); what loads but will not act is said.

    One reader for the run and for ``--dry-run``, which carried two copies of
    it - and the warnings (a step setting what a session takes only at START,
    external review P3-12) would otherwise have been said by one of them.
    """
    try:
        scen = load_scenario_file(path)
    except Exception as e:
        fail(exitcodes.SCENARIO, f"scenario error in {path!r}: {e}")
    for warning in scen.warnings:
        log.warn(warning)
    return scen


def apply_config(engine, cfg, log=print):
    apply_settings(engine, cfg["settings"], log)


# -- output helpers ---------------------------------------------------------- #
CONSOLE_CONNECTIONS = 30   # rows --log-conns lists and puts in the summary


def _final_connections(engine, cfg):
    """The ONE snapshot every artefact of a finished run is cut from (None: nobody asks).

    --log-conns lists the newest ``CONSOLE_CONNECTIONS`` flows and puts them in the
    summary; --repro-out keeps ``REPORT_CONNECTIONS``. Each used to take its own
    snapshot: up to three walks of a log that may hold 200 000 rows (~50 ms each,
    performance review W-D9), and three answers a run ended by a fault could let
    drift apart. ``heapq.nlargest(n)`` is ``sorted(...)[:n]``, so a shorter list is
    a prefix of a longer one, ties included - cutting changes no row and no order.
    """
    if cfg["repro_out"]:
        return engine.connections_snapshot(
            limit=max(REPORT_CONNECTIONS, CONSOLE_CONNECTIONS))
    if cfg["log_conns"]:
        return engine.connections_snapshot(limit=CONSOLE_CONNECTIONS)
    return None


def _print_conn_rows(conns, log):
    """List rows already taken. A new name, not ``_print_conns(engine, log)`` with a
    new meaning: a caller still passing the engine now fails loudly."""
    if not conns:
        log.info("No observed connections.")
        return
    log.info(f"Observed connections ({len(conns)}):")
    for c in conns:
        # "-" for traffic that has no ports (ICMP). Those rows exist in the log
        # now, and formatting None with a width spec is a TypeError, not a blank:
        # this line would take the whole --log-conns run down with it.
        r_port = c.get("remote_port")
        l_port = c.get("local_port")
        r_port = "-" if r_port is None else r_port
        l_port = "-" if l_port is None else l_port
        # The ICE token last, and only where there is one (ice.py): a reader of the
        # other fields by position is not moved by it.
        ice = f" ice={c['ice']}" if c.get("ice") else ""
        log.info(f"  {c.get('dir', '?'):3} {c['remote_ip']}:{r_port:<6} "
                 f"local:{l_port:<6} packets={c['packets']:<6} bytes={c['bytes']}{ice}")


def _sample_record(elapsed, down, up, s):
    return dict(event="sample", t=round(elapsed, 1),
                down_kbps=round(down, 1), up_kbps=round(up, 1),
                packets=s["seen"], drop_loss=s["drop_loss"], drop_syn=s["drop_syn"],
                drop_nat=s["drop_nat"], drop_nat_filter=s.get("drop_nat_filter", 0),
                drop_rst=s["drop_rst"], rst_sent=s["rst_sent"],
                drop_lan=s["drop_lan"],
                drop_internet_only=s["drop_internet_only"],
                drop_block=s["drop_block"],
                drop_mtu=s["drop_mtu"], drop_flap=s["drop_flap"],
                flap_held=s.get("flap_held", 0),
                corrupted=s["corrupted"],
                duplicated=s["duplicated"], drop_overflow=s["drop_overflow"],
                drop_rate=s["drop_rate"],
                queue=s["queue"])


def _sample_text(elapsed, down, up, s):
    return (f"[{elapsed:6.1f}s] down={down:7.1f} up={up:7.1f} KB/s | "
            f"pkts={s['seen']} loss={s['drop_loss']} syn={s['drop_syn']} "
            f"nat={s['drop_nat']} natf={s.get('drop_nat_filter', 0)} "
            f"rst={s['drop_rst']}/{s['rst_sent']} "
            f"lan={s['drop_lan']} localnet={s['drop_internet_only']} "
            f"block={s['drop_block']} mtu={s['drop_mtu']} flap={s['drop_flap']} "
            f"corrupt={s['corrupted']} "
            f"rate={s['drop_rate']} queue={s['queue']}")


def _emit_summary(log, record, lines):
    """The result: NDJSON object on stdout, or the classic ``[bean]`` lines."""
    if log.fmt == clilog.JSON:
        log.data(record, "")
    else:
        for line in lines:
            log.info(line)


def _emit_start(log, engine, cfg):
    """NDJSON only: the first record of a session, written once the capture is open.

    A program that drives this one (the test helpers) waits for it before it sends
    the traffic it wants impaired. The human "Running" line on stderr says the same
    in text mode, so text mode gets nothing here: stdout is for data. Additive to
    the NDJSON schema - a consumer that switches on ``event`` is not moved by it.
    """
    if log.fmt == clilog.JSON:
        log.data(dict(event="start", version=appinfo.__version__,
                      seed=engine.effective_seed(), simulate=bool(cfg["simulate"]),
                      duration_s=cfg["duration"]), "")


def _log_effective_settings(log, cfg):
    log.debug("effective settings: "
              + json.dumps(cfg["settings"], sort_keys=True, ensure_ascii=False))
    log.debug(f"WinDivert filter: {cfg['filter']}")
    try:
        for key, matcher in build_matchers(cfg["settings"]).items():
            if not matcher.is_empty:
                log.debug(f"matcher {key}: {matcher.describe()}")
    except ValueError as _exc:
        crashlog.note(_exc, "cli")


# -- sub-commands (they never touch the driver) -------------------------------- #
def _run_license(log):
    """Print the licence and what we ship with it.

    The LGPL obligation is towards the person holding the BINARY, who has no
    repository to browse. So the binary itself must be able to say: here is the
    licence, here are the components, here are their versions, here is where their
    source lives. Machine-readable under ``--format json``, because a corporate
    licence audit is a script more often than a person.
    """
    from . import legal
    rows = legal.component_rows()
    log.data(dict(event="license",
                  license=appinfo.LICENSE_NAME,
                  copyright=appinfo.COPYRIGHT,
                  telemetry=False,
                  components=[dict(name=n, version=v, license=lic, source=url)
                              for n, v, lic, url in rows]),
             legal.cli_report())
    return exitcodes.OK


def _run_desktop(log, install):
    """``--install-desktop`` / ``--remove-desktop``: the Linux package's menu entry
    (``desktop.py``). Not here (not the package, root): 1; not written: 5."""
    from . import desktop
    reason = desktop.why_not()
    if reason:
        fail(exitcodes.RUNTIME, reason)
    path, error = desktop.install() if install else desktop.remove()
    if error:
        fail(exitcodes.IO, error)
    if install:
        log.info(f"Added to the applications menu: {path}")
        log.info(f"It starts {sys.executable}. After moving this folder, run "
                 "--install-desktop again from its new place.")
    elif path:
        log.info(f"Removed the menu entry: {path}")
    else:
        log.info("There was no menu entry to remove.")
    return exitcodes.OK


def _run_doctor(log):
    ok, checks = driver.doctor()
    # Where the user's own files are is an environment fact like the rest of this
    # report, and it is the only one a person cannot look up: the folder follows
    # the ACCOUNT the program runs as, so it moves when the same person starts it
    # elevated onto another account. Not a check - it has no pass or fail - so it
    # is a line of its own rather than a made-up state in the status column.
    where = user_data_dir()
    if log.fmt == clilog.JSON:
        log.data(dict(event="doctor", ok=ok, data_dir=where,
                      checks=[dict(check=c, state=st, detail=d) for c, st, d in checks]), "")
    else:
        for line in driver.format_doctor(checks, where):
            log.data(dict(), line)
    return exitcodes.OK if ok else exitcodes.RUNTIME


def _run_cleanup(log):
    for line in driver.cleanup_driver():
        log.info(line)
    return exitcodes.OK


# -- the session ---------------------------------------------------------------- #
_targeting_state = clicontrol.targeting_state


def _say_target_change(engine, log, verdict):
    """Say it when the target's verdict changed; returns the verdict as it is now."""
    state = _targeting_state(engine)
    if state is not None and verdict is not None and state[0] != verdict[0]:
        if state[0]:
            log.info(f"the process target matches again: {state[1]}")
        else:
            # "matched" means a matching process OWNS A SOCKET (see
            # ProcessTargeting.matched): an idle target that is still running
            # lands here too, and its next connection brings it back above.
            log.warn("the process target no longer matches any process with a "
                     "connection open - nothing is being impaired until one opens")
    return state


def _next_tick(t0, interval, now):
    """The first report time after ``now`` on the grid ``t0 + k * interval``.

    COMPUTED, not stepped. ``next += interval`` until it passed ``now`` never
    ended when the interval was below the resolution of the clock: 1e-300 added
    to a monotonic clock near 5e5 is lost to rounding, so the run spun in that
    loop forever - the engine already stopped by its own deadline, and no summary
    (external review P3-18). An interval that fine, or a grid too long to step on
    exactly, reports on every pass instead, and the deadline still ends the run.
    Ticks missed while a report ran late are skipped, not caught up. The 1e-9 is
    the report condition's own tolerance: a report taken just before its tick
    counts as that tick's.
    """
    ticks = (now + 1e-9 - t0) / interval
    if ticks < 2 ** 52:
        nxt = t0 + (math.floor(ticks) + 1) * interval
        if nxt > now:
            return nxt
    return now


# The longest the report loop sleeps at a time. The end of a scenario, the engine
# stopping itself (a fault, the watchdog) and a Ctrl+Break - whose handler runs
# only between two bytecodes, and a sleep is one - are all noticed within this,
# instead of at the next report, up to --interval later (external review P2-21).
# Measured before: a scenario that ended after 1 s ran to 6.0 s at --interval 6,
# and Ctrl+Break took 6.1 s at --interval 8.
POLL_S = 0.25


def _report_loop(engine, cfg, log, sleep, clock, t0):
    """Report every ``interval`` and stop exactly at the deadline.

    The old loop slept a whole interval and only then looked at the clock, so
    ``--duration 3 --interval 2`` actually ran 4 s and ``--duration 1
    --interval 5`` ran 5 s. Now the sleep is clipped to whichever comes first,
    and to ``POLL_S``.
    """
    duration, interval = cfg["duration"], cfg["interval"]
    deadline = (t0 + duration) if duration > 0 else None
    next_report = t0 + interval
    prev, prev_t = engine.stats_snapshot(), t0
    # The verdict as it stands at the start; apply_settings has already logged
    # it. From here only CHANGES are reported. A target that dies mid-run was
    # invisible from the CLI: the run kept going, impaired nothing and exited 0,
    # which is exactly the "nothing broke" / "everything held up" confusion this
    # tool shouts about in the GUI. MEASURED 2026-07-28: targeting a PID, then
    # restarting that process, left 5 of 5 fresh connections untouched and the
    # only targeting line in the whole run was the one printed at start.
    # Sampled, not continuous: a verdict that flips and flips back between two
    # reports is not seen, and that is the honest limit of polling here. Asked at
    # each REPORT, not at each pass of the loop: the passes became four a second
    # (POLL_S), and a target that flaps would have filled the log.
    verdict = _targeting_state(engine)
    while True:
        now = clock()
        wake = next_report if deadline is None else min(next_report, deadline)
        if next_report <= prev_t:
            # The grid cannot advance (an interval finer than the clock, see
            # _next_tick), so every pass reports - and still naps for the interval,
            # which the OS rounds up to its shortest sleep (~0.53 ms on Windows,
            # the same as for 1e-4). MEASURED 2026-10-01, real capture of ~8 000
            # packets/s: passes with no nap at all (about 43 000 reports a second)
            # left 13 000 of 16 000 packets captured, --interval 1e-4 and 1 about
            # 15 700; sleep(0), which returns at once, did not help.
            sleep(min(interval, POLL_S))
        elif wake > now:
            sleep(min(wake - now, POLL_S))
        now = clock()
        if now >= next_report - 1e-9:
            s = engine.stats_snapshot()
            dt = max(1e-3, now - prev_t)
            down = (s["bytes_in"] - prev["bytes_in"]) / 1024.0 / dt
            up = (s["bytes_out"] - prev["bytes_out"]) / 1024.0 / dt
            elapsed = now - t0
            log.sample(_sample_record(elapsed, down, up, s),
                       _sample_text(elapsed, down, up, s))
            log.debug(f"queue={s['queue']} peak_queue={s['peak_queue']} "
                      f"overflow={s['drop_overflow']} duplicated={s['duplicated']}")
            prev, prev_t = s, now
            next_report = _next_tick(t0, interval, now)
            verdict = _say_target_change(engine, log, verdict)
        if deadline is not None and now >= deadline - 1e-9:
            return "duration"
        control = cfg.get("control")
        if control is not None:             # --mcp-session: the assistant's commands
            control.serve(engine, cfg, log, _targeting_state)
        ended = _ended_without_the_clock(engine, cfg, log)
        if ended:
            return ended


def _ended_without_the_clock(engine, cfg, log):
    """The endings of a session that are not its deadline, or None while it runs on."""
    # The program that started this run closed our standard input, or died
    # (--stop-on-stdin-close). A normal end: the summary is written and the exit
    # code is whatever the run earned.
    watch = cfg.get("stdin_watch")
    if watch is not None and watch.closed.is_set():
        log.info("Standard input closed - stopping.")
        return "stdin"
    # A scenario's timeline is an ending too, and without --duration it is the
    # ONLY one the run has. It used to be nobody's: the runner thread ended,
    # logged "Scenario finished." and left the session going forever - a CI
    # job that hangs to its timeout, with no summary and (on a real run) the
    # driver still loaded. Asked of the runner rather than derived from
    # `scen.duration` here, so the tail past the last step stays in one place.
    if cfg.get("stop_on_scenario") and engine.scenario_finished():
        return "scenario_done"
    if not engine.is_running():         # the engine's own watchdog stopped it
        return engine.stop_reason or "fault"
    return None


def _plan_the_end_of_the_scenario(log, cfg, scen, engine):
    """Decide whether the scenario's own end may stop this run, and say so.

    ``--duration`` is the user speaking and always wins; this only fills the gap
    where there is no deadline at all. A scenario can end the run when it has a
    timeline to run out of - which a looping one never does, and a single-step
    one does not have (``Scenario.duration`` is the ``at`` of the last step, so
    one step at 0 is duration 0 and would end the session inside a tenth of a
    second: settings, not a timeline).

    Where the run therefore cannot end by itself, that is said out loud. It has
    always been true and was never mentioned - the log said "Running. Ctrl+C to
    stop." and left the reader to discover the rest at the job timeout.
    """
    if cfg["duration"]:
        return
    if not callable(getattr(engine, "scenario_finished", None)):
        # An injected engine (public seam) may be a double that predates this
        # call. Falling back is right - crashing somebody's harness is not - but
        # falling back SILENTLY would quietly restore the hang.
        why = "this engine cannot report when a scenario ends"
    elif scen.loop:
        why = "it repeats"
    elif not scen.duration:
        why = "it has a single step, so there is no timeline"
    else:
        cfg["stop_on_scenario"] = True
        log.info(f"No --duration: this run will stop when the scenario ends "
                 f"(about {scen.duration:g}s).")
        return
    log.warn(f"this scenario will not stop the run on its own ({why}) and there "
             f"is no --duration, so the session keeps going until you stop it.")


def _run_session(cfg, log, sleep, clock, engine):
    """The CLI session, in three phases: open, drive, report.

    Split out of one 133-line function on 2026-09-06. The phases are not a
    tidying: each one has a different failure contract. ``_open_session`` may
    only fail through ``fail`` (nothing has been touched yet, so an exit is
    free), ``_drive_session`` must turn ANY failure into a coded exit because
    the driver is open and the engine has to be stopped, and
    ``_report_session`` can still turn a successful run into a failing one.

    One guard spans the first two phases: whatever leaves them early leaves the
    engine STOPPED. A signal or a Ctrl+C that landed after ``engine.start``
    returned and before the loop's own ``finally`` left the engine running when
    ``run_cli`` unloaded the driver - which fails under our own open handle, so
    the driver stayed loaded (external review P2-24, NOWE-5b-1). Stopping an
    engine that never started is free and silent.

    Nobody waits for the console while the engine may be running (``clilog.py``), and
    the report follows once the last line of the session is out.
    """
    engine = engine or BeanEngine(log_fn=log.info)
    with log.in_background():
        try:
            scen = _open_session(cfg, log, engine)
            code, stop_reason, t0 = _drive_session(engine, cfg, log, sleep, clock, scen)
        except BaseException:
            # A signal can land on the gate close itself (see run_cli), and the
            # engine is stopped whatever that call raised.
            try:
                clisignals.close_gate()
            finally:
                engine.stop()
            raise
    return _report_session(engine, cfg, log, clock, code, stop_reason, t0)


def _open_session(cfg, log, engine):
    """Everything that can fail BEFORE a single packet is touched.

    Returns the scenario, or None. The order inside is the point of the phase:
    the admin check, the unbounded-impairment warning and the scenario file are
    all knowable without the driver, and each of them used to be discovered
    later - the run opened the divert, said "Start.", impaired live traffic and
    only then reported that the scenario file was broken.
    """
    if cfg["simulate"] and cfg["settings"].get("target"):
        log.warn("--target is ignored in --simulate mode.")
        cfg["settings"]["target"] = ""

    if cfg.get("stop_on_stdin_close"):
        try:
            cfg["stdin_watch"] = clicontrol.StdinWatch(cfg.get("stdin"))
        except ValueError as e:
            fail(exitcodes.USAGE, str(e))
        cfg["stdin_watch"].start()

    if not cfg["simulate"] and not winenv.is_admin():
        fail(exitcodes.PERMISSION,
              "Administrator rights are required to open WinDivert. "
              "Run this from an elevated shell (or use --simulate).")

    seed = cfg["settings"].get("seed", -1)
    seed_val = None if seed in (None, -1, "") else int(seed)
    engine.set_seed(seed_val)
    apply_config(engine, cfg, log.info)
    _log_effective_settings(log, cfg)

    divert = SyntheticDivert(seed=seed_val) if cfg["simulate"] else None
    if cfg["simulate"]:
        log.info("SIMULATION mode (synthetic traffic, no capture driver).")

    # Said BEFORE the divert opens, while stopping still costs nothing. This is
    # the mode our own documentation calls the most dangerous, and until now the
    # tool started it in silence: measured, `--lat 5` alone impaired 11 844
    # packets of a live machine for 202 s before anyone noticed. A
    # warning, not a refusal - refusing would break every pipeline that already
    # runs this way. Nothing to warn about in --simulate: there is no real traffic.
    if not cfg["simulate"]:
        warn_at_start(cfg["settings"], log.warn)

    # Loaded BEFORE the capture starts, exactly like --dry-run does it. A scenario
    # file that cannot be read is knowable without touching the driver, and the
    # old order proved it: the run opened the divert, printed "Start.", impaired
    # traffic and only then said the file was broken. Failures from RUNNING the
    # scenario still land below, where the session can report them properly.
    # A session an AI assistant started brings its scenario as content, never a path.
    scen = cfg.get("scenario_object")
    if scen is None and cfg["scenario"]:
        scen = _read_scenario(cfg["scenario"], log)

    try:
        log.debug("opening the divert...")
        engine.start(cfg["filter"], divert=divert, duration=cfg["duration"],
                     narrow=bool(cfg["settings"].get("narrow_filter")))
    except ImportError:
        fail(exitcodes.RUNTIME,
              "pydivert is missing. Install it:  pip install pydivert  (or use --simulate)")
    except Exception as e:
        # Same advice the window gives, from the same table (driver.py), because a
        # driver that will not open is not a GUI problem - and the console used to
        # print the raw Win32 error with nothing to do about it. Elevation is known
        # here for certain: a non-elevated run never reaches this line (it fails
        # above with PERMISSION), so the hint can only be about the driver itself.
        # On Linux nothing is checked beforehand: eBPFDivert answers an
        # unprivileged open with EPERM/EACCES before anything is captured, and that
        # answer earns the same exit a Windows run without elevation gets above -
        # root that a container started without the capabilities too.
        backend = capture_backend.current()
        if backend.is_permission_error(e):
            fail(exitcodes.PERMISSION, f"cannot start the capture: {e}\n"
                  + T(backend.open_failure_hint(e)))
        hint = backend.open_failure_hint(e, elevated=True)
        fail(exitcodes.RUNTIME, f"cannot start the capture: {e}"
              + (f"\n{T(hint)}" if hint else ""))

    # Asked for and got it, or asked for and did NOT: both have to be said. A user
    # who turned this on wanted the throughput, and silently falling back to the
    # wide filter would leave them believing they had it. The fallback is not a
    # fault - a wildcard or re: destination simply cannot be expressed in the
    # driver's language, and capturing everything is the safe answer.
    if cfg["settings"].get("narrow_filter"):
        info = engine.session_info()
        if info.get("narrowed"):
            log.info("Driver filter narrowed to the destination - statistics and "
                     "connections now cover that traffic only.")
            log.debug(f"effective driver filter: {info.get('filter')}")
        else:
            log.warn("--narrow-filter had no effect: the destination could not be "
                     "expressed as a driver filter (a wildcard or re: pattern, or "
                     "no destination set). Capturing everything, as usual.")

    return scen


def _arm_scenario(engine, cfg, log, scen):
    """Start the scenario on the running session; False (and said) when it fails."""
    try:
        scen.loop = scen.loop or cfg["loop"]
        engine.start_scenario(scen, cfg["settings"], log=log.info)
        log.debug(f"scenario: {len(scen.steps)} steps, "
                  f"{scen.duration:.0f}s, loop={scen.loop}")
        _plan_the_end_of_the_scenario(log, cfg, scen, engine)
    except Exception as e:                     # a broken scenario is a failed run
        log.error(f"scenario error: {e}")
        return False
    return True


def _drive_session(engine, cfg, log, sleep, clock, scen):
    """Run the session to its end, whatever ends it.

    Returns ``(code, stop_reason, t0)``. ``t0`` is started HERE rather than by
    the caller and handed back with the result: the clock has to start after the
    scenario has been armed and before the loop, and moving it either way
    changes the elapsed time every summary reports.

    Every exit from the loop is a CODED exit (convention 18), including the
    unforeseen one - that is why the broad handler sits here, where the engine
    is still alive and its counters still readable, rather than at the top of
    ``run_cli`` where the run could only hand back a truncated NDJSON file.

    Arming the scenario is INSIDE the try. It stood before it, so a Ctrl+C or a
    signal while the scenario started left this function with the engine running
    and no summary (external review NOWE-5b-1); now it is an interrupted run like
    any other, with its summary.
    """
    cfg["stop_on_scenario"] = False
    code = exitcodes.OK
    stop_reason = "user"
    t0 = clock()
    try:
        armed = scen is None or _arm_scenario(engine, cfg, log, scen)
        t0 = clock()
        if armed:
            _emit_start(log, engine, cfg)
            limit = f", stopping after {cfg['duration']:g}s" if cfg["duration"] else ""
            log.info(f"Running{limit}. Ctrl+C to stop.")
            stop_reason = _report_loop(engine, cfg, log, sleep, clock, t0)
        else:
            code, stop_reason = exitcodes.SCENARIO, "scenario_error"
    except KeyboardInterrupt:
        log.warn("Interrupted (Ctrl+C).")
        code, stop_reason = exitcodes.INTERRUPTED, "interrupted"
    except clisignals.Terminated as exc:
        log.warn(f"Terminated ({exc.label}).")
        code, stop_reason = exitcodes.TERMINATED, "terminated"
    except Exception as exc:
        # Anything unforeseen in the session is STILL a coded exit (the CI
        # contract, convention 18). It used to escape run_cli outright: a
        # traceback on stderr, no summary record at all, and CPython's own
        # exit 1 - the same number as RUNTIME, so a job could not tell an
        # unhandled bug from a driver that would not open.
        # Caught HERE and not only at the top of run_cli because at this
        # point the engine is alive and the counters are readable, so the
        # run can still hand back a complete summary instead of a truncated
        # NDJSON file. CliError is a SystemExit and passes straight through
        # to its own handler, as before.
        crashlog.record(exc, "cli")
        log.error(f"unexpected failure in the session: "
                  f"{type(exc).__name__}: {exc}")
        code, stop_reason = exitcodes.RUNTIME, "fault"
    finally:
        clisignals.close_gate()        # the run is ending: see clisignals.install
        engine.stop()

    if engine.fault and code == exitcodes.OK:
        # A right the system refused mid-session (Linux: no CAP_NET_RAW, so every
        # packet is refused) is the missing right exit 7 names: a job tells it from
        # a driver that failed.
        code = exitcodes.PERMISSION if engine.fault_rights_missing else exitcodes.RUNTIME
        stop_reason = "fault"
    return code, stop_reason, t0


_CALL_PART_NAMES = (("call_checks", "checks"), ("call_turn_control", "TURN control"),
                    ("call_media", "media"))


def _targeting_names(settings):
    """What narrows the impairments, one phrase each, for the end-of-run lines.

    Everything ``decide()`` steps 1 and 2 can leave a packet out by: the process
    target, the destination (its addresses and ports, and the IPv4 / IPv6 switches
    of the same card, which leave packets out the same way), the parts of a call
    and the payload size. Empty when none is set - and then every packet is in
    scope, so "caught nothing" cannot be true.
    """
    g = settings.get
    names = []
    target = str(g("target") or "").strip()
    if target:
        names.append(f"process target {target!r}")
    if (setting_expression("dst_ip", g("dst_ip")) or setting_expression("dst_port", g("dst_port"))
            or g("ipv4_only") or g("ipv6_only")):
        names.append("destination targeting")
    parts = [name for key, name in _CALL_PART_NAMES if g(key)]
    if parts:
        names.append("call targeting: " + ", ".join(parts))
    sizes = [f"{name} {text}" for name, text in (
        ("UDP", setting_expression("payload_udp", g("payload_udp"))),
        ("TCP", setting_expression("payload_tcp", g("payload_tcp")))) if text]
    if sizes:
        names.append("payload size targeting: " + ", ".join(sizes))
    return names


def _report_session(engine, cfg, log, clock, code, stop_reason, t0):
    """Turn a finished session into its artefacts, and into the exit code.

    Returns the final code, which is not the one it was given: an unwritable
    repro report and a run that captured less than ``--min-packets`` are both
    failures discovered after the traffic stopped.
    """
    stats = engine.stats_snapshot()
    elapsed = round(clock() - t0, 1)
    eff = engine.effective_seed()
    # The same function the report uses, so the console line and the report of one
    # run cannot disagree: `--simulate` and the scenario come from the engine.
    repro = session_command(engine, cfg["settings"]) if eff is not None else None

    conns = _final_connections(engine, cfg)
    if cfg["log_conns"] and log.fmt == clilog.TEXT:
        _print_conn_rows(conns[:CONSOLE_CONNECTIONS], log)

    report_path = None
    if cfg["repro_out"]:
        try:
            save_repro_report(cfg["repro_out"], engine, cfg["settings"],
                              connections=conns)
            report_path = cfg["repro_out"]
            log.info(f"Repro report saved: {cfg['repro_out']}")
        except OSError as e:                    # an unwritable artifact IS a failure
            log.error(f"cannot save the repro report {cfg['repro_out']!r}: {e}")
            if code == exitcodes.OK:
                code = exitcodes.IO

    if cfg["min_packets"] and stats["seen"] < cfg["min_packets"] and code == exitcodes.OK:
        log.error(f"only {stats['seen']} packet(s) captured, expected at least "
                  f"{cfg['min_packets']} - the traffic filter matched nothing?")
        code = exitcodes.ASSERTION

    # --min-packets guards the CAPTURE FILTER (`seen`); this guards the TARGET.
    # They are different failures: traffic can flow all run while the targeted
    # process never matches, and the run then impairs nothing and still exits 0.
    # Only when there WAS traffic - with `seen` at 0 the filter is the story and
    # --min-packets is the flag that tells it, so saying both would point at the
    # wrong thing. Not an assertion: a target with no traffic of its own is a
    # legitimate run, and turning that into a failure would break the exit-code
    # contract for everyone already running one.
    # Every targeting, not only the process: a destination nobody talks to and a
    # call scope that meets no call impair nothing just as silently. Limited the
    # same way for all of them: the counters cover the whole run, so a scenario
    # that sets a target only in a later step is judged by its whole session.
    names = _targeting_names(cfg["settings"])
    scoped = stats.get("scoped_seen", 0)
    if names and stats["seen"] and not scoped:
        log.warn(f"the targeting caught nothing ({'; '.join(names)}): 0 of "
                 f"{stats['seen']} captured packets were in scope, so this run "
                 f"impaired nothing")

    down_mb, up_mb = bytes_to_mb(stats["bytes_in"]), bytes_to_mb(stats["bytes_out"])
    # ADDITIVE to the NDJSON schema, and load-bearing: with the filter narrowed,
    # `packets` below no longer counts every packet on the machine, so two reports
    # with the same key can describe two different worlds. A consumer must be able
    # to tell them apart without being told out of band.
    session = engine.session_info() if hasattr(engine, "session_info") else {}
    record = dict(event="summary", exit_code=code, exit_name=exitcodes.name_of(code),
                  stop_reason=stop_reason, seed=eff, elapsed_s=elapsed,
                  capture_narrowed=bool(session.get("narrowed")),
                  duration_s=cfg["duration"], packets=stats["seen"],
                  downloaded_mb=down_mb, uploaded_mb=up_mb,
                  total_mb=round(down_mb + up_mb, 2), counters=stats,
                  fault=engine.fault, repro_command=repro, repro_report=report_path)
    if cfg["log_conns"]:
        record["connections"] = conns[:CONSOLE_CONNECTIONS]
    lines = [f"Data usage: downloaded {down_mb} MB, uploaded {up_mb} MB, "
             f"total {round(down_mb + up_mb, 2)} MB."]
    if names:
        # Text channel only: the JSON summary already carries `scoped_seen` in
        # `counters`, and the NDJSON schema is a frozen contract (see "Public
        # contracts"). A human reading the text run had no way to see how much
        # of the captured traffic the targeting actually accounted for.
        lines.append(f"In scope: {scoped} of {stats['seen']} captured packets "
                     f"({'; '.join(names)}).")
    if eff is not None:
        lines += [f"Session seed: {eff}", f"Reproduce: {repro}"]
    lines.append(f"Finished: {exitcodes.name_of(code).lower()} "
                 f"(exit {code}, reason={stop_reason}).")
    if cfg.get("control") is not None:
        cfg["control"].finish(engine, cfg, log, conns)
    _emit_summary(log, record, lines)
    return code


def _control_config(args, log, stdin):
    """``--mcp-session``'s configuration: the settings and the scenario from the
    first line on standard input, which goes on carrying the commands
    (``clicontrol.py``)."""
    try:
        channel, base, scen = clicontrol.open_request(args, stdin)
    except clicontrol.Refused as e:
        fail(e.code, str(e))
    cfg = config_from_args(args, base=base)
    for warning in scen.warnings if scen is not None else ():
        log.warn(warning)
    cfg.update(control=channel, stdin_watch=channel, scenario_object=scen)
    return cfg


def _run_command(args, log, sleep, clock, engine, stdin=None, control=False):
    """Do what the command line asked for; returns the exit code.

    Split out of ``run_cli`` so that one ``try`` there can close the signal gate
    before ``run_cli`` reports anything. Fails through ``fail``, like the rest
    of the CLI. ``stdin`` is what ``--stop-on-stdin-close`` watches. ``control``:
    the run is a session an AI assistant started (``--mcp-session``).
    """
    # --gui reaching the CLI runner means it was combined with something else:
    # main() sends a bare --gui straight to the GUI. It used to be accepted and
    # then ignored, so `--gui --loss 30 --duration 600` promised a window and
    # instead ran a headless ten-minute impairment - no window, no STOP button,
    # on a tool whose whole job is to break the user's own network.
    if args.gui:
        fail(exitcodes.USAGE,
              "--gui cannot be combined with other options: it opens the GUI, "
              "which has its own controls. Launch the GUI with no arguments, or "
              "drop --gui to run these settings from the command line.")
    # The same for --mcp: main() serves a bare --mcp, so here it came with
    # something else, and an assistant's settings never arrive as flags.
    if args.mcp:
        fail(exitcodes.USAGE,
              f"{mcp.FLAG} cannot be combined with other options: an AI assistant app "
              f"starts this program with {mcp.FLAG} alone and sends everything else "
              "as requests.")
    if control:
        return _run_session(_control_config(args, log, stdin), log, sleep, clock, engine)
    if args.license:
        return _run_license(log)
    if args.install_desktop or args.remove_desktop:
        return _run_desktop(log, args.install_desktop)
    if args.doctor:
        return _run_doctor(log)
    if args.cleanup_driver:
        return _run_cleanup(log)

    cfg = config_from_args(args)
    cfg["stdin"] = stdin

    if args.print_config:
        log.data(dict(event="config", settings=cfg["settings"]),
                 json.dumps(cfg["settings"], indent=2, sort_keys=True))
        return exitcodes.OK
    if cfg["save_config"]:
        try:
            save_config_file(cfg["save_config"], cfg["settings"])
        except OSError as e:
            fail(exitcodes.IO,
                  f"cannot save the config file {cfg['save_config']!r}: {e}")
        log.info(f"Saved settings to {cfg['save_config']}")
        return exitcodes.OK
    if args.dry_run:
        # What this gate checks is the CONFIGURATION: every value, every
        # expression, the schedule, and the scenario file. What it does NOT
        # check is the MACHINE - it never asks about Administrator rights or
        # about pydivert, so on a box without them it answers OK about a
        # command that will exit PERMISSION(7) or RUNTIME(1). That is on
        # purpose: validating a config on a build agent and running it on
        # another machine is a normal thing to do, and widening the check
        # would break it. The success line names --doctor for the other half,
        # so the pair answers the question this one alone cannot.
        #
        # The scenario is part of the configuration and used to be loaded
        # only once the session started, so --dry-run reported "Configuration
        # is valid" about a file it had never opened: a truncated, empty or
        # non-object scenario passed the check with exit OK and then failed
        # the real run with SCENARIO(4).
        if cfg["scenario"]:
            scen = _read_scenario(cfg["scenario"], log)
            log.debug(f"scenario: {len(scen.steps)} steps, "
                      f"{scen.duration:.0f}s, loop={scen.loop or cfg['loop']}")
        _log_effective_settings(log, cfg)
        # A preview that stays quiet about the dangerous shape is a preview
        # that misleads: "Configuration is valid" is about each value, and the
        # warning is about the SHAPE - impairment armed, nothing aimed at,
        # nothing to end it. This is the cheapest place a user can find that
        # out, since --dry-run touches neither the driver nor the traffic.
        if not cfg["simulate"]:
            warn_at_start(cfg["settings"], log.warn)
        log.info("Configuration is valid (--dry-run: nothing was started). "
                 "This checks the settings, not the machine - run --doctor "
                 "for the rights and the capture driver a session needs.")
        return exitcodes.OK

    return _run_session(cfg, log, sleep, clock, engine)


def run_cli(argv=None, sleep=time.sleep, clock=time.monotonic, engine=None,
            out=None, err=None, stdin=None, control=False):
    """Run the CLI. Returns the process exit code (see ``exitcodes``).

    ``control``: a session for an AI assistant (``--mcp-session``, ``clicontrol``):
    its settings and commands arrive on ``stdin`` and every answer is NDJSON."""
    # ``stdin``: the stream --stop-on-stdin-close watches - the process's own
    # standard input unless a caller hands in another one.
    # CLI is always English (regardless of the system language).
    from .i18n import set_language
    set_language("en")

    args = build_arg_parser().parse_args(argv)
    if control:
        args.format = clilog.JSON
        if err is None and hasattr(sys.stderr, "reconfigure"):
            # The server reads these lines as UTF-8, whatever the console's code page.
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    log = CliLog(level=clilog.level_from_args(args.quiet, args.verbose, args.log_level),
                 # A session for an assistant refuses --log-file: nothing opens it first.
                 fmt=args.format, log_file=None if control else args.log_file,
                 samples=not args.quiet,
                 out=out, err=err)
    previous_signals = {}
    try:
        try:
            # Inside the try, and the gate opens last: a signal while the handlers
            # were installed escaped as a traceback, or was dropped (see above).
            clisignals.install(previous_signals)
            return _run_command(args, log, sleep, clock, engine,
                                sys.stdin if stdin is None else stdin, control)
        finally:
            # Closed HERE, before any handler below reports and before anything
            # is released. A signal that lands on the way out - CPython runs a
            # pending handler when a function is entered, this one included - is
            # then still caught below: 143, with the whole cleanup. Closed only in
            # the outer finally, it escaped run_cli as a traceback and skipped the
            # driver release, log.close() and the restore, and an error being
            # reported could be cut short the same way (review of #237).
            clisignals.close_gate()
    except CliError as e:
        log.error(f"error: {e.message}")
        return e.code
    except KeyboardInterrupt:
        log.warn("Interrupted (Ctrl+C).")
        return exitcodes.INTERRUPTED
    except clisignals.Terminated as exc:
        log.warn(f"Terminated ({exc.label}).")
        return exitcodes.TERMINATED
    except Exception as exc:
        # Last resort. The session has its own handler (which can still emit a
        # summary); this one covers everything outside it - loading a config,
        # building the result, a bug in this module - where there is nothing
        # left to report. The promise it keeps is the narrow one from the class
        # docstring above: an exit CODE, never a raw traceback.
        crashlog.record(exc, "cli")
        # Worded to name its PHASE. A fault in something the summary also needs
        # (the counters, say) trips the session handler first and then this one,
        # and two identical "unexpected failure" lines read like two separate
        # bugs instead of one fault and the report it took down with it. "Outside"
        # and not "while finishing": this handler also catches what fails BEFORE
        # the session - loading the settings, starting the engine - and said
        # "finishing" about a run that never began (external review NOWE-3-5).
        log.error(f"unexpected failure outside the session: "
                  f"{type(exc).__name__}: {exc}")
        return exitcodes.RUNTIME
    finally:
        # Unload the driver we loaded. A --simulate run never touched one, so this
        # is free where it does not matter; where it does, it is what makes the
        # tool's own directory deletable right after the process exits (the kernel
        # keeps WinDivert64.sys open - and locks the folder - while it is loaded).
        # No signal can cut this short: the gate closed above.
        try:
            for line in driver.release_on_exit():
                log.debug(line)
            log.close()
        finally:
            # After the unloading, which a restored SIGTERM could cut short again,
            # and even when a second Ctrl+C did.
            clisignals.restore(previous_signals)


def _run_gui(argv, relaunched=False):
    """GUI mode from the same (console-subsystem) binary - see winenv.py."""
    if winenv.is_windows() and not winenv.is_admin() and not relaunched:
        # capture needs an elevated token; ask for it before Tk exists. If the
        # user says no we keep going: the GUI still opens (and explains why a
        # session cannot start), it just cannot capture. The copy started by
        # elevate_self never asks again, admin or not (see winenv.UAC_RELAUNCH).
        if winenv.elevate_self(argv):
            return exitcodes.OK               # the elevated copy took over
    elif linuxenv.wants_root():
        # The same question through polkit, and the copy's exit code back; None =
        # it did not run (dismissed, no agent), so the window opens here without
        # root (see linuxenv.py).
        code = linuxenv.ask_for_root(argv)
        if code is not None:
            return code
    linuxenv.take_desktop(switches=(window.SWITCH,))    # in the copy pkexec started: the person's screen
    if is_frozen():
        winenv.detach_console()               # no black window behind the GUI
    # Arm hard-crash capture for the GUI too, not only for a real capture session
    # (engine.start does that). A Tk process can die at the C level without any
    # Python frame - measured: an access violation inside `tkinter mainloop` with
    # nothing above it - and until this line such a crash was recorded NOWHERE
    # unless the same process happened to have started a session earlier. See
    # crashlog.arm_native for what this costs.
    #
    # BEFORE the import, not after: importing Tk is itself a native surface, and a
    # machine without tkinter simply exits cleanly below, at which point the atexit
    # `_cleanup_native` removes the empty file and the directory again. Arming after
    # the import would also make the guard for this line untestable anywhere Tk is
    # missing, i.e. green here and vacuous on the Linux runner.
    crashlog.arm_native()
    root = None
    try:
        if window.wanted():
            return window.run()
        import tkinter as tk

        from .gui import App
        winenv.set_dpi_awareness()            # before the Tk root exists
        # The class the Linux menu entry names (StartupWMClass): Tk's default "Tk"
        # matches no entry, and GNOME shows such a window as a program of its own.
        root = tk.Tk(className=desktop.WINDOW_CLASS)
        App(root)
    except Exception as exc:
        # A copy pkexec started whose Tk cannot start (the person's display out of its
        # reach) answers NO_WINDOW: the person's process then opens the window. Not a
        # failure, so no crash report: until 2026-11-04 this went through
        # _window_did_not_open first, which said "The window could not open" and left
        # a crash report in the person's data folder a moment before the window
        # opened (measured by the `linux_pkexec` rig's no_window case). The line names
        # no cause on purpose: a Tk that cannot start for any OTHER reason fails the
        # same way in the person's process, which then reports it as theirs.
        if root is None and type(exc).__name__ in _NO_SCREEN and linuxenv.started_by_pkexec():
            print("The window could not open as administrator: it opens without "
                  "administrator rights", file=sys.stderr)
            return linuxenv.NO_WINDOW
        return _window_did_not_open(exc)
    root.mainloop()
    return exitcodes.OK


# What the two toolkits raise when there is no screen to open a window on.
_NO_SCREEN = ("TclError", "NoScreen")

# The modules whose absence means "this Python has no toolkit", not "this program broke".
_NO_TK = "No tkinter. Use CLI mode"
_NO_QT = "The window needs PySide6, and it is not installed. The command line works without it"
_TOOLKITS = {"tkinter": _NO_TK, "_tkinter": _NO_TK, "PySide6": _NO_QT, "shiboken6": _NO_QT}

# The loader's words for a library it could not find (glibc's dlopen error).
_MISSING_LIBRARY = re.compile(r"(\S+\.so[.0-9]*): cannot open shared object file")


def _window_did_not_open(exc):
    """GUI mode ended before its window could be used: say why, where it is seen.

    Only a missing Tk is "No tkinter". Anything else - a bug in the GUI package, a
    Tk that cannot start - used to be called that as well and recorded nowhere.
    And in the frozen build the line went to the null sink ``detach_console`` put
    in place of stderr, so a double-clicked exe just vanished with exit code 1.

    A Tk that is there but cannot load a library of the system is not "No
    tkinter" either. MEASURED 2026-10-28: the Linux package on a system without
    libXft said exactly that - the library is named instead (the system's package
    for it has a different name on every distribution, so none is guessed).
    """
    toolkit = (exc.name or "").split(".")[0] if isinstance(exc, ImportError) else ""
    missing = _MISSING_LIBRARY.search(str(exc))
    example = f"{command_name(simulate=True)} --simulate --loss 5"
    if toolkit in _TOOLKITS and (missing or isinstance(exc, ModuleNotFoundError)):
        if missing:
            text = (f"The window needs {missing.group(1)} from the system, and it is not "
                    f"installed. The command line works without it, e.g.:  {example}")
        else:
            text = f"{_TOOLKITS[toolkit]}, e.g.:  {example}"
    elif type(exc).__name__ == "NoScreen":        # over ssh, in a container: nothing broke
        text = f"There is no screen here to open a window on. The command line works without it, e.g.:  {example}"
    else:
        text = f"The window could not open: {type(exc).__name__}: {exc}"
        if crashlog.record(exc, source="gui-start") is not None:
            text += f"\nThe details are in {crashlog.crash_dir()}"
    print(text, file=sys.stderr)
    if is_frozen():                           # no console left to print to
        winenv.show_error(appinfo.APP_NAME, text)
    return exitcodes.RUNTIME


def main(argv=None):
    """No arguments -> GUI; any arguments (except ``--gui``) -> CLI."""
    # First thing, before anything has had a chance to fail: take over every failure
    # path (main thread, worker threads, and hard C-level crashes in the WinDivert
    # driver, which leave no Python traceback at all). A crash during start-up - the
    # kind a user cannot even describe - used to vanish completely.
    crashlog.install()
    linuxenv.restore_library_path()           # the frozen build's: not for the programs it starts
    argv = sys.argv[1:] if argv is None else argv
    # The copy winenv.elevate_self started says so with its last argument. It is
    # taken off before anything reads the arguments: left in, the GUI's copy would
    # be handed to the CLI parser and stop with "unrecognized arguments".
    relaunched = winenv.UAC_RELAUNCH in argv
    argv = [arg for arg in argv if arg != winenv.UAC_RELAUNCH]
    if argv == [mcp.FLAG]:                        # an AI assistant app, over stdio
        return mcp.main()
    if argv == [person_helper.FLAG]:              # the window's helper, as the person
        return person_helper.main()
    if argv[:1] == [clicontrol.FLAG]:             # a session an AI assistant started
        return run_cli(argv[1:], control=True)
    if not argv or (len(argv) == 1 and argv[0] == "--gui"):
        return _run_gui(argv, relaunched)
    return run_cli(argv)


# kept working for the previous module layout (docs, external scripts)
_set_dpi_awareness = winenv.set_dpi_awareness
