"""What the core asks the toolkit for: a question to the person, a file to choose, a call later.

The window brings its own desk (``shell/desk.py``). This one stands in before there is a window and
in the tests: it opens nothing and answers no.
"""


class Desk:
    def wake(self):
        """From any thread: something is ready, call ``State.settle`` on the window's thread soon."""

    def later(self, ms, call):
        """Call ``call()`` once, after ``ms``, on the window's thread."""

    def copy(self, _text):
        """Put the text on the clipboard. Did it get there?"""
        return False

    def flash(self):
        """Point at the window from behind another program."""

    def fault(self, title, text):
        """Say what went wrong in a window of its own."""

    def sure(self, _title, _text, _action):
        """Ask before something is lost. ``_action`` = what the button that does it says."""
        return False

    def save_path(self, _title, _folder, _name, _ext):
        """Where to save, or ""."""
        return ""

    def open_path(self, _title, _folder=""):
        """Which file to open, or ""."""
        return ""
