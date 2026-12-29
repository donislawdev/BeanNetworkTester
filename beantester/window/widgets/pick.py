"""Choose from a list instead of typing: search, tick, done. The list is read off the window's thread."""
from PySide6.QtCore import QAbstractListModel, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QListView

from ...i18n import T
from ..look.theme import theme
from .base import label, px, row
from .buttons import Button
from .inputs import SearchInput
from .popup import Modal


class Names(QAbstractListModel):
    """The names a search left, each with a tick when it is chosen."""

    def __init__(self, ratio):
        super().__init__()
        self.all, self.shown, self.chosen, self.ratio = [], [], set(), ratio

    def rowCount(self, parent=None):
        return 0 if parent is not None and parent.isValid() else len(self.shown)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        name = self.shown[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return name
        if role == Qt.ItemDataRole.DecorationRole:
            on = name in self.chosen
            return theme.icon("box_on" if on else "box", "accent_text" if on else "control_edge", self.ratio, px("icon"))
        if role == Qt.ItemDataRole.AccessibleTextRole:
            return T("win.pick.is_chosen", name=name) if name in self.chosen else name
        return None

    def show_only(self, words):
        self.beginResetModel()
        words = words.casefold().split()
        self.shown = [name for name in self.all if all(word in name.casefold() for word in words)]
        self.endResetModel()

    def flip(self, index):
        self.chosen ^= {self.shown[index.row()]}
        self.dataChanged.emit(index, index)


class PickNames(Modal):
    """``read()`` gives the names and may take its time: it runs in a thread of its own.
    ``find`` stands in the empty search field."""

    def __init__(self, parent, title, about, read, find):
        super().__init__(parent, title)
        self.setFixedSize(px("dialog_width"), px("dialog_height"))
        self.names = Names(self.devicePixelRatioF())
        self.search = SearchInput(find)
        self.search.setFixedWidth(px("dialog_width") - 2 * px("space_l"))
        self.search.textChanged.connect(self._look_for)
        self.view = QListView()
        self.view.setModel(self.names)
        self.view.setAccessibleName(title)
        self.view.setUniformItemSizes(True)
        # a click or Space ticks, Enter adds. Not ``activated``: on some desktops one click is that as well,
        # and a name ticked twice is not ticked
        self.view.clicked.connect(self._flip)
        QShortcut(QKeySequence(Qt.Key.Key_Space), self.view, context=Qt.ShortcutContext.WidgetShortcut,
                  activated=lambda: self._flip(self.view.currentIndex()))
        self.note = label("", ink="muted", wrap=True)
        self.add = Button(T("win.pick.add"), "plus", "go", on_click=self.accept)
        self.add.setDefault(True)
        box = self.box
        box.addWidget(label(about, ink="muted", wrap=True))
        box.addWidget(self.search)
        box.addWidget(self.view, 1)
        box.addLayout(row(self.note, None, Button(T("buttons.cancel"), on_click=self.reject), self.add))
        self.why_none = T("win.pick.reading")       # why there is no name to choose at all, "" = there are some
        self._count()
        self.search.setFocus()
        self.read_aside(lambda: sorted(set(read()), key=str.casefold), self._put)

    def _put(self, names, fault):
        self.names.all = names or []
        self.names.show_only(self.search.text())
        self.why_none = "" if names else T("win.pick.nothing")
        if fault:
            self.why_none = T("win.pick.failed", problem=fault)
        self._count()

    def _look_for(self, text):
        self.names.show_only(text)
        self._count()

    def _flip(self, index):
        if index.isValid():
            self.names.flip(index)
            self._count()

    def _count(self):
        count = len(self.names.chosen)
        said = self.why_none or ("" if self.names.shown else T("win.pick.no_match"))
        self.note.setText(T("win.pick.chosen", n=count) if count else said)
        self.add.setEnabled(bool(count))

    def picked(self):
        """The chosen names, or an empty list when the window was closed without "Add"."""
        return sorted(self.names.chosen, key=str.casefold) if self.exec() else []
