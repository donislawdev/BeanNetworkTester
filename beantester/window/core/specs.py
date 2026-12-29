"""The shape of what the program HAS, as data: pages, tables, charts, questions.

One entry = one page, table or chart. Nothing else has to be touched to add one, and nothing is
built before a person opens it. Every name and sentence is a key of ``lang/``.
"""
from dataclasses import dataclass
from typing import Any, Callable, NamedTuple, Optional, Tuple


@dataclass(frozen=True)
class Page:
    id: str
    title: str
    about: str                      # one sentence: what a person gets here
    icon: str
    view: str                       # "module:Class" in ``pages/``, loaded when the page is first opened
    changes_traffic: bool = True    # off: the button that starts a session steps back here
    under: str = ""                 # the page it was opened from, when it has no place of its own
    back: str = ""                  # what the pages under this one call the way back to it
    shows_session: bool = False     # a dot beside its name while a session runs


@dataclass(frozen=True)
class Column:
    key: str
    title: str
    text: Callable[[Any], str]
    width: int = 110                # dots at 100%; a title that needs more gets it
    number: bool = False            # right-aligned, so the digits line up
    tip: str = ""
    shown: bool = True
    ink: Optional[Callable[[Any], str]] = None      # the role of the text's colour
    falls: bool = False             # the first click on its title puts the newest on top, as it does for a number
    says: Tuple[Any, ...] = ()      # what it can say, as keys or as calls that give the words: it has room for each


@dataclass(frozen=True)
class Table:
    id: str
    title: str
    columns: Tuple[Column, ...]
    row_key: Callable[[Any], Any]
    empty_title: str
    empty_text: str
    sort: str = ""
    descending: bool = True
    ink: Optional[Callable[[Any], str]] = None      # the colour of a whole row
    fills: str = ""                 # the column that takes the room the others leave
    most: int = 0                   # it never has more rows: as high as they are, whatever room there is
    icon: str = ""                  # shown while it is empty, "" = the one of its page
    sorts: bool = True              # off: its rows are read in the order they come in, like steps on a way


class Figure(NamedTuple):
    """One number of an answer, in words that are ready to be shown."""
    name: str
    value: str
    was: str = ""                   # the same number before something changed
    tip: str = ""


@dataclass(frozen=True)
class Series:
    key: str
    title: str
    color: str                      # a role of the theme


@dataclass(frozen=True)
class Chart:
    id: str
    series: Tuple[Series, ...]
    unit: str = ""
    seconds: int = 120
    dots: bool = False              # separate answers: a dot each, and a mark where one is missing


@dataclass(frozen=True)
class Ask:
    """One thing a tool asks before it starts. ``start`` says the kind as well: True or False is a tick."""
    key: str
    title: str
    start: Any = ""                 # what stands there at first
    choices: Optional[Callable[[], Any]] = None     # [(value, its words)] to choose from; without them a person types
    tip: str = ""
    hint: str = ""                  # what an empty field says
    unit: str = ""
    width: str = "text_width"
    extra: bool = False             # it has a good answer already, so it stands with the smaller ones
    echo: Optional[Callable[[Any], str]] = None     # beside the name: how the program reads what is typed
    ready: Tuple[Tuple[str, str, Any], ...] = ()    # (title, tip, answer): buttons that fill it in
    view: bool = False              # about what is shown, not about the work: it can be changed at any time


@dataclass(frozen=True)
class Move:
    """One more button of a tool."""
    key: str
    title: str
    tip: str = ""
    icon: str = ""
    head: bool = False              # beside the name of the tool, not with the questions


@dataclass(frozen=True)
class OneOf:
    """Yes/no settings of which at most one makes sense, asked as ONE question."""
    id: str
    title: str
    choices: Tuple[Tuple[str, str], ...]        # (key of the setting, "" for none of them), what is picked


@dataclass(frozen=True)
class Tab:
    id: str
    title: str
    sections: Tuple[str, ...]       # ids of ``fields.SECTIONS``, in the order they are read
