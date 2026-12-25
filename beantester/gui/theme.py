"""Dark theme: colour palette and ttk style configuration.

Two rules this file exists to enforce:

* **Every pixel goes through ``scaled()``** - fonts are in points and follow
  ``tk scaling``, everything else must follow the DPI factor explicitly.
* **A disabled widget must LOOK disabled.** ttk does not do that for free: an
  entry whose ``state`` is ``disabled`` keeps its normal colours unless the
  style declares a ``disabled`` map. Every interactive style below therefore
  carries one - otherwise the user cannot tell whether a field is live.
* **Focus must not look like hover.** Both states existed and both painted the
  same lighter fill, so "the keyboard is here" and "the mouse is over this" were
  the same picture - and a button that kept focus after its window closed read as
  stuck under the cursor. Hover is the FILL; focus is the RING (clam's
  ``Button.focus`` element, via ``focuscolor``). No style may map ``focus`` to a
  colour it also maps for ``active``; ``tools/ci_gui_render.py`` fails if one does.

The combobox popdown is a classic Tk listbox living in its own toplevel; ttk
styles do not reach it, so its colours are set through the option database in
``init_style(root)``.
"""
import sys

import tkinter as tk
import unicodedata
from tkinter import ttk

from .scaling import CELL_SIDE, scaled
from .. import crashlog, winenv

# surfaces (page -> card -> input): three depths, so panels and fields read as
# separate things instead of one flat blob
BG = "#1e2127"            # page background
BG2 = "#252932"           # cards: section panels, stat cells, chart
FIELD = "#171a20"         # inputs (entries, comboboxes, log)
BORDER = "#39404e"        # input / panel outline

FG, MUT = "#e4e6eb", "#9aa0aa"
# A disabled field must look INERT: it melts into the card instead of standing
# out. The first attempt made it *lighter* than a live input, which drew the eye
# to exactly the widget that does nothing.
DIS_BG, DIS_FG = "#242832", "#616978"
ACC, OK, WARN = "#4f9dff", "#4caf50", "#ff6b6b"
# Worth reading, stops nothing - between OK and WARN (which is the error red, its
# name notwithstanding). The amber the connection table gives an impaired row.
CAUTION = "#ffb454"
STOP_C = "#e2574c"        # STOP must not look like START
DOWN_C, UP_C = "#4f9dff", "#ffb454"

# A table: every other row a shade lighter, so a wide one can be followed across; the
# headings on a bar of their own; the chosen row clearly chosen. The least contrast of
# any row colour on STRIPE is 4.8:1 (WARN), measured 2026-12-22 - AA asks for 4.5.
STRIPE, HEAD_BG, CHOSEN = "#2a2f39", "#2f3542", "#2f4a75"

# Event-table row colours. A bug marker must be findable at a glance - the
# whole point of the button is "I saw it happen HERE", and the row used to look
# exactly like every other row.
EVENT_COLORS = {
    "BUG": {"foreground": "#ffd166", "background": "#4a3a12"},
    "START": {"foreground": "#8fe08f"},
    "STOP": {"foreground": "#9aa0aa"},
    "RESET": {"foreground": "#ffb454"},
    "CHANGE": {"foreground": "#8ec7ff"},
}

# Connection-table row colour. A flow that is IN targeting scope is actually being
# impaired, not merely observed. The page only applies this when a target is
# actually narrowing (see ConnsPage._tag_of), so it never floods. A warm amber
# FOREGROUND reads far cleaner than the old brown background, which went muddy over
# the blue-grey table and looked like a defect rather than a highlight.
FONT = "Segoe UI"
MONO_FONT = "Consolas"

# The impaired row carries TWO signals, and the second one is not decoration.
# WCAG 1.4.1 (level A): colour must not be the only visual means of conveying
# information. Until 2026-08-02 the text column "impaired?" was the other
# carrier - then the column chooser shipped and the user could hide it, which
# put the row back on colour alone.
#
# Weight, not a marker inside a cell: EVERY cell belongs to a column, and every
# column can be hidden, so a dot in the process cell would have exactly the
# problem it was meant to fix. A tag's font applies to the row whatever is on
# screen. Same family and size as the Treeview style above it, so the row height
# (`rowheight`) still fits and nothing is clipped at 125% scaling.
CONN_COLORS = {
    "impaired": {"foreground": CAUTION, "font": (FONT, 9, "bold")},
}

# Port-check row colour, by what a program asking for that port would meet: a
# fault's red where it cannot have the port (held, set aside, refused), amber where
# the answer is "not now" or "not known" (closing, not checked). A free row keeps
# the table's own colour - on a thousand-port range that is most rows, and the few
# that are not free are what the person scans for. The result column carries the
# same meaning in words, so colour is never the only signal (WCAG 1.4.1).
PORT_COLORS = {
    "blocked": {"foreground": WARN},
    "unsure": {"foreground": CAUTION},
}

# NAT and STUN rows, by what the step found: a fault's red where the way is shut (no
# answer), amber where it works only sometimes (one side first), muted for a step
# that did not run. A row that works keeps the table's own colour, as a free port
# does. The result column says the same in words (WCAG 1.4.1).
NAT_COLORS = {
    "fail": {"foreground": WARN},
    "warn": {"foreground": CAUTION},
    "skipped": {"foreground": MUT},
}

# Adapter rows. An adapter that is not up is muted: on a machine with virtual
# adapters (two of seven on the development machine) the ones that carry traffic
# are what the eye looks for, and the status column says "down" in words. An
# address another device also claims (DAD state "duplicate") is a fault's red, and
# its note column says so in words (WCAG 1.4.1).
ADAPTER_COLORS = {
    "down": {"foreground": MUT},
    "duplicate": {"foreground": WARN},
}

# TCP health's details. A round trip Windows has not measured for a while although
# data went out is the caution colour - the number is old, not wrong - and its note
# says for how long in words (WCAG 1.4.1).
HEALTH_COLORS = {
    "stale": {"foreground": CAUTION},
}

# Ping rows. No reply - or an error said for the address - is a fault's red; a
# reply whose data came back different (the session's corruption reaching it) is
# worth reading, not a failure: the caution colour. The Result column says which
# in words (WCAG 1.4.1).
PING_COLORS = {
    "lost": {"foreground": WARN},
    "failed": {"foreground": WARN},
    "changed": {"foreground": CAUTION},
}

# Socket rows that changed since the read before: one that appeared is the "all
# is well" green for a few seconds, one that closed is muted and stays as long.
# The change column says the same in words, with the time (WCAG 1.4.1). The keys
# are ``nettools.sockets.NEW`` and ``CLOSED``.
SOCKET_COLORS = {
    "new": {"foreground": OK},
    "closed": {"foreground": MUT},
}

# Port scan rows, by what the port answered. An open port is what a scan is read for:
# the "all is well" green, something answers there. A port that could not be asked -
# unreachable, refused by this computer, an error - is amber. Closed and no answer
# keep the table's own colour. The state column says the same in words (WCAG 1.4.1).
SCAN_COLORS = {
    "open": {"foreground": OK},
    "problem": {"foreground": CAUTION},
}

# Device rows: one never seen in this network before is what the list is looked at for,
# one that does not answer now is muted. The state column says both in words (WCAG 1.4.1).
DEVICE_COLORS = {
    "new": {"foreground": CAUTION},
    "away": {"foreground": MUT},
}

# "Where is the problem?" steps: a fault's red where nothing answers, amber where answers
# get lost or jump, muted where silence proves nothing. In words in the state column.
TROUBLE_COLORS = {
    "off": {"foreground": WARN},
    "silent": {"foreground": WARN},
    "poor": {"foreground": CAUTION},
    "unknown": {"foreground": MUT},
}

# "Compare servers": one that never answered is muted at the bottom of the list.
COMPARE_COLORS = {
    "silent": {"foreground": MUT},
}

GRID_C = "#333845"        # chart grid lines
TIP_BG, TIP_FG = "#0f1116", "#e4e6eb"
LINE_C = "#2f3542"        # separators
# Secondary buttons ("Load scenario...", "Clear", "Save...", "Delete"...) used to
# be painted in BG2 - the exact colour of the card they sit on, so they were
# nearly invisible. They get their own, lighter surface plus an outline.
BTN_BG, BTN_HOVER, BTN_BORDER = "#394152", "#4a5468", "#525d73"
DONATE_C = "#ff8fb1"      # the support button (not a session control - own colour)
# The Control page's search highlight. Amber because every other meaning on this
# page is already spoken for: blue is the accent (headers, links, "?"), green is
# running, red is a fault, pink is the support button. A hit is none of those - it
# is "you asked for this one" - and it has to survive being read at a glance on a
# page whose every heading is blue.
HIT, HIT_TEXT = "#f5c451", "#16181d"
SCROLL_BG = "#3a4150"     # scrollbar thumb
SCROLL_TROUGH = "#20232b"

# -- spacing and sizes, named by ROLE ------------------------------------------ #
# GUI rule 1 of the project: a view names no pixel, no colour and no text of its
# own - it asks for a ROLE, and the number lives here. The colours above were
# already tokens; spacing was not, and ~200 `scaled(<number>)` calls in the older
# pages are the measurement of what that costs: "make the gaps a little wider"
# is two hundred edits and a guess about which 8 meant what.
#
# The values are not invented. They are what the Connections page - the page the
# Tools tab sits next to and should read as a sibling of - already uses for the
# same job (`gui/pages/conns.py`, top bar and table): 10 from the window edge,
# 8 between the bar and what follows, 4 between a label and the control it names,
# 8 after a control before the next one - plus the 2 the Statistics page leaves
# between a row of the Session panel and the next (`gui/pages/stats.py`). Design
# pixels at 100 %; `space()` scales.
#
# Enforced, not hoped for: `tests/test_gui_tokens.py` refuses a hex colour, a
# `scaled(<number>)` and a numeric padding in the files that follow this rule.
# Today that is the Tools tab; the older pages move over in their own change.
SPACE = {
    "window": 14,       # the main window's header, banners and bottom bar from its edge
    "page": 10,         # a page's content from the edge of the window
    "row": 8,           # between one row of controls and the next
    "inline": 8,        # after a control, before the next one in the same row
    "tight": 4,         # between a label and the control it names
    "hair": 2,          # between a line and the line it belongs to
    # Between a control and a neighbour that does something else entirely: the
    # header's page buttons from the settings gear, where a mis-click opens a
    # browser instead of a window. The 22 the donate button stood off by in
    # `gui/app.py` before it moved to `gui/links.py`.
    "apart": 22,
    # Above a dialog's row of buttons: the 18 every dialog in `gui/dialogs.py` uses.
    "bar": 18,
    # The top line of the main window (gui/header.py).
    "title": 12,        # above the program's name, from the top edge
    "aside": 10,        # before what only accompanies its neighbour: the author, the gear
    "baseline": 3,      # under small text beside large text, so both sit on one line
    "slack": 24,        # what the line must have to spare before the author comes back
    # Around the main window's buttons and between those on the right (gui/bottom_bar.py).
    "button": 6,
}

# The ``pad`` of a wrapping label packed with ``padx=space("page")``, as its parts in
# design pixels (``labels.pad_pixels`` scales each, as each margin is scaled): the
# page's margin on BOTH sides and the label's own padding. Wrapped at the margins
# alone, a Polish line of the Ping tool asked for 707 px of 704 (measured 2026-10-19).
PAGE_WRAP_PAD = (SPACE["page"], SPACE["page"], SPACE["tight"])
# Wrap widths (design pixels) of labels that sit in a COLUMN rather than across a card,
# where a wrapping_label's own measuring does not apply.
WRAP = {
    # what the system said after a shortcut from any program (gui/global_rows.py):
    # the longest answer is wider than its column
    "status": 170,
    # a dialog's prose: the path ladder's (gui/ladder_dialog.py), as wide as its
    # fields with their labels, so the text and the form beneath it end together
    "dialog": 460,
    # the summary under the program's name, until the window knows its own width
    "summary": 620,
}
# The inner padding of a section card's body (``gui/accordion.py``, x and y) and of a
# secondary window's content (``gui/windows.py``), in design pixels. A wrapping label
# placed inside them loses that padding on both sides, exactly as it loses the margins
# it is packed with, so the card has its own ``pad`` and About counts the window's.
# Every wrapping label the main window and those windows build is checked against its
# margins by ``tests/test_gui_release_fixes.py``: the default pad of 16 under the
# page margin cut the last pixels of full lines on the Tools tab (measured on Linux).
CARD_PADDING = (10, 7)
WINDOW_PADDING = 10
CARD_WRAP_PAD = (CARD_PADDING[0], CARD_PADDING[0], SPACE["tight"])

# Entry widths in CHARACTERS (Tk's own unit for them - they follow the font, so
# they are not scaled). `help_button` is the "?" the expression fields carry
# (`gui/form.py`, width 2); `value` is one address, port or process name - the
# width of the destination IP field such a value is tested against (`fields.py`,
# 26); `pid` shows the largest id a Windows process can have in full (a DWORD,
# ten digits); `state` is the column of a diagnostics row's verdict word, wide
# enough for the longest of the three words in the three languages (English
# "Warning", bold) so the check names after it line up. The render check measures
# it: a word that outgrows it is reported as clipped. `ports` is the port check's
# box, an expression in the Control page's port language - but a LIST of ports is
# what that box is for, so it has the connection search's width (24) rather than
# the Control port fields' (`fields.py`, 18).
#
# The rest are the least a TABLE column may shrink to (``SortableTree(min_chars=)``,
# which widens for a longer header): `search` is the connection table's search box
# (24); `address` fits an IPv4 address with room, the connection table's remote-IP
# column (18) - an IPv6 one scrolls, the table is horizontal; `port`, `proto` and
# `process` are that table's own minimums (6, 5, 16); `tcp_state` fits the longest
# state name, SYN_RECEIVED (12); `verdict` fits the port check's longest result in
# the three languages, MEASURED on real Tk: Polish "Zarezerwowany przez Windows" is
# 164 px in the table's Segoe UI 9, and 23 gives 183 (``scaling.column_width``
# counts 7 px a character plus 22). 28 at first, and PID went past the right edge.
# The adapters tool: `adapter` fits most adapter names as Windows gives them (8 to
# 34 characters on the development machine, measured 2026-10-13 - a longer one is
# cut in the list and shown whole in the details below it); `if_status` and
# `if_kind` are floors - the list sizes those columns by the words they can show
# (``widgets.make_room``), which a count of characters had missed; `internet`
# fits "IPv4, IPv6"; `item` the longest row name of the details table; `note` an
# address's origin and its duplicate-address warning side by side. TCP health:
# `rtt` fits "1234 ms" (its words size it past that), `resent` the column's header in
# the three languages, `endpoint` an IPv4 address with its port, the longest one
# ("255.255.255.255:65535") whole in the widest font measured - DejaVu Sans, 152
# px at 100 % (2026-10-27). Ping:
# `host` is the port check's 24 - an address or a name, a longer one scrolls in the
# box; `sent_at` fits "12:01:07" and the column's header; `result` its longest
# word in the three languages ("Odpowiedź wróciła zmieniona"); `seq` five digits.
CHARS = {
    "help_button": 2,
    "value": 26,
    "pid": 10,
    "state": 8,
    "ports": 24,
    "search": 24,
    "address": 18,
    "port": 6,
    "proto": 5,
    "process": 16,
    "tcp_state": 12,
    "endpoint": 21,
    "verdict": 23,
    "adapter": 24,
    "if_status": 14,
    "if_kind": 10,
    "internet": 10,
    "item": 20,
    "note": 24,
    "rtt": 7,
    "resent": 10,
    "host": 24,
    "sent_at": 9,
    "result": 24,
    "seq": 6,
    # NAT and STUN's details: born the widest of its table, so the window's spare
    # width goes mostly to it (``widgets.columns.fitted_widths`` shares it in
    # proportion). The longest sentence scrolls sideways and is whole in the copy.
    "nat_details": 56,
    # Port scan: a port's usual service ("Node.js, Grafana" the longest) and what it
    # answered beside its state (a reply's size, an error number).
    "service": 16,
    "scan_detail": 20,
    # Settings, AI assistants: which app the setup text is for ("Claude Desktop",
    # and "Inna aplikacja" in Polish, the longest).
    "assistant_app": 18,
    # The path ladder: a field of addresses holds an IPv4 one and an IPv6 one side
    # by side ("192.168.1.20, fd00::20"; a longer list scrolls), and the seconds a
    # step lasts take four digits.
    "addresses": 34,
    "seconds": 6,
    # Devices: a name people give ("TV in the living room"), a maker's ("Advanced Digital
    # Broadcast"), a hardware address, and the state - its date is measured (``make_room``).
    "device": 20,
    "maker": 20,
    "mac": 17,
    "device_state": 14,
    # Compare servers: a few addresses in one box, and an address with its port in a cell.
    "places": 44,
    "place": 26,
    "asked_by": 18,
    # An IPv4 address, for a column that holds nothing longer.
    "ipv4": 15,
    # "everything past the provider's network" is 38: the words of the window's language
    # are measured (``make_room``), this is the least.
    "outage": 24,
    # A date with a time, "2026-12-24 18:05:09".
    "moment": 19,
    "ms": 9,
    # The value a row's menu names ("Copy ..."): longer ones are cut with "...".
    "menu_value": 40,
}

# How many rows a table shows before it scrolls: the connection table's 18. The
# adapters tool has two tables in that height, and the window a 1366x768 screen
# opens is 678 px tall: the list of adapters above keeps 4 rows (it scrolls - 7 on
# the development machine) so the chosen adapter's details below, which take
# whatever height is left, show about five at that size (rendered 2026-10-13; 6
# rows above left the details 2). TCP health's list of watched connections keeps 3:
# its details share the height with nothing but sit beside the RTT chart.
ROWS = {
    "table": 18,
    "adapters": 4,
    "details": 8,
    "watched": 3,
    # "Where is the problem?" has six steps at most, "Lag under load" two parts.
    "steps": 6,
    "parts": 2,
    # The "Columns" window: the connection table's eighteen would not fit a 768 px
    # screen at 150 %, so from here on the list scrolls.
    "columns": 12,
}

# Sizes that are neither a gap nor a run of characters, in design pixels at 100 %.
# `side_chart`: the TCP health RTT chart beside its details table - room for the
# axis numbers, "-60 s" and "now", while the details keep three readable columns in
# the 760 px window a 1366x768 screen opened then (rendered 2026-10-19 in en/pl/zh: about
# six detail rows, nothing cut but the table's own sideways scroll). Stacked under
# the details instead, the chart left them ONE pixel. `chart`: the least height of
# a chart's canvas. `gear`: the settings button in the header. `unlaid`: a strip narrower
# than this has not been laid out yet, so its width says nothing.
SIZE = {
    "side_chart": 230,
    "chart": 110,
    "gear": 20,
    "unlaid": 80,
    # A window lower than this is a low one, and its log gives lines to the page
    # (gui/bottom_bar.py): a 768 px high screen leaves 678, a 1080 px one at 150 % 660.
    "low_window": 760,
    # A table's header (gui/widgets/table_header.py, header_drag.py). `drag_start`: how
    # far a pressed heading has to travel before it is a drag and not a shaky click.
    # `drop_line`: the marker where a dragged column would land. Within `scroll_edge`
    # of the side the table scrolls by `scroll_step`. `column_least`: the narrowest a
    # column gets; `column_unknown`: one that was never measured.
    "drag_start": 6,
    "drop_line": 3,
    "scroll_edge": 24,
    "scroll_step": 40,
    "column_least": 40,
    "column_unknown": 80,
    "columns_icon": 12,
}


def space(role):
    """Pixels for a spacing ROLE at the current DPI (``SPACE`` above)."""
    return scaled(SPACE[role])


def wrap(role):
    """Pixels for a wrap-width ROLE at the current DPI (``WRAP`` above)."""
    return scaled(WRAP[role])


def size(role):
    """Pixels for a SIZE role at the current DPI."""
    return scaled(SIZE[role])


def _style_surfaces(s):
    """Frames, labels and label-frames: the flat colours everything else sits on."""
    s.configure("TFrame", background=BG)
    s.configure("Card.TFrame", background=BG2)
    s.configure("Line.TFrame", background=LINE_C)
    s.configure("TLabel", background=BG, foreground=FG, font=(FONT, 9))
    s.configure("Card.TLabel", background=BG2, foreground=FG, font=(FONT, 9))
    s.configure("Title.TLabel", background=BG, foreground=FG, font=(FONT, 17, "bold"))
    s.configure("Good.TLabel", background=BG, foreground=OK, font=(FONT, 10, "bold"))
    s.configure("Bad.TLabel", background=BG2, foreground=WARN, font=(FONT, 9))
    s.configure("Status.Bad.TLabel", background=BG, foreground=WARN, font=(FONT, 10, "bold"))
    s.configure("Status.Warn.TLabel", background=BG, foreground=CAUTION,
                font=(FONT, 10, "bold"))
    # The always-on-top session window (gui/overlay.py): a card with an outline,
    # since it floats over whatever the person is doing rather than over this window.
    s.configure("Overlay.TFrame", background=BG2, bordercolor=BORDER, borderwidth=1,
                relief="solid")
    s.configure("Overlay.Good.TLabel", background=BG2, foreground=OK,
                font=(FONT, 10, "bold"))
    s.configure("Overlay.Clock.TLabel", background=BG2, foreground=FG,
                font=(MONO_FONT, 12, "bold"))
    s.configure("Muted.TLabel", background=BG, foreground=MUT, font=(FONT, 9))
    # A chart legend's colour swatches (the TCP health and Ping charts): the colour of
    # the line - or of the lost ping's mark - each one names.
    s.configure("Swatch.Down.TLabel", background=DOWN_C)
    s.configure("Swatch.Up.TLabel", background=UP_C)
    s.configure("Swatch.Lost.TLabel", background=WARN)
    s.configure("Author.TLabel", background=BG, foreground=MUT, font=(FONT, 9))
    s.configure("Stat.TLabel", background=BG2, foreground=FG, font=(FONT, 11, "bold"))
    s.configure("StatCap.TLabel", background=BG2, foreground=MUT, font=(FONT, 9))
    s.configure("Hint.TLabel", background=BG2, foreground=MUT, font=(FONT, 9))
    # What the person copies into another program's settings (gui/assistant_rows.py):
    # monospace, so a path and the JSON around it read as they will be pasted.
    s.configure("Code.TLabel", background=BG2, foreground=FG, font=(MONO_FONT, 9))
    # a switched-off field label: a plain muted colour swap, no widget state
    # (ttk paints a disabled ttk.Label with a filled box, which looked broken)
    s.configure("CardOff.TLabel", background=BG2, foreground=DIS_FG, font=(FONT, 9))
    s.configure("Unit.TLabel", background=BG2, foreground=MUT, font=(FONT, 9))
    # 🔴 Search hits, in TWO strengths - and in a colour this page uses nowhere
    # else. The first version painted them in ACC, which is the accent every
    # section header, "?" button and link already wears: on a page this blue the
    # highlight simply disappeared. Amber is unused here, so it can only mean
    # "this is what you typed".
    #   Hit    = the one you are ON: filled, like a marker pen, so it is findable
    #            from across the window and tells you where Enter has taken you.
    #   HitDim = the other matches: the same amber as text only. Present, clearly
    #            related, not competing with the current one.
    s.configure("Hit.TLabel", background=HIT, foreground=HIT_TEXT, font=(FONT, 9, "bold"))
    s.configure("HitDim.TLabel", background=BG2, foreground=HIT, font=(FONT, 9, "bold"))
    # the "?" syntax help used to melt into the background
    s.configure("Help.TLabel", background=BG2, foreground=ACC, font=(FONT, 9, "bold"))
    # Defensive only: NOTHING in this tool switches a label with `state` today.
    # A switched-off field label is greyed by swapping its style to CardOff.TLabel
    # (see just above, and ControlForm._apply_toggle_state / apply_overrides),
    # precisely because a state-disabled ttk.Label paints a filled box. These maps
    # cost nothing and keep a label readable if some future code does set state.
    for label_style in ("TLabel", "Card.TLabel", "Unit.TLabel", "Hint.TLabel",
                        "Muted.TLabel", "Help.TLabel"):
        s.map(label_style, foreground=[("disabled", DIS_FG)])
    s.configure("TLabelframe", background=BG, foreground=MUT, borderwidth=1,
                bordercolor=LINE_C, lightcolor=LINE_C, darkcolor=LINE_C)
    s.configure("TLabelframe.Label", background=BG, foreground=ACC, font=(FONT, 9, "bold"))


def _outline_button(s, name, ink, hover):
    """An outline button in ``ink``, filled with ``hover`` under the pointer.

    The shape of the page buttons (``gui/links.py``). One recipe with the colour as
    its parameter, so a second page button is a line here and not a copied style.
    """
    s.configure(name, background=BG, foreground=ink, bordercolor=ink, lightcolor=BG,
                darkcolor=BG, focuscolor=ink, font=(FONT, 9, "bold"), borderwidth=1,
                padding=(scaled(10), scaled(4)))
    s.map(name,
          background=[("active", hover), ("disabled", DIS_BG)],
          foreground=[("disabled", DIS_FG)],
          bordercolor=[("active", ink)])


def _style_buttons(s):
    """Every button variant, and the checkbutton indicator built from images.

    The longest of these by far, and the one with the most paid-for reasoning in
    its comments - which is why the split put it in its own function rather than
    spreading it.
    """
    # FOCUS AND HOVER MUST NOT LOOK THE SAME (see the module docstring). Hover is
    # the fill; focus is the ring clam's ``Button.focus`` element draws INSIDE the
    # button - every clam button layout has it, and at thickness 1 it costs no
    # space (measured: a button is 82x31 with and without it; at 3 it grows to
    # 86x35, which is why this is not scaled()).
    s.configure("TButton", background=BTN_BG, foreground=FG, borderwidth=1,
                bordercolor=BTN_BORDER, lightcolor=BTN_BG, darkcolor=BTN_BG,
                focuscolor=ACC, focusthickness=1, focussolid=True, relief="flat",
                padding=(scaled(10), scaled(5)), font=(FONT, 9))
    s.map("TButton",
          background=[("disabled", DIS_BG), ("pressed", BTN_BORDER),
                      ("active", BTN_HOVER)],
          bordercolor=[("disabled", DIS_BG)],
          lightcolor=[("active", BTN_HOVER)],
          darkcolor=[("active", BTN_HOVER)],
          foreground=[("disabled", DIS_FG)])
    # The coloured buttons carry their ring in their own ink colour: an accent-blue
    # ring on an accent-blue button would be invisible.
    s.configure("Accent.TButton", background=ACC, foreground="#0c1220",
                font=(FONT, 10, "bold"), padding=scaled(8), borderwidth=0,
                focuscolor="#0c1220")
    s.map("Accent.TButton",
          background=[("disabled", DIS_BG), ("active", "#6fb0ff")],
          foreground=[("disabled", DIS_FG)])
    # STOP is a different action -> a different colour
    s.configure("Stop.TButton", background=STOP_C, foreground="#1a0d0c",
                font=(FONT, 10, "bold"), padding=scaled(8), borderwidth=0,
                focuscolor="#1a0d0c")
    s.map("Stop.TButton",
          background=[("disabled", DIS_BG), ("active", "#ff8378")],
          foreground=[("disabled", DIS_FG)])
    # "Apply changes" while the form differs from what the engine runs
    s.configure("Dirty.TButton", background=UP_C, foreground="#20160a",
                font=(FONT, 9, "bold"), padding=scaled(6), borderwidth=0,
                focuscolor="#20160a")
    s.map("Dirty.TButton",
          background=[("disabled", DIS_BG), ("active", "#ffc978")],
          foreground=[("disabled", DIS_FG)])
    # the "?" cheat-sheet button next to a filter-expression field
    s.configure("Help.TButton", background=BG2, foreground=ACC,
                font=(FONT, 9, "bold"), borderwidth=0, focuscolor=ACC,
                padding=(scaled(3), 0))
    s.map("Help.TButton",
          background=[("active", BTN_BG), ("disabled", BG2)],
          foreground=[("disabled", DIS_FG)])

    # The page buttons (gui/links.py): visible, but outline buttons - they must not
    # compete with START, nor look like one of the session controls. Donate has its
    # own pink; GitHub is in the muted ink, the quieter of the two.
    _outline_button(s, "Donate.TButton", DONATE_C, "#3a2b33")
    _outline_button(s, "GitHub.TButton", MUT, BG2)

    # collapsible section header
    s.configure("Section.TButton", background=BG, foreground=ACC,
                font=(FONT, 9, "bold"), borderwidth=0, focuscolor=ACC,
                padding=(scaled(2), scaled(3)), anchor="w")
    s.map("Section.TButton", background=[("active", BG2)])
    # A section header is a search target too: when the thing that matched has no
    # text of its own to mark (a dropdown field, or a section with no fields at
    # all), the header is what the eye can be pointed at.
    s.configure("Hit.Section.TButton", background=HIT, foreground=HIT_TEXT,
                font=(FONT, 9, "bold"), borderwidth=0, focuscolor=ACC,
                padding=(scaled(2), scaled(3)), anchor="w")
    s.map("Hit.Section.TButton", background=[("active", HIT)])
    s.configure("HitDim.Section.TButton", background=BG, foreground=HIT,
                font=(FONT, 9, "bold"), borderwidth=0, focuscolor=ACC,
                padding=(scaled(2), scaled(3)), anchor="w")
    s.map("HitDim.Section.TButton", background=[("active", BG2)])

    # header gear: an icon-only button that opens the Settings window. Flat on the
    # header at rest (bevel colours pinned to BG so clam draws no raised edge), but
    # a small icon needs a REAL hover chip - the old BG->BG2 map was a one-shade
    # change nobody could see, so it never read as clickable. Hover lights up to
    # the secondary-button surface; press goes a shade lighter.
    s.configure("Gear.TButton", background=BG, bordercolor=BG, lightcolor=BG,
                darkcolor=BG, borderwidth=0, focuscolor=ACC, relief="flat",
                padding=scaled(5))
    s.map("Gear.TButton",
          background=[("disabled", BG), ("pressed", BTN_HOVER),
                      ("active", BTN_BG)],
          bordercolor=[("active", BTN_BORDER)],
          lightcolor=[("active", BTN_BG), ("pressed", BTN_HOVER)],
          darkcolor=[("active", BTN_BG), ("pressed", BTN_HOVER)])


def _style_checkbuttons(s):
    """The tick itself is drawn, not a font glyph - see `_check_image`."""
    # clam's built-in indicator is a flat, tiny, badly aligned square that no
    # amount of option juggling fixes. Draw the box ourselves instead.
    s.configure("TCheckbutton", background=BG2, foreground=FG, font=(FONT, 9),
                focuscolor=ACC, padding=(0, scaled(2)), borderwidth=0)
    # A checkbox field IS its label (gui/form.py::_place_one draws no separate one),
    # so the search highlight needs its own style here or those fields would be the
    # only ones a search cannot mark. Two strengths, same as the labels.
    s.configure("Hit.TCheckbutton", background=HIT, foreground=HIT_TEXT,
                font=(FONT, 9, "bold"), focuscolor=ACC,
                padding=(0, scaled(2)), borderwidth=0)
    s.configure("HitDim.TCheckbutton", background=BG2, foreground=HIT,
                font=(FONT, 9, "bold"), focuscolor=ACC,
                padding=(0, scaled(2)), borderwidth=0)
    for hit_style in ("Hit.TCheckbutton", "HitDim.TCheckbutton"):
        # ttk would otherwise paint the hover/pressed background from the base
        # style and the highlight would blink away under the pointer.
        s.map(hit_style, background=[("active", HIT if hit_style == "Hit.TCheckbutton"
                                     else BG2)])
    s.map("TCheckbutton",
          background=[("active", BG2)],
          foreground=[("disabled", DIS_FG)])
    _install_check_indicator(s)


def _style_entries(s):
    """Text fields, including the read-only and invalid states."""
    s.configure("TEntry", fieldbackground=FIELD, foreground=FG, insertcolor=FG,
                borderwidth=1, bordercolor=BORDER, lightcolor=BORDER,
                darkcolor=BORDER, padding=scaled(2))
    s.map("TEntry",
          fieldbackground=[("disabled", DIS_BG), ("readonly", DIS_BG)],
          foreground=[("disabled", DIS_FG), ("readonly", DIS_FG)],
          bordercolor=[("disabled", DIS_BG), ("focus", ACC)],
          lightcolor=[("focus", ACC)], darkcolor=[("focus", ACC)])
    # a value that does not parse / is out of range (live validation)
    s.configure("Bad.TEntry", fieldbackground=FIELD, foreground=WARN,
                insertcolor=FG, borderwidth=2, bordercolor=WARN,
                lightcolor=WARN, darkcolor=WARN, padding=scaled(2))
    s.map("Bad.TEntry",
          fieldbackground=[("disabled", DIS_BG)],
          foreground=[("disabled", DIS_FG)])


def _style_comboboxes(s):
    """The closed combobox. Its POPDOWN is a classic Tk listbox - see below."""
    s.configure("TCombobox", fieldbackground=FIELD, background=BG2, foreground=FG,
                arrowcolor=MUT, borderwidth=1, bordercolor=BORDER,
                lightcolor=BORDER, darkcolor=BORDER, padding=scaled(2))
    s.map("TCombobox",
          fieldbackground=[("disabled", DIS_BG), ("readonly", FIELD)],
          foreground=[("disabled", DIS_FG)],
          arrowcolor=[("disabled", DIS_FG)],
          bordercolor=[("disabled", DIS_BG), ("focus", ACC)],
          # a readonly combobox keeps its text "selected" after a pick, which
          # rendered as a permanent highlight bar - paint it as normal text
          selectbackground=[("readonly", FIELD), ("!focus", FIELD)],
          selectforeground=[("readonly", FG), ("!focus", FG)])

    # NOTE: the profile picker is a plain readonly TCombobox on purpose - it used
    # to be a Menubutton + tk.Menu styled to imitate one, and the imitation could
    # never be finished: on Windows a tk.Menu is a native Win32 popup, so its
    # frame, its width and the highlight on the current entry are outside Tk's
    # reach. Two dropdowns on the same page must be the same widget.


def _style_scrollbars(s):
    """Scrollbars, which clam draws with three separate colours."""
    for orient in ("Vertical.TScrollbar", "Horizontal.TScrollbar"):
        s.configure(orient, background=SCROLL_BG, troughcolor=SCROLL_TROUGH,
                    bordercolor=SCROLL_TROUGH, arrowcolor=MUT,
                    darkcolor=SCROLL_BG, lightcolor=SCROLL_BG,
                    # one option under two names: Tk 9 calls it gripsize
                    gripcount=0, gripsize=0, borderwidth=0, relief="flat",
                    arrowsize=scaled(12))
        s.map(orient,
              background=[("disabled", DIS_BG), ("active", "#4b5468")],
              arrowcolor=[("disabled", DIS_BG)])


def _style_notebook(s):
    """The page tabs, and the tabs inside a page."""
    # clam paints a tab from several elements (Notebook.tab -> Notebook.padding ->
    # Notebook.focus -> Notebook.label) and marks the selected one by GROWING it
    # (an `expand` map). Recolouring the style alone only tinted the inner element,
    # leaving a small filled box inside a full-size slot plus a dashed focus ring.
    # So: own layout (no focus element), no size change, colour-only selection.
    try:
        s.layout("TNotebook.Tab", [
            ("Notebook.tab", {"sticky": "nswe", "children": [
                ("Notebook.padding", {"side": "top", "sticky": "nswe", "children": [
                    ("Notebook.label", {"side": "top", "sticky": ""})]})]})])
    except Exception as _exc:
        crashlog.note(_exc, "gui.theme")
    s.configure("TNotebook", background=BG, borderwidth=0, bordercolor=BG,
                lightcolor=BG, darkcolor=BG,
                tabmargins=(scaled(2), scaled(4), scaled(2), 0))
    tab_pad = (scaled(18), scaled(8))
    s.configure("TNotebook.Tab", background=BG2, foreground=MUT, font=(FONT, 9),
                padding=tab_pad, borderwidth=0, focuscolor=BG2,
                bordercolor=BG2, lightcolor=BG2, darkcolor=BG2)
    s.map("TNotebook.Tab",
          expand=[("selected", (0, 0, 0, 0))],          # no growing, no jumping
          padding=[("selected", tab_pad), ("active", tab_pad)],
          background=[("selected", ACC), ("disabled", DIS_BG), ("active", BTN_HOVER)],
          bordercolor=[("selected", ACC), ("disabled", DIS_BG), ("active", BTN_HOVER)],
          lightcolor=[("selected", ACC), ("disabled", DIS_BG), ("active", BTN_HOVER)],
          darkcolor=[("selected", ACC), ("disabled", DIS_BG), ("active", BTN_HOVER)],
          foreground=[("selected", "#0c1220"), ("disabled", DIS_FG), ("active", FG)],
          font=[("selected", (FONT, 9, "bold"))])
    # A notebook INSIDE a page (Statistics, Tools) is the level below the page tabs,
    # so its tabs are narrower: it reads as a level below, and the Tools row - seven
    # tools - fits the window. With the page tabs' padding it did not: in Polish on
    # Linux the row asked 762 px of 728, and ttk squeezed every tab and cut its label
    # (2026-10-26; tools/ci_gui_render.py now fails on a row that does not fit).
    # Colours and the bold selected tab come from TNotebook.Tab; the padding is its
    # own in every state, so the map above never hands a tab the wider one.
    sub_pad = (scaled(12), scaled(8))
    s.configure("Sub.TNotebook.Tab", padding=sub_pad)
    s.map("Sub.TNotebook.Tab", padding=[("selected", sub_pad), ("active", sub_pad)])
    s.configure("TPanedwindow", background=BG)
    s.configure("Sash", sashthickness=scaled(6), gripcount=0)


def _style_tables(s):
    """Every Treeview, its headings, and the button in its corner."""
    # Rows must grow with the font, otherwise text is clipped at 125%+. The frame is
    # clam's own, drawn in its light grey until it is told otherwise; around the table
    # the keyboard is in, it is the accent.
    s.configure("Treeview", background=BG2, fieldbackground=BG2, foreground=FG,
                borderwidth=0, rowheight=scaled(24), font=(FONT, 9),
                bordercolor=BORDER, lightcolor=BG2)
    s.map("Treeview", background=[("selected", CHOSEN)], foreground=[("selected", "#ffffff")],
          bordercolor=[("focus", ACC)], lightcolor=[("focus", BG2)])
    s.configure("Treeview.Cell", padding=(scaled(CELL_SIDE), 0))
    s.configure("Treeview.Heading", background=HEAD_BG, foreground=FG,
                font=(FONT, 9, "bold"), relief="flat", borderwidth=0,
                padding=(scaled(CELL_SIDE), scaled(4)))
    s.map("Treeview.Heading", background=[("active", BTN_BG)])
    # As much of a heading as the heading beside it, and no taller than one.
    s.configure("Columns.TButton", background=HEAD_BG, bordercolor=HEAD_BG,
                lightcolor=HEAD_BG, darkcolor=HEAD_BG, borderwidth=0, focuscolor=ACC,
                relief="flat", padding=0)
    s.map("Columns.TButton",
          background=[("pressed", BTN_HOVER), ("active", BTN_BG)],
          lightcolor=[("pressed", BTN_HOVER), ("active", BTN_BG)],
          darkcolor=[("pressed", BTN_HOVER), ("active", BTN_BG)],
          bordercolor=[("focus", ACC), ("active", BTN_BG)])
    # The "Columns" window's list: a box and a name, without the arrow a tree has.
    s.configure("Columns.Treeview", rowheight=scaled(26))
    try:
        s.layout("Columns.Treeview.Item", [
            ("Treeitem.padding", {"sticky": "nswe", "children": [
                ("Treeitem.image", {"side": "left", "sticky": ""}),
                ("Treeitem.text", {"side": "left", "sticky": ""})]})])
    except Exception as _exc:
        crashlog.note(_exc, "gui.theme")
    s.configure("Columns.Treeview.Item", padding=(scaled(CELL_SIDE), 0))


def _style_popdown(root):
    """The combobox popdown is a classic Tk listbox, so ttk styles do NOT reach it.

    It is configured through the option database instead, which needs a root -
    hence the odd signature: this is the one block that styles nothing on `s`.
    """
    if root is not None:
        try:
            root.option_add("*TCombobox*Listbox.background", FIELD)
            root.option_add("*TCombobox*Listbox.foreground", FG)
            root.option_add("*TCombobox*Listbox.selectBackground", ACC)
            root.option_add("*TCombobox*Listbox.selectForeground", "#0c1220")
            root.option_add("*TCombobox*Listbox.borderWidth", 0)
            root.option_add("*TCombobox*Listbox.highlightThickness", 0)
            root.option_add("*TCombobox*Listbox.font", (FONT, 9))
        except Exception as _exc:
            crashlog.note(_exc, "gui.theme")


def init_style(root=None):
    """Configure the shared ttk styles for the dark theme.

    A list of calls, in the order the blocks were written in. Split out of one
    167-line function on 2026-08-10: the size ratchet had pinned its ceiling to
    exactly this function, so any styling change reddened the suite, and the
    ratchet's documented answer is to move code out rather than raise the number.

    Proved to be a pure move: every ttk style's `configure`, `map` and `layout`
    plus the popdown's option entries were dumped before and after - 173 styles,
    byte-identical.
    """
    s = ttk.Style()
    try:
        s.theme_use("clam")
    except Exception as _exc:
        crashlog.note(_exc, "gui.theme")

    _style_surfaces(s)
    _style_buttons(s)
    _style_checkbuttons(s)
    _style_entries(s)
    _style_comboboxes(s)
    _style_scrollbars(s)
    _style_notebook(s)
    _style_tables(s)
    _style_popdown(root)
    return s


# Windows draws the title bar itself (DWM), and it only uses the dark variant if
# the window explicitly asks for it. Tk never does, so a freshly created window
# shows a LIGHT title bar until the first activation repaints it - which is why
# a dialog looked half-white until you clicked it.
DWMWA_USE_IMMERSIVE_DARK_MODE = 20        # 19 on Windows 10 builds < 19041

# The title bar is only half of what Windows draws for us. The SYSTEM MENU (the
# one behind the icon in the title bar, or Alt+Space) and the frame around a
# classic ``tk.Menu`` popup are painted by the system too, and they ignore the
# per-window DWM attribute above - they follow a PROCESS-WIDE dark-mode flag that
# lives in undocumented uxtheme exports. Without it a dark app shows a bright
# white system menu in every window (and a light rim around our context menus).
# The exports have no names, only ordinals:
_UXTHEME_SET_PREFERRED_APP_MODE = 135     # AllowDarkModeForApp(BOOL) on 1809
_UXTHEME_FLUSH_MENU_THEMES = 136          # drops the cached (light) menu theme
_PREFERRED_APP_MODE_FORCE_DARK = 2        # not "allow": our UI is dark ALWAYS,
# so following the system theme would leave a light menu on a light Windows.
_DARK_MODE_MIN_BUILD = 17763              # first build with these exports
_app_mode_applied = False


_GWL_STYLE = -16
_WS_MAXIMIZEBOX = 0x00010000


def disable_maximize(window):
    """Take the maximise button off the title bar. No-op off Windows.

    Tk can forbid resizing entirely (``resizable(False, False)``) but not
    maximising alone, and ``maxsize()`` still leaves a maximise button that
    "works" by snapping the window to the cap - which looks like a bug. Removing
    the style bit removes the promise.
    """
    user32 = winenv.user32()
    if user32 is None:
        return False
    try:
        window.update_idletasks()
        hwnd = user32.GetParent(window.winfo_id())
        get_long = getattr(user32, "GetWindowLongPtrW", None) or user32.GetWindowLongW
        set_long = getattr(user32, "SetWindowLongPtrW", None) or user32.SetWindowLongW
        # Reads and writes a STYLE, which is the one thing here that a missing
        # prototype was measured to get wrong (a WS_POPUP style comes back negative
        # under ctypes' default signed 32-bit restype) - see winenv.user32.
        style = get_long(hwnd, _GWL_STYLE)
        set_long(hwnd, _GWL_STYLE, style & ~_WS_MAXIMIZEBOX)
        # SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED
        user32.SetWindowPos(hwnd, None, 0, 0, 0, 0, 0x0002 | 0x0001 | 0x0004 | 0x0020)
        return True
    except Exception:
        return False


def apply_dark_app_mode():
    """Put the whole PROCESS in dark mode, for the parts Windows draws itself.

    Covers what ``apply_dark_titlebar`` cannot: the system menu behind the title
    bar icon, the frame Windows puts around a ``tk.Menu`` popup and the native
    file pickers. It is a process flag, not a window one, so calling it once is
    enough - every window created afterwards inherits it.

    Undocumented on purpose (these uxtheme exports have ordinals, no names), so
    it is gated on the build that introduced them and every failure is silent:
    the worst case is the light menu we already had. No-op off Windows.
    """
    global _app_mode_applied
    if _app_mode_applied or not sys.platform.startswith("win"):
        return False
    _app_mode_applied = True          # one attempt per process, success or not
    try:
        import ctypes
        if sys.getwindowsversion().build < _DARK_MODE_MIN_BUILD:
            return False
        uxtheme = ctypes.windll.uxtheme
        set_mode = uxtheme[_UXTHEME_SET_PREFERRED_APP_MODE]
        set_mode.restype = ctypes.c_int
        set_mode.argtypes = (ctypes.c_int,)
        set_mode(_PREFERRED_APP_MODE_FORCE_DARK)
        # Menu themes are cached per process and the cache is already filled with
        # the light one by the time we get here, so asking is not enough.
        flush = uxtheme[_UXTHEME_FLUSH_MENU_THEMES]
        flush.restype = None
        flush.argtypes = ()
        flush()
        return True
    except Exception as _exc:
        crashlog.note(_exc, "gui.theme")
    return False


def apply_dark_titlebar(window):
    """Ask DWM for a dark title bar on this window. No-op off Windows.

    Setting the attribute is not enough on its own: DWM only repaints the
    non-client frame on the next activation, so a window shown without being
    activated (a Toplevel opened while the main window keeps focus) sat there with
    a bright white bar until the user clicked it. Forcing a frame change right
    after makes DWM repaint the bar dark immediately - call this once the window is
    actually mapped (see PanelWindow.open).
    """
    user32, dwmapi = winenv.user32(), winenv.dwmapi()
    if user32 is None or dwmapi is None:
        return False
    # Piggy-backed here (it is a no-op after the first call) so that no window can
    # ever ask for a dark frame and still get a white system menu inside it.
    apply_dark_app_mode()
    try:
        import ctypes
        window.update_idletasks()
        hwnd = user32.GetParent(window.winfo_id())
        value = ctypes.c_int(1)
        for attribute in (DWMWA_USE_IMMERSIVE_DARK_MODE, 19):
            if dwmapi.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(value),
                                            ctypes.sizeof(value)) == 0:
                # SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED
                user32.SetWindowPos(hwnd, None, 0, 0, 0, 0,
                                    0x0002 | 0x0001 | 0x0004 | 0x0020)
                return True
    except Exception as _exc:
        crashlog.note(_exc, "gui.theme")
    return False


def style_text_box(box):
    """The look of a read-only ``tk.Text`` (the log, the licence list): ttk styles do not
    reach it."""
    box.configure(font=(MONO_FONT, 9), background=FIELD, foreground=MUT, insertbackground=FG,
                  relief="flat", borderwidth=0, highlightthickness=0)


def style_menu(menu):
    """Dark-theme a classic ``tk.Menu`` (ttk styles do not reach it).

    Only context menus use this now - a menu is never a stand-in for a dropdown
    (see the note next to the combobox styles in ``init_style``).
    """
    try:
        menu.configure(background=BG2, foreground=FG,
                       activebackground=ACC, activeforeground="#0c1220",
                       disabledforeground=DIS_FG, selectcolor=ACC,
                       borderwidth=0, relief="flat", activeborderwidth=0,
                       font=(FONT, 9))
    except Exception as _exc:
        crashlog.note(_exc, "gui.theme")
    return menu


# A context-menu entry the selected row cannot use. It is NOT Tk's
# state="disabled", on purpose: on Windows Tk draws a disabled label twice - first
# in the system's 3-D highlight colour, one pixel down and right, then in
# -disabledforeground (win/tkWinMenu.c, DrawMenuEntryLabel) - and no option turns
# the first pass off. On this dark menu that white copy wins, so an entry nobody
# could use read BLURRED and brighter than a live one (seen on a running build,
# 2026-09-24). The entry stays "normal" and is only coloured inert; every command
# behind such an entry checks the row itself, so a click on it does nothing.
MENU_ENTRY_INERT = {"foreground": DIS_FG, "activeforeground": DIS_FG,
                    "activebackground": LINE_C}
# "" hands each option back to the menu's own value, the one style_menu set
MENU_ENTRY_LIVE = {option: "" for option in MENU_ENTRY_INERT}


def set_menu_entry_available(menu, index, available):
    """Show context-menu entry ``index`` as usable for the selected row, or not.

    The one way a row menu greys an entry out (see ``MENU_ENTRY_INERT`` for why
    it is not Tk's own disabled state). The command behind the entry must still
    refuse a row it cannot act on - this changes how the entry looks, not what a
    click on it does.
    """
    menu.entryconfigure(index, **(MENU_ENTRY_LIVE if available else MENU_ENTRY_INERT))


POPDOWN_ROWS = 20                # ttk's own default popdown height, in rows


def popdown_height(values):
    """Rows to give a combobox popdown so a list that FITS gets no scrollbar.

    ttk adds the popdown scrollbar as soon as the list is longer than ``height``,
    and it renders as a light bar over the near-black dropdown - an eyesore for a
    list that would fit anyway. Asking for exactly as many rows as there are
    values removes it; past ``POPDOWN_ROWS`` we fall back to ttk's own default
    instead of growing a dropdown taller than the screen (the profile list is the
    only one the user can grow without limit).
    """
    return min(len(values), POPDOWN_ROWS)


POPDOWN_MIN_CHARS = 24            # what the profile picker was fixed at
POPDOWN_MAX_CHARS = 44            # past this the picker starts shoving its row


def letters_wide(text):
    """How many Latin letters wide ``text`` is on screen: a Chinese, Japanese or Korean
    character takes the room of two, and Tk gives a box its width in Latin digits."""
    return sum(2 if unicodedata.east_asian_width(ch) in "WF" else 1 for ch in str(text))


def popdown_width(values, minimum=POPDOWN_MIN_CHARS):
    """Characters to give a combobox so its LONGEST value still fits.

    The other half of ``popdown_height``: that one takes rows from how MANY
    values there are, this one takes width from how LONG they are. ttk sizes the
    popdown from the widget and never from its contents, so a fixed width
    truncates in silence - at the old hardcoded 24 the profile picker cut
    "Zapchane lacze domowe (bufferbloat)" off mid-word, in both languages, and
    nothing on screen said the name went on.

    Capped, because the profile list is the one a user can grow without limit:
    a profile name is whatever they typed, and the row also holds "Save as..."
    and "Delete".
    """
    longest = max(map(letters_wide, values), default=0)
    return max(minimum, min(longest + 2, POPDOWN_MAX_CHARS))


def unhighlight_combobox(event=None, widget=None):
    """Drop the selection AND the focus ring a readonly combobox keeps after a pick.

    A readonly combobox holds keyboard focus after a mouse selection, so the
    accent focus outline lingers as if the control were still active (it reads
    as "stuck highlighted"). Handing focus to its container clears the ring;
    keyboard users get it back the moment they Tab to it again.
    """
    target = widget if widget is not None else getattr(event, "widget", None)
    if target is None:
        return
    with crashlog.quiet("gui.theme"):
        target.selection_clear()
    with crashlog.quiet("gui.theme"):
        target.master.focus_set()


# -- hand-drawn checkbox indicator -------------------------------------------- #
_CHECK_IMAGES: list = []    # Tk only keeps a weak grip on PhotoImages
_INDICATOR_READY = [False]


def _tick_pixels(size):
    """Coordinates of the checkmark strokes for a box of ``size`` px."""
    points = []

    def stroke(x1, y1, x2, y2):
        steps = int(max(abs(x2 - x1), abs(y2 - y1))) or 1
        for i in range(steps + 1):
            points.append((int(x1 + (x2 - x1) * i / steps),
                           int(y1 + (y2 - y1) * i / steps)))

    stroke(size * 0.26, size * 0.50, size * 0.44, size * 0.68)
    stroke(size * 0.44, size * 0.68, size * 0.76, size * 0.30)
    return points


def _check_image(size, fill, border, tick=None, gap=0):
    """The indicator, drawn by hand, with ``gap`` transparent px of breathing room.

    The gap is part of the IMAGE on purpose. Padding on the image element is
    swallowed by clam's checkbutton layout (the label ends up glued to the box),
    and a padded, coloured spacer would be wrong on one of the two surfaces the
    checkbuttons live on (page vs card). A fresh Tk photo image is fully
    transparent, so the extra columns simply show whatever is behind them.
    """
    img = tk.PhotoImage(width=size + gap, height=size)
    try:
        img.put(border, to=(0, 0, size, size))
        img.put(fill, to=(1, 1, size - 1, size - 1))
        if tick:
            weight = max(2, size // 7)
            for x, y in _tick_pixels(size):
                img.put(tick, to=(x, y, min(size, x + weight), min(size, y + weight)))
    except Exception as _exc:
        crashlog.note(_exc, "gui.theme")
    return img


def check_images():
    """The checkbox as it is drawn everywhere, ``(clear, ticked)``, for a list that ticks
    its own rows. Two empty names where it could not be drawn: a row without a box still
    has its name, and the Space key still works."""
    return tuple(_CHECK_IMAGES[:2]) if len(_CHECK_IMAGES) >= 2 else ("", "")


def _install_check_indicator(style):
    """Replace clam's checkbox indicator with a crisp, DPI-scaled drawn box."""
    if _INDICATOR_READY[0]:
        return
    try:
        size = max(13, scaled(15))
        gap = max(6, scaled(8))                     # space between box and text
        off = _check_image(size, FIELD, BORDER, gap=gap)
        on = _check_image(size, ACC, ACC, "#0c1220", gap=gap)
        dis = _check_image(size, DIS_BG, DIS_BG, gap=gap)
        hot = _check_image(size, FIELD, ACC, gap=gap)
        _CHECK_IMAGES.extend([off, on, dis, hot])
        style.element_create("Bnt.Checkbutton.indicator", "image", off,
                             ("disabled", dis), ("selected", on), ("active", hot),
                             border=0, sticky="")
        style.layout("TCheckbutton", [
            ("Checkbutton.padding", {"sticky": "nswe", "children": [
                ("Bnt.Checkbutton.indicator", {"side": "left", "sticky": ""}),
                ("Checkbutton.focus", {"side": "left", "sticky": "w", "children": [
                    ("Checkbutton.label", {"sticky": "nswe"})]})]})])
        style.configure("TCheckbutton", padding=(0, scaled(2)))
        _INDICATOR_READY[0] = True
    except Exception:
        # any Tk/theme quirk: fall back to the built-in indicator rather than
        # ending up with a checkbutton that has no indicator at all
        _INDICATOR_READY[0] = False
