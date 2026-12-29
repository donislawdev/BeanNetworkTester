"""Cutting a text to the place it goes to. Known to the core and to the widgets, knows neither."""

MENU_VALUE = 40         # letters of a value that a menu repeats


def one_line(text):
    """A cell for a spreadsheet: a tab or a line break inside it would start another cell."""
    return " ".join(str(text).split())


def short(text):
    """A value from a cell, made to fit a menu."""
    text = one_line(text)
    return text if len(text) <= MENU_VALUE else text[:MENU_VALUE - 3] + "..."
