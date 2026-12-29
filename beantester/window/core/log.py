"""The log: what happened, in the order it happened. Any thread may write, the window's thread reads."""
import time
from collections import deque

from .notify import Notifier


class Log:
    def __init__(self, wake, keep):
        """``keep()`` = how many lines a person wants to keep."""
        self.wake, self.keep = wake, keep
        self.lines = deque()            # (time, words)
        self.count = 0                  # how many there have ever been: a view sees that it is behind
        self.changed = Notifier()       # ()
        self._new = deque()

    def say(self, words):
        self._new.append((time.strftime("%H:%M:%S"), str(words)))
        self.wake()

    def settle(self):
        """Takes in what the threads wrote. On the window's thread."""
        before = self.count
        while self._new:
            self.lines.append(self._new.popleft())
            self.count += 1
        extra = len(self.lines) - self.keep()       # above zero also when a person has just asked for fewer
        for _ in range(extra):
            self.lines.popleft()
        if self.count != before or extra > 0:
            self.changed.emit()

    def clear(self):
        self.lines.clear()
        self.changed.emit()

    def tail(self, most):
        """The last lines as text, for a report of a fault."""
        return ["  ".join(line) for line in list(self.lines)[-most:]]
