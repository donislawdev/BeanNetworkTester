"""What the session did, in the words of the question each number answers."""
from ... import capture_backend
from ...damage import IMPAIRMENT_DROP_KEYS, impairment_loss_pct
from ...gui import scope
from ...i18n import T
from ...utils import human_bytes
from .form import NARROWS
from .specs import Chart, Series
from .times import lasted

THROUGHPUT = Chart("throughput", (Series("down", "stats.download", "chart_down"),
                                  Series("up", "stats.upload", "chart_up")))

NOW, TOTAL = "win.live.now", "win.live.total"
# The large numbers: (id, name, icon, since when, its tip or "")
LARGE = (("down", "stats.download", "arrow_down", NOW, "tips.stat_down"),
         ("up", "stats.upload", "arrow_up", NOW, "tips.stat_up"),
         ("queue", "win.live.waiting", "queue", NOW, "tips.stat_queue"),
         ("seen", "stats.packets", "nodes", TOTAL, "tips.stat_seen"),
         ("lost", "win.live.lost", "alert", TOTAL, "tips.eff_loss"),
         ("data", "win.live.data", "file", TOTAL, ""))

# (heading, one sentence, ((counter, name, the end of its tip's key), ...))
GROUPS = (
    ("win.count.random", "win.count.random_about", (
        ("drop_loss", "win.count.loss", "loss"), ("loss_bursts", "win.count.runs", "loss_runs"),
        ("corrupted", "stats.corrupted", "corrupted"), ("duplicated", "stats.duplicated", "duplicated"),
        ("reordered", "stats.reordered", "reordered"), ("drop_flap", "stats.flap_cut", "flap"),
        ("flap_held", "stats.flap_held", "flap_held"))),
    ("win.count.limits", "win.count.limits_about", (
        ("drop_rate", "win.count.rate", "rate"), ("drop_block", "stats.block_cut", "block"),
        ("drop_lan", "win.count.lan", "lan"), ("drop_internet_only", "win.count.local", "local"),
        ("drop_nat", "win.count.nat", "nat"), ("drop_nat_filter", "win.count.nat_filter", "nat_filter"),
        ("drop_mtu", "win.count.mtu", "mtu"), ("drop_syn", "win.count.syn", "syn"),
        ("drop_rst", "win.count.rst", "rst"), ("rst_sent", "win.count.rst_sent", "rst_sent"))),
    ("win.count.own", "win.count.own_about", (
        ("drop_overflow", "stats.overflow", "overflow"), ("drop_send", "stats.send_failed", "send_failed"),
        ("drop_shutdown", "stats.shutdown_dropped", "shutdown"))),
)
OVERLOAD = (("kernel_bypassed", "stats.kernel_bypassed", "kernel_bypassed"),
            ("driver_dropped", "stats.driver_dropped", "driver_dropped"))


def groups():
    """The counters of this system: only Linux counts what its driver let past or dropped."""
    *others, (title, about, own) = GROUPS
    if capture_backend.current().counts_overload:
        own += OVERLOAD
    return (*others, (title, about, own))


def tip(end):
    return f"tips.stat_{end}"


# "Not delivered" is one share made of all of these. Beside a network with "3% loss" it can read 38%, so
# the page says out loud where the rest went.
WHY_LOST = {
    "drop_rate": "win.why.rate", "drop_loss": "win.why.loss", "drop_flap": "win.why.flap",
    "drop_block": "win.why.block", "drop_lan": "win.why.lan", "drop_internet_only": "win.why.local",
    "drop_nat": "win.why.nat", "drop_nat_filter": "win.why.nat_filter", "drop_mtu": "win.why.mtu",
    "drop_syn": "win.why.syn", "drop_rst": "win.why.rst",
}


def lost_percent(stats):
    return impairment_loss_pct(stats)


def why_lost(stats, most=3):
    """"2,828 over the speed limit, 294 lost at random": the largest reason first, and the numbers add up to
    what was lost. A single reason too many is named too, "other reasons" would be as long."""
    found = sorted(((stats[key], key) for key in IMPAIRMENT_DROP_KEYS if stats.get(key)), reverse=True)
    named = found if len(found) <= most + 1 else found[:most]
    said = [T(WHY_LOST[key], n=f"{count:,}") for count, key in named]
    rest = sum(count for count, _key in found[len(named):])
    return ", ".join([*said, T("win.why.other", n=f"{rest:,}")] if rest else said)


def own_loss(stats):
    """"Queue overflow 120": what this program lost while it worked, "" = nothing. What still waited when the session
    was stopped is no fault of a session."""
    return ", ".join(f"{T(name)} {stats[key]:,}" for key, name, _tip in groups()[-1][2]
                     if stats.get(key) and key != "drop_shutdown")


def limit_explains(stats):
    """Is the speed limit the largest reason? A person who set 3% of loss and reads 40% looks for a fault. Not while
    the program itself loses packets: "this is normal" would be the wrong answer then."""
    return not own_loss(stats) and max(IMPAIRMENT_DROP_KEYS, key=lambda key: stats.get(key, 0)) == "drop_rate" and stats.get("drop_rate", 0) > 0


# What the numbers and the rows are OF. Said only when it is not simply all the traffic there is.
COVERS = scope.keys_for_states({scope.ALL: "win.covers.all", scope.CAPTURE: "win.covers.servers",
                                scope.CAPTURE_PROCESS: "win.covers.programs", scope.VIEW: "win.covers.chosen"})


def covers(program):
    state = program.samples.coverage()
    if state == scope.ALL and not program.session.engine.targeting_active():
        return ""
    return T(COVERS[state])


def can_choose(program):
    """Would "count only the traffic you chose" change these numbers?"""
    return program.samples.coverage() != scope.CAPTURE


def narrowed(program):
    """(is only the traffic of the chosen servers captured, or would it be; the ink of the words)."""
    form, session = program.form, program.session
    of_session = session.running and form.values["narrow_filter"] and not form.waits(NARROWS)
    works = session.engine.capture_narrowed() if of_session else form.narrows()
    if works is None:
        return "", "muted"
    return (T("win.set.narrow_works"), "good") if works else (T("win.set.narrow_idle"), "warn")


def all_facts(program):
    """``session_facts`` and this computer's name and addresses."""
    host = program.host
    return [*session_facts(program), ("host", "session.host", host.name, ""),
            ("ipv4", "session.private_ipv4", host.ipv4, ""), ("ipv6", "session.private_ipv6", host.ipv6, "")]


# What stands together on the page of the details: (its title, the ids of ``all_facts``)
FACTS = (("app.subtabs.session", ("start", "stop", "elapsed", "seed", "capture", "affected")),
         ("win.live.traffic", ("eff_loss", "peak_rate", "avg_rate", "data_down", "data_up", "data_total", "peak_queue",
                               "driver_wait")),
         ("tools.group.computer", ("host", "ipv4", "ipv6")))


def as_text(program):
    """The facts and every counter, for a report of a bug: line by line, as the page says them."""
    lines = [f"{title}: {said}" for _name, title, said, _tip in program.story.simulated()]
    lines += ["", *(f"{T(title)}: {said}" for _name, title, said, _tip in all_facts(program))]
    lines += ["", f"{T('stats.packets')}: {program.samples.count('seen')}"]
    lines += [f"{T(name)}: {program.samples.stats.get(key, 0)}" for _title, _about, found in groups()
              for key, name, _tip in found]
    return "\n".join(lines)


def session_facts(program):
    """[(id, name, what it says, tip)] of the session that runs, or of the last one. Before any: "-"."""
    samples, info = program.samples, program.session.engine.session_info()
    stats, prefs = samples.stats, program.prefs
    began = bool(info["start"])
    waited = stats.get("driver_wait_peak_ms", 0.0)
    down, up = (samples.count(key) for key in ("bytes_in", "bytes_out"))

    def speed(pair):
        return prefs.both(pair) if pair else "-"
    found = [
        ("start", "session.start", info["start"] or "-", ""),
        ("stop", "session.stop", info["stop"] or "-", ""),
        ("elapsed", "session.duration", lasted(info["elapsed"]), ""),
        ("seed", "win.fact.seed", "-" if info["seed"] is None else str(info["seed"]), "tips.eff_seed"),
        ("capture", "win.fact.captured",
         T("session.capture_narrowed" if info["narrowed"] else "session.capture_all"),
         "tips.session_capture"),
        ("affected", "win.live.affected", "-" if samples.affected is None else f"{samples.affected:,}",
         "win.tip.affected"),
        ("eff_loss", "win.live.lost", f"{lost_percent(stats):.1f}%", "tips.eff_loss"),
        ("peak_rate", "session.peak_rate", speed(samples.peak()), "tips.peak_rate"),
        ("avg_rate", "session.avg_rate", speed(samples.average()), "tips.avg_rate"),
        ("data_down", "win.col.down", human_bytes(down), "tips.data_down"),
        ("data_up", "win.col.up", human_bytes(up), "tips.data_up"),
        ("data_total", "win.live.data", human_bytes(down + up), "tips.data_total"),
        ("peak_queue", "win.fact.peak_queue", f"{stats.get('peak_queue', 0):,}", ""),
        ("driver_wait", "win.fact.driver_wait", f"{waited:.2f} ms" if waited else "-", "tips.driver_wait"),
    ]
    return found if began else [(name, title, "-", tip) for name, title, _said, tip in found]
