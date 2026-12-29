"""The networks to choose from: the favourites, a person's own, then the ready ones, best to worst."""
from PySide6.QtCore import Qt

from ...fields import FIELD_DEFS
from ...i18n import T
from ...settings import non_profile_active
from ..core import questions
from ..core.networks import shown_name
from ..core.summary import network_line
from ..look.theme import theme
from ..widgets.ask import AskFirst, AskName
from ..widgets.base import Icon, px
from ..widgets.boxes import Card, Grid, Group
from ..widgets.buttons import Button
from ..widgets.popup import Menu
from ..widgets.tiles import Meter, Tile

MOST_OWN = 8            # own networks on screen before "Show all"


class OwnNetworks:
    """What a person does with the networks of their own: the three dots of a tile and "Save"."""

    def __init__(self, program, owner):
        self.program, self.owner = program, owner
        self.form, self.networks = program.form, program.networks

    def tile(self, name):
        own, liked = self.networks.own(name), self.networks.is_favourite(name)
        out = Tile(shown_name(name), network_line(self.program, name),
                   "bookmark" if own else questions.NETWORK_ICONS.get(name, "wifi"),
                   menu=(lambda: self._menu(name)) if own else None,
                   star=(liked, lambda: self.networks.star(name, not liked)))
        out.clicked.connect(lambda _on=False: self.program.choose_network(name))
        return out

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

    def save(self):
        labels = set(non_profile_active(self.form.values))      # the registry's own, not the names of this window
        left_out = questions.names_of({field.key for field in FIELD_DEFS if field.label in labels})
        name = AskName(self.owner.window(), T("win.net.save_title"), T("win.net.save_about"), "", self._check,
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


class TilesCard(Card):
    """Tiles of networks. ``fill`` draws them anew: the page calls it after one was saved, renamed, deleted or
    marked. Not a listener: a card is built again on its own, for another unit, and would leave one behind."""

    def __init__(self, program, title, about=""):
        super().__init__(title, about)
        self.program, self.form, self.own = program, program.form, OwnNetworks(program, self)
        self.blocks, self.tiles = [], {}
        self.inside = []                    # (a group, the names in it)
        self.fill()

    def fill(self):
        held = next(((name, part) for name, tile in self.tiles.items() for part, widget in tile.parts().items()
                     if widget is not None and widget.hasFocus()), None)
        for block in self.blocks:
            self.body.removeWidget(block)
            block.hide()
            block.deleteLater()
        self.blocks, self.tiles = [], {}
        self.put()
        self.refresh(None)
        if held and held[0] in self.tiles:      # the keyboard stays with the network it was at
            self._keyboard_to(*held)

    def _keyboard_to(self, name, part):
        """Or to the heading of the folded group the network went into."""
        at = next((group.head for group, names in self.inside if group.folded and name in names), None)
        if at is None:
            at = self.tiles[name].parts()[part] or self.tiles[name]
            at.show()
        at.setFocus(Qt.FocusReason.OtherFocusReason)

    def _tiles(self, names):
        tiles = {name: self.own.tile(name) for name in names}
        self.tiles.update(tiles)
        return tiles.values()

    def _add(self, block):
        self.body.addWidget(block)
        block.show()
        self.blocks.append(block)

    def refresh(self, _keys):
        """The chosen one, and the one that works now: while a change waits they are two."""
        playing = "" if self.program.scenario.playing else self.form.playing()
        for name, tile in self.tiles.items():
            tile.setChecked(name == self.form.profile)
            tile.set_mark(T("win.tile.running") if name == playing else "")


class NetworksCard(TilesCard):
    """Every network: the favourites, a person's own, then the program's list in its order."""

    def __init__(self, program):
        self.all = False                    # every own network on screen, not only the first few
        super().__init__(program, T("win.net.which"), T("win.net.which_about"))

    def put(self):
        self.inside = []
        networks, chosen = self.program.networks, self.form.profile
        liked = networks.favourites()
        mine = [name for name in networks.names() if name not in liked]
        shown = mine if self.all else mine[:MOST_OWN]
        if chosen in mine and chosen not in shown:
            shown[-1] = chosen              # the chosen one is never among the hidden
        words = T("win.net.fewer") if self.all else T("win.net.show_all", n=len(mine))
        more = [Button(words, look="inline", on_click=self._flip)] if len(mine) > MOST_OWN else []
        self._group("favourites", Icon("star_on", "accent_text"), T("win.net.favourites"), liked)
        self._group("yours", Icon("bookmark", "accent_text"), T("win.net.yours"), shown, more)
        for words, level, names in questions.network_parts():
            self._group(f"level_{level}", Meter(level), T(words), [name for name in names if name not in liked])

    def _group(self, group_id, mark, title, names, more=()):
        if names:
            networks = self.program.networks
            group = Group(mark, title, self._tiles(names), networks.shelf.is_folded(group_id),
                          lambda folded: networks.shelf.fold(group_id, folded), more)
            self.inside.append((group, names))
            self._add(group)

    def _flip(self):
        self.all = not self.all
        self.fill()

    def refresh(self, _keys):
        chosen = self.form.profile
        if self.program.networks.own(chosen) and chosen not in self.tiles:
            self.fill()
            return
        super().refresh(_keys)
        for group, names in self.inside:
            group.say_chosen(shown_name(chosen) if chosen in names else "")


class FoundCard(TilesCard):
    """The networks a search found, a person's own among them."""

    def __init__(self, program, find):
        """``find()``: their names now. With none left the page is laid out anew, without this card."""
        self.find = find
        super().__init__(program, T("win.net.found"))

    def put(self):
        self._add(Grid(self._tiles(self.find()), "tile_width", gap="space_s", balance=False))
