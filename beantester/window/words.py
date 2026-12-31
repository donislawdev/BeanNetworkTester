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


def sentences(*parts):
    """Whole sentences after one another, without the empty ones. Chinese and Japanese put no space between them."""
    said = ""
    for part in filter(None, parts):
        said += (" " if said and not said.endswith("\N{IDEOGRAPHIC FULL STOP}") else "") + part
    return said


def closed(words, language):
    """Words of a heading as a sentence among others: with the full stop of the language."""
    return words + ("\N{IDEOGRAPHIC FULL STOP}" if language.startswith(("ja", "zh")) else ".")


def bare(name):
    """The name of a field without the colon it has where the field stands behind it: French puts a space
    before that sign, Chinese and Japanese have a wide one."""
    return name.rstrip(" :\N{FULLWIDTH COLON}\N{NO-BREAK SPACE}\N{NARROW NO-BREAK SPACE}")


def short(text):
    """A value from a cell, made to fit a menu."""
    text = one_line(text)
    return text if len(text) <= MENU_VALUE else text[:MENU_VALUE - 3] + "..."
