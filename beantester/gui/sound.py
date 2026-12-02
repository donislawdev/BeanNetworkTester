"""Playing the session's tones (``beantester/tones.py``), never on the UI thread.

Windows: ``winsound`` plays a WAV held in memory, but only synchronously
(``SND_MEMORY`` with ``SND_ASYNC`` raises ``RuntimeError``, Python documentation), so
one daemon thread plays them, one after another, from a short queue. A tone that
arrives while the queue is full is dropped rather than delayed: a stop heard three
seconds late tells the person something false.

Linux: the window runs as root and the sound server belongs to the person's
session, so the person-side helper plays them (``person_helper``), with the
system's player (``pw-play``, ``paplay`` or ``aplay``).
"""
import queue
import sys
import threading

from .. import crashlog, tones

_QUEUE: "queue.Queue[bytes]" = queue.Queue(maxsize=2)
_LOCK = threading.Lock()
_WORKER: "list[threading.Thread]" = []      # the one playing thread, once started


def available(platform=None):
    platform = sys.platform if platform is None else platform
    return platform == "win32" or platform.startswith("linux")


def play(name):
    """Queue tone ``name`` (``tones.NOTES``); returns at once."""
    if not available():
        return
    if sys.platform.startswith("linux"):
        from .. import person_helper
        with crashlog.quiet("gui.sound"):
            person_helper.shared().send({"op": "play", "tone": name})
        return
    with crashlog.quiet("gui.sound"):
        data = tones.wav(name)
        with _LOCK:
            if not _WORKER or not _WORKER[0].is_alive():
                worker = threading.Thread(target=_run, name="bnt-sound", daemon=True)
                worker.start()
                _WORKER[:] = [worker]
        # Asked rather than caught: the UI thread is the only one that adds, and
        # the player can only make room, so "not full" cannot turn false between.
        if not _QUEUE.full():
            _QUEUE.put_nowait(data)


def _run():
    import winsound
    flags = winsound.SND_MEMORY | winsound.SND_NODEFAULT
    while True:
        data = _QUEUE.get()
        with crashlog.quiet("gui.sound"):
            winsound.PlaySound(data, flags)
