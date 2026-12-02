"""On Linux, the small process that runs AS THE PERSON beside a window that runs as root.

Why it exists (issue #311): the window is started through pkexec and runs as root,
and three things it now needs live in the person's own desktop session, which
root cannot reach:

* the desktop's portal for global shortcuts (Wayland) - MEASURED 2026-12-01 on
  Ubuntu 26.04: a root process connecting to the person's session bus gets
  "The connection is closed", while the person's own process is answered;
* the sound server, for the start and stop tones;
* the person's applications folder, where the portal needs this program's
  ``.desktop`` entry - and ``desktop.install`` refuses to write it as root, because
  the file would then be root's (the 2026-10-28 rule).

So the window starts this helper with the person's uid and gid and the session's
addresses (``session_environment``), talks to it over its stdin and stdout - one
JSON object per line - and nothing else. When the window goes, the helper reads
end-of-file and leaves: no orphan, whatever way the window ended. A window that
runs as the person starts the same helper without changing user, so there is one
path, and the planned split of the Linux program (a window as the person, a root
helper without one) changes nothing here.

The protocol, window -> helper:
    {"op": "bind", "seq": n, "table": [[action, chord text, description], ...],
     "entry": bool}
    {"op": "play", "tone": name}
    {"op": "remove_entry"}
helper -> window:
    {"op": "bound", "seq": n, "results": [[action, status, detail], ...]}
    {"op": "fired", "action": action}
    {"op": "entry", "path": path}        (it wrote the menu entry)
    {"op": "note", "text": ...}          (for the crash log, never shown)

Each bind REPLACES the one before. A route may skip a bind that a newer one made
stale, so the window keeps only the answer whose ``seq`` is its newest.

``entry`` is the person's consent to add the program to the applications menu,
which the portal needs (owner's decision 2026-12-01: turning the shortcuts on in
Settings is that consent, and Settings says so; turning them off offers to take
the entry away again when the helper wrote it).
"""
import json
import os
import queue
import subprocess
import sys
import threading

from . import crashlog, paths
from .globalkeys.common import FAILED, STOPPED, UNAVAILABLE

FLAG = "--person-helper"

# What the helper needs from the person's session, and nothing more.
SESSION_NAMES = ("DBUS_SESSION_BUS_ADDRESS", "XDG_RUNTIME_DIR", "WAYLAND_DISPLAY",
                 "XDG_SESSION_TYPE", "XDG_CURRENT_DESKTOP", "DISPLAY", "XAUTHORITY",
                 "LANG", "LC_ALL", "XDG_DATA_HOME")


def command(frozen=None, executable=None):
    """How to start the helper: this program again, with ``FLAG``."""
    frozen = paths.is_frozen() if frozen is None else frozen
    executable = sys.executable if executable is None else executable
    if frozen:
        return [executable, FLAG]
    return [executable, "-m", "beantester", FLAG]


def session_environment(environ, parent_environ, person):
    """The helper's environment: the session's addresses and the person's home.

    ``environ`` is this process's (root's, under pkexec: stripped of the session);
    ``parent_environ`` the environment of the person's process that asked for root,
    read from ``/proc`` (``linuxenv._System.environ``), used only for what this one
    lacks. ``person`` is ``(uid, gid)``, or None when this process is the person.
    Without a session bus address the standard systemd one is assumed - the place
    every desktop this program supports puts it."""
    env = {"PATH": environ.get("PATH", "/usr/bin:/bin")}
    for name in SESSION_NAMES:
        value = environ.get(name) or parent_environ.get(name)
        if value:
            env[name] = value
    if person is not None:
        uid = person[0]
        env.setdefault("XDG_RUNTIME_DIR", f"/run/user/{uid}")
        env.setdefault("DBUS_SESSION_BUS_ADDRESS",
                       f"unix:path={env['XDG_RUNTIME_DIR']}/bus")
        home = paths.home_of(uid)
        if home:
            env["HOME"] = home
    elif environ.get("HOME"):
        env["HOME"] = environ["HOME"]
    return env


class PersonHelper:
    """The window's side: start the helper, send it requests, read its answers.

    ``results`` is ``{action: (status, detail)}`` of the newest bind, empty until
    its answer comes."""

    def __init__(self, spawn=None):
        self.fired = queue.Queue()
        self.results = {}
        self._entry = None
        self._spawn = spawn or _spawn
        self._proc = None
        self._seq = 0
        self._actions = []
        self._lock = threading.Lock()

    def bind(self, table, entry):
        """Send ``table`` (``[[action, chord text, description]]``); False when the
        helper could not be reached."""
        with self._lock:                     # numbered and sent in one step: in order
            self._seq += 1
            self._actions = [row[0] for row in table]
            self.results = {}
            return self._send_locked({"op": "bind", "seq": self._seq, "table": table,
                                      "entry": entry})

    def _ensure(self):
        if self._proc is not None and self._proc.poll() is None:
            return True
        try:
            self._proc = self._spawn()
        except OSError as exc:
            crashlog.note(exc, "person_helper")
            self._proc = None
            return False
        threading.Thread(target=self._read, args=(self._proc,), name="bnt-person-helper",
                         daemon=True).start()
        return True

    def take_entry(self):
        """The menu entry the helper wrote since the last call, or None."""
        with self._lock:
            written, self._entry = self._entry, None
        return written

    def send(self, message):
        with self._lock:
            return self._send_locked(message)

    def _send_locked(self, message):
        if not self._ensure():
            return False
        try:
            self._proc.stdin.write(json.dumps(message) + "\n")
            self._proc.stdin.flush()
        except (OSError, ValueError) as exc:
            crashlog.note(exc, "person_helper")
            return False
        return True

    def _read(self, proc):
        for line in proc.stdout:
            with crashlog.quiet("person_helper"):
                self._answer(json.loads(line))
        with self._lock:
            if self._proc is not proc:       # closed by us, or already replaced
                return
            # It stopped on its own (killed, crashed): what it held is gone with it,
            # and Settings must not go on saying the shortcuts work.
            self.results = {action: (FAILED, STOPPED) for action in self._actions}

    def _answer(self, message):
        op = message.get("op")
        if op == "fired":
            self.fired.put(str(message.get("action", "")))
        elif op == "bound":
            with self._lock:
                if message.get("seq") != self._seq:
                    return                   # the answer to a bind replaced since
                self.results = {str(action): (str(status), str(detail))
                                for action, status, detail in message.get("results", [])}
        elif op == "entry":
            with self._lock:
                self._entry = str(message.get("path", "")) or None
        elif op == "note":
            crashlog.note(RuntimeError(str(message.get("text", ""))), "person_helper")

    def close(self):
        with self._lock:
            proc, self._proc = self._proc, None
        if proc is None:
            return
        with crashlog.quiet("person_helper"):
            proc.stdin.close()               # the helper reads end-of-file and leaves
            try:
                proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                proc.kill()                  # stuck (a player that hangs): not left behind
                proc.wait(timeout=3)


def _spawn():
    """Start the helper as the person (from root) or as this process (otherwise)."""
    from . import linuxenv
    person = paths.invoking_user()
    parent = {}
    if person is not None:
        parent = linuxenv._System().environ(os.getppid())
    env = session_environment(os.environ, parent, person)
    kwargs = {}
    if person is not None:
        kwargs = dict(user=person[0], group=person[1], extra_groups=[])
    # From sources `-m beantester` is found through the working directory, so the
    # helper starts in the sources' folder; the package starts in the person's home.
    where = (env.get("HOME") or "/") if paths.is_frozen() else os.path.dirname(
        os.path.dirname(os.path.abspath(__file__)))
    # Text mode in the locale's encoding: json.dumps escapes everything but ASCII,
    # so both ends read the same bytes whatever the locale.
    return subprocess.Popen(                 # noqa: S603 - this program, fixed arguments
        command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL, env=env, text=True, cwd=where, **kwargs)


_SHARED: "list[PersonHelper]" = []
_SHARED_LOCK = threading.Lock()


def shared():
    """The one helper of this window (keys and tones share it)."""
    with _SHARED_LOCK:
        if not _SHARED:
            _SHARED.append(PersonHelper())
        return _SHARED[0]


# -- the helper's side ------------------------------------------------------------ #
class _Out:
    """One line per answer, whole lines only: the routes answer from their threads."""

    def __init__(self, stream):
        self.stream = stream
        self.lock = threading.Lock()

    def __call__(self, message):
        with self.lock:
            self.stream.write(json.dumps(message) + "\n")
            self.stream.flush()


def route_for(environ):
    """The shortcut route this session allows: "portal", "x11" or None."""
    if environ.get("WAYLAND_DISPLAY") or environ.get("XDG_SESSION_TYPE") == "wayland":
        return "portal"
    if environ.get("DISPLAY"):
        return "x11"
    return None


def main(stdin=None, stdout=None, environ=None):
    """The helper: answer requests until the window closes our stdin."""
    stdin = sys.stdin if stdin is None else stdin
    out = _Out(sys.stdout if stdout is None else stdout)
    environ = os.environ if environ is None else environ
    keys = None
    for line in stdin:
        try:
            message = json.loads(line)
        except ValueError:
            continue
        op = message.get("op")
        if op == "play":
            threading.Thread(target=_play, args=(str(message.get("tone", "")), out),
                             daemon=True).start()
        elif op == "bind":
            if keys is None:
                keys = _keys(route_for(environ), out)
            keys.bind(message.get("table", []), bool(message.get("entry")),
                      message.get("seq"))
        elif op == "remove_entry":
            _remove_entry(out)
    if keys is not None:
        keys.close()
    return 0


def _remove_entry(out):
    from . import desktop
    _path, why = desktop.remove()
    if why:
        out({"op": "note", "text": f"menu entry not removed: {why}"})


def _keys(route, out):
    if route == "portal":
        from .globalkeys.portal import PortalShortcuts
        return PortalShortcuts(out)
    if route == "x11":
        from .globalkeys.x11 import X11Grabs
        return X11Grabs(out)
    return _NoRoute(out)


class _NoRoute:
    def __init__(self, out):
        self.out = out

    def bind(self, table, _entry, seq):
        self.out({"op": "bound", "seq": seq,
                  "results": [[action, UNAVAILABLE, ""]
                              for action, _chord, _desc in table]})

    def close(self):
        pass


# Tried in this order: PipeWire's own player, PulseAudio's (also served by PipeWire),
# ALSA's. The first one found plays; none found means no tone, not an error.
PLAYERS = (("pw-play",), ("paplay",), ("aplay", "-q"))


def _play(name, out):
    # subprocess.run is called by name, never through a parameter: the spawn
    # allowlist (tests/test_no_telemetry.py) sees only a call it can read.
    import shutil
    import tempfile

    from . import tones
    try:
        data = tones.wav(name)
    except KeyError:
        return
    player = next((p for p in PLAYERS if shutil.which(p[0])), None)
    if player is None:
        out({"op": "note", "text": "no sound player (pw-play, paplay, aplay)"})
        return
    handle = tempfile.NamedTemporaryFile(suffix=".wav", delete=False)  # noqa: SIM115
    try:
        with handle:                         # a failed write leaves no file either
            handle.write(data)
        subprocess.run([*player, handle.name], stdin=subprocess.DEVNULL,  # noqa: S603
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5,
                       check=False)
    except (OSError, subprocess.SubprocessError) as exc:
        out({"op": "note", "text": f"{player[0]}: {exc}"})
    finally:
        with crashlog.quiet("person_helper"):
            os.unlink(handle.name)
