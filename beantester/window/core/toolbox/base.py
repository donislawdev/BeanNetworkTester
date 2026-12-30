"""What every tool of the window is made of: what a person filled in, the work, and what it says about it.

A tool's own file says only what is its own. Its ``State`` stays when the window is built again in the
middle of the work, and nothing in it is written to the disk: what a person looks for on a network is theirs.
"""
import queue
import sys
import threading
import time
from typing import NamedTuple, Tuple

from .... import crashlog
from ....gui.tool_job import ToolJob
from ....i18n import T
from ....nettools import Refused, order, portcheck
from ..notify import Notifier
from ..specs import Ask, Column, Move

AREA = "window.toolbox"
# What the worker of a tool does: the work behind the button, and what has to be known before it starts.
PLAN, RUN = "plan", "run"
WORK = (PLAN, RUN)


def clock(stamp):
    return time.strftime("%H:%M:%S", time.localtime(stamp))


def moment(stamp):
    """The day as well: something that can be from yesterday."""
    return time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(stamp))


class Said(NamedTuple):
    """A sentence that waits to be read, so it is in the language the window has then."""
    key: str                    # "" = the words are here already, in ``args["text"]``
    args: dict                  # a ``Said`` among them is said in that language too

    def words(self):
        if not self.key:
            return self.args["text"]
        return T(self.key, **{name: one.words() if isinstance(one, Said) else one for name, one in self.args.items()})


def on_linux():
    """The help of some tools speaks of the commands and the settings of one system."""
    return sys.platform.startswith("linux")


def column(tool_id, key, text, width, number=False, title="", tip="", **more):
    """A column whose name and explanation are called like the tool and the column."""
    return Column(key, title or f"tools.{tool_id}.col.{key}", text, width, number,
                  tip or f"tips.tools_{tool_id}_col_{key}", **more)


def like(sample):
    """For ``says`` of a column: room for something as long as this, in whatever font the system has."""
    return (lambda: sample,)


A_MOMENT, A_MAC, AN_IPV4 = like("2028-12-28 20:28:28"), like("DD-DD-DD-DD-DD-DD"), like("255.255.255.255")
A_PID, PORTS = like("4194304"), like("60000-65535")


def why(fault):
    """What a refusal says for a person: one of ours names its key, a ``ValueError`` of the language of the
    expressions brings its words."""
    key = str(getattr(fault, "user_key", "") or "")
    return Said(key, getattr(fault, "user_args", None) or {}) if key else Said("", {"text": str(fault)})


class Stream:
    """Work that goes on until it is stopped, and tells what it finds on the way.

    A new one never waits for the last one, whose last question can take half a minute to be answered. That
    answer still counts while no new work was started: it was asked before Stop."""

    def __init__(self, name, wake):
        self.name, self.wake = name, wake
        self.running = False
        self._heard = queue.SimpleQueue()       # (whose, what was found, True when that was all of it)
        self._halt = threading.Event()          # of the last work; it is also how its words are known

    def start(self, work):
        """``work(tell, halt)`` on a thread of its own: ``tell(found)`` as often as it likes, and it ends soon
        after the event ``halt`` is set."""
        self.stop()
        halt = self._halt = threading.Event()
        self.running = True
        try:
            threading.Thread(target=self._go, args=(work, halt), name=self.name, daemon=True).start()
        except RuntimeError as fault:       # a computer out of threads: said like any other end of the work
            crashlog.note(fault, AREA)
            self._tell(halt, fault, True)

    def stop(self):
        self._halt.set()
        self.running = False

    def _go(self, work, halt):
        fault = None
        try:
            work(lambda found: self._tell(halt, found, False), halt)
        except BaseException as error:      # carried to the window's thread and said there
            if not isinstance(error, Refused):
                crashlog.note(error, AREA)
            fault = error
        self._tell(halt, fault, True)

    def _tell(self, halt, found, over):
        self._heard.put((halt, found, over))
        self.wake()

    def take(self, on_found, on_end):
        """On the window's thread: what was found since the last time, then ``on_end(fault or None)`` once.
        True when there was anything."""
        any_of_it = False
        while True:
            try:
                halt, found, over = self._heard.get_nowait()
            except queue.Empty:
                return any_of_it
            if halt is not self._halt:
                continue                    # of a run that another one took the place of
            any_of_it = True
            if over:
                self.running = False
                on_end(found)
            else:
                on_found(found)


class ToolState:
    ASKS: Tuple[Ask, ...] = ()          # in the order they are read
    MOVES: Tuple[Move, ...] = ()        # its buttons besides the main one
    GO = ""                             # what the button says; "" = the tool answers while a person types
    STOP = "tools.common.stop"          # what it says during the work; "" = it ends by itself in a moment
    COPY, COPY_TIP = "tools.common.copy", "tips.tools_common_copy"     # "" = there is no such button
    SAVE_TIP = ""                       # what "Save CSV" writes; "" = there is no such button
    FILLS = False                       # the results grow during the work, not only at its end
    VIEW = ""                           # its file in ``pages/toolbox``; "" = its tables, one under another

    def __init__(self, program, tool):
        self.program, self.tool = program, tool
        self.asked = {ask.key: ask.start for ask in self.ASKS}
        self.wrong = {}                 # a question -> ``Said``: what is wrong with its answer
        self.broken = None              # ``Said``: why the work failed
        self.halted = False             # did a person press the button in the middle of the work?
        self.tables = ()                # ``specs.Table`` of its results, in the order they are read
        self.orders = {}                # id of a table -> (its column, from the largest?)
        self.chosen = {}                # id of a table -> the key of the row whose details are shown
        self.unfolded = False           # does a person want to read ``details``?
        self.changed = Notifier()       # ()

    def wake(self):
        """From any thread: something waits for ``settle``."""
        self.program.desk.wake()

    # -- asked by a person --------------------------------------------------------------------------- #
    def answer(self, key, value):
        """What a person typed or chose. A complaint about it is out of date with the first letter."""
        self.asked[key] = value
        if self.wrong.pop(key, None):
            self.changed.emit()

    def fill(self, **answers):
        """The same, from another page: an address of a connection, for example. False = it works now, and
        what stands in its fields belongs to that work."""
        if self.working:
            return False
        self.asked.update(answers)
        self.wrong = {}
        self.changed.emit()
        return True

    def read(self, key, parse):
        """The answer as ``parse`` understands it, or None and the reason beside its field."""
        try:
            return parse(self.asked[key])
        except (Refused, ValueError) as fault:
            self.wrong[key] = why(fault)
            return None

    def ticked(self, *names):
        """Which of these boxes are ticked: one at least, or a sentence that asks for it."""
        chosen = tuple(name for name in names if self.asked[name])
        if not chosen:
            titles = [next(ask.title for ask in self.ASKS if ask.key == name) for name in names]
            self.wrong[names[0]] = Said("win.tool.tick_one", {
                "first": Said(titles[0], {}), "second": Said(titles[1], {})})
        return chosen

    @property
    def faults(self):
        """{question: what is wrong with its answer, for a person}"""
        return {key: said.words() for key, said in self.wrong.items()}

    def go(self):
        """Reads the answers and starts, unless one of them is wrong."""
        if self.working:
            return
        self.wrong, self.broken, self.halted = {}, None, False
        self.begin()
        self.tell()

    def begin(self):
        """Of the tool: reads what it needs with ``read`` and starts when ``wrong`` stayed empty."""

    def stop(self):
        """Of the tool. Also called when the program ends: nothing may be sent after it."""

    def halt(self):
        """The button, in the middle of the work."""
        self.halted = True
        self.stop()
        self.tell()

    def tell(self):
        self.changed.emit()
        self.program.tools.look()

    def failed(self, fault):
        """The work ended with ``fault``. Words of our own when it has them."""
        named = why(fault)
        if not isinstance(fault, Refused):
            named = Said("tools.common.failed", {"error": named if named.key else f"{type(fault).__name__}: {fault}"})
        self.broken = named

    def order(self, table_id, by, descending):
        """Another order of a table was asked for."""
        self.orders[table_id] = by, descending
        self.changed.emit()

    def choose(self, table_id, key):
        """A row was chosen, for a tool that shows its details."""
        if key != self.chosen.get(table_id):
            self.chosen[table_id] = key
            self.changed.emit()

    # -- its other buttons ------------------------------------------------------------------------------- #
    def can(self, _key):
        """May this button of ``MOVES`` be pressed now?"""
        return not self.working

    def move(self, key):
        """It was pressed. Of the tool."""

    def save(self):
        """The rows on the screen, into a file. Of the tool."""

    # -- time ---------------------------------------------------------------------------------------------- #
    def seen(self):
        """When its page comes to the front, then twice a second while it is there and ``beats``. A tool that
        shows what the system says now asks for it here."""

    def beat(self):
        """Twice a second, seen or not, while ``beats``."""

    @property
    def beats(self):
        """Does it need ``seen`` and ``beat`` now? Without it an idle window has no clock."""
        return self.working

    # -- what it does and says --------------------------------------------------------------------------- #
    @property
    def working(self):
        return False

    @property
    def achieved(self):
        """The work is over. Did it do what it was asked for?"""
        return not (self.wrong or self.broken)

    @property
    def live(self):
        """Is something still added to its chart?"""
        return self.working

    @property
    def stopping(self):
        """Stop was pressed, and the last question still waits for its answer."""
        return False

    def share(self):
        """How much of the work is done, from 0 to 1. None = nobody knows how long it takes."""
        return None

    def settle(self):
        """Takes in what the worker left. On the window's thread."""

    def lists(self):
        """{question: [(value, its words)]} for a list that is not the same all the time."""
        return {}

    def look_again(self, _key):
        """The list of this question was opened: what stands there may be out of date."""

    def hidden(self):
        """The questions that mean nothing with the other answers as they are."""
        return ()

    def rows(self, _table_id):
        """The rows of one of its ``tables``, in the order a person asked for."""
        return ()

    def steady(self, _table_id):
        """Do these rows answer the same question as the ones before? Then what a person reads may not move."""
        return True

    def why_empty(self, _table_id):
        """(title, sentence) when it has no rows for another reason than that nothing was asked yet."""
        return (T("tools.common.working"), "") if self.working else None

    def actions(self, _table_id, _item):
        """What the menu of a row offers below copying: [(words, what it does)], see ``DataTable``."""
        return ()

    def order_of(self, table_id):
        """(column, from the largest?) of one of its tables, as a person left it."""
        table = next(table for table in self.tables if table.id == table_id)
        return self.orders.get(table_id, (table.sort, table.descending))

    def ordered(self, table_id, rows, keys):
        """``rows`` by the column a person chose: ``keys`` is {column: what to compare}."""
        by, descending = self.order_of(table_id)
        return order.by(rows, keys[by], descending) if by in keys else rows

    def verdict(self):
        """(role of its colour, the answer in one sentence), or None when there is none yet."""
        if self.wrong:
            return "bad", " ".join(self.faults.values())
        return ("bad", self.broken.words()) if self.broken else self.outcome()

    def outcome(self):
        """Of the tool: the same, when the question was right and the work went well."""
        return None

    def figures(self):
        """[``Figure``]: the few numbers a person came for, each with its name."""
        return ()

    def says(self):
        """What else to know about the results, a sentence each."""
        return ()

    def status(self):
        """What it is doing, or when that was and what it was about: one line."""
        return ""

    def explains(self):
        """Of the tool: what the words in the results mean, and how they were made."""
        return ()

    def details(self):
        """What not everybody has to read, a sentence each. It waits behind a press, so the results are on the
        screen in a small window too."""
        return [*self.explains(), *([T(self.tool.sending)] if self.tool.sends else ())]

    def notes(self):
        """[(kind of a banner, words)]: what to know before the results are believed."""
        on = self.tool.sends and self.program.session.running
        return [("info", T("tools.common.session_on"))] if on else []

    @property
    def done(self):
        """Are there results to copy and to save?"""
        return False

    def report(self):
        """The results as text for the clipboard."""
        return ""

    def help(self):
        """The keys of the paragraphs behind the question mark."""
        return (f"tools.{self.tool.id}.help_body",)


def failure(outcome):
    """Why a worker gave no answer, in the words of the program when it has them."""
    named = Said(outcome.error_key, dict(outcome.error_args)) if outcome.error_key else None
    return Said("tools.common.failed", {"error": named or outcome.error})


class JobState(ToolState):
    """A tool with one question and one answer: its work is one call, on a worker of its own. The last answer
    stays until there is a newer one, also when the next try fails."""
    BLAMES = ""                         # the question a refusal of the worker is about: a name nobody knows
    BLAMES_FOR: dict[str, str] = {}     # key of a refusal -> the question it is about, when that is another one
    READS = False                       # it shows what the system says, so the first look at its page starts it

    def __init__(self, program, tool):
        super().__init__(program, tool)
        self.job = ToolJob(f"tool-{tool.id}", self.wake)
        self.session = ""               # what the session did to the last run, a key
        self.left = False               # the work was planned and not started

    # -- of the tool ----------------------------------------------------------------------------------- #
    def work(self):
        """Reads the answers and gives ``call(progress) -> the results``. Not used when ``wrong`` has anything."""

    def new_progress(self):
        return portcheck.Progress()

    def doing(self, _progress):
        """What it is doing now, in a sentence."""
        return T("tools.common.working")

    def planned(self, found):
        """What was looked for first is here: asks a person when it has to, and starts."""

    def flows(self, _result):
        """What the run sent, as the log of the session keys it."""
        return ()

    def about(self, _result):
        """What was asked, after when that was, because the fields can say something else by now: ["sentence"]."""
        return ()

    def arrived(self, outcome):
        """An answer of the worker that is not the one of ``RUN``."""

    def landed(self, result):
        """New results are here."""

    # -- the work ---------------------------------------------------------------------------------------- #
    @property
    def result(self):
        """What the last run that found anything gave."""
        return self.job.value.get(RUN)

    @property
    def progress(self):
        """How far the work is, while it goes on."""
        return self.job.progress.get(self.job.doing) if self.working else None

    @property
    def working(self):
        return self.job.busy() and self.job.doing in WORK

    @property
    def stopping(self):
        return self.working and self.progress.stopped

    @property
    def achieved(self):
        return super().achieved and not self.left

    @property
    def done(self):
        return self.result is not None and not self.working

    def seen(self):
        if self.READS and RUN not in self.job.last and not self.job.busy():
            self.go()

    def begin(self):
        call = self.work()
        if not self.wrong and call is not None:
            self.start(call)

    def plan(self, call):
        """``call(progress)`` finds out what has to be known before the work: the address of a name, for one."""
        progress, self.left = self.new_progress(), False
        self.job.run(PLAN, lambda: call(progress), progress)

    def start(self, call):
        progress, before = self.new_progress(), self.result
        self.session, self.left = "", False

        def ask():
            """Stopped before it found anything, the results from before stay."""
            found = call(progress)
            return before if found is None else found
        self.job.run(RUN, ask, progress)

    def stop(self):
        for progress in self.job.progress.values():
            if progress is not None:
                progress.stop()

    def share(self):
        progress = self.progress
        return progress.made / progress.planned if progress is not None and progress.planned else None

    def settle(self):
        outcome = self.job.collect()
        if outcome is None:
            return
        if outcome.kind not in WORK:
            self.arrived(outcome)
        elif outcome.error:
            self.blame(outcome)
        elif outcome.kind == RUN:
            self.session = seen_by_session(self.program, self.tool.id, self.flows(outcome.value))
            self.landed(outcome.value)
        elif outcome.value is None or self.job.progress[PLAN].stopped:
            self.left = True
        else:
            self.planned(outcome.value)
        self.tell()

    def blame(self, outcome):
        question = self.BLAMES_FOR.get(outcome.error_key, self.BLAMES)
        if outcome.error_key and question:
            self.wrong[question] = Said(outcome.error_key, dict(outcome.error_args))
        else:
            self.broken = failure(outcome)

    def status(self):
        progress = self.progress
        if progress is not None:
            return T("tools.common.stopping") if progress.stopped else self.doing(progress)
        if self.left:
            return T("win.tool.not_started")
        last, result = self.job.last.get(RUN), self.result
        if last is None or result is None:
            return ""
        if last.error or self.wrong or self.broken:
            return T("win.tool.from_before")
        return " ".join([self._when(last, self.was_stopped(result)), *self.about(result)])

    @staticmethod
    def _when(last, stopped):
        at, took = clock(last.finished), last.elapsed_ms
        if stopped:
            return T("tools.common.status_stopped", time=at)
        if took < 1000:
            return T("tools.common.done", time=at, ms=took)
        return T("tools.common.status_done", time=at, s=f"{took / 1000:.1f}")

    def was_stopped(self, result):
        """Did a person end the last run? Stop pressed in its last moment ends nothing, so the results say it
        when they know."""
        said = getattr(result, "stopped", None)
        return self.job.progress[RUN].stopped if said is None else said

    def notes(self):
        if self.working or not self.session or not self.program.session.running:
            return super().notes()
        return [("info", T(self.session))]


def seen_by_session(program, tool_id, flows):
    """The key of what the session did to these flows, by its own log of what it captured - never guessed from
    the settings. "" = nothing was sent, or nobody knows."""
    if not flows or not program.session.running:
        return ""
    with crashlog.quiet(AREA):
        seen = [program.session.engine.flow_packets(flow) for flow in flows]
        if any(packets and packets[1] for packets in seen):
            return f"tools.{tool_id}.session.impaired"
        if all(packets is None for packets in seen):
            return f"tools.{tool_id}.session.not_captured"
        return f"tools.{tool_id}.session.outside"
    return ""
