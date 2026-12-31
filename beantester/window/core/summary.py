"""What the form changes, line by line: the summary beside it, the dots on the tabs and the number in the
bar at the top all count these lines, so they cannot say three different numbers about one thing."""
from dataclasses import dataclass

from ... import fields
from ...i18n import T, field_name
from ...presets import preset_to_settings
from ...settings import DEFAULT_SETTINGS
from ...utils import length_text, number_string
from . import questions
from .form import FIELDS
from .networks import shown_name

SPEED = ("down", "up")
# What a setting with nothing in it means. The rest does nothing then.
EMPTY = {"target": "win.sum.all_programs", "dst_ip": "win.sum.any", "dst_port": "win.sum.any",
         "duration": "win.sum.no_limit", "seed": "win.sum.random"}


@dataclass(frozen=True)
class Fact:
    tab: int                # which tab of the form it comes from
    name: str
    value: str
    keys: tuple = ()        # the settings a cross puts back. () = the scenario
    waits: bool = False     # not applied yet
    was: str = ""           # what the running session has instead, when that reads differently
    on: bool = True         # False: the session has it, and the form took it away
    locked: bool = False    # the running session needs it: the cross has to wait for its end


def shown(field, value):
    """The field's value as a person writes it."""
    if field.length:
        return length_text(value) if value else ""
    if field.kind == fields.NUMBER:
        return number_string(value)
    if field.kind == fields.SEED:
        return "" if value in (-1, None) else str(value)
    return str(value)


def filter_name(value):
    return T("filters." + value.replace("-", "_"))


def with_unit(value, unit):
    """"120 ms", but "3%": the same way on every page."""
    return f"{value}{'' if unit == '%' else ' '}{unit}".strip()


def said(field, value):
    """The value of a setting in words, with its unit."""
    if field.kind == fields.BOOL:
        return T("buttons.yes" if value else "buttons.no")
    if field.kind == fields.CHOICE:
        return filter_name(value)
    words = shown(field, value)
    return with_unit(words, questions.field_unit(field)[0]) if words else T(EMPTY.get(field.key, "win.sum.none"))


def speed(prefs, kbps):
    """A speed limit: 0 is no limit, and "0 KB/s" would say the opposite."""
    return prefs.exact_speed(kbps) if kbps else T("win.sum.no_limit")


def both_ways(down, up):
    """One line for two directions. The unit stands once when it is the same: there is little room."""
    number, _, unit = down.rpartition(" ")
    if number[:1].isdigit() and up[:1].isdigit() and up.endswith(f" {unit}"):
        down = number
    return f"↓ {down}  ↑ {up}"


def _pair(program, values, down, up):
    """The value of a row of the link: once, or for both directions when they differ."""
    both = up == "up" or (up and values["asym"])
    if down == "down":
        words = [speed(program.prefs, values[key]) for key in SPEED]
    else:
        words = [said(FIELDS[key], values[key]) for key in ((down, up) if both else (down,))]
        both = both and words[0] != words[1]    # a speed is a limit for each way, a delay the same both ways is one
    return both_ways(*words) if both else words[0]


def _row(program, down, up):
    """What a row of the link reads like, given the values."""
    return lambda values: _pair(program, values, down, up)


def _item(item):
    """What any other setting reads like, given the values."""
    if item in questions.ONE_OF:
        return lambda values: questions.chosen(item, values)
    return lambda values: said(FIELDS[item], values[item])


def _lines(program):
    """(tab, name, its settings, what they read like given the values) of everything a person can set."""
    for down, up, name, _about in questions.all_link_rows():
        yield 0, field_name(name), [key for key in (down, up) if key], _row(program, down, up)
    for tab, item in questions.items_by_tab():
        yield tab, questions.item_name(item), questions.item_keys(item), _item(item)


def values_of(program, settings):
    """[(id, name, value)] of what ``settings`` change, in the order of the form."""
    return [(keys[0], name, reads(settings)) for _tab, name, keys, reads in _lines(program)
            if any(program.form.differs(key, settings) for key in keys)]


def facts(program):
    """[Fact] of everything that is not as in a fresh window, in the order of the tabs. While a session runs
    also of what it has and the form does not any more: that change waits too."""
    form, out = program.form, []

    def add(tab, name, keys, reads):
        """``reads(values)``: what the settings read like."""
        now, before = form.values, form.applied
        on = any(form.differs(key) for key in keys)
        if on or before is not None and any(form.differs(key, before) for key in keys):
            value = reads(now)
            was = value if before is None else reads(before)
            out.append(Fact(tab, name, value, tuple(keys), was != value or form.waits(keys),
                            was if was != value else "", on))

    for line in _lines(program):
        add(*line)
    if program.scenario.chosen is not None:
        out.append(Fact(questions.tab_of("scenario"), T("win.card.scenario"), program.scenario.name,
                        locked=program.session.state != "stopped"))
    return out


def set_in(program, keys):
    """What is set in a part of the form that is folded away, in one line. "" = nothing."""
    return ", ".join(f"{fact.name} {fact.value}" for fact in facts(program) if fact.on and keys & set(fact.keys))


def counts(found):
    """How many of ``facts`` are set on each tab."""
    return [sum(fact.on and fact.tab == at for fact in found) for at in range(len(questions.TABS))]


# How a sentence about the whole test begins: before a session, in one, in one with nobody to affect yet.
BEFORE, NOW, NOT_YET = "win.bar.would_imitate", "win.bar.imitates", "win.bar.idle"


def would_change(program):
    """Would Start do anything to the traffic? Choosing whose traffic, or for how long, does nothing alone."""
    return program.scenario.chosen is not None or program.form.anything_set()


def in_words(program, values, begins):
    """Which network, and whose traffic. The full list stands beside the form."""
    form, before = program.form, begins == BEFORE
    what = program.scenario.name if before else program.scenario.playing
    if not what and not form.anything_set(values):
        return T("win.bar.would_watch" if before else "win.bar.watches")
    if not what:
        name = form.profile if before else form.playing()
        what = shown_name(name) if name else T("win.bar.own", n=sum(counts(facts(program))))
    return T(begins, what=what, whose=questions.whose(values))


def not_applied(program, begins):
    """What the form has and the session does not, after the name of the network it goes on with. One that
    affects nobody yet, changes nothing or has values without a name gets no such name."""
    form, what = program.form, program.scenario.playing
    if not what and form.anything_set(form.applied):
        network = form.playing()
        what = network and shown_name(network)
    names = questions.few(questions.names_of(form.pending()), 4)
    if what and begins == NOW:
        return T("win.bar.imitates_waits", what=what, names=names)
    return T("win.bar.pending", names=names)


def network_line(program, name):
    """A network in one line: how fast, how late, how much is lost. Always in this order."""
    values, parts = preset_to_settings(program.networks.get(name)), []
    if values["down"]:
        parts.append(program.prefs.short_speed(values["down"]))
    if values["latency"]:
        parts.append(f"+{number_string(values['latency'])} ms")
    if values["loss"]:
        parts.append(T("win.sum.loss", percent=number_string(values["loss"])))
    if values["buffer"] > DEFAULT_SETTINGS["buffer"]:
        parts.append(T("win.sum.long_queue"))
    # an own network may change only something else, a shorter queue too, and "nothing" would not be true
    rest = any(values[key] != DEFAULT_SETTINGS[key] for key in values if key != "asym")
    return " · ".join(parts) or T("win.sum.other" if rest else "win.sum.nothing")
