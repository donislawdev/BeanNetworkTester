"""The session tones (beantester/tones.py) and when they play (gui/session_feedback.py)."""
import array
import io
import wave

import pytest

from beantester import tones
from beantester.gui import sound
from gui_harness import run_gui


@pytest.mark.parametrize("name", sorted(tones.NOTES))
def test_each_tone_is_a_short_valid_wav(name):
    with wave.open(io.BytesIO(tones.wav(name))) as reader:
        assert (reader.getnchannels(), reader.getsampwidth()) == (1, 2)
        assert reader.getframerate() == tones.RATE
        seconds = reader.getnframes() / reader.getframerate()
        frames = reader.readframes(reader.getnframes())
    assert 0.2 < seconds < 0.5, seconds
    samples = array.array("h", frames)
    loudest = max(abs(v) for v in samples)
    assert 0.9 * 32767 * tones.VOLUME < loudest <= 32767 * tones.VOLUME, loudest
    assert samples[0] == 0 and abs(samples[-1]) < 50, "a tone that starts or ends loud clicks"


def test_the_tones_differ():
    names = {"start", "stop", "error", "mark"}
    assert set(tones.NOTES) == names, "a cue missing would make 'differ' vacuous"
    assert len({tones.wav(name) for name in names}) == len(names)


def test_start_and_stop_can_be_told_apart_without_looking():
    """The owner heard the first pair as too alike (2026-12-02). Two cues now: every
    note of the start is above every note of the stop, and the start has more notes;
    the start goes up and the stop goes down."""
    start = [freq for _, freq, _ in tones.NOTES["start"]]
    stop = [freq for _, freq, _ in tones.NOTES["stop"]]
    assert min(start) > max(stop)
    assert len(start) > len(stop)
    assert start == sorted(start) and stop == sorted(stop, reverse=True)


def test_a_note_is_struck_and_rings_out():
    """A few ms to full, then it decays: the middle is quieter than the strike."""
    samples = tones._note(660, 0.3)
    assert samples[0] == 0 and abs(samples[-1]) < 1e-3
    strike = max(abs(v) for v in samples[: int(tones.RATE * 0.02)])
    late = max(abs(v) for v in samples[int(tones.RATE * 0.2):])
    assert strike > 0.8 and late < strike / 4, (strike, late)


def test_sound_is_offered_on_windows_and_linux():
    assert sound.available("win32") is True
    assert sound.available("linux") is True


def test_the_tones_follow_the_session_and_stay_silent_unless_asked():
    run_gui("""
        from beantester.gui import session_feedback, sound
        played = []
        sound.play = lambda name: played.append(name)

        app.running = True
        session_feedback.sync(app)
        app.running = False
        session_feedback.sync(app)
        session_feedback.start_failed(app)
        assert app.pref("sounds") is False
        assert played == [], "off by design: nothing plays until it is turned on"

        app.set_pref("sounds", True)
        app.running = True
        session_feedback.sync(app)
        session_feedback.sync(app)                 # a re-tell is not a new start
        app._build_ui()                            # nor is a language switch
        app._sync_running_ui()
        app.running = False
        session_feedback.sync(app)
        session_feedback.start_failed(app)
        assert played == ["start", "stop", "error"], played
    """)


def test_a_refused_field_at_start_sounds_the_failure():
    run_gui("""
        from beantester.gui import dialogs, session_feedback, sound
        played = []
        sound.play = lambda name: played.append(name)
        dialogs.show_error = lambda *a, **k: None
        app.set_pref("sounds", True)
        def refuse():
            raise ValueError("no")
        app._settings_from_widgets = refuse
        app.session.start()
        assert played == ["error"], played
        assert not app.running
    """)
