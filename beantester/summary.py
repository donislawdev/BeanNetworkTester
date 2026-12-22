"""Human-readable, translated one-line summary of the active impairments."""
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
    """The upload's loss, with its run length right after it.

    The same question ``settings_summary`` asks inline for the download (it says
    there why it is not shared): the run length is one field, but whether it
    SHAPES a direction depends on that direction's loss. It is asked of the
    function that decides it rather than compared against a threshold here, so
    the strip cannot claim runs the engine is not producing - at 100% loss, for
    one, there are none.
    """
    if not number_or_zero(g(key)):
        return []
    parts = [tr("summary.loss", v=num(key))]
    if burst_loss_params(number_or_zero(g(key)) / 100.0,
                         number_or_zero(g("loss_burst"))) is not None:
        parts.append(tr("summary.loss_burst", v=num("loss_burst")))
    return parts


def _upload_parts(g, tr, num):
    """The upload half of the description, or nothing when the link is symmetric.

    A function of its own so that ``settings_summary`` gains NO branch: it sits
    on the complexity ceiling pinned in ``pyproject.toml``, where the rule is to
    move code out rather than raise the number.

    An asymmetric run with every upload value at zero still says so. Silence
    there would be the misleading answer: the reader would take the numbers above
    to apply in both directions, which is exactly what they no longer do.

    In the download half's order, run length included: until the external review
    (P3-4) the upload loss was said without it, so an upload losing in runs read
    exactly like one losing evenly.
    """
    if not g("asym"):
        return []
    inner = (_plain_parts(g, tr, num, (("latency_up", "summary.latency"),
                                       ("jitter_up", "summary.jitter")))
             + _loss_parts(g, tr, num, "loss_up")
             + _plain_parts(g, tr, num, (("corrupt_up", "summary.corrupt"),
                                         ("dup_up", "summary.dup"))))
    if number_or_zero(g("spike_prob_up")) and number_or_zero(g("spike_ms_up")):
        inner.append(tr("summary.spikes", ms=num("spike_ms_up"),
                        p=num("spike_prob_up")))
    if not inner:
        return [tr("summary.asym_up_clean")]
    return [tr("summary.asym_up", v=", ".join(inner))]


# The parts of a call, in the order of their switches on the form.
CALL_PARTS = (("call_checks", "summary.call_checks"),
              ("call_turn_control", "summary.call_turn_control"),
              ("call_media", "summary.call_media"))


def _nat_filter_part(g, tr):
    """NAT filtering and how strict it is, or nothing with it off - by the switch, or by
    a traffic filter that hides what goes out, as ``apply_settings`` has it. The any-port
    switch is its parameter, so alone it says nothing; a function of its own for the
    reason ``_upload_parts`` gives."""
    if not g("nat_filter") or not sees_what_goes_out(g):
        return []
    return [tr("summary.nat_filter_any_port" if g("nat_filter_any_port")
               else "summary.nat_filter")]


def _call_part(g, tr):
    """``["call only: checks, media"]``, or nothing with no call scope. One phrase
    for all three, since "only" said once per part would contradict itself; a
    function of its own for the reason ``_upload_parts`` gives."""
    named = [tr(phrase) for key, phrase in CALL_PARTS if g(key)]
    return [tr("summary.call", v=", ".join(named))] if named else []


def _payload_part(g, tr):
    """``["payload only: UDP 64-1472, TCP !0"]``, or nothing with no payload scope.
    One phrase for both fields, like the parts of a call."""
    named = [f"{name} {text}" for name, text in (
        ("UDP", setting_expression("payload_udp", g("payload_udp"))),
        ("TCP", setting_expression("payload_tcp", g("payload_tcp")))) if text]
    return [tr("summary.payload", v=", ".join(named))] if named else []


def _block_part(block_ip, block_port, tr):
    """The block rule, read the way the engine applies it.

    A packet is blocked when its address matches OR its port does. Written as
    ``address:port`` - the shape of the destination rule, where it does mean both
    at once - "blocking 203.0.113.0/24:8080,9090" said the opposite of what
    happens (external review, P3-5). A function of its own for the reason
    ``_upload_parts`` gives.
    """
    if block_ip and block_port:
        return tr("summary.block_either", ip=block_ip, port=block_port)
    if block_port:
        return tr("summary.block", v=tr("summary.any_ip")) + f":{block_port}"
    return tr("summary.block", v=block_ip)


# "No impairment" said after each prefix: a stopped window describes what START
# would do, so it must not say "Active" (UX audit 2026-11-13, UX-GUI-013). A table,
# not a branch: this function holds the complexity ceiling (tests/test_code_shape.py).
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
    parts = []
    if number_or_zero(g("latency")):
        parts.append(tr("summary.latency", v=num("latency")))
    if number_or_zero(g("jitter")):
        parts.append(tr("summary.jitter", v=num("jitter")))
    if number_or_zero(g("loss")):
        parts.append(tr("summary.loss", v=num("loss")))
        # Same loss figure, very different link: the run length is asked of the
        # function that DECIDES it rather than compared against a threshold here,
        # so the strip cannot claim runs the engine is not producing.
        # 🔴 Inline, not _loss_parts, and that is about the complexity ratchet, not
        # taste: this function IS `max-complexity` in pyproject.toml. Moving these
        # two branches out lowers the ceiling onto `decide` - which leaves the
        # "add an impairment" recipe no room - and doubles COMPLEX_NEAR_CEILING
        # (measured 2026-09-29: 4 -> 8). Both are the owner's call, not a tidy-up's.
        if burst_loss_params(number_or_zero(g("loss")) / 100.0,
                             number_or_zero(g("loss_burst"))) is not None:
            parts.append(tr("summary.loss_burst", v=num("loss_burst")))
    if number_or_zero(g("corrupt")):
        parts.append(tr("summary.corrupt", v=num("corrupt")))
    if number_or_zero(g("dup")):
        parts.append(tr("summary.dup", v=num("dup")))
    sched = str(g("rate_schedule")).strip()
    scheduled = False
    if sched:
        try:
            scheduled = bool(parse_schedule(sched))
        except ValueError:
            scheduled = False
    # the schedule REPLACES the constant limits (BeanCore._current_rates), so
    # printing "download <= 256 KB/s" next to "variable throughput" described a
    # limit the engine was not applying
    if not scheduled:
        if number_or_zero(g("down")):
            parts.append(tr("summary.down", v=num("down")))
        if number_or_zero(g("up")):
            parts.append(tr("summary.up", v=num("up")))
    if number_or_zero(g("spike_prob")) and number_or_zero(g("spike_ms")):
        parts.append(tr("summary.spikes", ms=num("spike_ms"), p=num("spike_prob")))
    # Everything named so far describes DOWNLOADS once this is on, so the upload
    # half is said right after them rather than at the end among the switches.
    parts += _upload_parts(g, tr, num)
    if number_or_zero(g("syn_drop")):
        parts.append(tr("summary.syn", v=num("syn_drop")))
    if number_or_zero(g("max_size")):
        parts.append(tr("summary.mtu", v=num("max_size")))
    if number_or_zero(g("nat_timeout")):
        parts.append(tr("summary.nat", v=num("nat_timeout")))
    parts += _nat_filter_part(g, tr)
    if number_or_zero(g("rst_prob")):
        parts.append(tr("summary.rst", v=num("rst_prob")))
    if number_or_zero(g("flap_period")) and number_or_zero(g("flap_down")):
        parts.append(tr("summary.flap_hold" if g("flap_hold") else "summary.flap",
                        v=num("flap_period")))
    # The plain on/off switches, as a table rather than four identical branches.
    # Each one adds a fixed phrase when it is on and nothing when it is off, so
    # there was never anything to tell them apart except the two names - and the
    # size and complexity ratchets both count the branches, which is how a fifth
    # switch would have started costing something it should not.
    #
    # Order is the reading order of the form: which traffic is aimed at
    # (the family pair), then which address classes are cut.
    for key, phrase in (("ipv4_only", "summary.ipv4_only"),
                        ("ipv6_only", "summary.ipv6_only"),
                        ("lan_mode", "summary.lan"),
                        ("internet_only", "summary.internet_only")):
        if g(key):
            parts.append(tr(phrase))
    if scheduled:
        parts.append(tr("summary.schedule"))
    if str(g("target")).strip():
        parts.append(tr("summary.target", v=str(g("target")).strip()))
    dst_ip = setting_expression("dst_ip", g("dst_ip"))
    dst_port = setting_expression("dst_port", g("dst_port"))
    if dst_ip or dst_port:
        tgt = dst_ip or tr("summary.any_ip")
        parts.append(tr("summary.dest", v=tgt) + (f":{dst_port}" if dst_port else ""))
    parts += _call_part(g, tr)
    parts += _payload_part(g, tr)
    block_ip = setting_expression("block_ip", g("block_ip"))
    block_port = setting_expression("block_port", g("block_port"))
    if block_ip or block_port:
        parts.append(_block_part(block_ip, block_port, tr))
    seed = g("seed")
    if seed not in (None, -1, "", "-1"):
        parts.append(tr("summary.seed", v=seed))
    if not parts:
        return tr(NONE_KEYS.get(prefix_key, "summary.none"))
    return tr(prefix_key) + ", ".join(parts) + "."
