"""The whole program behind the window. The window is thrown away and built again (another size, another
language), and this stays: the form, the session, the log, what was typed into a search."""
from collections import deque

from ... import capture_backend, crashlog, driver
from ...gui import assistant_link, crash, global_shortcuts
from ...gui.links import DONATE, open_page
from ...gui.profiles import ProfileStore
from ...gui.ui_state import UiStateStore
from ...i18n import T, current_language, set_language
from ...paths import prepare_user_data
from . import keys
from .connections import Connections
from .desk import Desk
from .events import Events
from .form import Form
from .host import Host
from .last_programs import LastPrograms
from .log import Log
from .networks import Networks, shown_name
from .notify import Notifier
from .pages import PAGES, PLACES, place_of
from .prefs import Prefs
from .samples import Samples
from .scenario import ScenarioChoice
from .session import Session
from .shared import SharedApp
from .support import Support
from .tables import OWN_TABLES, TABLES
from .shelf import Kept
from .story import Story
from .toolbox import FOLDED as FOLDED_TOOLS
from .toolbox import Toolbox
from .warnings import Warnings

TICK_MS = 500
CLOCK_WINDOW = "countdown_window"
CLOSING = "window.close"            # where a fault of the end is said to be from
# What of the layout the settings file remembers. The page is not in it: the person is on one now.
OPEN_CARDS, FOLDED_RAIL = "open_cards", "folded_rail"
LAYOUT = ("main_window", "overlay.pos", "conn_sort", "event_sort", OPEN_CARDS, FOLDED_TOOLS, FOLDED_RAIL)


class State:
    def __init__(self, open_divert=None):
        problems = prepare_user_data()
        self.desk = Desk()
        self.ui = UiStateStore()
        language = self.ui.get("language")
        if language:
            set_language(language)
        self.prefs = Prefs(self.ui, self.keep_ui)
        self.log = Log(lambda: self.desk.wake(), lambda: self.prefs["log_lines"])
        self.networks = Networks(ProfileStore(), self.ui, self.log.say, self.keep_ui)
        self.last_programs = LastPrograms(self.ui, self.keep_ui)
        self.form = Form(self.networks)
        self.scenario = ScenarioChoice()
        self.samples = Samples(self)
        self.session = Session(self, open_divert)
        self.connections = Connections(self)
        self.events, self.story, self.host = Events(self), Story(self), Host(self)
        self.warnings = Warnings(self)
        self.tools = Toolbox(self)
        self.open_cards = Kept(self.ui, self.keep_ui, OPEN_CARDS)   # rarely needed parts a person keeps open
        self.app = SharedApp(self)
        self.support = Support(self, counts=open_divert is None)
        self.may_capture = self._rights()
        page = self.ui.get("page")
        self.card = ""                  # the setting a page is asked to show, once
        self.page = page if page in PAGES else PLACES[0].id
        self.left_at = {place_of(self.page): self.page}     # a place -> the page of it that was open last
        self.kept = {}                  # what a page wants to find again after the window was built anew
        self.moved = Notifier()         # ()  another page was asked for
        self.unarranged = Notifier()    # ()  the window's own place and its tables are to be as at first
        self.settled = deque()          # calls other threads left for the window's thread
        self._told = set()              # the faults that already had a window of their own
        self._say_hello(problems)
        crash.install(self.app)

    # -- the start ----------------------------------------------------------------------------------- #
    def _rights(self):
        try:
            return bool(capture_backend.current().has_capture_rights())
        except Exception as error:      # not known: no false alarm
            crashlog.note(error, "window.state")
            return True

    def _say_hello(self, problems):
        note = capture_backend.current().startup_note(self.may_capture)
        if note:
            self.log.say(T(note))
        # Installed, not imported: the import costs a tenth of a second before the window is there.
        self.log.say(T("win.log.ready" if driver.pydivert_available(load=False) else "log.no_pydivert"))
        for problem in problems:
            self.log.say(f"{T('log.data_files_problem')}: {problem}")
        for store, words in ((self.networks.store, "log.profiles_problem"), (self.ui, "log.ui_state_problem")):
            if store.problem:
                self.log.say(f"{T(words)}: {store.problem}")
                store.problem = None

    def open(self):
        """The window is on the screen: what was not needed for that."""
        if self.prefs["restore_profile"]:
            self._last_network()
        assistant_link.sync(self.app)
        global_shortcuts.sync(self.app)

    def _last_network(self):
        name = str(self.ui.get("profile") or "")
        if self.networks.get(name):
            self.form.load_network(name)
        elif name:                      # deleted, or the file was damaged: nothing to carry along
            self.ui.set("profile", "")

    def keep_ui(self):
        """Writes the settings file now, and says so when it cannot. Gives back what went wrong, or None."""
        problem = self.ui.persist()
        if problem:
            self.log.say(f"{T('dialogs.not_saved')}: {problem}")
        return problem

    # -- while it lives --------------------------------------------------------------------------------- #
    def settle(self):
        """Takes in what the other threads left. On the window's thread, after ``Desk.wake``."""
        self.log.settle()
        self.session.settle()
        self.connections.settle()
        self.host.settle()
        self.tools.settle()
        while self.settled:
            self.settled.popleft()()
        self.log.settle()               # what the two above said

    def hand_over(self, call):
        """From any thread: ``call()`` on the window's thread, with its next turn."""
        self.settled.append(call)
        self.desk.wake()

    def tick(self):
        """Never raises: a broken tick must not leave a window that stopped looking at its session.

        ``settle`` comes with the next turn of the window, not from here: it may ask a person something, and a
        clock does not strike again until its last stroke is over."""
        self.safely("window.tick", self._tick)

    def _tick(self):
        self.desk.wake()
        self.session.look()
        self.tools.tick()
        if self.session.running:
            self.samples.take()
        self.warnings.look()
        crash.leave_breadcrumb(self.app)

    def safely(self, source, call, *args):
        """``call(*args)``. What breaks in it is told to the person and stops nothing else."""
        try:
            call(*args)
        except Exception as error:
            self.fault(error, source)

    def fault(self, error, source="window"):
        """Something of the window itself broke. The session goes on: it is not the one that is ill.

        One window for one fault: a fault in something drawn over and over would bury the person."""
        record = crashlog.record(error, source=source) or {}
        words = " ".join(str(error).split()) or type(error).__name__
        self.log.say(T("log.ui_error", e=f"{type(error).__name__}: {words}"))
        fingerprint = record.get("fingerprint", type(error).__name__)
        if fingerprint not in self._told:
            self._told.add(fingerprint)
            # a moment later: a window must not open from inside the drawing of another one
            self.desk.later(0, lambda: self.desk.fault(T("dialogs.internal_error_title"),
                                                       T("dialogs.internal_error", e=words)))

    # -- asked by a person --------------------------------------------------------------------------------- #
    def go_to_place(self, place):
        """A press in the rail: back to where a person was in that place - a tool still at work, say. From
        inside the place it leads to its first page, as the way back above the heading does."""
        self.go(place if place == place_of(self.page) else self.left_at.get(place, place))

    def go(self, page, card=""):
        """``card`` = the setting to show there, by the name of its section."""
        if page in PAGES and (page != self.page or card):
            self.page, self.card = page, card
            self.left_at[place_of(page)] = page
            self.ui.set("page", page)
            self.moved.emit()

    def choose_network(self, name):
        """Fills in the form. It is remembered as the last one, and a running session is not touched."""
        self.form.load_network(name)
        self.ui.set("profile", name)
        self.keep_ui()
        self.log.say(T("win.log.network", name=shown_name(name)))

    def copy(self, text, name):
        """Onto the clipboard, and the log says ``name`` was copied - or that it was not."""
        self.log.say(f"{T('log.copied')}: {name}" if self.to_clipboard(text) else T("win.log.not_copied"))

    def to_clipboard(self, text):
        """Said where the person has just pressed: nobody looks for it in the log at the bottom."""
        done = self.desk.copy(text)
        self.desk.tell(T("win.copied") if done else T("win.log.not_copied"), done)
        return done

    def follow(self, page):
        """Opens a page of the web in the browser. Returns "", or why there is nothing to see there, with the
        address."""
        said = []

        def say(line):
            said.append(line)
            self.log.say(line)
        if page is DONATE:
            self.support.done()         # whoever finds the way by themselves is not asked
        return "" if open_page(page, say) else said[-1]

    def say_not_applied(self):
        if self.session.running:
            self.log.say(T("log.apply_needed"))

    def set_language(self, code):
        if code != current_language():
            set_language(code)
            self.ui.set("language", code)
            self.keep_ui()
            return True
        return False

    def forget_layout(self):
        """Where the window stood, what was folded or open in it, how the tables were arranged and sorted."""
        if not self.desk.sure(T("dialogs.reset_layout_title"), T("win.set.reset_ask"), T("win.set.reset")):
            return
        for key in LAYOUT:
            self.ui.data.pop(key, None)
        self.ui.set(TABLES, {name: kept for name, kept in self.ui.get(TABLES).items()
                             if not name.startswith(OWN_TABLES)})
        self.keep_ui()
        self.connections.first_order()
        self.events.first_order()
        self.log.say(T("log.layout_reset"))
        self.unarranged.emit()

    def toggle_clock(self):
        on = not self.prefs[CLOCK_WINDOW]
        self.prefs.put(CLOCK_WINDOW, on)
        self.log.say(T("log.session_window_on" if on else "log.session_window_off"))

    def fire(self, action):
        keys.fire_everywhere(self, action)

    # -- the end --------------------------------------------------------------------------------------------- #
    def closing(self):
        """From here nothing may start. Before the window goes out of sight."""
        self.session.closing = True
        self.support.ended(by_hand=False)       # a session that still runs is over now
        self.tools.closing()
        with crashlog.quiet(CLOSING):
            assistant_link.close(self.app)
            global_shortcuts.close(self.app)

    def close(self):
        """The window is out of sight: this may take seconds. The driver is let go last of all that can
        hang, because while it is loaded the system holds its file."""
        with crashlog.quiet(CLOSING):
            self.session.engine.stop()
        with crashlog.quiet(CLOSING):
            driver.release_on_exit(lambda line: self.log.say(f"{T('log.driver')}: {line}"))
        self.ui.persist()
