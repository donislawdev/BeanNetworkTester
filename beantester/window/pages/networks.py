"""The networks to choose from: a few on the page, and all of them in a window of their own.

Nothing moves under a person's hand: a star marks a favourite where it stands, and the favourites come to the
front the next time a list is opened.
"""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ...fields import FIELD_DEFS
from ...i18n import T
from ...presets import PRESETS
from ...settings import non_profile_active
from ..core import questions
from ..core.networks import shown_name
from ..core.summary import network_line
from ..look.theme import theme
from ..widgets.ask import AskFirst, AskName
from ..widgets.base import Icon, label, px, row
from ..widgets.boxes import Card, Grid
from ..widgets.buttons import Button
from ..widgets.inputs import SearchInput
from ..widgets.popup import Menu, Modal
from ..widgets.scroll import Scroll
from ..widgets.tiles import Meter, Tile


class OwnNetworks:
    """What a person does with the networks of their own: the three dots of a tile and "Save"."""

    def __init__(self, program, owner, after=None):
        """``after()``: one was renamed, replaced or deleted."""
        self.program, self.owner, self.after = program, owner, after or (lambda: None)
        self.form, self.networks = program.form, program.networks

    def tile(self, name):
        own = self.networks.own(name)
        out = Tile(shown_name(name), network_line(self.program, name),
                   "bookmark" if own else questions.NETWORK_ICONS.get(name, "wifi"),
                   menu=(lambda: self._menu(name)) if own else None,
                   star=(self.networks.is_favourite(name), lambda: self._star(name, out.star)))
        out.clicked.connect(lambda _on=False: self.program.choose_network(name))
        return out

    def _star(self, name, star):
        self.networks.star(name, not self.networks.is_favourite(name))
        star.put(self.networks.is_favourite(name))

    def _menu(self, name):
        menu = Menu(self.owner)

        def add(icon, words, call):
            drawn = theme.icon(icon, "text_soft", self.owner.devicePixelRatioF(), px("icon_small") + 2)
            return menu.addAction(drawn, T(words), call)
        add("pen", "win.net.rename", lambda: self.rename(name))
        now = add("save", "win.net.replace", lambda: self._replace(name))
        now.setEnabled(self.form.profile != name and not self.form.faults)
        menu.addSeparator()
        add("trash", "win.net.delete", lambda: self.delete(name))
        return menu

    def _keep(self, name):
        self.networks.save(name, self.form.values)
        self.program.choose_network(name)

    def _replace(self, name):
        if AskFirst(self.owner.window(), T("win.net.replace_title"), T("win.net.replace_about", name=name),
                    T("win.ask.replace"), "save").answer():
            self._keep(name)
            self.after()

    def save(self):
        labels = set(non_profile_active(self.form.values))      # the registry's own, not the names of this window
        left_out = questions.names_of({field.key for field in FIELD_DEFS if field.label in labels})
        about = T("win.net.save_about", yours=T("win.net.yours"))
        name = AskName(self.owner.window(), T("win.net.save_title"), about, "", self._check,
                       left_out and T("win.net.left_out", names=questions.few(left_out, 4))).answer()
        if name:
            self._keep(name)

    def rename(self, old):
        new = AskName(self.owner.window(), T("win.net.rename_title"), T("win.net.rename_about"), old,
                      lambda text: self._check(text, old)).answer()
        if new and new != old:
            was = self.form.profile == old
            self.networks.rename(old, new)
            if was:
                self.program.choose_network(new)
            self.after()

    def _check(self, text, old=None):
        fault, there = self.networks.fault(text), self.networks.own(text.strip()) and text.strip() != old
        new = "win.ask.save" if old is None else "win.ask.rename"
        said = "win.ask.replace" if there else new
        return fault, T("win.net.taken") if there else "", T(said)

    def delete(self, name):
        if AskFirst(self.owner.window(), T("win.net.delete_title"), T("win.net.delete_about", name=name),
                    T("buttons.delete")).answer():
            self.networks.delete(name)
            self.form.recheck_network()
            self.after()


class TilesCard(Card):
    """Tiles of networks. ``fill`` draws them anew: the page calls it after one was saved, renamed or deleted, and
    when a card with other favourites is looked at again. Not a listener: a card is built again on its own, for
    another unit, and would leave one behind."""

    def __init__(self, program, title="", about="", trailing=None, after=None):
        super().__init__(title, about, trailing)
        self.program, self.form, self.own = program, program.form, OwnNetworks(program, self, after)
        self.blocks, self.tiles, self.liked = [], {}, []
        self.rows = self.add(QVBoxLayout())
        self.body.addStretch(1)         # room that is left stays below them
        self.fill()

    def fill(self):
        held = next(((name, part) for name, tile in self.tiles.items() for part, widget in tile.parts().items()
                     if widget is not None and widget.hasFocus()), None)
        for block in self.blocks:
            self.rows.removeWidget(block)
            block.hide()
            block.deleteLater()
        self.blocks, self.tiles, self.liked = [], {}, self.program.networks.favourites()
        self.put()
        self.refresh(None)
        if held and held[0] in self.tiles:      # the keyboard stays with the network it was at
            tile = self.tiles[held[0]]
            (tile.parts()[held[1]] or tile).setFocus(Qt.FocusReason.OtherFocusReason)

    def look_again(self):
        """It comes back to the screen: another favourite may have been marked in the meantime."""
        if self.liked != self.program.networks.favourites():
            self.fill()

    def showEvent(self, event):
        super().showEvent(event)
        if not event.spontaneous():         # the window coming back from the task bar is no new look at the list
            self.look_again()

    def _tiles(self, names):
        tiles = {name: self.own.tile(name) for name in names}
        self.tiles.update(tiles)
        return list(tiles.values())

    def _add(self, block):
        self.rows.addWidget(block)
        block.show()
        self.blocks.append(block)

    def refresh(self, _keys):
        """The chosen one, and the one that works now: while a change waits they are two."""
        playing = "" if self.program.scenario.playing else self.form.playing()
        for name, tile in self.tiles.items():
            tile.setChecked(name == self.form.profile)
            tile.set_mark(T("win.tile.running") if name == playing else "")


class NetworksCard(TilesCard):
    """The few a person needs most, and the way to all of them. The values of the link stand right below, so
    this card stays short however many networks there are."""

    def __init__(self, program):
        self.every = Button(" ", "list", tip=T("win.net.all_tip"), on_click=self._open)
        super().__init__(program, T("win.net.which"), T("win.net.which_about"), self.every)

    def put(self):
        networks = self.program.networks
        self.every.dress(text=T("win.net.all", n=len(networks.names()) + len(PRESETS)))
        self._add(Grid(self._tiles(networks.quick(self.form.profile)), "tile_width", gap="space_s"))

    def _open(self):
        AllNetworks(self.window(), self.program).exec()
        self.look_again()

    def refresh(self, _keys):
        chosen = self.form.profile
        if chosen not in self.tiles and self.program.networks.get(chosen):
            self.fill()                 # it was chosen among all of them, or by a file
            return
        super().refresh(_keys)


class FoundCard(TilesCard):
    """The networks a search found, a person's own among them."""

    def __init__(self, program, find):
        """``find()``: their names now. With none left the page is laid out anew, without this card."""
        self.found = find
        super().__init__(program, T("win.net.found"))

    def put(self):
        self._add(Grid(self._tiles(self.found()), "tile_width", gap="space_s", balance=False))


class EveryNetwork(TilesCard):
    """All of them under headings, or what a search left. ``done()``: one was chosen."""

    def __init__(self, program, done):
        self.done, self.words = done, []
        super().__init__(program, after=self.fill)
        self.setProperty("kind", "")            # the window it stands in is the card
        self.body.setContentsMargins(0, 0, px("space_s"), 0)

    def look_for(self, text):
        self.words = text.casefold().split()
        self.fill()

    def _tiles(self, names):
        tiles = super()._tiles(names)
        for tile in tiles:
            tile.clicked.connect(lambda _on=False: self.done())
        return tiles

    def put(self):
        networks, liked = self.program.networks, self.liked
        if self.words:
            found = networks.found(self.words)
            self._add(Grid(self._tiles(found), "tile_width", gap="space_s", balance=False) if found
                      else label(T("win.net.none_found"), ink="muted"))
            return
        self._group(Icon("star_on", "accent_text"), T("win.net.favourites"), liked)
        self._group(Icon("bookmark", "accent_text"), T("win.net.yours"),
                    [name for name in networks.names() if name not in liked])
        for words, level, names in questions.network_parts():
            self._group(Meter(level), T(words), [name for name in names if name not in liked])

    def _group(self, mark, title, names):
        if names:
            head = QWidget()
            head.setLayout(row(mark, label(title, role="strong"), stretch_last=True))
            head.layout().setContentsMargins(0, px("space_m") if self.blocks else 0, 0, 0)
            self._add(head)
            self._add(Grid(self._tiles(names), "tile_width", gap="space_s", balance=False))


class AllNetworks(Modal):
    """Every network there is. A press on one chooses it and closes the window."""

    def __init__(self, parent, program):
        super().__init__(parent, T("win.net.which"))
        self.resize(px("networks_width"), min(px("networks_height"), parent.height()))
        self.search = SearchInput(T("win.net.find"), "aside_width")
        self.list = EveryNetwork(program, self.accept)
        self.search.asked.connect(self.list.look_for)
        self.search.returnPressed.connect(self._first)
        self.box.addWidget(self.search)
        self.box.addWidget(Scroll(self.list, steady=True), 1)
        self.search.setFocus()

    def _first(self):
        """Enter: the first one a search found."""
        self.search.settle()
        if self.list.words and self.list.tiles:
            next(iter(self.list.tiles.values())).click()
