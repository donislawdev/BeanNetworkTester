"""The shortcuts of the window: what a person can change, what belongs to the window, the places."""
from PySide6.QtGui import QKeySequence, QShortcut

from ...hotkeys import WINDOW_ACTIONS
from ..core.keys import FIXED, OPENS, chord, own
from ..widgets.chords import sequences


AGAIN = ("next_tab", "prev_tab")         # what goes on while the keys are held down: only walking through the pages


class Keymap:
    def __init__(self, window, acts):
        """``acts``: name of an action -> what it does."""
        self.window, self.acts, self.own = window, acts, []
        self.fixed = {keys: self._listen(QKeySequence(keys), lambda page=page: window.program.go_to_place(page.id))
                      for keys, page in OPENS.items()}
        self.fixed.update({keys: self._listen(QKeySequence(keys), acts[fixed.act])
                           for fixed in FIXED for keys in fixed.keys})
        self.read()

    def _listen(self, keys, call, again=False):
        return QShortcut(keys, self.window, activated=call, autoRepeat=again)

    def read(self):
        """The person's own, again after they changed one."""
        for one in self.own:
            one.setEnabled(False)       # at once: deleting waits for the loop, and two for one key do nothing
            one.deleteLater()
        taken = own(self.window.program)
        for keys, one in self.fixed.items():
            one.setEnabled(keys not in taken)
        wanted = {}                     # a file edited by hand can give two actions the same keys: the first has them
        for action in WINDOW_ACTIONS:
            wanted.setdefault(chord(self.window.program, action.id), action.id)
        self.own = [self._listen(keys, self.acts[action], action in AGAIN) for text, action in wanted.items()
                    for keys in sequences(text)]
