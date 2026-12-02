"""What every global-shortcut backend answers with (see the package's docstring).

Its own module so that a backend imports it without importing the package that
picks the backend - which would be a cycle (``tests/test_layering.py``).
"""
from typing import NamedTuple

OK = "ok"            # registered: a press will arrive
TAKEN = "taken"      # another program holds this combination
FAILED = "failed"    # the system refused it for another reason (``detail`` says)


class Registration(NamedTuple):
    action: str
    status: str
    detail: str = ""
