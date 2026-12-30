"""Choose from a list instead of typing: search, tick, done. The list is read off the window's thread."""
from PySide6.QtCore import QAbstractListModel, Qt
from PySide6.QtGui import QFontMetrics, QKeySequence, QShortcut
from PySide6.QtWidgets import QListView, QStyle, QStyledItemDelegate, QStyleOptionViewItem

from ...i18n import T
from ..look import program_icons
from ..look.theme import theme
from .base import label, px, row, tip_html
from .floating import tips
from .buttons import Button
from .inputs import SearchInput
from .popup import Modal


AT_ONCE = 16            # so many icons are read before they are shown: the first rows get theirs at once


class Names(QAbstractListModel):
    """The names a search left, each with a tick when it is chosen."""

    def __init__(self):
        super().__init__()
        self.all, self.shown, self.chosen = [], [], set()
        self.notes, self.icons = {}, {}         # name -> what else to know about it, its icon
        self.tips = {}                          # name -> the whole of what its note only counts

    def rowCount(self, parent=None):
        return 0 if parent is not None and parent.isValid() else len(self.shown)

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        name = self.shown[index.row()]
        if role == Qt.ItemDataRole.DisplayRole:
            return name
        if role == Qt.ItemDataRole.AccessibleTextRole:
            said = T("win.pick.is_chosen", name=name) if name in self.chosen else name
            return f"{said}. {self.notes[name]}" if self.notes.get(name) else said
        if role == Qt.ItemDataRole.ToolTipRole:
            return tip_html(self.tips[name], name) if self.tips.get(name) else None
        return None

    def show_only(self, words):
        self.beginResetModel()
        words = words.casefold().split()
        self.shown = [name for name in self.all if all(word in name.casefold() for word in words)]
        self.endResetModel()

    def flip(self, index):
        self.chosen ^= {self.shown[index.row()]}
        self.dataChanged.emit(index, index)


class Line(QStyledItemDelegate):
    """The tick, the icon, the name, and at the other end what else to know about it."""

    def paint(self, painter, option, index):
        names, name = index.model(), index.data()
        blank = QStyleOptionViewItem(option)        # the style sheet draws the choice and the pointer
        option.widget.style().drawPrimitive(QStyle.PrimitiveElement.PE_PanelItemViewItem, blank, painter, option.widget)
        side, gap, ratio, on = px("icon"), px("space_m"), option.widget.devicePixelRatioF(), name in names.chosen
        room = option.rect.adjusted(px("space_s"), 0, -px("space_s"), 0)
        top = room.y() + (room.height() - side) // 2
        painter.drawPixmap(room.x(), top, theme.pixmap("box_on" if on else "box",
                                                       "accent_text" if on else "control_edge", side, ratio))
        room.adjust(side + gap, 0, 0, 0)
        painter.drawPixmap(room.x(), top, names.icons.get(name) or theme.pixmap("window", "text_muted", side, ratio))
        room.adjust(side + px("space_s"), 0, 0, 0)
        painter.setFont(option.font)
        painter.setPen(theme.color("text"))
        middle = Qt.AlignmentFlag.AlignVCenter
        painter.drawText(room, middle, option.fontMetrics.elidedText(name, Qt.TextElideMode.ElideMiddle, room.width()))
        note = names.notes.get(name)
        room.adjust(option.fontMetrics.horizontalAdvance(name) + gap, 0, 0, 0)
        if note and room.width() > 2 * gap:
            small = theme.font("font_caption")
            painter.setFont(small)
            painter.setPen(theme.color("text_muted"))
            painter.drawText(room, middle | Qt.AlignmentFlag.AlignRight,
                             QFontMetrics(small).elidedText(note, Qt.TextElideMode.ElideRight, room.width()))


class PickNames(Modal):
    """``read()`` gives the names and may take its time: it runs in a thread of its own.
    ``find`` stands in the empty search field. ``chosen(names)``: the ones that are chosen already. They come
    first, or a person would have to look for them. ``more(names)`` -> {name: (words about it, the file its
    icon is in, a longer text for who points at it)} may take longer still: the list is there without it.
    ``none``: what it means when nothing is chosen."""

    def __init__(self, parent, title, about, read, find, chosen=lambda names: (), more=None, none=""):
        super().__init__(parent, title)
        self.more, self.none = more, none
        self.before = set()             # what was chosen when the list opened
        self.setFixedSize(px("pick_width"), px("dialog_height"))
        self.names = Names()
        self.search = SearchInput(find)
        self.search.setFixedWidth(px("pick_width") - 2 * px("space_l"))
        self.search.textChanged.connect(self._look_for)
        self.view = QListView()
        self.view.setModel(self.names)
        self.view.setItemDelegate(Line(self.view))
        self.view.setAccessibleName(title)
        tips.watch(self.view.viewport())
        self.view.setUniformItemSizes(True)
        # a click or Space ticks, Enter adds. Not ``activated``: on some desktops one click is that as well,
        # and a name ticked twice is not ticked
        self.view.clicked.connect(self._flip)
        QShortcut(QKeySequence(Qt.Key.Key_Space), self.view, context=Qt.ShortcutContext.WidgetShortcut,
                  activated=lambda: self._flip(self.view.currentIndex()))
        self.note = label("", ink="muted", wrap=True)
        self.use = Button(T("win.pick.use"), "check", "go", on_click=self.accept)
        self.use.setDefault(True)
        box = self.box
        box.addWidget(label(about, ink="muted", wrap=True))
        box.addWidget(self.search)
        box.addWidget(self.view, 1)
        box.addLayout(row(self.note, None, Button(T("buttons.cancel"), on_click=self.reject), self.use))
        self.why_none = T("win.pick.reading")       # why there is no name to choose at all, "" = there are some
        self._count()
        self.search.setFocus()

        def listed():
            names = sorted(set(read()), key=str.casefold)
            before = set(chosen(names))
            return sorted(names, key=lambda name: name not in before), before
        self.read_aside(listed, self._put)

    def _put(self, found, fault):
        names, self.before = found or ([], set())
        self.names.all, self.names.chosen = names, set(self.before)
        self.names.show_only(self.search.text())
        self.why_none = "" if names else T("win.pick.nothing")
        if fault:
            self.why_none = T("win.pick.failed", problem=fault)
        self._count()
        if names and self.more:
            self.read_aside(lambda: self.more(names), self._put_more)

    def _put_more(self, told, _fault):
        """Without it the names can be chosen as well, so a fault is only in the notes of the program."""
        if told:
            self.names.notes = {name: words for name, (words, _path, _tip) in told.items() if words}
            self.names.tips = {name: tip for name, (_words, _path, tip) in told.items() if tip}
            self.view.viewport().update()
            self._read_icons([(name, told[name][1]) for name in self.names.all if name in told])

    def _read_icons(self, files, begin=0):
        """Some of them, then the next: closing the window ends it."""
        side, ratio, end = px("icon"), self.devicePixelRatioF(), begin + AT_ONCE
        now = files[begin:end]

        def put(pictures, _fault):
            for at, (name, _path) in enumerate(now if pictures else ()):
                self.names.icons[name] = program_icons.finished(name, pictures[at], side, ratio)
            self.view.viewport().update()
            if end < len(files):
                self._read_icons(files, end)
        self.read_aside(lambda: [program_icons.read(path, round(side * ratio)) for _name, path in now], put)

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
        self.note.setText(said or (T("win.pick.chosen", n=count) if count else self.none))
        self.use.setEnabled(self.names.chosen != self.before)

    def picked(self):
        """The names that are chosen now, or None when the window was closed without using them."""
        return set(self.names.chosen) if self.exec() else None
