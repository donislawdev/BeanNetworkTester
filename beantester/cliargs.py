"""The command line's options, and how they turn into settings.

``build_arg_parser`` says what can be typed, ``config_from_args`` turns what was typed into
``(settings, control)`` or into a ``CliError`` that names the mistake. Nothing here starts a
session: that is ``cli.py``.
"""
import argparse

from . import clilog, exitcodes
from .appinfo import program_name, version_line
from .fields import BOOL, FIELD_DEFS, SECONDS
from .filters import CLI_FILTERS
from .presets import PRESETS, closest_preset, preset_to_settings, resolve_preset
from .settings import (DEFAULT_SETTINGS, build_matchers, load_config_file, parse_schedule,
                       range_errors)

# The report cadence is bounded by the same ceiling as every other time value in
# the program, taken from the registry rather than written down a second time -
# a copy would drift the day somebody decides a run may last longer than a day.
# See the comment beside the check in `config_from_args` for why it has a ceiling
# at all.
MAX_INTERVAL_S = SECONDS[1]


class CliError(SystemExit):
    """A CLI failure carrying its exit code (never a raw traceback).

    ``SystemExit.code`` is the number a CI job sees; ``str(...)`` is the human
    message (which ``run_cli`` prints to stderr as ``[bean] error: ...``).
    """

    def __init__(self, code, message):
        self.code = int(code)
        self.message = str(message)
        super().__init__(self.code)

    def __str__(self):
        return self.message


def fail(code, message):
    raise CliError(code, message)


# Examples BEFORE the flag list, because that is the order a reader needs them in
# (clig.dev). The usage block alone runs to 24 lines of about fifty flags, and the
# first thing anyone wants from a tool that size is one line they can copy. Four,
# chosen to cover the four shapes a run comes in: harmless, aimed, timed and
# machine-readable - the last two being what a pipeline needs.
#
# Kept in the description rather than the epilog: the epilog holds the exit-code
# table, which is the reference half, and argparse prints the description ABOVE
# the flags and the epilog below them.
_DESCRIPTION = """Bean Network Tester - poor network conditions simulator.
Without arguments it launches the GUI.

Examples:
  %(prog)s --simulate --loss 20 --duration 10
      try it out. No driver, no real traffic, nothing to break.

  %(prog)s --target chrome --latency 200 --duration 30
      impair one application for half a minute, and nothing else.

  %(prog)s --dst-ip 10.0.0.5 --dst-port 443 --loss 5 --duration 60
      impair one destination. Narrow beats broad: the rest of the
      machine, including this shell, keeps working.

  %(prog)s --preset presets.3g --duration 60 --format json --repro-out run.json
      a named link profile, machine-readable output, and a report that
      carries the command needed to repeat the run.

A run with impairment turned on, no target and no --duration affects every
connection on this machine until you stop it, and says so before it starts.
"""


_FLAP_HOLD_HELP = ("hold the packets that arrive during an outage and deliver them "
                   "when it ends, in order, instead of dropping them. Latency is "
                   "added after the wait and a speed limit spreads the burst out")


def _add_scope_arguments(p):
    """The flags that say WHICH traffic is aimed at, rather than what is done to it.

    Split out of ``build_arg_parser`` when the two address-family switches pushed
    that function past the size ratchet, and the ratchet said what to do about it:
    split, do not raise the ceiling. This is where the seam already was - process,
    destination, address family, address class and blocking all answer "which
    packets", while everything left behind answers "how are they damaged".
    """
    p.add_argument("--target",
                   help="target processes: name/PID, comma-separated list, range, "
                        "wildcard, re: pattern, ! to exclude "
                        "(e.g. 'chrome,!chromedriver' or 're:^fire')")
    p.add_argument("--dst-ip",
                   help="affect only traffic to/from these remote IPs, IPv4 and IPv6: "
                        "address, list, range a-b, CIDR, wildcard, comparison, re: "
                        "pattern, ! to exclude (e.g. '10.0.0.1-10.0.0.50,!10.0.0.7')")
    p.add_argument("--dst-port",
                   help="affect only these remote ports: number, list, range a-b, "
                        "comparison (>1024), wildcard, re: pattern, ! to exclude "
                        "(e.g. '80,443,8000-8100' or '!53')")
    # Part of the targeting, next to --dst-ip: they say WHICH traffic is aimed at,
    # and neither blocks anything. The other family keeps flowing untouched.
    p.add_argument("--ipv4-only", action="store_true",
                   help="impair IPv4 traffic only. IPv6 keeps flowing untouched - "
                        "this aims the tool, it does not block a protocol. Applies "
                        "with --dst-ip empty too, which means all addresses")
    p.add_argument("--ipv6-only", action="store_true",
                   help="impair IPv6 traffic only. IPv4 keeps flowing untouched. "
                        "Both flags together exclude each other and nothing is "
                        "impaired, which the log says out loud")
    _add_content_scope_arguments(p)
    p.add_argument("--lan-mode", action="store_true",
                   help="LAN mode: cut the internet (public addresses), keep the local network")
    # NOT --lan-cut or --lan-block: a second option starting with "lan-" makes
    # the --lan abbreviation ambiguous and argparse then refuses it outright.
    p.add_argument("--internet-only", action="store_true",
                   help="cut the local network (10.x, 192.168.x, 172.16-31.x, "
                        "link-local, CGNAT), keep the internet. Loopback keeps "
                        "working. Careful: DNS asked of your router is local "
                        "traffic, so the internet can stop working with it")
    p.add_argument("--narrow-filter", action="store_true",
                   help="push --dst-ip/--dst-port into the WinDivert filter, so the "
                        "driver never hands over traffic that could not be impaired "
                        "(much faster at high packet rates). Applied at START only, "
                        "and then statistics and connections cover the narrowed "
                        "traffic only - the summary says when it took effect")
    p.add_argument("--block-ip",
                   help="block (drop) all traffic to these remote IPs, IPv4 and IPv6: "
                        "address, list, range a-b, CIDR, wildcard, re: pattern, "
                        "! to exclude")
    p.add_argument("--block-port",
                   help="block (drop) all traffic to these remote ports: number, list, "
                        "range a-b, comparison (>1024), wildcard, re: pattern, ! to exclude "
                        "(blocks on IP OR port, for example '--block-port 443')")
    p.add_argument("--block-reject", action="store_true",
                   help="refuse blocked TCP connections instead of dropping them in "
                        "silence, so the client reports 'connection refused' rather "
                        "than waiting out its own timeout (TCP only, and only for "
                        "connections this machine makes)")


def _add_content_scope_arguments(p):
    """Targeting by what a packet carries: the parts of a call, the size of the data.

    Split out of ``_add_scope_arguments`` by the size ratchet, along the seam the
    comments below already drew: these look INSIDE a packet, the rest of the scope
    flags look at its addresses and its owner.
    """
    # Targeting too, by what a packet IS: the parts of a call that uses ICE (WebRTC
    # and the like). Any of the three narrows to those parts and nothing else.
    p.add_argument("--call-checks", action="store_true",
                   help="impair only STUN messages: the connectivity and consent "
                        "checks of calls that use ICE (WebRTC and similar), "
                        "keepalives, questions to a STUN server, through a relay too. "
                        "Any program's STUN counts (add --target to keep to one). "
                        "Without answers to its consent checks a call must stop "
                        "sending after 30 s. The rest of the traffic is left alone, "
                        "blocking and LAN mode included")
    p.add_argument("--call-turn-control", action="store_true",
                   help="impair only TURN control messages, which get and keep a "
                        "relay (Allocate, Refresh, CreatePermission, ChannelBind), not "
                        "what it carries. Without them a relay stops passing data "
                        "within about 5 minutes. The rest of the traffic is left "
                        "alone, blocking and LAN mode included")
    p.add_argument("--call-media", action="store_true",
                   help="impair only what a call carries: DTLS, audio and video (RTP), "
                        "data channels, straight or through a relay. Only on a flow "
                        "that has carried STUN, so other UDP (QUIC, VPNs) never "
                        "counts. The rest of the traffic is left alone, blocking and "
                        "LAN mode included")
    # Targeting again, by how much data a packet carries. NOT --udp-payload and
    # --tcp-payload: those would make --u (today --up) and --t (--target) ambiguous.
    p.add_argument("--payload-udp",
                   help="impair only UDP packets that carry this many bytes of data "
                        "(the payload, without headers): number, list, range a-b, "
                        "comparison, ! to exclude (e.g. '64-1472' leaves small "
                        "keepalives alone). TCP is then left alone, unless "
                        "--payload-tcp is given too. Packets whose size cannot be "
                        "read (ICMP, fragments) are always left alone")
    p.add_argument("--payload-tcp",
                   help="impair only TCP packets that carry this many bytes of data, "
                        "in the same syntax (e.g. '!0' leaves bare acknowledgements "
                        "alone, '0' impairs nothing else). UDP is then left alone, "
                        "unless --payload-udp is given too")


def _add_upload_arguments(p):
    """Asymmetry: the switch and the values the upload direction gets of its own.

    Split out of ``build_arg_parser`` by the size ratchet. The flags read
    `<what>-up`, which is how every other modifier in this parser reads
    (--loss-burst, --spike-prob, --rst-cooldown, --flap-down).
    """
    # 🔴 The abbreviation cost was MEASURED before the names were chosen, exactly
    # as it was for --loss-burst: `allow_abbrev` is on (ADR 2026-08-02), so a
    # second option starting with `latency` makes `--lat` ambiguous. 18 prefixes
    # that work today stop working (--lat, --jit, --j, --cor, --spike-p and the
    # longer forms of each). Every FULL flag survives, because an exact match
    # beats a prefix one, so no repro command and no documented example moves.
    # Guarded by test_cli_runtime.py::test_the_flags_that_gained_an_up_neighbour_still_work.
    p.add_argument("--asym", action="store_true",
                   help="apply the --*-up values to the upload direction. Without "
                        "it the link is symmetric and those values are unused")
    p.add_argument("--loss-up", type=float, help="packet loss, upload [%%]")
    p.add_argument("--corrupt-up", type=float, help="corruption, upload [%%]")
    p.add_argument("--dup-up", type=float, help="duplication, upload [%%]")
    p.add_argument("--latency-up", type=float, help="latency, upload [ms]")
    p.add_argument("--jitter-up", type=float, help="jitter, upload [ms]")
    p.add_argument("--spike-prob-up", type=float,
                   help="latency spike probability, upload [%%]")
    p.add_argument("--spike-ms-up", type=float, help="latency spike size, upload [ms]")


def build_arg_parser():
    p = argparse.ArgumentParser(
        prog=program_name(),
        # One line, not the 24 argparse generates from about fifty flags. Those
        # 24 lines sat above every readable thing in --help, and above the message
        # on a typo too - so the one sentence saying what was wrong arrived at the
        # bottom of a wall nobody reads. The flags are listed in full immediately
        # below, which is where a list belongs (clig.dev).
        usage="%(prog)s [options]",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description=_DESCRIPTION,
        epilog=exitcodes.HELP_TABLE)
    p.add_argument("--version", action="version", version=version_line())
    p.add_argument("--license", action="store_true",
                   help="print the licence and the third-party notices, then exit")
    menu = p.add_mutually_exclusive_group()
    menu.add_argument("--install-desktop", action="store_true",
                      help="the Linux package: add this program to your desktop's "
                           "applications menu (run it without sudo), then exit")
    menu.add_argument("--remove-desktop", action="store_true",
                      help="the Linux package: remove that menu entry, then exit")
    p.add_argument("--gui", action="store_true",
                   help="open the GUI (only valid on its own - the GUI has its "
                        "own controls, so it takes no settings flags)")
    # Spelled out, not ``mcp.FLAG``: tests/test_cli_docs.py finds the parser's flags as
    # literals, and a name hid this one from the check that the READMEs document it.
    # tests/test_mcp_gate.py runs ``mcp.FLAG`` through this parser, so the two agree.
    p.add_argument("--mcp", action="store_true",
                   help="answer an AI assistant app (Claude Desktop, Claude Code, VS "
                        "Code and others) on standard input and output - the app starts "
                        "this program with this option alone. It refuses every request "
                        "until you allow assistants in the window's Settings")
    p.add_argument("--config", help="load settings from a JSON file")
    p.add_argument("--save-config", help="save effective settings to a JSON file and exit")
    p.add_argument("--preset", metavar="PRESET",
                   help="load a preset by canonical id or by its name in any UI "
                        "language (the README lists them)")
    p.add_argument("--filter", choices=list(CLI_FILTERS), default=None,
                   help="which traffic to capture at all (IPv4 and IPv6). Ports are "
                        "filtered with --dst-port, not here")
    p.add_argument("--loss", type=float, help="packet loss [%%]")
    p.add_argument("--loss-burst", type=float,
                   help="average packets lost in a row (0 = spread evenly)")
    p.add_argument("--corrupt", type=float, help="corruption [%%]")
    p.add_argument("--dup", type=float, help="duplication [%%]")
    p.add_argument("--latency", type=float, help="latency [ms]")
    p.add_argument("--jitter", type=float, help="jitter [ms]")
    p.add_argument("--down", type=float, help="download limit [KB/s]")
    p.add_argument("--up", type=float, help="upload limit [KB/s]")
    p.add_argument("--buffer", type=float,
                   help="link buffer for the speed limit [ms], 0 = unlimited. It "
                        "bounds the queueing delay a rate-limited link builds up "
                        "before it drops (bufferbloat)")
    _add_scope_arguments(p)
    _add_upload_arguments(p)
    p.add_argument("--syn-drop", type=float, help="dropped TCP SYN rate [%%]")
    p.add_argument("--max-size", type=int, help="MTU black hole: drop packets > N B")
    p.add_argument("--spike-prob", type=float, help="latency spike probability [%%]")
    p.add_argument("--spike-ms", type=float, help="latency spike size [ms]")
    p.add_argument("--nat-timeout", type=float, help="NAT mapping expiry after N s idle")
    p.add_argument("--nat-filter", action="store_true",
                   help="behave like a computer behind a home router (NAT): drop UDP "
                        "coming in unless this computer sent to that address and port "
                        "from the same port, and drop TCP connections coming in unless "
                        "it tried to connect there itself. Loopback and DHCP are "
                        "untouched. Aim it with --dst-ip at the computer you test with")
    p.add_argument("--nat-filter-any-port", action="store_true",
                   help="with --nat-filter: let in every port of an address this "
                        "computer sent to, not only the port it sent to")
    p.add_argument("--rst-prob", type=float,
                   help="TCP connection reset (RST) probability [%%] - TCP only, "
                        "UDP has no reset")
    p.add_argument("--rst-cooldown", type=float,
                   help="how long to hold a reset TCP connection down [s]")
    p.add_argument("--rate-schedule", help="variable throughput: 'dur:down:up,...' (KB/s)")
    p.add_argument("--seed", type=int, help="RNG seed for reproducibility (identical randomization)")
    p.add_argument("--scenario", help="JSON scenario file on a timeline")
    p.add_argument("--loop", action="store_true", help="loop the scenario")
    p.add_argument("--flap-period", type=float, help="link outage period [s]")
    p.add_argument("--flap-down", type=float, help="fraction of the period down [%%]")
    p.add_argument("--flap-hold", action="store_true", help=_FLAP_HOLD_HELP)
    # default=None (NOT 0): --duration is a setting now, so a flag that is not
    # given must not override a --config file with a zero
    p.add_argument("--duration", type=float, default=None,
                   help="run time [s], 0 = until Ctrl+C - or, with a --scenario "
                        "that has a timeline, until that timeline runs out "
                        "(also settable in the GUI)")
    p.add_argument("--row-limit", type=float, default=None,
                   help="most rows a GUI table will show, 0 = no limit "
                        "(the tables are virtualised, so this only bounds the "
                        "filter/sort work, not the rendering)")
    p.add_argument("--interval", type=float, default=2.0,
                   help=f"report every N seconds [s] "
                        f"(greater than 0, at most {MAX_INTERVAL_S:g})")
    p.add_argument("--log-conns", action="store_true", help="print observed connections at the end")
    p.add_argument("--repro-out", help="save a reproduction report (JSON) to a file at the end")
    p.add_argument("--simulate", action="store_true",
                   help="synthetic traffic instead of a real capture (no capture driver, "
                        "no administrator or root rights)")
    _add_output_and_ci_arguments(p)
    return p


def _add_output_and_ci_arguments(p):
    """The flags about what a run prints and how a pipeline or another program checks
    and ends it - the "output" and "CI/CD" groups of --help."""
    out = p.add_argument_group("output")
    out.add_argument("-v", "--verbose", action="count", default=0,
                     help="log what the tool is doing (effective settings, matchers, "
                          "resolved process ports, scenario steps, driver open/close)")
    out.add_argument("-q", "--quiet", action="store_true",
                     help="errors only: no log, no periodic reports")
    out.add_argument("--log-level", choices=sorted(clilog.LEVEL_NAMES),
                     help="explicit log level (overrides -v/-q)")
    out.add_argument("--log-file", help="also append the log to this file")
    out.add_argument("--format", choices=[clilog.TEXT, clilog.JSON], default=clilog.TEXT,
                     help="stdout format: human text, or NDJSON for CI (one JSON "
                          "object per line: a start record, one per report and a "
                          "final summary)")

    ci = p.add_argument_group("CI/CD")
    ci.add_argument("--dry-run", action="store_true",
                    help="validate the configuration and exit (no driver, no traffic)")
    ci.add_argument("--print-config", action="store_true",
                    help="print the effective settings (after defaults < file < preset "
                         "< flags) as JSON and exit")
    ci.add_argument("--min-packets", type=int, default=0, metavar="N",
                    help="fail (exit %d) if fewer than N packets were captured - "
                         "catches a filter that matched nothing"
                         % exitcodes.ASSERTION)
    ci.add_argument("--fail-on-no-traffic", action="store_true",
                    help="shorthand for --min-packets 1")
    ci.add_argument("--stop-on-stdin-close", action="store_true",
                    help="end the session when standard input closes, as a normal end: "
                         "a program that started this run stops it by closing the pipe, "
                         "and the run ends at once if that program dies")
    ci.add_argument("--doctor", action="store_true",
                    help="check the environment (capture rights, pydivert, the capture "
                         "driver, temp leftovers, clock step) and exit")
    ci.add_argument("--cleanup-driver", action="store_true",
                    help="unload a leftover WinDivert driver service (frees its locked "
                         ".sys file without a reboot) and exit")


def config_from_args(args, base=None):
    """Build ``(settings, control)`` from: defaults < file < preset < flags.

    ``base``: settings that take the defaults' place (``--mcp-session``'s, which
    arrive on standard input instead of in a file).

    Forces the CLI language to English first (convention 3): every message this
    function can raise - a bad expression, an out-of-range value, a broken
    schedule - is a CLI message, and the CLI is English regardless of the system
    or UI language.
    """
    from .i18n import set_language
    set_language("en")

    s = dict(DEFAULT_SETTINGS if base is None else base)
    if args.config:
        # Surface a bad config file as a clear CLI error (English, since
        # run_cli sets the language to "en"), never a raw traceback.
        try:
            s.update(load_config_file(args.config))
        except ValueError as e:
            # The translated message already says "in the config file" and which
            # setting - so this prefix carries the PATH and nothing else. It used
            # to say "invalid config file", which put the word "invalid" and the
            # words "config file" on the line twice each.
            fail(exitcodes.CONFIG, f"{args.config!r}: {e}")
        except OSError as e:
            fail(exitcodes.CONFIG, f"cannot read config file {args.config!r}: {e}")
    if args.preset:
        canon = resolve_preset(args.preset)
        if canon is None:
            # Nearest match first, the full list second. The tool already does
            # this for a mistyped config key and for a scenario key; a preset
            # name was the one closed vocabulary left answering with seventeen
            # ids and no hint, which is the longest list of the three.
            close = closest_preset(args.preset)
            hint = f" (did you mean {close!r}?)" if close else ""
            fail(exitcodes.CONFIG, f"unknown preset: {args.preset!r}{hint} "
                                    f"(canonical ids: {', '.join(PRESETS)})")
        # Through the SHARED mapping, not a copy of it. This used to hand-write
        # the seven classic keys, which meant the GUI (which has always gone
        # through preset_to_settings) and the CLI applied different subsets of
        # the same preset: a profile field the copy did not know about reached
        # one front end and not the other, under the same preset name. Since a
        # preset may now name only the fields it means something by, the copy
        # would also KeyError on the first partial preset.
        s.update(preset_to_settings(PRESETS[canon]))

    # The flag -> settings-key mapping is DERIVED from the field registry, not
    # hand-written. It used to be a literal dict here, which meant a new field had
    # to be added in three places (fields.FIELD_DEFS, the parser, and this map) and
    # only two of them were guarded by a test: a field could be declared, get its
    # widget and its --flag, and still be silently dropped on the way to the engine.
    # ``tests/test_field_registry.py`` now checks that this map covers the registry.
    for field in FIELD_DEFS:
        if not field.cli:
            continue
        value = getattr(args, field.cli.replace("-", "_"), None)
        if field.kind == BOOL:
            # store_true flags default to False, not None. Setting the key on a
            # False would let an absent flag overwrite a --config file's True -
            # the same precedence bug that once made --duration zero out a config.
            if value:
                s[field.key] = True
        elif value is not None:
            s[field.key] = value

    wd_filter = CLI_FILTERS.get(s["filter"], s["filter"])

    # Reject malformed optional inputs up front with a clear message instead of
    # silently ignoring them (CLI errors are always English by convention).
    sched = str(s.get("rate_schedule", "")).strip()
    if sched:
        try:
            parse_schedule(sched)
        except ValueError as e:
            fail(exitcodes.CONFIG, str(e))
    try:
        build_matchers(s)          # --target / --dst-ip / --dst-port expressions
    except ValueError as e:
        fail(exitcodes.CONFIG, str(e))
    # ALL of them, not the first. A command line arrives finished, so reporting
    # one problem per run means the user fixes it, runs again and meets the next
    # one - measured here: `--loss 500 --latency -5 --dup 900` named only the
    # latency. The form keeps failing on the first, which is right for a field
    # being typed into (see settings.range_errors).
    bad = range_errors(s)          # --loss 250 (and --duration -5) are mistakes
    if bad:
        fail(exitcodes.CONFIG, "; ".join(bad))

    interval = float(getattr(args, "interval", 2.0) or 0)
    # BOTH ends, and the upper one is not tidiness. `--interval` is the only
    # `type=float` flag that does not reach `range_errors` (it is not a field in
    # `fields.py`, because a reporting cadence is not a setting - it changes
    # nothing about the traffic and belongs in no profile), so it was the one
    # numeric door in the program that took NaN and infinity. Measured 2026-09-02:
    #   --interval nan   busy-loops at 100% CPU, prints no report, and without
    #                    --duration never returns at all
    #   --interval inf   OverflowError out of time.sleep, exit 1 reason=fault
    #   --interval 1e18  the SAME OverflowError - time.sleep is int64 nanoseconds
    #                    and gives up above ~9.223e9 s
    # So a finiteness test would have closed two values out of a class. The bound
    # closes the class, and 86400 is not a new number: it is `fields.SECONDS`, the
    # ceiling every other time value here already lives under, including
    # --duration. A report interval longer than the longest run this tool accepts
    # cannot fire even once, which makes it a typo rather than a request.
    # The lower end is older and stays: 0 used to mean "busy-loop at 100% CPU and
    # spam the log", which is the same failure NaN turned out to be.
    if not (0 < interval <= MAX_INTERVAL_S):
        fail(exitcodes.CONFIG,
              f"--interval must be greater than 0 and at most {MAX_INTERVAL_S:g}")

    min_packets = int(getattr(args, "min_packets", 0) or 0)
    if getattr(args, "fail_on_no_traffic", False):
        min_packets = max(1, min_packets)

    return dict(settings=s, filter=wd_filter, simulate=args.simulate,
                duration=float(s["duration"]), interval=interval,
                log_conns=args.log_conns, save_config=args.save_config,
                scenario=args.scenario, loop=args.loop, repro_out=args.repro_out,
                min_packets=min_packets,
                stop_on_stdin_close=bool(getattr(args, "stop_on_stdin_close", False)))
