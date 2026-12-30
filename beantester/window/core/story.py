"""What a session did, from its start to its end: which network it imitated, with which values and whose traffic,
after every change, and which bugs a person marked on the way.

The one place that knows it. The details of the session, the list of events and the text for a report of a bug all
read it here, so they cannot tell three different stories. It is kept until the next session starts.
"""
from dataclasses import dataclass, replace

from ...i18n import T, current_language
from ..words import capital
from . import questions
from .events import note_of
from .networks import shown_name
from .summary import values_of
from .times import moment

MOST = 300                      # changes that are remembered: the start, the ones a bug was marked in, the last ones
SAID_APART = frozenset(("target", "seed", "duration"))     # these have a line of their own wherever a session is told
EMPTY = "-"


@dataclass(frozen=True, eq=False)
class Stage:
    """The session between two changes."""
    at: float                   # seconds since the start
    network: str                # the ready network or a person's own one, "" = values nobody gave a name
    settings: dict


@dataclass(frozen=True)
class Bug:
    number: int                 # the first one of the session is 1
    stage: Stage                # what ran when it was seen
    event: tuple                # with the words it has now. The log of the engine keeps only the last thousands


class Story:
    def __init__(self, program):
        self.program = program
        self.stages, self.scenario = [], ""
        self.changes = 0        # all there were, also those no longer in ``stages``
        self.version = 0        # moves with every change, for whoever keeps the words
        self._bugs = {}         # (seconds, date and time) of its event -> Bug
        self._begun = {}        # the second of a change -> the stage since then

    # -- told by the session ---------------------------------------------------------------------------------- #
    def begin(self, settings, scenario=""):
        self.stages, self.scenario = [self._stage(0.0, settings)], scenario
        self._bugs, self._begun, self.changes = {}, {}, 0
        self.version += 1

    def change(self, at, settings):
        """New settings were applied. The same ones again, by the keys or by a second press, are no change, and the
        list of events still says what they were."""
        self.version += 1
        if settings != self.stages[-1].settings:
            self.stages.append(self._stage(at, settings))
            self.changes += 1
        self._begun[at] = self.stages[-1]
        if len(self._begun) > MOST:
            del self._begun[next(iter(self._begun))]
        if len(self.stages) > MOST:
            told = [one.stage for one in self._bugs.values()]
            spare = next((place for place, one in enumerate(self.stages[:-1]) if place and one not in told), None)
            if spare is not None:
                del self.stages[spare]

    def mark(self, event):
        """A bug was marked, now. Twice within a hundredth of a second is one press."""
        self._bugs.setdefault(tuple(event[:2]), Bug(len(self._bugs) + 1, self.stages[-1], event))
        self.version += 1

    def noted(self, event):
        """``event`` has other words now."""
        bug = self.about(event)
        if bug is not None:
            self._bugs[tuple(event[:2])] = replace(bug, event=event)
            self.version += 1

    def _stage(self, at, settings):
        return Stage(at, self.program.form.network_of(settings), dict(settings))

    # -- read --------------------------------------------------------------------------------------------------- #
    @property
    def told(self):
        """Has there been a session?"""
        return bool(self.stages)

    def begun_at(self, at):
        """The part of the session since the change ``at`` so many seconds after its start. None = not remembered."""
        return self._begun.get(at)

    def about(self, event):
        """What is known of a bug besides its note."""
        return self._bugs.get(tuple(event[:2]))

    def bugs(self):
        """[event] of the bugs, in the order they were marked."""
        return [bug.event for bug in self._bugs.values()]

    @property
    def bug_count(self):
        return len(self._bugs)

    # -- in words ----------------------------------------------------------------------------------------------- #
    def network(self, stage):
        """What was imitated, by its name."""
        if self.scenario:
            return self.scenario
        if not self.program.form.anything_set(stage.settings):
            return T("win.story.watched")
        return shown_name(stage.network) if stage.network else T("win.story.own")

    def values(self, stage):
        """[(id, name, value)] of everything that was set."""
        return [one for one in values_of(self.program, stage.settings) if one[0] not in SAID_APART]

    def in_line(self, stage):
        """"Weak WiFi: Latency 80 ms, Loss 2%"."""
        said = ", ".join(f"{name} {value}" for _key, name, value in self.values(stage))
        network = self.network(stage)
        return f"{network}: {said}" if said else network

    def simulated(self):
        """[(id, name, what it says, tip)] of the network, as it was last."""
        if not self.told:
            return [("network", T("win.tab.network"), EMPTY, "")]
        stage = self.stages[-1]
        out = [("network", T("win.tab.network"), self.network(stage), "")]
        out += [(key, name, value, "") for key, name, value in self.values(stage)]
        out.append(("whose", T("win.story.whose"), questions.whose(stage.settings), ""))
        if self.changes:
            out.append(("changes", T("win.story.changes"), str(self.changes), T("win.story.changes_tip")))
        return out

    def name(self, event):
        """"Bug 2"."""
        return T("win.bug.number", n=self.about(event).number)

    def bug(self, event):
        """"Bug 2: The photo did not load"."""
        note = note_of(event)
        return f"{self.name(event)}: {note}" if note else f"{self.name(event)}, {T('win.bug.no_note')}"

    def marked(self, most):
        """([(id, name, what it says, tip)] of the last ``most`` bugs, how many came before them). With the network
        of each when there was more than one: the last one stands right beside them."""
        found, out = self.bugs(), []
        for event in found[-most:]:
            words = note_of(event) or capital(T("win.bug.no_note"), current_language())
            if self.changes:
                words += f" · {self.network(self.about(event).stage)}"
            out.append((self.name(event), f"{self.name(event)}  ·  {moment(event[0])}", words, ""))
        return out, max(0, len(found) - most)

    def named(self, name):
        """The event of the bug with this id of ``marked``, None = it is not in the list any more."""
        return next((event for event in self.bugs() if self.name(event) == name), None)
