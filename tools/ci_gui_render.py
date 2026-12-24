#!/usr/bin/env python3
"""Headed GUI render check on real Tk (CI, under a virtual display).

The fake-tk smoke (smoke_gui.py) cannot see truncation or DPI/layout breakage: it
records geometry calls but never lays anything out with real font metrics. This
script builds the REAL App at the minimum supported resolution (1366x768) in every
shipped language, visits every page AND every sub-tab of a page that has them,
opens every registered window, and fails if any BUTTON is clipped (rendered
narrower than it asks for). That is the "Wesprzyj
projekt" -> "Wesp" class of regression: it only appears with real fonts and the
longer Polish strings, so example-based tests stay green while the UI is broken.
It fails as well if a notebook's row of TABS asks for more width than the notebook
has: ttk then squeezes every tab and cuts its label, and a tab is not a widget, so
the button walk never sees one (``tab_row_width``).

Truncated wrapping labels (long About-box prose) are reported for the human but do
NOT fail the run - they legitimately wrap when given less width.

A language whose glyphs are missing on this machine is BUILT and opened but not
measured, and says so: without a font Tk draws the same box for every character,
and a box has a width that sails through any clipping test. Linux runners carry
no CJK font unless one is installed, so a Chinese pass here would otherwise be a
green nobody earned.

It also measures the virtual table on its own (``--tables``): every row reachable,
the widget's own view never moved, a selection kept across a scroll - pixel facts
the fake Tk of the test suite cannot show. And the small dialogs' keyboard
(``--dialogs``): where the focus lands when one opens, and that Enter presses the
button the keyboard is on - focus and key delivery, which the fake Tk has neither of.

Usage:
    python tools/ci_gui_render.py            # all discovered languages, tables, dialogs
    python tools/ci_gui_render.py --lang pl  # one language
    python tools/ci_gui_render.py --tables   # the table viewport only
    python tools/ci_gui_render.py --dialogs  # the dialogs' keyboard only

Needs a display. In CI:
    xvfb-run -a --server-args="-screen 0 1366x768x24" python tools/ci_gui_render.py

Set BEAN_NO_ELEVATE=1 so the app never tries to elevate.
"""
import os
import sys

os.environ.setdefault("BEAN_NO_ELEVATE", "1")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    sys.stdout.reconfigure(encoding="utf-8",         # type: ignore[union-attr]
                           errors="replace")
    sys.stderr.reconfigure(encoding="utf-8",         # type: ignore[union-attr]
                           errors="replace")
except (AttributeError, ValueError):
    pass

import atexit                                        # noqa: E402
import shutil                                        # noqa: E402
import subprocess                                    # noqa: E402
import tempfile                                      # noqa: E402
import time                                          # noqa: E402
from collections.abc import Callable, Iterator       # noqa: E402

from font_coverage import system_can_draw            # noqa: E402
import tkinter as tk                                 # noqa: E402
import tkinter.font as tkfont                        # noqa: E402
from tkinter import ttk                              # noqa: E402

import beantester.gui.profiles as _profiles          # noqa: E402
import beantester.gui.ui_state as _ui_state          # noqa: E402

# Run against EMPTY user state. Reading the developer's own bean_network_tester_ui.json
# made this check a liar: the file remembers a language, so the "en" pass rendered
# whatever language the last real run had left behind - and a saved window geometry
# would have hidden exactly the clipping we are here to find.
_TMP = tempfile.mkdtemp()
# Every pass (each language, --tables, --dialogs) is a process of its own and makes
# one of these, so without this a render run left five behind.
atexit.register(shutil.rmtree, _TMP, ignore_errors=True)
_ui_state.UiStateStore.__init__.__defaults__ = (os.path.join(_TMP, "ui.json"),)
_profiles.ProfileStore.__init__.__defaults__ = (os.path.join(_TMP, "profiles.json"),)

import bean_network_tester as n                      # noqa: E402
from beantester import winenv                        # noqa: E402
from beantester.gui import scaling, theme            # noqa: E402
from beantester.gui.pages import PAGES               # noqa: E402
from beantester.gui.widgets.sortable_tree import SortableTree  # noqa: E402
from beantester.gui.windows import WINDOWS           # noqa: E402
from beantester.nettools import devices              # noqa: E402

# The box of networks on Tools > Devices is as wide as this computer's longest one, so the
# verdict moved with the machine: two buttons cut on the runner fitted elsewhere (2026-12-24).
# Every machine gets the long name Windows itself gives the card of its Linux subsystem.
_LONG_NETWORK = devices.Network("vEthernet (WSL (Hyper-V firewall))", 7, "192.168.48.1", "",
                                "192.168.48.0/20", "", True)
devices.networks = lambda snapshot=None: (_LONG_NETWORK,)

GEOMETRY = "1366x768"
# 🔴 Checkbuttons are in here as of 2026-08-20, and they were the obvious gap:
# a checkbox is a label that cannot wrap, so it clips exactly like a button, and
# the two longest ones in the program sit side by side in one card. The class was
# simply never listed - the guard was written for the "Wesprzyj projekt" -> "Wesp"
# report, and that was a TButton.
BUTTON_CLASSES = ("TButton", "Button", "TCheckbutton", "Checkbutton")
LABEL_CLASSES = ("TLabel", "Label")
TOL = 1                                               # px slack against rounding


def _walk(widget):
    yield widget
    for child in widget.winfo_children():
        yield from _walk(child)


def _text(widget):
    try:
        return str(widget.cget("text")) if "text" in widget.keys() else ""
    except tk.TclError:
        return ""


def _clip(widget):
    """Return (req, got) when the widget is rendered narrower than it asks for."""
    try:
        got, req = widget.winfo_width(), widget.winfo_reqwidth()
    except tk.TclError:
        return None
    if got <= 1 or got >= req - TOL:
        return None
    return req, got


def _wraps(widget):
    """True when the label is allowed to wrap (a wraplength is set)."""
    try:
        return int(str(widget.cget("wraplength")) or 0) > 0
    except (tk.TclError, ValueError):
        return False


def _scan(root, styles=None):
    """Clipped widgets, split into the three kinds that mean different things.

    ``cut`` is the damaging one: a label with no wraplength that does not fit is
    TRUNCATED on screen - there is nowhere for the rest of the sentence to go.
    That is what happened to the About window's licence and privacy lines, and it
    went unnoticed for as long as every clipped label was filed under "it wraps,
    probably". A label that does wrap is still reported, but only as a note.
    """
    buttons, labels, cut = [], [], []
    for widget in _walk(root):
        try:
            if not widget.winfo_ismapped():
                continue
            cls = widget.winfo_class()
        except tk.TclError:
            continue
        # Collect the styles actually on screen, so the focus-vs-hover check below
        # needs no hand-kept list: a new styled control is covered the day it ships.
        if styles is not None:
            name = _style_of(widget)
            if name:
                styles.add(name)
        is_button = cls in BUTTON_CLASSES
        if not is_button and cls not in LABEL_CLASSES:
            continue
        text = _text(widget).strip()
        if not text or "\n" in text:            # multi-line text wraps by design
            continue
        clip = _clip(widget)
        if not clip:
            continue
        req, got = clip
        if is_button:
            buttons.append((text, req, got))
        elif _wraps(widget):
            labels.append((text, req, got))
        else:
            cut.append((text, req, got))
    return buttons, labels, cut


# -- the tab rows -------------------------------------------------------------- #
# A notebook TAB is not a widget: it is an element the notebook draws, so the walk
# in `_scan` never meets one. When a row of tabs asks for more width than its
# notebook has, ttk squeezes EVERY tab in proportion and cuts each label - measured
# 2026-10-26: the seven Tools sub-tabs in Polish on Linux asked 762 px of 728 ("Zdrowie
# TCI", "Czy port woln"), and at the old 620 px window minimum every language but
# Chinese was cut, Windows included. This check saw none of it.
#
# What a row asks for is Tk's own arithmetic, read off a TWIN: a bare notebook in the
# same style, with the same labels and the same tab selected (it is the bold one) and
# pages one pixel wide, so its requested width is the tab row and nothing else. The
# text widths plus the style's padding come out 4 px a tab short, on Tk 8.6 and 9.0
# alike: clam's tab element draws a border no style option reaches.
def tab_row_width(notebook):
    """The width ``notebook``'s row of tabs asks for, as Tk computes it."""
    twin = ttk.Notebook(notebook.winfo_toplevel(),
                        style=str(notebook.cget("style")) or "TNotebook")
    try:
        for index in range(notebook.index("end")):
            twin.add(ttk.Frame(twin, width=1, height=1),
                     text=notebook.tab(index, "text"))
        if notebook.select():
            twin.select(notebook.index(notebook.select()))
        twin.update_idletasks()
        return twin.winfo_reqwidth()
    finally:
        twin.destroy()


def _squeezed_tabs(root):
    """Every notebook on screen whose row of tabs does not fit: (labels, req, got)."""
    found = []
    for widget in _walk(root):
        try:
            if widget.winfo_class() != "TNotebook" or not widget.winfo_ismapped():
                continue
            req, got = tab_row_width(widget), widget.winfo_width()
            labels = tuple(str(widget.tab(i, "text")) for i in range(widget.index("end")))
        except tk.TclError:
            continue
        if got > 1 and req > got + TOL:
            found.append((labels, req, got))
    return found


def _tab_check_can_fail(root):
    """What is wrong with the tab check itself, measured on a row made to fail.

    A guard that cannot go red proves nothing: the same row of tabs in a window too
    narrow for it must be reported, and in a window wide enough it must not.
    """
    window = tk.Toplevel(root)
    try:
        notebook = ttk.Notebook(window)
        for number in range(4):
            notebook.add(ttk.Frame(notebook), text=f"A tab label {number} that is long")
        notebook.pack(fill="both", expand=True)
        need = tab_row_width(notebook)
        problems = []
        for width, should_see in ((need // 2, True), (need + 40, False)):
            window.geometry(f"{width}x{scaling.scaled(80)}")
            window.update_idletasks()
            window.update()
            if bool(_squeezed_tabs(window)) != should_see:
                problems.append(f"the tab check {'missed' if should_see else 'invented'} "
                                f"a squeezed row at {width} px (it asks {need})")
        return problems
    finally:
        window.destroy()


# -- the tables that cannot scroll sideways ------------------------------------ #
# Such a table has nowhere to put a column past its right edge: Tk cuts it off,
# header and all. Measured 2026-10-27 on real Tk: TCP health's list asked 699 to 716
# px of a 691 px table at the old 760 px window, in every language, on Windows and
# on Linux, and nothing here looked at a table. Its columns are born at their
# natural width and only ever WIDENED to fill the table
# (``widgets.columns.fitted_widths``), so a row of columns wider than the table
# is one that did not fit at birth - and the one the person sees.
def _shown_columns(tree):
    """The columns ``tree`` draws: its ``displaycolumns``, or all of them for ``#all``."""
    shown = tree.cget("displaycolumns")
    shown = (shown,) if isinstance(shown, str) else tuple(shown)
    return tuple(tree.cget("columns")) if shown in ((), ("#all",)) else shown


def _cut_tables(root):
    """Every table on screen that cannot scroll sideways and whose columns run past
    its edge: (headers, the columns' width, the table's)."""
    found = []
    for widget in _walk(root):
        try:
            if widget.winfo_class() != "Treeview" or not widget.winfo_ismapped():
                continue
            if str(widget.cget("xscrollcommand")):
                continue                            # it scrolls: a wide row is reachable
            shown = _shown_columns(widget)
            need = sum(int(widget.column(column, "width")) for column in shown)
            got = widget.winfo_width()
            headers = tuple(str(widget.heading(column, "text")) for column in shown)
        except tk.TclError:
            continue
        if got > 1 and need > got + TOL:
            found.append((headers, need, got))
    return found


def _table_check_can_fail(root):
    """What is wrong with the table check itself, measured on a table made to fail:
    one too wide for its window must be reported, the same one in a window wide
    enough must not, and neither must a table that scrolls sideways."""
    window = tk.Toplevel(root)
    try:
        columns = ("a", "b", "c")
        tree = ttk.Treeview(window, columns=columns, show="headings")
        scrolling = ttk.Treeview(window, columns=columns, show="headings",
                                 xscrollcommand=lambda *_: None)
        for table in (tree, scrolling):
            for column in columns:
                table.heading(column, text=column)
                table.column(column, width=scaling.scaled(200), stretch=False)
            table.pack(fill="x")
        need = 3 * scaling.scaled(200)
        problems = []
        for width, should_see in ((need // 2, True), (need + 40, False)):
            window.geometry(f"{width}x{scaling.scaled(240)}")
            window.update_idletasks()
            window.update()
            seen = len(_cut_tables(window))
            if seen != (1 if should_see else 0):
                problems.append(f"the table check saw {seen} cut table(s) at {width} px, "
                                f"where {1 if should_see else 0} is cut (they ask {need})")
        return problems
    finally:
        window.destroy()


# -- what is placed rather than packed ----------------------------------------- #
# A widget put in with ``place`` takes its own width, and its parent cuts whatever
# lies past its edges - the button and label checks never see it, because the widget
# got all it asked for. Measured 2026-10-27: the TCP health list's empty note was
# 905 px in an 891 px table on Linux in Polish and lost letters on both sides. The
# tables' empty notes are the only placed widgets today.
def _overflowing_placed(root):
    """Every placed widget on screen that runs past its parent: (text, width, room)."""
    found = []
    for widget in _walk(root):
        try:
            if not widget.winfo_ismapped() or widget.winfo_manager() != "place":
                continue
            room = widget.nametowidget(widget.winfo_parent()).winfo_width()
            left, width = widget.winfo_x(), widget.winfo_width()
            text = _text(widget).strip()
        except tk.TclError:
            continue
        if room > 1 and (left < -TOL or left + width > room + TOL):
            found.append((text, width, room))
    return found


def _placed_check_can_fail(root):
    """What is wrong with the placed-widget check itself: a label placed in a frame
    too narrow for it must be reported, and the same label made short must not."""
    window = tk.Toplevel(root)
    try:
        frame = ttk.Frame(window, width=scaling.scaled(200), height=scaling.scaled(60))
        frame.pack()
        label = ttk.Label(frame, text="a placed label much wider than the frame it is in")
        label.place(relx=0.5, rely=0.5, anchor="center")
        problems = []
        for text, should_see in ((label.cget("text"), True), ("short", False)):
            label.config(text=text)
            window.update_idletasks()
            window.update()
            if bool(_overflowing_placed(window)) != should_see:
                problems.append(f"the placed-widget check {'missed' if should_see else 'invented'} "
                                f"a label past its frame ({text!r})")
        return problems
    finally:
        window.destroy()


def _say_cut(code, verdict, tables, placed):
    """The log lines for what runs past an edge it cannot scroll to."""
    for headers, req, got in tables:
        print(f"  [{code}] {verdict} TABLE - its last columns are past its edge, and it "
              f"cannot scroll there (columns {req} px, table {got}): "
              f"{', '.join(map(repr, headers))}")
    for text, width, room in placed:
        print(f"  [{code}] {verdict} PLACED WIDGET - wider than its parent, which cuts it "
              f"(width={width} room={room}): {text!r}")


PAINT_OPTIONS =("background", "foreground", "bordercolor", "lightcolor", "darkcolor")


def _declared_styles():
    """Every style name gui/theme.py configures or maps.

    Walking the widget tree only finds the styles that are on SCREEN, and some of
    the most important ones are not: "Stop.TButton" exists only while a capture
    runs, "Dirty.TButton" only while the form differs from the engine. Reading the
    names out of the theme covers them without a list to keep in step by hand.
    """
    import re

    from beantester.gui import theme
    try:
        with open(theme.__file__, encoding="utf-8") as handle:
            source = handle.read()
    except OSError:
        return set()
    return set(re.findall(r's\.(?:configure|map)\(\s*"([\w.]+)"', source))


def _style_of(widget):
    """The ttk style a widget actually draws with ("" for a plain tk widget)."""
    try:
        return str(widget.cget("style") or widget.winfo_class())
    except tk.TclError:
        return ""


def _focus_looks_like_hover(style, name):
    """Options this style paints identically for `focus` and for `active`.

    Hover is the fill, focus is the ring - a style that maps both states to the
    same colour makes "the mouse is here" and "the keyboard is here" the same
    picture, which is how a button that kept focus after its window closed ended
    up looking permanently hovered.
    """
    same = []
    for option in PAINT_OPTIONS:
        focus = hover = None
        try:
            spec = style.map(name, option)
        except tk.TclError:
            continue
        for entry in spec or ():
            states, value = tuple(entry[:-1]), str(entry[-1])
            if states == ("focus",):
                focus = value
            elif states == ("active",):
                hover = value
        if focus is not None and focus == hover:
            same.append(f"{option}={focus}")
    return same


def surfaces(app: n.App) -> Iterator[tuple[str, str | None]]:
    """Every page, and every sub-tab of a page that has them, from the registries.

    Yields ``(page_id, sub_id)``; ``sub_id`` is ``None`` for a page without a
    sub-notebook. Read from ``PAGES`` and each page's ``SUBPAGES`` rather than
    from a list kept here, so a new page or a new tab is measured the day it
    ships instead of the day somebody remembers this file.

    🔴 The sub-tabs are the reason this function exists. ``_scan`` skips
    unmapped widgets, and the widgets of an unselected ``ttk.Notebook`` tab ARE
    unmapped - measured on real Tk, 2026-09-21: a label on the hidden tab reads
    ``winfo_ismapped() == 0`` and flips only after ``select``. This script used
    to select the three pages by name and never a sub-tab, so the Session and
    Events tabs of the Statistics page were built, ticked and never measured: a
    button clipped there passed every run. Reproduced before the fix with a
    254 px button in a 60 px frame on the Events tab - "OK"; the same button on
    the Live tab (the one that happens to be selected) - "CLIPPED BUTTON".
    """
    for page_def in PAGES:
        page = app.pages.get(page_def.id)
        subs = [sub_id for sub_id, _label in (getattr(page, "SUBPAGES", None) or ())]
        if subs and callable(getattr(page, "select", None)):
            for sub_id in subs:
                yield page_def.id, sub_id
        else:
            yield page_def.id, None


def show(app: n.App, page_id: str, sub_id: str | None) -> None:
    """Put one surface from ``surfaces`` on screen."""
    app.select_page(page_id)
    if sub_id is not None:
        app.pages[page_id].select(sub_id)


def walk_surfaces(app: n.App, root: tk.Misc, scan: Callable[[], object]) -> list[str]:
    """Put every surface on screen in turn, let Tk lay it out, and ``scan`` it.

    Returns the names walked (``page`` or ``page/sub``) for the log. This is the
    production walk - ``check_language`` calls it and nothing else - so a test
    that drives it with a recording ``scan`` sees the order the real run uses.
    """
    walked = []
    for page_id, sub_id in surfaces(app):
        show(app, page_id, sub_id)
        root.update_idletasks()
        root.update()
        settled = settle(app, page_id, root)
        scan()
        name = page_id if sub_id is None else f"{page_id}/{sub_id}"
        walked.append(name if settled else f"{name} (still working when measured)")
    return walked


# How long a surface that fills itself from a worker may take before it is measured
# anyway - and named as such in the log. The Tools tab's diagnostics runs the
# environment checks off the UI thread (163 ms measured on a first run); this is
# the ceiling for a runner having a bad day, not an expected wait.
SETTLE_S = 10.0


def settle(app: n.App, page_id: str, root: tk.Misc, timeout_s: float = SETTLE_S) -> bool:
    """Wait until the surface on screen has taken in what its worker computed.

    ``walk_surfaces`` measured straight after ``show``, and a tab whose rows arrive
    from a thread was measured EMPTY - every label it would draw a moment later
    outside the check. A page that can be busy says so through ``pending()``,
    which also collects the answer itself: on the fake Tk of the tests no timer
    ever fires, so waiting for the panel's own poll would wait for ever there.
    True once settled; False when the time ran out and it is measured as it is.
    """
    pending = getattr(app.pages.get(page_id), "pending", None)
    if pending is None:
        return True
    deadline = time.monotonic() + timeout_s
    while pending():
        if time.monotonic() > deadline:
            return False
        root.update()
        time.sleep(0.02)
    root.update_idletasks()
    root.update()
    return True


def _cancel_afters(root):
    """Drop pending after() callbacks so teardown does not spew Tcl errors."""
    try:
        for aid in root.tk.eval("after info").split():
            try:
                root.after_cancel(aid)
            except tk.TclError:
                pass
    except tk.TclError:
        pass


def check_language(code):
    # Ask BEFORE building anything: the answer decides whether the numbers this
    # function prints are evidence or decoration.
    drawable = system_can_draw(code)
    if drawable is False:
        print(f"  [{code}] NOT MEASURED: no installed font covers this language, "
              f"so Tk draws the same box for every character. The App is still "
              f"built and every window still opened - a crash here would be real "
              f"- but the widths below are the box, not the text.")
    n.set_language(code)
    root = tk.Tk()
    root.geometry(GEOMETRY)
    app = n.App(root)
    root.update_idletasks()
    root.update()
    # The DPI Tk really got, printed beside the language: the awareness call in
    # main() says what was asked for, this says what the window was measured at.
    # On the Linux runner it reads 96 and stays 96; on a Windows machine it moves
    # with the display, so a clipping verdict without it is not comparable.
    print(f"  [{code}] window {root.winfo_width()}x{root.winfo_height()}, "
          f"DPI {round(root.winfo_fpixels('1i'))} (tk scaling "
          f"{float(root.tk.call('tk', 'scaling')):.2f})")
    # The face the tab rows were measured in: a runner has no Segoe UI, and which
    # font stands in for it decides how wide every label below is.
    face = tkfont.Font(root=root, font=ttk.Style(root).lookup("TNotebook.Tab", "font"))
    print(f"  [{code}] tab font {face.actual('family')} {face.actual('size')}")
    selftest = _tab_check_can_fail(root)
    selftest += _table_check_can_fail(root)
    selftest += _placed_check_can_fail(root)

    buttons, labels, cut, squeezed, tables, placed = [], [], [], [], [], []
    styles = _declared_styles()

    def scan():
        b, l, c = _scan(root, styles)
        buttons.extend(b)
        labels.extend(l)
        cut.extend(c)
        squeezed.extend(_squeezed_tabs(root))
        tables.extend(_cut_tables(root))
        placed.extend(_overflowing_placed(root))

    walked = walk_surfaces(app, root, scan)
    # Named in the log on purpose: a guard whose coverage nobody can see is a
    # guard whose gaps nobody finds (the sub-tabs above went unmeasured for as
    # long as nothing printed what had been looked at).
    print(f"  [{code}] walked: {', '.join(walked)}")
    if not any(w.winfo_class() == "TCombobox" and _LONG_NETWORK.adapter in str(w.tk.call(str(w), "get"))
               for w in _walk(root)):
        selftest.append("no box showed the long network name, so Tools > Devices was not measured with it")
    # EVERY registered window, not just About: a window nobody renders here is a
    # window whose clipping nobody finds until a user sends a screenshot.
    for window_id in sorted(WINDOWS):
        try:
            app.open_window(window_id)
            root.update_idletasks()
            root.update()
            scan()
            app.windows.close(window_id)
        except Exception as exc:                 # noqa: BLE001 - report, keep going
            print(f"  [{code}] could not open the {window_id!r} window: {exc}")

    style = ttk.Style(root)
    twins = [(name, same) for name in sorted(styles)
             for same in [_focus_looks_like_hover(style, name)] if same]

    buttons = sorted(set(buttons))
    labels = sorted(set(labels))
    cut = sorted(set(cut))
    # one row, once: the walk measures it with each of its tabs selected (the bold
    # one), and the widest of those is what the row needs
    widest = {}
    for row, req, got in squeezed:
        widest[row] = max(widest.get(row, (0, got)), (req, got))
    squeezed = sorted((row, req, got) for row, (req, got) in widest.items())
    tables = sorted(set(tables))
    placed = sorted(set(placed))
    for text, req, got in labels:
        print(f"  [{code}] note: label narrower than requested "
              f"(req={req} got={got}): {text!r}")
    # Without glyphs the widths describe a box, so they are reported and NOT
    # counted. The style check below is font-independent and still counts.
    verdict = "unmeasured" if drawable is False else "CUT"
    for text, req, got in cut:
        print(f"  [{code}] TRUNCATED LABEL - no wraplength, the text is {verdict} "
              f"(req={req} got={got}): {text!r}")
    for name, same in twins:
        print(f"  [{code}] FOCUS LOOKS LIKE HOVER in {name}: {', '.join(same)}")
    for text, req, got in buttons:
        print(f"  [{code}] {'unmeasured' if drawable is False else 'CLIPPED'} "
              f"BUTTON (req={req} got={got}): {text!r}")
    for row, req, got in squeezed:
        print(f"  [{code}] {'unmeasured' if drawable is False else 'SQUEEZED'} TAB ROW - "
              f"every label in it is cut (req={req} got={got}): {', '.join(map(repr, row))}")
    _say_cut(code, "unmeasured" if drawable is False else "CUT", tables, placed)
    for problem in selftest:
        print(f"  [{code}] CHECK BROKEN: {problem}")
    measured = drawable is not False
    ok = not twins and not selftest and (not measured or (not buttons and not cut
                                                          and not tables
                                                          and not placed
                                                          and not squeezed))
    found = ((buttons, "clipped button(s)"), (cut, "truncated label(s)"),
             (squeezed, "squeezed tab row(s)"), (tables, "cut table(s)"),
             (placed, "cut placed widget(s)"))
    problems = [f"{len(what)} {kind}" for what, kind in found if what and measured]
    if selftest:
        problems.append("a check cannot tell a row that does not fit from one that does")
    if twins:
        problems.append(f"{len(twins)} style(s) where focus looks like hover")
    state = "OK" if measured else "built, layout NOT measured (no font)"
    print(f"  [{code}] {state if ok else ', '.join(problems)}")

    # Teardown is best-effort: the result above is already computed, and a noisy
    # Tk destroy (registered windows, scheduled callbacks) must never fail the run.
    _cancel_afters(root)
    try:
        root.destroy()
    except tk.TclError:
        pass
    return ok


# -- the virtual table, on real Tk --------------------------------------------- #
# What a table promises is a pixel fact - which rows Tk draws IN FULL, and whether
# the widget's own view moved under the window - and the fake Tk the suite runs on
# has no pixels. So it is measured here, on a bare SortableTree in the real theme.
# The suite pins the arithmetic and the wiring; this pins that the number the
# table works with is the one Tk draws (external review, P1-4 and P2-18).
# Run against the bug before it was trusted (2026-09-29): with `max_offset` put
# back on `len - window()` it reports the last rows out of sight, and with the
# echo guard in `_on_select` removed it reports the selection lost. Its first run
# on the Linux runner found a real one: Tk 8.6's yview counts the half row as
# shown, so the table counted 5 rows in full where Tk drew 4.
# The rows in full are judged here by geometry - the bottom border as wide as the
# side one - and the table asks identify_region: two ways, so one cannot hide a
# fault of the other.

def _boxes(table, side=None):
    """``(key, box)`` for every slot Tk draws at all, and the rows' bottom edge.

    The edge is read off whichever slot has a box: when ttk's own view has moved
    - the very fault measured here - the first slot has none. ``side`` is the side
    border, for a table scrolled sideways: its boxes start left of the widget.
    """
    tree = table.tree
    tree.update()
    boxes = [(key, tree.bbox(iid))
             for iid, key in zip(table._slots, table._slot_keys, strict=True)]
    boxes = [(key, box) for key, box in boxes if box]
    if not boxes:
        return [], 0
    # the bottom border is as wide as the side one, where the first column starts
    return boxes, tree.winfo_height() - (boxes[0][1][0] if side is None else side)


def _drawn_in_full(table, side=None):
    """Model keys of the rows Tk draws IN FULL, top to bottom."""
    boxes, bottom = _boxes(table, side)
    return [key for key, box in boxes if key is not None and box[1] + box[3] <= bottom]


def _sideways_problems(root, before):
    """A table scrolled sideways counts the rows it shows at every height.

    Its first row's box then starts left of the widget (x = -406 measured), so a
    count asked at that box's left edge finds no row anywhere and collapses to
    one. Every height across one row is tried, so a half row is on screen in most.
    ``before`` is the first table's frame, taken away first: at 150% the two do
    not fit in the window together, and a squeezed table shows no row at all.
    """
    before.pack_forget()
    frame = ttk.Frame(root, width=400, height=300)
    frame.pack_propagate(False)
    frame.pack(anchor="nw")
    columns = {f"c{i}": "conns.remote_ip" for i in range(8)}
    table = SortableTree(frame, columns)
    table.sync([(f"k{i}", tuple(str(i) for _ in columns)) for i in range(300)])
    root.update()
    head = table.tree.bbox(table._slots[0])
    table.tree.xview_moveto(0.5)
    root.update()
    scrolled = table.tree.bbox(table._slots[0])
    problems = []
    if not head or not scrolled or scrolled[0] >= 0:
        problems.append("the wide table did not scroll sideways, so nothing was measured")
    else:
        for extra in range(head[3]):
            frame.configure(height=200 + extra)
            root.update()
            drawn = len(_drawn_in_full(table, side=head[0]))
            if not drawn:
                problems.append(f"the wide table shows no row in full at "
                                f"{table.tree.winfo_height()} px, so nothing was measured")
                break
            if table._fits != drawn:
                problems.append(f"scrolled sideways, the table counts {table._fits} "
                                f"rows in full where Tk draws {drawn}")
    frame.destroy()
    return problems


def _half_row(table):
    """``(key, y)`` of a row Tk shows only in part at the bottom, or None."""
    boxes, bottom = _boxes(table)
    for key, box in boxes:
        if key is not None and box[1] + 3 < bottom < box[1] + box[3]:
            return key, box[1] + 2
    return None


def _press(table, sequence, times=1):
    """Generated keys go to the window that HAS the keyboard focus, or nowhere.

    Measured 2026-09-29 on a desktop: a window that lost the focus mid-check
    dropped every key after it and the check blamed the table ("Down to row 63
    hides it"). So focus is asked for again when it is gone, and a focus that
    cannot be had is reported as what it is - the keys were not measured.
    """
    tree = table.tree
    for _ in range(times):
        if tree.focus_get() is not tree:
            tree.focus_force()
            tree.update()
            if tree.focus_get() is not tree:
                raise RuntimeError(f"the table lost the keyboard focus to "
                                   f"{tree.focus_get()}, so {sequence} was not measured")
        tree.event_generate(sequence)
    tree.update()


def _own_view_moved(table):
    return table.tree.yview()[0] > 0


def _table_problems(table, rows):
    """What is wrong with a table of ``rows`` rows at its current size."""
    tree = table.tree
    keys = [f"k{i}" for i in range(rows)]
    table.sync([(key, (key, str(i))) for i, key in enumerate(keys)])
    table.set_offset(0)
    tree.update()
    where = f"{rows} rows, {table._fits} in full"
    problems = []
    table._on_scrollbar("moveto", "1.0")
    if keys[-1] not in _drawn_in_full(table):
        problems.append(f"{where}: the scrollbar's end leaves the last row out of sight")
    _press(table, "<Home>")
    _press(table, "<End>")
    if keys[-1] not in _drawn_in_full(table) or table.selected_keys() != keys[-1:]:
        problems.append(f"{where}: End does not show and select the last row")
    _press(table, "<Home>")
    for i in range(1, rows):
        _press(table, "<Down>")
        if keys[i] not in _drawn_in_full(table) or _own_view_moved(table):
            problems.append(f"{where}: Down to row {i} hides it or moves ttk's own view")
            break
    _press(table, "<Home>")
    seen = set(_drawn_in_full(table))
    for _ in range(rows):
        if table._cursor == keys[-1]:
            break
        _press(table, "<Next>")
        seen.update(_drawn_in_full(table))
    if seen != set(keys):
        problems.append(f"{where}: PageDown never shows {len(set(keys) - seen)} row(s)")
    table.set_offset(0)
    tree.update()
    half = _half_row(table)
    if half is not None:
        tree.event_generate("<Button-1>", x=10, y=half[1])
        tree.event_generate("<ButtonRelease-1>", x=10, y=half[1])
        tree.update()
        if (table.selected_keys() != [half[0]] or half[0] not in _drawn_in_full(table)
                or _own_view_moved(table)):
            problems.append(f"{where}: a click on the half row does not select it in "
                            f"full, or moves ttk's own view")
    table.select_keys(keys[:1])
    table._on_scrollbar("moveto", "1.0")
    tree.update()                             # the queued <<TreeviewSelect>> lands here
    table._on_scrollbar("moveto", "0.0")
    tree.update()
    if table.selected_keys() != keys[:1] or not table.copy_text():
        problems.append(f"{where}: a selected row scrolled away and back is not selected")
    span = min(rows - 1, table._fits + 3)
    _press(table, "<Home>")
    _press(table, "<Shift-Down>", span)
    if table.selected_keys() != keys[:span + 1]:
        problems.append(f"{where}: Shift+Down across a page selected "
                        f"{len(table.selected_keys())} of {span + 1} rows")
    return problems


def check_table_viewport():
    """Every row of a table reachable, and the selection kept, on real Tk."""
    root = tk.Tk()
    scaling.init_scaling(root)
    theme.init_style(root)
    root.geometry("700x700")
    frame = ttk.Frame(root, width=600, height=400)
    frame.pack_propagate(False)
    frame.pack(anchor="nw")
    table = SortableTree(frame, {"a": "conns.remote_ip", "b": "conns.proto"})
    table.sync([(f"k{i}", (str(i), "")) for i in range(300)])
    root.update()
    table.tree.focus_force()
    root.update()
    problems = []
    head = table.tree.bbox(table._slots[0])
    if root.focus_get() is not table.tree:
        problems.append("the table never got the keyboard focus, so no key was measured")
    elif not head:
        problems.append("Tk gave the first row no box, so nothing here was measured")
    else:
        # Three sizes: a half row showing at the bottom (the row a click used to
        # scroll ttk's own view by), and one where the rows fit exactly.
        for in_full, extra in ((4, head[3] // 2), (10, 0), (17, head[3] // 2)):
            frame.configure(height=head[1] + head[0] + in_full * head[3] + extra)
            table.sync([(f"k{i}", (str(i), "")) for i in range(300)])
            table.set_offset(0)
            root.update()
            drawn = len(_drawn_in_full(table))
            if table._fits != drawn:
                problems.append(f"the table counts {table._fits} rows in full where "
                                f"Tk draws {drawn}")
            for rows in sorted({3, table._fits, table._fits + 1, 20, 200}):
                try:
                    problems += _table_problems(table, rows)
                except Exception as exc:         # noqa: BLE001 - a crash is a finding
                    problems.append(f"{rows} rows: the check itself failed on what "
                                    f"it found: {type(exc).__name__}: {exc}")
        problems += _sideways_problems(root, frame)
    for problem in problems:
        print(f"  [tables] {problem}")
    print(f"  [tables] {'OK' if not problems else f'{len(problems)} problem(s)'}")
    _cancel_afters(root)
    try:
        root.destroy()
    except tk.TclError:
        pass
    return not problems


# What the keyboard does in the small modal dialogs (``gui/dialogs.py``). The fake Tk
# of the test suite has no focus and delivers no key, so where the keyboard lands
# when a dialog opens and which button Enter presses are measured here. Each case:
# the dialog, the keys pressed once it shows ("type:" types into the focused
# field), the answer it must give, and where the keyboard must be when it opens
# (an i18n key names a button by its text; "TEntry" is the text field).
_NOT_ANSWERED = object()
DIALOG_CASES = (
    ("yes/no: Enter at once", "ask_yes_no", ("<Return>",), True, "buttons.yes"),
    ("yes/no: Tab to No, then Enter", "ask_yes_no", ("<Tab>", "<Return>"), False, None),
    ("yes/no: Tab, Tab back to Yes, then Enter", "ask_yes_no",
     ("<Tab>", "<Tab>", "<Return>"), True, None),
    ("yes/no: the keypad Enter at once", "ask_yes_no", ("<KP_Enter>",), True, None),
    ("yes/no: Tab to No, then the keypad Enter", "ask_yes_no",
     ("<Tab>", "<KP_Enter>"), False, None),
    ("yes/no: Tab to No, then Space", "ask_yes_no", ("<Tab>", "<space>"), False, None),
    ("yes/no: Escape", "ask_yes_no", ("<Escape>",), False, None),
    ("warning: Enter", "show_warning", ("<Return>",), True, "buttons.ok"),
    ("text: typed, then Enter", "ask_string", ("type:abc", "<Return>"), "abc", "TEntry"),
    ("text: typed, Tab to Cancel, then Enter", "ask_string",
     ("type:abc", "<Tab>", "<Return>"), None, None),
    ("help sheet: Enter", "show_help", ("<Return>",), True, "buttons.ok"),
)
DIALOG_STEP_MS = 60
DIALOG_TIMEOUT_MS = 5000


def _where(widget):
    """The focused widget as the cases name it: a button by its text, else its class."""
    if widget is None:
        return None
    if widget.winfo_class() == "TButton":
        return f"TButton {widget.cget('text')!r}"
    return widget.winfo_class()


def _dialog_case(root, opener, keys):
    """Open one dialog, press ``keys`` in it; return (answer, where the focus was
    when it opened, a problem that kept it from being measured).

    The keys go to whatever holds the focus, exactly as a keyboard's would - which
    is the point: Enter used to answer for the default button wherever the focus
    was. A dialog that never had the keyboard is reported as not measured, not as
    an answer (the lesson of ``_press``).
    """
    from beantester.gui import dialogs
    seen = {"focus": None, "problem": None, "timed_out": False}
    jobs = {}           # the pending step and the timeout, cancelled however this ends
    own = {}            # THIS case's dialog, once found

    def dialog():
        # Pinned to the dialog this case opened: a step left over from a case that
        # ended early must not press keys into - or close - the NEXT case's dialog.
        win = own.get("win") or next((w for w in root.winfo_children()
                                      if isinstance(w, tk.Toplevel) and w.winfo_exists()),
                                     None)
        if win is not None and win.winfo_exists():
            own["win"] = win
            return win
        return None

    def step(i=0):
        win = dialog()
        if win is None:
            return
        focus = root.focus_get()
        if i == 0:
            seen["focus"] = _where(focus)   # described now: the dialog is gone later
        if focus is None:
            seen["problem"] = "the dialog never had the keyboard focus, so it was not measured"
            dialogs._close(win, _NOT_ANSWERED)
            return
        if i < len(keys):
            if keys[i].startswith("type:"):
                focus.insert("end", keys[i][len("type:"):])
            else:
                focus.event_generate(keys[i])
            jobs["step"] = root.after(DIALOG_STEP_MS, lambda: step(i + 1))

    def give_up():
        # Recorded HERE, not read from the answer: ask_yes_no returns bool(...),
        # so a dialog closed by this timer came back True - "Yes" - and a key
        # that did nothing looked like one that pressed the default (measured).
        win = dialog()
        if win is not None:
            seen["timed_out"] = True
            dialogs._close(win, _NOT_ANSWERED)

    jobs["step"] = root.after(DIALOG_STEP_MS * 3, step)
    jobs["timer"] = root.after(DIALOG_TIMEOUT_MS, give_up)
    try:
        if opener == "ask_string":
            answer = dialogs.ask_string(root, "check", "name?")
        elif opener == "show_help":
            answer = dialogs.show_help(root, "check", "a, b, !c")
        else:
            answer = getattr(dialogs, opener)(root, "check", "proceed?")
    finally:
        # Also after a failure: a timer left armed would close the next case's
        # dialog as "not answered" five seconds into it.
        for job in jobs.values():
            root.after_cancel(job)
    if seen["timed_out"]:
        answer = _NOT_ANSWERED
    return answer, seen["focus"], seen["problem"]


def _delivers(root, sequence, tries=10):
    """Whether this Tk delivers a GENERATED ``sequence`` to a binding for it at all:
    True / False, or None when the check never held the keyboard focus to ask.

    Measured 2026-09-29 on Windows (Tk 9.0.4): a generated ``<KP_Enter>`` arrives
    with keysym "??" and reaches no binding, so a keypad case there would measure
    nothing - it is reported as not measured instead. X11 has a keycode for it.

    Tk hands a key event to the FOCUS window, and a window manager can take the
    focus away just after the window maps (WSLg, measured: one run in a few called
    ``<Tab>`` undeliverable, then 10 of 10 probes delivered it). So the focus is
    checked before the key is sent, and a key is only called undeliverable when
    the probe held the focus and its binding still did not fire.
    """
    probe = ttk.Frame(root)
    probe.pack()
    hits = []
    probe.bind(sequence, lambda _e: hits.append(sequence))
    try:
        for _ in range(tries):
            root.update()
            probe.focus_force()
            root.update()
            if root.focus_get() is probe:
                probe.event_generate(sequence)
                root.update()
                return bool(hits)
            time.sleep(0.05)
        return None
    finally:
        probe.destroy()


# The only key a case may go unmeasured for. Every other one carries the finding
# itself (Tab to "No", then Enter): a Tk that cannot deliver it measures nothing
# that matters, and that has to fail, not pass on the Escape case alone.
DIALOG_OPTIONAL_KEYS = ("<KP_Enter>",)


def check_dialogs():
    """Enter presses the button the keyboard is on, on real Tk (external review P2-19).

    The answer here is the one under Xvfb, as CI runs it: no window manager, no
    other window to take the keyboard. On a desktop one can - measured 2026-09-29
    under WSLg, 4 runs in 8 lost the focus somewhere mid-case. A loss the check can
    see is reported as not measured; one between two keys can surface as a wrong
    answer, so a red run on a desktop is re-run before it is believed.
    """
    n.set_language("en")
    root = tk.Tk()
    try:
        scaling.init_scaling(root)
        theme.init_style(root)
        root.geometry("600x400")
        root.update()
        problems = _dialog_problems(root)
    finally:
        _cancel_afters(root)
        try:
            root.destroy()
        except tk.TclError:
            pass
    for problem in problems:
        print(f"  [dialogs] {problem}")
    print(f"  [dialogs] {'OK' if not problems else f'{len(problems)} problem(s)'}")
    return not problems


def _dialog_problems(root):
    from beantester.i18n import T
    problems = []
    pressed = sorted({key for _l, _o, keys, _e, _f in DIALOG_CASES for key in keys
                      if not key.startswith("type:")})
    delivered = {key: _delivers(root, key) for key in pressed}      # each asked once
    unasked = sorted(key for key, answer in delivered.items() if answer is None)
    if unasked:
        problems.append(f"the check never held the keyboard focus to ask about "
                        f"{', '.join(unasked)}, so the cases that press it were not measured")
    undelivered = {key for key, answer in delivered.items() if answer is not True}
    required = sorted(undelivered.difference(DIALOG_OPTIONAL_KEYS, unasked))
    if required:
        problems.append(f"this Tk delivers no generated {', '.join(required)}, so the "
                        f"cases that press it were not measured")
    measured = 0
    for label, opener, keys, expected, first in DIALOG_CASES:
        missing = undelivered.intersection(keys)
        if missing:
            print(f"  [dialogs] NOT MEASURED here: {label} (a generated "
                  f"{', '.join(sorted(missing))} reaches no binding on this Tk)")
            continue
        measured += 1
        try:
            answer, focus, problem = _dialog_case(root, opener, keys)
        except Exception as exc:                 # noqa: BLE001 - a crash is a finding
            problems.append(f"{label}: the dialog failed: {type(exc).__name__}: {exc}")
            continue
        if problem:
            problems.append(f"{label}: {problem}")
            continue
        if answer is _NOT_ANSWERED:
            problems.append(f"{label}: still open after {' '.join(keys)}")
        elif answer != expected:
            problems.append(f"{label}: answered {answer!r}, expected {expected!r}")
        want = (first if first in (None, "TEntry")
                else f"TButton {T(first)!r}")
        if want is not None and focus != want:
            problems.append(f"{label}: opened with the keyboard on {focus}, "
                            f"expected {want}")
    if not measured:
        problems.append("no case could be measured: this Tk delivers none of the keys")
    return problems


def main(argv):
    # Before ANY Tk root, in the parent and in every per-language child alike: the
    # setting is per process, and a process that skips it is told 96 DPI by
    # Windows whatever the monitor does. Measured 2026-09-08 on a 150% machine:
    # without it the App came out 760x920, with it 1141x1381 - the owner's own
    # saved geometry - and text-to-box relations did not scale 1:1 between the two
    # (fonts follow `tk scaling` continuously, `scaled()` rounds to int), so the
    # 96 DPI layout is not the layout the user gets. `cli.main` already does this;
    # the check has to measure the same window. Off Windows it is a no-op, so the
    # Linux runner's numbers are unchanged.
    dpi_mode = winenv.set_dpi_awareness()
    if "--tables" in argv:
        return 0 if check_table_viewport() else 1
    if "--dialogs" in argv:
        return 0 if check_dialogs() else 1
    if "--lang" in argv:
        i = argv.index("--lang")
        code = argv[i + 1] if i + 1 < len(argv) else "en"
        return 0 if check_language(code) else 1

    # Discover languages and run each in its own process, so a fragile Tk teardown
    # in one language cannot leak into the next.
    langs = [code for code, _name in n.available_languages()]
    print(f"GUI render check on real Tk at {GEOMETRY} for: {', '.join(langs)} "
          f"(DPI awareness: {dpi_mode or 'not applicable'})")
    # Said once, up front, in the words the reader needs: which of these the run
    # can actually measure. Buried at the bottom it would be read after the green.
    undrawable = [code for code in langs if system_can_draw(code) is False]
    if undrawable:
        print(f"  no font on this system covers: {', '.join(undrawable)} - those "
              f"languages are built and opened but their layout is NOT measured")
    ok = True
    for code in langs:
        rc = subprocess.run(
            [sys.executable, os.path.abspath(__file__), "--lang", code]
        ).returncode
        ok = (rc == 0) and ok
    # The table viewport once, in a process of its own: it is not a language
    # question, and a table left broken here must not hide behind a green text pass.
    rc = subprocess.run(
        [sys.executable, os.path.abspath(__file__), "--tables"]).returncode
    ok = (rc == 0) and ok
    # The dialogs' keyboard likewise: which button Enter presses is a fact about
    # focus and key delivery, which only a real Tk has.
    rc = subprocess.run(
        [sys.executable, os.path.abspath(__file__), "--dialogs"]).returncode
    ok = (rc == 0) and ok
    print(f"GUI render: {'OK' if ok else 'FAIL'}")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
