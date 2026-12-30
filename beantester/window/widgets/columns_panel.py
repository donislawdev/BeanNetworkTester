"""Which columns of a table are shown: a panel that stays open while a person ticks one after another."""
from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtWidgets import QGridLayout, QVBoxLayout, QWidget

from ...i18n import T
from .base import label, px, row
from .buttons import Button, CheckBox
from .floating import Floating, room_at
from .scroll import Scroll

IN_ONE = 8              # up to so many names stand in one column of the panel, more of them in two


class ColumnsPanel(Floating):
    def __init__(self, table):
        """``table``: a ``DataTable``. It is asked for how its columns stand and told what a person ticks."""
        super().__init__(table, Qt.WindowType.Popup)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setAccessibleName(T("win.table.columns"))
        self.fill, self.line, self.table = "card_alt", "line", table
        far, gap = self.shadow(), px("space_l")
        box = QVBoxLayout(self)
        box.setContentsMargins(far + gap, far + px("space_m"), far + gap, far + px("space_m"))
        box.setSpacing(px("space_s"))
        box.addWidget(label(T("win.table.columns"), role="heading"))
        self.list, self.boxes = QWidget(), {}
        grid = QGridLayout(self.list)
        grid.setContentsMargins(0, 0, 0, 0)
        grid.setHorizontalSpacing(px("space_xl"))
        grid.setVerticalSpacing(0)
        keys = table.layout_now().order
        high = len(keys) if len(keys) <= IN_ONE else (len(keys) + 1) // 2
        for at, key in enumerate(keys):
            tick = self.boxes[key] = CheckBox(table.title_of(key), table.tip_of(key))
            tick.clicked.connect(lambda on, key=key: self._turn(key, on))
            grid.addWidget(tick, at % high, at // high)
        self.scroll = Scroll(self.list)
        box.addWidget(self.scroll)
        box.addSpacing(px("space_xs"))
        box.addLayout(row(Button(T("menu.reset_columns"), look="inline", on_click=lambda: self._do(table.as_at_first)),
                          Button(T("menu.reset_widths"), look="inline", on_click=lambda: self._do(table.own_widths)),
                          gap="space_l", stretch_last=True))
        self.refresh()

    def refresh(self):
        hidden = self.table.layout_now().hidden
        for key, tick in self.boxes.items():
            tick.setChecked(key not in hidden)
            # a table without columns shows nothing
            tick.setEnabled(key in hidden or len(self.boxes) - len(hidden) > 1)

    def _turn(self, key, on):
        self._do(lambda: self.table.show_column(key, on))

    def _do(self, change):
        change()
        self.refresh()

    def fit(self, most):
        """Not higher than ``most``: on a low screen the names scroll, and the buttons under them stay in sight."""
        for tick in self.boxes.values():
            tick.ensurePolished()               # before that it does not know its letters
        whole = self.list.sizeHint()
        self.scroll.setFixedSize(whole)
        over = self.sizeHint().height() - most
        if over > 0:
            self.scroll.setFixedSize(whole.width() + px("scroll_bar"), max(px("control_height"), whole.height() - over))

    def open_at(self, where):
        """``where``: the button it belongs to, or a point of the screen."""
        spot = where if isinstance(where, QPoint) else where.mapToGlobal(QPoint())
        self.fit((room_at(spot) or self.parentWidget().screen().availableGeometry()).height())
        self.appear(QRect(spot, where.size()) if not isinstance(where, QPoint) else QRect(spot, spot))
        next(iter(self.boxes.values())).setFocus(Qt.FocusReason.PopupFocusReason)
