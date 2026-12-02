"""The shortcut grammar and its rules (beantester/hotkeys.py), on both platforms."""
import pytest

from beantester import hotkeys
from beantester.hotkeys import Chord, ChordError


@pytest.mark.parametrize("text, canonical", [
    ("Ctrl+E", "Ctrl+E"),
    ("ctrl+e", "Ctrl+E"),
    (" Shift + Ctrl + tab ", "Ctrl+Shift+Tab"),
    ("Control+Enter", "Ctrl+Enter"),
    ("Ctrl+,", "Ctrl+,"),
    ("f5", "F5"),
    ("Alt+Shift+F24", "Alt+Shift+F24"),
    ("super+pageup", "Win+PageUp"),
])
def test_parse_spells_every_chord_one_way(text, canonical):
    assert hotkeys.parse(text).text() == canonical
    assert hotkeys.parse(canonical).text() == canonical     # round trip


@pytest.mark.parametrize("text", ["", "   ", None])
def test_an_empty_text_is_no_shortcut(text):
    assert hotkeys.parse(text) is None


@pytest.mark.parametrize("text", ["Ctrl+", "+E", "Ctrl+Ctrl+E", "Hyper+E", "Ctrl+F25",
                                  "Ctrl+aogonek", "Ctrl+Plus", "Ctrl+E+F"])
def test_parse_refuses_what_it_has_no_name_for(text):
    with pytest.raises(ChordError) as caught:
        hotkeys.parse(text)
    assert caught.value.reason == "unknown_key"


ALLOWED = ["Ctrl+E", "F5", "Ctrl+F5", "Alt+E", "Ctrl+Tab", "Ctrl+Shift+Tab", "Ctrl+,",
           "Ctrl+Enter", "Ctrl+Shift+E", "Ctrl+1", "Alt+F12", "Ctrl+Backspace"]
REFUSED = [
    ("E", "needs_ctrl_alt"), ("Shift+E", "needs_ctrl_alt"), ("Space", "needs_ctrl_alt"),
    ("Enter", "needs_ctrl_alt"), ("Tab", "needs_ctrl_alt"), ("Up", "needs_ctrl_alt"),
    ("1", "needs_ctrl_alt"), ("Win+E", "win_key"), ("Ctrl+Escape", "escape"),
    ("Escape", "escape"), ("Ctrl+Shift+1", "shift_symbol"), ("Ctrl+Shift+,", "shift_symbol"),
    ("Ctrl+C", "reserved"), ("Ctrl+F", "reserved"), ("Shift+F10", "reserved"),
    ("Alt+F4", "reserved"),
]


@pytest.mark.parametrize("platform", ["win32", "linux"])
@pytest.mark.parametrize("text", ALLOWED)
def test_check_window_lets_a_real_shortcut_through(text, platform):
    hotkeys.check_window(hotkeys.parse(text), platform)


@pytest.mark.parametrize("platform", ["win32", "linux"])
@pytest.mark.parametrize("text, reason", REFUSED)
def test_check_window_refuses_and_says_why(text, reason, platform):
    with pytest.raises(ChordError) as caught:
        hotkeys.check_window(hotkeys.parse(text), platform)
    assert caught.value.reason == reason


@pytest.mark.parametrize("text", ["Ctrl+Alt+A", "Ctrl+Alt+N", "Ctrl+Alt+4", "Ctrl+Alt+,",
                                  "Ctrl+Alt+Shift+Z"])
def test_ctrl_alt_with_a_character_is_altgr_on_windows_only(text):
    """On Windows AltGr IS Ctrl+Alt: the Polish layout types a letter on ten of
    these keys. On X11 AltGr is a key of its own, so the chord is free there."""
    with pytest.raises(ChordError) as caught:
        hotkeys.check_window(hotkeys.parse(text), "win32")
    assert caught.value.reason == "altgr"
    hotkeys.check_window(hotkeys.parse(text), "linux")


def test_ctrl_alt_with_a_key_that_types_nothing_is_fine_on_windows():
    hotkeys.check_window(hotkeys.parse("Ctrl+Alt+F5"), "win32")
    hotkeys.check_window(hotkeys.parse("Ctrl+Alt+Home"), "win32")


def test_the_rules_can_fail_canary():
    """If check_window let everything through, every refusal case above would
    need to be red; this proves the harness itself sees a refusal."""
    refused = 0
    for text, _ in REFUSED:
        try:
            hotkeys.check_window(hotkeys.parse(text), "win32")
        except ChordError:
            refused += 1
    assert refused == len(REFUSED)


@pytest.mark.parametrize("platform", ["win32", "linux"])
def test_every_default_passes_its_own_rules(platform):
    for action in hotkeys.WINDOW_ACTIONS:
        hotkeys.check_window(hotkeys.parse(action.default), platform)
    defaults = [action.default for action in hotkeys.WINDOW_ACTIONS]
    assert not hotkeys.duplicates(defaults)


def test_start_stop_is_ctrl_e_and_f5_is_free():
    """The owner's decision 2026-12-01: F5 was pressed as "refresh" by reflex."""
    defaults = {a.id: a.default for a in hotkeys.WINDOW_ACTIONS}
    assert defaults["start_stop"] == "Ctrl+E"
    assert "F5" not in defaults.values()
    assert defaults["clear_log"] == ""


@pytest.mark.parametrize("raw, expected", [
    ("", ""), ("ctrl+t", "Ctrl+T"), ("F5", "F5"), ("E", "Ctrl+E"), ("Ctrl+C", "Ctrl+E"),
    ("garbage", "Ctrl+E"), (42, "Ctrl+E"), (None, "Ctrl+E"),
])
def test_normalise_falls_back_to_the_default_for_a_value_it_cannot_bind(raw, expected):
    assert hotkeys.normalise_window(raw, "Ctrl+E", "linux") == expected


def test_normalise_refuses_altgr_on_windows_only():
    assert hotkeys.normalise_window("Ctrl+Alt+A", "Ctrl+E", "win32") == "Ctrl+E"
    assert hotkeys.normalise_window("Ctrl+Alt+A", "Ctrl+E", "linux") == "Ctrl+Alt+A"


@pytest.mark.parametrize("state, keysym, platform, expected", [
    (0x4, "e", "win32", "Ctrl+E"),
    (0x4 | 0x1, "E", "win32", "Ctrl+Shift+E"),
    (0x4 | 0x8, "e", "win32", "Ctrl+E"),               # 0x8 is Num Lock on Windows
    (0x4 | 0x8, "e", "linux", "Ctrl+Alt+E"),           # ... and Alt (Mod1) on X11
    (0x20000 | 0x1, "Tab", "win32", "Alt+Shift+Tab"),
    (0x4 | 0x2, "E", "linux", "Ctrl+E"),               # Caps Lock is not a modifier
    (0x4 | 0x1, "ISO_Left_Tab", "linux", "Ctrl+Shift+Tab"),
    (0x0, "F5", "win32", "F5"),
    (0x4, "comma", "linux", "Ctrl+,"),
    (0x4, "KP_Enter", "win32", "Ctrl+Enter"),
    (0x4, "Prior", "linux", "Ctrl+PageUp"),
])
def test_from_event_reads_the_chord_a_key_press_makes(state, keysym, platform, expected):
    assert hotkeys.from_event(state, keysym, platform).text() == expected


@pytest.mark.parametrize("keysym", ["Control_L", "Shift_R", "Alt_L", "ISO_Level3_Shift",
                                    "Caps_Lock"])
def test_a_modifier_alone_is_not_a_chord_yet(keysym):
    assert hotkeys.from_event(0x4, keysym, "win32") is None


def test_an_altgr_letter_is_refused_rather_than_read_as_ctrl_alt():
    with pytest.raises(ChordError) as caught:
        hotkeys.from_event(0x4 | 0x20000, "aogonek", "win32")
    assert caught.value.reason == "unknown_key"


def test_tk_sequences_catch_a_letter_with_and_without_caps_lock():
    assert hotkeys.tk_sequences(hotkeys.parse("Ctrl+E"), "win32") == [
        "<Control-Key-e>", "<Control-Key-E>"]
    assert hotkeys.tk_sequences(hotkeys.parse("Ctrl+Shift+E"), "win32") == [
        "<Control-Shift-Key-E>", "<Control-Shift-Key-e>"]


def test_tk_sequences_spell_a_digit_as_a_key_not_a_mouse_button():
    assert hotkeys.tk_sequences(hotkeys.parse("Ctrl+1"), "linux") == ["<Control-Key-1>"]


def test_tk_sequences_add_x11s_shift_tab_only_where_tk_knows_it():
    chord = hotkeys.parse("Ctrl+Shift+Tab")
    assert hotkeys.tk_sequences(chord, "linux") == [
        "<Control-Shift-Key-Tab>", "<Control-Shift-Key-ISO_Left_Tab>"]
    assert hotkeys.tk_sequences(chord, "win32") == ["<Control-Shift-Key-Tab>"]


def test_tk_sequences_of_named_keys():
    assert hotkeys.tk_sequences(hotkeys.parse("Ctrl+Enter"), "win32") == [
        "<Control-Key-Return>", "<Control-Key-KP_Enter>"]
    assert hotkeys.tk_sequences(hotkeys.parse("Ctrl+,"), "win32") == ["<Control-Key-comma>"]
    assert hotkeys.tk_sequences(hotkeys.parse("F5"), "win32") == ["<Key-F5>"]
    assert hotkeys.tk_sequences(None) == []


def test_duplicates_name_each_chord_given_twice():
    assert hotkeys.duplicates(["Ctrl+E", "", "Ctrl+S", "Ctrl+E", ""]) == {"Ctrl+E": [0, 3]}


def test_chord_text_orders_the_modifiers():
    assert Chord(("Ctrl", "Shift"), "Tab").text() == "Ctrl+Shift+Tab"
    assert hotkeys.parse("Shift+Alt+Ctrl+X").mods == ("Ctrl", "Alt", "Shift")
