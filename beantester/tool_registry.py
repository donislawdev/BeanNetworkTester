"""The network tools of the program, as data: which there are, in which order, what each one needs.

One entry here = one tool, for every face of the program: the window, the old window, the rules about what
may be sent (``tests/test_no_telemetry.py``) and about what a system lacks (``tests/test_capabilities.py``).
Nothing of a tool is loaded to list it, so a list of a hundred costs what a list of ten does.

A new tool of the window: an entry in ``TOOLS``, ``window/core/toolbox/<id>.py`` (what it asks, does and says)
and its texts ``tools.<id>.*``. The page is the same for all of them. One whose results do not stand as tables
one under another names a file of ``window/pages/toolbox`` with ``State.VIEW``.
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class Group:
    id: str                         # stays: the settings file remembers the ones a person folded away

    @property
    def title(self):
        return f"tools.group.{self.id}"


@dataclass(frozen=True)
class Tool:
    id: str                         # stays: it is in the settings file and in the names of the texts
    group: str
    icon: str                       # a name of ``window/look/icons.py``
    sends: bool = False             # it puts something on the network, and ``sending`` says what and when
    needs: str = ""                 # a name of ``capabilities.py``; "" = it works on every system

    @property
    def title(self):
        return f"tools.{self.id}.tab"

    @property
    def about(self):
        """One sentence: what a person gets here."""
        return f"tools.{self.id}.about"

    @property
    def sending(self):
        return f"tools.{self.id}.sends"


NETWORK, HOME, COMPUTER, PROGRAM = "network", "home", "computer", "program"
# What a tool works on. "Home and games" is the network again, asked the way somebody asks who does not
# test networks for a living: one button, and a sentence for an answer.
GROUPS = tuple(Group(name) for name in (NETWORK, HOME, COMPUTER, PROGRAM))

# In the order they are shown, the most useful to someone who tests an application first.
TOOLS = (
    Tool("ping", NETWORK, "pulse", sends=True, needs="ping"),
    Tool("nat", NETWORK, "globe", sends=True),
    Tool("portscan", NETWORK, "scan", sends=True),
    Tool("devices", NETWORK, "devices", sends=True, needs="devices"),
    Tool("trouble", HOME, "question", sends=True, needs="ping"),
    Tool("loadlag", HOME, "queue", sends=True, needs="ping"),
    Tool("compare", HOME, "compare", sends=True, needs="ping"),
    Tool("sockets", COMPUTER, "list"),
    Tool("tcphealth", COMPUTER, "shield", needs="tcp_health"),
    Tool("portcheck", COMPUTER, "door"),
    Tool("adapters", COMPUTER, "monitor", needs="adapters"),
    Tool("exprtest", PROGRAM, "code"),
    Tool("diagnostics", PROGRAM, "report"),
)
TOOL_BY_ID = {tool.id: tool for tool in TOOLS}


def tools_in(group_id, tools=TOOLS):
    """The tools of one group, in the order of the list."""
    return tuple(tool for tool in tools if tool.group == group_id)
