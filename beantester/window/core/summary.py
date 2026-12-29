"""What the form changes, line by line: the summary beside it, the dots on the tabs and the number in the
bar at the top all count these lines, so they cannot say three different numbers about one thing."""
from dataclasses import dataclass

from ... import fields
from ...i18n import T, field_name
from ...presets import preset_to_settings
from ...settings import DEFAULT_SETTINGS
from ...validators import number_string
from . import questions
from .form import FIELDS
from .networks import shown_name

SPEED = ("down", "up")


@dataclass(frozen=True)
class Fact:
    tab: int                # which tab of the form it comes from
    name: str
    value: str
    keys: tuple = ()        # the settings a cross puts back. () = the scenario
    waits: bool = False     # not applied yet
    locked: bool = False    # the running session needs it: the cross has to wait for its end


def shown(field, value):
    """The field's value as a person writes it."""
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


def _said(field, value):
    if field.kind == fields.BOOL:
        return T("buttons.yes" if value else "buttons.no")
    if field.kind == fields.CHOICE:
        return filter_name(value)
    return with_unit(shown(field, value), questions.field_unit(field)[0])


def speed(prefs, kbps):
    """A speed limit: 0 is no limit, and "0 KB/s" would say the opposite."""
    return prefs.exact_speed(kbps) if kbps else T("win.sum.no_limit")


def _both_ways(down, up):
    """One line for two directions. The unit stands once when it is the same: there is little room."""
    number, _, unit = down.rpartition(" ")
    if number[:1].isdigit() and up[:1].isdigit() and up.endswith(f" {unit}"):
        down = number
    return f"↓ {down}  ↑ {up}"


def _pair(program, down, up):
    """The value of a row of the link: once, or for both directions when they differ."""
    values = program.form.values
    both = up == "up" or (up and values["asym"])
    if down == "down":
        said = [speed(program.prefs, values[key]) for key in SPEED]
    else:
        said = [_said(FIELDS[key], values[key]) for key in ((down, up) if both else (down,))]
    return _both_ways(*said) if both else said[0]


def facts(program):
    """[Fact] of everything that is not as in a fresh window, in the order of the tabs."""
    form, out = program.form, []

    def add(tab, name, value, keys):
        out.append(Fact(tab, name, value, tuple(keys), form.waits(keys)))

    for down, up, name, _about in questions.link_rows_set(form):
        add(0, field_name(name), _pair(program, down, up), [key for key in (down, up) if key])
    for tab, item in questions.items_by_tab():
        keys = questions.item_keys(item)
        if any(map(form.differs, keys)):
            value = questions.chosen(item, form.values) if item in questions.ONE_OF else _said(
                FIELDS[item], form.values[item])
            add(tab, questions.item_name(item), value, keys)
    if program.scenario.chosen is not None:
        out.append(Fact(questions.tab_of("scenario"), T("win.card.scenario"), program.scenario.name,
                        locked=program.session.state != "stopped"))
    return out


def counts(found):
    """How many of ``facts`` come from each tab."""
    return [sum(fact.tab == at for fact in found) for at in range(len(questions.TABS))]


# How a sentence about the whole test begins: before a session, in one, in one with nobody to affect yet.
BEFORE, NOW, NOT_YET = "win.bar.would_imitate", "win.bar.imitates", "win.bar.idle"


def in_words(program, values, begins):
    """Which network, and whose traffic. The full list stands beside the form."""
    form, scenario = program.form, program.scenario
    if scenario.chosen is not None:
        what = scenario.name
    elif not form.anything_set():
        return T("win.bar.would_watch" if begins == BEFORE else "win.bar.watches")
    else:
        name = "" if form.pending() else form.profile
        what = shown_name(name) if name else T("win.bar.own", n=len(facts(program)))
    return T(begins, what=what, whose=questions.whose(values))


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
