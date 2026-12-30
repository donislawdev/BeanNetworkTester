"""Persistence of UI state (window geometry, active page, collapsed sections...).

Deliberately separate from ``ProfileStore``: a profile describes the *network*,
this describes the *window*. Corruption or an unwritable directory must never
break startup, so every failure degrades to the defaults.
"""
import os

from ..jsonfile import read_json, write_json
from ..paths import UI_STATE_FILE

DEFAULTS = {
    "geometry": "",           # "WxH+X+Y", validated against the current screen
    "page": "control",
    "stats_page": "live",
    "tools_page": "",         # tool id; "" (or a tool that is gone) = the first tab
    "language": "",
    "collapsed": [],          # ids of collapsed Control-page sections
    "log_height": 0,          # PanedWindow sash position (px)
    "conn_sort": {"col": "kb", "reverse": True},
    "event_sort": {"col": "t", "reverse": False},
    "tables": {},             # table id -> its column layout (table_layouts.py)
    "profile": "",
    "recent_targets": [],     # programs of the last sessions, the newest first (window/core/last_programs.py)
    "favourite_networks": [], # names, own and ready ones (window/core/networks.py)
    "open_cards": [],         # rarely needed parts of the form a person keeps open (window/core/state.py)
    "favourite_tools": [],    # ids of tools (window/core/toolbox)
    "folded_tools": [],       # groups of tools a person folded away
    "folded_rail": False,     # the left panel shows only its icons
}


def _fits(value, default):
    """``value`` has ``default``'s type - and a dict has each of its keys, typed alike.

    Extra keys in the dict are kept, like extra keys in the file.
    """
    if not isinstance(value, type(default)):
        return False
    if isinstance(default, dict):
        return all(k in value and isinstance(value[k], type(v)) for k, v in default.items())
    return True


class UiStateStore:
    """Small JSON-backed key/value store for window state."""

    def __init__(self, path=UI_STATE_FILE):
        self.path = path
        self.problem = None
        self._unread = False         # a broken file is still in the way (write_json)
        self.data = dict(DEFAULTS)
        self.data.update(self._load())

    def _load(self):
        data, error = read_json(self.path, expect=dict)
        if error:
            # still there = it could not be moved aside: never save over it (P3-16)
            self.problem = error
            self._unread = os.path.isfile(self.path)
            return {}
        clean, dropped = self._clean(data or {})
        if dropped:
            self.problem = f"window-state keys ignored: {', '.join(sorted(dropped))}"
        return clean

    @staticmethod
    def _clean(data):
        """Drop values whose TYPE is not the one ``DEFAULTS`` promises.

        ``read_json`` guarantees the file is a dict and nothing beyond that. Inside
        it, a hand edit - and these files are meant to be hand-edited, they sit in
        a directory of the user's own - can leave any value any shape. Three of them used
        to stop the app from starting at all: a list under ``page`` (unhashable as
        a dict key), a list under ``conn_sort``, a string under ``event_sort``.
        The promise at the top of this module is the exact opposite, so it is now
        enforced instead of hoped for. Same shape as ``presets.profile_values``, which
        has always done this for the other user file.

        Only the TYPE is checked, deliberately. Measured: every wrong VALUE of the
        right type already degrades gracefully - an unknown page id, a nonsense
        geometry string, a negative sash position, a sort column that does not
        exist (re-measured 2026-09-29: the table fills, with no arrow) - so
        validating further would add rules that catch nothing.

        For a DICT the type goes one level in: every key the default has, with
        the type it has there (``_fits``). ``{"col": "kb"}`` is a dict, and it
        stopped the app from starting - the table reads ``sort["reverse"]`` while
        it is built (external review P3-28).

        Unknown keys are KEPT. ``get`` only reads keys it knows, so they cost
        nothing, and dropping them would silently discard state written by a newer
        version of the app.
        """
        clean, dropped = {}, []
        for key, value in data.items():
            default = DEFAULTS.get(key)
            if default is not None and not _fits(value, default):
                dropped.append(str(key))
                continue
            clean[key] = value
        return clean, dropped

    def get(self, key, default=None):
        value = self.data.get(key, DEFAULTS.get(key, default))
        return DEFAULTS.get(key, default) if value is None else value

    def set(self, key, value):
        self.data[key] = value

    def update(self, **kw):
        self.data.update(kw)

    def persist(self):
        """Write the state; return an error message or None."""
        error = write_json(self.path, self.data, unread=self._unread)
        if error:
            self.problem = error
        else:
            self._unread = False
        return error
