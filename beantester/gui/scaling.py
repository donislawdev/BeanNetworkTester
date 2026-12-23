from .. import crashlog
"""DPI / resolution scaling.

Every pixel constant in the GUI goes through ``scaled()``. Tk scales *fonts*
(they are given in points) once ``tk scaling`` is set, but it never scales the
hand-written pixel numbers: treeview column widths, chart margins, wraplengths,
window geometry. Those used to be hard-coded, which is why columns were clipped
even at 100% and unusable at 150%.

Pure functions (``wheel_units`` lives in ``scrollable``; ``initial_geometry``,
``text_width`` and ``scaled`` here) are testable without a display.
"""
BASE_DPI = 96.0

# Smallest screen we support (the window must fit there with room for the
# taskbar and the title bar).
MIN_SUPPORTED = (1366, 768)
CHROME_H = 90          # taskbar + title bar reserve
CHROME_W = 40

# The size the main window opens at on its first run, at 96 DPI - and its width is
# also the NARROWEST the window may get (``min_window_size``). The GUI render check
# measures the window at the size it opens, so a narrower one was a layout nobody had
# measured, and it showed: at the old 620 px minimum the Tools sub-tabs were cut in
# every language but Chinese, Windows included (2026-10-26). Width is what cuts - a
# row of tabs or buttons cannot wrap - while a shorter window scrolls, so the
# minimum HEIGHT stays below the first-run one. 960 since 2026-10-27, 760 before: at
# 760 the list of TCP health had a 691 px table for six columns that wanted 699 to
# 716 (real Tk, Windows and Linux), so its last column was cut in every language, and
# with whole words and the longest IPv4 address and port they want 858 - the table
# is 891 at 960 (rendered, Linux's widest font). 960 also fits a 1366 px screen at
# 125 %; at 150 % that screen caps it, as it always capped a wider window.
FIRST_RUN = (960, 920)
MIN_H = 560

_scale = 1.0
_font_probe = None     # a tkfont.Font used to measure text, when Tk is available


def ui_scale():
    """Current UI scale factor (1.0 = 96 DPI)."""
    return _scale


def set_scale(value):
    """Override the scale factor (used by tests)."""
    global _scale
    _scale = max(0.5, min(4.0, float(value or 1.0)))
    return _scale


def scaled(px):
    """A pixel constant, scaled for the current DPI."""
    return int(round(float(px) * _scale))


def unscaled(px):
    """Screen pixels back to design ones, for a length kept between runs: the next run
    may be on a monitor with another scaling."""
    return int(round(float(px) / _scale))


def init_scaling(root):
    """Derive the scale factor from the real screen DPI and tell Tk about it.

    Called once, right after the Tk root exists (the process is already marked
    DPI-aware by ``cli.main``, so ``winfo_fpixels`` reports physical pixels).
    """
    global _font_probe
    dpi = BASE_DPI
    try:
        dpi = float(root.winfo_fpixels("1i")) or BASE_DPI
    except Exception:
        dpi = BASE_DPI
    set_scale(dpi / BASE_DPI)
    try:
        # points -> pixels for every font given in points (the whole theme)
        root.tk.call("tk", "scaling", dpi / 72.0)
    except Exception as _exc:
        crashlog.note(_exc, "gui.scaling")
    try:
        import tkinter.font as tkfont
        _font_probe = tkfont.nametofont("TkDefaultFont")
    except Exception:
        _font_probe = None
    return _scale


def text_width(text, padding=16, font=None):
    """Width in pixels needed to show ``text``, DPI-aware.

    Falls back to a font-metric estimate when Tk cannot measure (headless tests,
    the fake tkinter used by the GUI smoke).
    """
    probe = font or _font_probe
    if probe is not None:
        try:
            return int(probe.measure(str(text))) + scaled(padding)
        except Exception as _exc:
            crashlog.note(_exc, "gui.scaling")
    return scaled(len(str(text)) * 7 + padding)


def line_height(font=None):
    """Pixels one line of text takes, DPI-aware (the default font when none is given).

    Falls back to an estimate when Tk cannot measure, like ``text_width``.
    """
    probe = font or _font_probe
    if probe is not None:
        try:
            return int(probe.metrics("linespace"))
        except Exception as _exc:
            crashlog.note(_exc, "gui.scaling")
    return scaled(16)


# The padding the theme gives a cell and a heading, on each side (``Treeview.Cell`` in
# ``theme.py``). ttk had none, and a number standing on its column's right edge touched
# the word that began the next column.
CELL_SIDE = 6


def column_width(header, min_chars=0, padding=16 + 2 * CELL_SIDE):
    """Treeview column width: fits the header, never below ``min_chars``."""
    return max(text_width(header, padding), scaled(min_chars * 7 + padding))


# A treeview cell shows its text whole from about 4 px wider than the text at 100 %
# (6 at 150 %) - MEASURED 2026-10-27 on real Tk, the clam theme: the text starts that
# far in, and nothing is kept on its right. 8 leaves room for a glyph whose ink
# reaches past its advance. The theme's own padding comes on top of that on Tk 8.6
# (measured 2026-12-22: 17/16 px of a 12 px padding there, 13/12 on Tk 9).
CELL_PAD = 8 + 2 * CELL_SIDE


def cell_width(text, font=None):
    """Width a table column needs to show ``text`` whole in one of its cells."""
    return text_width(text, CELL_PAD, font)


def initial_geometry(screen_w, screen_h, want=FIRST_RUN, scale=None):
    """Startup window geometry, clamped to the screen and centred.

    Returns ``(width, height, x, y)``. The old code hard-coded ``680x900``,
    which does not fit on a 1366x768 laptop - the bottom bar (START/STOP) and
    the log ended up under the taskbar.
    """
    factor = _scale if scale is None else float(scale)
    max_w = max(320, int(screen_w) - CHROME_W)
    max_h = max(320, int(screen_h) - CHROME_H)
    w = min(int(round(want[0] * factor)), max_w)
    h = min(int(round(want[1] * factor)), max_h)
    x = max(0, (int(screen_w) - w) // 2)
    y = max(0, (int(screen_h) - h) // 3)      # slightly above centre reads better
    return w, h, x, y


def min_window_size(scale=None, screen_w=None, screen_h=None):
    """Smallest usable window: as wide as it opens, and never larger than it opens.

    The width is capped by the screen exactly the way ``initial_geometry`` caps it,
    so on every screen the two are one number. Capped by the smallest supported
    screen instead, a 1920 or 3840 px wide screen at 175% or more opened the window
    wider than 1326 px and still let it be squeezed to 1326 - a width the render
    check never measured. The height keeps the smallest screen's cap on bigger
    screens (a shorter window scrolls, so there is nothing to gain from forbidding
    it) and goes lower on a screen smaller than that, where the window opens lower.
    Without a screen both caps are the smallest supported one.
    """
    factor = _scale if scale is None else float(scale)
    w = int(round(FIRST_RUN[0] * factor))
    h = int(round(MIN_H * factor))
    room_w = MIN_SUPPORTED[0] if screen_w is None else int(screen_w)
    room_h = MIN_SUPPORTED[1]
    if screen_h is not None:
        room_h = min(room_h, int(screen_h))
    return (min(w, max(320, room_w - CHROME_W)),
            min(h, max(320, room_h - CHROME_H)))


def max_window_size(screen_w, screen_h, want=(1280, 1000), scale=None):
    """Largest window we allow.

    BOTH dimensions are capped, not just the width: stretched vertically the form
    stops growing and the page simply gains a slab of empty background under it
    (the log strip has a fixed height), which looks broken rather than roomy.
    The maximise button is removed as well - see ``theme.disable_maximize``.

    The cap is always clamped to the screen, so it can never exceed what fits.
    """
    factor = _scale if scale is None else float(scale)
    w = min(int(round(want[0] * factor)), max(320, int(screen_w) - CHROME_W))
    h = min(int(round(want[1] * factor)), max(320, int(screen_h) - CHROME_H))
    return (w, h)


def geometry_fits(geometry, screen_w, screen_h, bounds_at=None):
    """True when a saved ``WxH+X+Y`` string still describes a reachable window.

    A geometry restored from ``ui.json`` must be re-validated: the user may have
    unplugged the 4K monitor it was saved on, and a window put back where nobody
    can reach it is worse than a window in the middle of the screen.

    ``bounds_at(x, y)`` says which monitor that spot is on and hands back its work
    area (``winenv.monitor_work_area``). Without it the check falls back to the
    primary screen, which is the only display Tk itself can describe - and that
    fallback is why a window MOVED TO A SECOND MONITOR came back on the first one
    at the next start: ``x`` was simply larger than the primary monitor's width,
    so a perfectly good geometry was thrown away as "off screen". The unplugged
    case still works, and for the same reason it always did: the nearest monitor
    is then the primary one, and the numbers below say no.

    Asking about the window's own top-left CORNER is deliberate. The nearest
    monitor rule makes the off-screen slack below work by itself, and a window
    straddling two monitors keeps being judged by the monitor its corner is on,
    which is the verdict it got before this argument existed - a fix here must not
    invent a new way to lose a window.

    One consequence said out loud: the SIZE is measured against the work area too,
    which is slightly stricter than the whole monitor. With the taskbar at the
    bottom - where it is by default, and where it costs height only - nothing our
    own UI can produce reaches that edge, because ``max_window_size`` already caps
    a window below it. A taskbar down the SIDE of the screen makes the work area
    narrower than the cap, and a window within about thirty pixels of it would be
    re-centred at the next start instead of being restored. That is a remembered
    size lost, not a window lost, and it buys the case that matters: a window on a
    monitor LARGER than the primary one, which the old check rejected outright.
    """
    parsed = _parse_geometry(geometry)
    if parsed is None:
        return False
    w, h, x, y = parsed
    left, top, right, bottom = _monitor_of(x, y, screen_w, screen_h, bounds_at)
    if w < 320 or h < 320 or w > right - left or h > bottom - top:
        return False
    # allow a little off-screen slack, but the title bar must stay reachable
    return left - 20 <= x <= right - 100 and top <= y <= bottom - 60


def restored_geometry(saved, minimum, screen_w, screen_h, bounds_at=None):
    """The ``WxH+X+Y`` the main window opens with: the one saved, grown to
    ``minimum`` (``grown_to``) while it still describes a reachable window
    (``geometry_fits``), else the first-run size, centred.

    The saved geometry is judged BEFORE it grows as well. Growing moves the corner
    onto the monitor nearest to it, so a narrow window saved on a monitor that has
    since been unplugged came back pulled onto the edge of the one left, instead of
    in the centre of the screen."""
    if geometry_fits(saved, screen_w, screen_h, bounds_at):
        grown = grown_to(saved, *minimum, screen_w, screen_h, bounds_at)
        if geometry_fits(grown, screen_w, screen_h, bounds_at):
            return grown
    w, h, x, y = initial_geometry(screen_w, screen_h)
    return f"{w}x{h}+{x}+{y}"


def grown_to(geometry, min_w, min_h, screen_w, screen_h, bounds_at=None):
    """A saved ``WxH+X+Y`` no smaller than the window's minimum, still on its monitor.

    Tk grows a window restored below its ``minsize`` by itself (measured 2026-10-27
    on Windows and Linux: a saved 760x920 under a 960 minimum opens 960 wide), but it
    grows it to the RIGHT, so a window an older version saved against the right edge
    of its monitor opened with 200 px past that edge. The size is grown here instead,
    and the corner moved left (or up) by as much as the growth would push the window
    past its monitor, never past the monitor's left (top) edge. A window that already
    has the minimum, and anything that is not a geometry, come back unchanged:
    ``geometry_fits`` judges them as it always did.
    """
    parsed = _parse_geometry(geometry)
    if parsed is None:
        return geometry
    w, h, x, y = parsed
    if w >= min_w and h >= min_h:
        return geometry
    left, top, right, bottom = _monitor_of(x, y, screen_w, screen_h, bounds_at)
    w, h = max(w, int(min_w)), max(h, int(min_h))
    if x + w > right:
        x = max(left, right - w)
    if y + h > bottom:
        y = max(top, bottom - h)
    return f"{w}x{h}+{x}+{y}"


def _parse_geometry(geometry):
    """``(w, h, x, y)`` of a ``WxH+X+Y`` string, or ``None`` for anything else."""
    try:
        size, _, rest = str(geometry).partition("+")
        w_s, _, h_s = size.partition("x")
        w, h = int(w_s), int(h_s)
    except (TypeError, ValueError):
        return None
    parts = rest.split("+")
    try:
        # Tk writes a negative coordinate as "+-1882", so splitting on "+" leaves
        # the sign on the number - a monitor left of the primary one survives the
        # round trip through ui.json.
        x, y = (int(parts[0]), int(parts[1])) if len(parts) >= 2 else (0, 0)
    except ValueError:
        return None
    return w, h, x, y


def _monitor_of(x, y, screen_w, screen_h, bounds_at):
    """The work area a window's corner at ``(x, y)`` is judged by: the monitor
    ``bounds_at`` names for it, else the primary screen."""
    if bounds_at is not None:
        area = bounds_at(x, y)
        if area is not None:
            return tuple(int(edge) for edge in area)
    return 0, 0, int(screen_w), int(screen_h)


def centred_in(bounds, width, height):
    """Top-left corner for a ``width`` x ``height`` window centred in ``bounds``.

    Slightly above centre, like ``initial_geometry`` - the same reason, it reads
    better - and expressed as a rectangle so a window can be centred on the
    monitor the application is actually on rather than on the primary one.
    """
    left, top, right, bottom = (int(edge) for edge in bounds)
    x = left + max(0, ((right - left) - int(width)) // 2)
    y = top + max(0, ((bottom - top) - int(height)) // 3)
    return x, y


# -- pure geometry helpers used by the tooltip and the chart ------------------ #
def tooltip_position(x, y, widget_h, tip_w, tip_h, bounds, margin=6):
    """Where to put a tooltip bubble so it stays on the monitor it belongs to.

    ``bounds`` is the rectangle the bubble has to stay inside, ``(left, top,
    right, bottom)`` in screen coordinates - normally the work area of the
    monitor showing the widget (``winenv.monitor_work_area``).

    It takes a RECTANGLE and not a width/height pair because a rectangle is the
    only shape that can express a second monitor. ``(0, 0, screen_w, screen_h)``
    is the primary monitor and nothing else, so clamping to it moved the bubble
    back onto the primary monitor whenever the window was on another one - the
    2026-08-26 report. ``left`` and ``top`` are NEGATIVE for a monitor placed
    left of, or above, the primary one; nothing here may assume they are zero.

    The other reason this function exists is older: the first version always put
    the bubble below the widget, so hovering anything near the bottom edge pushed
    it off the display.
    """
    left, top, right, bottom = (int(edge) for edge in bounds)
    px = x + scaled(18)
    py = y + widget_h + margin
    if py + tip_h > bottom - margin:            # no room below -> flip above
        py = y - tip_h - margin
    if py < top + margin:                       # nor above -> clamp
        py = top + margin
    if px + tip_w > right - margin:
        px = max(left + margin, right - tip_w - margin)
    if px < left + margin:
        px = left + margin
    return int(px), int(py)


def pinned_position(saved, width, height, bounds, margin=8):
    """Where the always-on-top session window goes: where it was left, else the top
    centre of the monitor (where issue #311 asked for a countdown).

    ``saved`` is the ``[x, y]`` remembered in ui.json, or anything else for "none".
    ``bounds`` is a monitor's work area, ``(left, top, right, bottom)``, as
    ``tooltip_position`` takes it - normally the monitor nearest the saved corner,
    so a window left on a monitor that has since been unplugged is pulled whole onto
    the one that is left instead of coming back where nobody can reach it."""
    left, top, right, bottom = (int(edge) for edge in bounds)
    try:
        if not isinstance(saved, (list, tuple)) or len(saved) != 2:
            raise TypeError(saved)
        x, y = (int(v) for v in saved)
    except (TypeError, ValueError, OverflowError):   # OverflowError: an Infinity in ui.json
        x, y = left + (right - left - width) // 2, top + scaled(margin)
    x = max(left, min(x, right - width))
    y = max(top, min(y, bottom - height))
    return int(x), int(y)


def chart_geometry(width, height):
    """Plot area for a canvas of the given size (DPI-aware margins).

    The margins are what they are for a reason:

    * ``mt`` reserves a row ABOVE the plot for the "KB/s" caption. It used to be
      drawn at the same height as the topmost axis value, on top of it - which is
      how "2000" and "KB/s" ended up rendered over each other as "KB/2000".
    * ``mb`` reserves a row BELOW the plot for the time labels, which were drawn
      4 px from the canvas edge and clipped in half.
    """
    ml, mr, mt, mb = scaled(52), scaled(16), scaled(24), scaled(30)
    w = max(1, int(width))
    h = max(1, int(height))
    return dict(ml=ml, mr=mr, mt=mt, mb=mb, w=w, h=h,
                pw=max(1, w - ml - mr), ph=max(1, h - mt - mb))
