"""One table for the whole program: give it a Table (columns as data), then rows with ``put``.

Only the rows on screen are asked for their text, and only the cells whose text changed are drawn
again: most of the cost of a live table is laying out letters. A cell shows what its row said when the
rows were put in order: the engine goes on counting in the same objects, and a number read later
stands in the wrong place of a sorted column. New rows keep what a person had: the scroll,
the selection (by the row's key, not its number), the sort and the columns.
"""
import contextlib
import time
from copy import copy as still

from PySide6.QtCore import QAbstractTableModel, QItemSelection, QItemSelectionModel, QModelIndex, QRect, Qt, QTimer
from PySide6.QtGui import QAction, QContextMenuEvent, QKeySequence
from PySide6.QtWidgets import (QAbstractItemView, QHeaderView, QStackedLayout, QStyle, QStyledItemDelegate,
                               QTableView, QWidget)

from ...gui.widgets.columns import Layout, fitted_widths, stepped
from ...i18n import T, current_language
from ...utils import formula_safe
from ..look.theme import theme
from ..words import capital, one_line, short
from .base import px, text_width, tip_html
from .columns_panel import ColumnsPanel
from .floating import tips
from .boxes import Card, Empty
from .buttons import Button
from .popup import Menu
from .scroll import scroll_back

RIGHT = int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
LEFT = int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
DRAGGED_MS = 250        # a column keeps still this long: the person let it go
MOST_TOLD = 2000        # rows whose words are remembered: walking through fifty thousand must not keep them all
COPY_S = 0.05           # so long at a time a copy of many rows may take the window's thread


def runs(numbers):
    """[1, 2, 3, 7] -> (1, 3), (7, 7)"""
    out = []
    for n in numbers:
        if out and n == out[-1][1] + 1:
            out[-1][1] = n
        else:
            out.append([n, n])
    return out


class Rows(QAbstractTableModel):
    def __init__(self, table):
        super().__init__()
        self.table, self.rows = table, []
        self.titles = [capital(T(column.title), current_language()) for column in table.columns]
        self.told = {}              # row number -> what its cells say, for the rows seen since the last put
        self.sort_key, self.descending = table.sort, table.descending

    def rowCount(self, parent=None):
        return 0 if parent is not None and parent.isValid() else len(self.rows)

    def columnCount(self, parent=None):
        return 0 if parent is not None and parent.isValid() else len(self.table.columns)

    def said(self, at):
        """[(text, name of its colour)] of the row's cells, the same until the next ``put``."""
        if at not in self.told:
            if len(self.told) >= MOST_TOLD:
                self.told.clear()
            item = self.rows[at]
            row_ink = self.table.ink(item) if self.table.ink else ""
            self.told[at] = [(c.text(item), (c.ink(item) if c.ink else "") or row_ink) for c in self.table.columns]
        return self.told[at]

    def data(self, index, role=Qt.ItemDataRole.DisplayRole):
        if role == Qt.ItemDataRole.DisplayRole:
            return self.said(index.row())[index.column()][0]
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return RIGHT if self.table.columns[index.column()].number else LEFT
        return None

    def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
        if orientation != Qt.Orientation.Horizontal:
            return None
        column = self.table.columns[section]
        if role == Qt.ItemDataRole.DisplayRole:
            return self.titles[section]
        if role == Qt.ItemDataRole.AccessibleTextRole:
            return f"{self.titles[section]} {self.arrow(column)}".strip()
        if role == Qt.ItemDataRole.TextAlignmentRole:
            return RIGHT if column.number else LEFT
        if role == Qt.ItemDataRole.ToolTipRole and column.tip:
            return tip_html(T(column.tip), self.titles[section])
        return None

    def arrow(self, column):
        """Beside the title of the column the rows are ordered by, "" for the others."""
        if column.key != self.sort_key:
            return ""
        return "↓" if self.descending else "↑"

    def put(self, rows, first=0, last=-1):
        """New rows; ``first`` to ``last`` are on screen. A different number of rows adds or removes
        at the end, so nothing the view holds is thrown away.

        Rows out of sight are not announced: the view asks for them when they scroll in. What a row
        said is forgotten as soon as it leaves the screen, so an old answer is never compared with."""
        old, new = len(self.rows), len(rows)
        told, self.told = self.told, {}
        if new > old:
            self.beginInsertRows(QModelIndex(), old, new - 1)
            self.rows = rows
            self.endInsertRows()
        elif new < old:
            self.beginRemoveRows(QModelIndex(), new, old - 1)
            self.rows = rows
            self.endRemoveRows()
        else:
            self.rows = rows
        for at in range(max(first, 0), min(last, new - 1) + 1):
            now, before = self.said(at), told.get(at)
            if now != before:
                differ = [i for i, cell in enumerate(now) if before is None or cell != before[i]]
                for start, end in runs(differ):
                    self.dataChanged.emit(self.index(at, start), self.index(at, end))


class Cells(QStyledItemDelegate):
    """Draws a cell itself: its row's line, the choice, the text. Through the style sheet the same
    cell went by six questions to the model and three layers of style."""

    # a cut is looked for only when the text could be too long: measuring costs as much as drawing
    WIDEST = "W"

    CHOSEN = QStyle.StateFlag.State_Selected.value

    def __init__(self, view, model):
        super().__init__(view)
        self.model, self.edge = model, px("space_m") + 3
        self.widest = text_width(self.WIDEST)

    def paint(self, painter, option, index):
        at = index.column()
        text, ink = self.model.said(index.row())[at]
        box = option.rect
        if option.state.value & self.CHOSEN:
            painter.fillRect(box, theme.color("selection"))
        painter.fillRect(box.x(), box.bottom(), box.width(), 1, theme.color("line_soft"))
        painter.setPen(theme.color(ink or "text"))
        room = box.width() - 2 * self.edge
        if len(text) * self.widest > room or not text.isascii():
            text = option.fontMetrics.elidedText(text, Qt.TextElideMode.ElideRight, room)
        side = RIGHT if self.model.table.columns[at].number else LEFT
        painter.drawText(box.adjusted(self.edge, 0, -self.edge, 0), side, text)


class View(QTableView):
    """The table of Qt, with a row menu that the keyboard opens at the row it is on."""

    def __init__(self, open_menu):
        super().__init__()
        self.open_menu = open_menu

    def contextMenuEvent(self, event):
        at = event.pos()
        if event.reason() == QContextMenuEvent.Reason.Keyboard and self.currentIndex().isValid():
            at = self.visualRect(self.currentIndex()).center()
        self.open_menu(self.indexAt(at), self.mapToGlobal(at))


class Heads(QHeaderView):
    """The titles, and beside the one the rows are ordered by an arrow. It is drawn in the gap between two columns:
    as a part of the title it moved the title with every click, and every column had to keep room for it."""

    def __init__(self, view, model, edge):
        super().__init__(Qt.Orientation.Horizontal, view)
        self.told_by, self.edge = model, edge

    def paintSection(self, painter, rect, section):
        painter.save()
        super().paintSection(painter, rect, section)
        painter.restore()
        column = self.told_by.table.columns[section]
        arrow = self.told_by.arrow(column)
        if not arrow:
            return
        words, wide = (text_width(text, True, "font_caption") for text in (self.told_by.titles[section], arrow))
        words = min(words, rect.width() - 2 * self.edge)        # a narrow column shows less of its title
        gap = self.edge + words + px(3)
        at = rect.right() + 1 - gap - wide if column.number else rect.left() + gap
        painter.setFont(theme.font("font_caption", True))
        painter.setPen(theme.color("accent_text"))
        painter.drawText(QRect(at, rect.top(), wide, rect.height()), Qt.AlignmentFlag.AlignVCenter, arrow)


def table_card(table):
    """The card a table stands in: its lines go from edge to edge."""
    card = Card(padded=False)
    card.body.setContentsMargins(1, px("space_xs"), 1, 1)
    card.add(table, 1)
    return card


class DataTable(QWidget):
    """``on_sort()`` is called when a person chose another order: put the rows again.

    ``actions(item, column's key, its title, what the cell says)`` gives the lines of the row's menu below
    the ones that copy: ``(words, what it does)``, ``(words, None)`` for one that cannot be used now,
    ``None`` for a line between them. ``copy(text, name)`` puts a text on the clipboard.
    ``on_choose(key)`` hears of the first chosen row, for a table whose details stand somewhere else."""

    def __init__(self, table, copy, on_sort=None, icon="list", actions=None, on_choose=None):
        super().__init__()
        self.table, self.on_sort, self.row_actions, self.copy = table, on_sort, actions, copy
        self.model = Rows(table)
        self.keys = [column.key for column in table.columns]
        self.off = frozenset(column.key for column in table.columns if not column.shown)
        self.sort_key, self.descending = table.sort, table.descending
        self.order_put = None           # the order its rows had last time
        self.pinned = {}                # column -> the width a person gave it, in dots at 100%
        self.keep_layout = None         # told whenever a person rearranged the columns
        self.fitting = False
        self.by_itself = False          # the program moves the choice now, not a person
        self.copying, self.written = None, 0        # a copy under way: (lines, rows, columns), how many are done
        self.writes = QTimer(self, singleShot=True, interval=0)
        self.writes.timeout.connect(self._write)
        view = self.view = View(self._row_menu)
        view.setModel(self.model)
        view.setAccessibleName(T(table.title))
        self.cells = Cells(view, self.model)
        view.setItemDelegate(self.cells)
        view.setHorizontalHeader(Heads(view, self.model, self.cells.edge))
        self._set_up_view(view)
        self._set_up_head(view.horizontalHeader())
        copying = QAction(T("menu.copy_row"), view)
        copying.setShortcut(QKeySequence(QKeySequence.StandardKey.Copy))
        copying.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        copying.triggered.connect(lambda _checked=False: self.copy_rows())
        view.addAction(copying)
        if on_choose is not None:
            view.selectionModel().selectionChanged.connect(lambda *_: self._tell_chosen(on_choose))
        self.empty = Empty(icon, T(table.empty_title), T(table.empty_text))
        self.layers = QStackedLayout(self)
        self.layers.addWidget(self.empty)
        self.layers.addWidget(view)

    @staticmethod
    def _set_up_view(view):
        view.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        view.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        view.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        view.setHorizontalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        view.setShowGrid(False)
        view.setWordWrap(False)
        view.setCornerButtonEnabled(False)
        view.setTabKeyNavigation(False)         # Tab leaves the table, the arrows walk in it
        view.verticalHeader().hide()
        # fixed heights: with "to contents" Qt would ask every row for its size
        view.verticalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Fixed)
        view.verticalHeader().setDefaultSectionSize(px("row_height"))
        # A choice of its own, always empty. For the shared one the headings ask about every chosen row, one
        # column after another: two seconds a time with fifty thousand of them (measured 2026-12-29).
        view.horizontalHeader().setSelectionModel(QItemSelectionModel(view.model(), view))

    def _set_up_head(self, head):
        head.setFixedHeight(px("header_height"))
        tips.watch(head.viewport())
        head.setSectionsMovable(True)
        head.setHighlightSections(False)
        head.setSectionsClickable(self.table.sorts)
        head.setMinimumSectionSize(px("mini"))
        head.sectionClicked.connect(self._sort_by)
        head.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        head.customContextMenuRequested.connect(self._head_menu)
        head.sectionResized.connect(self._dragged)
        head.sectionMoved.connect(lambda *_: self._keep())
        self.let_go = QTimer(self)
        self.let_go.setSingleShot(True)
        self.let_go.setInterval(DRAGGED_MS)
        self.let_go.timeout.connect(self._dropped)
        for at, key in enumerate(self.keys):
            self.view.setColumnHidden(at, key in self.off)

    # -- the columns ------------------------------------------------------------------------------ #
    def _head(self):
        return self.view.horizontalHeader()

    def _hidden(self):
        return frozenset(key for at, key in enumerate(self.keys) if self.view.isColumnHidden(at))

    def layout_now(self):
        """How the columns stand: ``gui/widgets/columns.Layout``, the shape every version keeps on disk."""
        head = self._head()
        order = tuple(self.keys[head.logicalIndex(at)] for at in range(len(self.keys)))
        return Layout(order, self._hidden(), dict(self.pinned))

    def arrange(self, layout, keep=None):
        """As ``layout`` says. ``keep(layout)`` is told about every change a person makes from now on."""
        self.fitting = True
        head = self._head()
        for place, key in enumerate(layout.order):
            head.moveSection(head.visualIndex(self.keys.index(key)), place)
        for at, key in enumerate(self.keys):
            self.view.setColumnHidden(at, key in layout.hidden)
        self.pinned = dict(layout.widths)
        self.fitting = False
        if keep is not None:
            self.keep_layout = keep
        self._fit()

    def _rearranged(self, layout):
        self.arrange(layout)
        self._keep()

    def _keep(self):
        if self.keep_layout is not None and not self.fitting:
            self.keep_layout(self.layout_now())

    def _dragged(self, section, _old, new):
        if not self.fitting and new:            # a column being hidden is "resized" to nothing
            self.pinned[self.keys[section]] = max(1, round(new * 1000 / theme.words(1000)))
            self.let_go.start()

    def _dropped(self):
        self._fit()
        self._keep()

    def _room(self, at):
        """What the registry says, or more when the title or a word it can say needs it."""
        column = self.table.columns[at]
        title = text_width(self.model.titles[at], True, "font_caption")
        longest = max((text_width(one() if callable(one) else T(one)) for one in column.says), default=0)
        return max(theme.words(column.width), max(title, longest + px(2)) + 2 * self.cells.edge)

    def _fit(self):
        """The room that is left goes to the columns whose width nobody set; never below what they need."""
        layout = self.layout_now()
        shown = [key for key in layout.order if key not in layout.hidden]
        natural = {key: self._room(self.keys.index(key)) for key in shown}
        now = {key: theme.words(self.pinned[key]) if key in self.pinned else natural[key] for key in shown}
        now.update(fitted_widths(shown, shown, natural, now, self.width() - px("space_m") - px(2),
                                 pinned=self.pinned, filler=(self.table.fills,)))
        self.fitting = True
        for key in shown:
            self.view.setColumnWidth(self.keys.index(key), now[key])
        self.fitting = False

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._fit()

    def columns_button(self):
        """Opens the panel that a right click on a heading leads to, for a person who does not know of that one."""
        button = Button(T("win.table.columns"), "columns", tip=T("win.table.columns_tip"),
                        on_click=lambda: ColumnsPanel(self).open_at(button))
        return button

    def title_of(self, key):
        return self.model.titles[self.keys.index(key)]

    def tip_of(self, key):
        tip = self.model.table.columns[self.keys.index(key)].tip
        return T(tip) if tip else ""

    def _head_menu(self, at):
        where = self._head().mapToGlobal(at)
        self.column_menu(self._head().logicalIndexAt(at), where).open_at(where)

    def column_menu(self, column, where):
        """What can be done with the column it was opened on, and the way to all of them."""
        menu, layout, lines = Menu(self), self.layout_now(), []
        if column >= 0:
            key = self.keys[column]
            last_one = len(self.keys) - len(layout.hidden) <= 1     # a table without columns shows nothing
            lines.append((T("menu.hide_column", column=self.title_of(key)),
                          None if last_one else lambda: self.show_column(key, False)))
            for words, step in (("menu.column_left", -1), ("menu.column_right", 1)):
                order = stepped(layout.order, layout.hidden, key, step)
                lines.append((T(words), None if order == layout.order else
                              lambda order=order: self._rearranged(layout._replace(order=order))))
            lines.append(None)
        lines += [(T("menu.choose_columns"), lambda: ColumnsPanel(self).open_at(where)), None,
                  (T("menu.reset_widths"), self.own_widths), (T("menu.reset_columns"), self.as_at_first)]
        menu.put(lines)
        return menu

    def show_column(self, key, on):
        layout = self.layout_now()
        self._rearranged(layout._replace(hidden=layout.hidden - {key} if on else layout.hidden | {key}))

    def own_widths(self):
        """Every column as wide as the program makes it."""
        self._rearranged(self.layout_now()._replace(widths={}))

    def as_at_first(self):
        """The columns that are shown before anybody chose, in their order and width."""
        self._rearranged(Layout(tuple(self.keys), self.off))

    def _tell_chosen(self, on_choose):
        if self.by_itself:
            return
        chosen = self.chosen_rows()
        if chosen and chosen[0] < len(self.model.rows):
            on_choose(self.table.row_key(self.model.rows[chosen[0]]))

    def choose(self, key):
        """The row whose details are shown, unless a person chose it already."""
        if key not in self.chosen_keys():
            self._choose({key})

    # -- a table thrown away and built again looks the same ---------------------------------------- #
    def keep(self):
        return {"chosen": self.chosen_keys(), "row": self.view.verticalScrollBar().value() / px("row_height")}

    def bring(self, kept):
        """After ``put``: the choice and the scroll need rows to stand on."""
        self._choose(kept["chosen"])
        scroll_back(self.view.verticalScrollBar(), lambda: kept["row"] * px("row_height"))

    # -- rows -------------------------------------------------------------------------------------- #
    def put(self, rows, empty=None, steady=False):
        """``empty``: (title, text) said instead of no rows, when the reason is not the usual one. ``steady``:
        the same question was answered again, so the row at the top stays there when others come above it. Not
        while the table stands at its beginning: there the first rows are what a person looks at."""
        if not rows:
            self.empty.put(*(empty or (T(self.table.empty_title), T(self.table.empty_text))))
        bar, order = self.view.verticalScrollBar(), (self.sort_key, self.descending)
        chosen, first = self.chosen_keys(), max(0, self.view.rowAt(0))
        held = (self.table.row_key(self.model.rows[first]), bar.value() - first * px("row_height")) if (
            steady and bar.value() and order == self.order_put and first < len(self.model.rows)) else None
        self.order_put = order
        with self._choosing():
            self.model.put(rows, first, first + self.view.viewport().height() // px("row_height") + 1)
        self.layers.setCurrentIndex(1 if rows else 0)
        if self.table.most:
            self._be_as_high_as(len(rows))
        if chosen:
            self._choose(chosen)
        if held:
            self._hold(*held)

    def _be_as_high_as(self, rows):
        """No strip with nothing in it: it would take the room of what stands below. Never too low for the words
        of an empty one."""
        high = px("header_height") + min(rows, self.table.most) * px("row_height") + px("scroll_bar")
        self.setFixedHeight(max(high if rows else 0, self.layers.minimumSize().height()))

    def _hold(self, key, rest):
        at = next(self._where({key}), None)
        if at is not None:                  # else it is gone, and what came after it stands there
            self.view.updateGeometries()    # the length of the list may be another one now
            self.view.verticalScrollBar().setValue(at * px("row_height") + rest)

    def chosen_rows(self):
        """Their numbers, from the top. Taken from the stretches of the choice: an answer of Qt row by row
        is a thousand times longer when all of them are chosen."""
        found = self.view.selectionModel().selection()
        return sorted({at for part in found for at in range(part.top(), part.bottom() + 1)})

    def chosen_keys(self):
        return {self.table.row_key(self.model.rows[at]) for at in self.chosen_rows()}

    def _where(self, keys):
        """The numbers of these rows, from the top. Not looked for behind the last of them, because a person
        can make the list endless. Two rows with one key are alike, so they stand beside each other."""
        left = set(keys)
        for at, item in enumerate(self.model.rows if keys else ()):
            key = self.table.row_key(item)
            if key in keys:
                left.discard(key)
                yield at
            elif not left:
                return

    @contextlib.contextmanager
    def _choosing(self):
        """The choice follows its row to another place, and nobody hears of that: told as a choice, the row from
        before would take the place of the one the program has just asked for."""
        before, self.by_itself = self.by_itself, True
        try:
            yield
        finally:
            self.by_itself = before

    def _choose(self, keys):
        picked, last = QItemSelection(), self.model.columnCount() - 1
        for top, bottom in runs(self._where(keys)):
            picked.select(self.model.index(top, 0), self.model.index(bottom, last))
        with self._choosing():
            self.view.selectionModel().select(picked, QItemSelectionModel.SelectionFlag.ClearAndSelect)

    def set_sort(self, key, descending):
        """An unknown column (a file from another version) leaves the order as it comes."""
        if key in self.keys:
            self.sort_key, self.descending = key, bool(descending)
            self.model.sort_key, self.model.descending = self.sort_key, self.descending
            self.model.headerDataChanged.emit(Qt.Orientation.Horizontal, 0, len(self.keys) - 1)

    def _sort_by(self, section):
        key = self.keys[section]
        column = self.table.columns[section]
        self.set_sort(key, not self.descending if key == self.sort_key else column.number or column.falls)
        if self.on_sort is not None:
            self.on_sort()

    # -- the row's menu ----------------------------------------------------------------------------- #
    def _row_menu(self, index, where):
        if index.isValid():
            self.row_menu(index).open_at(where)

    def row_menu(self, index):
        menu = Menu(self)
        text = self.model.said(index.row())[index.column()][0]
        several = len(self.chosen_rows()) > 1
        copy = menu.addAction(T("menu.copy_this", value=short(text)) if text else T("menu.copy_value"))
        copy.setEnabled(bool(text))
        copy.triggered.connect(lambda: self.copy(text, self.model.titles[index.column()]))
        menu.addAction(T("menu.copy_rows" if several else "menu.copy_row")).triggered.connect(lambda: self.copy_rows())
        menu.addAction(T("menu.copy_with_headers")).triggered.connect(lambda: self.copy_rows(header=True))
        at = index.column()
        lines = ()
        if self.row_actions is not None:
            lines = self.row_actions(self.model.rows[index.row()], self.keys[at], self.model.titles[at], text)
        if lines:
            menu.addSeparator()
        menu.put(lines)
        return menu

    def copy_rows(self, header=False):
        """The chosen rows as a spreadsheet reads them, the columns as they stand on the screen. Thousands of
        rows are written a part at a time, and the window goes on meanwhile."""
        layout, model = self.layout_now(), self.model
        columns = [self.keys.index(key) for key in layout.order if key not in layout.hidden]
        # of rows not on the screen a copy: the engine goes on counting in them while the rest is written
        told = [(at, model.told.get(at)) for at in self.chosen_rows()]
        chosen = [(None if said else still(model.rows[at]), said) for at, said in told]
        if chosen:
            titles = [[model.titles[c] for c in columns]] if header else []
            self.copying = ["\t".join(map(one_line, line)) for line in titles], chosen, columns
            self.written = 0
            self.writes.stop()
            self._write()

    def _write(self):
        """The next part of the copy, then the clipboard gets all of it at once."""
        (lines, chosen, columns), until = self.copying, time.perf_counter() + COPY_S
        while self.written < len(chosen) and time.perf_counter() < until:
            item, told = chosen[self.written]
            said = [told[c][0] if told else self.table.columns[c].text(item) for c in columns]
            lines.append("\t".join(formula_safe(one_line(cell)) for cell in said))
            self.written += 1
        if self.written < len(chosen):
            self.writes.start()
            return
        self.copying = None
        self.copy("\n".join(lines), T(self.table.title))
