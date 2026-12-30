"""The networks a person saved: a name and the values of the link, in the program's profile file."""
from ...i18n import T
from ...presets import PRESETS, resolve_preset, settings_to_preset
from .notify import Notifier
from .shelf import Kept

LONGEST = 60            # letters in a name
FAVOURITES = "favourite_networks"
MOST_FOUND = 24         # networks a search puts on screen: more letters leave fewer
# The few that are on the page before a person marked favourites of their own: from the best to the worst,
# one of each kind. The rest is one press away.
QUICK = ("presets.perfect", "presets.good_wifi", "presets.lte", "presets.weak_wifi", "presets.cafe",
         "presets.metro", "presets.3g", "presets.terrible")


def shown_name(name):
    """What a person reads: a ready network is translated, an own one is called what they called it."""
    return T(name) if name in PRESETS else name


class Networks:
    def __init__(self, store, ui, say, keep):
        """``store`` = ``gui/profiles.ProfileStore``: the file may be damaged or edited by hand.
        ``ui`` = the window's own file: it remembers the favourites. ``keep()`` writes that one, and says so
        when it cannot."""
        self.store, self.liked, self.say = store, Kept(ui, keep, FAVOURITES), say
        self.changed = Notifier()       # ()

    def names(self):
        """Always in the order of the alphabet, so a network is where it was yesterday."""
        return sorted(self.store.names(), key=lambda name: (name.casefold(), name))

    def get(self, name):
        """The values of any network, ready or own. None = there is no such network."""
        return PRESETS.get(name) or self.store.get(name)

    def own(self, name):
        return name in self.store

    def fault(self, name):
        """Why this cannot be a name, or ""."""
        name = name.strip()
        if not name:
            return T("win.net.no_name")
        if len(name) > LONGEST:
            return T("win.net.long_name", n=LONGEST)
        return T("dialogs.profile_name_taken") if resolve_preset(name) else ""

    def save(self, name, settings):
        self.store.set(name.strip(), {key: float(value) for key, value in settings_to_preset(settings).items()})
        self._keep()

    def rename(self, old, new):
        new = new.strip()
        if new == old:
            return
        self.store.set(new, self.store.get(old))
        self.store.delete(old)
        if self.is_favourite(old):
            self.star(new, True)
            self.star(old, False)
        self._keep()

    def delete(self, name):
        self.store.delete(name)
        self.star(name, False)
        self._keep()

    # -- how a person arranged them ------------------------------------------------------------------- #
    def favourites(self):
        """In the order of the lists they come from, so a network is where it was yesterday."""
        return [name for name in (*self.names(), *PRESETS) if self.is_favourite(name)]

    def is_favourite(self, name):
        return self.liked.has(name)

    def star(self, name, on):
        """Nobody is told: a list that is put in another order at once would jump under the pointer."""
        self.liked.put(name, on)

    # -- which of them ----------------------------------------------------------------------------------- #
    def quick(self, chosen):
        """The few for the page: the one without faults, every favourite, a person's own, then the usual ones.
        ``chosen`` is always among them."""
        best, *usual = QUICK
        sure = list(dict.fromkeys([best, *self.favourites()]))
        others = [name for name in dict.fromkeys([*self.names(), *usual]) if name not in sure]
        shown = sure + others[:max(0, len(QUICK) - len(sure))]
        if chosen and chosen not in shown and self.get(chosen):
            shown = [*(shown[:-1] if shown[-1] not in sure else shown), chosen]
        return shown

    def found(self, words):
        """Those whose names have all these words in them."""
        return [name for name in (*self.names(), *PRESETS)
                if all(word in shown_name(name).casefold() for word in words)][:MOST_FOUND]

    def _keep(self):
        problem = self.store.persist()
        if problem:
            self.say(f"{T('log.profiles_not_saved')}: {problem}")
        self.changed.emit()
