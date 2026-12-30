"""The form without a toolkit: values, mistakes, what is applied, what is not.

The rules are the program's own (``settings.coerce_field``, ``matchers.validate_matcher`` - the ones the
command line uses), so a field says the same thing here, on the command line and in a file.
"""
from ... import fields
from ...fields import FIELD_DEFS, UI_ONLY_KEYS
from ...filters import narrowed_filter, narrowing_port, windivert_for
from ...matchers import KIND_INT, KIND_IP, PORT_BOUNDS, parse_matcher, port_expression, validate_matcher
from ...presets import PRESETS, SETTING_TO_PRESET, preset_to_settings
from ...settings import (
    DEFAULT_SETTINGS,
    NARROWED_DESTINATION,
    changes_traffic,
    coerce_field,
    parse_schedule,
    setting_expression,
)
from .notify import Notifier

# The registry's name of a setting, unless it leans on a card of the old window ("IP:", "Port:").
NAMES = {
    "target": "win.name.target", "rate_schedule": "win.name.rate_schedule", "filter": "win.name.filter",
    "asym": "win.name.asym", "dst_ip": "win.name.dst_ip", "dst_port": "win.name.dst_port",
    "block_ip": "win.name.block_ip", "block_port": "win.name.block_port",
    "syn_drop": "win.name.syn_drop", "max_size": "win.name.max_size", "nat_timeout": "win.name.nat_timeout",
    "rst_prob": "win.name.rst_prob", "nat_filter": "win.name.nat_filter",
    "nat_filter_any_port": "win.name.nat_filter_any_port", "rst_cooldown": "win.name.rst_cooldown", "flap_period": "win.name.flap_period",
    "narrow_filter": "win.name.narrow_filter", "row_limit": "win.name.row_limit",
}
# The program's registry under those names, so a mistake is told about the field a person sees.
FIELDS = {field.key: field._replace(label=NAMES.get(field.key, field.label)) for field in FIELD_DEFS}
FIRST_NETWORK = "presets.perfect"
START_ONLY = frozenset(field.key for field in FIELD_DEFS if field.start_only)
# What a running session can keep until its end: these, and the servers when the driver was given them.
LOCKS = START_ONLY | frozenset(NARROWED_DESTINATION)
# What ``Form.narrows`` goes by.
NARROWS = ("narrow_filter", "filter", "dst_ip", "dst_port", "nat_filter", "nat_filter_any_port")
# Not a part of the test: "Clear all" leaves them, and they are asked for on the Settings page.
APART = frozenset(key for section in fields.SECTIONS if section.surface != "control" for key in section.fields)
# A setting that does nothing while another one is off: it is grey until then.
NEEDS = {"rst_cooldown": "rst_prob", "nat_filter_any_port": "nat_filter"}


def read(field, raw):
    """What a person typed, as the setting it means. ``ValueError`` says what is wrong with it."""
    value = coerce_field(field, raw, bounded=True)
    if field.kind == fields.EXPR:
        validate_matcher(value, field.expr_kind, field.label, field.bounds)
    elif field.kind == fields.SCHEDULE:
        parse_schedule(value)
    return value


class Form:
    def __init__(self, networks):
        self.values = dict(DEFAULT_SETTINGS)
        self.faults = {}                    # key -> what is wrong, in the person's language
        self.typed = {}                     # key -> the text that was wrong, as it was typed
        self.applied = None                 # the values the running session has
        self.fixed = START_ONLY             # what it keeps until its end, whatever is typed
        self.networks = networks
        self.profile = FIRST_NETWORK
        self.cleared = None                 # what "Clear all" took away, offered back while nothing is set
        self.lost = None                    # own values a chosen network replaced, offered back until others come
        self.changed = Notifier()           # (keys)

    # -- filling it in --------------------------------------------------------------------------- #
    def put(self, key, raw):
        """What a person typed. A mistake stays on screen with its reason, and the last good value
        stays in force."""
        try:
            value = read(FIELDS[key], raw)
        except ValueError as fault:
            self.faults[key], self.typed[key] = str(fault), str(raw)
            self.changed.emit({key})
            return
        had = self.faults.pop(key, None)
        if value != self.values[key] or had:
            self._take({key: value}, {key})

    def put_all(self, values):
        """Several settings that change together: one event, and nothing shows the step between."""
        touched = {key for key, value in values.items() if self.values[key] != value or key in self.faults}
        if touched:
            self._take(values, touched)

    def _take(self, values, touched):
        touched = set(touched)
        self.values.update(values)
        for key in values:
            field = FIELDS[key]
            if field.kind == fields.BOOL and self.values[key]:
                touched |= self._copy_mirrors(key)
        for key in values:
            self.faults.pop(key, None)
        touched |= self._drop_sleeping_faults()
        if any(key in SETTING_TO_PRESET for key in touched):
            self.profile, self.lost = self._matching_network(self.values), None
        self.changed.emit(touched)

    def _copy_mirrors(self, switch):
        """Upload set apart from download begins with the same values."""
        copied = self._mirrors(switch)
        touched = {key for key, value in copied.items() if self.values[key] != value or key in self.faults}
        self.values.update(copied)
        for key in copied:
            self.faults.pop(key, None)
        return touched

    def _mirrors(self, switch):
        return {field.key: self.values[field.mirror_of] for field in FIELD_DEFS
                if field.live_when == switch and field.mirror_of}

    def _drop_sleeping_faults(self):
        """A mistake in a field that has gone to sleep could not be corrected any more, and it would stop every
        start. Gives back their keys. One that only waits for the end of the session can be, so it stays."""
        gone = {key for key in self.faults if self.asleep(key)[0] and not self.locked(key)}
        for key in gone:
            del self.faults[key]
        return gone

    def replace(self, values, network=None, lost=None):
        """Everything ``values`` names, exactly as it is there: a file, a network, a test of an
        assistant. No mirrors are copied, the values already say what upload gets. A file edited by
        hand can hold a number no field takes: it is shown as a mistake, not used."""
        touched = {key for key, value in values.items() if self.values[key] != value or key in self.faults}
        for key, value in values.items():
            self.faults.pop(key, None)
            try:
                self.values[key] = read(FIELDS[key], value)
            except ValueError as fault:
                self.faults[key], self.typed[key] = str(fault), str(value)
        touched |= self._drop_sleeping_faults()
        self.profile = self._matching_network(self.values) if network is None else network
        if any(key in SETTING_TO_PRESET for key in touched):
            self.lost = lost
        self.changed.emit(touched)

    def load_network(self, name):
        """Values that were nobody's network are saved nowhere: ``give_back`` has them, also after a second
        and a third network was tried."""
        lost = self.lost if self.profile else {key: self.values[key] for key in SETTING_TO_PRESET}
        self.replace(preset_to_settings(self.networks.get(name)), name, lost)

    def give_back(self):
        if self.lost is not None:
            self.replace(self.lost)

    def let_go(self):
        """The person does not want them any more."""
        self.lost = None
        self.changed.emit(set())

    def take_back(self):
        """Back to what the running session does."""
        if self.applied is not None:
            self.replace({**self.applied, **{key: self.values[key] for key in UI_ONLY_KEYS}})

    def bring_back(self, keys):
        """What these settings do in the running session. The switch they need there goes on, and what else it
        wakes keeps doing what it does now."""
        applied, values = self.applied, {}
        if applied is None:
            return
        for switch in {FIELDS[key].live_when for key in keys if not self.dormant(key, applied)} - {""}:
            if not self.values[switch]:
                values.update({**self._mirrors(switch), switch: True})
        for key in keys:
            mirror = FIELDS[key].mirror_of
            values[key] = applied[mirror if mirror and self.dormant(key, applied) else key]
        self.replace(values)

    def clear(self):
        """Everything back to a network that works normally, as one change."""
        self.cleared = {key: self.values[key] for key in self._clearable()}
        self.replace({key: DEFAULT_SETTINGS[key] for key in self.cleared})

    def unclear(self):
        """The values from before ``clear``, as far as they can be set now."""
        values, self.cleared = self.cleared, None
        self.replace({key: values[key] for key in self._clearable() if key in values})

    def _clearable(self):
        stay = APART if self.applied is None else APART | self.fixed
        return [key for key in DEFAULT_SETTINGS if key not in stay]

    def recheck_network(self):
        """One of the person's own networks is gone: these values may be nobody's now."""
        self.profile = self._matching_network(self.values)
        self.changed.emit(set())

    # -- what it says ------------------------------------------------------------------------------ #
    def settings(self):
        """The whole form, or ``ValueError`` with the first mistake in it."""
        if self.faults:
            raise ValueError(next(iter(self.faults.values())))
        return dict(self.values)

    def raw(self):
        """As it stands on the screen, mistakes and all."""
        return {**self.values, **{key: self.typed[key] for key in self.faults}}

    def dormant(self, key, values=None):
        """Asked only when another setting is on, and that one is off: the value means nothing."""
        switch = FIELDS[key].live_when
        return bool(switch) and not (self.values if values is None else values)[switch]

    def locked(self, key):
        """Does the running session keep this one until its end?"""
        return self.applied is not None and key in self.fixed

    def asleep(self, key):
        """(can this not be changed now, the key of the words that say why or "")."""
        field = FIELDS[key]
        other = fields.overriding_field(field)
        if other is not None and fields.is_active(other, self.values[other.key]):
            return True, field.override_note
        if self.locked(key):
            return True, "fields.locked_running"
        need = NEEDS.get(key)
        return self.dormant(key) or bool(need and not self.values[need]), ""

    def playing(self):
        """The network the running session has, whatever the form says now. "" = values of a person's own."""
        return "" if self.applied is None else self._matching_network(self.applied)

    def _matching_network(self, values):
        """The network these values are. The one chosen last wins, then the ready ones."""
        for name in (self.profile, *PRESETS, *self.networks.names()):
            stored = self.networks.get(name)
            if stored and self._alike(values, preset_to_settings(stored), SETTING_TO_PRESET):
                return name
        return ""

    def _effect(self, key, values):
        """What a setting comes to: one asked apart for upload is the download's while that is off, and
        another that sleeps is nothing."""
        if not self.dormant(key, values):
            return values[key]
        mirror = FIELDS[key].mirror_of
        return values[mirror] if mirror else None

    def _alike(self, one, other, keys):
        """"Separate upload" alone changes nothing: it is seen in the values it separates. A value asleep on
        both sides is told by the one it follows."""
        return all(key == "asym" or self.dormant(key, one) and self.dormant(key, other)
                   or self._effect(key, one) == self._effect(key, other) for key in keys)

    def _as_applied(self, keys):
        return self._alike(self.values, self.applied, keys)

    def differs(self, key, values=None):
        """Not as in a fresh window. "Separate upload" is seen in the values it separates."""
        values = self.values if values is None else values
        return key != "asym" and not self.dormant(key, values) and values[key] != DEFAULT_SETTINGS[key]

    def anything_set(self, values=None):
        """Does it change anything about the traffic? Choosing WHOSE traffic alone does not."""
        return changes_traffic(self.values if values is None else values)

    def nothing_differs(self):
        return not any(self.differs(key) for key in self.values if key not in APART)

    def narrows(self):
        """Can the servers chosen here be captured alone? None = nobody asked for that, or a mistake
        in them has to be corrected first."""
        values = self.values
        if not values["narrow_filter"]:
            return None
        try:
            ip = parse_matcher(setting_expression("dst_ip", values["dst_ip"]), KIND_IP)
            port = parse_matcher(port_expression(values["dst_port"]), KIND_INT, bounds=PORT_BOUNDS)
        except ValueError:
            return None
        port = narrowing_port(port, values["nat_filter"], values["nat_filter_any_port"])
        return narrowed_filter(windivert_for(values["filter"]), ip, port)[1]

    # -- against the running session ----------------------------------------------------------------- #
    def _not_as_applied(self):
        if self.applied is None:
            return set()
        return {key for key in self.values if key not in UI_ONLY_KEYS and not self._as_applied((key,))}

    def unapplied(self, key):
        """Would "Apply changes" hand this one to the session?"""
        return key not in UI_ONLY_KEYS and key not in self.fixed and self.waits((key,))

    def waits(self, keys):
        """Does one of these settings mean something else in the running session?"""
        return self.applied is not None and not self._as_applied(keys)

    def pending(self):
        """Keys of what "Apply changes" would hand to the session."""
        return {key for key in self.values if self.unapplied(key)}

    def waiting(self):
        """Keys of what only the next session will use."""
        return self._not_as_applied() & self.fixed
