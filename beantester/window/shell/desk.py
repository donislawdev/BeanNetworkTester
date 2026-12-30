"""The window's answers to what the core asks (``core/desk.py``)."""
import os

from PySide6.QtCore import QObject, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QGuiApplication
from PySide6.QtWidgets import QApplication, QFileDialog

from ...i18n import T
from ..widgets.ask import AskFirst, AskName, AskNote, Offer, Tell
from ..widgets.base import tip_html
from ..widgets.floating import say_here


class WindowDesk(QObject):
    _woken = Signal()

    def __init__(self, window, settle):
        super().__init__(window)
        self.window, self._settle, self._waits = window, settle, False
        self._woken.connect(self._work, Qt.ConnectionType.QueuedConnection)

    def wake(self):
        """Called from any thread. Many calls in a row are one."""
        if not self._waits:
            self._waits = True
            self._woken.emit()

    def _work(self):
        self._waits = False
        self._settle()

    def later(self, ms, call):
        QTimer.singleShot(ms, self, call)

    def copy(self, text):
        """Read back: Windows lets one program at a time in, and Qt does not say when it was refused."""
        clipboard = QGuiApplication.clipboard()
        clipboard.setText(text)
        return clipboard.text() == text

    def tell(self, words, good=True):
        """Over the window that is in front: a small one can be open over this one."""
        say_here(QApplication.activeModalWidget() or self.window, tip_html(words), good)

    def flash(self):
        QApplication.alert(self.window)

    def fault(self, title, text):
        Tell(self.window, title, text).show_now()

    def sure(self, title, text, action, loses=True):
        return AskFirst(self.window, title, text, action, *(() if loses else ("", "go"))).answer()

    def free(self):
        app = QApplication
        return self.window.isActiveWindow() and app.activeModalWidget() is None and app.activePopupWidget() is None

    def offer(self, title, text, link, after):
        Offer(self.window, title, text, link, after).exec()

    def name(self, title, text, now):
        return AskName(self.window, title, text, now, lambda _typed: ("", "", T("win.ask.save"))).answer()

    def note(self, title, text, now, longest):
        return AskNote(self.window, title, text, now, longest).answer()

    def save_path(self, title, folder, name, ext):
        dialog = self._files(title, folder, ext)
        dialog.setAcceptMode(QFileDialog.AcceptMode.AcceptSave)
        dialog.setDefaultSuffix(ext)
        if name:
            dialog.selectFile(name)
        return self._chosen(dialog)

    def open_folder(self, path):
        """``fromLocalFile``: whatever the name of the folder holds, it is a place on this computer."""
        return os.path.isdir(path) and QDesktopServices.openUrl(QUrl.fromLocalFile(path))

    def open_path(self, title, folder="", ext=".json"):
        dialog = self._files(title, folder, ext)
        dialog.setFileMode(QFileDialog.FileMode.ExistingFile)
        return self._chosen(dialog)

    def _files(self, title, folder, ext):
        dialog = QFileDialog(self.window, title, folder if os.path.isdir(folder) else "")
        dialog.setNameFilters([f"{ext[1:].upper()} (*{ext})", f"{T('dialogs.all_files')} (*)"])
        return dialog

    @staticmethod
    def _chosen(dialog):
        path = dialog.selectedFiles()[0] if dialog.exec() else ""
        dialog.deleteLater()
        return os.path.normpath(path) if path else ""
