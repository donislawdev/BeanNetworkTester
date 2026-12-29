"""Shared settings model + JSON config file (used by both the GUI and the CLI).

The shape of a setting (type, label, bounds, section, profile scope) lives in
``fields.FIELD_DEFS`` - this module only turns raw user input into a validated
settings dict and applies it to an engine.
"""
import difflib
import math
import socket
from contextlib import nullcontext

from . import capture_backend, crashlog
from . import fields as F
from . import portmap
from .core import burst_loss_params, compile_endpoint, compile_payload
from .jsonfile import load_json, write_json
from .fields import FIELD_DEFS, FIELDS
from .filters import CLI_FILTERS, FILTER_ADMITS, OUTBOUND, PORTS, i18n_key_for
from .i18n import T, field_name, section_name, translate
from .matchers import KIND_INT, KIND_PROCESS, parse_matcher, port_expression
from .processes import TARGET_FIELD
from .targeting import ports_shared_with_others
from .utils import length_text, number_string, to_number
from .validators import parse_bool, parse_choice, parse_length, parse_number, parse_seed

DEFAULT_SETTINGS = dict(
    loss=0, corrupt=0, dup=0, latency=0, jitter=0, down=0, up=0,
    loss_burst=0,        # average packets lost in a row; 0 = spread evenly. See fields.py
    # Asymmetry: off, and seven cold values. Off is what every profile, config
    # file and repro command written before this existed decodes to, so the
    # values below are unread until somebody asks for them. See fields.py.
    asym=False,
    latency_up=0, jitter_up=0, spike_prob_up=0, spike_ms_up=0,
    loss_up=0, corrupt_up=0, dup_up=0,
    buffer=1000,         # link buffer (ms) for the speed limit; 0 = unbounded. See fields.py
    filter="both", target="", dst_ip="", dst_port="", lan_mode=False,
    ipv4_only=False, ipv6_only=False,
    call_checks=False, call_turn_control=False, call_media=False,   # all off = no call scope
    payload_udp="", payload_tcp="",     # scope by bytes of data; both empty = no such scope
    internet_only=False,            # the mirror of lan_mode; loopback survives both
    block_ip="", block_port="",     # firewall: drop traffic to matching IP/port
    block_reject=False,             # ...and answer instead of dropping in silence

    syn_drop=0, max_size=0, spike_prob=0, spike_ms=0,
    nat_timeout=0, rst_prob=0, rst_cooldown=3,
    nat_filter=False,               # drop what comes in unless this computer sent there
    nat_filter_any_port=False,      # ...from any port of that address, not only that port
    flap_period=0, flap_down=0,
    flap_hold=False,     # an outage holds packets and delivers them later; off = it drops
    rate_schedule="", seed=-1,
    duration=0,          # session length in seconds, 0 = until stopped (START-time only)
    row_limit=50000,     # most rows a table will show (0 = no limit); see fields.py
    narrow_filter=False, # fold the destination into the DRIVER's filter (START-time only)
)

# Filter-expression fields: a VIEW over the field registry, not a second list.
# (settings key, matcher kind, i18n field label, numeric bounds) - the shape the
# GUI and the CLI have always consumed. New expression fields go into FIELD_DEFS.
MATCH_FIELDS = tuple((f.key, f.expr_kind, f.label, f.bounds)
                     for f in F.expression_fields())


def parse_schedule(text):
    """``'1:100:0, 2:400:128'`` -> ``[(1.0,100,0),(2.0,400,128)]``  (dur:down:up)."""
    steps = []
    for part in str(text or "").split(","):
        part = part.strip()
        if not part:
            continue
        bits = part.split(":")
        if len(bits) != 3:
            raise ValueError(translate("errors.bad_schedule_step", None, part=part))
        try:
            dur, dn, up = (float(bits[0]), float(bits[1]), float(bits[2]))
        except ValueError as exc:
            raise ValueError(translate("errors.bad_schedule_step", None,
                                       part=part)) from exc
        # A number is not yet a step (external review P2-2, owner decision D-23):
        # NaN and inf crashed the run or the scenario thread, a negative speed
        # became 0 - NO limit - in silence, a time of 0 or less a 10 ms step. The
        # ranges are the registry's: a step lasts at most what a session may, and
        # its speeds are what --down / --up take (0 = no limit). NaN fails every
        # comparison, so it cannot slip through one.
        if not (0 < dur <= F.SECONDS[1]
                and all(F.RATE[0] <= rate <= F.RATE[1] for rate in (dn, up))):
            raise ValueError(translate("errors.schedule_step_value", None, part=part,
                                       max_s=number_string(F.SECONDS[1]),
                                       max_rate=number_string(F.RATE[1])))
        steps.append((dur, dn, up))
    return steps


def setting_expression(key, value):
    """Text form of a filter-expression setting (normalises legacy numbers)."""
    if key in ("dst_port", "block_port"):
        return port_expression(value)
    if (key in ("payload_udp", "payload_tcp") and isinstance(value, (int, float))
            and not isinstance(value, bool)):
        # A bare number from a config file or a scenario, and 0 is a SIZE here - a
        # bare acknowledgement, an empty datagram - not the "unset" a port's 0 was.
        # Read as empty it would switch the scope off, which widens the session to
        # everything it was sparing.
        if isinstance(value, int):
            return str(value)       # never through float: 10**400 would overflow it
        return str(int(value)) if value.is_integer() else str(value)
    return str(value or "").strip()


def build_matchers(s):
    """Compile every filter expression in a settings dict.

    Returns ``{settings key: Matcher}``; raises a translated ``ValueError`` on
    the first malformed expression, so the GUI and CLI can report it before the
    engine is touched.
    """
    out = {}
    for key, kind, field, bounds in MATCH_FIELDS:
        value = s.get(key, DEFAULT_SETTINGS[key])
        out[key] = parse_matcher(setting_expression(key, value), kind, field, bounds)
    return out


def _expression_covers_everything(key, value):
    """Does this filter expression accept the WHOLE space it is written against?

    Total by design: an expression that does not compile is answered ``False``
    rather than raised on. This runs on the path to a start-time WARNING, and a
    warning that could abort a start would be worse than the mode it warns about
    (same reasoning as ``unbounded_impairment``). The form and the CLI both
    validate expressions up front, so a broken one has already been reported.
    """
    field = FIELDS[key]
    text = setting_expression(key, value)
    if not text:
        return False
    try:
        matcher = parse_matcher(text, field.expr_kind, field.label, field.bounds)
    except ValueError:
        return False
    return bool(matcher.covers_everything)


def armed_global_impairments(s):
    """Keys of impairments that are ON and damage every captured packet.

    Registry-derived (``fields.GLOBALLY_IMPAIRING_KEYS``), so an impairment added
    later is covered by declaring it once, in the table where it is defined.

    🔴 Plus the case the registry cannot state statically. A field marked
    ``IMPAIRS_MATCHED`` damages only what its expression names - which is a limit
    right up until the expression names EVERYTHING, and then it is a machine-wide
    impairment wearing a narrow-looking label. MEASURED before this existed:
    ``--block-ip '*'`` dropped every packet to every address and raised NO
    warning, while ``--loss 50``, which merely degrades the link, raised one. The
    blocking expression that cut the network looked safer than the one that
    slowed it down.

    This is the same hole as ``--target *`` (fixed 2026-08-06) seen from the other
    side, and it is answered by the same property: ``Matcher.covers_everything``.
    A narrow block - ``10.*``, ``172.16.0.0/12``, one port - is untouched and
    still bounds its own damage, which is what makes it not a narrowing.
    """
    def live(key):
        return F.is_active(FIELDS[key], s.get(key, DEFAULT_SETTINGS[key]))

    armed = [key for key in F.GLOBALLY_IMPAIRING_KEYS if live(key)]
    armed += [key for key in F.MATCHED_IMPAIRING_KEYS
              if _expression_covers_everything(key, s.get(key, DEFAULT_SETTINGS[key]))]
    # ...and the third case the registry cannot state statically, for the same
    # reason as the second: an upload loss of 50% damages every packet leaving
    # this machine or nothing at all, and which of the two is decided by the
    # switch named in ``Field.live_when``. Both halves have to be read - the
    # value alone would warn about a run that touches nothing every time somebody
    # turns asymmetry back off, and the switch alone would warn about a run whose
    # seven values are all zero.
    armed += [key for key in F.CONDITIONAL_IMPAIRING_KEYS
              if live(FIELDS[key].live_when) and live(key)]
    return tuple(armed)


def changes_traffic(s):
    """Do these settings change anything about the traffic they reach, or is it only watched? Choosing WHOSE
    traffic, or for how long, changes nothing alone."""
    def live(key):
        return F.is_active(FIELDS[key], s.get(key, DEFAULT_SETTINGS[key]))
    return any(live(key) and (not FIELDS[key].live_when or live(FIELDS[key].live_when)) for key in F.IMPAIRING_KEYS)


# The targets an AI assistant's session must name at least one of: a program, an
# address or a port (owner's decision 2026-12-07; ``mcp/act.py``).
AIMING_KEYS = ("target", "dst_ip", "dst_port")


def targeting_is_set(s, keys=None):
    """True when a targeting field names at least one thing to hit.

    ``keys``: the fields asked, ``fields.NARROWING_KEYS`` when None.

    Not a truth test on the fields, and not a truth test on the POSITIVE terms
    either - both readings have been wrong here, in opposite directions:

    * an expression made of nothing but exclusions (``!chrome.exe``) is non-empty
      and still covers the whole machine minus one application;
    * an expression whose positive term covers everything (``*``, ``re:.*``,
      ``>0``) reads as narrow to any truth test and bounds nothing. MEASURED:
      ``--target *`` silenced this warning while ``--loss 100`` alone raised it,
      so the expression that bounded nothing looked safer than no expression.

    ``Matcher.bounds_nothing`` answers both halves, and it is deliberately the
    only thing asked here - reaching for either half alone is how the second case
    got through.

    A malformed expression is treated as no scope at all - it is about to be
    rejected by validation anyway, and the safe reading of "I cannot tell what
    this narrows to" is "it narrows nothing".
    """
    expressions = {key: (kind, field, bounds)
                   for key, kind, field, bounds in MATCH_FIELDS}
    for key in (F.NARROWING_KEYS if keys is None else keys):
        value = s.get(key, DEFAULT_SETTINGS[key])
        if key not in expressions:
            # a narrowing field that is not an expression (the parts of a call): on
            # is a bound, because what it lets through is only the packets of calls
            if F.is_active(FIELDS[key], value):
                return True
            continue
        text = setting_expression(key, value)
        if not text:
            continue
        try:
            matcher = parse_matcher(text, *expressions[key])
        except ValueError:
            continue
        if not matcher.bounds_nothing:
            return True
    return False


def unbounded_impairment(s):
    """True when a run would damage all traffic, with nothing to bound it.

    The condition behind the start-time warning: something is armed that hits
    every packet, no targeting field says WHERE, and no duration says WHEN it
    ends. Blocking is deliberately not enough to clear it - a block bounds its
    own damage and nothing else, so ``--loss 50 --block-ip 10.0.0.1`` is still a
    machine-wide loss run.

    Total by construction: it reads through ``DEFAULT_SETTINGS`` for missing keys
    (an older config file), and ``fields.is_active`` never raises on a value that
    has not been validated yet. A warning that could abort a start would be worse
    than the mode it warns about.
    """
    if not armed_global_impairments(s):
        return False
    if targeting_is_set(s):
        return False
    try:
        duration = float(s.get("duration", 0) or 0)
    except (TypeError, ValueError):
        duration = 0.0
    return duration <= 0


def warn_if_unbounded(s, log):
    """Say the start-time warning through ``log``, if the run has earned it.

    Both interfaces call this rather than each testing the condition and picking
    their own words: one sentence, one condition, so the window and the command
    line cannot drift into telling the user different things about the same run.
    """
    if unbounded_impairment(s):
        log(T("warn.global_impairment"))


def warn_about_late_targeting(s, log):
    """Say that a target misses the first packets of a new connection, where it does."""
    if str(s.get("target") or "").strip() and capture_backend.finds_new_sockets_late():
        log(T("warn.target_first_packets"))


def warn_at_start(s, log):
    """What both interfaces say about these settings when a session starts with them."""
    warn_if_unbounded(s, log)
    warn_about_late_targeting(s, log)


def read_number(field, value, bounds, lang=None):
    """A NUMBER field's value: a length of time also as ``30m``, every other one as a number."""
    read = parse_length if field.length else parse_number
    return read(value, field.label, bounds, lang)


def validate_ranges(s, lang=None):
    """Check every numeric setting against the bounds declared in the registry.

    Raises a translated ``ValueError`` (``errors.field_range``) on the first
    out-of-range value. Shared by the GUI form and the CLI, so ``--loss 250``
    and a typed-in ``250`` fail the same way instead of being silently clamped
    deep inside ``BeanCore``.
    """
    for f in FIELD_DEFS:
        if f.kind != F.NUMBER or f.key not in s:
            continue
        read_number(f, s[f.key], f.bounds, lang)
    return True


def range_errors(s, lang=None):
    """EVERY out-of-range value, as a list of messages. Empty when all are fine.

    The same question as :func:`validate_ranges` asked for the other kind of
    channel, and the difference is not a preference:

    * a form is typed into LIVE, so it reports the field under the cursor and
      nothing else - a list of complaints about fields the user has not reached
      yet is noise;
    * a command line arrives FINISHED. Reporting one problem per run means the
      user fixes it, runs again, and learns about the next one - which is the
      cheapest way to make somebody give up on a tool.

    ``validate_ranges`` keeps raising on the first, unchanged, because that is
    what the form wants and what its callers already expect.
    """
    found = []
    for f in FIELD_DEFS:
        if f.kind != F.NUMBER or f.key not in s:
            continue
        try:
            read_number(f, s[f.key], f.bounds, lang)
        except ValueError as exc:
            found.append(str(exc))
    return found


def settings_from_raw(raw, lang=None):
    """Turn a raw (mostly string) input dict into a validated settings dict.

    This is the ONE conversion used by the GUI form, so the widgets never carry
    parsing rules themselves. Raises a translated ``ValueError``.
    """
    s = dict(DEFAULT_SETTINGS)
    for f in FIELD_DEFS:
        if f.key in raw:
            s[f.key] = coerce_field(f, raw[f.key], lang, bounded=True)
    validate_settings(s, lang)
    return s


# The closed vocabularies of the CHOICE fields. A new CHOICE field without an entry
# here fails on its first value (KeyError) instead of taking any text.
CHOICES = {"filter": tuple(CLI_FILTERS)}


def coerce_field(field, value, lang=None, bounded=False):
    """One value of one setting, as its field's TYPE - the one conversion every door uses.

    The form and a scenario step (``settings_from_raw``) and a config file
    (``_coerce_setting``) used to convert the same value three ways, and they
    disagreed: ``bool("false")`` switched a mode ON, a seed of ``42`` came back as
    ``42.0``, a filter took any text (external review P1-2, P2-4, P2-5). Raises the
    field's own translated ``ValueError``.

    ``bounded`` also checks the field's range - the form's way, first error wins. A
    config file leaves ranges to :func:`range_errors`, which reports all of them.
    """
    kind = field.kind
    if kind == F.NUMBER:
        return read_number(field, value, field.bounds if bounded else None, lang)
    if kind == F.BOOL:
        return parse_bool(value, field.label, lang)
    if kind == F.SEED:
        return parse_seed(value, lang)
    if kind == F.CHOICE:
        return parse_choice(value, CHOICES[field.key], field.label, lang)
    if kind == F.EXPR:
        if isinstance(value, float) and not math.isfinite(value):
            # 1e400 is valid JSON and reads as infinity; as text it became the
            # process NAME "inf" (external review NOWE-3-1). The other kinds
            # already refuse it: it is not 0/1, not whole, not a finite number.
            raise ValueError(translate("errors.field_text_number", lang,
                                       name=field_name(field.label, lang), value=value))
        return setting_expression(field.key, value)
    return str(value or "").strip()          # the schedule: parse_schedule checks it


def validated_patch(raw, lang=None):
    """Validate a PARTIAL settings dict and hand back only the keys it carried.

    A scenario step is a PATCH, not a settings dict: ``Scenario.settings_at``
    layers each step over the state built by the ones before it. Returning a full
    dict here would therefore be a bug with a very quiet symptom - a step that
    says ``{"loss": 10}`` would also reset every OTHER setting to its default, and
    the run would look like it was obeying the file.

    So the validation is done on a full dict (that is the only way to check what
    is cross-field - an expression compiles, a schedule parses) and then the patch
    is cut back out of it. What comes back is the same keys, converted the way the
    form converts them: numbers as numbers, expressions normalised.

    Raises the same translated ``ValueError`` the form raises. That is the point:
    a scenario file and a typed-in value are two doors into the same engine, and
    before this only one of them was locked.
    """
    if not raw:
        return {}
    full = settings_from_raw(raw, lang)
    # `full` starts life as dict(DEFAULT_SETTINGS), so every key the caller was
    # allowed to pass is in it - the scenario validator has already refused
    # anything outside that set, with a spelling hint.
    return {key: full[key] for key in raw}


def validate_settings(s, lang=None):
    """Raise a translated ``ValueError`` if any setting is malformed."""
    build_matchers(s)
    sched = str(s.get("rate_schedule", "") or "").strip()
    if sched:
        parse_schedule(sched)
    validate_ranges(s, lang)
    return True


# A port several programs hold at once is almost always a DISCOVERY protocol, and a
# bare number tells a tester nothing: "5353" reads as a fault, "5353 (mDNS)" reads as
# the ordinary state it is. Not hypothetical - that is exactly how this warning was
# read when it fired (2026-08-01).
#
# The name comes from the MACHINE'S OWN services file through socket.getservbyport,
# not from a table invented here, so it cannot drift from what the OS believes. The
# overlay covers only what that file leaves unhelpful, CHECKED on this machine:
# 5353 is absent from it altogether (the lookup raises - mDNS is IANA / RFC 6762),
# and DHCP is registered under its historical BOOTP names ("bootps" / "bootpc").
_PORT_LABELS = {5353: "mDNS", 67: "DHCP", 68: "DHCP"}


def describe_port(port):
    """``"5353 (mDNS)"`` when the port names a known service, ``"49664"`` when not."""
    try:
        number = int(port)
    except (TypeError, ValueError):
        return str(port)
    label = _PORT_LABELS.get(number)
    if label is None:
        for protocol in ("udp", "tcp"):
            try:
                # Upper-cased because a services file is lower-case by convention
                # ("ssdp", "llmnr") and these are protocol acronyms - left alone they
                # read as a typo next to the overlay's canonical "mDNS".
                label = socket.getservbyport(number, protocol).upper()
                break
            except (OSError, OverflowError, ValueError):
                continue
    return f"{number} ({label})" if label else str(number)


def _warn_about_shared_ports(targeting, log):
    """Say so when the target holds a port other programs hold at the same time.

    The tool decides what to impair from the LOCAL PORT, and the operating
    system's socket table lets several processes own one (``SO_REUSEADDR``: mDNS,
    SSDP, DHCP). On those ports the answer is a coin toss - measured, targeting
    Spotify left its own port 5353 out of scope while targeting msedge pulled
    svchost, Spotify and adb in. Nothing here can fix that; what it can do is stop
    the tool from reporting a clean result over it.

    Two things this used to get wrong, both reported from a real session:

    * **it called the target's own program an "other process".** The subtraction in
      ``ports_shared_with_others`` is by PID, and ``ProcessTargeting`` only ever sees
      PIDs that WON a port in the collapsed map (``targeting.py:117``), so a second
      process of the same program that lost every collapse survives it and prints
      under the target's own name. Measured: targeting ``msedge`` matched pid 55120
      while pid 47664 - also ``msedge.exe`` - came back as somebody else. Those are
      now marked inline rather than silently listed among strangers.
    * **it offered both outcomes when it knew which one applied.** "may break theirs
      as well, or miss the target's" are not equally likely on a given port: if the
      port's collapse WINNER is in the target set the port is in scope and everyone
      on it gets impaired, and if it is not, the target's traffic there is skipped.
      One line each, and the tool says which.

    Said ONCE, on the announcing path (an explicit "apply"), never per resolver
    tick. Best-effort throughout: a diagnostic that raised would break the very
    thing it is describing.
    """
    with crashlog.quiet("settings.shared_ports"):
        # The POLLING table, whatever targeting itself resolves against: the
        # question is about the OS socket table, not about how we learned a port.
        table = portmap.default_table()
        table.refresh_if_stale()
        targeted = targeting.pids()
        shared = ports_shared_with_others(targeted, table)
        if not shared:
            return
        # One read of the winners, so a rebuild between the two calls cannot pair a
        # port with an owner from a different walk.
        winners = table.snapshot()
        own_programs = {str(name).lower() for name in targeting.names()}
        said = False
        for port in sorted(shared):
            winner = winners.get(port)
            if winner is None:
                # The map moved under us and this port is gone from it. A stale
                # diagnostic is worse than none, so say nothing about this one.
                continue
            who = set()
            for pid in shared[port]:
                name = table.name_of(pid) or str(pid)
                if name.lower() in own_programs:
                    name = f"{name} ({T('log.shared_port_same_app')})"
                who.add(name)
            in_scope = winner in targeted
            log(T("log.shared_port_hits" if in_scope else "log.shared_port_misses",
                  port=describe_port(port), who=", ".join(sorted(who)),
                  winner=table.name_of(winner) or str(winner)))
            said = True
        if said:
            log(T("log.shared_port_footer"))


def _kept_fresh(engine, targeting):
    """Is a running session's resolver already rebuilding this very targeting?

    Asked of the resolver and not of ``engine.targeting()``: ``target_for`` stores
    the object it hands out before anything installs it, so "the engine holds it"
    is true for a target nothing resolves yet. By getattr, because this module is
    handed engine doubles (see ``_destination_is_frozen``).
    """
    get = getattr(engine, "resolver", None)
    keeps_fresh = getattr(get() if get is not None else None, "keeps_fresh", None)
    return bool(keeps_fresh is not None and keeps_fresh(targeting))


def apply_targeting(engine, target, log=lambda *_: None, announce=True, live=None):
    """Resolve the target-process expression and point the engine at its ports.

    Shared by ``apply_settings`` and the GUI's target refresher so the lookup,
    its logging and its error handling live in exactly one place.

    ``live`` - asked before anything here touches the engine, and again after the
    synchronous resolve, which can take seconds; when it answers False, nothing
    is installed and nothing is said. The scenario runner passes it: its step can
    outlast STOP, and without this the step installed the previous session's
    target into the next one (see ``ScenarioRunner._owns``) - or, with no target
    in the step, switched the next session's target off.

    Returns the live :class:`~beantester.targeting.ProcessTargeting` (iterable,
    ``len()``-able), or ``None`` when targeting is off / could not be resolved.
    An expression that cannot be read changes nothing: the engine keeps the target
    it had, and that is what is returned.
    The object keeps re-resolving itself while the session runs, so a connection
    the target opens a second from now is impaired too - the old code handed the
    engine a frozen set of ports and everything opened afterwards escaped it.
    """
    if live is not None and not live():
        return None
    matcher = target if hasattr(target, "matches") else None
    if matcher is None:
        expr = str(target or "").strip()
        if not expr:
            engine.set_target(False)
            return None
        try:
            matcher = parse_matcher(expr, KIND_PROCESS, TARGET_FIELD)
        except ValueError as e:
            # Left as it was, like the destination in apply_settings: switching
            # targeting off here means impairing every connection in the filter,
            # which is the widest answer to an expression that could not be read.
            log(f"{T('log.targeting_error')}: {e}")
            return engine.targeting()
    if matcher.is_empty:
        engine.set_target(False)
        return None
    try:
        targeting = engine.target_for(matcher)
    except ImportError:
        log(T("log.targeting_requires_psutil"))
        engine.set_target(False)
        return None
    except Exception as e:                                   # pragma: no cover
        log(f"{T('log.targeting_error')}: {e}")
        return None
    if announce and not _kept_fresh(engine, targeting):
        # ONE synchronous resolve, and only on the announcing path - the explicit
        # "the user applied settings" one. It is needed because the log line below
        # reports what was actually matched, and an unresolved target would always
        # read as "matches nothing" - the very message this project made loud on
        # purpose. The periodic path passes announce=False and never blocks:
        # keeping the port set fresh is the resolver thread's job from then on.
        #
        # ...and not when that job is already being done. A running session's
        # resolver rebuilding this very targeting has it at most one interval old,
        # so the announcement is just as true without it - while a scenario step
        # with the target unchanged paid a whole walk for every step: 1 ms at 1 000
        # sockets, 64 ms at 100 000 (performance review W-B8). A NEW target is a new
        # object (``engine.target_for``) and is still resolved here.
        #
        # Outside the try above, and swallowed: a failed resolve must NOT abort the
        # install. Aborting left the engine holding a new targeting object that the
        # core had never been pointed at - two halves disagreeing about what is
        # being impaired. A stale announcement is a far smaller problem, and the
        # resolver corrects it within a tick.
        with crashlog.quiet("settings.targeting"):
            targeting.refresh()
    if live is not None and not live():
        return None
    engine.set_target(True, targeting)
    if announce:
        if targeting.matched:
            log(f"{T('log.targeting')}: {targeting.describe()} "
                f"({T('log.process_count', n=len(targeting.pids()))}, "
                f"{T('log.port_count', n=len(targeting))})")
            _warn_about_shared_ports(targeting, log)
        else:
            # Loud on purpose: an unmatched target means NOTHING is impaired,
            # and a run in which nothing broke used to look exactly like a run
            # in which everything held up.
            log(T("log.targeting_none"))
    return targeting


def _destination_is_frozen(engine, dst_ip, dst_port):
    """Is this a MID-SESSION destination change against a narrowed driver filter?

    Only then - and only when the value actually differs from what the engine is
    running with. Re-applying the SAME destination is what every "Apply changes"
    does, and refusing that would spam the log and block unrelated edits.

    ``getattr`` throughout because ``apply_settings`` is handed engine doubles in
    the tests and by ``ScenarioRunner``; an object without these attributes simply
    is not running a narrowed capture.
    """
    if not getattr(engine, "is_running", lambda: False)():
        return False
    info = getattr(engine, "session_info", None)
    if not callable(info) or not info().get("narrowed"):
        return False
    core = getattr(engine, "core", None)
    if core is None:                                        # pragma: no cover
        return False
    return (str(getattr(core, "dst_ip", "")) != str(dst_ip)
            or str(getattr(core, "dst_port", "")) != str(dst_port))


def _say_any_port_comes_too_late(engine, g, log):
    """Any port, switched on while the driver hands over the targeted ports only
    (``filters.narrowing_port`` is asked at START): what this computer sends to the
    other ports stays unseen, so an answer that should come in is dropped. Said once,
    when it is switched on; ``getattr`` for the reason ``_destination_is_frozen`` gives."""
    if not (g("nat_filter") and g("nat_filter_any_port")):
        return
    if not (getattr(engine, "is_running", lambda: False)()
            and getattr(engine, "capture_narrowed_to_port", lambda: False)()):
        return
    if not (engine.core.nat_filter and not engine.core.nat_filter_port):
        log(T("log.any_port_too_late", option=T("fields.nat_filter_any_port")))


# The clamp line and the gap line, once per direction that has a loss of its own:
# the download (both ways with asymmetry off), then the upload.
_BURST_LINES_DOWN = ("log.loss_burst_clamped", "log.loss_burst_gap")
_BURST_LINES_UP = ("log.loss_burst_clamped_up", "log.loss_burst_gap_up")


def _depends_on_direction(g):
    """True when a setting acts on one direction, or on whose side a packet is.

    What changes when every packet is upload, MEASURED on the core (2026-10-01,
    a loopback request and its reply, both outbound): Download and the download
    column of the schedule delay nothing; NAT timeout drops only what comes in;
    with separate values for upload, the main ones touch neither packet; Upload
    holds both to one budget (the reply waited twice as long as the request); and
    a target process is affected only in what it sends, because a reply carries
    the OTHER program's port as its local one. Loss, latency and the rest with no
    separate upload values act on both packets, so they alone say nothing.
    """
    return bool(g("down") or g("up") or g("asym") or g("nat_timeout")
                or str(g("rate_schedule") or "").strip()
                or str(g("target") or "").strip())


def sees_what_goes_out(g):
    """Does the traffic filter hand over what this computer SENDS? NAT filtering
    learns from it where answers may come from, so with "Inbound only" it would know
    of no sending at all and drop every UDP packet coming in - DNS answers included -
    while ``settings_the_filter_leaves_out`` says it changes nothing. Switched off in
    the engine instead, which makes that sentence true. A filter this does not know
    is validation's to report; it counts as seeing, as it did before this check."""
    admits = FILTER_ADMITS.get(str(g("filter")))
    return admits is None or admits.lets_through(OUTBOUND)


def settings_the_filter_leaves_out(s):
    """``[(sentence key, missing trait, field keys), ...]``: what the filter starves.

    The traffic filter is applied IN THE DRIVER, so a setting that needs what it
    leaves out never sees a packet: "SYN drop" with the UDP filter, "Download" with
    "Outbound only", a port with the ICMP filter. The session then changes less than
    the form says, or nothing at all, and that reads as a broken tool.

    Read from the registry on both sides - ``filters.FILTER_ADMITS`` says what a
    filter lets through, ``Field.needs`` what a field needs - so a field is covered
    by declaring its needs once. One entry per sentence and missing trait, its
    fields in registry order; a field with two needs counts once, for the first one
    left out. Two sentences because the consequence differs: an impairment with no
    packet changes nothing (``log.filter_skips_setting``), a targeting field with no
    packet selects nothing (``log.filter_skips_scope``).

    Total, like ``unbounded_impairment``: it reads through ``DEFAULT_SETTINGS``, and
    a filter it does not know or an expression that does not compile give nothing -
    validation reports those, and a warning that could abort a start would be worse
    than the run it warns about.
    """
    def g(key):
        return s.get(key, DEFAULT_SETTINGS[key])

    admits = FILTER_ADMITS.get(str(g("filter")))
    if admits is None:
        return []
    groups = {}
    for field in FIELD_DEFS:
        missing = _need_left_out(field, g, admits)
        if missing is not None:
            sentence = ("log.filter_skips_setting" if field.impairs or field.parameter_of
                        else "log.filter_skips_scope")
            groups.setdefault((sentence, missing), []).append(field.key)
    return [(sentence, missing, tuple(keys))
            for (sentence, missing), keys in groups.items()]


def say_what_the_filter_leaves_out(s, log):
    """``settings_the_filter_leaves_out`` through ``log``, one line per entry.

    Said, never refused, like every other line ``apply_settings`` says: refusing
    would break a run somebody meant.
    """
    shown = T(i18n_key_for(str(s.get("filter", DEFAULT_SETTINGS["filter"]))))
    where = section_name(F.SECTION_BY_ID[FIELDS["filter"].section].label)
    for sentence, missing, keys in settings_the_filter_leaves_out(s):
        names = ", ".join(_name_and_section(FIELDS[key]) for key in keys)
        log(T(sentence, filter=shown, traffic=T("filters.lacks_" + missing), fields=names,
              where=where))


def _need_left_out(field, g, admits):
    """The first of ``field.needs`` the filter leaves out, while the field is in play."""
    if not field.needs or not _in_play(field, g):
        return None
    for need in field.needs:
        if not admits.lets_through(need) and _asks_for(field, need, g(field.key)):
            return need
    return None


def _in_play(field, g):
    """Is the field set AND read? Set, its switch on (``live_when``), not made inert
    by another field (``overridden_by``: Download under a schedule) and, for a
    parameter, its gate armed (``fields.gate_armed_by``: Reject without any block).
    Each of those already says "this does nothing" on its own, and saying it a
    second time for the filter would be noise."""
    def on(key):
        return F.is_active(FIELDS[key], g(key))
    return (on(field.key)
            and (not field.live_when or on(field.live_when))
            and (not field.overridden_by or not on(field.overridden_by))
            and (not field.parameter_of
                 or any(on(key) for key in F.gate_armed_by(field.parameter_of))))


def _asks_for(field, need, value):
    """Does this value ask for ``need``? Always, but for a port expression and ports.

    decide() asks a port expression about a packet with no port at all (ICMP) - in
    step 2 for the destination and 2c for the block - and only its own verdict says
    whether that packet passes: "443", and even "*", turn it away, "!53" lets it
    through (measured 2026-11-13). So the same matcher is asked the same question
    here. One that does not compile asks for nothing (see the caller).
    """
    if need != PORTS or field.expr_kind != KIND_INT:
        return True
    try:
        matcher = parse_matcher(setting_expression(field.key, value), field.expr_kind,
                                field.label, field.bounds)
    except ValueError:
        return False
    return not matcher.matches(None)


def _name_and_section(field):
    """A field's name inside a sentence, with the section it sits in.

    Always the section, not only for the two labels two fields share ("Port" and
    "IP", destination and blocking): "Media" or "Checks (STUN)" say nothing without
    "Call targeting" next to them, and the section is also where to look for it.
    """
    return T("log.field_in_section", field=field_name(field.label),
             section=section_name(F.SECTION_BY_ID[field.section].label))


def _say_what_the_burst_loss_will_do(g, log):
    """Two things a person cannot read off the two fields in front of them.

    Said at APPLY time, before the run, because both of them are the difference
    between "the tool is broken" and "the tool did what it was told":

    * **Some pairs are impossible.** Runs of five cannot carry 90% loss - runs
      that short leave too little room between them - so the pair is clamped and
      the run delivers less loss than the field asks for. Silently delivering a
      different number than the one on screen is the exact failure this project
      keeps removing, and the arithmetic behind the clamp lives in ONE place
      (``core.burst_loss_params``), which is the same place that answers here.
      Below 50% loss this can never fire.
    * **A long run can put the runs far apart.** 0.1% loss in runs of 1000 is one
      run per million packets, which on a quiet connection is hours. The settings
      look reasonable and nothing happens, which reads exactly like a broken
      tool. So the run length AND the expected distance between runs are said out
      loud, in packets, which is the unit the field is in.

    Total loss says neither: every packet goes, so there are no runs to describe
    (``burst_loss_params`` answers None), the same silence as a run length with no
    loss at all.

    Per DIRECTION, which is the half that was missing (external review, P3-4).
    The run length is one field (ADR 2026-09-01), but each direction walks its own
    chain derived from its own loss, so an upload loss the runs cannot carry is
    clamped exactly like a download one - and was, in silence. The upload is said
    only with asymmetry on: off, its values are not read at all, and a line about
    them would describe a link this session is not producing. A function of its
    own so ``apply_settings`` gains no branch.
    """
    _say_burst_loss_for(g("loss"), g("loss_burst"), _BURST_LINES_DOWN, log)
    if g("asym"):
        _say_burst_loss_for(g("loss_up"), g("loss_burst"), _BURST_LINES_UP, log)


def _say_burst_loss_for(loss_pct, mean_burst, keys, log):
    """One direction's two lines; ``keys`` names its clamp line and its gap line."""
    loss = to_number(loss_pct) / 100.0
    params = burst_loss_params(loss, to_number(mean_burst))
    if params is None:
        return
    clamped_key, gap_key = keys
    _p, _r, achievable = params
    if achievable < loss:
        log(T(clamped_key, burst=number_string(mean_burst),
              asked=number_string(loss_pct),
              delivered=number_string(round(achievable * 100.0, 2))))
    # Packets per cycle: one run of `mean_burst` for every `mean_burst/achievable`
    # packets that go past. Rounded to whole packets - the field is in packets and
    # a fractional one would read as precision this cannot have.
    gap = to_number(mean_burst) / achievable
    if math.isfinite(gap):              # a loss of 1e-306 % has no gap a float can hold
        log(T(gap_key, burst=number_string(mean_burst), gap=number_string(round(gap))))


def _batch(engine):
    """Hold the core's lock across a whole apply - when there is a core to ask.

    ``getattr`` for the same reason ``_destination_is_frozen`` below uses it, and
    it is not defensive habit: ``apply_settings`` is handed engine doubles by the
    tests and by ``ScenarioRunner``'s fakes, and an object without a ``core`` is
    simply not running one. A passthrough on ``BeanEngine`` instead would have to
    be mirrored by every one of those doubles to keep them working.
    """
    batch = getattr(getattr(engine, "core", None), "batch", None)
    return batch() if callable(batch) else nullcontext()


# What ``apply_settings`` below does NOT apply: the keys a session takes at START
# (the seed with them) and the ones that never reach the engine at all. Read from
# the registry, so a new start-only field joins by being declared. A scenario step
# carrying one is warned about when the file loads (external review P3-12).
NOT_APPLIED_LIVE = tuple(f.key for f in FIELD_DEFS if f.start_only or f.ui_only)

# The destination a narrowed capture took at START: the driver's filter holds it.
NARROWED_DESTINATION = ("dst_ip", "dst_port")


def fixed_while_running(new, now, narrowed=False):
    """The keys of ``new`` that differ from ``now`` and that a running session cannot
    take, sorted; empty when all of the change can apply live.

    The start-only keys, and the destination when the capture was narrowed to it
    (``narrowed``): one rule for every caller that changes a session it did not
    start - the command line's ``--mcp-session``, the window's AI assistant link
    and the MCP server, which checks it before it asks either."""
    fixed = NOT_APPLIED_LIVE + (NARROWED_DESTINATION if narrowed else ())
    return sorted(key for key in fixed if new.get(key) != now.get(key))


def _compiled_payload(g, log):
    """The two payload-size matchers, compiled before the batch opens, or ``None``.

    ``None`` is "leave the scope as it was", for an expression that could not be
    read - the rule the destination follows in ``apply_settings``, and for the same
    reason: switching a scope OFF widens the session to everything it was sparing.
    """
    try:
        return compile_payload(setting_expression("payload_udp", g("payload_udp")),
                               setting_expression("payload_tcp", g("payload_tcp")))
    except ValueError as e:
        log(f"{T('log.filter_skipped')}: {e}")
        return None


def apply_settings(engine, s, log=lambda *_: None, live=None):
    """Configure the engine from a flat settings dict (shared by GUI and CLI).

    ``live`` - asked once more right before the batch, and handed to
    :func:`apply_targeting`; see there.

    Applied as ONE batch, under a single hold of the core's lock: the setters used
    to take and release it one at a time, so a packet decided in the middle was
    judged by a mixture of the old configuration and the new. See
    :meth:`BeanCore.batch` - including what that batch deliberately does NOT
    cover, which is process targeting.

    ``filter`` and ``duration`` are deliberately NOT applied here: both belong to
    the session and are consumed by ``BeanEngine.start()``. Applying them live
    (via "Apply changes" or a scenario step) would either re-open the divert or
    move a deadline the engine is already counting against.
    """
    g = lambda k: s.get(k, DEFAULT_SETTINGS[k])
    # -- prepare: everything that can take time, or say something ------------- #
    # Nothing below this comment touches the engine, and that is the shape of the
    # fix. Compiling an expression, parsing a schedule and writing a log line all
    # happen BEFORE the batch opens, so what the batch holds `core._lock` for is
    # assignments and nothing else. The log lines come out in the order they
    # always did - only their interleaving with the setters is gone, and setters
    # do not log.
    _say_what_the_burst_loss_will_do(g, log)
    dst_ip = setting_expression("dst_ip", g("dst_ip"))
    dst_port = setting_expression("dst_port", g("dst_port"))
    # With the driver filter narrowed, the destination fields are START-ONLY, and
    # this is the one place that can enforce it. The handle's filter is fixed when
    # it opens, so accepting a new destination here would leave the DRIVER holding
    # the old, narrower filter while decide() judged by the new one: traffic the
    # user just asked to impair would never arrive, and every counter would read
    # healthy. Refusing out loud is the only honest option - silently applying half
    # of it is the failure mode this whole audit exists to remove.
    dest = None                                 # None = leave the destination alone
    if _destination_is_frozen(engine, dst_ip, dst_port):
        log(T("log.dest_frozen_while_narrowed"))
    else:
        try:
            dest = (bool(dst_ip or dst_port), *compile_endpoint(dst_ip, dst_port))
        except ValueError as e:
            # Tolerant like the schedule below - a scenario thread must not die of it
            # - but NEVER by switching the destination off: off means "impair
            # everything", so a field that could not be read widened the session to
            # the whole machine (external review, P3-13). It is left as it was. The
            # GUI and the CLI validate up front, and an accepted regex stays accepted
            # (matchers._accepted_regex), so a user does not reach this.
            log(f"{T('log.filter_skipped')}: {e}")
            dest = None
    # The same shape as the pair below, and said for the same reason: two "only"
    # switches that exclude each other leave nothing to aim at, the symptom is a
    # session that changes nothing, and that looks like a broken tool rather than
    # like the tool doing what it was told.
    if g("ipv4_only") and g("ipv6_only"):
        log(T("log.ipv4_and_ipv6_only"))
    payload = _compiled_payload(g, log)         # None = leave the payload scope alone
    # Both at once is a legal request - it is the union of two impairments, the
    # same as --loss 100 - but it is far more likely to be a mistake, and the
    # symptom (nothing but loopback moves) looks like the tool is broken rather
    # than like the tool doing what it was told. Said out loud, once per apply,
    # instead of being refused: refusing would break a run somebody meant.
    if g("lan_mode") and g("internet_only"):
        log(T("log.lan_and_internet_only"))
    # Said out loud for the same reason as the two above, and it is the one trap
    # asymmetry brings that no counter would reveal: a one-way traffic filter is
    # applied IN THE DRIVER, so the other direction is never handed over at all.
    # Half the values the user just typed would then describe traffic this
    # session cannot see, the summary would still list them, and the numbers on
    # screen would look like the tool ignoring its own form.
    if g("asym") and g("filter") in ("out", "in"):
        log(T("log.asym_one_way_filter"))
    # The same trap from the other side (external review, P2-13): the driver hands
    # over BOTH directions of a loopback conversation as outbound - measured, see
    # the RST builder in core.py - so with the loopback filter nothing is download.
    if g("filter") == "loopback" and _depends_on_direction(g):
        log(T("log.loopback_all_upload"))
    say_what_the_filter_leaves_out(s, log)
    _say_any_port_comes_too_late(engine, g, log)
    block_ip = setting_expression("block_ip", g("block_ip"))
    block_port = setting_expression("block_port", g("block_port"))
    block = None                                # None = leave the block alone
    try:
        block = (bool(block_ip or block_port), *compile_endpoint(block_ip, block_port),
                 bool(g("block_reject")))
    except ValueError as e:
        # Tolerant like destination above, and by the same rule: a field that could
        # not be read is left as it was, mode included, rather than guessed at.
        log(f"{T('log.filter_skipped')}: {e}")
    try:
        schedule = parse_schedule(g("rate_schedule"))
    except ValueError as e:
        log(f"{T('log.schedule_skipped')}: {e}")
        schedule = []

    # -- apply: one lock hold, so no packet sees half of this ----------------- #
    # A scenario step that stopped being the timeline while it prepared (see
    # ``live``) must not put its values into whatever session runs now.
    if live is not None and not live():
        return
    with _batch(engine):
        engine.set_params(g("loss"), g("corrupt"), g("dup"),
                          g("latency"), g("jitter"), g("down"), g("up"))
        engine.set_buffer(g("buffer"))
        engine.set_loss_burst(g("loss_burst"))
        # Inside the same batch as set_params: the two describe one link seen
        # from its two ends, and a packet judged between them would get the new
        # download values with the previous upload ones.
        engine.set_asymmetry(bool(g("asym")), g("loss_up"), g("corrupt_up"),
                             g("dup_up"), g("latency_up"), g("jitter_up"),
                             g("spike_prob_up"), g("spike_ms_up"))
        if dest is not None:
            engine.set_dest(*dest)
        engine.set_ip_family(bool(g("ipv4_only")), bool(g("ipv6_only")))
        engine.set_call_parts(bool(g("call_checks")), bool(g("call_turn_control")),
                              bool(g("call_media")))
        if payload is not None:
            engine.set_payload(*payload)
        engine.set_lan(bool(g("lan_mode")))
        engine.set_internet_only(bool(g("internet_only")))
        if block is not None:
            engine.set_block(*block)
        engine.set_advanced(g("syn_drop"), g("max_size"))
        engine.set_spike(g("spike_prob"), g("spike_ms"))
        engine.set_nat(g("nat_timeout"))
        engine.set_nat_filter(bool(g("nat_filter")) and sees_what_goes_out(g),
                              bool(g("nat_filter_any_port")))
        engine.set_rst(g("rst_prob"), g("rst_cooldown"))
        engine.set_flap(g("flap_period") > 0, g("flap_period"), g("flap_down"),
                        bool(g("flap_hold")))
        engine.set_schedule(schedule)
        # A bare core keeps no list of connections, so it has nothing to count.
        getattr(engine, "count_affected", lambda _on: None)(changes_traffic(s))

    # OUTSIDE the batch, deliberately, and this is the boundary of what "atomic"
    # means here: resolving a target walks the socket table, which this project
    # has measured at 1.7 s cold, and the capture thread waits for whatever the
    # core's lock is holding. So the impairment parameters and the gates change
    # as one, and process targeting follows a moment later. A scenario step may
    # legally carry `target`, so that window is real rather than theoretical -
    # closing it would mean holding the packet path across an OS walk, which is
    # the trade this refuses to make. See BeanCore.batch.
    apply_targeting(engine, str(g("target")).strip(), log, live=live)


def _expected_shape(key, lang=None):
    """Plain-language description of what a numeric setting accepts.

    Read from the registry, so a field whose bounds change says the new ones
    without anybody remembering this message exists.

    Under ``fields.`` and not ``errors.`` on purpose: these are sentence
    FRAGMENTS, pasted into a message that supplies the capital letter and the
    full stop. Keeping them out of the ``errors.`` namespace is what lets
    ``test_every_error_reads_like_a_sentence`` run without an exception list.
    """
    field = FIELDS.get(key)
    kind = field.kind if field is not None else F.NUMBER
    if kind == F.BOOL:
        return translate("fields.expects_bool", lang)
    if kind == F.SEED:
        return translate("fields.expects_seed", lang)
    if kind == F.CHOICE:
        return translate("fields.expects_choice", lang, choices=", ".join(CHOICES[key]))
    if kind == F.EXPR:
        return translate("fields.expects_text", lang)
    bounds = field.bounds if field is not None else None
    if not bounds:
        return translate("fields.expects_number", lang)
    if field.length:
        return translate("fields.expects_length", lang, min=length_text(bounds[0]), max=length_text(bounds[1]))
    return translate("fields.expects_number_range", lang,
                     min=number_string(bounds[0]), max=number_string(bounds[1]))


def _coerce_setting(key, value):
    """A config-file value as its field's type (:func:`coerce_field`), or an error
    saying what the setting takes.

    A config file is user input: a string where a number is expected must
    produce a clear, translated error instead of a TypeError deep inside
    ``apply_settings`` (which crashed the CLI with a raw traceback). Expression
    fields are text by design and take a bare number too (older config files
    stored ``dst_port`` as an int); ranges are left to ``range_errors``.
    """
    try:
        return coerce_field(FIELDS[key], value)
    except ValueError as exc:
        # Say what the setting DOES take, not just that this is not it. The
        # registry already knows - the form has been telling people "must be
        # between 0 and 100" for as long as it has existed, while the config
        # loader said only "invalid" for the very same value.
        raise ValueError(translate("errors.bad_config_value", None,
                                   field=key, value=repr(value),
                                   expected=_expected_shape(key))) from exc


def load_config_file(path):
    # Through jsonfile.load_json, which turns every way a parser can fail into
    # ValueError - the exception this function's caller in cli.py already maps to
    # exit code CONFIG. Deliberately NOT read_json: that one QUARANTINES a broken
    # file, and this path is handed an arbitrary file the user named on the command
    # line. Renaming somebody's file because we could not parse it is not our call.
    data = load_json(path)
    if not isinstance(data, dict):
        # Valid JSON of the wrong shape. Without this check the next statement
        # reaches ``data.items()`` and raises AttributeError - and the CLI catches
        # ValueError and OSError, so the user got a raw Python traceback and exit
        # RUNTIME(1) where the contract says CONFIG(3), against a comment in
        # ``cli.py`` promising "a clear CLI error, never a raw traceback".
        # A settings file that is a JSON ARRAY is not exotic: it is what anything
        # writing one-entry-per-line produces.
        raise ValueError(f"expected a JSON object, got {type(data).__name__}")
    return settings_from_object(data)


def settings_from_object(data):
    """The settings a config object describes, on top of the defaults: the rule of
    a ``--config`` file, for one that never was a file (an AI assistant's session
    hands its settings over a pipe, ``clicontrol.py``). ``ValueError`` names the
    first problem.
    """
    # A name this build does not know used to be dropped in silence, which is the
    # worst of the three possible answers: `{"loss": 10, "latancy": 300}` loaded
    # clean, --dry-run called the file valid, and the run went out with latency 0.
    # Nothing anywhere said so. ``scenario.py`` closed exactly this hole for its
    # own keys; this is the same rule one file over, and this is the file people
    # hand-write (the README has a recipe for validating them in a pipeline).
    #
    # The cost, stated plainly because it is real: a file from a NEWER build that
    # carries a setting this one lacks now fails instead of loading the part it
    # understands. That trade goes the other way for ``ui.json``, where unknown
    # keys are kept on purpose - but that file is written by the program and read
    # key by key, so a typo cannot happen and forward compatibility is the only
    # thing at stake. Here a typo is the common case. Anything this tool wrote
    # loads either way: ``save_config_file`` emits exactly the known key set.
    unknown = [k for k in data if k not in DEFAULT_SETTINGS]
    if unknown:
        close = difflib.get_close_matches(unknown[0], DEFAULT_SETTINGS, n=1)
        if len(unknown) == 1 and close:
            raise ValueError(translate("errors.config_unknown_setting_hint", None,
                                       field=unknown[0], suggestion=close[0]))
        raise ValueError(translate("errors.config_unknown_setting", None,
                                   field=", ".join(sorted(unknown))))
    s = dict(DEFAULT_SETTINGS)
    s.update({k: _coerce_setting(k, v) for k, v in data.items()})
    return s


def save_config_file(path, settings):
    s = dict(DEFAULT_SETTINGS)
    s.update({k: settings[k] for k in DEFAULT_SETTINGS if k in settings})
    error = write_json(path, s)
    if error:
        raise OSError(error)


def non_profile_active(s):
    """i18n labels of active settings a profile will NOT store.

    Derived from ``fields.FIELD_DEFS`` (``in_profile``) instead of the
    hand-written tuple the GUI used to carry - a new field can no longer be
    forgotten here and silently lost on profile save.
    """
    labels = []
    for key, label in F.NON_PROFILE_FIELDS:
        field = FIELDS[key]
        default = DEFAULT_SETTINGS[key]
        value = s.get(key, default)
        if field.kind == F.BOOL:
            active = bool(value) != bool(default)
        elif field.kind == F.NUMBER:
            try:
                active = float(value or 0) != float(default or 0)
            except (TypeError, ValueError):
                active = True
        elif field.kind == F.SEED:
            active = str(value).strip() not in ("", "-1", "None")
        else:
            active = str(value or "").strip() != str(default or "").strip()
        if active and label not in labels:
            labels.append(label)
    return labels
