"""Cutting a text to the place it goes to. Known to the core and to the widgets, knows neither."""

MENU_VALUE = 40         # letters of a value that a menu repeats


def one_line(text):
    """A cell for a spreadsheet: a tab or a line break inside it would start another cell."""
    return " ".join(str(text).split())


def capital(title, language=""):
    """A heading begins with a large letter, also where the same words stand small in the old window. Turkish
    has two letters i."""
    first = "\N{LATIN CAPITAL LETTER I WITH DOT ABOVE}" if language == "tr" and title.startswith("i") else title[:1].upper()
    return first + title[1:]


def bare(name):
    """The name of a field without the colon it has where the field stands behind it: French puts a space
    before that sign, Chinese and Japanese have a wide one."""
    return name.rstrip(" :\N{FULLWIDTH COLON}\N{NO-BREAK SPACE}\N{NARROW NO-BREAK SPACE}")


def short(text):
    """A value from a cell, made to fit a menu."""
    text = one_line(text)
    return text if len(text) <= MENU_VALUE else text[:MENU_VALUE - 3] + "..."
