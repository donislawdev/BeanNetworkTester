"""Every shortcut of the window once: the window obeys this list and the Settings page shows it.

What a person can change is the program's own registry (``hotkeys.WINDOW_ACTIONS``). The rest belongs to
the window itself and stays as it is, so it is refused as a choice for anything else.
"""
from dataclasses import dataclass

from ... import hotkeys
from ...gui import global_shortcuts
from ...globalkeys import common
from ...hotkeys import ChordError
from ...i18n import T
from .pages import PAGES, PLACES
from .prefs import KNOWN


@dataclass(frozen=True)
class Fixed:
    act: str                # the name of what the window does then (``shell/window.py``)
    keys: tuple             # the first one is shown
    does: str = ""          # "" = not shown


FIXED = (Fixed("help", ("F1",), "win.key.help"),
         Fixed("find", ("Ctrl+F",), "win.key.find"),
         Fixed("log", ("Ctrl+L",), "win.key.log"),
         Fixed("rail", ("Ctrl+B",), "win.key.rail"),
         Fixed("bigger", ("Ctrl++", "Ctrl+="), "win.key.bigger"),
         Fixed("smaller", ("Ctrl+-",), "win.key.smaller"),
         Fixed("normal", ("Ctrl+0",), "win.key.normal"),
         Fixed("catalogue", ("Ctrl+Shift+K",)))
OPENS = {f"Ctrl+{at}": page for at, page in enumerate(PLACES, 1)}
# keys -> what they do, for the ones that belong to the window
_TAKEN = {**{key: page.title for key, page in OPENS.items()},
          **{key: fixed.does or PAGES[fixed.act].title for fixed in FIXED for key in fixed.keys}}
# What an action is called here, where the registry's name speaks of the old window.
_NAMES = {"start_stop": "win.keys.start_stop", "save": "win.keys.save", "load": "win.keys.load",
          "next_tab": "win.keys.next", "prev_tab": "win.keys.previous", "countdown_window": "win.keys.clock",
          "mark_bug": "win.bug.mark"}
# What a person can change: the names of the preferences that hold the keys.
HERE = tuple(hotkeys.pref_key(action.id) for action in hotkeys.WINDOW_ACTIONS)
EVERYWHERE = {hotkeys.global_pref_key(action.id): action.id for action in hotkeys.GLOBAL_ACTIONS}
_GLOBAL = {action.id: action for action in hotkeys.GLOBAL_ACTIONS}


def chord(program, action):
    """The keys that call one action of the window now, "" = none. Two actions can hold the same ones: a file edited
    by hand, or keys that came with a new action after a person had given them to an older one. The first has them."""
    keys = program.prefs[hotkeys.pref_key(action)]
    first = next(one.id for one in hotkeys.WINDOW_ACTIONS if program.prefs[hotkeys.pref_key(one.id)] == keys)
    return keys if first == action else ""


def name(key):
    """What the keys kept under the preference ``key`` do, for a person."""
    action = EVERYWHERE.get(key) or key.removeprefix(hotkeys.pref_key(""))
    if action in hotkeys.PROFILE_SLOTS:
        return T("win.keys.switch", n=hotkeys.PROFILE_SLOTS.index(action) + 1)
    return T(_NAMES.get(action, KNOWN[key].label))


def own(program):
    """Keys a person gave to an action of the window. They win: a settings file of an older version can
    hold keys that the window has used for itself since."""
    return {program.prefs[key] for key in HERE} - {""}


def check(program, key, keys):
    """``ChordError`` unless the keys of the preference ``key`` may be ``keys`` (a ``hotkeys.Chord``)."""
    anywhere = key in EVERYWHERE
    (hotkeys.check_global if anywhere else hotkeys.check_window)(keys)
    text = keys.text()
    if text in _TAKEN:
        raise ChordError("taken_by", chord=text, action=T(_TAKEN[text]))
    for other in (*HERE, *EVERYWHERE):
        # the same action may have the same keys here and everywhere
        same = anywhere and other == hotkeys.pref_key(EVERYWHERE[key]) or other in EVERYWHERE and \
            key == hotkeys.pref_key(EVERYWHERE[other])
        if other != key and not same and program.prefs[other] == text:
            raise ChordError("taken_by", chord=text, action=name(other))


def words(error):
    """What a ``ChordError`` says to a person."""
    detail = dict(error.detail)
    if "use" in detail:
        detail["use"] = T("shortcuts.use_" + detail["use"])
    return T("shortcuts.err_" + error.reason, **detail)


def changed(program, keys):
    return [key for key in keys if program.prefs[key] != KNOWN[key].default]


def restore(program, keys):
    """The first keys of every action of a card again. Asks before a person's own are lost."""
    lost = changed(program, keys)
    if lost and program.desk.sure(T("shortcuts.restore_title"), T("shortcuts.restore_ask"), T("win.keys.restore")):
        for key in lost:
            program.prefs.put(key, KNOWN[key].default)


# -- the ones that work from any program -------------------------------------------------------- #
_SAID = {common.OK: ("shortcuts.status_ok", "good"), common.TAKEN: ("shortcuts.status_taken", "bad"),
         common.UNAVAILABLE: ("shortcuts.status_unavailable", "bad"),
         common.PENDING: ("shortcuts.status_pending", "muted")}
_FAILED_BECAUSE = {common.NEEDS_ENTRY: "shortcuts.status_needs_entry", common.NOT_GIVEN: "shortcuts.status_not_given",
                   common.CANCELLED: "shortcuts.status_cancelled", common.STOPPED: "shortcuts.status_stopped"}


def standing(program, action):
    """(what the system said about the keys of ``action``, the ink of it). ("", ...) = nothing yet."""
    result = global_shortcuts.results(program.app).get(action)
    if result is None:
        prefs = program.prefs
        other = global_shortcuts.gives_way(program.app, _GLOBAL[action]) if prefs[global_shortcuts.ENABLED] else None
        if other:
            return T("shortcuts.err_taken_by", chord=prefs[other], action=name(other)), "warn"
        waits = prefs[global_shortcuts.ENABLED] and action in hotkeys.PROFILE_SLOTS and \
            prefs[hotkeys.global_pref_key(action)]
        return (T("shortcuts.status_needs_profile"), "warn") if waits else ("", "muted")
    if result.status == common.OK and result.detail:
        return T("shortcuts.status_given", detail=result.detail), "good"
    if result.status == common.FAILED:
        return T(_FAILED_BECAUSE.get(result.detail, "shortcuts.status_failed"), detail=result.detail), "bad"
    key, ink = _SAID[result.status]
    return T(key), ink


def everywhere(program):
    """[(keys, what they do)] of the shortcuts that work from any program now. A desktop that gives the keys itself
    says which ones it gave."""
    out = []
    for key, action in EVERYWHERE.items():
        result = global_shortcuts.results(program.app).get(action)
        if program.prefs[global_shortcuts.ENABLED] and result is not None and result.status == common.OK:
            out.append((result.detail or program.prefs[key], name(key)))
    return out


def waits(program, action):
    """Has the desktop not answered yet?"""
    result = global_shortcuts.results(program.app).get(action)
    return result is not None and result.status == common.PENDING


def turn_everywhere(program, on):
    program.prefs.put(global_shortcuts.ENABLED, on)
    if not on:
        global_shortcuts.forget_menu_entry(program.app, lambda: program.desk.sure(
            T("shortcuts.entry_title"), T("shortcuts.entry_remove"), T("win.keys.remove_entry")))


def fire_everywhere(program, action):
    """The keys of ``action`` were pressed in another program."""
    if action == "start_stop":
        if not program.session.running:
            try:
                program.form.settings()
            except ValueError as error:         # there is no form to look at behind a game
                program.log.say(T("log.global_start_refused", reason=str(error)))
                program.session.refused(str(error))
                return
        program.session.toggle()
    elif action == "countdown_window":
        program.toggle_clock()
    elif action == "mark_bug":
        program.session.mark()
    elif action in hotkeys.PROFILE_SLOTS:
        name = program.prefs[hotkeys.profile_pref_key(action)]
        if global_shortcuts.known(program.app, name):
            program.form.load_network(name)
            program.session.apply()
        else:
            program.log.say(T("log.global_profile_missing", slot=action.rsplit("_", 1)[1]))
