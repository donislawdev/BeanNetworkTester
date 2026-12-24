"""Rows in the order of one column - no tkinter.

An empty cell is not the smallest value, so it goes last whichever way the column is sorted:
a port nobody holds has no process, and a click on "process" is for the ports that have one.
"""
import ipaddress


def by(rows, key, reverse=False):
    """``rows`` by ``key(row)``, the ones without it (None) after the rest. Stable: rows that
    tie, and the ones without a value, keep the order they came in."""
    present = sorted((row for row in rows if key(row) is not None), key=key, reverse=reverse)
    return present + [row for row in rows if key(row) is None]


def address(text):
    """What an address sorts by: 192.0.2.9 before 192.0.2.10, IPv4 before IPv6. None for
    text that is not one."""
    try:
        ip = ipaddress.ip_address(text)
    except ValueError:
        return None
    return ip.version, int(ip)
