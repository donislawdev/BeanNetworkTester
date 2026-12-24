"""A tool that runs from its button to its end, or to Stop: the part such panels share.

Devices, Where is the problem?, Compare servers and Lag under load came in one change
(2026-12-24) and differ in what they ask and what they show. What they do NOT differ in is
here, once: the button that turns into Stop, the status line, the sentence with the answer
in large letters, the notes under it, Copy, and the run itself - kept against the window
(``base.job``), so a language change in the middle rebuilds the panel and not the run.

A panel says what is its own: ``fields`` (its inputs), ``work`` (what to run), ``tables``,
``show`` (an answer) and, where it has something to show while it works, ``show_running``.
"""
import time
from tkinter import ttk

from ...i18n import T, sentences
from ...nettools import Refused, portcheck
from .. import dialogs
from ..clipboard import copy_confirmed
from ..labels import first_gives_way, wrapping_label
from ..table_layouts import remember as remember_layout
from ..table_menu import CopyMenu
from ..theme import PAGE_WRAP_PAD, space
from ..tooltip import add_tooltip
from ..widgets import SortableTree
from .base import Poller, StatusLine, job, remembered

RUN = "run"
GOOD, WARN, BAD, PLAIN = "Good.TLabel", "Status.Warn.TLabel", "Status.Bad.TLabel", "TLabel"


def enable(widget, yes):
    """Let a ttk widget be used, or not."""
    widget.state(["!disabled"] if yes else ["disabled"])


class RunPanel:
    ID = LABEL = ""
    START = ""                  # i18n key of the button while nothing runs
    HELP: tuple[str, ...] = ()  # the "?" sheet's paragraphs

    @classmethod
    def help_keys(cls):
        return cls.HELP

    @classmethod
    def stop_window(cls, app):
        """The window is closing (``toolbox.stop_sending``): its run sends nothing more."""
        for progress in job(app, cls.ID).progress.values():
            if progress is not None:
                progress.stop()

    def __init__(self, app, parent):
        self.app = app
        self.job = job(app, self.ID)
        self.memory = remembered(app, self.ID)
        self.frame = ttk.Frame(parent)
        self.inputs = []            # closed while the tool works
        self.choices = []           # lists to choose from: closed while it runs
        self.with_answer = []       # open once there is an answer: Copy, Save
        fields, start, end = self._bar()
        self.fields(fields)
        dialogs.help_button(start, app.root, f"tools.{self.ID}.help_title", self.help_keys(),
                            f"tips.tools_{self.ID}_help").pack(side="left", padx=(0, space("inline")))
        self.run_btn = self.button(start, self.START, f"tips.tools_{self.ID}_run", self.run_or_stop)
        self.with_answer.append(self.button(end, "tools.common.copy", "tips.tools_common_copy",
                                            self.copy_report, side="right"))
        self.more(start, end)
        self.status = StatusLine(self.frame)
        self.status.label.pack(fill="x", padx=space("page"), pady=(space("row"), 0))
        self.summary = self.line(PLAIN)
        self.note, self._notes = self.line("Muted.TLabel"), ()
        self.tables()
        self.poller = Poller(self.frame, self.job, self._arrived)
        self._restore()

    # -- parts to build with ---------------------------------------------------- #
    def _bar(self):
        """``(fields, start, end)``: the inputs, the buttons right after them, and those at the
        right edge. In a narrow window the last input gives way (see ``first_gives_way``)."""
        bar = self.row()
        fields, start = first_gives_way(bar)
        end = ttk.Frame(bar)
        end.pack(side="right", before=fields.master)
        return fields, start, end

    def row(self):
        bar = ttk.Frame(self.frame)
        bar.pack(fill="x", padx=space("page"), pady=(space("row"), 0))
        return bar

    def button(self, bar, text_key, tip_key, command, side="left"):
        button = ttk.Button(bar, text=T(text_key), command=command)
        button.pack(side=side, padx=(0, space("inline")) if side == "left" else (space("inline"), 0))
        add_tooltip(button, tip_key)
        return button

    def entry(self, bar, label_key, var, width, tip_key):
        """A field remembered for the window. Enter in it starts the tool, never stops it."""
        ttk.Label(bar, text=T(label_key)).pack(side="left")
        entry = ttk.Entry(bar, textvariable=var, width=width)
        entry.pack(side="left", padx=(space("tight"), space("inline")))
        # Every change, not every key: text pasted with the mouse sends none (the middle
        # button on Linux).
        var.trace_add("write", lambda *_change: self.typed())
        entry.bind("<Return>", self._enter)
        add_tooltip(entry, tip_key)
        self.inputs.append(entry)
        return entry

    def line(self, style):
        label = wrapping_label(self.frame, "", style=style, pad=PAGE_WRAP_PAD)
        label.pack(fill="x", padx=space("page"), pady=(space("hair"), 0))
        return label

    def table(self, name, columns, rows, expand=True, menu=True, **options):
        """One of the panel's tables, sorted and laid out as the person left it. ``name`` is
        what its layout is remembered by."""
        holder = ttk.Frame(self.frame)
        holder.pack(fill="both" if expand else "x", expand=expand, padx=space("page"),
                    pady=(space("tight"), space("page") if expand else 0))
        prefix = f"{name}_"
        table = SortableTree(holder, columns, height=rows, sort=self.sort_of(name, columns),
                             on_sort=lambda sort: self._sorted(prefix, sort), **options)
        remember_layout(self.app, name, table)
        if menu:
            CopyMenu(self.app, self.frame, table, f"gui.toolbox.{self.ID}")
        return table

    def sort_of(self, name, columns):
        column = self.memory.get(f"{name}_sort", "")
        return {"col": column if column in columns else "",
                "reverse": bool(self.memory.get(f"{name}_reverse", ""))}

    def _sorted(self, prefix, sort):
        self.memory[f"{prefix}sort"] = sort["col"]
        self.memory[f"{prefix}reverse"] = "1" if sort["reverse"] else ""
        self.redraw()

    # -- what a tool says for itself --------------------------------------------- #
    def fields(self, bar):
        """The inputs, left of the "?"."""

    def more(self, start, end):
        """Buttons after the one that starts the tool, or at the right edge beside Copy."""

    def tables(self):
        """The tables under the notes."""

    def typed(self):
        """A field changed: keep what is typed, for a rebuild of the window."""

    def may_run(self):
        return True

    def new_progress(self):
        return portcheck.Progress()

    def work(self):
        """``call(progress) -> answer`` for the worker, out of the fields. ``Refused``, with
        its sentence, when they cannot be run."""
        raise NotImplementedError

    def running_text(self, progress):
        """The status line while it runs."""
        raise NotImplementedError

    def show(self, answer):
        raise NotImplementedError

    def show_running(self, progress):
        """What there is so far, at the page's tick."""

    def report(self, answer):
        """The answer as text, in English."""
        raise NotImplementedError

    def arrived(self, outcome):
        """The answer of another kind of work than the run (a list read, a name saved)."""

    # -- running ----------------------------------------------------------------- #
    def answer(self):
        return self.job.value.get(RUN)

    def running(self):
        """The run's progress while it runs, else None - while other work does too."""
        return self.job.progress.get(RUN) if self.job.busy() and self.job.doing == RUN else None

    def run(self):
        if self.job.busy() or not self.may_run():
            return
        try:
            call = self.work()
        except Refused as refused:
            self.status.refused(T(refused.user_key, **refused.user_args))
            return
        progress, before = self.new_progress(), self.answer()

        def answer():
            """What it found; stopped before it found anything, the answer from before stays."""
            found = call(progress)
            return before if found is None else found
        self.start(RUN, answer, progress)
        self.refresh()

    def start(self, kind, call, progress=None):
        """Put work on the tool's worker and wait for its answer."""
        self.job.run(kind, call, progress)
        self.sync()
        self.poller.start()

    def run_or_stop(self):
        progress = self.running()
        if progress is None:
            self.run()
            return
        progress.stop()
        self.refresh()

    def _enter(self, _event=None):
        self.run()
        return "break"

    # -- the page calls ------------------------------------------------------------ #
    def refresh(self):
        """The tick, while this tab is on screen."""
        progress = self.running()
        if progress is not None:
            self.status.working(T("tools.common.stopping") if progress.stopped
                                else self.running_text(progress))
            self.show_running(progress)
        self._say_notes()
        self.sync()

    def pending(self):
        return self.poller.now()

    def teardown(self):
        self.poller.cancel()

    # -- answers --------------------------------------------------------------------- #
    def _arrived(self, outcome):
        if outcome.kind != RUN:
            self.arrived(outcome)
        elif outcome.error:
            self.status.show(outcome)
        else:
            self._show_status(outcome)
            if outcome.value is not None:
                self.show(outcome.value)
        self.sync()

    def _restore(self):
        """A rebuilt panel shows the last answer, says what the last run said, and goes on
        waiting for one that is under way."""
        if self.answer() is not None:
            self.show(self.answer())
        done = self.job.last.get(RUN)
        if done is not None:
            if done.error:
                self.status.show(done)
            else:
                self._show_status(done)
        self.refresh()
        self.poller.start()

    def redraw(self):
        """The same answer again: in another order, or after a change that is not a run."""
        progress = self.running()
        if progress is not None:
            self.show_running(progress)
        elif self.answer() is not None:
            self.show(self.answer())

    def _show_status(self, outcome):
        at = time.strftime("%H:%M:%S", time.localtime(outcome.finished))
        progress = self.job.progress.get(RUN)       # the answer may be the one from before
        text = (T("tools.common.status_stopped", time=at) if progress and progress.stopped else
                T("tools.common.status_done", time=at, s=f"{outcome.elapsed_ms / 1000:.1f}"))
        self.status.label.config(text=text, style="Muted.TLabel")

    def say(self, lines, style=PLAIN, notes=()):
        """The answer in a sentence or two, and what is worth knowing under it. Each line is
        an i18n key with its arguments."""
        self.summary.config(text=sentences(T(key, **args) for key, args in lines), style=style)
        self._notes = notes
        self._say_notes()

    def _say_notes(self):
        """The notes, and a word about a session while one runs: it can start at any time."""
        session = [("tools.common.session_on", {})] if self.app.running else []
        text = sentences(T(key, **args) for key, args in [*self._notes, *session])
        if self.note.cget("text") != text:
            self.note.config(text=text)

    def sync(self):
        progress, busy = self.running(), self.job.busy()
        self.run_btn.config(text=T(self.START) if progress is None else T("tools.common.stop"))
        if busy:
            ready = progress is not None and not progress.stopped
        else:
            ready = self.may_run()
        enable(self.run_btn, ready)
        for widget in self.inputs:
            enable(widget, not busy)
        for box in self.choices:    # such a list opens again with "readonly", not "normal"
            box.config(state="disabled" if progress is not None else "readonly")
        for button in self.with_answer:
            enable(button, self.answer() is not None and not busy)

    def copy_report(self):
        answer = self.answer()
        if answer is not None and not self.job.busy():
            copy_confirmed(self.app, self.report(answer), T(self.LABEL), f"gui.toolbox.{self.ID}")
