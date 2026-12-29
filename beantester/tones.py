"""Short tones: a session started, a session stopped, a START that failed, a bug moment was marked.

Made here, in memory, as 16-bit mono WAV, so no sound file ships with the program:
nothing to lose from the package, no licence to carry and nothing that differs by
language. Off by design: the preference ``sounds`` is False until the person turns
it on (owner's decision, 2026-12-01).

Told apart without looking, which is the point when the person is in another
program (issue #311). The owner heard the first version (a rising and a falling pair
of plain sine notes at the same two pitches) as unpleasant and too alike, so now:

* start - three notes going UP a major chord, high (C5 E5 G5): "on";
* stop - two notes going DOWN, a register lower and slower (G4 C4): "off";
* failure - one low note twice (A3 A3);
* mark - one high note (A5), alone and higher than any of the others.

The start's notes are all above the stop's, and there are three of them against two:
two independent cues. Each note is struck rather than switched on: a few ms of
attack, then an exponential decay like a small bell, with a quiet octave above for
warmth - a plain sine at constant volume is what made the first version sound
like a test signal.
"""
import array
import functools
import io
import math
import sys
import wave

RATE = 22050                 # samples per second; plenty for tones under 1 kHz
VOLUME = 0.3                 # the loudest sample, of full scale: a notice, not an alarm
ATTACK_S = 0.006             # the strike: silence to full in 6 ms (no click)
DECAY_S = 0.09               # the ring's time constant
FADE_S = 0.01                # the last samples of a note go to exactly zero
OCTAVE = 0.2                 # the octave above, relative to the note itself

# (starts at, frequency in Hz, lasts) in seconds, per note.
NOTES = {
    "start": ((0.0, 523.25, 0.22), (0.07, 659.26, 0.22), (0.14, 783.99, 0.3)),
    "stop": ((0.0, 392.0, 0.24), (0.12, 261.63, 0.34)),
    "error": ((0.0, 220.0, 0.12), (0.17, 220.0, 0.16)),
    "mark": ((0.0, 880.0, 0.22),),
}


def _note(freq, seconds):
    """One struck note as floats in [-1, 1], starting and ending at silence."""
    count = int(RATE * seconds)
    fade = max(1, int(RATE * FADE_S))
    step = 2 * math.pi * freq / RATE
    out = []
    for i in range(count):
        t = i / RATE
        envelope = min(1.0, t / ATTACK_S) * math.exp(-t / DECAY_S)
        envelope *= min(1.0, (count - 1 - i) / fade)
        wave_value = math.sin(step * i) + OCTAVE * math.sin(2 * step * i)
        out.append(envelope * wave_value / (1 + OCTAVE))
    return out


@functools.lru_cache(maxsize=None)
def wav(name):
    """The WAV file (bytes) of tone ``name``: one of ``NOTES``."""
    notes = NOTES[name]
    length = max(int(RATE * (at + lasts)) for at, _, lasts in notes)
    mix = [0.0] * length
    for at, freq, lasts in notes:
        offset = int(RATE * at)
        for i, value in enumerate(_note(freq, lasts)):
            mix[offset + i] += value
    loudest = max(abs(v) for v in mix) or 1.0
    scale = 32767 * VOLUME / loudest
    samples = array.array("h", (int(v * scale) for v in mix))
    if sys.byteorder != "little":        # WAV is little-endian
        samples.byteswap()
    out = io.BytesIO()
    with wave.open(out, "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(RATE)
        writer.writeframes(samples.tobytes())
    return out.getvalue()
