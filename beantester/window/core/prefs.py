"""What a person set for the program itself, and how a speed is written because of it.

The registry is the program's own (``gui/prefs.py``), the values live in ui.json. Everything counts
in KB/s: the unit changes only what is written on the screen.
"""
from ...gui import prefs as registry
from ...gui import rates
from ...gui.prefs import CHOICE, PREFS, PROFILE, Pref
from ...validators import parse_number
from .notify import Notifier

NORMAL = 100
# Percent of the designed size. Both work at once.
SCALES = {"interface_size": (80, 90, 100, 110, 125, 150, 175, 200), "text_size": (90, 100, 110, 125, 150)}
_NEW = (
    Pref("interface_size", CHOICE, "win.set.interface", "win.set.interface_about", default=NORMAL,
         choices=tuple((size, f"{size}%") for size in SCALES["interface_size"])),
    Pref("text_size", CHOICE, "win.set.text", "win.set.text_about", default=NORMAL,
         choices=tuple((size, f"{size}%") for size in SCALES["text_size"])),
    # Any name is kept: a theme is a file, and one taken away today may be back tomorrow.
    Pref("theme", PROFILE, "win.set.theme", "", default=""),
)
KNOWN = {pref.key: pref for pref in (*PREFS, *_NEW)}


class Prefs:
    def __init__(self, ui, keep=None):
        """``keep()`` writes the settings file and gives back what went wrong, or None."""
        self.ui, self.keep = ui, keep or ui.persist
        self._unkept = False                # the last write failed, so the same value has to be written again
        self.changed = Notifier()           # (key)

    def __getitem__(self, key):
        """The value in force. A file edited by hand gives the default, never a broken window."""
        pref = KNOWN[key]
        return registry.coerce(pref, self.ui.get(registry.ui_key(key), pref.default))

    def put(self, key, value):
        self.put_all({key: value})

    def put_all(self, values):
        """Kept at once and in one write: a preference survives also when the program does not end well."""
        new = [key for key, value in values.items() if value != self[key]]
        for key in new:
            self.ui.set(registry.ui_key(key), values[key])
        if new or self._unkept:
            self._unkept = bool(self.keep())
        for key in new:
            self.changed.emit(key)

    def typed(self, key, text):
        """Keeps a number a person typed. Returns what is wrong with it, "" = nothing; then the last
        good one stays in force."""
        pref = KNOWN[key]
        try:
            value = parse_number(text.strip(), pref.label, pref.bounds)
        except ValueError as fault:
            return str(fault)
        self.put(key, int(value) if pref.whole or float(value).is_integer() else value)
        return ""

    def show(self, key, value):
        """What is true, when the file could not be written: the window says no more than that."""
        if value != self[key]:
            self.ui.set(registry.ui_key(key), value)
            self.changed.emit(key)

    # -- a speed -------------------------------------------------------------------------------- #
    @property
    def unit(self):
        return rates.UNIT_LABEL[self["rate_unit"]]

    @property
    def factor(self):
        return rates.UNIT_FACTOR[self["rate_unit"]]

    def figure(self, kbps):
        """The number alone: "1,024", "8.39"."""
        whole, dot, rest = rates.format_rate(kbps, self["rate_unit"]).partition(".")
        return f"{int(whole):,}{dot}{rest}"

    def speed(self, kbps):
        """The number with its unit. A speed that is only small never reads as none."""
        if 0 < kbps and not float(self.figure(kbps).replace(",", "")):
            return rates.rate_cell(kbps, self["rate_unit"])
        return f"{self.figure(kbps)} {self.unit}"

    def exact_speed(self, kbps):
        """A limit a person set: "1.25 MB/s", or "1,000 KB/s" where that would have to be rounded."""
        megabytes = kbps * rates.UNIT_FACTOR["mb"]
        if self["rate_unit"] == rates.DEFAULT_UNIT and megabytes >= 1 and round(megabytes, 2) == megabytes:
            return f"{megabytes:,g} {rates.UNIT_LABEL['mb']}"
        return self.speed(kbps)

    def short_speed(self, kbps):
        """In a line with little room, such as under the name of a network."""
        megabytes = kbps * rates.UNIT_FACTOR["mb"]
        if self["rate_unit"] == rates.DEFAULT_UNIT and megabytes >= 1:
            return f"{round(megabytes, 1):g} {rates.UNIT_LABEL['mb']}"
        return self.speed(kbps)

    def both(self, pair):
        """Download and upload in one line."""
        return f"↓ {self.figure(pair[0])}  ↑ {self.figure(pair[1])} {self.unit}"

    def cell(self, kbps):
        """A speed in a table. "" when there is none to speak of."""
        return rates.rate_cell(kbps, self["rate_unit"])
