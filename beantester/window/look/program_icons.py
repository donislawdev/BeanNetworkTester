"""The icon of a program: on Windows out of its own file, on Linux out of the icons of the desktop.

The way of Qt (``QFileIconProvider``) works on the window's thread only, and the programs of one computer took
it 2 seconds and 7 MB. ``read`` takes half a second on a thread of its own, and all its pictures 0.3 MB
(measured 2026-12-29, 127 programs).
"""
import re
from ctypes import byref, wintypes

from PySide6.QtCore import QSize
from PySide6.QtGui import QIcon, QImage, QPixmap

from ... import crashlog
from ...winenv import user32

NO_FILE = 0xFFFFFFFF
# The name of a process is looked for among the icons of the desktop, so it must not lead anywhere else.
A_NAME = re.compile(r"\w[\w.+-]*")


def read(path, side):
    """On any thread: a square picture of ``side`` points out of the file of a program, or None. A file on
    another computer is not asked: the network can be the very one that a session makes worse."""
    system = user32()
    if not hasattr(system, "PrivateExtractIconsW") or not path or path.startswith("\\\\"):
        return None
    with crashlog.quiet("window.program_icons"):
        icon = wintypes.HICON()
        found = system.PrivateExtractIconsW(path, 0, side, side, byref(icon), None, 1, 0)
        if found not in (0, NO_FILE) and icon.value:
            try:
                picture = QImage.fromHICON(icon.value)
            finally:
                system.DestroyIcon(icon)
            return None if picture.isNull() else picture
    return None


def finished(name, picture, side, ratio):
    """On the window's thread: what can be drawn, from the picture that was read or from the desktop's icons.
    None = the program has no icon."""
    if picture is not None:
        drawn = QPixmap.fromImage(picture)
        drawn.setDevicePixelRatio(ratio)
        return drawn
    if not A_NAME.fullmatch(name):
        return None
    themed = QIcon.fromTheme(name.lower())
    return None if themed.isNull() else themed.pixmap(QSize(side, side), ratio)
