"""Keyboard shortcuts: the chord's grammar, the rules a chord must pass, the actions.

No Tk and no system call lives here, so every rule is a function of its arguments
and is tested on every platform. ``gui/keymap.py`` binds the window's shortcuts from
the preferences; the Settings window records a chord through ``from_event``.

One written form, everywhere: ``Ctrl+Shift+E``. It is what ``*_ui.json`` stores,
what a tooltip shows and what the README tables say, so a chord read off the screen
can be typed back into the file. Modifiers come first, in the order of
``MODIFIERS``, then the key.

Why a chord can be refused (``check_window``), each with the sentence the person
sees:

* A key that types or edits text (a letter, a digit, Space, Enter, the arrows)
  needs Ctrl or Alt. A root binding fires whatever has the focus, so a bare ``E``
  would start a session in the middle of typing a host name.
* On Windows, ``Ctrl+Alt`` with a character key is refused: Windows reads AltGr as
  ``Ctrl+Alt``, and on many layouts that chord types a letter (the Polish one types
  ten of them - measured with ``ToUnicodeEx`` by the owner's Naughty Keyboard, its
  decision D82; Microsoft's keyboard guidelines say the same).
* Shift with a digit or a punctuation key types a different symbol on each layout,
  so the key the binding waits for is not the key the person pressed.
* ``Win`` is the system's (and Tk on Windows does not report it), ``Escape`` is the
  recorder's "keep the old one", and the chords in ``RESERVED`` already do
  something everywhere in the program (copy, paste, search, the row menu).
"""
import re
import sys
from typing import NamedTuple

MODIFIERS = ("Ctrl", "Alt", "Shift", "Win")
_MODIFIER_NAMES = {"ctrl": "Ctrl", "control": "Ctrl", "alt": "Alt", "shift": "Shift",
                   "win": "Win", "super": "Win"}

# Keys with a name, and the Tk keysym each is bound by. Letters, digits and F1-F24
# are their own names and are handled by pattern.
NAMED_KEYS = {
    "Enter": "Return", "Tab": "Tab", "Space": "space", "Escape": "Escape",
    "Backspace": "BackSpace", "Delete": "Delete", "Insert": "Insert",
    "Home": "Home", "End": "End", "PageUp": "Prior", "PageDown": "Next",
    "Up": "Up", "Down": "Down", "Left": "Left", "Right": "Right",
    ",": "comma", ".": "period", "-": "minus",
}
_NAMED_LOWER = {name.lower(): name for name in NAMED_KEYS}
# Further keysyms one of those keys arrives as: the keypad's Enter, and Shift+Tab,
# which X11 reports as ISO_Left_Tab.
_KEYSYM_ALIASES = {"KP_Enter": "Enter", "ISO_Left_Tab": "Tab"}
_KEY_BY_KEYSYM = {keysym: name for name, keysym in NAMED_KEYS.items()}
_KEY_BY_KEYSYM.update(_KEYSYM_ALIASES)

# A modifier pressed on its own: the recorder waits for the key that completes it.
MODIFIER_KEYSYMS = frozenset((
    "Shift_L", "Shift_R", "Control_L", "Control_R", "Alt_L", "Alt_R", "Meta_L",
    "Meta_R", "Super_L", "Super_R", "Win_L", "Win_R", "Caps_Lock", "Num_Lock",
    "ISO_Level3_Shift", "Mode_switch", "Hyper_L", "Hyper_R"))

_FUNCTION_KEY = re.compile(r"F([1-9]|1[0-9]|2[0-4])")
_PUNCTUATION = frozenset((",", ".", "-"))
# Keys that move the caret, edit a field or move between controls.
_EDITING = frozenset(("Enter", "Tab", "Space", "Backspace", "Delete", "Insert", "Home",
                      "End", "PageUp", "PageDown", "Up", "Down", "Left", "Right"))

# Tk's event.state bits. Shift, Lock and Control are the same everywhere; Alt is
# Mod1 (0x8) on X11 but ALT_MASK (0x20000) on Windows, where 0x8 is Num Lock.
_SHIFT, _CONTROL = 0x1, 0x4
_ALT_BY_PLATFORM = {"win32": 0x20000}
_ALT_X11 = 0x8

# Chords that already do something everywhere, and what (the message
# ``shortcuts.use_<what>`` says it): editing text, the search boxes, a table's row
# menu, and the system's own window keys.
RESERVED = {
    "Ctrl+C": "edit", "Ctrl+X": "edit", "Ctrl+V": "edit", "Ctrl+Z": "edit",
    "Ctrl+Y": "edit", "Ctrl+A": "edit", "Ctrl+Insert": "edit", "Shift+Insert": "edit",
    "Shift+Delete": "edit", "Ctrl+F": "search", "Shift+F10": "row_menu",
    "Alt+F4": "system", "Alt+Space": "system", "Alt+Tab": "system",
}


class ChordError(ValueError):
    """Why a chord cannot be a shortcut. ``reason`` names the i18n message
    ``shortcuts.err_<reason>``; ``detail`` fills its placeholders (never one called
    ``key``: that is the name of ``T``'s own first argument)."""

    def __init__(self, reason, **detail):
        super().__init__(reason)
        self.reason = reason
        self.detail = detail


class Chord(NamedTuple):
    mods: tuple          # a subset of MODIFIERS, in that order
    key: str             # a letter, a digit, F1-F24 or a NAMED_KEYS name

    def text(self):
        return "+".join(self.mods + (self.key,))


def _key_name(token):
    if len(token) == 1 and token.isascii() and token.isalnum():
        return token.upper()
    if _FUNCTION_KEY.fullmatch(token.upper()):
        return token.upper()
    return _NAMED_LOWER.get(token.lower())


def parse(text):
    """``"Ctrl+Shift+E"`` -> ``Chord``; an empty text is ``None`` (no shortcut).

    Case and spaces do not matter, and the modifiers may come in any order; the
    chord's ``text()`` is the one canonical spelling. Raises ``ChordError``.
    """
    text = (text or "").strip()
    if not text:
        return None
    # "Ctrl+," splits into ["Ctrl", ","] - "+" itself is never a key here.
    parts = [part.strip() for part in text.split("+")]
    if any(not part for part in parts):
        raise ChordError("unknown_key", name=text)
    *mod_parts, key_part = parts
    mods = set()
    for part in mod_parts:
        name = _MODIFIER_NAMES.get(part.lower())
        if name is None or name in mods:
            raise ChordError("unknown_key", name=part)
        mods.add(name)
    key = _key_name(key_part)
    if key is None:
        raise ChordError("unknown_key", name=key_part)
    return Chord(tuple(m for m in MODIFIERS if m in mods), key)


def _is_character(key):
    """A key that types a character: a letter, a digit or punctuation."""
    return len(key) == 1 or key in _PUNCTUATION


def check_window(chord, platform=None):
    """Raise ``ChordError`` unless ``chord`` may be a shortcut of the window.

    ``platform`` is ``sys.platform`` unless given (the tests give both)."""
    if chord is None:
        return
    platform = sys.platform if platform is None else platform
    mods, key = set(chord.mods), chord.key
    if "Win" in mods:
        raise ChordError("win_key")
    if key == "Escape":
        raise ChordError("escape")
    if (_is_character(key) or key in _EDITING) and not mods & {"Ctrl", "Alt"}:
        raise ChordError("needs_ctrl_alt", name=key)
    if "Shift" in mods and (key.isdigit() or key in _PUNCTUATION):
        raise ChordError("shift_symbol", name=key)
    if platform == "win32" and {"Ctrl", "Alt"} <= mods and _is_character(key):
        raise ChordError("altgr", chord=chord.text())
    use = RESERVED.get(chord.text())
    if use is not None:
        raise ChordError("reserved", chord=chord.text(), use=use)


def check_global(chord, platform=None):
    """Raise ``ChordError`` unless ``chord`` may be a shortcut that works from every
    program (``RegisterHotKey`` on Windows, a grab or the desktop's portal on Linux).

    Stricter than ``check_window``, because such a chord is taken away from EVERY
    other program for as long as this one runs: ``Ctrl+E`` would cost the browser its
    search box and a game its key. So it needs two of Ctrl, Alt and Shift, which
    programs and games rarely give a meaning. Tab and Escape are the system's window
    switching; F12 is reserved by Windows for the debugger (RegisterHotKey, Microsoft
    documentation); ``Ctrl+Alt`` with a character key is AltGr on Windows, as above."""
    if chord is None:
        return
    platform = sys.platform if platform is None else platform
    mods, key = set(chord.mods), chord.key
    if "Win" in mods:
        raise ChordError("win_key")
    if key in ("Escape", "Tab"):
        raise ChordError("reserved", chord=chord.text(), use="system")
    if len(mods & {"Ctrl", "Alt", "Shift"}) < 2:
        raise ChordError("needs_two_modifiers", chord=chord.text())
    if platform == "win32" and key == "F12":
        raise ChordError("f12")
    if platform == "win32" and {"Ctrl", "Alt"} <= mods and _is_character(key):
        raise ChordError("altgr", chord=chord.text())


def _normalise(raw, default, check, platform):
    if raw == "":
        return ""
    if not isinstance(raw, str):
        return default
    try:
        chord = parse(raw)
        check(chord, platform)
    except ChordError:
        return default
    return chord.text() if chord else ""


def normalise_window(raw, default, platform=None):
    """The stored text of a window shortcut, or ``default`` when it is not one.

    ``*_ui.json`` is the person's file: it survives downgrades and hand-editing, so a
    value that no longer parses or passes falls back rather than being bound."""
    return _normalise(raw, default, check_window, platform)


def normalise_global(raw, default, platform=None):
    """``normalise_window`` for a shortcut that works from every program."""
    return _normalise(raw, default, check_global, platform)


# RegisterHotKey's modifier flags (winuser.h). MOD_NOREPEAT: a held key fires once,
# not once per auto-repeat - a held START/STOP would otherwise flip the session on
# and off thirty times a second.
_WIN32_MODS = {"Alt": 0x0001, "Ctrl": 0x0002, "Shift": 0x0004, "Win": 0x0008}
MOD_NOREPEAT = 0x4000
# Virtual-key codes (winuser.h) of the named keys; letters and digits are their
# ASCII capitals, F1-F24 run from 0x70.
_WIN32_VK = {
    "Enter": 0x0D, "Tab": 0x09, "Space": 0x20, "Escape": 0x1B, "Backspace": 0x08,
    "Delete": 0x2E, "Insert": 0x2D, "Home": 0x24, "End": 0x23, "PageUp": 0x21,
    "PageDown": 0x22, "Left": 0x25, "Up": 0x26, "Right": 0x27, "Down": 0x28,
    ",": 0xBC, ".": 0xBE, "-": 0xBD,
}


def win32_hotkey(chord):
    """``(modifiers, virtual key)`` for ``RegisterHotKey``, ``MOD_NOREPEAT`` included."""
    mods = MOD_NOREPEAT
    for name in chord.mods:
        mods |= _WIN32_MODS[name]
    key = chord.key
    if key in _WIN32_VK:
        vk = _WIN32_VK[key]
    elif len(key) == 1:
        vk = ord(key)
    else:
        vk = 0x70 + int(key[1:]) - 1           # F1-F24
    return mods, vk


def from_event(state, keysym, platform=None):
    """The chord a key press makes, from Tk's ``event.state`` and ``event.keysym``.

    ``None`` for a modifier pressed on its own. Raises ``ChordError`` for a key this
    grammar has no name for (an AltGr letter arrives as its own keysym, ``aogonek``,
    and lands here rather than as ``Ctrl+Alt+A``)."""
    if keysym in MODIFIER_KEYSYMS:
        return None
    platform = sys.platform if platform is None else platform
    if keysym in _KEY_BY_KEYSYM:
        key = _KEY_BY_KEYSYM[keysym]
    else:
        key = _key_name(keysym)
        if key is None:
            raise ChordError("unknown_key", name=keysym)
    alt = _ALT_BY_PLATFORM.get(platform, _ALT_X11)
    mods = []
    if state & _CONTROL:
        mods.append("Ctrl")
    if state & alt:
        mods.append("Alt")
    if state & _SHIFT:
        mods.append("Shift")
    return Chord(tuple(mods), key)


def tk_sequences(chord, platform=None):
    """The Tk event sequences that together catch ``chord``.

    A letter is bound in both cases, because Caps Lock turns the keysym the other
    way (``Ctrl+E`` with Caps Lock on arrives as ``E``, with Shift too as ``e``).
    ``Key-`` is always written out: ``<Control-1>`` is a mouse button in Tk.
    ``ISO_Left_Tab`` is X11's alone: Tk raises on a keysym its platform does not
    know (``SortableTree.bind_row_menu`` met that with the menu key)."""
    if chord is None:
        return []
    platform = sys.platform if platform is None else platform
    prefix = "".join({"Ctrl": "Control-", "Alt": "Alt-", "Shift": "Shift-"}[m]
                     for m in chord.mods if m != "Win")
    key = chord.key
    if len(key) == 1 and key.isalpha():
        keysyms = [key.lower(), key.upper()]
        if "Shift" in chord.mods:
            keysyms.reverse()
    elif key in NAMED_KEYS:
        keysyms = [NAMED_KEYS[key]] + [
            keysym for keysym, name in _KEYSYM_ALIASES.items()
            if name == key and not (keysym == "ISO_Left_Tab" and platform == "win32")]
    else:
        keysyms = [key]
    return [f"<{prefix}Key-{keysym}>" for keysym in keysyms]


class Action(NamedTuple):
    id: str
    label: str           # i18n key of the row in Settings
    default: str         # chord text; "" = no shortcut until the person sets one


# The window's shortcuts, in the order Settings lists them. What each one DOES is
# ``gui/keymap.py``'s business; this is only what exists and what it starts as.
# START/STOP was F5 until 2026-12-01: pressed as "refresh" by reflex, it started
# or stopped a session (owner's decision: Ctrl+E, Wireshark's start/stop key).
WINDOW_ACTIONS = (
    Action("start_stop", "shortcuts.start_stop", "Ctrl+E"),
    Action("apply", "shortcuts.apply", "Ctrl+Enter"),
    Action("save", "shortcuts.save", "Ctrl+S"),
    Action("load", "shortcuts.load", "Ctrl+O"),
    Action("next_tab", "shortcuts.next_tab", "Ctrl+Tab"),
    Action("prev_tab", "shortcuts.prev_tab", "Ctrl+Shift+Tab"),
    Action("settings", "shortcuts.settings", "Ctrl+,"),
    Action("countdown_window", "shortcuts.countdown_window", "Ctrl+T"),
    Action("clear_log", "shortcuts.clear_log", ""),
    # New ones at the end: when two actions have the same keys the first one listens, and a person can have given
    # these keys to an older action before the new one came with them.
    Action("mark_bug", "shortcuts.mark_bug", "Ctrl+M"),
)


def pref_key(action_id):
    """The preference (``gui/prefs.py``) that holds a window action's chord."""
    return f"key.{action_id}"


class GlobalAction(NamedTuple):
    id: str
    label: str           # i18n key of the row in Settings
    default_windows: str
    default_linux: str   # an X11 session; under Wayland the desktop picks the chord

    def default(self, platform=None):
        platform = sys.platform if platform is None else platform
        return self.default_windows if platform == "win32" else self.default_linux


# The shortcuts that work while another program - a game - is in front (issue #311).
# Off until the person turns them on (``global_enabled``); these are the chords the
# rows start with. Windows: the Alt+Shift family, which AltGr (Ctrl+Alt) cannot
# meet on any layout - the owner's Naughty Keyboard measured that choice (its
# decision D82) - with letters it does not use, so both programs can run at once.
# Linux X11: Ctrl+Alt, because a layout toggle on Alt+Shift eats that chord there
# (the same project, OBS-215), and never Ctrl+Alt+F1..F12, which switch consoles.
GLOBAL_ACTIONS = (
    GlobalAction("start_stop", "shortcuts.start_stop", "Alt+Shift+S", "Ctrl+Alt+S"),
    GlobalAction("countdown_window", "shortcuts.countdown_window", "Alt+Shift+T",
                 "Ctrl+Alt+W"),
    GlobalAction("mark_bug", "shortcuts.mark_bug", "Alt+Shift+M", "Ctrl+Alt+M"),
    GlobalAction("profile_1", "shortcuts.profile_1", "Alt+Shift+F1", "Ctrl+Alt+1"),
    GlobalAction("profile_2", "shortcuts.profile_2", "Alt+Shift+F2", "Ctrl+Alt+2"),
    GlobalAction("profile_3", "shortcuts.profile_3", "Alt+Shift+F3", "Ctrl+Alt+3"),
)
PROFILE_SLOTS = tuple(a.id for a in GLOBAL_ACTIONS if a.id.startswith("profile_"))


def global_pref_key(action_id):
    """The preference that holds a global action's chord."""
    return f"global.{action_id}"


def profile_pref_key(slot):
    """The preference that holds the profile a profile slot switches to."""
    return f"global.{slot}.profile"


def duplicates(texts):
    """``{chord text: [indexes]}`` for every chord given to more than one action."""
    seen = {}
    for index, text in enumerate(texts):
        if text:
            seen.setdefault(text, []).append(index)
    return {text: where for text, where in seen.items() if len(where) > 1}
