"""A person's own words beside a moment they marked as a bug."""
from ...eventlog import NOTE_LONGEST
from ...i18n import T
from ...utils import clock_duration
from ..core.events import note_of
from ..widgets.ask import AskNote


def write_note(owner, program, event, fresh=False):
    """Asks for the words of ``event`` and keeps them. ``fresh``: it was marked by the press that asks.
    The moment itself is saved before that, so closing the window loses nothing."""
    about = T("win.note.saved" if fresh else "win.note.about", time=clock_duration(event[0]))
    words = AskNote(owner.window(), T("win.note.title"), about, note_of(event), NOTE_LONGEST).answer()
    if words is not None and words != note_of(event) and not program.events.note(event, words):
        program.desk.fault(T("win.note.lost_title"), T("win.note.lost", words=words or "-"))
