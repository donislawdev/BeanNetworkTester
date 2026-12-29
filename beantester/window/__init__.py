"""The new window (PySide6), built beside today's.

``BEAN_NEW_WINDOW=1`` opens it. Until it has everything the window in ``gui/`` has, it is for the
people who build it, so no option and no page of the documentation names it.

    core/      what the program is and does. No toolkit, not even on demand
    look/      themes, sizes, icons
    widgets/   the parts. They know look/, and neither core/ nor any page
    pages/     layout and bindings only
    shell/     the window around the pages. It knows no page by name

``tests/test_layering.py`` keeps it this way.
"""
import os

SWITCH = "BEAN_NEW_WINDOW"


def wanted():
    return os.environ.get(SWITCH) == "1"


def run():
    from .start import main
    return main()
