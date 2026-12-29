"""Field registry - THE single source of truth for every settings field.

Adding a setting means adding ONE entry here (plus its i18n keys and, for now,
its argparse flag). Everything else is derived:

  * the Control page form (widgets, labels, units, live validation)  - ``gui/form.py``
  * reading/writing the widgets                                      - ``gui.App``
  * type coercion and range validation                               - ``settings.validate``
  * which fields a profile stores / warns about                      - ``PROFILE_FIELDS``
  * the filter-expression registry (``settings.MATCH_FIELDS``)       - view over this table

``SECTIONS`` describes how the fields are grouped on the Control page; the page
is a renderer of this table, not a hand-written form.

Layering: this module depends only on ``matchers`` (expression kinds),
``processes`` (the target field's i18n key), ``utils`` (number formatting for
``widget_value``) and ``filters`` (what a traffic filter lets through, for
``Field.needs``) - no tkinter, no i18n lookups at import time.
"""
from typing import NamedTuple, Optional, Tuple

from .filters import INBOUND, NETWORK, OUTBOUND, PORTS, TCP, UDP
from .matchers import KIND_INT, KIND_IP, KIND_PROCESS, PAYLOAD_BOUNDS, PORT_BOUNDS
from .processes import TARGET_FIELD
from .utils import number_string

# -- field kinds ----------------------------------------------------------- #
NUMBER = "number"        # float, optional inclusive bounds
BOOL = "bool"            # checkbox
EXPR = "expr"            # filter expression (matchers.py)
CHOICE = "choice"        # combobox (traffic filter)
SCHEDULE = "schedule"    # "dur:down:up, ..." (settings.parse_schedule)
SEED = "seed"            # int, empty == -1 == "random"

PCT = (0.0, 100.0)
MS = (0.0, 600000.0)
RATE = (0.0, 10000000.0)          # KB/s, 0 = unlimited
SECONDS = (0.0, 86400.0)
RESET_S = (0.0, 3600.0)           # how long a reset lasts: RST cooldown, a scenario action

# -- blast radius ---------------------------------------------------------- #
# What a field does to traffic, so that "is this run about to damage everything
# on this machine?" is answered from the registry instead of from a list some
# later session has to remember to update.
#
# Every value below is taken from the GATE in BeanCore.decide() that reads the
# field, not from its name. Three states, because two cannot describe blocking:
IMPAIRS_ALL = "all"          # armed alone, this damages every captured packet
IMPAIRS_MATCHED = "matched"  # armed alone, this damages only what it names itself
#
# The trap this encodes: a field that merely PARAMETRISES an impairment arms
# nothing. `spike_ms` without `spike_prob`, `flap_down` without `flap_period`
# and `rst_cooldown` without `rst_prob` all sit behind their trigger's gate
# (decide() steps 4, 5 and 10), so treating them as impairments would warn about
# a run that damages nothing - and a warning that cries wolf is worse than none.


class Field(NamedTuple):
    """One setting: how it is typed, validated, labelled and rendered."""
    key: str                       # settings key (== DEFAULT_SETTINGS key)
    kind: str
    label: str                     # i18n key of the field label
    section: str                   # SECTIONS id it belongs to
    unit: str = ""                 # literal unit shown after the entry ("ms", "%")
    unit_key: str = ""             # i18n key of the unit, when it needs translating
    bounds: Optional[Tuple[float, float]] = None
    expr_kind: str = ""            # KIND_* for kind == EXPR
    width: int = 8                 # entry width in characters
    tip: str = ""                  # i18n key of the tooltip
    hint: str = ""                 # i18n key of the greyed hint next to the entry
    in_profile: bool = False       # stored by a user profile / built-in preset
    preset_key: str = ""           # short key a preset/profile stores it under ("" = key)
    # Whole row, or share one? ``None`` = decide from the kind, which is what
    # nearly every field wants: a checkbox, a dropdown or an expression carries a
    # long label and would be clipped in half a card (``gui/form.py::SPAN_KINDS``).
    # Say ``False`` to override that and PAIR the field with its neighbour - the
    # two LAN switches read as a pair and are short enough to sit side by side.
    span: bool | None = None       # True = own row, False = share, None = by kind
    cli: str = ""                  # argparse flag (without "--")
    overridden_by: str = ""        # key of a field that makes this one inert
    override_note: str = ""        # i18n key explaining the override, shown in the form
    start_only: bool = False       # consumed by BeanEngine.start(): locked mid-session
    ui_only: bool = False          # the ENGINE never sees it: a view setting, applied live
    help_title: str = ""           # i18n key of the "?" help-sheet title (optional)
    help_body: str = ""            # i18n key of the "?" help-sheet body (optional)
    impairs: str = ""              # "" | IMPAIRS_ALL | IMPAIRS_MATCHED (see above)
    narrows: bool = False          # bounds what EVERY later impairment can reach
    # Key of the impairment this field only SHAPES. A parameter sits behind its
    # trigger's gate in decide(), so it arms nothing by itself - which is why it
    # must not declare ``impairs`` (that would warn about a run damaging nothing).
    # Naming the trigger instead of leaving the field blank is what lets the
    # pass-through suite derive its own sweep: see PARAMETER_KEYS below, and
    # tests/test_passthrough.py::test_a_parameter_at_its_maximum_still_damages_nothing,
    # which used to be two field names typed out by hand in that file.
    parameter_of: str = ""
    # Key of a SWITCH that must be on for this field to reach the packet path at
    # all. Different from ``overridden_by``, which names a field that makes this
    # one inert when it IS set - this names one that makes it inert when it is
    # NOT. It exists because the blast-radius question cannot be answered
    # statically for such a field: an upload loss of 50% damages every packet
    # going out, or nothing whatsoever, and which of the two is decided by
    # another field's value. See ``settings.armed_global_impairments``, which
    # already carries one case the registry cannot state on its own.
    live_when: str = ""
    # Key of the field this one is the other direction's counterpart of. The form
    # copies that field's value across when ``live_when`` is switched on, which is
    # what makes the second set of boxes never blank: switching it on describes
    # the same link it described a moment ago, and only an edit changes anything.
    mirror_of: str = ""
    # What the traffic FILTER has to let through for this field to have anything to
    # act on: traits from ``filters`` (TCP, UDP, PORTS, INBOUND, OUTBOUND, NETWORK),
    # ALL of them. Taken from the gate in decide() that reads the field, like
    # ``impairs``, never from its name. A filter that leaves one out is said at
    # apply (``settings.say_what_the_filter_leaves_out``): "SYN drop" with the UDP
    # filter changes no packet, and silence there reads as a broken tool.
    needs: Tuple[str, ...] = ()
    # A length of time a person sets, so it also takes ``30m``, ``1h 30m`` and ``1:30:00``
    # (``validators.seconds_from``). Stored as the seconds it means, like any number.
    length: bool = False


FIELD_DEFS = (
    # -- traffic ----------------------------------------------------------- #
    Field("filter", CHOICE, "frames.traffic", "traffic",
          tip="tips.filter", span=True, cli="filter", start_only=True),
    # IMPAIRS_ALL, and it is the least obvious entry in this table: LAN mode reads
    # like a scope ("only the local network") and is the exact opposite. decide()
    # step 2b DROPS every packet whose remote end is public, so this flag alone,
    # with the whole rest of the form at zero, cuts the machine's internet.
    # span=False on both: they are one decision seen from two sides, so they sit
    # side by side rather than stacked with a card's width of nothing beside each.
    # A BOOL would take a whole row by kind - see fields.Field.span.
    # needs NETWORK, both of them: loopback survives either switch (step 2b), so
    # with the loopback filter they cut nothing.
    Field("lan_mode", BOOL, "fields.lan_mode", "traffic",
          tip="tips.lan_mode", span=False, cli="lan-mode", impairs=IMPAIRS_ALL,
          needs=(NETWORK,)),
    # The mirror of the line above, and IMPAIRS_ALL for the same reason: on its
    # own, with the whole rest of the form at zero, it cuts every local address
    # this machine talks to. Loopback survives (utils.is_lan_ip).
    #
    # 🔴 The CLI flag may not begin with "lan-". MEASURED: a second --lan-*
    # option makes the abbreviation --lan ambiguous, and argparse then REFUSES it
    # with exit 2 - so naming it --lan-cut would silently break a documented
    # shortcut of --lan-mode (allow_abbrev stays on: ADR 2026-08-02).
    Field("internet_only", BOOL, "fields.internet_only", "traffic",
          tip="tips.internet_only", span=False, cli="internet-only",
          impairs=IMPAIRS_ALL, needs=(NETWORK,)),

    # -- target process ---------------------------------------------------- #
    # needs PORTS whatever the expression says: step 1 finds a process by its
    # local port, and a packet without one (ICMP) is turned away before any
    # expression is asked.
    Field("target", EXPR, TARGET_FIELD, "target_process", expr_kind=KIND_PROCESS,
          width=34, tip="tips.target_process", hint="fields.target_example",
          span=True, cli="target", narrows=True, needs=(PORTS,)),

    # -- speed limit ------------------------------------------------------- #
    # A throughput schedule REPLACES the constant limits (BeanCore._current_rates
    # takes its rates from the schedule steps). That was documented but invisible:
    # the two fields sat there looking live while the engine ignored them.
    # Step 11 takes the rate by direction: download for what comes in, upload for
    # what goes out - hence the one direction each needs.
    Field("down", NUMBER, "fields.download", "speed_limit", unit="KB/s",
          bounds=RATE, tip="tips.down_limit", in_profile=True, cli="down",
          overridden_by="rate_schedule", override_note="fields.schedule_overrides",
          impairs=IMPAIRS_ALL, needs=(INBOUND,)),
    Field("up", NUMBER, "fields.upload", "speed_limit", unit="KB/s",
          bounds=RATE, tip="tips.up_limit", in_profile=True, cli="up",
          overridden_by="rate_schedule", override_note="fields.schedule_overrides",
          impairs=IMPAIRS_ALL, needs=(OUTBOUND,)),
    # The link buffer for the speed limit: how much queueing delay a rate-limited
    # link may build up before it drops (bufferbloat), in ms. 0 = unbounded. It
    # applies to the constant limits AND to a schedule, so it is NOT
    # overridden_by the schedule.
    #
    # in_profile even though it is the one profile field that cannot impair
    # anything on its own: both readers sit inside `if rate > 0` (core.decide
    # steps 11 and 12), so with no speed limit it touches no packet. It belongs
    # to a profile anyway, because `down`/`up` do: the buffer is what decides
    # whether that same limit shows up as DELAY or as LOSS, and a profile that
    # stored the limit without it stored half the link.
    Field("buffer", NUMBER, "fields.buffer", "speed_limit", unit="ms",
          bounds=MS, width=8, tip="tips.buffer", hint="fields.buffer_hint",
          span=True, cli="buffer", in_profile=True,
          help_title="dialogs.buffer_help_title", help_body="dialogs.buffer_help"),

    # -- latency ----------------------------------------------------------- #
    # preset_key: presets and profiles have stored these two under short names
    # since the first version. The file on disk is a frozen format (a profile
    # written by any release must still load), so the short names stay and the
    # registry declares them instead of a second table doing the translation.
    Field("latency", NUMBER, "fields.latency", "latency", unit="ms",
          bounds=MS, tip="tips.latency", in_profile=True, preset_key="lat",
          cli="latency", impairs=IMPAIRS_ALL),
    # jitter arms on its own: decide() step 10 spreads the delay around a latency
    # of zero and clamps the negative half back to 0, so the packet still waits.
    Field("jitter", NUMBER, "fields.jitter", "latency", unit="ms",
          bounds=MS, tip="tips.jitter", in_profile=True, preset_key="jit",
          cli="jitter", impairs=IMPAIRS_ALL),
    # A spike IS latency - an occasional large one - so it belongs next to the
    # steady value and the jitter around it, not among the NAT/connection knobs
    # it used to sit with. Nothing outside this registry knew where they lived:
    # every other reader (core, settings, summary, repro, presets, the GUI's
    # variable wiring) goes by the field KEY.
    Field("spike_prob", NUMBER, "fields.spike_prob", "latency", unit="%",
          bounds=PCT, width=6, tip="tips.spike", in_profile=True,
          cli="spike-prob", impairs=IMPAIRS_ALL),
    Field("spike_ms", NUMBER, "fields.spike_ms", "latency", unit="ms",
          bounds=MS, width=8, tip="tips.spike", in_profile=True,
          cli="spike-ms", parameter_of="spike_prob"),

    # -- impairments ------------------------------------------------------- #
    Field("loss", NUMBER, "fields.loss", "impairments", unit="%",
          bounds=PCT, width=6, tip="tips.loss", in_profile=True, cli="loss",
          impairs=IMPAIRS_ALL),
    # How the loss above is DISTRIBUTED, not how much of it there is: the average
    # number of packets lost in a row. 0 spreads it evenly, which is what this
    # tool did before the field existed and is still the default.
    #
    # parameter_of="loss" and NOT impairs: decide() step 8 reads it behind
    # `self.loss > 0`, so a run length on its own damages nothing and calling it
    # an impairment would warn about a session that changes no packet.
    #
    # in_profile because burstiness is a property of the LINK, exactly like the
    # flapping pair and the buffer: a profile that stored "5% loss" without
    # saying whether it arrives evenly or in runs stored half of what the link
    # does to an application.
    #
    # The 1000-packet ceiling is a JUDGEMENT, not a measurement. It is far past
    # anything a transport notices (a run of 1000 is a multi-second outage on
    # most flows) and it keeps the derived gap between runs inside numbers a
    # person can read.
    Field("loss_burst", NUMBER, "fields.loss_burst", "impairments",
          unit_key="fields.unit_pkt_off", bounds=(0.0, 1000.0), width=6,
          tip="tips.loss_burst", in_profile=True, cli="loss-burst",
          parameter_of="loss", help_title="dialogs.loss_burst_help_title",
          help_body="dialogs.loss_burst_help"),
    Field("corrupt", NUMBER, "fields.corruption", "impairments", unit="%",
          bounds=PCT, width=6, tip="tips.corrupt", in_profile=True, cli="corrupt",
          impairs=IMPAIRS_ALL),
    Field("dup", NUMBER, "fields.duplication", "impairments", unit="%",
          bounds=PCT, width=6, tip="tips.dup", in_profile=True, cli="dup",
          impairs=IMPAIRS_ALL),

    # -- asymmetry (separate values for the upload direction) -------------- #
    # A SWITCH rather than "leave it empty to mean the same as download". An
    # empty numeric field means zero everywhere else in this program, and in a
    # repro command the inheritance would not be visible at all - so the reading
    # a newcomer would give an empty box is the one that would be wrong. With the
    # switch off nothing here is read and the form is the form it always was;
    # turning it on copies the download values across, so the second set is never
    # blank and never has to be explained.
    #
    # It arms nothing on its own (every value below defaults to 0, and this
    # switch only decides WHICH set of values applies), so it declares no
    # ``impairs`` - see tests/test_passthrough.py.
    Field("asym", BOOL, "fields.asym", "asymmetry",
          tip="tips.asym", span=True, cli="asym", in_profile=True,
          help_title="dialogs.asym_help_title", help_body="dialogs.asym_help"),
    # 🔴 ``impairs=IMPAIRS_ALL`` **and** ``live_when="asym"`` on all seven.
    # Both halves are load-bearing and each alone is wrong:
    #   * without ``impairs``, ``--asym --loss-up 50`` cuts half the traffic on
    #     this machine and raises NO blast-radius warning, because the download
    #     loss it would look at is zero. That is the rule this project puts in
    #     red: never damage traffic globally without saying so.
    #   * without ``live_when``, a value left behind after the switch goes back
    #     off warns about a run that touches nothing - and that is not a corner,
    #     it is what toggling the switch off normally leaves behind.
    # ``settings.armed_global_impairments`` reads both.
    Field("latency_up", NUMBER, "fields.latency_up", "asymmetry", unit="ms",
          bounds=MS, tip="tips.latency_up", in_profile=True, preset_key="lat_up",
          cli="latency-up", impairs=IMPAIRS_ALL, live_when="asym",
          mirror_of="latency"),
    Field("jitter_up", NUMBER, "fields.jitter_up", "asymmetry", unit="ms",
          bounds=MS, tip="tips.jitter_up", in_profile=True, preset_key="jit_up",
          cli="jitter-up", impairs=IMPAIRS_ALL, live_when="asym",
          mirror_of="jitter"),
    Field("spike_prob_up", NUMBER, "fields.spike_prob_up", "asymmetry", unit="%",
          bounds=PCT, width=6, tip="tips.spike_up", in_profile=True,
          cli="spike-prob-up", impairs=IMPAIRS_ALL, live_when="asym",
          mirror_of="spike_prob"),
    # Parameter of the spike ABOVE it, exactly as spike_ms is of spike_prob: it
    # sits behind that gate in decide() step 10 and arms nothing by itself.
    Field("spike_ms_up", NUMBER, "fields.spike_ms_up", "asymmetry", unit="ms",
          bounds=MS, width=8, tip="tips.spike_up", in_profile=True,
          cli="spike-ms-up", parameter_of="spike_prob_up", live_when="asym",
          mirror_of="spike_ms"),
    Field("loss_up", NUMBER, "fields.loss_up", "asymmetry", unit="%",
          bounds=PCT, width=6, tip="tips.loss_up", in_profile=True,
          cli="loss-up", impairs=IMPAIRS_ALL, live_when="asym",
          mirror_of="loss"),
    Field("corrupt_up", NUMBER, "fields.corruption_up", "asymmetry", unit="%",
          bounds=PCT, width=6, tip="tips.corrupt_up", in_profile=True,
          cli="corrupt-up", impairs=IMPAIRS_ALL, live_when="asym",
          mirror_of="corrupt"),
    Field("dup_up", NUMBER, "fields.duplication_up", "asymmetry", unit="%",
          bounds=PCT, width=6, tip="tips.dup_up", in_profile=True,
          cli="dup-up", impairs=IMPAIRS_ALL, live_when="asym",
          mirror_of="dup"),

    # -- flapping ---------------------------------------------------------- #
    # in_profile: the outage is PERIODIC and phase-locked to the session start
    # (core.decide step 5), so a profile carrying these two reproduces a link
    # that drops out on a cadence - which is what a satellite handover or a
    # flaky uplink actually looks like, and what no other profile field can say.
    Field("flap_period", NUMBER, "fields.period", "flapping", unit="s",
          bounds=SECONDS, width=6, tip="tips.flap", in_profile=True,
          cli="flap-period", impairs=IMPAIRS_ALL),
    Field("flap_down", NUMBER, "fields.flap_down_pct", "flapping", unit="%",
          bounds=PCT, width=6, tip="tips.flap", in_profile=True,
          cli="flap-down", parameter_of="flap_period"),
    # What an outage does with the packets that arrive during it: drop them (off,
    # and what this tool always did) or keep them and deliver them when the link
    # comes back - a handover, a radio that sleeps between beacons. A PARAMETER of
    # the outage, so no `impairs`: decide() step 5 reads it behind the same gate as
    # the downtime percent, and on its own it touches no packet. A checkbox, not a
    # drop/hold dropdown, for the reason given at `block_reject`.
    #
    # in_profile for the reason the pair above is: a profile that stored the
    # cadence without saying whether the link loses or delays what it could not
    # carry stored half of what that link does to an application.
    Field("flap_hold", BOOL, "fields.flap_hold", "flapping",
          tip="tips.flap_hold", cli="flap-hold", in_profile=True,
          parameter_of="flap_period"),

    # -- destination ------------------------------------------------------- #
    Field("dst_ip", EXPR, "fields.ip", "destination", expr_kind=KIND_IP,
          width=26, tip="tips.dest", span=True, cli="dst-ip", narrows=True),
    # needs PORTS only while the expression turns a portless packet away - "443"
    # does, "!53" does not (settings.say_what_the_filter_leaves_out asks the
    # matcher, as step 2 does). Same for block_port below, in step 2c.
    Field("dst_port", EXPR, "fields.port", "destination", expr_kind=KIND_INT,
          bounds=PORT_BOUNDS, width=18, tip="tips.dest", span=True, cli="dst-port",
          narrows=True, needs=(PORTS,)),
    # Which address family the targeting covers - part of the same question as
    # the IP field above it, which is why it lives in this card and not next to
    # "LAN mode" and "Internet only". Those two CUT traffic (impairs=all); these
    # two only say what is aimed at, and a reader who takes the wrong one of those
    # meanings ends up believing the tool blocks a whole protocol.
    #
    # 🔴 NOT narrows=True, and that is a safety decision rather than an omission.
    # "IPv4 only" still reaches every IPv4 connection on the machine, so counting
    # it as a bound would silence the blast-radius warning for a session that has
    # bounded nothing - the same hole `--target *` was fixed for on 2026-08-06.
    #
    # span=False on both: one decision seen from two sides, so they share a row
    # (a BOOL takes a whole row by kind - see Field.span), and the section carries
    # columns=2 for them. Both at once is legal and means "nothing qualifies";
    # settings.apply_settings says so once, like the LAN/Internet pair.
    Field("ipv4_only", BOOL, "fields.ipv4_only", "destination",
          tip="tips.ipv4_only", span=False, cli="ipv4-only"),
    Field("ipv6_only", BOOL, "fields.ipv6_only", "destination",
          tip="tips.ipv6_only", span=False, cli="ipv6-only"),

    # -- part of a call ---------------------------------------------------- #
    # Which parts of a call (ICE: WebRTC and the like) the impairments reach, read
    # from the packet's bytes in decide() step 2 (ice.call_part). None on = no such
    # scope; any on = only those parts. The bytes do not name the program, so any
    # program's STUN is a check, in a call or not (the target process narrows that).
    #
    # narrows=True, unlike the family pair above, and the difference is the point:
    # "IPv4 only" still reaches every IPv4 connection, while these reach only STUN,
    # TURN control and a call's media. STUN and TURN control prove themselves (a
    # whole message, the magic cookie, the exact length), and media counts only on a
    # flow that has carried STUN, so QUIC, VPNs on DTLS and this session's own HTTPS
    # stay out.
    # needs UDP: step 2 turns TCP away outright, and ice.call_part reads nothing
    # that is not plainly UDP.
    Field("call_checks", BOOL, "fields.call_checks", "call",
          tip="tips.call_checks", cli="call-checks", narrows=True, needs=(UDP,)),
    Field("call_turn_control", BOOL, "fields.call_turn_control", "call",
          tip="tips.call_turn_control", cli="call-turn-control", narrows=True,
          needs=(UDP,)),
    Field("call_media", BOOL, "fields.call_media", "call",
          tip="tips.call_media", cli="call-media", narrows=True, needs=(UDP,)),

    # -- payload size ------------------------------------------------------ #
    # Which packets the impairments reach, by how many bytes of data they carry
    # (wire.payload_length, read in decide() step 2). One field per protocol and
    # not one field with a protocol switch: "UDP 64-1472 and TCP that carries
    # data" is one session, and a switch could not say it. Filling in one leaves
    # the other protocol alone; both empty = no such scope.
    #
    # 🔴 NOT narrows=True, for the reason the address-family pair is not: ">=0"
    # still reaches every UDP packet on the machine, so counting this as a bound
    # would silence the blast-radius warning for a session that bounded nothing.
    #
    # 🔴 The flags are --payload-udp / --payload-tcp and not --udp-payload /
    # --tcp-payload. MEASURED: those two would make the abbreviations --u (today
    # --up) and --t (--target) ambiguous, and argparse refuses an ambiguous one
    # with exit 2 (allow_abbrev stays on: ADR 2026-08-02).
    Field("payload_udp", EXPR, "fields.payload_udp", "payload", unit="B",
          expr_kind=KIND_INT, bounds=PAYLOAD_BOUNDS, width=18, tip="tips.payload",
          span=True, cli="payload-udp", needs=(UDP,)),
    Field("payload_tcp", EXPR, "fields.payload_tcp", "payload", unit="B",
          expr_kind=KIND_INT, bounds=PAYLOAD_BOUNDS, width=18, tip="tips.payload",
          span=True, cli="payload-tcp", needs=(TCP,)),

    # -- blocking (firewall) ---------------------------------------------- #
    # Drop traffic to matching destinations outright. IP OR port (each takes part
    # only when non-empty), applied after the targeting gate - see BeanCore.decide
    # step 2c. Same expression fields as destination targeting; distinct because
    # this DROPS rather than merely scoping what gets impaired.
    #
    # IMPAIRS_MATCHED, not IMPAIRS_ALL, and not `narrows` either: blocking damages
    # only the destinations it names, so a run whose only impairment is a block is
    # already bounded - but that bound is its own. It does NOT scope loss, latency
    # or anything else, which is why these two need a state of their own instead
    # of counting as targeting.
    Field("block_ip", EXPR, "fields.ip", "block", expr_kind=KIND_IP,
          width=26, tip="tips.block", span=True, cli="block-ip",
          impairs=IMPAIRS_MATCHED),
    Field("block_port", EXPR, "fields.port", "block", expr_kind=KIND_INT,
          bounds=PORT_BOUNDS, width=18, tip="tips.block", span=True, cli="block-port",
          impairs=IMPAIRS_MATCHED, needs=(PORTS,)),
    # A PARAMETER of the block, so no `impairs`: on its own it blocks nothing and
    # `unbounded_impairment` must not warn about a run that damages nothing. It
    # names `block_ip` because a parameter names one trigger and the pair is one
    # gate - `block_active` is set from either field, and step 2c reads them as an
    # OR (`GATE_ARMED_BY` below says so to the readers that need the whole gate).
    # A checkbox rather than a drop/reject dropdown: CHOICE is not a general
    # kind in this form (it is the traffic filter wearing one - see
    # gui/form.py), two values are a checkbox, and if a third mode ever arrives
    # (ICMP port-unreachable for UDP) that is the moment to generalise it, with a
    # second user to design against.
    # needs TCP and OUTBOUND: step 2c answers only an outgoing TCP packet.
    Field("block_reject", BOOL, "fields.block_reject", "block",
          tip="tips.block_reject", cli="block-reject", parameter_of="block_ip",
          needs=(TCP, OUTBOUND)),

    # -- advanced ---------------------------------------------------------- #
    # needs TCP: step 7 drops a SYN, and only TCP has one.
    Field("syn_drop", NUMBER, "fields.syn_drop", "advanced", unit="%",
          bounds=PCT, width=6, tip="tips.syn", cli="syn-drop", impairs=IMPAIRS_ALL,
          needs=(TCP,)),
    Field("max_size", NUMBER, "fields.max_size", "advanced",
          unit_key="fields.unit_b_off", bounds=(0.0, 65535.0), width=8,
          tip="tips.mtu", cli="max-size", impairs=IMPAIRS_ALL),
    # needs PORTS and INBOUND: step 3 keeps a flow by its ports and drops only
    # what comes in after the mapping expired.
    Field("nat_timeout", NUMBER, "fields.nat_timeout", "advanced",
          unit_key="fields.unit_s_off", bounds=SECONDS, width=6,
          tip="tips.nat", cli="nat-timeout", impairs=IMPAIRS_ALL,
          needs=(PORTS, INBOUND)),
    # needs PORTS and INBOUND: step 3 drops only what comes in, keyed by its ports.
    # OUTBOUND too: it learns from what goes out where answers may come from, and
    # with "Inbound only" apply_settings switches it off rather than drop every
    # UDP answer (settings.sees_what_goes_out). NETWORK: loopback is spared.
    Field("nat_filter", BOOL, "fields.nat_filter", "advanced",
          tip="tips.nat_filter", cli="nat-filter", impairs=IMPAIRS_ALL,
          needs=(PORTS, INBOUND, OUTBOUND, NETWORK)),
    # A PARAMETER, like block_reject: on its own it filters nothing. No needs of its
    # own, unlike block_reject: they would be exactly nat_filter's, so a filter that
    # starves one would name both in the same sentence, the second saying nothing new.
    Field("nat_filter_any_port", BOOL, "fields.nat_filter_any_port", "advanced",
          tip="tips.nat_filter_any_port", cli="nat-filter-any-port",
          parameter_of="nat_filter"),
    # needs TCP: step 4 runs only `if is_tcp`.
    Field("rst_prob", NUMBER, "fields.rst", "advanced", unit="%",
          bounds=PCT, width=6, tip="tips.rst", cli="rst-prob", impairs=IMPAIRS_ALL,
          needs=(TCP,)),
    Field("rst_cooldown", NUMBER, "fields.rst_cooldown", "advanced", unit="s",
          bounds=RESET_S, width=6, tip="tips.rst_cooldown", cli="rst-cooldown",
          parameter_of="rst_prob"),

    # -- schedule ---------------------------------------------------------- #
    Field("rate_schedule", SCHEDULE, "fields.schedule", "schedule", width=34,
          tip="tips.schedule", span=True, cli="rate-schedule", impairs=IMPAIRS_ALL),

    # -- session ----------------------------------------------------------- #
    # Applied at START only, exactly like "filter" - so, exactly like "filter",
    # the widget is LOCKED while a session runs. Editing a deadline the engine is
    # already counting against does nothing, and a field that quietly does nothing
    # is worse than a disabled one.
    Field("duration", NUMBER, "fields.duration", "session", unit="s",
          bounds=SECONDS, width=8, tip="tips.duration", hint="fields.duration_hint",
          span=True, cli="duration", start_only=True, length=True),

    # -- tables ------------------------------------------------------------ #
    # How many rows a table will show at most. The tables are virtualised (only
    # the visible slice is rendered), so this is NOT a rendering budget any more -
    # it is a guard on the pure-Python filter+sort that still runs over the whole
    # model. 0 = no limit. It used to be a hard-coded 400, which quietly turned
    # "here are your connections" into "here are 400 of your connections".
    #
    # ui_only: this one never reaches the engine (apply_settings does not read it)
    # and the tables re-read it on every refresh, so typing a new value ALREADY
    # applied it. Leaving it in the dirty signature lit up "Apply changes" and
    # promised to apply something that was applied a keystroke ago - a button that
    # lies about the state of the session is worse than no button. It is an
    # exception, but a DECLARED one: when the settings window arrives, it takes
    # every field marked ui_only and nothing else has to change.
    Field("row_limit", NUMBER, "fields.row_limit", "tables",
          # A BARE unit, because the hint below already says "0 = no limit" and the
          # two together read as the same sentence twice. `unit_b_off` and
          # `unit_s_off` keep the "(0=off)" inside the unit precisely because those
          # fields have no hint to carry it - this one was the only field with both.
          unit_key="fields.unit_rows", bounds=(0.0, 1000000.0), width=10,
          tip="tips.row_limit", hint="fields.row_limit_hint", span=True,
          cli="row-limit", ui_only=True),

    # start_only for the same reason `filter` is (convention 7): this folds the
    # destination expressions INTO the handle's WinDivert filter, and a handle's
    # filter is fixed when it opens. Changing the destination mid-session with
    # this on would leave the driver holding the OLD, narrower filter while
    # decide() judged by the new one - traffic the user just asked to impair
    # would never arrive, with every counter reading healthy. apply_settings
    # refuses that change out loud instead.
    # No hint: a BOOL never renders one (gui/form.py returns before the hint
    # line), so the one this field used to declare was written, translated into
    # both languages and shown to nobody - which is why its tooltip had grown
    # into a wall trying to say everything at once. Guarded by
    # tests/test_field_registry.py::test_only_fields_that_can_show_a_hint_declare_one.
    Field("narrow_filter", BOOL, "fields.narrow_filter", "scope",
          tip="tips.narrow_filter", span=True,
          cli="narrow-filter", start_only=True),

    # -- reproduction ------------------------------------------------------ #
    # start_only: the GUI and the CLI seed the engine once, just before
    # BeanEngine.start(), and "Apply changes" never does - so a seed typed
    # mid-session changed nothing while it looked applied (owner decision D-30).
    Field("seed", SEED, "fields.seed", "repro", width=12, tip="tips.seed",
          hint="fields.seed_hint", cli="seed", start_only=True),
)

FIELDS = {f.key: f for f in FIELD_DEFS}


class Section(NamedTuple):
    """A group of fields on a form surface (one collapsible panel)."""
    id: str
    label: str                      # i18n key of the panel title
    fields: Tuple[str, ...] = ()
    toggle: str = ""                # i18n key of the "enable" checkbox ("" = none)
    columns: int = 2
    extra: str = ""                 # id of a page-specific extra-widget builder
    # Which surface renders this section. "control" = the Control page; "settings"
    # = the Settings window. The registry stays the single source of truth: a new
    # settings field is one entry marked surface="settings", and it renders itself
    # there (widget, label, unit, live validation) exactly like a Control field.
    surface: str = "control"


SECTIONS = (
    # Profiles sit at the TOP on purpose: "pick a preset -> START" is the first
    # thing a new user does (it is the on-ramp the README leads with), so the
    # preset picker must be the first thing they see - not the last section after
    # a dozen panels of NAT/MTU/RST jargon.
    Section("profiles", "frames.profiles", (), columns=1, extra="profiles"),
    # Two columns so the pair of LAN switches shares a row; the filter dropdown
    # above them still spans both, because a CHOICE takes a row by kind.
    Section("traffic", "frames.traffic", ("filter", "lan_mode", "internet_only"),
            columns=2),
    # No "enable" checkbox: an empty target already means "all traffic", so the
    # checkbox was a switch that did nothing but take a click (same for the two
    # sections below).
    Section("target_process", "frames.target_process", ("target",),
            columns=1, extra="target"),
    Section("speed_limit", "frames.speed_limit", ("down", "up", "buffer"), columns=2),
    Section("latency", "frames.latency",
            ("latency", "jitter", "spike_prob", "spike_ms"), columns=2),
    # Two columns, not three: it puts "Loss" and the run length that shapes it
    # on ONE row, with corruption and duplication on the next. Three columns
    # would split the pair across a row boundary, and two fields that answer
    # "how much" and "in what shape" read as one setting or as neither.
    Section("impairments", "frames.impairments",
            ("loss", "loss_burst", "corrupt", "dup"), columns=2),
    # Its own card rather than a second value beside each field it mirrors. The
    # two sections above pair their fields on purpose - "Loss" sits next to the
    # run length that shapes it, latency next to its jitter - and interleaving an
    # upload value into those rows would break every one of those pairs to gain
    # an adjacency that only matters while the switch is on. One card, one
    # switch, and the seven values it governs read as the one thing they are.
    Section("asymmetry", "frames.asymmetry",
            ("asym", "latency_up", "jitter_up", "spike_prob_up", "spike_ms_up",
             "loss_up", "corrupt_up", "dup_up"), columns=2),
    Section("flapping", "frames.flapping",
            ("flap_period", "flap_down", "flap_hold"), columns=2),
    # columns=2 for the family pair only: both expression fields above carry
    # span=True and keep a row each regardless, so this changes nothing they do.
    Section("destination", "frames.destination",
            ("dst_ip", "dst_port", "ipv4_only", "ipv6_only"), columns=2),
    # Right after the destination: both say what is aimed at, one by the remote end
    # and this one by what the packet is. One column, because each label names a
    # protocol and the three read as a list.
    Section("call", "frames.call",
            ("call_checks", "call_turn_control", "call_media"), columns=1, extra="call"),
    # The third way of saying what is aimed at: by how much data a packet carries.
    Section("payload", "frames.payload", ("payload_udp", "payload_tcp"), columns=1),
    Section("block", "frames.block", ("block_ip", "block_port", "block_reject"),
            columns=1),
    Section("advanced", "frames.advanced",
            ("syn_drop", "max_size", "nat_timeout", "rst_prob", "rst_cooldown",
             "nat_filter", "nat_filter_any_port"),
            columns=2, extra="advanced"),
    Section("schedule", "frames.schedule", ("rate_schedule",), columns=1),
    Section("session", "frames.session", ("duration",), columns=1),
    # Table row limit lives in the Settings window, not on the Control page: it is
    # a view preference (ui_only, applied live), not part of the traffic scenario.
    Section("tables", "frames.tables", ("row_limit",), columns=1, surface="settings"),
    # Scope lives in the Settings window rather than on the Control page: these
    # are session-wide choices about what the tool takes in and shows, not
    # impairments being dialled in.
    # ONE card holding BOTH switches, through the ``extra`` builder: "Capture
    # only the targeted traffic" is a registry field (CLI flag, travels in a
    # config file) and "Show only the targeted traffic" is a ui.json preference,
    # so they cannot share a registry - but they must share a card. Rendered
    # apart, in two panels a few rows away from each other, they read as two
    # spellings of the same switch, and only one of them changes what the tool
    # captures. The extra also carries the live verdict for the first one.
    Section("scope", "frames.scope", ("narrow_filter",), columns=1,
            surface="settings", extra="scope"),
    Section("repro", "frames.repro", ("seed",), columns=1, extra="repro"),
)

# Sections split by surface. The Control page and the Settings window are both
# renderers of this one table (see gui/form.py::ControlForm(sections=...)).
SECTION_BY_ID = {s.id: s for s in SECTIONS}
CONTROL_SECTIONS = tuple(s for s in SECTIONS if s.surface == "control")
SETTINGS_SECTIONS = tuple(s for s in SECTIONS if s.surface == "settings")


# -- derived views (never hand-maintain these lists) ------------------------ #
def fields_of_kind(kind):
    return tuple(f for f in FIELD_DEFS if f.kind == kind)


def expression_fields():
    """Filter-expression fields, in registry order (drives MATCH_FIELDS)."""
    return fields_of_kind(EXPR)


PROFILE_FIELDS = tuple(f.key for f in FIELD_DEFS if f.in_profile)
# View settings the engine never receives (see Field.ui_only). They are applied the
# moment they are typed, so they must not make the form look "unapplied".
UI_ONLY_KEYS = frozenset(f.key for f in FIELD_DEFS if f.ui_only)
NON_PROFILE_FIELDS = tuple((f.key, f.label) for f in FIELD_DEFS if not f.in_profile)

# Blast-radius views over the registry (see IMPAIRS_ALL above). These exist so that
# "does this run damage everything?" has ONE answer: settings.unbounded_impairment
# reads them, and tests/test_passthrough.py derives its pass-through invariant from
# them, so a new impairment is declared once instead of remembered twice.
IMPAIRING_KEYS = tuple(f.key for f in FIELD_DEFS if f.impairs)
# Damages every captured packet WHENEVER IT IS SET - nothing else has to be
# switched on first, so the registry can answer the blast-radius question from
# the value alone.
GLOBALLY_IMPAIRING_KEYS = tuple(f.key for f in FIELD_DEFS
                                if f.impairs == IMPAIRS_ALL and not f.live_when)
# ...and the ones where it cannot: the same damage, but only while the switch
# named by ``live_when`` is on. Kept out of the tuple above so that a value left
# behind by a switch that is now off is not reported as armed - and folded back
# in by ``settings.armed_global_impairments``, which is the only place that has
# the other field's value to look at.
CONDITIONAL_IMPAIRING_KEYS = tuple(f.key for f in FIELD_DEFS
                                   if f.impairs == IMPAIRS_ALL and f.live_when)
# Damages only what it NAMES - which stops being a limit the moment the expression
# names everything. `settings.armed_global_impairments` promotes one of these to a
# global impairment when its expression covers the whole space; see it for why.
MATCHED_IMPAIRING_KEYS = tuple(f.key for f in FIELD_DEFS if f.impairs == IMPAIRS_MATCHED)
NARROWING_KEYS = tuple(f.key for f in FIELD_DEFS if f.narrows)
# Fields that only SHAPE an impairment (see Field.parameter_of). They damage
# nothing on their own, and the pass-through suite proves exactly that by turning
# each of them up to its maximum with every impairment still off - a stronger
# statement than the two names it used to keep in a list of its own.
PARAMETER_KEYS = tuple(f.key for f in FIELD_DEFS if f.parameter_of)
# What ARMS a parameter's gate, where that is more than the trigger it names.
# Blocking is one gate read as an OR of its two expressions (decide() step 2c), so
# "Refuse blocked connections" waits on either; every other parameter waits on its
# trigger alone. Beside ``parameter_of`` rather than in it: that names ONE trigger,
# which the pass-through suite turns up with every impairment off.
GATE_ARMED_BY = {"block_ip": ("block_ip", "block_port")}


def gate_armed_by(trigger):
    """The fields any one of which arms the gate ``trigger`` names."""
    return GATE_ARMED_BY.get(trigger, (trigger,))


def overriding_field(field):
    """The field that makes ``field`` inert, or None."""
    return FIELDS.get(field.overridden_by) if field.overridden_by else None


def widget_value(key, value):
    """A stored profile value, in the form its widget variable expects.

    Both loops that fill the form from a preset or a profile used to call
    ``number_string`` on every value, which held only for as long as every
    profile field WAS a number. The asymmetry switch is a checkbox, and
    ``number_string(False)`` is the string ``"0"`` - a value real tkinter
    coerces back to False by luck, and one that a profile storing the switch ON
    would have delivered as ``"1"`` and that would have worked for the same
    wrong reason. The next checkbox to join the profile scope would have
    inherited the bug in silence.

    Here rather than in the GUI because it is a property of the FIELD, and it
    lives beside ``off_value`` for the same reason: both answer "what does this
    field's value look like" from the registry, without a widget in sight.
    """
    return bool(value) if FIELDS[key].kind == BOOL else number_string(value)


def off_value(field):
    """Value a field takes when its section's 'enable' toggle is unchecked."""
    if field.kind in (EXPR, SCHEDULE):
        return ""
    if field.kind == BOOL:
        return False
    return 0


def is_active(field, value):
    """True when the field carries a meaningful (non-off) value."""
    if field.kind in (EXPR, SCHEDULE, CHOICE):
        return bool(str(value or "").strip())
    if field.kind == BOOL:
        return bool(value)
    if field.kind == SEED:
        return str(value).strip() not in ("", "-1", "None")
    try:
        return float(value or 0) != 0.0
    except (TypeError, ValueError):
        return bool(str(value).strip())
