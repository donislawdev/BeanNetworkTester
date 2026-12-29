"""The shortcuts: the window's own, the ones that stay, the ones that work from any program."""
import sys

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QGridLayout

from ... import hotkeys
from ...gui.global_shortcuts import ENABLED
from ...i18n import T
from ...presets import PRESETS
from ..core import keys
from ..core.networks import shown_name
from ..core.prefs import KNOWN
from ..widgets.base import label, pairs, px, row, set_ink
from ..widgets.boxes import Card
from ..widgets.buttons import Button, Switch
from ..widgets.chords import KeyBox
from ..widgets.inputs import Choice
from ..widgets.setting import Setting

ASKS_MS = 500                   # how often a desktop that has not answered yet is asked again


class KeysCard(Card):
    """Boxes for the keys of a set of actions, what is wrong with the last ones, the way back."""

    def __init__(self, program, title, about, wanted):
        """``wanted``: the names of the preferences that hold the keys."""
        super().__init__(T(title), T(about))
        self.program, self.wanted, self.boxes = program, tuple(wanted), {}
        self.above()
        self.grid = QGridLayout()
        self.grid.setHorizontalSpacing(px("space_m"))
        self.grid.setVerticalSpacing(px("space_s"))
        for key in self.wanted:
            pref, line = KNOWN[key], self.grid.rowCount()
            name = keys.name(key)
            box = self.boxes[key] = KeyBox(name, T(pref.tip), lambda chord, key=key: self._take(key, chord),
                                           self._refused)
            self.grid.addWidget(label(name, ink="soft", wrap=True), line, 0)
            self.grid.addWidget(box, line, 1)
            self.beside(key, line)
        self.grid.setColumnStretch(0, 1)
        self.add(self.grid)
        self.fault = self.add(label("", ink="bad", wrap=True))
        self.back = Button(T("prefs.shortcuts_restore"), tip=T("tips.shortcuts_restore"),
                           on_click=lambda: keys.restore(program, self.wanted))
        self.add(row(self.back, stretch_last=True))
        program.prefs.changed.connect(lambda _key: self.refresh())
        self.refresh()

    def above(self):
        """What a card has before its boxes."""

    def beside(self, key, line):
        """What a card has after a box."""

    def _take(self, key, chord):
        if chord is not None:
            keys.check(self.program, key, chord)
        self.program.prefs.put(key, chord.text() if chord else "")
        self.refresh()

    def _refused(self, error):
        self.fault.setText(keys.words(error))
        self.fault.show()

    def refresh(self):
        self.fault.hide()
        for key, box in self.boxes.items():
            box.put(self.program.prefs[key])
        self.back.setEnabled(bool(keys.changed(self.program, self.wanted)))


class HereCard(KeysCard):
    def __init__(self, program):
        super().__init__(program, "prefs.group_shortcuts", "prefs.shortcuts_hint", keys.HERE)


class FixedCard(Card):
    """The ones that belong to the window. There is nothing to change, only to know."""

    def __init__(self):
        super().__init__(T("win.keys.fixed"), T("win.keys.fixed_about"))
        lines = [(fixed.keys[0], T(fixed.does)) for fixed in keys.FIXED if fixed.does]
        lines += [(text, T("win.keys.opens", page=T(page.title))) for text, page in keys.OPENS.items()]
        self.add(pairs([(label(text, role="strong"), label(does, ink="soft", wrap=True))
                        for text, does in lines], "space_xl"))


class EverywhereCard(KeysCard):
    def __init__(self, program):
        self.said, self.profiles = {}, {}
        self.ask_again = QTimer(interval=ASKS_MS, singleShot=True)
        super().__init__(program, "prefs.group_global", "win.keys.everywhere_about", keys.EVERYWHERE)
        self.ask_again.setParent(self)
        self.ask_again.timeout.connect(self.refresh)
        program.networks.changed.connect(self._offer)

    def above(self):
        pref = KNOWN[ENABLED]
        self.on = Switch(T(pref.label), False, lambda on: keys.turn_everywhere(self.program, on))
        self.add(Setting(T(pref.label), T("prefs.global_hint_linux") if sys.platform.startswith("linux") else "",
                         self.on, T(pref.tip)))

    def beside(self, key, line):
        """Which network it switches to, and what the system said about the keys."""
        action = keys.EVERYWHERE[key]
        if action in hotkeys.PROFILE_SLOTS:
            pref = KNOWN[hotkeys.profile_pref_key(action)]
            box = self.profiles[pref.key] = Choice((), T("win.keys.network"), T(pref.tip), "choice_width")
            box.setPlaceholderText(T("win.keys.network"))
            box.currentIndexChanged.connect(lambda _at: self.program.prefs.put(pref.key, box.currentData() or ""))
            self.grid.addWidget(box, line, 2)
        said = self.said[action] = label("", role="caption", wrap=True)
        self.grid.addWidget(said, line + 1, 1, 1, 2)

    def _offer(self):
        """The networks a shortcut can switch to: the ready ones, then the person's own."""
        networks = [(name, shown_name(name)) for name in (*PRESETS, *self.program.networks.names())]
        for key, box in self.profiles.items():
            blocked = box.blockSignals(True)
            box.offer(networks)
            box.setCurrentIndex(box.findData(self.program.prefs[key]))      # none, when it is gone
            box.blockSignals(blocked)

    def refresh(self):
        super().refresh()
        on = self.program.prefs[ENABLED]
        self.on.setChecked(on)
        self._offer()
        for box in (*self.boxes.values(), *self.profiles.values()):
            box.setEnabled(on)              # what does nothing now looks like it
        waits = False
        for action, line in self.said.items():
            text, ink = keys.standing(self.program, action)
            line.setText(text)
            set_ink(line, ink)
            line.setVisible(bool(text))
            waits = waits or keys.waits(self.program, action)
        if waits:                           # nothing tells when the desktop has answered
            self.ask_again.start()
