"""The programs running now, and how one of them is written into an expression."""
from ...matchers import add_term, name_term
from ...portmap import process_names


def running():
    """The names, each once. It asks the system, so call it off the window's thread."""
    return sorted({name for name in process_names().values() if name}, key=str.casefold)


def add_programs(text, names, everybody):
    """``text`` of the field with ``names`` added. ``everybody`` = all the names running now: a name that
    is a part of another one is written so that it means only itself."""
    others = [name.lower() for name in everybody]
    for name in names:
        text = add_term(text, name_term(name, others))
    return text
