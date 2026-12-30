"""Screens come and go: who is told of it. Where a window may stand on them is in ``widgets/floating.py``.

It happens while the program runs: a laptop leaves its desk, a projector is switched off, somebody
changes the size of the letters of one of them. A window left where no screen is cannot be reached any more.
"""
from PySide6.QtCore import QObject, QTimer, Signal
from PySide6.QtGui import QGuiApplication

SETTLE_MS = 400                 # the system moves windows by itself first, and tells about it in several steps


class Screens(QObject):
    """Tells its owner, once, that the screens are not what they were."""
    changed = Signal()

    def __init__(self, owner):
        super().__init__(owner)
        self.settling = QTimer(self, singleShot=True, interval=SETTLE_MS)
        self.settling.timeout.connect(self.changed)
        app = QGuiApplication.instance()
        app.screenAdded.connect(self._listen)
        for signal in (app.screenAdded, app.screenRemoved, app.primaryScreenChanged):
            signal.connect(self._heard)
        for screen in app.screens():
            self._listen(screen)

    def _listen(self, screen):
        screen.availableGeometryChanged.connect(self._heard)

    def _heard(self, _what):
        self.settling.start()
