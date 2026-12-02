"""What every global-shortcut backend answers with (see the package's docstring).

Its own module so that a backend imports it without importing the package that
picks the backend - which would be a cycle (``tests/test_layering.py``).
"""
from typing import NamedTuple

OK = "ok"            # registered: a press will arrive
TAKEN = "taken"      # another program holds this combination
FAILED = "failed"    # the system refused it for another reason (``detail`` says)
PENDING = "pending"  # asked, no answer yet: the desktop may be asking the person (Linux)
UNAVAILABLE = "unavailable"   # this system has no way to give them at all

# What ``detail`` of a FAILED holds when the person can do something about it - the
# answers of the Linux helper (``person_helper``); Settings words each its own way.
NEEDS_ENTRY = "needs_entry"   # the desktop gives them only to a program in its menu
NOT_GIVEN = "not_given"       # the desktop answered without this combination
CANCELLED = "cancelled"       # the person closed the desktop's window without adding them
STOPPED = "stopped"           # the helper that held them stopped


class Registration(NamedTuple):
    action: str
    status: str
    detail: str = ""
