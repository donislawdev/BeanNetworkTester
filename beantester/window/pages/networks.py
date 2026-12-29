"""The networks to choose from: a person's own first, then the ready ones, best to worst."""
from PySide6.QtWidgets import QVBoxLayout, QWidget

from ...fields import FIELD_DEFS
from ...i18n import T
from ...settings import non_profile_active
from ..core import questions
from ..core.networks import shown_name
from ..core.summary import network_line
from ..look.theme import theme
from ..widgets.ask import AskFirst, AskName
from ..widgets.base import Icon, label, px, row
from ..widgets.boxes import Card, Grid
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
        own = self.networks.own(name)
        out = Tile(shown_name(name), network_line(self.program, name),
                   "bookmark" if own else questions.NETWORK_ICONS.get(name, "wifi"),
                   menu=(lambda: self._menu(name)) if own else None)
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


class NetworksCard(Card):
    """Every network, in the order of the program's own list."""

    def __init__(self, program):
        super().__init__(T("win.net.which"), T("win.net.which_about"))
        self.program, self.form, self.own = program, program.form, OwnNetworks(program, self)
        self.all = False                    # every own network on screen, not only the first few
        self.mine = QVBoxLayout()
        self.mine.setSpacing(px("space_s"))
        self.add(self.mine)
        self.mine_box, self.ready, self.tiles, self.shown = None, {}, {}, []
        for words, level, names in questions.network_parts():
            tiles = [self.own.tile(name) for name in names]
            self._part(self.body, Meter(level), T(words), tiles)
            self.ready.update(zip(names, tiles, strict=True))
        self.put_mine()

    @staticmethod
    def _part(box, mark, title, tiles, *more):
        head = row(mark, label(title, role="strong"), *more, stretch_last=True)
        head.setContentsMargins(0, px("space_xs"), 0, 0)
        box.addLayout(head)
        box.addWidget(Grid(tiles, "tile_width", gap="space_s", balance=False))

    def put_mine(self):
        """The person's own, drawn anew. The page calls it after one was saved, renamed or deleted: a card is
        built again on its own, for another unit, and would leave a listener behind."""
        if self.mine_box is not None:
            self.mine.removeWidget(self.mine_box)
            self.mine_box.hide()
            self.mine_box.deleteLater()
            self.mine_box = None
        names = self.program.networks.names()
        self.shown = names if self.all else names[:MOST_OWN]
        if self.form.profile in names and self.form.profile not in self.shown:
            self.shown[-1] = self.form.profile          # the chosen one is never among the hidden
        tiles = [self.own.tile(name) for name in self.shown]
        if tiles:
            self.mine_box = QWidget()
            box = QVBoxLayout(self.mine_box)
            box.setContentsMargins(0, 0, 0, 0)
            box.setSpacing(px("space_s"))
            words = T("win.net.fewer") if self.all else T("win.net.show_all", n=len(names))
            more = [Button(words, look="inline", on_click=self._flip)] if len(names) > MOST_OWN else []
            self._part(box, Icon("bookmark", "accent_text"), T("win.net.yours"), tiles, *more)
            self.mine.addWidget(self.mine_box)
        self.tiles = {**self.ready, **dict(zip(self.shown, tiles, strict=True))}
        self.refresh(None)

    def _flip(self):
        self.all = not self.all
        self.put_mine()

    def refresh(self, _keys):
        if self.program.networks.own(self.form.profile) and self.form.profile not in self.tiles:
            self.put_mine()
        else:
            mark(self.tiles, self.form.profile)


class FoundCard(Card):
    """The networks a search found, a person's own among them."""

    def __init__(self, program, names):
        super().__init__(T("win.net.found"))
        self.form, self.own = program.form, OwnNetworks(program, self)
        self.tiles = {name: self.own.tile(name) for name in names}
        self.add(Grid(self.tiles.values(), "tile_width", gap="space_s", balance=False))
        self.refresh(None)

    def refresh(self, _keys):
        mark(self.tiles, self.form.profile)


def mark(tiles, chosen):
    for name, tile in tiles.items():
        tile.setChecked(name == chosen)
