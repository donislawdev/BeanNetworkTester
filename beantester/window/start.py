"""Opens the window: the program first, then the look, then the window, then what can wait."""
import os
import sys

import PySide6
from PySide6.QtCore import QRectF, QSize, QTimer
from PySide6.QtGui import QIcon, QPainter
from PySide6.QtWidgets import QApplication

from .. import appinfo, desktop
from ..gui import csv_export
from ..i18n import current_language
from ..paths import resource_path
from . import screen
from .core.state import State
from .look.palette import DEFAULT
from .look.theme import theme
from .shell.window import Window


DOT = 0.42                      # of the icon: a green dot while a session runs, seen on the taskbar


def running_icon(icon):
    """The same icon with a green dot, for every size it has."""
    out = QIcon()
    for size in icon.availableSizes() or [QSize(32, 32)]:
        picture = icon.pixmap(size)
        painter = QPainter(picture)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(theme.color("nav"))
        painter.setBrush(theme.color("good"))
        side = size.width() * DOT
        painter.drawEllipse(QRectF(size.width() - side - 1, size.height() - side - 1, side, side))
        painter.end()
        out.addPixmap(picture)
    return out


def dress(app, prefs):
    """The theme, the letters of the language and the two sizes a person chose."""
    theme.start(app, prefs["theme"] or DEFAULT)
    theme.blends = screen.sees_through(app.platformName())
    theme.write_in(app, current_language())
    theme.set_scale(app, prefs["interface_size"] / 100, prefs["text_size"] / 100)


def on_fault(window):
    """What Python calls for an error nobody caught. Ctrl+C in the terminal is not one: it closes the window."""
    def told(kind, error, _trace):
        if issubclass(kind, KeyboardInterrupt):
            QTimer.singleShot(0, window.close)
        else:
            window.program.fault(error)
    return told


def main(program=None):
    app = QApplication.instance() or QApplication(
        [*sys.argv[:1], *screen.arguments(os.path.dirname(PySide6.__file__))])
    app.setApplicationName(appinfo.APP_NAME)
    app.setDesktopFileName(desktop.ENTRY_ID)            # Linux: the entry in the menu this window belongs to
    program = program or State()
    dress(app, program.prefs)
    icon = QIcon(str(resource_path("bean.ico")))
    window = Window(program, icon, running_icon(icon))
    sys.excepthook = on_fault(window)
    window.show()
    QTimer.singleShot(0, program.open)
    code = app.exec()
    csv_export.wait_for_files()
    return code
