"""Filesystem locations: project root, bundled resources and user-facing files.

The tool can run in three layouts:
  * from sources        - resources live in the project root (parent of the package),
  * as a PyInstaller exe - bundled resources live in ``sys._MEIPASS``, while files
    the user cares about (profiles, CSV) are written into the user's data directory,
  * installed package    - resources may live inside the package directory.

The user files used to sit next to the executable. They no longer do, and the
reason is package managers - see ``user_data_dir``.
"""
import os
import posixpath
import shutil
import stat
import sys
import tempfile

PACKAGE_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(PACKAGE_DIR)

# An override for a genuinely portable copy (a stick, a shared folder). Everything
# else is derived, so this is the ONLY knob.
DATA_DIR_ENV = "BEAN_DATA_DIR"

# The files a user would miss. The NAMES are unchanged - both READMEs document
# them and a repro command may name them - only the directory moved.
PROFILE_NAME = "bean_network_tester_profiles.json"
STATS_CSV_NAME = "bean_network_tester_stats.csv"
CONNECTIONS_CSV_NAME = "bean_network_tester_connections.csv"
SOCKETS_CSV_NAME = "bean_network_tester_sockets.csv"
PORTS_CSV_NAME = "bean_network_tester_ports.csv"
PORT_SCAN_CSV_NAME = "bean_network_tester_port_scan.csv"
UI_STATE_NAME = "bean_network_tester_ui.json"
# The devices of the person's networks and their names (nettools/devicebook.py): kept
# beside the window state, never in it - that one gets pasted into bug reports.
DEVICES_NAME = "bean_network_tester_devices.json"
DEVICES_CSV_NAME = "bean_network_tester_devices.csv"
# How much the program was used, until it has asked for support, and that it has
# (window/core/support.py). Not in the window state either: that one is reset, and
# two open windows write it over each other.
USAGE_NAME = "bean_network_tester_usage.json"
SUPPORT_ASKED_NAME = "bean_network_tester_support_asked.txt"

# What migration carries. Derived from the names above rather than repeated: a new
# user file that is added below and forgotten here would simply never be adopted,
# and nothing would say so.
USER_FILE_NAMES = (PROFILE_NAME, STATS_CSV_NAME, CONNECTIONS_CSV_NAME, SOCKETS_CSV_NAME,
                   PORTS_CSV_NAME, PORT_SCAN_CSV_NAME, UI_STATE_NAME, DEVICES_NAME,
                   DEVICES_CSV_NAME, USAGE_NAME, SUPPORT_ASKED_NAME)


def is_frozen():
    """True when running from a PyInstaller bundle."""
    return bool(getattr(sys, "frozen", False))


def executable_dir():
    """Directory holding the running executable (meaningful when frozen)."""
    return os.path.dirname(os.path.abspath(sys.executable))


def _local_app_data():
    """``%LOCALAPPDATA%``, with a fallback for a profile that does not set it."""
    base = os.environ.get("LOCALAPPDATA") or ""
    if not base:
        base = os.path.join(os.path.expanduser("~"), "AppData", "Local")
    return base


def user_data_dir():
    """Directory for the files the user would miss: profiles, window state, CSV.

    A frozen build writes into ``%LOCALAPPDATA%\\<TOOL_ID>``, NOT next to the
    executable, because a package manager owns the install directory:

    * WinGet records the extracted archive's top-level directory as one entry and
      an upgrade removes every recorded entry before installing the new ones -
      ``remove_all`` on that directory, with no diffing and no hook a manifest
      could use. Our zip has exactly one top-level directory, so everything
      written beside the exe is gone on the next ``winget upgrade``.
    * Chocolatey keeps files it never installed, but its package folder grants
      plain users read and execute only, so a non-elevated run cannot save there
      at all.

    The answer deliberately does NOT depend on whether the executable's directory
    happens to be writable. Probing for that would make the location depend on
    ELEVATION - the GUI elevates itself, ``--simulate`` does not - and the same
    install would then keep two sets of profiles without saying so.

    On Linux the frozen build (the ``.tar.gz``) writes into the person's
    ``~/.config/BeanNetworkTester`` (``config_home``): unpacking a newer copy over
    the old folder would take anything written beside the executable with it.

    ``BEAN_DATA_DIR`` overrides everything. Running from sources is unchanged.
    """
    override = os.environ.get(DATA_DIR_ENV, "").strip()
    if override:
        return os.path.abspath(override)
    if not is_frozen():
        return PROJECT_ROOT
    # Imported here rather than at module scope: appinfo reads VERSION.txt through
    # resource_path (below), so a top-level import would run appinfo against a
    # half-initialised paths module.
    from .appinfo import TOOL_ID
    if sys.platform.startswith("linux"):
        return posixpath.join(config_home(), TOOL_ID)
    return os.path.join(_local_app_data(), TOOL_ID)


def config_home(environ=None, person=None, home=None):
    """The folder Linux keeps a person's settings in: ``$XDG_CONFIG_HOME``, else
    ``~/.config``.

    Root started for a person (``sudo``, ``pkexec``) uses THEIR folder: sudo's
    environment carries root's ``XDG_CONFIG_HOME`` or none and pkexec's none, so it
    is not read then, and the home comes from the account database. The XDG Base
    Directory specification says a relative value is to be ignored. ``person``
    (``invoking_user``) and ``home`` (``home_of``) are injectable for the tests.
    """
    environ = os.environ if environ is None else environ
    person = invoking_user() if person is None else person
    if person:
        found = (home_of if home is None else home)(person[0])
        if found:
            return posixpath.join(found, ".config")
    value = environ.get("XDG_CONFIG_HOME", "")
    if posixpath.isabs(value):
        return value
    return posixpath.join(environ.get("HOME") or os.path.expanduser("~"), ".config")


def ensure_data_dir():
    """Create the data directory. Returns an error message, or None.

    It has to happen here because neither writer will do it: ``write_json``
    refuses to invent a directory on purpose (a typo in ``--save-config`` must not
    become a silent success) and the CSV export is a plain ``open``.
    """
    try:
        make_dirs(user_data_dir())
    except OSError as e:
        return str(e)
    return None


# -- a run under sudo ---------------------------------------------------------------- #
# Capturing on Linux needs root, and the README starts the program with ``sudo``. Every
# file it then writes is root's - and its own: MEASURED 2026-10-20 on Ubuntu 26.04, a
# window run with sudo left ``bean_network_tester_ui.json`` as root, mode 0600, in the
# person's own folder; their next start without sudo could not read it and set it
# aside as corrupt, and a profile saved there would have gone the same way. Saving
# over a file of theirs as root takes it from them too: ``os.replace`` puts root's temp
# file in its place. So each place that makes a file or a directory hands it back
# (``tests/test_sudo_files.py`` holds every such place to that).


def running_as_root():
    """True when this process runs as root, however it got there - ``sudo``, ``su``,
    ``doas`` or a root login. Never on Windows, which has no such user."""
    if sys.platform == "win32":
        return False
    return os.geteuid() == 0


def invoking_user():
    """``(uid, gid)`` of the person who started this root process with ``sudo`` or
    ``pkexec``, else ``None``.

    What sudo sets for the command it runs: sudo 1.9 (Ubuntu 24.04) and sudo-rs
    (26.04) both set ``SUDO_UID`` and ``SUDO_GID`` (measured). pkexec sets them too
    from polkit 127 (Ubuntu 26.04); before that (124 on 24.04, 0.105 on 22.04) it
    names the person only by ``PKEXEC_UID``, and the group is theirs from the
    account database. ``None`` when this process is not root, when nothing says
    who started it, and on Windows.
    """
    if not running_as_root():
        return None
    try:
        return int(os.environ["SUDO_UID"]), int(os.environ["SUDO_GID"])
    except (KeyError, ValueError):
        return _pkexec_user()


def _pkexec_user():
    """``(uid, gid)`` from ``PKEXEC_UID`` and the account database, else ``None``."""
    try:
        uid = int(os.environ["PKEXEC_UID"])
    except (KeyError, ValueError):
        return None
    import pwd
    try:
        return uid, pwd.getpwuid(uid).pw_gid
    except (KeyError, OverflowError):
        return None


def hand_back(path):
    """Give a file or directory this run made back to whoever ran it with sudo.

    Only inside a directory that belongs to that person: a file in root's own place
    stays root's. True when it changed hands. Never raises - a change of owner that
    fails leaves the file as it was, which is what happened before this existed.

    The entry itself changes owner, never what a link there points at: that person
    owns the directory, so they can swap the file for a link between the write and
    this call, and a chown that followed it would hand them any file root can reach.
    """
    if sys.platform == "win32":
        return False
    who = invoking_user()
    if who is None:
        return False
    uid, gid = who
    try:
        if os.stat(os.path.dirname(os.path.abspath(path))).st_uid != uid:
            return False
        os.chown(path, uid, gid, follow_symlinks=False)
    except OSError:
        return False
    return True


SMALL_FILE = 1 << 16


def read_small_file(path, owner=None, limit=SMALL_FILE):
    """The text of a small regular file, or ``None`` when there is none to read.

    For files of the system (``/etc/resolv.conf``) and of a person (their
    ``~/.config/environment.d``) that a tool shows. It never waits: a FIFO or a
    device put in a file's place would block a read forever, so it is opened
    without blocking and refused unless it is a regular file. A dangling link reads
    as no file. At most ``limit`` bytes, as UTF-8 with what does not decode replaced.

    ``owner``: only a file that user owns is read. Under ``sudo`` root reads the
    person's files, and a link they made there to a file only root may read would
    otherwise put that file on their screen. Checked on the file opened, after any
    link was followed, so a person's own link to their own file still reads.
    """
    flags = os.O_RDONLY | getattr(os, "O_NONBLOCK", 0) | getattr(os, "O_CLOEXEC", 0)
    try:
        fd = os.open(path, flags)
    except (FileNotFoundError, NotADirectoryError):
        return None
    try:
        status = os.fstat(fd)
        if not stat.S_ISREG(status.st_mode) or (owner is not None and status.st_uid != owner):
            return None
        chunks, left = [], limit
        while left > 0:
            chunk = os.read(fd, left)
            if not chunk:
                break
            chunks.append(chunk)
            left -= len(chunk)
        return b"".join(chunks).decode("utf-8", errors="replace")
    finally:
        os.close(fd)


def home_of(uid):
    """The home directory of the account ``uid`` (the password database); None on
    Windows and for an account the system does not know."""
    if sys.platform == "win32":
        return None
    import pwd
    try:
        return pwd.getpwuid(uid).pw_dir
    except KeyError:
        return None


def make_dirs(path):
    """``os.makedirs(path, exist_ok=True)``, and each level it created handed back.

    Only the levels this call created: a directory that was already there keeps
    its owner, whoever that is. Top down, so each level's parent is already the
    person's when its turn comes. Raises what ``os.makedirs`` raises.
    """
    created = []
    probe = os.path.abspath(path)
    while not os.path.isdir(probe):
        created.append(probe)
        parent = os.path.dirname(probe)
        if parent == probe:
            break
        probe = parent
    os.makedirs(path, exist_ok=True)
    for level in reversed(created):
        hand_back(level)


def directory_is_writable(path):
    """True when THIS process can create a file in ``path``. ``None`` if it cannot tell.

    A probe, not an ACL walk. Reading the access list would mean deciding which
    principals count as "an ordinary user", and that judgement is the question, not
    the answer - while a write that SUCCEEDS is the answer, for exactly the token
    doing the asking. Which is why the caller has to care whether it is elevated:
    the same probe answers a different question then.
    """
    if not os.path.isdir(path):
        return None
    probe = os.path.join(path, f".bnt-write-probe-{os.getpid()}")
    try:
        with open(probe, "w"):
            pass
    except OSError:
        return False                  # the answer, not a fault: nothing to record
    try:
        os.remove(probe)
    except OSError as _exc:
        # We just created it, so failing to remove it IS a surprise - and a probe
        # that leaves litter behind should not do it quietly (convention 30).
        # Imported here, not at the top: crashlog imports this module.
        from . import crashlog
        crashlog.note(_exc, "paths")
    return True


def write_atomically(path, write, newline=None, binary=False):
    """Write ``path`` whole or not at all: ``write(file)`` fills a temp file beside it
    (text, UTF-8, ``newline`` as ``open`` takes it; bytes with ``binary``), which
    then replaces ``path``. Raises what the write or the filesystem raised, with the
    temp file gone.

    Every atomic write in this program goes through here: ``write_json`` (profiles,
    ui.json, configs), the repro report, the crash breadcrumb, the Linux menu entry,
    the CSV exports and the user files adopted from beside a frozen program.

    🔴 The temp file is written through the descriptor ``mkstemp`` opened, and
    handed back to the person behind sudo only AFTER that (``hand_back``). It used
    to be closed, handed back and then opened again BY NAME by each caller
    (``temp_beside``, until 2026-11-11): that person owns the folder, so between
    the hand-back and the open they could swap the file for a link, and root wrote
    through it - into any file root can reach. ``mkstemp`` creates the file with
    O_EXCL, so the descriptor is never a link someone planted; what is published
    by ``os.replace`` afterwards is whatever then has the temp name, in that
    person's own folder, and nothing writes through it.

    Why a temp file with a name of its own, not ``<target>.tmp``: that name was a
    FUNCTION OF THE TARGET, so two writers of one file were two writers of one temp
    file: the second truncates what the first is still writing, and the first then
    publishes the result as the user's profiles, settings or window state. Nothing
    stops that - the program has no single-instance lock, and the mutex in
    ``driver.py`` guards the DRIVER, not these files. Two copies running at once is
    an ordinary thing to do.

    The same DIRECTORY, not the system temp dir: ``os.replace`` is only atomic
    within one filesystem, and that is the whole point of the dance. No makedirs: a
    missing directory is the CALLER's error to report, and ``mkstemp`` raising
    OSError here is how it finds out (see ``jsonfile.write_json``).

    What a unique name costs, said out loud because it is a real trade and not a
    free win: ``<target>.tmp`` healed itself, since the next write reused it. A
    unique one cannot, so a process killed between the create and the replace
    leaves a stray ``.tmp`` behind for good. That is a corrupt user file traded for
    a stray one, which is the right way round - and where a leftover would do more
    than sit there (``crashes/``, which has to be EMPTY before it can be removed),
    the caller sweeps by prefix instead of relying on one known name.

    One more consequence, decided rather than overlooked: on POSIX ``mkstemp``
    creates the file 0600, and ``os.replace`` carries that mode onto the target, so
    a config file that used to be 0644 becomes owner-only. On Windows the mode is not
    what decides access at all, and everywhere else these files sit in the user's
    own data directory - under sudo on Linux too, handed back to that user - so the
    change is a tightening in a private place. Copying the old file's mode across
    would buy nothing and add a failure path to a function that must not have one.
    """
    directory, name = os.path.split(path)
    directory = directory or "."
    made: list[str] = []

    def make_temp(_name, _flags):
        handle, tmp = tempfile.mkstemp(dir=directory, prefix=name + ".", suffix=".tmp")
        made.append(tmp)
        return handle

    try:
        # The descriptor reaches ``open`` through ``opener``, as in the standard
        # library's own NamedTemporaryFile, so the file object owns it from the
        # start and closes it whatever fails. ``os.fdopen`` closed it on some
        # failures and not on others (MEASURED on 3.15: a wrapper that failed
        # closed it, a FileIO that failed did not) - and on Windows a descriptor
        # left open keeps the temp file from being removed below.
        # (The name ``open`` is given only reaches ``make_temp``, which ignores it.)
        with (open(directory, "wb", opener=make_temp) if binary
              else open(directory, "w", encoding="utf-8", newline=newline,
                        opener=make_temp)) as f:
            write(f)
        hand_back(made[0])
        os.replace(made[0], path)
    except BaseException:
        if made:
            # Imported here, not at the top: crashlog imports this module.
            from . import crashlog
            with crashlog.quiet("paths.write_atomically"):
                os.remove(made[0])
        raise


def create_once(path, text):
    """Create ``path`` with ``text`` in it. False when something has that name already.

    Of two programs that call this at one moment one gets True (``O_EXCL``), and a link
    planted under that name is something that has it, so it is never followed. Raises what
    the filesystem raises, a missing directory included.
    """
    try:
        with open(path, "x", encoding="utf-8", newline="") as f:
            f.write(text)
    except FileExistsError:
        return False
    hand_back(path)
    return True


def _same_directory(a, b):
    return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


def migrate_user_files(source=None, target=None):
    """Adopt user files left beside a frozen executable. Returns problems, never raises.

    Two decisions worth keeping:

    * it COPIES rather than moves, so rolling back to an older build still finds
      the files where that build looks for them;
    * it only takes a file the target does NOT have, so a stale copy beside the
      exe can never overwrite newer data.

    Nothing is parsed on the way: a corrupt file is copied as it is, and the store
    that reads it quarantines it exactly as it would have done before the move.
    """
    explicit = source is not None or target is not None
    if not explicit and not is_frozen():
        return []                       # from sources the two are the same directory
    if not explicit and sys.platform != "win32":
        return []                       # no build elsewhere ever kept files beside itself
    source = executable_dir() if source is None else source
    target = user_data_dir() if target is None else target
    if _same_directory(source, target):
        return []

    problems = []
    try:
        make_dirs(target)
    except OSError as e:
        return [str(e)]

    for name in USER_FILE_NAMES:
        src = os.path.join(source, name)
        dst = os.path.join(target, name)
        # isfile(), not exists(): a DIRECTORY carrying one of these names is what
        # Scoop's persist leaves behind, and it must be skipped rather than copied.
        if os.path.exists(dst) or not os.path.isfile(src):
            continue
        # Two copies of the program launched together both migrate, and they used
        # to do it through one `<dst>.tmp`: the loser's half-copy became the
        # user's adopted profile file. Atomic, so a half-copy is never readable,
        # and byte for byte. See write_atomically.
        try:
            write_atomically(dst, lambda f, src=src: _copy_into(src, f), binary=True)
        except OSError as e:
            problems.append(f"{name}: {e}")
    return problems


def _copy_into(source, target_file):
    with open(source, "rb") as f:
        shutil.copyfileobj(f, target_file)


def prepare_user_data():
    """Make the data directory usable. Returns a list of problems (empty = fine).

    One call for the two things that must happen before any store reads a file.
    """
    error = ensure_data_dir()
    if error:
        return [error]
    return migrate_user_files()


def _resource_bases():
    """Candidate directories to search for bundled resources, in order."""
    bundle = getattr(sys, "_MEIPASS", None)
    return [b for b in (bundle, PROJECT_ROOT, PACKAGE_DIR) if b]


def resource_path(name):
    """Path to a bundled resource (icon, etc.); first existing candidate wins."""
    for base in _resource_bases():
        candidate = os.path.join(base, name)
        if os.path.exists(candidate):
            return candidate
    return os.path.join(PROJECT_ROOT, name)


def lang_dir():
    """Directory containing the ``lang/<code>.json`` translation files."""
    for base in _resource_bases():
        candidate = os.path.join(base, "lang")
        if os.path.isdir(candidate):
            return candidate
    return os.path.join(PROJECT_ROOT, "lang")


def scenarios_dir():
    """Directory holding the bundled example ``scenarios/*.json``.

    When frozen these ship under ``_internal/scenarios`` (or ``sys._MEIPASS``),
    a location the user would never think to browse to - so the scenario file
    dialog opens here instead of wherever the OS last left it.
    """
    for base in _resource_bases():
        candidate = os.path.join(base, "scenarios")
        if os.path.isdir(candidate):
            return candidate
    return os.path.join(PROJECT_ROOT, "scenarios")


# The two names a repro command gives a shipped scenario (gui/session_repro.
# command_path), both from the program's folder: ``scenarios\x.json`` from the
# sources, ``_internal\scenarios\x.json`` next to the frozen exe (PyInstaller's
# onedir contents folder - the spec keeps its default name).
_SHIPPED_SCENARIO_FOLDERS = (("scenarios",), ("_internal", "scenarios"))


def shipped_scenario(path):
    """The shipped scenario file a relative ``path`` names, or None.

    A repro command names a shipped scenario from the program's folder, but every
    install (WinGet, Chocolatey, the MSI) puts the exe on PATH, so the command is
    pasted in some other folder, where that name finds nothing. Only the two
    shapes the command writes are answered, from either build (a report travels
    between installs), and only when the file is really there - any other path
    stays the caller's, and so does the choice to look in the working folder first.
    """
    if os.path.isabs(path):
        return None
    # normpath takes "./"; both separators, because "/" is what a README example
    # types and "\" what the Windows command writes.
    parts = os.path.normpath(os.fspath(path)).replace("\\", "/").split("/")
    folders = tuple(os.path.normcase(part) for part in parts[:-1])
    if folders not in _SHIPPED_SCENARIO_FOLDERS:
        return None
    candidate = os.path.join(scenarios_dir(), parts[-1])
    return candidate if os.path.isfile(candidate) else None


PROFILE_FILE = os.path.join(user_data_dir(), PROFILE_NAME)
CSV_FILE = os.path.join(user_data_dir(), STATS_CSV_NAME)
# Snapshot of the connection table (overwritten each export, unlike the appended
# stats CSV): the user asks for "the connections as they are now".
CONNECTIONS_CSV_FILE = os.path.join(user_data_dir(), CONNECTIONS_CSV_NAME)
# The same for the Tools tab's socket table: the rows on screen, overwritten each time.
SOCKETS_CSV_FILE = os.path.join(user_data_dir(), SOCKETS_CSV_NAME)
# And for its port check: the rows on screen, overwritten each time.
PORTS_CSV_FILE = os.path.join(user_data_dir(), PORTS_CSV_NAME)
# And for its port scan, the same way.
PORT_SCAN_CSV_FILE = os.path.join(user_data_dir(), PORT_SCAN_CSV_NAME)
# And for its devices of a network.
DEVICES_CSV_FILE = os.path.join(user_data_dir(), DEVICES_CSV_NAME)
# Window geometry, active page, collapsed sections, table sorting, language...
UI_STATE_FILE = os.path.join(user_data_dir(), UI_STATE_NAME)
