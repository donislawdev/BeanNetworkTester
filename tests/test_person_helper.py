"""The Linux side of the shortcuts from any program (issue #311): the helper that
runs as the PERSON beside a root window (``person_helper``), the window's end of it
(``globalkeys/linux.py``), and the helper's two routes - the desktop's portal under
Wayland (``globalkeys/portal.py``) and ``XGrabKey`` under X11 (``globalkeys/x11.py``).

The routes talk to a real desktop, so here they talk to fakes that answer the way
the real ones did on the Ubuntu VM (GNOME 50, measured 2026-12-01/02, notes "#311").
"""
import ctypes
import io
import json
import os
import queue
import shutil
import subprocess
import sys
import threading
import time
import types

import pytest

from beantester import desktop, globalkeys, hotkeys, person_helper
from beantester.globalkeys import common, portal, x11
from beantester.globalkeys.linux import HelperKeys
from fakes import ROOT, check


def _until(condition, seconds=30):
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        if condition():
            return True
        time.sleep(0.02)
    return condition()


# -- how the helper is started ---------------------------------------------------- #
def test_the_helper_is_this_program_again():
    check("the package", person_helper.command(frozen=True, executable="/opt/b/BNT")
          == ["/opt/b/BNT", person_helper.FLAG])
    check("from sources", person_helper.command(frozen=False, executable="/usr/bin/python3")
          == ["/usr/bin/python3", "-m", "beantester", person_helper.FLAG])


def test_a_root_window_hands_the_helper_the_persons_session_and_nothing_else(monkeypatch):
    monkeypatch.setattr(person_helper.paths, "home_of",
                        lambda uid: "/u/ana" if uid == 1000 else None)
    own = {"PATH": "/usr/sbin:/usr/bin", "HOME": "/root", "LANG": "pl_PL.UTF-8",
           "API_TOKEN": "never passed on"}
    parent = {"WAYLAND_DISPLAY": "wayland-0", "XDG_SESSION_TYPE": "wayland",
              "DISPLAY": ":0", "LANG": "en_US.UTF-8", "AWS_SECRET": "never passed on"}
    env = person_helper.session_environment(own, parent, (1000, 1000))
    check("the session's addresses, the person's home, systemd's defaults", env == {
        "PATH": "/usr/sbin:/usr/bin", "LANG": "pl_PL.UTF-8", "WAYLAND_DISPLAY": "wayland-0",
        "XDG_SESSION_TYPE": "wayland", "DISPLAY": ":0", "XDG_RUNTIME_DIR": "/run/user/1000",
        "DBUS_SESSION_BUS_ADDRESS": "unix:path=/run/user/1000/bus", "HOME": "/u/ana"},
        f"({env})")
    mine = person_helper.session_environment(
        {"PATH": "/usr/bin", "HOME": "/u/ana", "DBUS_SESSION_BUS_ADDRESS": "unix:path=/b"},
        {}, None)
    check("a window that is the person: its own session, nothing guessed", mine == {
        "PATH": "/usr/bin", "HOME": "/u/ana", "DBUS_SESSION_BUS_ADDRESS": "unix:path=/b"},
        f"({mine})")


@pytest.mark.parametrize("environ, route", [
    ({"WAYLAND_DISPLAY": "wayland-0", "DISPLAY": ":0"}, "portal"),
    ({"XDG_SESSION_TYPE": "wayland"}, "portal"),
    ({"DISPLAY": ":0", "XDG_SESSION_TYPE": "x11"}, "x11"),
    ({}, None),
])
def test_wayland_goes_through_the_portal_even_with_xwayland(environ, route):
    """Under Wayland a DISPLAY is Xwayland's, where a grab hears only X programs."""
    assert person_helper.route_for(environ) == route


# -- the protocol, with a real helper process -------------------------------------- #
def _spawn_here():
    """The helper as the window starts it, minus the change of user, and with no
    desktop: the answer is the same on every runner."""
    env = {k: v for k, v in os.environ.items()
           if k not in ("WAYLAND_DISPLAY", "DISPLAY", "XDG_SESSION_TYPE")}
    return subprocess.Popen([sys.executable, "-m", "beantester", person_helper.FLAG],
                            stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL, env=env, text=True,
                            encoding="utf-8", cwd=ROOT)


def test_the_helper_answers_each_bind_and_leaves_when_the_window_does():
    helper = person_helper.PersonHelper(spawn=_spawn_here)
    try:
        check("sent", helper.bind([["start_stop", "Ctrl+Alt+S", "START / STOP"]], True))
        check("answered", _until(lambda: helper.results), f"({helper.results})")
        check("no desktop: not available", helper.results == {
            "start_stop": (common.UNAVAILABLE, "")}, f"({helper.results})")
        helper.bind([["a", "Ctrl+Alt+A", "A"], ["b", "Ctrl+Alt+B", "B"]], True)
        check("a new bind replaces the answer",
              _until(lambda: set(helper.results) == {"a", "b"}), f"({helper.results})")
        proc = helper._proc
    finally:
        helper.close()
    check("the helper left when its stdin closed", proc.poll() is not None)
    check("leaving was not taken for a crash", set(helper.results) == {"a", "b"}
          and all(s == common.UNAVAILABLE for s, _ in helper.results.values()))


def test_a_helper_that_stops_on_its_own_is_said_and_the_next_send_starts_one():
    helper = person_helper.PersonHelper(spawn=_spawn_here)
    try:
        helper.bind([["start_stop", "Ctrl+Alt+S", "x"]], True)
        assert _until(lambda: helper.results)
        first = helper._proc
        first.kill()
        check("Settings no longer says it works", _until(lambda: helper.results == {
            "start_stop": (common.FAILED, common.STOPPED)}), f"({helper.results})")
        helper.bind([["start_stop", "Ctrl+Alt+S", "x"]], True)
        check("a new helper answers", _until(lambda: helper.results == {
            "start_stop": (common.UNAVAILABLE, "")}), f"({helper.results})")
        check("it is a new process", helper._proc is not first)
    finally:
        helper.close()


class _FakeProc:
    """A helper process the test answers for."""

    def __init__(self):
        self.written = []
        self.stdin = types.SimpleNamespace(write=self.written.append, flush=lambda: None,
                                           close=lambda: self.lines.put(None))
        self.lines = queue.Queue()
        self.stdout = iter(self.lines.get, None)
        self.returncode = None

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        self.returncode = 0

    def sent(self):
        return [json.loads(line) for line in self.written]

    def say(self, message):
        self.lines.put(json.dumps(message) + "\n")


def test_only_the_answer_to_the_newest_bind_counts(monkeypatch):
    proc = _FakeProc()
    notes = []
    monkeypatch.setattr(person_helper.crashlog, "note", lambda exc, sub, *a: notes.append(str(exc)))
    helper = person_helper.PersonHelper(spawn=lambda: proc)
    helper.bind([["a", "Ctrl+Alt+A", "A"]], True)
    helper.bind([["b", "Ctrl+Alt+B", "B"]], False)
    check("numbered in the order sent", [(m["seq"], m["entry"]) for m in proc.sent()]
          == [(1, True), (2, False)], f"({proc.sent()})")
    proc.say({"op": "bound", "seq": 1, "results": [["a", "ok", ""]]})
    proc.say({"op": "fired", "action": "b"})
    check("a press arrives", helper.fired.get(timeout=30) == "b")
    check("the stale answer was not taken", helper.results == {})
    proc.say({"op": "bound", "seq": 2, "results": [["b", "ok", "Press <Control><Alt>b"]]})
    check("the newest one is", _until(lambda: helper.results == {
        "b": ("ok", "Press <Control><Alt>b")}), f"({helper.results})")
    proc.say({"op": "entry", "path": "/u/ana/.local/share/applications/x.desktop"})
    proc.say({"op": "note", "text": "menu entry not written: why"})
    check("the note goes to the crash log", _until(lambda: notes), f"({notes})")
    check("the entry is handed over once",
          helper.take_entry() == "/u/ana/.local/share/applications/x.desktop"
          and helper.take_entry() is None)
    helper.close()


def test_a_helper_that_cannot_start_is_a_false_send(monkeypatch):
    monkeypatch.setattr(person_helper.crashlog, "note", lambda *a: None)

    def refuse():
        raise PermissionError("no such user")
    helper = person_helper.PersonHelper(spawn=refuse)
    check("bind says it was not sent", helper.bind([["a", "Ctrl+Alt+A", "A"]], True) is False)
    keys = HelperKeys(helper=helper)
    check("and the window says the shortcuts stopped",
          keys.bind([("a", hotkeys.parse("Ctrl+Alt+A"))])
          == [globalkeys.Registration("a", common.FAILED, common.STOPPED)])


# -- the helper's own loop ---------------------------------------------------------- #
class _Route:
    def __init__(self, out):
        self.out, self.binds, self.closed = out, [], False

    def bind(self, table, entry, seq):
        self.binds.append((table, entry, seq))

    def close(self):
        self.closed = True


def test_the_helper_picks_its_route_once_and_answers_line_by_line(monkeypatch):
    made = []
    monkeypatch.setattr(portal, "PortalShortcuts", lambda out: made.append(_Route(out)) or made[-1])
    monkeypatch.setattr(desktop, "remove", lambda: (None, "the folder is read-only"))
    lines = [{"op": "bind", "seq": 7, "table": [["a", "Ctrl+Alt+S", "A"]], "entry": True},
             "not json at all",
             {"op": "bind", "seq": 8, "table": [], "entry": False},
             {"op": "remove_entry"},
             {"op": "something newer"}]
    stdin = io.StringIO("".join((x if isinstance(x, str) else json.dumps(x)) + "\n"
                                for x in lines))
    out = io.StringIO()
    rc = person_helper.main(stdin=stdin, stdout=out, environ={"WAYLAND_DISPLAY": "wayland-0"})
    check("exit 0 at end of input", rc == 0)
    check("one route for the helper's life", len(made) == 1)
    check("each bind reaches it with its number and consent", made[0].binds == [
        ([["a", "Ctrl+Alt+S", "A"]], True, 7), ([], False, 8)], f"({made[0].binds})")
    check("and it is let go at the end", made[0].closed)
    answers = [json.loads(line) for line in out.getvalue().splitlines()]
    check("a removal that failed is a note", answers == [
        {"op": "note", "text": "menu entry not removed: the folder is read-only"}], f"({answers})")


def test_an_x11_session_gets_the_grabs(monkeypatch):
    made = []
    monkeypatch.setattr(x11, "X11Grabs", lambda out: made.append(_Route(out)) or made[-1])
    stdin = io.StringIO(json.dumps({"op": "bind", "seq": 1, "table": [], "entry": True}) + "\n")
    person_helper.main(stdin=stdin, stdout=io.StringIO(), environ={"DISPLAY": ":0"})
    check("X11", len(made) == 1 and made[0].binds == [([], True, 1)])


# -- tones -------------------------------------------------------------------------- #
@pytest.fixture
def player(monkeypatch):
    """``shutil.which`` and ``subprocess.run`` as the helper sees them."""
    found, ran = set(), []

    def run(argv, **kwargs):
        with open(argv[-1], "rb") as handle:
            ran.append((argv[:-1], handle.read(4), kwargs.get("timeout")))
        if found == {"broken"}:
            raise OSError("no sound card")

    monkeypatch.setattr(shutil, "which", lambda name: f"/usr/bin/{name}" if name in found
                        or "broken" in found else None)
    monkeypatch.setattr(person_helper.subprocess, "run", run)
    return found, ran


def test_a_tone_plays_through_the_first_player_found_and_leaves_no_file(player, tmp_path,
                                                                       monkeypatch):
    found, ran = player
    monkeypatch.setenv("TMPDIR", str(tmp_path))
    monkeypatch.setattr("tempfile.tempdir", None)
    notes = []
    found.update({"paplay", "aplay"})
    person_helper._play("start", notes.append)
    check("PulseAudio's before ALSA's, a WAV file, a time limit",
          ran == [(["paplay"], b"RIFF", 5)], f"({ran})")
    check("the WAV file is gone", not list(tmp_path.iterdir()), f"({list(tmp_path.iterdir())})")
    person_helper._play("no such tone", notes.append)
    check("an unknown tone plays nothing", len(ran) == 1 and notes == [])


def test_no_player_or_a_failing_one_is_a_note_not_an_error(player):
    found, ran = player
    notes = []
    person_helper._play("stop", notes.append)
    check("none found", ran == [] and notes == [
        {"op": "note", "text": "no sound player (pw-play, paplay, aplay)"}], f"({notes})")
    found.add("broken")
    notes.clear()
    person_helper._play("stop", notes.append)
    check("a player that fails", notes == [{"op": "note", "text": "pw-play: no sound card"}],
          f"({notes})")


# -- the window's end ----------------------------------------------------------------- #
class _Helper:
    def __init__(self):
        self.fired, self.results, self.binds, self.sent = queue.Queue(), {}, [], []
        self.entry = None

    def bind(self, rows, entry):
        self.binds.append((rows, entry))
        return True

    def send(self, message):
        self.sent.append(message)
        return True

    def take_entry(self):
        written, self.entry = self.entry, None
        return written


def test_the_window_sends_the_table_and_reads_the_answer_later():
    helper = _Helper()
    keys = HelperKeys(helper=helper)
    rows = keys.bind([("start_stop", hotkeys.parse("Ctrl+Alt+S"))])
    check("pending until the desktop answers",
          rows == [globalkeys.Registration("start_stop", common.PENDING)])
    sent, entry = helper.binds[-1]
    check("the chord's text and a label the desktop can show",
          sent[0][:2] == ["start_stop", "Ctrl+Alt+S"] and sent[0][2] and entry is True)
    check("nothing yet", keys.results() == [])
    helper.results = {"start_stop": (common.OK, "Press <Control><Alt>s")}
    check("the answer", keys.results() == [
        globalkeys.Registration("start_stop", common.OK, "Press <Control><Alt>s")])
    helper.entry = "/x.desktop"
    check("the entry it wrote", keys.take_entry() == "/x.desktop" and keys.take_entry() is None)
    keys.remove_entry()
    keys.close()
    check("remove, then let everything go without consent",
          helper.sent == [{"op": "remove_entry"}] and helper.binds[-1] == ([], False))


def test_linux_has_a_backend_and_it_goes_through_the_helper():
    check("Linux", isinstance(globalkeys.backend("linux"), HelperKeys))


# -- the portal ---------------------------------------------------------------------- #
SESSION = "/org/freedesktop/portal/desktop/session/1_42/bnt"


class _Router:
    """A session bus with the portal on it, answering as GNOME 50 did."""
    unique_name = ":1.42"

    def __init__(self, register_error=None, version_error=None, response_code=0,
                 gave=("Press <Control><Alt>s",), hold=None):
        from jeepney import HeaderFields
        self.fields = HeaderFields
        self.calls, self.closed = [], False
        self.register_error, self.version_error = register_error, version_error
        self.response_code, self.gave, self.hold = response_code, gave, hold
        self.responses, self.presses = None, None
        self.sessions = 0

    def filter(self, rule, *, queue=None, bufsize=1):
        if queue is not None:
            self.presses = queue
            return object()
        router = self

        class _Handle:
            def __enter__(self):
                router.responses = __import__("queue").Queue()
                return router.responses

            def __exit__(self, *exc):
                return False
        return _Handle()

    def send_and_get_reply(self, msg, timeout=None):
        from jeepney import new_error, new_method_return
        f = msg.header.fields
        member = f[self.fields.member]
        self.calls.append((member, f[self.fields.path], msg.body))
        if member == "Register" and self.register_error:
            return new_error(msg, "org.freedesktop.portal.Error.Failed", "s",
                             (self.register_error,))
        if member == "Get" and self.version_error:
            return new_error(msg, "org.freedesktop.DBus.Error.InvalidArgs", "s",
                             (self.version_error,))
        if member == "Get":
            return new_method_return(msg, "v", (("u", 1),))
        if member == "CreateSession":
            self.sessions += 1
            self._respond({"session_handle": ("s", f"{SESSION}{self.sessions}")})
        elif member == "BindShortcuts":
            if self.hold is not None:
                self.hold.wait(120)
            # shorter on purpose when the desktop leaves a chord out (gave=())
            shortcuts = [(sid, {"trigger_description": ("s", words)})
                         for (sid, _props), words in zip(msg.body[1], self.gave, strict=False)]
            self._respond({"shortcuts": ("a(sa{sv})", shortcuts)}, self.response_code)
        return new_method_return(msg, "", ())

    def _respond(self, results, code=0):
        self.responses.put(types.SimpleNamespace(body=(code, results)))

    def members(self):
        return [c[0] for c in self.calls]

    def close(self):
        self.closed = True


@pytest.fixture
def jeepney():
    return pytest.importorskip("jeepney")


@pytest.fixture
def no_entry_needed(monkeypatch):
    monkeypatch.setattr(desktop, "find_entry", lambda: "/usr/share/applications/x.desktop")


class _Portal:
    """``PortalShortcuts`` on fake routers, with its messages in a queue."""

    def __init__(self, *routers):
        self.routers, self.made, self.out = list(routers), [], queue.Queue()
        self.kept = []                       # what came before an answer waited for
        self.route = portal.PortalShortcuts(self.out.put, connect=self._connect)

    def _connect(self):
        self.made.append(self.routers.pop(0))
        return self.made[-1]

    def bound(self, table, seq, entry=True):
        self.route.bind(table, entry, seq)
        return self.answer(seq)

    def answer(self, seq):
        while True:
            message = self.out.get(timeout=30)
            if message.get("op") == "bound" and message.get("seq") == seq:
                return message["results"]
            self.kept.append(message)

    def others(self):
        found, self.kept = self.kept, []
        while not self.out.empty():
            found.append(self.out.get_nowait())
        return found


ROW_S = ["start_stop", "Ctrl+Alt+S", "START / STOP"]
ROW_D = ["start_stop", "Ctrl+Alt+D", "START / STOP"]


def test_the_portal_registers_once_first_and_binds_what_the_person_offers(
        jeepney, no_entry_needed):
    """What the VM showed on 2026-12-02: a change of chord on the same connection
    must not Register again (the portal refuses a second one), and GNOME may keep
    the chord it remembers - Settings shows its words, not ours."""
    router = _Router()
    p = _Portal(router)
    check("given, in the desktop's words", p.bound([ROW_S], 1) == [
        ["start_stop", common.OK, "Press <Control><Alt>s"]])
    check("Register is the first call", router.members()[0] == "Register")
    bind = [c for c in router.calls if c[0] == "BindShortcuts"][0]
    check("the chord offered in the portal's own syntax", bind[2][1] == [
        ("start_stop", {"description": ("s", "START / STOP"),
                        "preferred_trigger": ("s", "CTRL+ALT+s")})], f"({bind[2]})")
    p.bound([ROW_D], 2)
    members = router.members()
    check("one Register for the connection's life", members.count("Register") == 1, f"({members})")
    close = members.index("Close")
    check("the old session is closed before the new one",
          router.calls[close][1] == f"{SESSION}1" and members[close + 1:].count("CreateSession") == 1)
    check("one connection", len(p.made) == 1)
    check("every request's bus match is taken back (only the presses' one stays)",
          members.count("AddMatch") - members.count("RemoveMatch") == 1, f"({members})")


def test_switching_off_closes_the_session_and_presses_stop(jeepney, no_entry_needed):
    router = _Router()
    p = _Portal(router)
    p.bound([ROW_S], 1)
    router.presses.put(types.SimpleNamespace(body=(f"{SESSION}1", "start_stop", 0, {})))
    check("a press of this session arrives", _until(
        lambda: any(m.get("op") == "fired" for m in list(p.out.queue))))
    p.others()
    check("off: nothing bound", p.bound([], 2) == [])
    check("the session closed, no new one", router.members()[-1] == "Close"
          and router.members().count("CreateSession") == 1, f"({router.members()})")
    router.presses.put(types.SimpleNamespace(body=(f"{SESSION}1", "start_stop", 0, {})))
    check("the press was read", _until(lambda: router.presses.empty()))
    time.sleep(0.2)
    check("a press of the closed session goes nowhere",
          not [m for m in p.others() if m.get("op") == "fired"])
    p.bound([ROW_S], 3)
    check("on again: the same connection", len(p.made) == 1)


def test_a_refused_register_names_the_menu_entry_and_the_next_bind_starts_afresh(
        jeepney, no_entry_needed):
    first = _Router(register_error="Can't create registered app")
    p = _Portal(first, _Router())
    check("the menu entry is what the person can act on", p.bound([ROW_S], 1) == [
        ["start_stop", common.FAILED, common.NEEDS_ENTRY]])
    check("the refused connection is closed, nothing else asked on it",
          first.closed and first.members() == ["Register"], f"({first.members()})")
    check("a note for the crash log", [m for m in p.others() if m.get("op") == "note"])
    check("switched off and on: a new connection registers",
          p.bound([ROW_S], 2)[0][1] == common.OK and len(p.made) == 2)


def test_a_desktop_without_global_shortcuts_says_not_available(jeepney, no_entry_needed):
    """Ubuntu 24.04's portal (46.2) has no GlobalShortcuts at all."""
    router = _Router(version_error="No such interface")
    p = _Portal(router)
    check("not available", p.bound([ROW_S], 1) == [["start_stop", common.UNAVAILABLE, ""]])
    check("no session asked for", "CreateSession" not in router.members() and router.closed)


@pytest.mark.parametrize("code, detail", [(1, common.CANCELLED),
                                          (2, "the desktop answered 2")])
def test_the_desktops_window_closed_or_refusing(jeepney, no_entry_needed, code, detail):
    p = _Portal(_Router(response_code=code))
    check(detail, p.bound([ROW_S], 1) == [["start_stop", common.FAILED, detail]])


def test_a_chord_the_desktop_left_out_and_a_desktop_that_never_answers(
        jeepney, no_entry_needed, monkeypatch):
    p = _Portal(_Router(gave=()))
    check("left out", p.bound([ROW_S], 1) == [["start_stop", common.FAILED, common.NOT_GIVEN]])
    router = _Router()
    router._respond = lambda results, code=0: None            # the answer never comes
    monkeypatch.setattr(portal, "CREATE_S", 0.05)
    p = _Portal(router)
    results = p.bound([ROW_S], 1)
    check("no answer is said, not waited for forever",
          results[0][2].startswith("no answer from the desktop"), f"({results})")


def test_the_entry_is_written_only_with_consent_and_only_when_missing(jeepney, monkeypatch):
    where, written = [None], []
    monkeypatch.setattr(desktop, "find_entry", lambda: where[0])
    monkeypatch.setattr(desktop, "install",
                        lambda: written.append(1) or ("/h/.local/share/applications/x", None))
    p = _Portal(_Router(), _Router(), _Router())
    p.bound([ROW_S], 1, entry=False)
    check("no consent, no entry", written == [])
    p.bound([], 2)
    p.route._router = None                                   # a new connection, as after a refusal
    p.bound([ROW_S], 3, entry=True)
    check("consent and none anywhere: written, and said to the window", written == [1]
          and {"op": "entry", "path": "/h/.local/share/applications/x"} in p.others())
    where[0] = "/usr/share/applications/x.desktop"
    p.route._router = None
    p.bound([ROW_S], 4, entry=True)
    check("one exists: left alone", written == [1])


def test_only_the_newest_table_is_applied_while_the_desktop_waits(jeepney, no_entry_needed):
    """The person changes the chord twice while GNOME's window is still open."""
    hold = threading.Event()
    router = _Router(hold=hold)
    p = _Portal(router)
    p.route.bind([ROW_S], True, 1)
    assert _until(lambda: "BindShortcuts" in router.members())
    p.route.bind([ROW_D], True, 2)
    p.route.bind([["countdown_window", "Ctrl+Alt+W", "W"]], True, 3)
    hold.set()
    p.answer(1)
    check("the newest table", p.answer(3) == [["countdown_window", common.OK,
                                                "Press <Control><Alt>s"]])
    binds = [c[2][1] for c in router.calls if c[0] == "BindShortcuts"]
    check("the one in between was never sent", len(binds) == 2
          and binds[-1][0][0] == "countdown_window", f"({binds})")
    p.route.close()


@pytest.mark.parametrize("text, offered", [
    ("Ctrl+Alt+S", "CTRL+ALT+s"), ("Alt+Shift+F1", "ALT+SHIFT+F1"),
    ("Ctrl+Alt+,", "CTRL+ALT+comma"), ("Ctrl+Shift+Enter", "CTRL+SHIFT+Return"),
    ("Ctrl+Alt+1", "CTRL+ALT+1")])
def test_a_chord_is_offered_in_the_xdg_shortcut_syntax(text, offered):
    assert portal.trigger(hotkeys.parse(text)) == offered


# -- X11 ------------------------------------------------------------------------------- #
def test_each_chord_is_grabbed_with_and_without_caps_and_num_lock():
    check("Ctrl+Alt", x11.grab_masks(hotkeys.parse("Ctrl+Alt+S")) == [12, 14, 28, 30])
    check("Alt+Shift", x11.grab_masks(hotkeys.parse("Alt+Shift+F1")) == [9, 11, 25, 27])
    names = [x11.keysym_name(hotkeys.parse(t)) for t in
             ("Ctrl+Alt+S", "Ctrl+Alt+F5", "Ctrl+Alt+,", "Ctrl+Alt+Enter", "Ctrl+Alt+7")]
    check("X keysym names", names == ["s", "F5", "comma", "Return", "7"], f"({names})")


KEYSYMS = {"s": 39, "d": 40, "w": 25}


class _FakeX:
    """Just enough of libX11 for the grab thread: a pipe stands in for the server."""

    def __init__(self, taken=(), display=1234):
        self.r, self.w = os.pipe()
        os.set_blocking(self.r, False)
        self.events, self.grabs, self.taken = [], set(), set(taken)
        self.errors, self.handler, self.closed, self.display = [], None, False, display
        self.lock = threading.Lock()

    def XOpenDisplay(self, _name):
        return self.display

    def XSetErrorHandler(self, handler):
        self.handler = handler

    def XkbSetDetectableAutoRepeat(self, *_a):
        return 1

    def XDefaultRootWindow(self, _d):
        return 1

    def XConnectionNumber(self, _d):
        return self.r

    def XStringToKeysym(self, name):
        return KEYSYMS.get(name.decode(), 0)

    def XKeysymToKeycode(self, _d, keysym):
        return keysym

    def XGrabKey(self, _d, keycode, mods, *_a):
        if keycode in self.taken:
            self.errors.append(x11.BAD_ACCESS)
        else:
            self.grabs.add((keycode, mods))

    def XUngrabKey(self, _d, keycode, mods, _root):
        self.grabs.discard((keycode, mods))

    def XSync(self, *_a):
        for code in self.errors:
            self.handler(None, ctypes.pointer(x11.XErrorEvent(error_code=code)))
        self.errors.clear()

    def XPending(self, _d):
        try:
            os.read(self.r, 64)
        except BlockingIOError:
            pass
        with self.lock:
            return len(self.events)

    def XNextEvent(self, _d, ref):
        with self.lock:
            kind, keycode, state = self.events.pop(0)
        event = ref._obj
        event.type, event.xkey.keycode, event.xkey.state = kind, keycode, state

    def XCloseDisplay(self, _d):
        self.closed = True

    def key(self, kind, keycode, state):
        with self.lock:
            self.events.append((kind, keycode, state))
        os.write(self.w, b"e")


@pytest.mark.skipif(sys.platform == "win32", reason="select() on a pipe: POSIX only")
def test_x11_grabs_tells_taken_apart_and_fires_once_per_press():
    fake = _FakeX(taken={KEYSYMS["d"]})
    out = queue.Queue()
    grabs = x11.X11Grabs(out.put, lib=fake)
    try:
        grabs.bind([["a", "Ctrl+Alt+S", "A"], ["b", "Ctrl+Alt+D", "B"],
                    ["c", "Ctrl+Alt+Q", "C"]], True, 5)
        check("each chord's answer", out.get(timeout=30) == {"op": "bound", "seq": 5, "results": [
            ["a", common.OK, ""], ["b", common.TAKEN, ""], ["c", common.FAILED, "no such key"]]})
        check("four grabs for the one it got, none left of the taken one",
              fake.grabs == {(39, 12), (39, 14), (39, 28), (39, 30)}, f"({fake.grabs})")
        press, release = x11.KEY_PRESS, x11.KEY_RELEASE
        fake.key(press, 39, 12 | x11.LOCK)                 # Caps Lock on
        check("a press", out.get(timeout=30) == {"op": "fired", "action": "a"})
        fake.key(press, 39, 12)                            # the key held: auto-repeat
        fake.key(press, 39, 12 | x11.SHIFT)                # another chord altogether
        fake.key(release, 39, 12)
        fake.key(press, 39, 12 | x11.MOD2)                 # Num Lock on, pressed again
        check("once per press", out.get(timeout=30) == {"op": "fired", "action": "a"}
              and _until(lambda: not fake.events) and out.empty())
        grabs.bind([], False, 6)
        check("an empty table lets go", out.get(timeout=30) == {"op": "bound", "seq": 6,
                                                               "results": []}
              and fake.grabs == set())
        grabs.bind([["a", "Ctrl+Alt+S", "A"]], True, 7)
        out.get(timeout=30)
    finally:
        grabs.close()
    check("closing lets go and closes the display", fake.grabs == set() and fake.closed)
    for fd in (grabs._wake_r, grabs._wake_w):
        with pytest.raises(OSError):
            os.fstat(fd)                      # the wake pipe is closed too


@pytest.mark.skipif(sys.platform == "win32", reason="select() on a pipe: POSIX only")
def test_x11_without_a_display_answers_every_bind():
    out = queue.Queue()
    grabs = x11.X11Grabs(out.put, lib=_FakeX(display=None))
    grabs.bind([["a", "Ctrl+Alt+S", "A"]], True, 1)
    check("no display", out.get(timeout=30) == {"op": "bound", "seq": 1, "results": [
        ["a", common.FAILED, "no display"]]})
    grabs.close()
