"""Who made a network device, by the start of its MAC address.

``data/makers.txt`` ships with the program: the public lists of the IEEE Registration
Authority without the postal addresses, one maker a line (``Name|0003F9|...``), rebuilt by
``tools/update_makers.py`` before a release. Nothing is downloaded here.

The file is read for the few addresses of one scan and let go. Kept as a table it would be
some 54 000 entries in memory for a list that names ten devices.
"""
import os
from typing import Dict, Iterable

from . import crashlog, paths

FOLDER, NAME = "data", "makers.txt"
# A maker's block is 24, 28 or 36 bits long, and the longest one that fits is the right one:
# the IEEE hands a 24-bit block out in parts.
DIGITS = (9, 7, 6)


def is_random(mac):
    """Whether the device made this address up (the "locally administered" bit): phones
    and laptops do it so that networks cannot tell them apart. It names no maker."""
    return bool(mac) and bool(int(mac[:2], 16) & 2)


def path():
    return paths.resource_path(os.path.join(FOLDER, NAME))


def names(macs: Iterable[str], source=None) -> Dict[str, str]:
    """``{mac: maker}`` of the addresses ("AA-BB-CC-DD-EE-FF") the list knows. On a worker:
    one read of a file under 1 MB. A missing file names nobody and is noted, never raised."""
    wanted = {mac for mac in macs if mac and not is_random(mac)}
    if not wanted:
        return {}
    try:
        with open(source or path(), "rb") as handle:
            data = handle.read()
    except OSError as exc:
        crashlog.note(exc, "makers")
        return {}
    found = {}
    for mac in wanted:
        name = _maker(data, mac.replace("-", ""))
        if name:
            found[mac] = name
    return found


def _maker(data, digits):
    """The name on the line that carries the longest prefix of ``digits``, or ""."""
    for length in DIGITS:
        at = data.find(b"|" + digits[:length].encode("ascii"))
        while at >= 0:
            end = at + 1 + length
            if data[end:end + 1] in (b"|", b"\n", b"\r", b""):
                line = data.rfind(b"\n", 0, at) + 1
                return data[line:data.find(b"|", line)].decode("utf-8", errors="replace")
            at = data.find(b"|" + digits[:length].encode("ascii"), end)     # a longer block
    return ""
