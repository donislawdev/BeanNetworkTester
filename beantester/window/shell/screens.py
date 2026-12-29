"""Where a window may stand, with one screen or with many.

Screens come and go while the program runs: a laptop leaves its desk, a projector is switched off, somebody
changes the size of the letters of one of them. A window left where no screen is cannot be reached any more.
"""
from PySide6.QtCore import QObject, QRect, QTimer, Signal
from PySide6.QtGui import QGuiApplication

SETTLE_MS = 400                 # the system moves windows by itself first, and tells about it in several steps


def room_at(spot):
    """What a window can use of the screen this point is on. None = no screen is there."""
    screen = QGuiApplication.screenAt(spot)
    return screen and screen.availableGeometry()


def main_room():
    return QGuiApplication.primaryScreen().availableGeometry()


def inside(box, room):
    """``box`` within ``room``: moved no further than it takes, and smaller only where it has no room."""
    wide, high = min(box.width(), room.width()), min(box.height(), room.height())
    return QRect(max(room.left(), min(box.left(), room.left() + room.width() - wide)),
                 max(room.top(), min(box.top(), room.top() + room.height() - high)), wide, high)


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
