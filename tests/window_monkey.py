"""Random hands on the whole window: presses, typing, pages, dialogs, START and STOP.

Runs inside ``gui_harness.run_gui`` (the fake tkinter), driven by
``tests/test_fuzz_window.py``. In a real window an exception out of a button goes to the
crash log and the person sees only that nothing happened, so here each one is caught where
it is raised, with the steps that led to it.

Kept out on purpose: the Tools page (its buttons send traffic), system-wide shortcuts,
sounds, links, other programs, the driver. Sessions run on synthetic traffic.
"""
import itertools
import os
import random
import socket
import subprocess
import threading
import time
import tkinter as tk
import traceback
import webbrowser
from tkinter import filedialog, messagebox, simpledialog

import fake_tk
from beantester import crashlog, globalkeys, netlink, tcpreset
from beantester.gui import columns_dialog, csv_export, dialogs, sound
from beantester.gui.pages import conns
from beantester.gui.widgets.table_header import HeaderMenu
from beantester.synthetic import SyntheticDivert

TEXTS = ["", "0", "1", "50", "100", "-1", "1e400", "abc", "0.5", "80,443", "re:[", "10.0.0.0/8", "!",
         "chrome.exe", "1:100:50", "1e-309", "99999999999", " 7 ", "3,5", "nan", "\u0663", "\n",
         "re:(a+)+$", "::1", "-x", "*"]
NAMES = [None, "", "A", "\u0105\u0119 <b>", "x" * 300, "LTE", "  "]
# A row's menu entries that act on the session's REAL connections or go to the Tools page.
LEAVES_THE_WINDOW = ("RESET_INDEX", "HEALTH_INDEX", "PING_INDEX")
# A file saved into this folder, which is not there: the log says it, the crash log keeps it.
# Known by the folder's name in the message, so that any other fault of an export is a finding.
NOWHERE = "no such folder"


class _Event:
    x = y = x_root = y_root = 5
    width, height, delta, num, state = 700, 500, 120, 1, 0
    keysym = char = "a"

    def __init__(self, widget):
        self.widget = widget


def _under(widget, top):
    while widget is not None:
        if widget is top:
            return True
        widget = widget.master
    return False


def _refuse(*_args, **_kwargs):
    raise OSError("a test window starts no programs")


class Monkey:
    """One seed's worth of random hands on ``app``."""

    def __init__(self, app, root, seed, folder):
        self.app, self.root = app, root
        self.rng = random.Random(seed)
        self.steps, self.found, self._seen = [], [], set()
        self._texts = itertools.cycle(self.rng.sample(TEXTS, len(TEXTS)))
        self._as_it_was = {key: var.get() for key, var in app.vars.items()}
        self._table_file = os.path.join(folder, "connections.csv")
        self._no_outside_world(folder)
        real_start = app.engine.start
        app.engine.start = lambda filt, divert=None, duration=0, **kw: real_start(
            filt, divert=SyntheticDivert(seed=5), duration=duration)
        threading.excepthook = lambda a: self._note(a.exc_value, a.exc_traceback)

    def _no_outside_world(self, folder):
        """Everything that would leave this process, answered here instead."""
        rng, saved = self.rng, os.path.join(folder, "saved.json")
        shipped = [os.path.join("scenarios", name) for name in sorted(os.listdir("scenarios"))]
        nowhere = os.path.join(folder, NOWHERE, "x.csv")
        # A walk lasts two seconds and the table is rebuilt once in one: every tick, here.
        conns.rebuild_interval = lambda *_: 0
        columns_dialog.choose = self._any_columns
        webbrowser.open = webbrowser.open_new_tab = lambda *a, **k: True
        sound.play = lambda *a, **k: None
        globalkeys.backend = lambda *a, **k: None
        subprocess.Popen = _refuse
        for way_out in ("connect", "connect_ex", "sendto", "sendmsg"):
            setattr(socket.socket, way_out, self._locked(getattr(socket.socket, way_out, None)))
        tcpreset.reset = self._no_reset
        os.startfile = lambda *a, **k: None
        simpledialog.askstring = lambda *a, **k: rng.choice(NAMES)
        messagebox.askyesno = lambda *a, **k: rng.random() < 0.7
        filedialog.asksaveasfilename = lambda *a, **k: rng.choice(["", saved, nowhere])
        filedialog.askopenfilename = lambda *a, **k: rng.choice(["", saved, "README.md", *shipped])

    def _locked(self, really):
        """The second lock on the Tools page: a hand that got there is a finding, not a packet.

        What Linux is asked about itself (its adapters, what its kernel can do) goes through a
        socket too, to the kernel and no further, so it passes. The one message to it that does
        something, resetting a connection, is locked by itself (``_no_reset``)."""
        def send(sock, *args, **kwargs):
            if sock.family == netlink.AF_NETLINK:
                return really(sock, *args, **kwargs)
            ours = [f for f in traceback.extract_stack() if "beantester" in f.filename][-3:]
            self._add("something in the window tried to send to the network: "
                      + " > ".join(f"{os.path.basename(f.filename)}:{f.lineno} {f.name}" for f in ours))
            raise OSError("a test window sends nothing")
        return send

    def _no_reset(self, *_args):
        """The rows of a walk are made up, but the Sockets tool lists real connections."""
        self._add("something in the window tried to reset a connection of this computer")
        return tcpreset.Outcome(tcpreset.GONE)

    def _any_columns(self, _parent, labels, now, standard, _sort):
        """The "Columns" window, answered: cancelled, as it comes, or any order and choice."""
        order = self.rng.sample(sorted(labels), len(labels))
        hidden = frozenset(self.rng.sample(order, self.rng.randrange(len(order))))
        return self.rng.choice([None, standard[:2], now[:2], (tuple(order), hidden)])

    # -- what a hand can do: each returns (what it is, how to do it) -------------- #
    def _press(self, widgets):
        # not the scrollbars: Tk calls theirs with a position
        widget = self.rng.choice([w for w in widgets if callable(w.kw.get("command")) and "orient" not in w.kw])
        ticked = widget.kw.get("variable")
        if ticked is not None and isinstance(ticked.get(), (bool, int)) and "disabled" not in widget.states:
            ticked.set(not ticked.get())
        return f"press {widget.kw.get('text')!r}", widget.invoke

    def _type(self, widgets):
        widget = self.rng.choice([w for w in widgets if hasattr(w.kw.get("textvariable"), "set")
                                  and "disabled" not in w.states])
        offered = list(widget.kw.get("values") or ())
        text = self.rng.choice(offered if offered and self.rng.random() < 0.9 else TEXTS)

        def go():
            widget.kw["textvariable"].set(text)
            for sequence in ("<<ComboboxSelected>>", "<Return>", "<FocusOut>", "<KeyRelease>"):
                self._fire(widget, sequence)
        return f"type {text!r}", go

    def _export(self, _widgets):
        """The connections into a file that can be written. Left to chance, such a file and a
        table with rows in it did not meet once in four walks."""
        def go():
            asked = filedialog.asksaveasfilename
            filedialog.asksaveasfilename = lambda *a, **k: self._table_file
            try:
                worker = csv_export.export_connections(self.app)
            finally:
                filedialog.asksaveasfilename = asked
            if worker is not None:
                worker.join(30)
        return "export the connections", go

    def _fill_every_field(self, _widgets):
        """One text in every field of the form at once, a look at every page, and the fields as
        they were: left to chance, a field, the text it cannot take and the page that reads it
        meet once in thousands of steps."""
        text = next(self._texts)

        def go():
            fields = [key for key, was in self._as_it_was.items() if isinstance(was, str)]
            for key in fields:
                self.app.vars[key].set(text)
            self.app.pages["connections"].pause_var.set(False)      # a paused table reads nothing
            for page in self.app.pages:
                if page != "tools":
                    self.app.select_page(page)
                    self.app._tick()
            for key in fields:
                self.app.vars[key].set(self._as_it_was[key])
        return f"every field {text!r}", go

    def _event(self, widgets):
        widget, sequence = self.rng.choice([(w, s) for w in widgets for s in w.bindings if "Destroy" not in s])
        return f"{sequence} on {type(widget).__name__}", lambda: self._fire(widget, sequence)

    @staticmethod
    def _fire(widget, sequence):
        bound = widget.bindings.get(sequence)
        for func in list(bound) if isinstance(bound, (list, tuple)) else [bound]:
            if callable(func):
                func(_Event(widget))

    def _heading(self, _widgets):
        """A column carried about, or an entry of the menu on its heading - with the rows,
        and now and then the whole table, changing in the middle."""
        table = self.rng.choice([self.app.pages["connections"].table, self.app.pages["statistics"].events])
        header, column = table.header, self.rng.choice(list(table.columns))
        meanwhile = self.rng.choice([lambda: None, lambda: None, self.app._tick, self.app._build_ui])
        if self.rng.random() < 0.5:
            menu, entry = HeaderMenu(header), self.rng.choice([0, 1, 2, 4, 5, 6])

            def go():
                menu.show(column, 5, 5)
                meanwhile()
                menu.menu.commands[entry]["command"]()
            return f"heading menu, entry {entry} on {column}", go

        def go():
            header.drag.press(column, self.rng.randrange(700))
            for _ in range(4):
                header.drag.motion(self.rng.randrange(-50, 800))
                header.drag._scroll()
            meanwhile()
            self.rng.choice([header.drag.release, header.drag.cancel])()
        return f"heading {column} dragged", go

    def _row_menu(self, _widgets):
        """An entry of a connection's menu, chosen after the table has moved on."""
        page = self.app.pages["connections"]
        kept_out = {getattr(page, name) for name in LEAVES_THE_WINDOW}
        entry = self.rng.choice([at for at, what in enumerate(page.menu.commands)
                                 if "command" in what and at not in kept_out])
        column = self.rng.choice([None, *page.table.columns])

        def go():
            if page.table.items:
                key = page.table._key_of(self.rng.choice(page.table.items))
                page.table._open_row_menu(key, column, 5, 5)
                self.app._tick()
            page.menu.commands[entry]["command"]()
        return f"row menu, entry {entry} on {column}", go

    def _page(self, _widgets):
        page = self.rng.choice([name for name in self.app.pages if name != "tools"])
        return f"page {page}", lambda: self.app.select_page(page)

    def _session(self, _widgets):
        if self.app.running:
            return "STOP", self.app.session.stop
        return "START", self.app.session.start

    def _tick(self, _widgets):
        def go():
            for _ in range(3):
                self.app._tick()
                time.sleep(0.003)
        return "tick", go

    # -- the walk ------------------------------------------------------------------- #
    def _note(self, exc, trace):
        frames = traceback.extract_tb(trace)
        ours = [f for f in frames if "beantester" in f.filename] or frames[-1:]
        where = f"{os.path.basename(ours[-1].filename)}:{ours[-1].lineno} {ours[-1].name}"
        self._add(f"{type(exc).__name__}: {str(exc)[:200]} at {where}")

    def _add(self, what):
        if what not in self._seen:
            self._seen.add(what)
            self.found.append(f"{what}\n      after: {self.steps[-6:]}")

    def _look(self):
        for entry in crashlog.recent(50):
            if NOWHERE not in (entry.get("message") or ""):
                self._add(f"in the crash log: {entry.get('subsystem')} {entry.get('type')} {entry.get('message')}")
        if self.app.engine.fault:
            self._add(f"the session stopped: {self.app.engine.fault}")

    def run(self, steps):
        """``steps`` random steps, then STOP. What went wrong, [] when nothing did."""
        acts = [self._press] * 8 + [self._type] * 8 + [self._event] * 4 + [self._tick] * 4 \
            + [self._page] * 2 + [self._session] * 2 + [self._fill_every_field] * 2 \
            + [self._heading] * 3 + [self._row_menu] * 3 + [self._export]
        for _ in range(steps):
            tools = self.app.pages["tools"].frame       # asked each time: a new language builds new pages
            widgets = [w for w in fake_tk.walk(self.root) if getattr(w, "alive", True) and not _under(w, tools)]
            name, go = self.rng.choice(acts)(widgets)
            self.steps.append(name)
            # Here a dialog does not wait for its answer, so an OK pressed late would
            # become the answer of the next one.
            dialogs._result.clear()
            try:
                go()
            except Exception as exc:            # noqa: BLE001 - the finding itself
                self._note(exc, exc.__traceback__)
            self._look()
        self.app.session.stop()
        self.app.session.wait_until_settled()
        self._look()
        return self.found


def plant_nothing(_root):
    """The window as it ships."""


def plant_broken_buttons(root):
    """For the canary: buttons whose command raises, enough of them for a hand to hit one."""
    for _ in range(40):
        tk.Button(root, text="planted", command=lambda: [][1])


def plant_sending_buttons(root):
    """For the canary: buttons that send a packet, to an address reserved for documentation."""
    def send():
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as out:
            out.sendto(b"planted", ("192.0.2.1", 9))
    for _ in range(40):
        tk.Button(root, text="planted", command=send)


def plant_resetting_buttons(root):
    """For the canary: buttons that reset a connection, one no computer has."""
    for _ in range(40):
        tk.Button(root, text="planted", command=lambda: tcpreset.reset(tcpreset.Target(9, "192.0.2.1", 9)))


def plant_broken_export(_root):
    """For the canary: every file of connections fails while its rows are written."""
    csv_export._connection_cells = lambda *_: [][1]
