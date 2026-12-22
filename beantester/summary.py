"""Human-readable, translated one-line summary of the active impairments.

``settings_summary`` is a list of parts in the reading order of the form. A part that is
"value set -> one phrase" is a row in a ``_plain_parts`` table; one with a condition of its
own is a function that returns its phrases, or an empty list when it has nothing to say.
"""
from .core import burst_loss_params
from .i18n import translate
from .settings import (DEFAULT_SETTINGS, parse_schedule, sees_what_goes_out,
                       setting_expression)
from .utils import number_string
from .validators import number_or_zero


def _plain_parts(g, tr, num, pairs):
    """One phrase per ``(key, phrase)`` pair whose value is not zero."""
    return [tr(phrase, v=num(key)) for key, phrase in pairs if number_or_zero(g(key))]


def _loss_parts(g, tr, num, key):
    """One direction's loss, with its run length right after it.

    The run length is one field, but whether it SHAPES a direction depends on that
    direction's loss. It is asked of the function that decides it rather than compared
    against a threshold here, so the strip cannot claim runs the engine is not
    producing - at 100% loss, for one, there are none.
    """
    if not number_or_zero(g(key)):
        return []
    parts = [tr("summary.loss", v=num(key))]
    if burst_loss_params(number_or_zero(g(key)) / 100.0,
                         number_or_zero(g("loss_burst"))) is not None:
        parts.append(tr("summary.loss_burst", v=num("loss_burst")))
    return parts


def _damage_parts(g, tr, num, up=""):
    """What one direction does to its packets; ``up`` is "_up" for the upload's fields."""
    return (_plain_parts(g, tr, num, (("latency" + up, "summary.latency"),
                                      ("jitter" + up, "summary.jitter")))
            + _loss_parts(g, tr, num, "loss" + up)
            + _plain_parts(g, tr, num, (("corrupt" + up, "summary.corrupt"),
                                        ("dup" + up, "summary.dup"))))


def _spike_part(g, tr, num, up=""):
    """The latency spikes: a chance and a size, and both have to be there."""
    if not (number_or_zero(g("spike_prob" + up)) and number_or_zero(g("spike_ms" + up))):
        return []
    return [tr("summary.spikes", ms=num("spike_ms" + up), p=num("spike_prob" + up))]


def _upload_parts(g, tr, num):
    """The upload half of the description, or nothing when the link is symmetric.

    An asymmetric run with every upload value at zero still says so. Silence there would
    be the misleading answer: the reader would take the numbers above to apply in both
    directions, which is exactly what they no longer do.
    """
    if not g("asym"):
        return []
    inner = _damage_parts(g, tr, num, "_up") + _spike_part(g, tr, num, "_up")
    if not inner:
        return [tr("summary.asym_up_clean")]
    return [tr("summary.asym_up", v=", ".join(inner))]


def _is_scheduled(g):
    """Whether a speed schedule is running. Text that is not one runs nothing."""
    try:
        return bool(parse_schedule(str(g("rate_schedule")).strip()))
    except ValueError:
        return False


def _flap_part(g, tr, num):
    if not (number_or_zero(g("flap_period")) and number_or_zero(g("flap_down"))):
        return []
    return [tr("summary.flap_hold" if g("flap_hold") else "summary.flap", v=num("flap_period"))]


# The parts of a call, in the order of their switches on the form.
CALL_PARTS = (("call_checks", "summary.call_checks"),
              ("call_turn_control", "summary.call_turn_control"),
              ("call_media", "summary.call_media"))


def _nat_filter_part(g, tr):
    """NAT filtering and how strict it is, or nothing with it off - by the switch, or by
    a traffic filter that hides what goes out, as ``apply_settings`` has it. The any-port
    switch is its parameter, so alone it says nothing."""
    if not g("nat_filter") or not sees_what_goes_out(g):
        return []
    return [tr("summary.nat_filter_any_port" if g("nat_filter_any_port")
               else "summary.nat_filter")]


def _call_part(g, tr):
    """``["call only: checks, media"]``, or nothing with no call scope. One phrase
    for all three, since "only" said once per part would contradict itself."""
    named = [tr(phrase) for key, phrase in CALL_PARTS if g(key)]
    return [tr("summary.call", v=", ".join(named))] if named else []


def _payload_part(g, tr):
    """``["payload only: UDP 64-1472, TCP !0"]``, or nothing with no payload scope.
    One phrase for both fields, like the parts of a call."""
    named = [f"{name} {text}" for name, text in (
        ("UDP", setting_expression("payload_udp", g("payload_udp"))),
        ("TCP", setting_expression("payload_tcp", g("payload_tcp")))) if text]
    return [tr("summary.payload", v=", ".join(named))] if named else []


def _target_parts(g, tr):
    """What the session is aimed at: a process, then a destination."""
    target = str(g("target")).strip()
    parts = [tr("summary.target", v=target)] if target else []
    dst_ip = setting_expression("dst_ip", g("dst_ip"))
    dst_port = setting_expression("dst_port", g("dst_port"))
    if dst_ip or dst_port:
        parts.append(tr("summary.dest", v=dst_ip or tr("summary.any_ip"))
                     + (f":{dst_port}" if dst_port else ""))
    return parts


def _block_part(g, tr):
    """The block rule, read the way the engine applies it.

    A packet is blocked when its address matches OR its port does. Written as
    ``address:port`` - the shape of the destination rule, where it does mean both
    at once - "blocking 203.0.113.0/24:8080,9090" said the opposite of what
    happens (external review, P3-5).
    """
    block_ip = setting_expression("block_ip", g("block_ip"))
    block_port = setting_expression("block_port", g("block_port"))
    if block_ip and block_port:
        return [tr("summary.block_either", ip=block_ip, port=block_port)]
    if block_port:
        return [tr("summary.block", v=tr("summary.any_ip")) + f":{block_port}"]
    return [tr("summary.block", v=block_ip)] if block_ip else []


# The plain on/off switches, in the reading order of the form: which traffic is aimed at
# (the family pair), then which address classes are cut.
SWITCHES = (("ipv4_only", "summary.ipv4_only"), ("ipv6_only", "summary.ipv6_only"),
            ("lan_mode", "summary.lan"), ("internet_only", "summary.internet_only"))


# "No impairment" said after each prefix: a stopped window describes what START
# would do, so it must not say "Active" (UX audit 2026-11-13, UX-GUI-013).
NONE_KEYS = {"summary.prefix_preview": "summary.none_preview",
             "summary.prefix_pending": "summary.none_pending"}


def settings_summary(s, lang=None, prefix_key="summary.prefix"):
    """Return a readable description of the active impairments in the given language.

    ``prefix_key`` lets the GUI say *what* the description refers to: the running
    session (``summary.prefix``), an unstarted form (``summary.prefix_preview``)
    or edits that have not been applied yet (``summary.prefix_pending``).
    """
    g = lambda k: s.get(k, DEFAULT_SETTINGS[k])
    tr = lambda key, **kw: translate(key, lang, **kw)
    # number_string, NOT "%.0f": rounding to whole units turned "0.5% loss" into
    # "0% loss" (and 0.9 KB/s into 1 KB/s) - the preview strip contradicted the
    # very fields it was describing.
    # Every number here - this one and each test below - is read through
    # number_or_zero, the reading the engine gets: "2,5" is 2.5 there, and
    # float() made it "no impairment" in the strip (external review P1-7).
    num = lambda k: number_string(number_or_zero(g(k)))
    scheduled, seed = _is_scheduled(g), g("seed")
    parts = [
        *_damage_parts(g, tr, num),
        # The schedule REPLACES the constant limits (BeanCore._current_rates), so with one
        # running they would describe a limit the engine is not applying.
        *([] if scheduled else _plain_parts(g, tr, num, (("down", "summary.down"),
                                                         ("up", "summary.up")))),
        *_spike_part(g, tr, num),
        # Everything named so far describes DOWNLOADS once this is on, so the upload half
        # is said right after it rather than at the end among the switches.
        *_upload_parts(g, tr, num),
        *_plain_parts(g, tr, num, (("syn_drop", "summary.syn"), ("max_size", "summary.mtu"),
                                   ("nat_timeout", "summary.nat"))),
        *_nat_filter_part(g, tr),
        *_plain_parts(g, tr, num, (("rst_prob", "summary.rst"),)),
        *_flap_part(g, tr, num),
        *(tr(phrase) for key, phrase in SWITCHES if g(key)),
        *([tr("summary.schedule")] if scheduled else []),
        *_target_parts(g, tr),
        *_call_part(g, tr),
        *_payload_part(g, tr),
        *_block_part(g, tr),
        *([] if seed in (None, -1, "", "-1") else [tr("summary.seed", v=seed)]),
    ]
    if not parts:
        return tr(NONE_KEYS.get(prefix_key, "summary.none"))
    return tr(prefix_key) + ", ".join(parts) + "."
