"""Settings of the program itself. They take effect at once, except where a line says otherwise."""
import sys
from functools import partial

from PySide6.QtWidgets import QVBoxLayout, QWidget

from ...gui.prefs import BOOL, NUMBER
from ...i18n import T, available_languages, current_language, field_name
from ...utils import number_string
from ..core import counters
from ..core.form import FIELDS
from ..core.prefs import KNOWN, NORMAL, SCALES
from ..look.palette import DEFAULT
from ..look.theme import SYSTEM, theme
from ..widgets.base import label, px, rule
from ..widgets.boxes import Card, Columns, Grid
from ..widgets.buttons import Button, Switch
from ..widgets.inputs import Choice, Input
from ..widgets.scroll import Scroll
from ..widgets.setting import Setting
from ..widgets.tabs import TabbedPage
from ..widgets.tiles import ThemeTile
from .fields import Bound
from .settings_assistants import AppsCard, PermissionsCard
from .settings_keys import EverywhereCard, FixedCard, HereCard

# (title, the settings in it): names of preferences, of settings of the form, or of a builder in ``GeneralCard``
CARDS = (("win.set.look", ("theme", "language", "interface_size", "text_size")),
         ("win.set.numbers", ("rate_unit", "chart_seconds", "row_limit", "log_lines")),
         ("prefs.group_behaviour", ("confirm_close", "restore_profile", "countdown_window", "sounds", "reset_layout")),
         ("win.set.counted", ("scope_view_to_target", "narrow_filter")))
# Where the registry's name of a setting speaks of the old window, and a line about it where the name is not enough.
NAMES = {"restore_profile": "win.set.restore", "scope_view_to_target": "win.set.scope_view"}
ABOUT = {"rate_unit": "win.set.unit_about", "chart_seconds": "win.set.chart_about", "row_limit": "win.set.rows_about",
         "log_lines": "win.set.log_about", "restore_profile": "win.set.restore_about",
         "countdown_window": "win.set.clock_about", "sounds": "win.set.sounds_about",
         "reset_layout": "win.set.reset_about", "scope_view_to_target": "win.set.scope_view_about",
         "narrow_filter": "win.set.narrow_about", "interface_size": "win.set.interface_about",
         "text_size": "win.set.text_about"}


class Themes(QWidget):
    """Every theme as a picture. A new theme file shows up here by itself."""

    def __init__(self, prefs):
        super().__init__()
        self.prefs = prefs
        self.tiles = {name: ThemeTile(T(one["title"]), one) for name, one in theme.themes.items()}
        self.tiles[SYSTEM] = ThemeTile(T("win.theme.system"), theme.themes["light"], theme.themes["dark"],
                                       tip=T("win.theme.system_tip"))
        for name, tile in self.tiles.items():
            tile.clicked.connect(lambda _on=False, name=name: self._choose(name))
        box = QVBoxLayout(self)
        box.setContentsMargins(0, px("space_xs"), 0, px("space_s"))
        box.setSpacing(px("space_s"))
        box.addWidget(label(T("win.set.theme")))
        box.addWidget(Grid(self.tiles.values(), "theme_width", gap="space_s"))
        self.refresh()

    def _choose(self, name):
        self.prefs.put("theme", name)
        self.refresh()                      # a click on the chosen one unticked it

    def refresh(self):
        chosen = self.prefs["theme"] or DEFAULT
        for name, tile in self.tiles.items():
            tile.setChecked(name == chosen)


class GeneralCard(Card):
    """A card of settings, each drawn by its kind in the registry."""

    def __init__(self, window, title, keys):
        super().__init__(T(title))
        self.window_, self.program, self.prefs = window, window.program, window.program.prefs
        self.again, self.lines = {}, {}     # key -> shows the value in force, key -> its line
        self.own = {"theme": self._theme, "language": self._language, "text_size": self._text_size,
                    "interface_size": self._interface_size, "reset_layout": self._reset_layout,
                    "narrow_filter": self._narrow_filter}      # more than a value of its kind
        shown = [key for key in keys if key not in KNOWN or not KNOWN[key].platforms
                 or sys.platform in KNOWN[key].platforms]
        for at, key in enumerate(shown):
            if at:
                self.add(rule())
            self.lines[key] = self._one(key)
            self.add(self.lines[key])
        self.program.prefs.changed.connect(self._pref_changed)

    def _pref_changed(self, key):
        if key in self.again:
            self.again[key]()

    def _one(self, key):
        if key in self.own:
            return self.own[key]()
        if key in FIELDS:
            return self._of_form(key)
        pref = KNOWN[key]
        control = {BOOL: self._switch, NUMBER: self._number}.get(pref.kind, self._choice)
        name = T(NAMES[key]) if key in NAMES else field_name(pref.label)
        line = Setting(name, T(ABOUT[key]) if key in ABOUT else "", control(pref, name), T(pref.tip))
        if pref.kind == NUMBER:
            line.control.textEdited.connect(lambda text: self._typed(key, line, text))
            line.control.editingFinished.connect(lambda: self._show_kept(key, line))
        return line

    # -- by kind -------------------------------------------------------------------------------- #
    def _switch(self, pref, name):
        out = Switch(name, self.prefs[pref.key], partial(self.prefs.put, pref.key))
        self.again[pref.key] = lambda: out.setChecked(self.prefs[pref.key])
        return out

    def _choice(self, pref, name):
        out = Choice(pref.choices, name, T(pref.tip), "choice_width")
        self.again[pref.key] = lambda: out.choose(self.prefs[pref.key])
        self.again[pref.key]()
        out.currentIndexChanged.connect(lambda _at: self.prefs.put(pref.key, out.currentData()))
        return out

    def _number(self, pref, name):
        out = Input(T(pref.unit_key) if pref.unit_key else "", "number_width", name=name, tip=T(pref.tip), number=True)
        out.setText(number_string(self.prefs[pref.key]))
        return out

    def _typed(self, key, line, text):
        fault = self.prefs.typed(key, text)
        line.control.set_fault(fault)
        line.tell(fault)

    def _show_kept(self, key, line):
        """Of 500.9 lines 500 are kept, and the field says so. A mistake stays as it was typed."""
        if not self.prefs.typed(key, line.control.text()):
            line.control.put(number_string(self.prefs[key]))

    def _of_form(self, key):
        """A setting that belongs to a session, and is not a part of the test itself."""
        form = self.program.form
        bound = Bound(form, key, switch=True)
        line = Setting(bound.name, T(ABOUT[key]), bound.widget, bound.tip)

        def look(_keys=None):
            bound.refresh()
            line.tell(form.faults.get(key, ""))
        form.changed.connect(look)
        self.program.session.changed.connect(look)
        return line

    # -- the ones that are more than a value ------------------------------------------------------ #
    def _theme(self):
        out = Themes(self.prefs)
        self.again["theme"] = out.refresh
        return out

    def _language(self):
        out = Choice(available_languages(), T("win.set.language"), "", "choice_width")
        out.choose(current_language())
        out.currentIndexChanged.connect(lambda _at: self.window_.speak_soon(out.currentData()))
        return Setting(out.accessibleName(), "", out)

    def _interface_size(self):
        return self._scale("interface_size", lambda size: (size, self.prefs["text_size"]))

    def _text_size(self):
        return self._scale("text_size", lambda size: (self.prefs["interface_size"], size))

    def _scale(self, key, both):
        """The steps of a size. One that this screen has no room for is there, grey, and says why."""
        fits = {size: self.window_.fits(*both(size)) for size in SCALES[key]}
        words = {True: "win.set.percent", False: "win.set.too_big"}
        name = T(KNOWN[key].label)
        out = Choice([(size, T("win.set.normal", percent=size) if size == NORMAL else T(words[good], percent=size))
                      for size, good in fits.items()], name, "", "choice_width")
        for at, good in enumerate(fits.values()):
            out.model().item(at).setEnabled(good)
        out.choose(self.prefs[key])
        out.currentIndexChanged.connect(lambda _at: self.prefs.put(key, out.currentData()))
        return Setting(name, T(ABOUT[key]), out)

    def _reset_layout(self):
        pref = KNOWN["reset_layout"]
        return Setting(T(pref.label), T(ABOUT[pref.key]),
                       Button(T("win.set.reset"), on_click=self.program.forget_layout))

    def _narrow_filter(self):
        """With what it would do for the servers chosen now."""
        line = self._of_form("narrow_filter")

        def look(_keys=None):
            line.tell(*counters.narrowed(self.program))
        self.program.form.changed.connect(look)
        self.program.session.changed.connect(look)
        look()
        return line


class CardsTab(Scroll):
    """The cards of one tab, side by side in room that scrolls. A card may ``tick()``."""

    def __init__(self, *cards):
        inner = QWidget()
        box = QVBoxLayout(inner)
        box.setContentsMargins(0, 0, px("space_s"), px("space_xl"))
        box.addWidget(Columns(cards, "settings_width"))
        box.addStretch(1)
        super().__init__(inner, steady=True)
        self.ticking = [card.tick for card in cards if hasattr(card, "tick")]
        self.lines = {key: line for card in cards for key, line in getattr(card, "lines", {}).items()}

    def point_at(self, key):
        """Brings a setting into sight, with the keyboard on it: its frame says which one was meant."""
        line = self.lines[key]
        self.widget().adjustSize()          # a page that was just built has no places yet
        self.ensureWidgetVisible(line)
        line.control.setFocus()

    def tick(self):
        for tick in self.ticking:
            tick()


class SettingsPage(TabbedPage):
    def __init__(self, window):
        program = window.program
        super().__init__((
            (T("win.set.general"), lambda: CardsTab(*(GeneralCard(window, *card) for card in CARDS))),
            (T("win.set.keys"), lambda: CardsTab(HereCard(program), FixedCard(), EverywhereCard(program))),
            (T("prefs.group_assistants"), lambda: CardsTab(PermissionsCard(program), AppsCard(program)))),
            to_edge=True)
        self.tabs.pick(0)

    def open_card(self, key):
        """Somebody elsewhere in the window named a setting of the first tab."""
        self.tabs.pick(0)
        self.parts[0].point_at(key)
