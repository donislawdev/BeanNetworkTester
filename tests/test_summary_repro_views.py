"""Summaries, CLI command builder, repro reports and table view helpers.

Ported 1:1 from the original monolithic suite; every ``check(...)`` from the
270-assertion baseline is preserved as a pytest assertion.
"""
import os
import time

from beantester import BeanEngine
from beantester.synthetic import SyntheticDivert
from fakes import LANGS, FakeDivert, FakePacket, check



def test_settings_summary():
    from beantester import settings_summary
    empty = settings_summary({}, "pl")
    check("summary PL: empty = 'brak zakłóceń'", "brak zakłóceń" in empty, f"({empty})")
    s = settings_summary({"latency": 100, "loss": 5, "down": 500, "target": "chrome.exe"}, "pl")
    ok = ("+100 ms opóźnienia" in s and "5% strat" in s and "500 KB/s" in s and "chrome.exe" in s)
    check("summary PL: describes active options in Polish", ok, f"({s})")


# --- tests: bug reproduction (effective seed, events, report) -------------- #


def test_settings_summary_en():
    from beantester import settings_summary
    s = settings_summary({"latency": 100, "loss": 5, "down": 500, "target": "chrome.exe"}, "en")
    ok = ("+100 ms latency" in s and "5% loss" in s and "download <= 500 KB/s" in s
          and "process only 'chrome.exe'" in s and s.startswith("Active:"))
    check("summary EN: correct English description", ok, f"({s})")
    empty = settings_summary({}, "en")
    check("summary EN: no impairments", "no impairments" in empty, f"({empty})")


def test_the_summary_reads_a_typed_number_the_way_the_engine_does():
    """A decimal comma is a number, not "no impairment" (external review P1-7).

    The strip describes the form's TEXT, and read it through ``float()``, which
    raises on "2,5" - so a 2.5% loss the engine was applying was described as a
    perfect link. The value, not only the test for it: fixing the ``if`` alone
    still printed "0% loss". And "inf", which the field refuses, raised out of
    the strip entirely (NOWE-3-3); a refused value is simply not described.
    """
    from beantester import settings_summary
    typed = settings_summary({"loss": "2,5", "latency": "150,5", "loss_burst": "4,0"}, "en")
    stored = settings_summary({"loss": 2.5, "latency": 150.5, "loss_burst": 4}, "en")
    assert typed == stored, (typed, stored)
    assert "+150.5 ms latency" in typed and "2.5% loss" in typed and "runs of 4" in typed, typed
    up = settings_summary({"asym": True, "loss_up": "2,5", "spike_prob_up": "1,5",
                           "spike_ms_up": "300"}, "en")
    assert "2.5% loss" in up and "300 ms" in up, up
    for refused in ("inf", "-inf", "nan", "1e400", "abc"):
        s = settings_summary({"loss": refused, "latency": "5"}, "en")
        assert s == "Active: +5 ms latency.", (refused, s)


def test_a_block_on_an_address_and_a_port_reads_as_either_not_both():
    """External review, P3-5: the engine blocks a packet whose address matches OR
    whose port does, and the strip wrote both as ``address:port`` - the shape the
    destination rule uses, where it really does mean both at once."""
    from beantester import settings_summary
    both = settings_summary({"block_ip": "203.0.113.0/24", "block_port": "8080,9090"}, "en")
    assert "blocking 203.0.113.0/24 (any port) and port 8080,9090 (any IP)" in both, both
    assert "203.0.113.0/24:8080" not in both, both
    port = settings_summary({"block_port": "8080"}, "en")
    assert "blocking any IP:8080" in port, port
    address = settings_summary({"block_ip": "10.0.0.1"}, "en")
    assert "blocking 10.0.0.1." in address, address
    dest = settings_summary({"dst_ip": "203.0.113.0/24", "dst_port": "443"}, "en")
    assert "dest only 203.0.113.0/24:443" in dest, dest   # here it DOES mean both
    for lang in LANGS:
        text = settings_summary({"block_ip": "1.2.3.4", "block_port": "53"}, lang)
        assert "1.2.3.4" in text and "53" in text and "1.2.3.4:53" not in text, (lang, text)


def test_a_number_that_cannot_be_written_as_digits_is_displayed_not_raised():
    """``number_string`` only displays; ``int(inf)`` used to raise out of it.

    That made "inf" in a field crash the preview strip and stop a table's row
    action halfway, after the target was written (external review NOWE-3-3).
    """
    from beantester.utils import number_string
    assert [number_string(v) for v in (5.0, 2.5, "7", None)] == ["5", "2.5", "7", "0"]
    assert [number_string(v) for v in (float("inf"), float("-inf"), float("nan"), "inf")] \
        == ["inf", "-inf", "nan", "inf"]


def test_settings_summary_lan():
    from beantester import settings_summary
    pl = settings_summary({"lan_mode": True}, "pl")
    en = settings_summary({"lan_mode": True}, "en")
    check("summary PL: LAN mode", "tryb LAN" in pl, f"({pl})")
    check("summary EN: LAN mode", "LAN mode" in en, f"({en})")


def test_settings_to_cli_roundtrip():
    from beantester import (settings_to_cli, build_arg_parser, config_from_args,
                           DEFAULT_SETTINGS)
    s = dict(DEFAULT_SETTINGS)
    s.update(loss=7, latency=250, down=384, rst_prob=15, nat_timeout=30,
             rate_schedule="1:100:0,2:400:0", dst_ip="10.0.0.5", dst_port=443,
             block_ip="1.2.3.4", block_port="8080,9090",
             filter="tcp", seed=42)
    argv = settings_to_cli(s, seed=42)
    parsed = config_from_args(build_arg_parser().parse_args(argv))["settings"]
    ok = (parsed["loss"] == 7 and parsed["latency"] == 250 and parsed["down"] == 384
          and parsed["rst_prob"] == 15 and parsed["nat_timeout"] == 30
          and parsed["rate_schedule"] == "1:100:0,2:400:0"
          and parsed["dst_ip"] == "10.0.0.5" and parsed["dst_port"] == "443"
          and parsed["block_ip"] == "1.2.3.4" and parsed["block_port"] == "8080,9090"
          and parsed["filter"] == "tcp" and parsed["seed"] == 42)
    check("CLI command: reproduces the same settings", ok, f"({parsed})")


def test_a_text_that_starts_with_a_dash_still_makes_a_command_the_program_takes():
    """``--target -x.exe`` is two options to argparse, so the copied command was refused."""
    from beantester import DEFAULT_SETTINGS, build_arg_parser, config_from_args, settings_to_cli
    argv = settings_to_cli(dict(DEFAULT_SETTINGS, target="-x.exe,chrome.exe"),
                           scenario="-ladder.json")
    check("the text sits in one argument with its flag",
          argv == ["--target=-x.exe,chrome.exe", "--scenario=-ladder.json"], f"({argv})")
    args = build_arg_parser().parse_args(argv)
    check("and is read back whole", args.scenario == "-ladder.json", f"({args.scenario})")
    argv = settings_to_cli(dict(DEFAULT_SETTINGS, target="-x.exe,chrome.exe"))
    parsed = config_from_args(build_arg_parser().parse_args(argv))["settings"]
    check("the target too", parsed["target"] == "-x.exe,chrome.exe", f"({parsed['target']})")


def test_settings_to_cli_minimal():
    from beantester import settings_to_cli, DEFAULT_SETTINGS
    argv = settings_to_cli(dict(DEFAULT_SETTINGS), seed=None)
    check("CLI command: no impairments = no redundant flags", argv == [], f"({argv})")


def test_settings_to_cli_prefix_and_name():
    """The program name follows the BUILD: sources vs the shipped executable.

    A frozen user has no ``python bean_network_tester.py`` to paste, so both the
    repro command and argparse's usage line come from ``appinfo`` (which asks
    ``paths.is_frozen()``), not from a hard-coded string.
    """
    from beantester import build_arg_parser, settings_to_cli_string
    from beantester.appinfo import EXE_NAME, LAUNCHER, command_name
    cmd = settings_to_cli_string({"loss": 5}, seed=123)
    check("cli string: run-from-sources prefix, as this system runs it",
          cmd.startswith(command_name() + " ") and LAUNCHER in cmd.split(), f"({cmd[:60]})")
    check("cli: prog names this build",
          build_arg_parser().prog in (LAUNCHER, EXE_NAME),
          f"({build_arg_parser().prog})")


def test_the_command_on_linux_is_the_one_its_readme_runs():
    """Ubuntu 26.04 has no ``python`` (only ``python3``), a capture needs root and
    pydivert lives in the virtual environment: the window copied a command that
    ended in "command not found" (2026-10-27). It is the README's now, and names no
    path from the machine - a report carrying it is shared."""
    from beantester.appinfo import LAUNCHER, linux_command
    checkout, home = "/u/ana/bnt", "/u/ana"
    say = lambda exe, simulate=False, home=home: linux_command(simulate, exe, checkout, home)  # noqa: E731
    check("the venv in the checkout, a capture: sudo and -B, as the README",
          say("/u/ana/bnt/.venv/bin/python") == f"sudo .venv/bin/python -B {LAUNCHER}",
          f"({say('/u/ana/bnt/.venv/bin/python')})")
    check("a simulation needs no root",
          say("/u/ana/bnt/.venv/bin/python", True) == f".venv/bin/python {LAUNCHER}")
    check("a venv in the person's home: from ~, no account name",
          say("/u/ana/.venvs/bnt/bin/python") == f"sudo ~/.venvs/bnt/bin/python -B {LAUNCHER}")
    check("anywhere else: python3, never a path",
          say("/opt/py/bin/python3.15") == f"sudo python3 -B {LAUNCHER}")
    check("a folder that only starts like the checkout is not inside it",
          say("/u/ana/bnt-old/bin/python", home="/srv") == f"sudo python3 -B {LAUNCHER}")
    check("a space is quoted, ~ is left for the shell",
          say("/u/ana/my envs/bin/python", True) == f"~/'my envs/bin/python' {LAUNCHER}")
    check("no home known: python3", say("/x/bin/python", True, "") == f"python3 {LAUNCHER}")


def test_the_linux_package_names_its_own_program():
    """The ``.tar.gz`` has no interpreter to start: the command is the program, from
    ``~`` when it is in the person's home, else from its own folder - never a path
    from the machine. It said ``BeanNetworkTester.exe`` (measured, 2026-10-28)."""
    from beantester.appinfo import LINUX_EXE_NAME, linux_command
    program = "/u/ana/BeanNetworkTester/BeanNetworkTester"
    say = lambda exe, simulate=False, home="/u/ana": linux_command(  # noqa: E731
        simulate, exe, "/u/ana/bnt", home, frozen=True)
    check("in the home, a capture: sudo and the program from ~",
          say(program) == "sudo ~/BeanNetworkTester/BeanNetworkTester", f"({say(program)})")
    check("a simulation needs no root", say(program, True) == "~/BeanNetworkTester/BeanNetworkTester")
    check("elsewhere: from its own folder, no path",
          say("/opt/bnt/BeanNetworkTester") == f"sudo ./{LINUX_EXE_NAME}")
    check("a space is quoted, ~ is left for the shell",
          say("/u/ana/My Apps/BeanNetworkTester", True) == "~/'My Apps/BeanNetworkTester'")


def test_the_frozen_command_follows_the_system_it_runs_on(monkeypatch):
    """The exe on Windows; on Linux the program itself, under sudo for a capture -
    the repro line, --help's examples and the window's copied command."""
    import sys

    from beantester import appinfo, paths
    monkeypatch.setattr(paths, "is_frozen", lambda: True)
    monkeypatch.setattr(sys, "platform", "win32")
    check("Windows: the exe", appinfo.command_name() == appinfo.EXE_NAME
          and appinfo.program_name() == appinfo.EXE_NAME)
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(sys, "executable", "/u/ana/BeanNetworkTester/BeanNetworkTester")
    monkeypatch.setattr(appinfo, "_persons_home", lambda: "/u/ana")
    check("Linux: the program, under sudo",
          appinfo.command_name() == "sudo ~/BeanNetworkTester/BeanNetworkTester",
          f"({appinfo.command_name()})")
    check("argparse: no .exe", appinfo.program_name() == appinfo.LINUX_EXE_NAME,
          f"({appinfo.program_name()})")


def test_the_command_follows_the_system_it_runs_on(monkeypatch):
    """Windows from source keeps ``python bean_network_tester.py``; Linux asks
    ``linux_command``, with root only for a capture."""
    import sys

    from beantester import appinfo, paths
    from beantester.repro import settings_to_cli_string
    monkeypatch.setattr(paths, "is_frozen", lambda: False)
    monkeypatch.setattr(sys, "platform", "win32")
    check("Windows", appinfo.command_name() == f"python {appinfo.LAUNCHER}")
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(paths, "running_as_root", lambda: False)  # asks geteuid, not on Windows
    capture = settings_to_cli_string({"loss": 5}, seed=1)
    check("Linux, a capture: under sudo", capture.startswith("sudo ") and " -B " in capture
          and f" {appinfo.LAUNCHER} --" in capture, f"({capture})")
    simulated = settings_to_cli_string({"loss": 5}, seed=1, simulate=True)
    check("Linux, a simulation: no sudo", not simulated.startswith("sudo")
          and "--simulate" in simulated, f"({simulated})")


def test_build_repro_report():
    from beantester import DEFAULT_SETTINGS, build_repro_report
    sh = BeanEngine(); sh.set_seed(777)
    sh.start("test", divert=SyntheticDivert(gen_kbps=3000, seed=1))
    sh.set_params(20, 0, 0, 0, 0, 0, 0)
    sh.log_event("BUG", "tu")
    time.sleep(0.3)
    settings = dict(DEFAULT_SETTINGS, loss=20, seed=777)
    rep = build_repro_report(sh, settings)
    sh.stop()
    ok = (rep["seed"] == 777 and "bean_network_tester.py" in rep["cli_command"].split()
          and "--seed 777" in rep["cli_command"] and "--loss 20" in rep["cli_command"]
          and "effective_loss_pct" in rep["metrics"]
          and any(e["type"] == "BUG" for e in rep["events"])
          and any(e["type"] == "START" for e in rep["events"]))
    check("repro report: complete data + CLI command", ok,
          f"(seed={rep['seed']}, cli={rep['cli_command']})")
    # The three RST numbers are separate keys now. Their VALUES are told apart in
    # test_rst_local.py, in the one session where they actually differ - asserting
    # it here would pass on three zeroes and guard nothing.
    check("repro report: the three RST numbers are three keys",
          {"connections_reset", "rst_packets_dropped", "rst_sent"} <= set(rep["metrics"]),
          f"({sorted(rep['metrics'])})")


def test_bytes_to_mb():
    from beantester import bytes_to_mb
    check("MB: 1 MB = 1048576 B", bytes_to_mb(1048576) == 1.0)
    check("MB: 1.5 MB", bytes_to_mb(1572864) == 1.5)
    check("MB: 0 for garbage input", bytes_to_mb("x") == 0.0)


def test_human_bytes_reads_at_every_size():
    """The connection table's traffic cells. Two failures made it exist: nine
    ungrouped digits for a big flow, and "0.0" for a row that carried 40 bytes."""
    from beantester.utils import human_bytes
    cases = [
        (0, "0 B"), (1, "1 B"), (40, "40 B"), (947, "947 B"),
        (1023, "1023 B"),                       # the last value that is still bytes
        (1024, "1.00 KB"), (1536, "1.50 KB"),
        (90, "90 B"),                           # a DNS answer, which used to read 0.1
        (10 * 1024, "10.0 KB"),                 # 10 and up drop a decimal...
        (100 * 1024, "100 KB"),                 # ...and 100 and up drop the other
        (1048576, "1.00 MB"), (5 * 1024 ** 3, "5.00 GB"),
        (1024 ** 4, "1.00 TB"), (1024 ** 5, "1.00 PB"),
    ]
    wrong = [(n, want, human_bytes(n)) for n, want in cases if human_bytes(n) != want]
    check("bytes: every size reads as itself", not wrong, f"({wrong})")

    # Rounding must not print a value in a unit that cannot hold it: 1023.7 B
    # rounds to "1024 B", and the byte band ends at 1023.
    check("bytes: rounding never overflows its own unit",
          human_bytes(1023.7) == "1.00 KB", f"({human_bytes(1023.7)})")
    check("bytes: and not one band up either",
          human_bytes(1048575.9) == "1.00 MB", f"({human_bytes(1048575.9)})")

    # The width is what keeps the column readable down the page: three
    # significant digits plus a two-character unit, never more.
    widest = max(len(human_bytes(n)) for n in
                 (0, 1023, 1024, 999999, 5 * 1024 ** 3, 1023 * 1024 ** 2))
    check("bytes: the widest cell is 7 characters", widest == 7, f"({widest})")

    # Junk in never crashes the render loop, and a counter that somehow went
    # backwards says so instead of pretending it did not.
    check("bytes: garbage reads as zero", human_bytes("x") == "0 B")
    check("bytes: None reads as zero", human_bytes(None) == "0 B")
    check("bytes: a negative keeps its sign", human_bytes(-2048) == "-2.00 KB",
          f"({human_bytes(-2048)})")
    # Past the last unit it stops scaling rather than inventing one.
    check("bytes: beyond PB it stays in PB", human_bytes(4096 * 1024 ** 5) == "4096 PB",
          f"({human_bytes(4096 * 1024 ** 5)})")


def test_repro_report_has_data_usage():
    from beantester import DEFAULT_SETTINGS, build_repro_report
    sh = BeanEngine(); sh.set_seed(9)
    sh.start("test", divert=SyntheticDivert(gen_kbps=4000, seed=1))
    time.sleep(0.4)
    rep = build_repro_report(sh, dict(DEFAULT_SETTINGS, seed=9))
    sh.stop()
    m = rep["metrics"]
    ok = ("downloaded_mb" in m and "uploaded_mb" in m and "total_mb" in m and "offered_mb" in m
          and m["total_mb"] >= 0)
    check("report: contains data usage (MB)", ok, f"({ {k: m[k] for k in ('downloaded_mb','uploaded_mb','total_mb')} })")


def test_save_repro_report_roundtrip():
    import json
    import tempfile

    from beantester import save_repro_report
    sh = BeanEngine()
    sh.start("test", divert=FakeDivert([FakePacket(size=100, is_outbound=True, port=5000)]))
    time.sleep(0.05)
    sh.stop()
    fd, path = tempfile.mkstemp(suffix=".json"); os.close(fd)
    try:
        save_repro_report(path, sh, {"loss": 5, "seed": 42})
        with open(path, encoding="utf-8") as f:
            rep = json.load(f)
    finally:
        os.remove(path)
    check("repro file: English keys",
          {"tool", "session", "settings", "counters", "metrics", "events", "connections", "cli_command"} <= set(rep),
          f"({sorted(rep)})")
    check("repro file: tool = BeanNetworkTester", rep["tool"] == "BeanNetworkTester")
    check("repro file: cli_command uses the new name",
          "bean_network_tester.py" in rep["cli_command"].split(), f"({rep['cli_command']})")
    check("repro file: metrics in English",
          {"packets", "downloaded_mb", "uploaded_mb", "total_mb"} <= set(rep["metrics"]))


def test_filter_sort_connections():
    from beantester import filter_sort_connections
    conns = [dict(dir="out", remote_ip="1.1.1.1", remote_port=443, local_port=5000, packets=10, bytes=5000),
             dict(dir="in", remote_ip="8.8.8.8", remote_port=53, local_port=6000, packets=99, bytes=100),
             dict(dir="out", remote_ip="10.0.0.5", remote_port=443, local_port=7000, packets=2, bytes=99999)]
    by_bytes = [c["bytes"] for c in filter_sort_connections(conns, sort_col="bytes", reverse=True)]
    check("connections: sorted by bytes descending", by_bytes == [99999, 5000, 100], f"({by_bytes})")
    by_pk = [c["packets"] for c in filter_sort_connections(conns, sort_col="packets", reverse=False)]
    check("connections: sorted by packets ascending", by_pk == [2, 10, 99], f"({by_pk})")
    ip = [c["remote_ip"] for c in filter_sort_connections(conns, query="443")]
    check("connections: filter by port 443", set(ip) == {"1.1.1.1", "10.0.0.5"}, f"({ip})")
    ip2 = [c["remote_ip"] for c in filter_sort_connections(conns, query="8.8")]
    check("connections: filter by IP", ip2 == ["8.8.8.8"], f"({ip2})")
    allc = filter_sort_connections(conns, query="")
    check("connections: empty filter = all", len(allc) == 3)


def test_sort_events():
    from beantester import sort_events
    evs = [(0.0, "10:00:00", "START", "a"),
           (5.0, "10:00:05", "ZMIANA", "b"),
           (2.0, "10:00:02", "BLAD", "c")]
    check("events: sorted by time ascending", [e[0] for e in sort_events(evs, "t", False)] == [0.0, 2.0, 5.0])
    check("events: sorted by time descending", [e[0] for e in sort_events(evs, "t", True)] == [5.0, 2.0, 0.0])
    check("events: sorted by type alphabetically",
          [e[2] for e in sort_events(evs, "type", False)] == ["BLAD", "START", "ZMIANA"])


def test_nice_ceiling():
    from beantester import nice_ceiling
    check("axis scale: 47 -> 50", nice_ceiling(47) == 50)
    check("axis scale: 380 -> 500", nice_ceiling(380) == 500)
    check("axis scale: 1500 -> 2000", nice_ceiling(1500) == 2000)
    check("axis scale: 0.4 -> 0.5", nice_ceiling(0.4) == 0.5)
    check("axis scale: 0 -> 1 (no division by zero)", nice_ceiling(0) == 1.0)


def test_sort_events_malformed_rows():
    from beantester import sort_events
    evs = [(0.0, "10:00:00", "START", "a"),
           ("zle", "10:00:01"),                       # too short + non-numeric t
           (2.0, "10:00:02", "BLAD", "c")]
    try:
        out = sort_events(evs, "t", False)
        ok = len(out) == 3
        out2 = sort_events(evs, "opis", False)        # missing column in short row
        ok = ok and len(out2) == 3
    except Exception:
        ok = False
    check("events: malformed rows do not break sorting", ok)


def test_filter_sort_connections_missing_keys():
    from beantester import filter_sort_connections
    conns = [dict(remote_ip="1.1.1.1", bytes=100),
             dict(remote_ip="2.2.2.2"),               # missing 'bytes'
             dict(bytes="zle")]                       # non-numeric value
    try:
        out = filter_sort_connections(conns, sort_col="bytes", reverse=True)
        ok = len(out) == 3 and out[0]["bytes"] == 100
        out2 = filter_sort_connections(conns, query="1.1", sort_col="proc")
        ok = ok and len(out2) == 1
    except Exception:
        ok = False
    check("connections: missing/garbage data does not break the filter", ok)


def test_a_share_in_scope_never_reads_like_all_or_none():
    """The "impaired?" cell between "yes" and "no": whole percent rounded DOWN, never
    "100%" (that is "yes") and never "0%" (that is "no")."""
    from beantester.views import scope_share, share_text
    for share, text in ((0.0001, "<1%"), (0.0099, "<1%"), (0.01, "1%"), (0.5, "50%"),
                        (0.975, "97%"), (0.99, "99%"), (0.99999, "99%")):
        check(f"share {share} reads {text}", share_text(share) == text,
              f"({share_text(share)!r})")
    check("every packet in scope is a share of one",
          scope_share(dict(packets=4, scoped=True, scoped_packets=4)) == 1.0)
    check("none is a share of nought",
          scope_share(dict(packets=4, scoped=False, scoped_packets=0)) == 0.0)
    check("a row without the count answers from its flag",
          (scope_share(dict(packets=4, scoped=True)),
           scope_share(dict(packets=4, scoped=False))) == (1.0, 0.0))
    check("and a row without packets too",
          scope_share(dict(scoped=True)) == 1.0 and scope_share({}) == 0.0)


def test_repro_report_events_in_english():
    from beantester import build_repro_report, DEFAULT_SETTINGS
    sh = BeanEngine()
    sh.start("test", divert=FakeDivert([FakePacket(size=100, port=5000)]))
    sh.log_event("RESET", "events.manual_reset")
    time.sleep(0.05)
    rep_ = build_repro_report(sh, dict(DEFAULT_SETTINGS))
    sh.stop()
    descs = [e["description"] for e in rep_["events"]]
    check("repro report: event descriptions rendered in English",
          "manual TCP connection reset (RST)" in descs, f"({descs})")


def test_summary_shows_expression_dest():
    from beantester import settings_summary
    s = dict(dst_ip="10.0.0.1-10.0.0.50,!10.0.0.7", dst_port="80,443")
    out = settings_summary(s, "en")
    check("summary keeps the IP expression readable",
          "10.0.0.1-10.0.0.50,!10.0.0.7" in out, f"({out})")
    check("summary keeps the port expression readable", "80,443" in out, f"({out})")
    only_port = settings_summary(dict(dst_port="!53"), "en")
    check("summary handles a port-only destination",
          "!53" in only_port and "any IP" in only_port, f"({only_port})")


def test_summary_shows_blocking():
    from beantester import settings_summary
    out = settings_summary(dict(block_ip="203.0.113.0/24", block_port="443"), "en")
    check("summary names the block IP expression", "203.0.113.0/24" in out, f"({out})")
    check("summary names the block port", "443" in out, f"({out})")
    only_port = settings_summary(dict(block_port="8080"), "en")
    check("summary handles a port-only block", "8080" in only_port and "any IP" in only_port,
          f"({only_port})")


def test_repro_command_includes_expression_ports():
    from beantester import settings_to_cli, DEFAULT_SETTINGS
    s = dict(DEFAULT_SETTINGS)
    s.update(dst_port="80,443,!8080")
    argv = settings_to_cli(s)
    check("a non-numeric port expression still reaches the CLI command",
          "--dst-port" in argv and "80,443,!8080" in argv, f"({argv})")


def test_human_duration_survives_a_long_weekend():
    """The session clock used to be "{minutes}m {seconds}s", which reads 4320m 0s
    after three days - and three days is exactly what a soak run looks like."""
    from beantester.utils import human_duration

    check("seconds", human_duration(45) == "0m 45s", f"({human_duration(45)})")
    check("minutes", human_duration(605) == "10m 5s", f"({human_duration(605)})")
    check("hours", human_duration(3725) == "1h 2m 5s", f"({human_duration(3725)})")
    check("days", human_duration(3 * 86400 + 3600) == "3d 1h 0m",
          f"({human_duration(3 * 86400 + 3600)})")
    check("a week is still readable", "7d" in human_duration(7 * 86400))
    check("nonsense does not crash", human_duration(None) == "0m 0s")
    check("negative does not crash", human_duration(-5) == "0m 0s")


def test_settings_to_cli_covers_every_numeric_field():
    # Guards against the "hand-written repro list forgot a field" bug: every NUMBER
    # field that has a CLI flag and reaches the engine (not ui_only) must appear in
    # the reproduce command when its value differs from the default. --buffer was
    # missing exactly this way.
    from beantester import settings_to_cli, DEFAULT_SETTINGS
    from beantester.fields import FIELD_DEFS, NUMBER
    for f in FIELD_DEFS:
        if f.kind != NUMBER or not f.cli or f.ui_only:
            continue
        lo, hi = f.bounds
        default = float(DEFAULT_SETTINGS[f.key])
        val = default + 1 if default + 1 <= hi else default - 1
        assert lo <= val <= hi and val != default, (f.key, val)
        argv = settings_to_cli({**DEFAULT_SETTINGS, f.key: val})
        check(f"repro command includes --{f.cli}", f"--{f.cli}" in argv,
              f"(field {f.key!r} value {val} produced {argv})")


def test_every_setting_with_a_flag_reaches_the_reproduction_command():
    """🔴 ``settings_to_cli`` is a HAND-WRITTEN list, and the registry is not.

    The reproduction command is a public contract: people paste it to re-run
    somebody else's session. A field that never made it into this list produces a
    command that silently reproduces a DIFFERENT run - no error, no red test, and
    the difference only shows up as counters that do not match the report.

    Measured the day this guard was written: THREE flags were missing. Two were
    real (``--internet-only``, brand new, and ``--narrow-filter``, which had been
    absent for weeks while the repro REPORT carried `narrowed` faithfully) and one
    was correct - ``row_limit`` is ``ui_only``, so the engine never sees it and it
    cannot change what a re-run does.

    Deriving the list from the registry instead would be the real fix, but the
    order of the flags and the "only when it differs from the default" rule are
    hand-tuned per field, so the honest guard is this one: enumerate the registry
    and demand each flag appear.
    """
    from beantester import fields as F
    from beantester.matchers import KIND_INT, KIND_IP
    from beantester.repro import settings_to_cli
    from beantester.settings import DEFAULT_SETTINGS

    def probe_for(field):
        if field.kind == F.BOOL:
            return True
        if field.kind == F.NUMBER:
            return 7
        if field.kind == F.SEED:
            return 42
        if field.kind == F.SCHEDULE:
            return "1:100:0"
        if field.kind == F.CHOICE:
            return "out"
        if field.expr_kind == KIND_INT:
            return "4433"
        if field.expr_kind == KIND_IP:
            return "192.0.2.9"
        return "beanprobe.exe"

    missing = []
    for field in F.FIELD_DEFS:
        if not field.cli or field.ui_only:
            continue
        args = settings_to_cli(dict(DEFAULT_SETTINGS,
                                    **{field.key: probe_for(field)}))
        if ("--" + field.cli) not in args:
            missing.append(field.key)

    check("repro: every engine field with a CLI flag reaches the command",
          not missing, f"(missing: {missing})")


def test_the_reproduction_command_parses_back_into_the_same_run():
    """A flag in the command is only half of it: the command has to RUN.

    Every engine field with a flag gets a value, a number field a FRACTIONAL one,
    and the command is read back by the real parser. ``--max-size 1400.5`` was
    refused by argparse (exit 2): the field holds any number, the flag takes a
    whole one, and the core keeps only the whole part anyway (external review,
    P3-15). The session's own flags - the scenario, its loop, --simulate - have to
    come back too (P1-3).
    """
    from beantester import fields as F
    from beantester.cli import build_arg_parser, config_from_args
    from beantester.matchers import KIND_INT, KIND_IP
    from beantester.repro import WHOLE_NUMBER_FLAGS, settings_to_cli
    from beantester.settings import DEFAULT_SETTINGS

    def value_for(field):
        if field.kind == F.NUMBER:
            lo, hi = field.bounds
            return (lo + hi) / 2 + 0.25             # never a whole number
        return {F.BOOL: True, F.SEED: 42, F.SCHEDULE: "1:100:0",
                F.CHOICE: "out"}.get(field.kind) or (
            "4433" if field.expr_kind == KIND_INT else
            "192.0.2.9" if field.expr_kind == KIND_IP else "beanprobe.exe")

    wrong = []
    for field in F.FIELD_DEFS:
        if not field.cli or field.ui_only:
            continue
        value = value_for(field)
        argv = settings_to_cli(dict(DEFAULT_SETTINGS, **{field.key: value}), seed=7)
        try:
            back = config_from_args(build_arg_parser().parse_args(argv))["settings"]
        except SystemExit as exc:
            wrong.append((field.key, argv, f"refused: exit {exc.code}"))
            continue
        want = int(value) if field.key in WHOLE_NUMBER_FLAGS else value
        got = back[field.key]
        if field.kind == F.NUMBER and float(got) != float(want):
            wrong.append((field.key, argv, got))
    check("repro: the command runs, and every value comes back as the engine used it",
          not wrong, f"({wrong})")

    argv = settings_to_cli(dict(DEFAULT_SETTINGS, loss=5), seed=7, simulate=True,
                           scenario="scenarios/cafe-wifi.json", loop=True)
    cfg = config_from_args(build_arg_parser().parse_args(argv))
    check("repro: the scenario, its loop and --simulate come back",
          (cfg["scenario"], cfg["loop"], cfg["simulate"])
          == ("scenarios/cafe-wifi.json", True, True), f"({argv})")
    check("repro: --loop only with the scenario it loops",
          "--loop" not in settings_to_cli(dict(DEFAULT_SETTINGS), loop=True))


class _OpensThenFails(FakeDivert):
    def open(self):
        raise OSError("the stand-in refuses to open")


def test_the_session_command_takes_the_scenario_and_the_stand_in_from_the_engine():
    """What the settings do not carry, the engine does - and a caller cannot forget it.

    ``--simulate`` was passed to the console line and forgotten in the report of
    the same run; the scenario reached neither (external review, P1-3). Both are
    now read off the session itself, by one function every caller uses.
    """
    import sys

    from beantester import DEFAULT_SETTINGS, build_repro_report
    from beantester.repro import session_command
    from beantester.scenario import Scenario

    settings = dict(DEFAULT_SETTINGS, loss=5)
    eng = BeanEngine()
    eng.set_seed(11)
    eng.start("test", divert=SyntheticDivert(gen_kbps=200, seed=1))
    try:
        scenario = Scenario([{"at": 0, "settings": {"loss": 5}},
                             {"at": 60, "settings": {"loss": 9}}],
                            loop=True, source="my scenarios/lte.json")
        eng.start_scenario(scenario, settings)
        during = session_command(eng, settings)
        report = build_repro_report(eng, settings)
    finally:
        eng.stop()
    quoted = '"my scenarios/lte.json"' if sys.platform == "win32" else "'my scenarios/lte.json'"
    check("session command: the scenario, as it was named, quoted for its space",
          f"--scenario {quoted} --loop" in during, f"({during})")
    check("session command: a stand-in driver is --simulate", "--simulate" in during,
          f"({during})")
    check("session command: the report carries the same command",
          report["cli_command"] == during, f"({report['cli_command']})")
    check("session command: still the session's after STOP",
          session_command(eng, settings) == during)

    # A start that FAILS leaves the facts of the session before it: its seed and
    # its counters are still the ones on screen and in the report.
    try:
        eng.start("test", divert=_OpensThenFails([]))
    except OSError:
        pass
    check("session command: a failed start does not erase the last session",
          session_command(eng, settings) == during,
          f"({session_command(eng, settings)})")

    eng.start("test", divert=SyntheticDivert(gen_kbps=200, seed=1))
    eng.stop()
    after = session_command(eng, settings)
    check("session command: the next session without a scenario names none",
          "--scenario" not in after and "--loop" not in after, f"({after})")


def test_the_report_cuts_the_rows_it_is_given_instead_of_walking_the_log_again():
    """The CLI hands the report its one end-of-run snapshot (performance review W-D9).

    Rows given: the newest 50 of them, and the log is not walked a second time.
    None given (the GUI's call): the report takes its own 50, as it always did.
    """
    from beantester import DEFAULT_SETTINGS, build_repro_report

    eng = BeanEngine()
    asked = []

    def snapshot(limit=200):
        asked.append(limit)
        return []

    eng.connections_snapshot = snapshot
    rows = [dict(remote_ip="10.0.0.%d" % i, last=1000.0 - i) for i in range(70)]
    given = build_repro_report(eng, dict(DEFAULT_SETTINGS), connections=rows)
    check("report: the given rows, cut to the newest 50",
          given["connections"] == rows[:50], f"({len(given['connections'])} rows)")
    check("report: and the log is not walked again", asked == [], f"({asked})")
    build_repro_report(eng, dict(DEFAULT_SETTINGS))
    check("report: with none given it takes its own 50", asked == [50], f"({asked})")


def test_the_command_survives_the_shell_it_is_pasted_into():
    """The command is pasted into cmd.exe; what arrives is what was meant (P3-14).

    A bare ``^`` is cmd's escape character, so ``re:^edge`` arrived as ``re:edge``
    and matched msedge.exe as well. Measured through a real ``cmd /c`` into a
    real program's argv. A double quote inside a pattern is written ``\\x22``: no
    spelling of a quote reads the same in cmd and PowerShell. What quoting cannot
    stop is pinned too (owner decision 2026-09-29): cmd expands ``%NAME%`` even
    inside quotes.
    """
    import json
    import re
    import subprocess
    import sys
    import tempfile

    import pytest

    if sys.platform != "win32":
        pytest.skip("cmd.exe is the shell under test")
    from beantester.repro import _quote

    echo = os.path.join(tempfile.mkdtemp(), "argv_echo.py")
    with open(echo, "w", encoding="utf-8") as f:
        f.write("import json, sys\nprint(json.dumps(sys.argv[1:]))\n")
    env = dict(os.environ, BNT_PROBE_VAR="EXPANDED")

    def pasted(values):
        # A STRING, not a list: `cmd /s /c "<line>"` reads the line exactly as a
        # prompt would, and a list would pass it through list2cmdline first.
        line = f'"{sys.executable}" "{echo}" ' + " ".join(_quote(v) for v in values)
        done = subprocess.run(f'cmd /d /s /c "{line}"', capture_output=True,
                              text=True, env=env, check=True)
        return json.loads(done.stdout)

    # `re:a"|b`: written the CommandLineToArgvW way (`\"`), cmd ends its quoting at
    # that quote and reads the `|` after it as a pipe.
    values = ["re:^edge", "80;443", "it's", "a b", "re:(a|b)$", "!chrome.exe",
              "re:a\"b", "re:a\"|b", "C:\\My scenarios\\x.json", "x`y", "re:\\d{2}"]
    probes = ('a"b', 'a"', "b", "ab", "")
    # One command each: a quote left odd by one argument shifts cmd's quoting for
    # every argument after it, which hid the pipe above when they shared a line.
    for sent, back in ((value, pasted([value])[0]) for value in values):
        if '"' in sent:
            same = all(bool(re.fullmatch(sent[3:], p)) == bool(re.fullmatch(back[3:], p))
                       for p in probes)
            check(f"shell: {sent!r} arrives as the same pattern", same, f"({back!r})")
        else:
            check(f"shell: {sent!r} arrives unchanged", back == sent, f"({back!r})")
    check("shell: the known limit - cmd still expands %NAME% inside quotes",
          pasted(["re:a%BNT_PROBE_VAR%b"]) == ["re:aEXPANDEDb"])


def test_the_command_survives_bash_with_history_expansion_on(tmp_path, monkeypatch):
    """On Linux the command is pasted into bash; what arrives is what was meant.

    The cmd.exe spelling, double quotes, is not enough there: bash still expands
    ``$( )``, ``$NAME`` and a backtick inside them, and at a prompt, where history
    expansion is on, the ``!`` of ``chrome,!chromedriver`` refused the line ("event
    not found") or put an earlier command in its place (measured 2026-10-28, WSL
    Ubuntu). The script turns history expansion on, as a prompt has it, and runs the
    command ``settings_to_cli_string`` builds into a real program's argv.
    """
    import json
    import shlex
    import shutil
    import subprocess
    import sys

    import pytest

    bash = shutil.which("bash")
    if sys.platform == "win32" or bash is None:
        pytest.skip("bash on Linux is the shell under test; cmd.exe has its own test")
    from beantester import repro

    echo = tmp_path / "argv_echo.py"
    echo.write_text("import json, sys\nprint(json.dumps(sys.argv[1:]))\n", encoding="utf-8")
    monkeypatch.setattr(repro, "command_name", lambda simulate=False: " ".join(
        shlex.quote(part) for part in (sys.executable, str(echo))))
    env = {name: value for name, value in os.environ.items() if name != "BASH_ENV"}
    env["BNT_PROBE_VAR"] = "EXPANDED"
    values = ["chrome,!chromedriver", "10.0.0.1-10.0.0.50,!10.0.0.7", "a,!echo b",
              "re:^edge", "re:(a|b)$", "$(echo EXPANDED)", "$BNT_PROBE_VAR", "x`echo y`z",
              "it's", 'a"b', "a b", "re:\\d+", "re:\\\\d", "end\\", "~/x.json", "*.json"]
    script = tmp_path / "pasted.sh"
    # One command each, after one earlier command for `!echo` to find in the history.
    for value in values:
        settings = {"target": value}
        command = repro.settings_to_cli_string(settings)
        script.write_text(f"set -o history -o histexpand\necho earlier\n{command}\n",
                          encoding="utf-8")
        done = subprocess.run([bash, str(script)], capture_output=True, text=True, env=env)
        last = (done.stdout.splitlines() or [""])[-1]
        back = json.loads(last) if last.startswith("[") else None
        check(f"bash: {value!r} arrives unchanged", back == repro.settings_to_cli(settings),
              f"({command!r} -> {done.stdout!r} {done.stderr!r})")
