"""The networks a person saved: a name and the values of the link, in the program's profile file."""
from ...i18n import T
from ...presets import PRESETS, resolve_preset, settings_to_preset
from .notify import Notifier

LONGEST = 60            # letters in a name


def shown_name(name):
    """What a person reads: a ready network is translated, an own one is called what they called it."""
    return T(name) if name in PRESETS else name


class Networks:
    def __init__(self, store, say):
        """``store`` = ``gui/profiles.ProfileStore``: the file may be damaged or edited by hand."""
        self.store, self.say = store, say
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
        self._keep()

    def delete(self, name):
        self.store.delete(name)
        self._keep()

    def _keep(self):
        problem = self.store.persist()
        if problem:
            self.say(f"{T('log.profiles_not_saved')}: {problem}")
        self.changed.emit()
