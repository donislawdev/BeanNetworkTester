"""The programs running now, and how one of them is written into an expression."""
from typing import NamedTuple

from ...i18n import T
from ...matchers import add_term, drop_terms, name_term, split_terms
from ...portmap import PortTable, process_names, process_table, program_path

# Whoever started more programs than this opens what a person asks for (Explorer, systemd). It is not the
# program they are a part of.
MOST_PARTS = 12


class Told(NamedTuple):
    """What a person may want to know about a program before choosing it."""
    words: str                      # whose part it is, or what it started
    path: str                       # the file it runs from
    parts: str = ""                 # the names, where the words only count them


def running():
    """The names, each once: the field makes no difference between large and small letters. Number 0 is no
    program: Windows counts idle time there. It asks the system, so call it off the window's thread."""
    return sorted({name.lower(): name for pid, name in process_names().items() if name and pid}.values(),
                  key=str.casefold)


def told(names):
    """{name: ``Told``} for the ``names`` of ``running``. A session that affects a program affects what it
    started too, so a part of another program says whose it is. It opens every process: call it off the
    window's thread."""
    names, table, ports = {name.lower(): name for name in names}, process_table(), PortTable()
    pids, started_by, starts = {}, {}, {}
    for pid, (name, *_more) in table.items():
        small = name.lower()
        if small not in names:
            continue
        pids.setdefault(small, []).append(pid)
        others = [one.lower() for _pid, one in ports.ancestors(pid) if one and one.lower() != small]
        started_by.setdefault(small, set()).add(others[0] if others else "")
        for one in others:
            starts.setdefault(one, set()).add(small)
    out = {}
    for small, those in pids.items():
        words, parts = _family(small, started_by[small], starts, names)
        out[names[small]] = Told(words, next(filter(None, map(program_path, those)), ""), parts)
    return out


def _family(name, started_by, starts, names):
    """(words, the names they only count). ``started_by``: who started its processes, "" = nobody that is
    still here."""
    whose = next(iter(started_by)) if len(started_by) == 1 else ""
    if whose in names and len(starts[whose]) <= MOST_PARTS:
        return T("win.pick.part_of", name=names[whose]), ""
    parts = [names[part] for part in sorted(starts.get(name, ()))]
    if len(parts) > 1:
        return T("win.pick.with_parts", n=len(parts)), T("win.pick.with_part", name=", ".join(parts))
    return (T("win.pick.with_part", name=parts[0]) if parts else ""), ""


def named_in(text, names):
    """{name: its terms} for the programs that ``text`` of the field names one by one. A word that fits many
    of them, or one it leaves alone, is no choice of a program."""
    terms, others, found = {}, [name.lower() for name in names], {}
    for term in split_terms(text):
        terms.setdefault(term.lower(), []).append(term)
    for name in names:
        written = {name_term(name, others).lower()}
        if name_term(name) == name:         # not so for "1234": alone it is the number of a process
            written.add(name.lower())
        stands = [term for one in written for term in terms.get(one, ())]
        if stands:
            found[name] = stands
    return found


def choose_programs(text, wanted, everybody):
    """``text`` of the field so that it names the ``wanted`` programs of the list and none of its others;
    what else stands there stays. ``everybody`` = all the names running now: a name that is a part of
    another one is written so that it means only itself."""
    now, others = named_in(text, everybody), [name.lower() for name in everybody]
    left = drop_terms(text, *(term for name, terms in now.items() if name not in wanted for term in terms))
    return add_term(left, *(name_term(name, others) for name in sorted(wanted, key=str.casefold) if name not in now))
