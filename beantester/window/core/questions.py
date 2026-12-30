"""What the Simulation page asks, and in what words: tabs, cards, names, the counting of changes.

The settings themselves are the program's own registry (``fields.py``). Here stands only what a person
reads about them, so a new setting is one line there and shows up in its card by itself.
"""
from ... import fields
from ...fields import FIELD_DEFS, SECTION_BY_ID
from ...i18n import T, field_name
from ...matchers import split_terms
from ...presets import PRESETS
from ...settings import targeting_is_set
from .form import FIELDS
from .specs import OneOf, Tab

TABS = (
    Tab("network", "win.tab.network", ("profiles", "link", "flapping", "schedule")),
    Tab("target", "win.tab.target", ("target_process", "traffic", "destination", "call", "payload")),
    Tab("block", "win.tab.block", ("block", "advanced")),
    Tab("session", "app.subtabs.session", ("session", "repro", "scenario")),
)

# The ready networks keep the order of the program's own list, which is best to worst. A heading says
# so: (the words, how good on a scale of 3, the first network of that part).
_PARTS = (("win.net.good", 3, "presets.perfect"), ("win.net.poor", 2, "presets.weak_wifi"),
          ("win.net.bad", 1, "presets.satellite"))
NETWORK_ICONS = {
    "presets.perfect": "check", "presets.good_wifi": "wifi", "presets.5g": "bars", "presets.dsl": "home",
    "presets.lte": "bars", "presets.leo": "satellite", "presets.distant": "globe", "presets.weak_wifi": "wifi",
    "presets.cafe": "cup", "presets.bufferbloat": "queue", "presets.metro": "train", "presets.3g": "phone",
    "presets.roaming": "globe", "presets.satellite": "satellite", "presets.inflight": "plane",
    "presets.modem56k": "cable", "presets.terrible": "alert",
}


def network_parts():
    """[(words, level, [names])]. A network added to the program's list lands in its place."""
    names = list(PRESETS)
    starts = [names.index(first) for _words, _level, first in _PARTS] + [len(names)]
    return [(words, level, names[begin:end])
            for (words, level, _first), begin, end in zip(_PARTS, starts, starts[1:], strict=False)]


# What the link does to each direction: (download, upload, name, what it does). First the three that say what a
# network is like, then what most people never touch.
LINK_FIRST = (
    ("down", "up", "win.link.speed", "win.link.speed_about"),
    ("latency", "latency_up", "fields.latency", "win.link.latency_about"),
    ("loss", "loss_up", "fields.loss", "win.link.loss_about"),
)
LINK_MORE = (
    ("buffer", None, "win.link.buffer", "win.link.buffer_about"),
    ("jitter", "jitter_up", "fields.jitter", "win.link.jitter_about"),
    ("spike_prob", "spike_prob_up", "fields.spike_prob", "win.link.spike_prob_about"),
    ("spike_ms", "spike_ms_up", "fields.spike_ms", "win.link.spike_ms_about"),
    ("loss_burst", None, "win.link.loss_burst", "win.link.loss_burst_about"),
    ("corrupt", "corrupt_up", "fields.corruption", "win.link.corrupt_about"),
    ("dup", "dup_up", "fields.duplication", "win.link.dup_about"),
)
# Cards with a shape of their own. The rest is drawn from the registry.
SHAPED = ("profiles", "link", "scenario")
# Cards that are one line until they are opened: few tests need them, and the rest of their tab fits the window.
RARE = ("flapping", "schedule", "call", "payload")
LINK_SECTIONS = ("speed_limit", "latency", "impairments", "asymmetry")
# card: (title, one sentence)
CARDS = {
    "flapping": ("win.card.flapping", "win.card.flapping_about"),
    "schedule": ("win.card.schedule", "win.card.schedule_about"),
    "target_process": ("win.card.target_process", "win.card.target_process_about"),
    "traffic": ("win.card.traffic", "win.card.traffic_about"),
    "destination": ("win.card.destination", "win.card.destination_about"),
    "call": ("win.card.call", "win.card.call_about"),
    "payload": ("win.card.payload", "win.card.payload_about"),
    "block": ("win.card.block", "win.card.block_about"),
    "advanced": ("win.card.advanced", "win.card.advanced_about"),
    "session": ("win.card.session", "win.card.session_about"),
    "repro": ("win.card.repro", "win.card.repro_about"),
    "scenario": ("win.card.scenario", "win.card.scenario_about"),
}
# Inside an empty field: an example. Digits and names of programs read the same in every language.
EXAMPLES = {
    "target": "chrome.exe, discord.exe", "rate_schedule": "10:512:128, 20:0:0",
    "dst_ip": "192.168.1.10, 10.0.0.5", "dst_port": "443, 8000-8080",
    "block_ip": "192.168.1.10, 10.0.0.5", "block_port": "443, 8000-8080",
    "payload_udp": "64-1472", "payload_tcp": "64-1472",
    "duration": "30m, 1h 30m, 1:30:00",
}
# Under a field: the values most people want, one press away.
READY = {"duration": (300, 900, 1800, 3600)}


def example(key):
    """In an empty field. It says that it is an example, or it is taken for a value."""
    return T("win.example", text=EXAMPLES[key]) if key in EXAMPLES else ""


# Beside a field: what it does, for a person who does not know its name. The whole story is in its tip.
SAID = {
    **dict.fromkeys(("target", "dst_ip", "block_ip"), "win.said.list"),
    "dst_port": "win.said.ports", "block_port": "win.said.ports",
    "call_checks": "win.said.call_checks", "call_turn_control": "win.said.call_turn_control",
    "call_media": "win.said.call_media", "payload_udp": "win.said.size", "payload_tcp": "win.said.size",
    "block_reject": "win.said.block_reject", "syn_drop": "win.said.syn_drop", "max_size": "win.said.max_size",
    "nat_timeout": "win.said.nat_timeout", "nat_filter": "win.said.nat_filter",
    "nat_filter_any_port": "win.said.nat_filter_any_port", "rst_prob": "win.said.rst_prob",
    "rst_cooldown": "win.said.rst_cooldown", "flap_period": "win.said.flap_period",
    "flap_down": "win.said.flap_down", "rate_schedule": "win.said.rate_schedule",
    "duration": "win.said.duration", "seed": "win.said.seed",
}

# Yes/no settings of which at most one makes sense. The window asks one question instead of showing two
# boxes that contradict each other.
ONE_OF = {one.id: one for one in (
    OneOf("reach", "win.one.reach", (("", "win.one.reach_none"), ("lan_mode", "win.one.reach_internet"),
                                     ("internet_only", "win.one.reach_local"))),
    OneOf("family", "win.one.family", (("", "win.one.family_both"), ("ipv4_only", "win.one.family_4"),
                                       ("ipv6_only", "win.one.family_6"))),
)}
# What a card asks, when that is not the registry's own section.
_ITEMS = {"traffic": ("filter",), "destination": ("dst_ip", "dst_port", "family"),
          "block": ("reach", "block_ip", "block_port", "block_reject")}


def section_items(section_id):
    """What a card asks: keys of settings, and ids of ONE_OF."""
    return _ITEMS.get(section_id) or SECTION_BY_ID[section_id].fields


def item_keys(item):
    return tuple(key for key, _words in ONE_OF[item].choices if key) if item in ONE_OF else (item,)


def item_name(item):
    if item in ONE_OF:
        return T(ONE_OF[item].title)
    return field_name(FIELDS[item].label)


def chosen(item, values):
    """The words of what is chosen in a ONE_OF. A file can hold two that exclude each other: both."""
    choices = ONE_OF[item].choices
    return ", ".join(T(words) for key, words in choices if key and values[key]) or T(dict(choices)[""])


def items_by_tab():
    """[(number of the tab, item)] of everything the tabs ask apart from the link's own table."""
    return [(at, item) for at, tab in enumerate(TABS) for section in tab.sections
            if section not in SHAPED for item in section_items(section)]


def all_link_rows():
    return LINK_FIRST + LINK_MORE


def link_keys(rows):
    return {key for down, up, *_words in rows for key in (down, up) if key}


def tab_of(section):
    """The number of the tab a card stands on."""
    return next(at for at, tab in enumerate(TABS) if section in tab.sections)


def tabs_of(keys):
    """The numbers of the tabs that ask for these settings."""
    keys = set(keys)
    link = link_keys(all_link_rows()) | {"asym"}
    found = {at for at, item in items_by_tab() if keys & set(item_keys(item))}
    return found | ({tab_of("link")} if link & keys else set())


def names_of(keys):
    """What the window calls the settings behind these keys, in the order they are read."""
    out = [field_name(name) for down, up, name, _about in all_link_rows() if {down, up} & keys]
    items = ("asym", *(item for _tab, item in items_by_tab()), "narrow_filter")
    return out + [item_name(item) for item in items if keys & set(item_keys(item))]


def few(names, most=3):
    """"a, b and 12 more": a list a person can have forty of."""
    names = list(names)
    if len(names) <= most:
        return ", ".join(names)
    return T("win.few", names=", ".join(names[:most - 1]), n=len(names) - most + 1)


def whose(values):
    """Whose traffic these settings touch."""
    named = split_terms(values["target"])
    if named and all(part.startswith("!") for part in named):
        return T("win.whose.except", names=few(part[1:] for part in named))
    if named:
        return T("win.whose.only", names=few(named))
    return T("win.whose.chosen" if targeting_is_set(values) else "win.whose.all")


def field_unit(field):
    """("B", "0 = off") out of "B (0=off)": a unit stands in the field, an explanation beside it.

    A length of time says its own units: "1 h 30 min"."""
    if field.length:
        return "", ""
    said = T(field.unit_key) if field.unit_key else field.unit
    for mark in ("(", chr(0xFF08)):             # U+FF08, the full-width "("
        unit, found, more = said.partition(mark)
        if found:
            return unit.strip(), more.rstrip(")" + chr(0xFF09)).replace("=", " = ").replace("  ", " ")
    return said, ""


def search_words(section_id):
    """Everything a search can find a card by: its own words, the old window's and the settings'."""
    said = [T(words) for words in CARDS.get(section_id, ())]
    if section_id == "scenario":
        return " ".join([*said, T("dialogs.path_ladder")]).casefold()
    items = SECTION_BY_ID[section_id].fields if section_id in LINK_SECTIONS else section_items(section_id)
    said += [T(SECTION_BY_ID[section_id].label), *map(item_name, items)]
    said += [T(fields.FIELDS[key].label) for item in items for key in item_keys(item)]
    return " ".join(said).casefold()


def found_cards(words):
    """The cards a search leaves, in the order of the page. The link's settings share one card."""
    out = []
    for name in (*(section.id for section in fields.CONTROL_SECTIONS), "scenario"):
        if name != "profiles" and all(word in search_words(name) for word in words):
            card = "link" if name in LINK_SECTIONS else name
            if card not in out:
                out.append(card)
    return out


def forgotten():
    """Settings no card asks for. The window must not lose one: a test keeps this empty."""
    asked = link_keys(all_link_rows()) | {"asym"}
    asked |= {key for _tab, item in items_by_tab() for key in item_keys(item)}
    apart = {key for section in fields.SECTIONS if section.surface != "control" for key in section.fields}
    return {field.key for field in FIELD_DEFS} - asked - apart
