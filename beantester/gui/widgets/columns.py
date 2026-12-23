"""A table's columns as plain data: their order, which are hidden, how wide they are.

No Tk in here. ``table_header.py`` is the surface this arithmetic is written onto, and
``gui/table_layouts.py`` keeps the result in ui.json - so every rule about a layout a
person made, or a file somebody edited by hand, is tested without a window.
"""
from typing import Any, Mapping, NamedTuple

MAX_WIDTH_FACTOR = 3.0          # a column may grow to 3x its natural width
# The widest a saved width may claim, in design pixels: past any screen. A number a
# hand-edited file made up is dropped here, before anything multiplies it.
WIDEST = 10_000


class Layout(NamedTuple):
    """How a person arranged one table."""

    order: tuple                    # every column, hidden ones included
    hidden: frozenset = frozenset()
    widths: Mapping[str, int] = {}  # only widths a person set, in design pixels (100 %)


def _known(value, columns):
    """The column ids in ``value``, each once - or none at all when it is not a list."""
    if not isinstance(value, list):
        return []
    named = dict.fromkeys(entry for entry in value if isinstance(entry, str))
    return [column for column in named if column in columns]


def arranged(columns, order):
    """``columns`` in the order ``order`` names, and the rest where they belong.

    A column ``order`` does not know (a newer version added it) goes right after the
    one it follows in the table's own list, so it turns up beside its relatives and not
    at the far end, past what fits on the screen.
    """
    out = [column for column in dict.fromkeys(order) if column in columns]
    before = None
    for column in columns:
        if column not in out:
            out.insert(out.index(before) + 1 if before is not None else 0, column)
        before = column
    return tuple(out)


def read_layout(saved, columns, off=frozenset()):
    """The layout a saved entry describes, whatever the entry turned out to be.

    ``off`` are the columns a table keeps hidden until they are asked for: they show only
    when the entry says so (``as_saved``), so one added by a newer version stays hidden
    in a table arranged before it existed.

    ui.json is a file people edit by hand, so any part may be missing, of another type,
    repeated or about a column that is gone. Each part is judged on its own: a broken
    width does not cost the person the order they chose. A file that hides every column
    is read as hiding nothing of its own - a table without columns shows nothing and says nothing.
    """
    columns = list(columns)
    entry = saved if isinstance(saved, dict) else {}
    hidden = (frozenset(_known(entry.get("hidden"), columns))
              | (off - frozenset(_known(entry.get("shown"), columns))))
    if len(hidden) >= len(columns):
        hidden = off
    widths = entry.get("widths")
    return Layout(arranged(columns, _known(entry.get("order"), columns)), hidden,
                  {column: int(width) for column, width in
                   (widths.items() if isinstance(widths, dict) else ())
                   if column in columns and _is_width(width)})


def _is_width(value: Any):
    return (isinstance(value, (int, float)) and not isinstance(value, bool)
            and 1 <= value <= WIDEST)


def as_saved(layout, columns, off=frozenset()):
    """What ui.json keeps of ``layout``: only what differs from the table as it comes.

    So ``hidden`` names the columns the person turned off and ``shown`` those of ``off``
    they turned on: a column added by a newer version is in neither, and comes as that
    version wants it. ``{}`` is a layout like any other - the
    person's choice of the table as it comes.
    """
    out: dict = {}
    if tuple(layout.order) != tuple(columns):
        out["order"] = list(layout.order)
    for key, changed in (("hidden", layout.hidden - off), ("shown", off - layout.hidden)):
        if changed:
            out[key] = [column for column in layout.order if column in changed]
    if layout.widths:
        out["widths"] = dict(layout.widths)
    return out


def moved(order, column, before):
    """``order`` with ``column`` put right before ``before`` (``None``: at the end)."""
    if column not in order or before == column:
        return tuple(order)
    rest = [other for other in order if other != column]
    at = rest.index(before) if before in rest else len(rest)
    return (*rest[:at], column, *rest[at:])


def stepped(order, hidden, column, step):
    """``order`` with ``column`` one place left (-1) or right (+1) AMONG THE VISIBLE.

    At the edge nothing changes, which is also how a caller asks whether the step can
    be taken. A hidden neighbour is stepped over: to the person it is not there.
    """
    shown = [other for other in order if other not in hidden]
    if column not in shown:
        return tuple(order)
    to = shown.index(column) + step
    if not 0 <= to < len(shown):
        return tuple(order)
    rest = [other for other in shown if other != column]
    return moved(order, column, rest[to] if to < len(rest) else None)


def drop_place(edges, column, x):
    """Where ``column`` lands when it is let go at ``x``: ``(before, line)`` or ``None``.

    ``edges`` is ``[(id, left, width)]`` of the visible columns in screen order.
    ``before`` is the column it goes in front of (``None``: the end), ``line`` the x to
    draw the marker at. ``None`` instead of the pair where letting go would change
    nothing, on either side of the column itself - no marker is drawn there, so the
    person sees that nothing will move.
    """
    ids = [name for name, _left, _width in edges]
    if column not in ids:
        return None
    slot = sum(1 for _name, left, width in edges if x >= left + width / 2)
    if slot in (ids.index(column), ids.index(column) + 1):
        return None
    if slot < len(edges):
        return ids[slot], edges[slot][1]
    _name, left, width = edges[-1]
    return None, left + width


def fitted_widths(order, visible, natural, current, tree_width,
                  max_factor=MAX_WIDTH_FACTOR, pinned=(), filler=()):
    """New widths for the visible columns so they fill ``tree_width``.

    Pure, and tested without Tk, because this is the arithmetic and the widget is
    only the surface it is written onto.

    **Why it exists.** Tables refuse ttk's ``stretch`` on purpose: ttk recomputes such a
    column on the next ``<Configure>`` and a width the user dragged visibly snaps back.
    The cost of that decision only shows once columns can be HIDDEN - the remaining
    ones keep their own widths and the rest of the table is bare background.
    MEASURED 2026-08-17 on the Connections table: 17 columns sum to 1611 px in a
    1076 px tree (so the scrollbar has work), but with 2 columns shown they sum to
    205 px and leave **871 px of dead space**.

    Six rules, each with a reason rather than a taste:

    * **only ever WIDEN** what it is given (``current``): a table too narrow for its
      columns scrolls sideways, it does not squeeze them.
    * **a width a person set stays** (``pinned``): the others share the room.
    * **a ``filler`` takes all of it**, uncapped - the last column of running text, which
      ttk does stretch.
    * **share the slack in proportion to NATURAL width**, so a column that was born
      wide stays the wide one.
    * **cap each column at ``max_factor`` x its natural width** - the same ceiling
      ``clamp_widths`` applies after a drag, so a fit can never produce a width the
      user could not have dragged to by hand.
    * **if the caps cannot absorb the slack, leave the remainder as dead space.**
      Bounded and honest beats a column stretched past what a drag may reach.

    Returns only the columns whose width actually changes, so the caller touches
    ttk as little as possible. An empty dict means "nothing to do".
    """
    cols = [c for c in order if c in visible]
    width = int(tree_width or 0)
    if not cols or width <= 1:
        return {}                       # not laid out yet: nothing to fit against
    now = {c: int(current.get(c, 0) or 0) for c in cols}
    slack = width - sum(now.values())
    if slack <= 0:
        return {}                       # already full, or wider than the tree
    caps = {c: int(int(natural.get(c) or now[c]) * max_factor) for c in cols}
    for col in cols:
        if col in filler:
            return {col: now[col] + slack}
    growable = [c for c in cols if caps[c] > now[c] and c not in pinned]
    base = {c: max(1, int(natural.get(c) or now[c])) for c in growable}
    out = _shared(slack, growable, now, base, caps)
    return {c: w for c, w in out.items() if w != now[c]}


def _shared(slack, growable, now, base, caps):
    """``now`` with ``slack`` handed out in proportion to ``base``, none past its cap."""
    total = sum(base.values())
    out = dict(now)
    left = slack
    for col in growable:
        take = min(caps[col] - out[col], int(slack * base[col] / total))
        out[col] += take
        left -= take
    # Rounding, plus whatever a cap refused, handed on in table order so the
    # result is deterministic rather than dependent on dict ordering luck.
    for col in growable:
        if left <= 0:
            break
        take = min(left, caps[col] - out[col])
        out[col] += take
        left -= take
    return out
