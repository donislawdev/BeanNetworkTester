"""Rows in the order of one column - no tkinter.

An empty cell is not the smallest value, so it goes last whichever way the column is sorted:
a port nobody holds has no process, and a click on "process" is for the ports that have one.
"""
import ipaddress


def by(rows, key, reverse=False):
    """``rows`` by ``key(row)``, the ones without it (None) after the rest. Stable: rows that
    tie, and the ones without a value, keep the order they came in."""
    # Read once a row: the rows of a run go on changing while they are sorted, and one that
    # got its first answer between two readings was in neither half.
    keyed = [(key(row), row) for row in rows]
    present = sorted((one for one in keyed if one[0] is not None), key=lambda one: one[0],
                     reverse=reverse)
    return [row for _value, row in present] + [row for value, row in keyed if value is None]


def address(text):
    """What an address sorts by: 192.0.2.9 before 192.0.2.10, IPv4 before IPv6. None for
    text that is not one."""
    try:
        ip = ipaddress.ip_address(text)
    except ValueError:
        return None
    return ip.version, int(ip)
