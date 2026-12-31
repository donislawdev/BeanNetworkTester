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

    def tell(self, _words, _good=True):
        """A word about what a press has just done, beside the place it was pressed at. It goes by itself."""

    def flash(self):
        """Point at the window from behind another program."""

    def fault(self, title, text):
        """Say what went wrong in a window of its own."""

    def sure(self, _title, _text, _action, _loses=True):
        """Ask first. ``_action`` = what the button that does it says; ``_loses``: something is gone after it."""
        return False

    def free(self):
        """Is the person in this window now, with nothing else open over it?"""
        return False

    def offer(self, _title, _text, _link, _after):
        """Something to take or to leave. ``_link``: (words, tip, what it does - it says "" or what went wrong)."""

    def name(self, _title, _text, _now):
        """A name that a person gives to something; "" takes it away. None = they changed their mind."""
        return None

    def note(self, _title, _text, _now, _longest):
        """A person's own words about something; "" takes them away. None = they closed the window."""
        return None

    def save_path(self, _title, _folder, _name, _ext):
        """Where to save, or ""."""
        return ""

    def open_folder(self, _path):
        """Show a folder of the program in the system's own window for files. Did the system take it?"""
        return False

    def open_path(self, _title, _folder=""):
        """Which file to open, or ""."""
        return ""
