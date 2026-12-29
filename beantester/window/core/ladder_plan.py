"""The path ladder being made: the addresses typed so far, the steps they give, and the file."""
import os
import threading

from ... import crashlog, jsonfile, ladder, paths
from ...adapters import gateways
from ...i18n import T
from .notify import Notifier

FILE_NAME = "path-ladder.json"
# (name, the words before the field)
ADDRESSES = (("peer", ladder.PEER), ("public", ladder.PUBLIC), ("turn", ladder.RELAY))
AREA = "window.ladder"


class LadderPlan:
    folder = ""                         # of the last ladder saved while the program runs

    def __init__(self, program):
        self.program = program
        found = self._found()
        self.filled = any(found)        # the addresses come from the calls on the Connections page
        self.typed = {**dict(zip((name for name, _words in ADDRESSES), found, strict=True)),
                      "hold": str(ladder.HOLD_DEFAULT)}
        self.steps, self.fault, self.warning = None, "", ""
        self.changed = Notifier()       # ()
        self._routers = frozenset()
        self._read()

    def _found(self):
        """The window must open whatever becomes of this."""
        try:
            return ladder.suggestions(self.program.session.engine.connections_snapshot(limit=None))
        except Exception as error:
            crashlog.note(error, AREA)
            return "", "", ""

    def look_for_routers(self):
        """In a thread of its own. The answer comes with ``Desk.wake``."""
        def work():
            try:
                self._routers = gateways()
            except Exception as error:          # without it there is only no warning
                crashlog.note(error, AREA)
            self.program.settled.append(self._read)
            self.program.desk.wake()
        threading.Thread(target=work, name="ladder-routers", daemon=True).start()

    def put(self, name, text):
        self.typed[name] = text
        self._read()

    def _read(self):
        try:
            self.steps, self.fault = ladder.rungs(**self.typed), ""
        except ladder.LadderError as error:
            self.steps, self.fault = None, str(error)
        hit = next((one for one in self._all_addresses() if one in self._routers), None)
        self.warning = T("ladder.gateway", value=hit) if hit else ""
        self.changed.emit()

    def _all_addresses(self):
        for name, words in ADDRESSES:
            try:
                yield from ladder.addresses(self.typed[name], words)
            except ladder.LadderError:          # half typed: it cannot be anyone's address yet
                continue

    def lines(self):
        return ladder.lines(self.steps) if self.steps else []

    def save(self):
        """Where the person put it, or "" when they did not, or when it could not be written."""
        path = self.program.desk.save_path(T("dialogs.save_ladder"), self.folder or paths.user_data_dir(),
                                           FILE_NAME, ".json")
        if not path:
            return ""
        problem = jsonfile.write_json(path, ladder.scenario(self.steps))
        if problem is not None:
            self.program.desk.fault(T("log.error"), f"{T('dialogs.ladder_not_saved')}: {problem}")
            return ""
        paths.hand_back(path)
        LadderPlan.folder = os.path.dirname(path)
        return path
