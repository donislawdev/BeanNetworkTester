"""The programs of the last sessions: a person who tests the same three all day types none of them again."""
from ...matchers import split_terms
from .notify import Notifier

KEY = "recent_targets"
MOST = 5
LONGEST = 500           # signs: a longer one was not typed by a person


class LastPrograms:
    def __init__(self, ui):
        self.ui = ui                    # the window's own file, which can be edited by hand
        self.changed = Notifier()       # ()

    @property
    def targets(self):
        """What stood in the field, whole, the newest first."""
        return [text for text in self.ui.get(KEY)
                if isinstance(text, str) and text.strip() and len(text) <= LONGEST][:MOST]

    def note(self, target):
        """A session touches these programs. The number of a process means something else tomorrow, so a
        target of nothing but numbers is not kept."""
        named = any(not term.strip("! ").isdigit() for term in split_terms(target))
        if named and len(target) <= LONGEST:
            self._keep([target, *(old for old in self.targets if old.casefold() != target.casefold())][:MOST])

    def forget(self):
        self._keep([])

    def _keep(self, targets):
        if targets != self.targets:
            self.ui.set(KEY, targets)
            self.ui.persist()
            self.changed.emit()
