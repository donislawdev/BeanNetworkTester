"""What time of day it was at a moment the session's own clock measured.

A connection's first and last packet are stamped with ``time.monotonic()``: the only
clock that never jumps, and one read per packet is all the capture thread can spare. To
compare a row with a server's log a person needs the time of day, so the difference
between the two clocks is noted here - off the capture thread, a few times a second -
and a stamp is turned into a time when somebody looks at it.

The difference is NOT one number for a whole session. The system clock is corrected
while a session runs, and on Linux the monotonic clock stands still while the computer
sleeps: with the start's difference alone, every row after an hour's sleep would read an
hour early. So each change is kept with the moment it was seen, and a stamp is read with
the difference that held then. A packet from the instant between a jump and the note of
it can still read the old one.
"""
import bisect


class WallClock:
    """Pairs of the two clocks, noted by one thread and read by another.

    The notes are a tuple replaced whole, never changed in place, so a reader sees the
    old set or the new one and needs no lock.
    """

    JUMP_S = 1.0            # a smaller difference is drift, below what a table shows
    KEEP = 1000             # a clock corrected all the time must not grow a list forever

    def __init__(self):
        self._notes = ()    # ((monotonic, wall - monotonic), ...), oldest first

    def note(self, monotonic, wall):
        """Both clocks, read together. Costs a comparison unless one of them jumped."""
        difference, notes = wall - monotonic, self._notes
        if notes and abs(difference - notes[-1][1]) < self.JUMP_S:
            return
        self._notes = (*notes, (monotonic, difference))[-self.KEEP:]

    def at(self, monotonic):
        """Seconds since the epoch at the moment ``monotonic``; ``None`` where nothing
        has been noted yet, or for a row that carries no stamp."""
        notes = self._notes
        if not notes or monotonic is None:
            return None
        place = bisect.bisect_right(notes, monotonic, key=lambda note: note[0])
        return monotonic + notes[max(0, place - 1)][1]
