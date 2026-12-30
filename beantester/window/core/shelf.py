"""How a person arranged the window: which things are favourites, which parts are open or folded away."""


class Kept:
    """A list of names in the window's own settings file."""

    def __init__(self, ui, keep, key):
        """``keep()`` writes that file, and says so when it cannot."""
        self.ui, self.keep, self.key = ui, keep, key

    def has(self, name):
        return name in self.ui.get(self.key)

    def put(self, name, on):
        before = self.ui.get(self.key)
        kept = [one for one in before if one != name]
        if on or len(kept) != len(before):
            self.ui.set(self.key, [*kept, name] if on else kept)
            self.keep()


class Shelf:
    """A long list of things in groups."""

    def __init__(self, ui, keep, favourites, folded):
        """``favourites`` and ``folded``: the entries of the settings file that hold their names."""
        self._liked, self._folded = Kept(ui, keep, favourites), Kept(ui, keep, folded)

    def is_favourite(self, name):
        return self._liked.has(name)

    def star(self, name, on):
        self._liked.put(name, on)

    def is_folded(self, group):
        return self._folded.has(group)

    def fold(self, group, on):
        self._folded.put(group, on)
