"""The shape of what the program HAS, as data: pages, tables, charts, questions.

One entry = one page, table or chart. Nothing else has to be touched to add one, and nothing is
built before a person opens it. Every name and sentence is a key of ``lang/``.
"""
from dataclasses import dataclass
from typing import Any, Callable, Optional, Tuple


@dataclass(frozen=True)
class Page:
    id: str
    title: str
    about: str                      # one sentence: what a person gets here
    icon: str
    view: str                       # "module:Class" in ``pages/``, loaded when the page is first opened
    changes_traffic: bool = True    # off: the button that starts a session steps back here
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
