"""Labels that wrap to the width they actually get, and rows whose buttons are not cut.

A ttk.Label does not wrap unless it is told a ``wraplength`` **in pixels**, and
a pixel number decided at build time is wrong the moment the window is resized
(or the DPI differs, or the translation is longer than the English original).
A long note then does not wrap - it is simply CUT at the frame edge, which is
exactly what happened to the "these are all captured connections" note.

``wrapping_label`` binds the wraplength to the real width of its container. A button has
no such way out, so in a row of both ``first_gives_way`` lets the fields get shorter.
"""
from tkinter import ttk

from .scaling import scaled
from .tooltip import retip
from ..i18n import T
from .. import crashlog


def first_gives_way(row, style="TFrame"):
    """Two frames next to each other at the left of ``row``: fields for the first, buttons
    for the second.

    In a narrow window the last widget of the first gets shorter and the second stays whole:
    a list or a typed text cut short can still be opened or moved through, the words of a cut
    button cannot be read. How long a field is may be the computer's doing: on Tools > Devices
    the names of the network cards pushed "Forget devices..." out of the window."""
    both = ttk.Frame(row, style=style)
    first, second = ttk.Frame(both, style=style), ttk.Frame(both, style=style)
    both.pack(side="left")
    second.pack(side="right")           # pack gives room in this order, Tab goes by the other
    first.pack(side="left")
    return first, second


def pad_pixels(pad):
    """``pad`` in pixels: design pixels, or a tuple of its parts in design pixels.

    Parts are scaled one by one, the way Tk is handed each margin the label sits in:
    the sum scaled at once comes out a pixel short of them at some scales (24 at 175 %
    is 42 px, while two page margins and the label's reserve are 18 + 18 + 7 = 43 px).
    """
    if isinstance(pad, tuple):
        return sum(scaled(part) for part in pad)
    return scaled(pad)


def bind_wraplength(label, container=None, pad=16):
    """Keep ``label``'s wraplength equal to the width of ``container``, less ``pad``
    (see ``pad_pixels``)."""
    holder = container if container is not None else label.master

    def _resize(event=None):
        try:
            # The binding lives on the CONTAINER, and the container routinely
            # outlives the label: App._build_ui() destroys the labels on every
            # rebuild while the root window they hang off stays. Nothing unbinds
            # this (it is added with add="+", and unbinding by funcid still clears
            # the whole sequence on the oldest Python in the CI matrix), so a dead
            # label is not an edge case here - it is the steady state after the
            # first language switch. Without this check every resize afterwards
            # raised TclError("invalid command name") into the crash log, once per
            # dead label, forever.
            if not label.winfo_exists():
                return
            width = int(getattr(event, "width", 0) or holder.winfo_width() or 0)
            if width > scaled(80):
                label.config(wraplength=max(scaled(80), width - pad_pixels(pad)))
        except Exception as _exc:
            crashlog.note(_exc, "gui.labels")

    try:
        holder.bind("<Configure>", _resize, add="+")
    except Exception as _exc:
        crashlog.note(_exc, "gui.labels")
    _resize()
    return label


def wrapping_label(parent, text="", style="Muted.TLabel", pad=16, **kw):
    """A label that wraps instead of being clipped."""
    label = ttk.Label(parent, text=text, style=style, justify="left",
                      anchor="w", wraplength=scaled(600), **kw)
    bind_wraplength(label, parent, pad)
    return label


def show_banner(label, text, subsystem):
    """Show (or clear) a red line inside a Control-page card, made by ``wrapping_label``.

    Packed only while it has something to say, so an empty one takes no room. ``None``
    (the card was never built) is a no-op. Main thread only - it touches the widget.
    Shared by the process target's "matches nothing" banner and the call card's
    "nothing ticked has passed yet" line, so the two cannot come to look different.
    """
    if label is None:
        return
    with crashlog.quiet(subsystem):
        if text:
            label.config(text=text)
            if not label.winfo_ismapped():
                label.pack(fill="x", pady=(scaled(5), 0))
        else:
            label.config(text="")
            label.pack_forget()


def sync_note(owner, notes, tips, state, subsystem, attr="_scope_note"):
    """Re-word a note built by ``wrapping_label`` - and its bubble - on a new state.

    Both scope notes on the Statistics and Connections pages were this, written
    twice: the same nine lines, differing only in which i18n maps they read and
    which subsystem they record under. Structurally identical code in two files is
    code that gets FIXED in one of them, and this pair has the scar - the tooltip
    used to be bound once and never touched again, so re-wording the note left the
    bubble underneath still explaining the other state, and that was repaired on
    each page separately.

    The state comparison is what makes it cheap enough to call from a refresh that
    runs several times a second: a state that has not moved does no widget work at
    all. ``crashlog.quiet`` rather than a bare guard because the note may already
    be destroyed - a language switch rebuilds the page under a refresh that is
    already in flight, which is the ordinary case here and not an edge one.
    """
    note = getattr(owner, attr, None)
    if note is None:
        return
    seen = attr + "_state"
    if state == getattr(owner, seen, None):
        return
    setattr(owner, seen, state)
    with crashlog.quiet(subsystem):
        note.config(text=T(notes[state]))
        retip(note, tips[state])
