"""The tools of the program, as the window sees them: which are open, which work, how a person arranged them.

What a tool IS stands in ``beantester/tool_registry.py``. What it remembers and does is its ``State``, one
file per tool in this package, loaded when the tool is first opened and kept until the program ends.
"""
import importlib

from .... import crashlog
from ....i18n import T, translate
from ....tool_registry import TOOL_BY_ID, TOOLS
from ..notify import Notifier
from ..pages import tool_page
from ..shelf import Shelf

FAVOURITES, FOLDED = "favourite_tools", "folded_tools"


class Toolbox:
    def __init__(self, program):
        self.program = program
        self.shelf = Shelf(program.ui, program.keep_ui, FAVOURITES, FOLDED)
        self.query = ""                 # what is typed into the search of the list
        self.states = {}                # id -> State of the ones opened so far
        self.changed = Notifier()       # ()  a tool started or ended its work
        self._were = frozenset(), False     # which tools worked, and whether any needed the clock

    def state(self, tool_id):
        """What this tool keeps, whatever happens to the window."""
        if tool_id not in self.states:
            made = importlib.import_module(f".{tool_id}", __name__).State(self.program, TOOL_BY_ID[tool_id])
            self.states[tool_id] = made
        return self.states[tool_id]

    def missing(self, tool_id):
        """Why this system cannot run the tool, for a person. None = it can."""
        from .... import capabilities        # it loads the module behind every need, and a start needs none of them
        reason = capabilities.why_not(TOOL_BY_ID[tool_id].needs)
        return reason and T(reason)

    # -- the work ------------------------------------------------------------------------------------ #
    @property
    def working(self):
        """The ids of the tools that work now. Not of one that ends by itself in a moment: its mark would
        only blink."""
        return frozenset(name for name, state in self.states.items() if state.working and state.STOP)

    @property
    def beats(self):
        """Does any of them need the clock of the window?"""
        return any(state.beats for state in self.states.values())

    def _each(self, call):
        """``call(state)`` for every tool. One that breaks is told about, and the others go on, as the session does."""
        for state in list(self.states.values()):
            self.program.safely(f"window.toolbox.{state.tool.id}", call, state)

    def tick(self):
        self._each(lambda state: state.beat() if state.beats else None)

    def shows(self, tool_id):
        """Is the page of this tool the one that is open?"""
        return self.program.page == tool_page(tool_id)

    def open_with(self, tool_id, start=False, **answers):
        """From a row of another page: this tool, with what stood in the row."""
        state = self.state(tool_id)
        if start:                       # what it did before gives way to what was asked for now
            state.stop()
        filled = state.fill(**answers)
        self.program.go(tool_page(tool_id))
        if filled and start:
            state.go()

    def settle(self):
        """Takes in what the workers of the tools left. On the window's thread."""
        self._each(lambda state: state.settle())
        self.look()

    def look(self):
        """Tells whoever shows it when another set of tools works than a moment ago, or needs the clock."""
        now = self.working, self.beats
        if now != self._were:
            over, self._were = self._were[0] - now[0], now
            self.changed.emit()
            for state in map(self.states.get, over):
                if state.achieved:
                    self.program.support.did(by_hand=state.halted)

    def closing(self):
        """The window goes away, and nothing may be sent after that."""
        if self.working:
            self.program.support.did(by_hand=False)
        for state in self.states.values():
            with crashlog.quiet(f"window.toolbox.{state.tool.id}"):
                state.stop()

    def forget_views(self):
        """The window is built again: whoever drew a tool is gone, what it does goes on."""
        self.changed.forget_views()
        for state in self.states.values():
            state.changed.forget_views()

    # -- the list -------------------------------------------------------------------------------------- #
    def favourites(self):
        """In the order of the list, so a tool is where it was yesterday."""
        return tuple(tool for tool in TOOLS if self.shelf.is_favourite(tool.id))

    def found(self, query):
        """The tools a search finds: by the name first, then by what stands in their description. English
        words count in every language, because that is what these things are called everywhere."""
        wanted = query.casefold().split()

        def said(*keys):
            return " ".join(words for key in keys for words in (T(key), translate(key, "en"))).casefold()

        def weight(tool):
            if all(word in said(tool.title) for word in wanted):
                return 0
            keys = (tool.title, tool.about, *((tool.sending,) if tool.sends else ()))
            return 1 if all(word in said(*keys) for word in wanted) else None

        ranked = [(at, tool) for tool in TOOLS if (at := weight(tool)) is not None]
        return tuple(tool for _at, tool in sorted(ranked, key=lambda one: one[0]))
