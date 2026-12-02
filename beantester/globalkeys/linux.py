"""Global shortcuts on Linux, the window's side: everything goes through the
person-side helper (``person_helper``), which picks the route (the desktop's portal
under Wayland, ``XGrabKey`` under X11) - the window, running as root, can use
neither itself.

A bind does not wait for its answer. Under Wayland the desktop may first ask the
person in a window of its own, for minutes; the Tk thread must not stop for that.
So ``bind`` says ``PENDING`` for every chord at once, and ``results`` gives the
answer when the helper has sent it - Settings re-reads it on every tick.
"""
from .. import hotkeys, person_helper
from ..i18n import T
from .common import FAILED, PENDING, STOPPED, Registration

_LABELS = {action.id: action.label for action in hotkeys.GLOBAL_ACTIONS}


class HelperKeys:
    def __init__(self, helper=None):
        self.helper = helper or person_helper.shared()
        self.fired = self.helper.fired

    def bind(self, table):
        table = list(table)
        # The portal shows the description beside each chord in the desktop's own
        # window; the action's Settings label is the words the person already knows.
        rows = [[action, chord.text(), T(_LABELS.get(action, action))]
                for action, chord in table]
        # Turning the shortcuts on is the consent to the menu entry the portal
        # needs (owner's decision 2026-12-01); a bind is sent only while they are on.
        sent = self.helper.bind(rows, entry=bool(table))
        if sent:
            return [Registration(action, PENDING) for action, _chord in table]
        return [Registration(action, FAILED, STOPPED) for action, _chord in table]

    def results(self):
        return [Registration(action, status, detail)
                for action, (status, detail) in self.helper.results.items()]

    def take_entry(self):
        """The menu entry the helper wrote since the last call, or None."""
        return self.helper.take_entry()

    def remove_entry(self):
        self.helper.send({"op": "remove_entry"})

    def close(self):
        self.helper.bind([], entry=False)
