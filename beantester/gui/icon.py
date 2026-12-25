"""Window icon: takes it from ``bean.ico`` / ``bean.png`` or draws it itself."""
import base64
import math
import os
import struct
import sys
import zlib
import tkinter as tk
from tkinter import ttk

from ..paths import resource_path
from .. import crashlog
from .scaling import scaled

# The icon in few numbers, 0 to 1 across, for a program whose picture files are gone:
# the circles that make the bean, where the waves come from, their radii and half
# their width, and the two lost packets. The generator of the pictures prints them.
_BEAN = ((0.363, 0.762, 0.113), (0.393, 0.722, 0.111), (0.432, 0.692, 0.111),
         (0.478, 0.674, 0.113), (0.528, 0.668, 0.116), (0.577, 0.676, 0.121),
         (0.622, 0.698, 0.128))
_SOURCE, _NEAR, _FAR, _HALF_WIDTH = (0.500, 0.786), 0.400, 0.610, 0.041
_LOST, _LOST_RADIUS = ((0.698, 0.209), (0.903, 0.328)), 0.048

# Windows' large icon at 100% scaling, and its small one.
_BIG, _SMALL = 32, 16


def _dot_colour(x, y, dcx, dcy, dr):
    """The recording dot's colour at pixel ``(x, y)``, or None outside it."""
    d = ((x - dcx) / dr) ** 2 + ((y - dcy) / dr) ** 2
    if d > 1.0:
        return None
    return "#8a1010" if d > 0.62 else "#e53935"     # ring + fill


def _runs(cells):
    """``[(x, colour or None), ...]`` -> ``[(x0, [colour, ...]), ...]``, one per
    unbroken stretch of coloured pixels."""
    runs = []
    for x, colour in cells:
        if colour is None:
            continue
        if runs and runs[-1][0] + len(runs[-1][1]) == x:
            runs[-1][1].append(colour)
        else:
            runs.append((x, [colour]))
    return runs


def _put_rows(img, columns, rows, colour_at):
    """Paint ``colour_at(x, y)`` over a box, one ``put`` per stretch of a row.

    It was one ``put`` per PIXEL - for a 256 px picture ~8 000 Tk calls, **265-311 ms**
    of the window's start on real Tk (2026-10-03, performance review W-D6), against
    6.4 ms with every pixel identical.
    """
    for y in rows:
        for x0, colours in _runs([(x, colour_at(x, y)) for x in columns]):
            img.put("{%s}" % " ".join(colours), to=(x0, y))


def _put_dot(img, size):
    """Stamp a red "recording" dot in the lower-right corner of ``img``.

    Pure ``PhotoImage.put`` (no PIL): signals a live capture at a glance and
    stays visible even at 16 px taskbar size. The corner is where the drawing is
    empty, so the dot covers only the edge of the bean.
    """
    dcx, dcy = size * 0.82, size * 0.82
    dr = max(2.0, size * 0.17)
    columns = range(max(0, int(dcx - dr)), min(size, int(dcx + dr) + 2))
    rows = range(max(0, int(dcy - dr)), min(size, int(dcy + dr) + 2))
    _put_rows(img, columns, rows, lambda x, y: _dot_colour(x, y, dcx, dcy, dr))


def _icon_colour(x, y):
    """The icon's colour at a point of a 1 by 1 square, or None beside the drawing."""
    if any(math.hypot(x - cx, y - cy) <= r for cx, cy, r in _BEAN):
        return "#68be42"
    if any(math.hypot(x - cx, y - cy) <= _LOST_RADIUS for cx, cy in _LOST):
        return "#ffb655"
    right, up = x - _SOURCE[0], _SOURCE[1] - y
    away = math.hypot(right, up)
    if up < abs(right):                 # the waves fill the quarter above their source
        return None
    on_far = right <= 0 and abs(away - _FAR) <= _HALF_WIDTH     # its other half got lost
    return "#4f9dfe" if on_far or abs(away - _NEAR) <= _HALF_WIDTH else None


def make_bean_icon(size=64, active=False):
    """Draw the icon as a PhotoImage (fallback when the picture files are missing).

    ``active=True`` adds the red recording dot used while a capture is running.
    """
    img = tk.PhotoImage(width=size, height=size)
    _put_rows(img, range(size), range(size),
              lambda x, y: _icon_colour((x + 0.5) / size, (y + 0.5) / size))
    if active:
        _put_dot(img, size)
    return img


def _running_variant(idle, size=64):
    """Running-state icon: the idle image with a red dot stamped on a copy.

    Copying keeps the picture's own artwork; if the copy is not possible we fall
    back to drawing the icon ourselves with the dot.
    """
    try:
        w = idle.width() or size
        h = idle.height() or size
        dst = tk.PhotoImage(width=w, height=h)
        dst.tk.call(dst, "copy", str(idle))
        _put_dot(dst, min(w, h))
        return dst
    except Exception as _exc:
        crashlog.note(_exc, "gui.icon")
        return make_bean_icon(size, active=True)


def _rgba_png(size, rgba):
    """Encode a ``size``x``size`` RGBA byte buffer as PNG bytes (stdlib only)."""
    def chunk(tag, data):
        body = tag + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xffffffff))
    raw = b"".join(b"\x00" + rgba[y * size * 4:(y + 1) * size * 4]
                   for y in range(size))
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9))
            + chunk(b"IEND", b""))


def _gear_covers(px, py, c, r_hole, r_body, r_out, tooth_half, step):
    """True when supersample point ``(px, py)`` falls on the gear shape."""
    dx, dy = px - c, py - c
    r = math.hypot(dx, dy)
    if r <= r_hole or r > r_out:
        return False
    if r <= r_body:
        return True                     # solid ring body
    ang = math.atan2(dy, dx) % step     # between body and tips: tooth sector only
    return min(ang, step - ang) <= tooth_half


def _make_gear_icon_put(size, color, teeth):
    """Legacy aliased gear (single ``PhotoImage.put`` per pixel), kept as a
    fallback for a Tk build without PNG support (or the test tkinter stub)."""
    img = tk.PhotoImage(width=size, height=size)
    c = (size - 1) / 2.0
    r_out, r_body, r_hole = size * 0.46, size * 0.34, size * 0.16
    tooth_half = (math.pi / teeth) * 0.55
    step = 2.0 * math.pi / teeth
    for y in range(size):
        for x in range(size):
            if _gear_covers(x, y, c, r_hole, r_body, r_out, tooth_half, step):
                img.put(color, to=(x, y))
    return img


def make_gear_icon(size, color, teeth=8, _ss=4):
    """Draw an anti-aliased settings gear as a transparent PhotoImage in ``color``.

    Supersampled ``_ss``x and emitted as an RGBA PNG (stdlib ``zlib``/``struct``,
    no PIL), so edge pixels carry partial alpha and the teeth stay crisp on ANY
    button background - the old per-pixel ``put`` had no alpha and rasterised
    jagged teeth at header size. ``size`` is already DPI-scaled (convention 12).
    Falls back to the aliased routine if the Tk build cannot read PNG data.
    """
    size = max(8, int(size))
    try:
        r, g, b = (int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16))
    except (ValueError, IndexError):
        r = g = b = 0xE4                 # sensible light-grey if colour is odd
    ss = max(1, int(_ss))
    span = size * ss
    c = (span - 1) / 2.0
    r_out, r_body, r_hole = span * 0.47, span * 0.33, span * 0.17
    tooth_half = (math.pi / teeth) * 0.5
    step = 2.0 * math.pi / teeth
    area = ss * ss
    buf = bytearray(size * size * 4)
    for oy in range(size):
        base_y = oy * ss
        for ox in range(size):
            base_x = ox * ss
            cov = 0
            for sy in range(ss):
                yy = base_y + sy
                for sx in range(ss):
                    if _gear_covers(base_x + sx, yy, c, r_hole, r_body, r_out,
                                    tooth_half, step):
                        cov += 1
            if cov:
                i = (oy * size + ox) * 4
                buf[i], buf[i + 1], buf[i + 2] = r, g, b
                buf[i + 3] = (255 * cov) // area
    try:
        return tk.PhotoImage(data=base64.b64encode(_rgba_png(size, bytes(buf))),
                             format="png")
    except tk.TclError:
        return _make_gear_icon_put(size, color, teeth)


def make_columns_icon(size, color):
    """Three upright bars: the button that chooses a table's columns.

    Whole pixels, no smoothing: at a dozen pixels an upright line is either sharp or
    grey. None when Tk cannot draw it, and the button is then an empty one with a tip.
    """
    size = max(8, int(size))
    bar = max(2, size // 5)
    step = bar + max(1, (size - 3 * bar) // 2)
    try:
        image = tk.PhotoImage(width=2 * step + bar, height=size)
        for k in range(3):
            image.put(color, to=(k * step, 0, k * step + bar, size))
        return image
    except Exception as _exc:
        crashlog.note(_exc, "gui.icon")
        return None


def gear_button(parent, color, size, text, command):
    """The header's button to the Settings window: the gear, or ``text`` when no
    image can be drawn.

    The image is held on the button, whose object lives in its parent's
    ``children`` as long as the widget does: dropped, Tk frees the image and the
    button goes blank."""
    image = None
    try:
        image = make_gear_icon(size, color)
    except Exception as _exc:
        crashlog.note(_exc, "gui.icon")
    if image is None:
        button = ttk.Button(parent, text=text, command=command)
    else:
        button = ttk.Button(parent, style="Gear.TButton", image=image, command=command)
    button._bnt_image = image
    return button


def _ico_frames(path):
    """The pictures inside an ``.ico`` as ``{side: PNG bytes}``.

    Only the ones stored as PNG, the kind Tk can read; ours all are. A file cut short
    raises: it is damaged, and the caller says so."""
    with open(path, "rb") as f:
        data = f.read()
    _reserved, _kind, count = struct.unpack_from("<HHH", data)
    frames = {}
    for i in range(count):
        side, *_rest, length, at = struct.unpack_from("<BBBBHHII", data, 6 + 16 * i)
        picture = data[at:at + length]
        if not length or len(picture) != length:
            raise ValueError("%s ends before its picture %d of %d" % (os.path.basename(path), i + 1, count))
        if picture.startswith(b"\x89PNG"):
            frames[side or 256] = picture       # one byte cannot say 256, so it says 0
    return frames


def _fitting(sides, big):
    """Which frames to give Tk on a screen whose large icons are ``big`` pixels.

    Measured on Windows (Tk 9.0.5, 2026-12-25): the title bar gets a frame of exactly
    16 px and the taskbar one of exactly 32, and either gets the FIRST frame when its
    own is not in the list. So at 100% scaling both go in, and at any other only the
    large one: the title bar shows it at half size, which is sharp. Left to choose,
    Tk took the 16 px frame at 150% and Windows stretched it into a blur.
    """
    if big == _BIG and _SMALL in sides and _BIG in sides:
        return [_SMALL, _BIG]
    return [min((side for side in sides if side >= big), default=max(sides))]


def _pictures():
    """The resting icon as Tk images, in the sizes this screen asks for.

    Elsewhere than on Windows one large picture does: the desktop scales it itself."""
    ico, png = resource_path("bean.ico"), resource_path("bean.png")
    if sys.platform.startswith("win") and os.path.exists(ico):
        frames = _ico_frames(ico)
        if frames:
            return [tk.PhotoImage(data=base64.b64encode(frames[side]), format="png")
                    for side in _fitting(frames, scaled(_BIG))]
    return [tk.PhotoImage(file=png) if os.path.exists(png) else make_bean_icon(64)]


def apply_window_icon(root):
    """Set the window icon; return ``(idle, running)``, each a list of PhotoImages.

    Both are returned so the caller keeps a reference (else Tk garbage-collects
    them) and can swap to the running variant while a capture is live. A damaged
    picture file means a drawn icon, not a window that does not open.
    """
    for make in (_pictures, lambda: [make_bean_icon(64)]):
        try:
            idle = make()
            running = [_running_variant(picture) for picture in idle]
        except Exception as _exc:
            crashlog.note(_exc, "gui.icon")
            continue
        show_icon(root, idle)
        return idle, running
    return None, None


def show_icon(window, pictures):
    """Put one of ``apply_window_icon``'s two icons on ``window`` and on windows opened
    later; False when there is none or Tk refuses.

    Both calls are needed. ``iconphoto(True, ...)`` is Tk's ``-default``: the icon for
    toplevels created FROM NOW ON, and a window that has an icon of its own keeps it.
    With that call alone the recording dot showed on the next dialog opened and never
    on the title bar or the taskbar, which is how the bug was spotted.
    """
    if not pictures:
        return False
    try:
        window.iconphoto(True, *pictures)
        window.iconphoto(False, *pictures)
        return True
    except Exception as _exc:
        crashlog.note(_exc, "gui.icon")
        return False
