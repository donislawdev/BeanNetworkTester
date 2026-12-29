"""How a person arranged a long list of things: which are favourites, which groups are folded away."""


class Shelf:
    def __init__(self, ui, keep, favourites, folded):
        """``favourites`` and ``folded``: the entries of the settings file that hold their names. ``keep()``
        writes that file, and says so when it cannot."""
        self.ui, self.keep, self.keys = ui, keep, (favourites, folded)

    def is_favourite(self, name):
        return name in self.ui.get(self.keys[0])

    def star(self, name, on):
        self._remember(self.keys[0], name, on)

    def is_folded(self, group):
        return group in self.ui.get(self.keys[1])

    def fold(self, group, on):
        self._remember(self.keys[1], group, on)

    def _remember(self, key, name, on):
        before = self.ui.get(key)
        kept = [one for one in before if one != name]
        if on or len(kept) != len(before):
            self.ui.set(key, [*kept, name] if on else kept)
            self.keep()
