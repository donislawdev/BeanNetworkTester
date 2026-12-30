"""Every tool of the program: found by a word, or by what it works on. A favourite stands first."""
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ...i18n import T
from ...tool_registry import GROUPS, tools_in
from ..core.pages import tool_page
from ..widgets.base import Icon, label, px
from ..widgets.boxes import Empty, Grid, Group
from ..widgets.inputs import SearchInput
from ..widgets.scroll import beside
from ..widgets.tiles import Tile

FAVOURITES = "favourites"
ICONS = {"network": "nodes", "home": "home", "computer": "monitor", "program": "window"}


class ToolTile(Tile):
    """A tool: its name, and in two lines what a person gets there."""
    width_wanted, lines = "tool_width", 2


class ToolsPage(QWidget):
    def __init__(self, window):
        super().__init__()
        self.program, self.tools = window.program, window.program.tools
        self.search = SearchInput(T("win.find.tools"), "aside_width")
        self.search.put(self.tools.query)
        self.search.asked.connect(self._look_for)
        self.search.returnPressed.connect(self._open_first)
        self.head_actions = (self.search,)
        self.box = QVBoxLayout(self)
        self.box.setContentsMargins(px("space_xl"), 0, beside(), px("space_xl"))
        self.box.setSpacing(px("space_l"))
        self.box.addStretch(1)
        self.parts, self.tiles, self.first, self.liked = [], {}, None, ()
        self.tools.changed.connect(self._mark)
        self.fill()

    def showEvent(self, event):
        """A tool can have become a favourite on its own page since."""
        super().showEvent(event)
        if self.liked != self.tools.favourites():
            self.fill()

    def fill(self):
        """Every part anew: another search, or another favourite."""
        held = next((name for name, tile in self.tiles.items() if tile.hasFocus() or tile.star.hasFocus()), None)
        for part in self.parts:
            self.box.removeWidget(part)
            part.hide()
            part.deleteLater()
        self.parts, self.tiles, self.first, self.liked = [], {}, None, self.tools.favourites()
        (self._put_found if self.tools.query.strip() else self._put_all)()
        self._mark()
        if held in self.tiles:
            self.tiles[held].setFocus()

    def _put_all(self):
        liked = self.liked
        parts = [(FAVOURITES, Icon("star_on", "accent_text"), T("win.net.favourites"), liked)]
        parts += [(group.id, Icon(ICONS[group.id]), T(group.title),
                   [tool for tool in tools_in(group.id) if tool not in liked]) for group in GROUPS]
        most = max(len(tools) for *_heading, tools in parts)     # no column that stays empty in every group
        for part in parts:
            self._group(*part, most)

    def _group(self, group_id, mark, title, tools, most):
        if tools:
            shelf = self.tools.shelf
            self._add(Group(mark, title, self._tiles(tools), shelf.is_folded(group_id),
                            lambda folded: shelf.fold(group_id, folded), width="tool_width", most=most))

    def _put_found(self):
        found = self.tools.found(self.tools.query)
        if not found:
            self._add(Empty("search", T("win.tool.none"), T("win.empty.no_match")))
            return
        self.first = found[0].id
        self._add(label(T("win.tool.found", n=len(found)), ink="muted"))
        self._add(Grid(self._tiles(found), "tool_width", gap="space_s", balance=False))

    def _add(self, part):
        self.box.insertWidget(len(self.parts), part)
        part.show()
        self.parts.append(part)

    def _tiles(self, tools):
        made = {tool.id: self._tile(tool) for tool in tools}
        self.tiles.update(made)
        return made.values()

    def _tile(self, tool):
        liked = self.tools.shelf.is_favourite(tool.id)
        tile = ToolTile(T(tool.title), T(tool.about), tool.icon, checkable=False,
                        star=(liked, lambda: self._star(tool.id, tile.star)))
        tile.clicked.connect(lambda _on=False: self.program.go(tool_page(tool.id)))
        return tile

    def _star(self, name, star):
        """Marked where it stands. It comes to the front the next time the page is opened, not under the pointer."""
        self.tools.shelf.star(name, not self.tools.shelf.is_favourite(name))
        star.put(self.tools.shelf.is_favourite(name))

    def _mark(self):
        working = self.tools.working
        for name, tile in self.tiles.items():
            tile.set_mark(T("win.tile.running") if name in working else "")

    # -- the search ---------------------------------------------------------------------------------- #
    def _look_for(self, text):
        if text != self.tools.query:
            self.tools.query = text
            self.fill()

    def _open_first(self):
        """Enter: the tool that fits best, for a person who knows its name."""
        self.search.settle()
        if self.first:
            self.program.go(tool_page(self.first))

    def to_search(self):
        self.search.setFocus()
        self.search.selectAll()

    def keep(self):
        """The words of the search live in the program: the page is built with them again."""
        self.search.settle()
