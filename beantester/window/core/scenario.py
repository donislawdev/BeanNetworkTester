"""The scenario file a session plays: steps that change the network by themselves."""
from ...paths import scenarios_dir
from .notify import Notifier


class ScenarioChoice:
    def __init__(self):
        self.chosen, self.name, self._loop = None, "", False
        self.playing = ""               # the name of the one the session began with, "" without a session
        self.changed = Notifier()       # ()

    def use(self, scenario, name, loop=None):
        self.chosen, self.name = scenario, name if scenario else ""
        if loop is not None:
            self._loop = bool(loop)
        self.changed.emit()

    @property
    def loop(self):
        return self._loop

    @loop.setter
    def loop(self, on):
        self._loop = bool(on)
        self.changed.emit()

    def play(self, engine, settings, say):
        self.playing = self.name
        if self.chosen is not None:
            self.chosen.loop = self._loop
            engine.start_scenario(self.chosen, settings, log=say)

    folder = staticmethod(scenarios_dir)
