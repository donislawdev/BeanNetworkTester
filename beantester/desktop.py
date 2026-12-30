"""The Linux package's entry in the desktop's applications menu.

``BeanNetworkTester --install-desktop`` writes one Desktop Entry file into the
person's ``$XDG_DATA_HOME/applications`` (else ``~/.local/share/applications``),
and ``--remove-desktop`` removes that file again (owner decision 2026-10-28: a
command-line option, not a script in the archive). One more writer since
2026-12-01: under Wayland the desktop gives global shortcuts only to a program
it finds in its menu, so turning those shortcuts on in Settings writes the entry
when none exists, and turning them off offers to remove it (``person_helper``,
``globalkeys/portal.py``) - the switch's text says so, which makes it consent.

What the entry is, and why:

* ``Exec`` is the program itself, not pkexec: the window asks for root on its
  own (``linuxenv``). The path is absolute, so a folder moved after this points
  at nothing; running the option again from the new place repairs it.
* ``StartupWMClass`` is the window's class, and ``ENTRY_ID`` the name the window gives
  for its entry (``window/start.py``). GNOME shows a window that matches no entry as a
  program of its own in the dock, without the entry's name and icon.
* Only the package (a frozen build on Linux): from sources ``Exec`` would be an
  interpreter in a virtual environment, which is a different question.
* Never as root: under ``sudo`` the file would be root's, in the person's folder.

Quoting follows the Desktop Entry Specification ("The Exec key"): the path goes in
double quotes with ``"``, `````, ``$`` and ``\\`` escaped by a backslash, ``%`` is
written ``%%``, and the value's own string escapes (``\\`` for a backslash) apply
on top. A path with a control character is refused rather than encoded, and so is
a program path with ``=``: "The name or path of the executable program may not
contain the equal sign", and no quoting carries one.
"""
import os
import posixpath
import sys

from . import appinfo, paths

ENTRY_ID = "com.donislawdev.BeanNetworkTester"   # reverse DNS, as the spec recommends
FILE_NAME = ENTRY_ID + ".desktop"
# Qt gives a window the name of the program as its class: MEASURED 2026-12-29 with xprop
# (PySide 6.12.1). An entry an older version wrote names another class, and is still
# found by ENTRY_ID, which has not changed.
WINDOW_CLASS = appinfo.APP_NAME
ICON_NAME = "bean.png"
COMMENT = "Simulate a poor network: latency, loss, jitter, a narrow link"

_EXEC_ESCAPED = '"`$\\'


def applications_dir(environ=None):
    """``$XDG_DATA_HOME/applications`` (absolute only, as the XDG spec says), else
    ``~/.local/share/applications``."""
    environ = os.environ if environ is None else environ
    data_home = environ.get("XDG_DATA_HOME", "")
    if not posixpath.isabs(data_home):
        data_home = posixpath.join(environ.get("HOME") or os.path.expanduser("~"),
                                   ".local", "share")
    return posixpath.join(data_home, "applications")


def find_entry(environ=None):
    """The path of this program's entry in any folder the desktop reads - the
    person's (``applications_dir``), then ``$XDG_DATA_DIRS`` (else
    ``/usr/local/share`` and ``/usr/share``), as the XDG spec orders them - or None."""
    environ = os.environ if environ is None else environ
    dirs = [d for d in (environ.get("XDG_DATA_DIRS") or "").split(":")
            if posixpath.isabs(d)] or ["/usr/local/share", "/usr/share"]
    for folder in [applications_dir(environ)] + [posixpath.join(d, "applications")
                                                for d in dirs]:
        path = posixpath.join(folder, FILE_NAME)
        if os.path.isfile(path):
            return path
    return None


def _refused(path):
    return any(ord(c) < 32 or ord(c) == 127 for c in path)


def exec_value(program):
    """``program`` as one quoted argument of an ``Exec`` key."""
    quoted = "".join("\\" + c if c in _EXEC_ESCAPED else c for c in program)
    return ('"' + quoted + '"').replace("\\", "\\\\").replace("%", "%%")


def string_value(text):
    """``text`` as a Desktop Entry string value (its backslash escape)."""
    return text.replace("\\", "\\\\")


def entry_text(program, icon):
    """The whole Desktop Entry file for ``program`` with ``icon``.

    ``Version`` is the version of the SPECIFICATION the file keeps to. Every key here is
    as old as 1.0, and a newer number is an error to the tools of an older system:
    MEASURED 2026-12-29, Ubuntu 22.04 and Debian 12 do not know 1.5."""
    return "\n".join((
        "[Desktop Entry]",
        "Type=Application",
        "Version=1.0",
        f"Name={appinfo.APP_NAME}",
        f"Comment={COMMENT}",
        f"Exec={exec_value(program)}",
        f"Icon={string_value(icon)}",
        "Terminal=false",
        "Categories=Network;",
        f"StartupWMClass={WINDOW_CLASS}",
        "",
    ))


def why_not():
    """Why this run cannot add or remove the entry, or None when it can."""
    if not sys.platform.startswith("linux"):
        return "the menu entry is for the Linux package; this is not Linux"
    if not paths.is_frozen():
        return ("the menu entry is for the Linux package (the .tar.gz); from sources, "
                "start bean_network_tester.py as the README says")
    if paths.running_as_root():
        return "run it without sudo: the entry belongs to you, and root's would stay root's"
    return None


def install(program=None, icon=None, environ=None):
    """Write the entry. Returns ``(path, None)``, or ``(None, why)`` when it was not
    written. ``program`` and ``icon`` default to this package's."""
    reason = why_not()
    if reason:
        return None, reason
    program = sys.executable if program is None else program
    icon = paths.resource_path(ICON_NAME) if icon is None else icon
    for path in (program, icon):
        if _refused(path):
            return None, f"the path {path!r} holds a control character; move the folder"
    if "=" in program:
        return None, (f"the path {program!r} holds '=', and a menu entry cannot start a "
                      "program there; move the folder")
    folder = applications_dir(environ)
    target = posixpath.join(folder, FILE_NAME)
    text = entry_text(program, icon)
    try:
        paths.make_dirs(folder)
        # A temp file of its own (paths.write_atomically): two installs at once shared
        # "<target>.tmp", and one truncated what the other was writing. mkstemp
        # makes it 0600 and os.replace keeps that - the person's own menu reads it,
        # nobody else needs to, and no execute bit is set. Nothing half-written is
        # left behind whatever fails.
        paths.write_atomically(target, lambda handle: handle.write(text), newline="\n")
    except OSError as exc:
        return None, f"cannot write {target}: {exc.strerror or exc}"
    return target, None


def remove(environ=None):
    """Remove the entry. Returns ``(path, None)`` when one was removed, ``(None,
    None)`` when there was none, ``(None, why)`` when it could not be."""
    reason = why_not()
    if reason:
        return None, reason
    target = posixpath.join(applications_dir(environ), FILE_NAME)
    try:
        os.unlink(target)
    except FileNotFoundError:
        return None, None
    except OSError as exc:
        return None, f"cannot remove {target}: {exc.strerror or exc}"
    return target, None
