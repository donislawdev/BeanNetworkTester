"""This computer's name and addresses, for a report of a bug. Asked on a worker: a name service that does
not answer must not stop the window."""
import time

from ...gui.model_worker import AsyncModel
from ...utils import host_identity
from .notify import Notifier

AGAIN_S = 30.0                  # addresses change: another Wi-Fi, a VPN


class Host:
    def __init__(self, program):
        self.name = self.ipv4 = self.ipv6 = "-"
        self.changed = Notifier()       # ()
        self._asked = None
        self._model = AsyncModel(lambda _ask: host_identity(), name="host", done=lambda: program.desk.wake())

    def look(self):
        """While the addresses are on screen."""
        now = time.monotonic()
        if self._asked is None or now - self._asked >= AGAIN_S:
            self._asked = now
            self._model.request({})

    def settle(self):
        found = self._model.poll()
        if found is not None and found != (self.name, self.ipv4, self.ipv6):
            self.name, self.ipv4, self.ipv6 = found
            self.changed.emit()
