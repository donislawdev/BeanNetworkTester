"""Persistence of user-defined profiles (a JSON file in the user's data directory).

A profile stores the link-characteristic fields a preset stores (see
``presets.settings_to_preset``) - the field registry decides which those are.
The file is the user's - it can be edited, deleted or corrupted between two
runs, and none of that may break startup or destroy the rest of the profiles.

The format is FORWARD and BACKWARD compatible by construction: a file written
before the profile scope widened simply has fewer keys, and each missing one
falls back to that field's default (``presets.profile_values``); a file written after it is
read by an older build, which ignores the keys it does not know.
"""
import os

from ..jsonfile import read_json, write_json
from ..paths import PROFILE_FILE
from ..presets import profile_values


class ProfileStore:
    """Loads/saves the user's own presets. Failures never break the app."""

    def __init__(self, path=PROFILE_FILE):
        self.path = path
        self.problem = None          # last load/save error, for the log
        self._unread = False         # a broken file is still in the way (write_json)
        self.profiles = self._load()

    def _load(self):
        data, error = read_json(self.path, expect=dict)
        if error:
            # The broken file was moved aside - or, when even that failed, it is
            # still there, and the next save must not write over it (P3-16).
            self.problem = error
            self._unread = os.path.isfile(self.path)
            return {}
        if not data:
            return {}
        clean, dropped = {}, []
        for name, values in data.items():
            entry = profile_values(values)
            if entry is None:
                dropped.append(str(name))
            else:
                clean[str(name)] = entry
        if dropped:
            self.problem = f"invalid profiles skipped: {', '.join(sorted(dropped))}"
        return clean

    def persist(self):
        """Write profiles to disk; return an error message or None on success."""
        error = write_json(self.path, self.profiles, unread=self._unread)
        if error:
            self.problem = error
        else:
            self._unread = False
        return error

    # -- dict-like convenience ------------------------------------------------ #
    def names(self):
        return list(self.profiles)

    def get(self, name):
        return self.profiles.get(name)

    def set(self, name, values):
        self.profiles[name] = values

    def delete(self, name):
        self.profiles.pop(name, None)

    def __contains__(self, name):
        return name in self.profiles

    def __bool__(self):
        return bool(self.profiles)
