"""The window channel (``beantester/localchannel``): lines, limits and both platforms' ends.

The Windows tests open real named pipes and the Linux ones real unix sockets, in a
folder of the test's own: nothing here reaches a window that is open on the machine.
What the pipe's descriptor refuses is checked twice - a client asking for more than
the single rights, and a second server instance of the name - and each refusal has
a canary: the same call through a descriptor that grants everything must go through,
or the refusal proves nothing.
"""
import ctypes
import json
import os
import socket
import stat
import sys
import threading
import time

import pytest

from beantester import localchannel
from beantester.localchannel import common

from fakes import check, wait_until

WINDOWS = sys.platform == "win32"
LINUX = sys.platform.startswith("linux")


# -- lines --------------------------------------------------------------------- #
def test_lines_come_out_whole_whatever_the_chunks():
    lines = common.Lines(100)
    check("half a line is kept", lines.feed(b'{"a":') == [])
    check("the rest completes it", lines.feed(b' 1}\n{"b": 2}\n{"c"') == [b'{"a": 1}', b'{"b": 2}'])
    check("and the next one", lines.feed(b": 3}\n") == [b'{"c": 3}'])


def test_a_line_past_the_limit_is_dropped_once_and_the_next_one_comes():
    lines = common.Lines(10)
    out = lines.feed(b"x" * 25)
    check("dropped, said once", out == [common.TOO_LONG], f"({out})")
    check("the rest of it is skipped", lines.feed(b"y" * 30) == [])
    check("its end is skipped too", lines.feed(b"zz\n") == [])
    check("the next line is whole", lines.feed(b"ok\n") == [b"ok"])


def test_the_first_line_has_its_own_limit_even_when_more_come_in_the_same_read():
    lines = common.Lines(10, first_limit=100)
    out = lines.feed(b"a" * 50 + b"\n" + b"b" * 50 + b"\nok\n")
    check("the long first line, the same length after it dropped, the next one whole",
          out == [b"a" * 50, common.TOO_LONG, b"ok"], f"({out})")
    dropped = common.Lines(10, first_limit=20)
    check("a first line past its own limit is dropped too",
          dropped.feed(b"c" * 30 + b"\nok\n") == [common.TOO_LONG, b"ok"])


def test_a_line_at_the_limit_passes_and_one_byte_more_does_not_however_it_is_cut():
    data = b"x" * 10 + b"\n" + b"y" * 11 + b"\nok\n"
    for size in range(1, len(data) + 1):
        lines, out = common.Lines(10), []
        for at in range(0, len(data), size):
            out += lines.feed(data[at:at + size])
        check(f"in pieces of {size}", out == [b"x" * 10, common.TOO_LONG, b"ok"], f"({out})")


# -- one window per account ------------------------------------------------------- #
def test_one_claim_at_a_time_and_the_next_once_it_is_let_go(tmp_path):
    path = str(tmp_path / "window.lock")
    first = common.Claim(path)
    with pytest.raises(localchannel.Taken):
        common.Claim(path)
    first.release()
    first.release()                         # a second release does nothing
    again = common.Claim(path)              # the canary: free once let go
    again.release()
    check("the file stays for the next window", os.path.exists(path))


def test_a_claim_where_a_folder_stands_is_unavailable(tmp_path):
    with pytest.raises(localchannel.Unavailable):
        common.Claim(str(tmp_path))


# -- one connection, without any I/O ---------------------------------------------- #
class _Quiet(common.Connection):
    """A connection whose thread never runs: what ``send`` and ``_received`` do."""

    def __init__(self, started=True):
        super().__init__(None)
        self.woken = self.aborted = self.released = 0
        self.got = []
        self._on_message = lambda message, problem: self.got.append((message, problem))
        self._started = started         # as if its loop ran on a thread of its own

    def _wake(self):
        self.woken += 1

    def _abort(self):
        self.aborted += 1

    def _release(self):
        self.released += 1


def test_a_peer_that_does_not_read_is_dropped_not_grown_without_end(monkeypatch):
    monkeypatch.setattr(common, "OUTBOX_LIMIT", 200)
    conn = _Quiet()
    check("canary: under the limit it is queued", conn.send({"x": "a" * 50}) is True)
    check("nothing was dropped", conn.aborted == 0)
    check("over the limit: refused", conn.send({"x": "b" * 300}) is False)
    check("and the connection is closed", conn.aborted == 1)


def test_a_connection_closed_before_it_started_lets_its_handles_go_at_once():
    conn = _Quiet(started=False)
    conn.close()
    check("its handles went, and it is closed", conn.released == 1 and conn.closed.is_set())
    conn.close()
    check("once", conn.released == 1 and conn.aborted == 0)
    ended = []
    conn.start(lambda _m, _p: None, lambda: ended.append(True))
    check("a start after it only says it ended", ended == [True])
    check("and nothing more is sent", conn.send({"x": 1}) is False)
    started = _Quiet()
    started.close()
    check("canary: a started one is ended by its loop", started.aborted == 1
          and started.released == 0)


def test_what_arrives_is_an_object_or_a_problem():
    conn = _Quiet()
    conn._received(b'{"op": "hello"}\n\n[1, 2]\nnot json\n')
    check("the object", conn.got[0] == ({"op": "hello"}, None), f"({conn.got})")
    check("a blank line is nothing", len(conn.got) == 3, f"({conn.got})")
    check("an array is a problem", conn.got[1][0] is None and "one JSON object" in conn.got[1][1])
    check("so is what is not JSON", conn.got[2][0] is None and conn.got[2][1])


# -- an echoing window --------------------------------------------------------------- #
class _Echo:
    """The window's side for these tests: answers each command with what it asked."""

    def __init__(self):
        self.conns = []
        self.closed = []

    def __call__(self, conn):
        self.conns.append(conn)

        def on_message(message, _problem):
            if message is not None:
                conn.send({"id": message.get("id"), "echo": message.get("op")})

        conn.start(on_message, lambda: self.closed.append(conn), name="test-echo")


def _ask(conn, op="hello"):
    client = localchannel.Client(conn)
    try:
        return client.ask(op, 3.0)
    finally:
        client.close()


# -- Windows: a real named pipe ------------------------------------------------------ #
windows_only = pytest.mark.skipif(not WINDOWS, reason="named pipes are Windows'")


def _windows():
    from beantester.localchannel import windows
    return windows


def _listener(sddl=None):
    echo = _Echo()
    return _windows().Listener(echo, sddl=sddl), echo


def _connect(listener, timeout=2.0):
    return _windows().connect(listener.name, os.getpid(), timeout)


@windows_only
def test_windows_a_question_gets_its_answer_and_both_ends_know_the_pid():
    listener, echo = _listener()
    try:
        conn = _connect(listener)
        check("the client knows the window's pid", conn.peer_pid == os.getpid())
        answer = _ask(conn, "window_status")
        check("answered", answer.get("echo") == "window_status", f"({answer})")
        check("the window knows the client's pid", echo.conns[0].peer_pid == os.getpid())
        check("the window saw it close", wait_until(lambda: echo.closed, 30))
    finally:
        listener.close()


@windows_only
def test_windows_a_line_sent_just_before_closing_still_arrives():
    received, ended = [], threading.Event()

    def on_connection(conn):
        conn.start(lambda _m, _p: None, lambda: None)
        conn.send({"last": True})
        conn.close(after_sending=True)

    listener = _windows().Listener(on_connection)
    try:
        conn = _connect(listener)
        conn.start(lambda message, _p: received.append(message), ended.set)
        check("the connection ended", ended.wait(30))
        check("after the line arrived", received == [{"last": True}], f"({received})")
    finally:
        listener.close()


@windows_only
def test_windows_a_pipe_served_by_another_process_is_refused():
    listener, _echo = _listener()
    try:
        with pytest.raises(localchannel.Unreachable, match="does not belong"):
            _windows().connect(listener.name, os.getpid() + 4, 1.0)
        canary = _connect(listener)         # the same name with the right pid connects
        canary.close()
    finally:
        listener.close()


def _raw_open(name):
    """The client's own ``CreateFile``: the Windows error, 0 when it opened."""
    windows = _windows()
    k, _a = windows._api()
    handle = k.CreateFileW(name, windows.CLIENT_RIGHTS, 0, None, windows._OPEN_EXISTING,
                           windows._SQOS_PRESENT | windows._IDENTIFICATION, None)
    if handle in (None, windows._INVALID):
        return ctypes.get_last_error()
    k.CloseHandle(handle)
    return 0


@windows_only
def test_windows_the_next_instance_is_there_before_a_connection_is_handed_on():
    # While the window takes a connection, its pipe must already have a free instance:
    # without one, a client that left at once closes the only one and the next client
    # hears "not open". Seen from inside the hand-on, a free instance opens (0); with
    # none, every instance is in use (231).
    # The descriptor gives this account everything, a second instance included: the
    # default one lets only an ELEVATED window make one, and this test must not
    # depend on how it is run (the serial path has its own test below).
    seen = []
    windows = _windows()
    every_right = (f"D:P(D;;GA;;;NU)(A;;GA;;;{windows.user_sid()})(A;;GA;;;SY)"
                   "S:(ML;;NW;;;ME)")

    def on_connection(conn):
        if not seen:
            seen.append(_raw_open(listener.name))
        conn.start(lambda _m, _p: None, lambda: None)

    listener = windows.Listener(on_connection, sddl=every_right)
    try:
        # Open until then: a client gone before the window saw it is never handed on.
        client = _connect(listener)
        came = wait_until(lambda: seen, 30)
        client.close()
        check("the hand-on ran", came)
        check("a free instance was already there", seen == [0], f"(error {seen})")
    finally:
        listener.close()


@windows_only
@pytest.mark.clock
def test_windows_the_client_waits_out_a_moment_with_no_instance_and_no_longer():
    windows = _windows()
    k, _a = windows._api()
    name = windows.PREFIX + "gap." + os.urandom(8).hex()
    made = []

    def make_late():
        time.sleep(0.15)
        made.append(k.CreateNamedPipeW(name, 0x3 | 0x40000000, 0x8, windows.MAX_INSTANCES,
                                       1024, 1024, 0, None))

    maker = threading.Thread(target=make_late)
    maker.start()
    try:
        conn = windows.connect(name, os.getpid(), 2.0)    # the pipe is not there yet
        conn.close()
    finally:
        maker.join()
        for handle in made:
            k.CloseHandle(handle)
    began = time.monotonic()
    with pytest.raises(localchannel.Unreachable, match="not open"):
        windows.connect(name + ".never", os.getpid(), 5.0)
    took = time.monotonic() - began
    check("a pipe that never comes is given up after the gap, not the timeout",
          windows.GAP_S * 0.8 <= took < 3.0, f"({took:.2f} s)")


@windows_only
def test_windows_a_name_outside_the_windows_own_is_refused_before_any_open():
    with pytest.raises(localchannel.Unreachable, match="not the window's"):
        _windows().connect("\\\\.\\pipe\\somebody-else", os.getpid(), 0.5)


@windows_only
def test_windows_nothing_answers_once_the_listener_is_closed():
    listener, _echo = _listener()
    listener.close()
    listener.close()                        # a second call does nothing
    with pytest.raises(localchannel.Unreachable, match="not open"):
        _connect(listener, 0.5)


def _generic_open(name):
    """``CreateFile`` with GENERIC_READ | GENERIC_WRITE: the Windows error, 0 when it opened."""
    windows = _windows()
    k, _a = windows._api()
    handle = k.CreateFileW(name, 0xC0000000, 0, None, 3, 0, None)
    if handle in (None, windows._INVALID):
        return ctypes.get_last_error()
    k.CloseHandle(handle)
    return 0


def _another_instance(name):
    """A second server instance of ``name``: the Windows error, 0 when it was made."""
    windows = _windows()
    k, _a = windows._api()
    handle = k.CreateNamedPipeW(name, 0x3 | 0x40000000, 0x8, windows.MAX_INSTANCES,
                                1024, 1024, 0, None)
    if handle in (None, windows._INVALID):
        return ctypes.get_last_error()
    k.CloseHandle(handle)
    return 0


@windows_only
def test_windows_this_account_gets_the_single_rights_and_never_a_new_instance():
    windows = _windows()
    # Without the Administrators entry: the CI runner's account is an enabled
    # administrator, and through that entry everything would open.
    listener, _echo = _listener(windows.descriptor(windows.user_sid(), admins=False))
    try:
        check("a generic open is refused", _generic_open(listener.name)
              == windows.ERROR_ACCESS_DENIED)
        check("so is another server instance of the name", _another_instance(listener.name)
              == windows.ERROR_ACCESS_DENIED)
        check("the single rights open it", _ask(_connect(listener)).get("echo") == "hello")
    finally:
        listener.close()
    # The canary: the same calls through a descriptor that grants this account all.
    listener, _echo = _listener(f"D:P(A;;GA;;;{windows.user_sid()})")
    try:
        check("canary: a generic open goes through", _generic_open(listener.name) == 0)
        check("canary: so does another instance", _another_instance(listener.name) == 0)
    finally:
        listener.close()


@windows_only
def test_windows_a_refused_open_names_a_network_sign_in_apart_from_another_account(
        monkeypatch):
    windows = _windows()
    listener, _echo = _listener("D:P(A;;GA;;;SY)")      # only SYSTEM: this account is refused
    try:
        reasons = {}
        for network in (False, True):
            monkeypatch.setattr(windows, "network_sign_in", lambda n=network: n)
            with pytest.raises(localchannel.Unreachable) as refused:
                _connect(listener, 0.5)
            reasons[network] = str(refused.value)
        check("another account", reasons[False] == windows.OTHER_ACCOUNT, f"({reasons})")
        check("a network sign-in", reasons[True] == windows.NETWORK_SIGN_IN, f"({reasons})")
    finally:
        listener.close()


@windows_only
def test_windows_a_window_without_administrator_rights_takes_the_next_client_after_one():
    # Such a window may not add a second instance (the descriptor without the
    # Administrators entry is what its token amounts to). After the first client
    # left, the next one must still get in.
    windows = _windows()
    listener, echo = _listener(windows.descriptor(windows.user_sid(), admins=False))
    try:
        check("the first client", _ask(_connect(listener)).get("echo") == "hello")
        check("it left", wait_until(lambda: echo.closed, 30))
        second = None
        deadline = time.monotonic() + 30
        while second is None and time.monotonic() < deadline:
            try:
                second = _connect(listener, 0.5)
            except localchannel.Unreachable:
                time.sleep(0.1)             # between the first instance and the next
        check("the next client gets in", second is not None)
        check("and is answered", _ask(second).get("echo") == "hello")
    finally:
        listener.close()


@windows_only
def test_windows_one_offer_per_account_and_its_file_goes_with_it(monkeypatch, tmp_path):
    monkeypatch.setenv("BEAN_DATA_DIR", str(tmp_path))
    first = localchannel.Offer(_Echo())
    try:
        check("the file names the pipe", os.path.exists(localchannel.window_file()))
        with pytest.raises(localchannel.Taken):
            localchannel.Offer(_Echo())
        check("a client finds it through the file",
              _ask(localchannel.connect(1.0)).get("echo") == "hello")
    finally:
        first.close()
    check("the file is gone", not os.path.exists(localchannel.window_file()))
    with pytest.raises(localchannel.Unreachable, match="not open"):
        localchannel.connect(0.5)


@windows_only
def test_windows_a_window_that_answers_nobody_still_keeps_the_channel(monkeypatch, tmp_path):
    # A window busy with its one client (no administrator rights), or between two,
    # answers nobody for a moment. Asked "do you answer?", it looked closed, and the
    # next window took the file from it. Its claim is what counts now.
    monkeypatch.setenv("BEAN_DATA_DIR", str(tmp_path))
    held = common.Claim(localchannel.lock_file())       # a window, with no pipe that answers
    try:
        with pytest.raises(localchannel.Taken):
            localchannel.Offer(_Echo())
        check("the file was left alone", not os.path.exists(localchannel.window_file()))
    finally:
        held.release()
    canary = localchannel.Offer(_Echo())                # free once that window is gone
    canary.close()


@windows_only
def test_windows_a_client_closed_before_it_started_lets_the_window_see_it_go():
    listener, echo = _listener()
    try:
        client = _connect(listener)
        came = wait_until(lambda: echo.conns, 30)
        client.close()                      # never started: its handle must go all the same
        check("the window saw it come", came)
        check("and go", wait_until(lambda: echo.closed, 30))
    finally:
        listener.close()


@windows_only
def test_windows_closing_leaves_a_file_another_window_wrote_since(monkeypatch, tmp_path):
    monkeypatch.setenv("BEAN_DATA_DIR", str(tmp_path))
    offer = localchannel.Offer(_Echo())
    with open(localchannel.window_file(), "w", encoding="utf-8") as fh:
        json.dump({"pipe": offer._listener.name + "-other", "pid": 4}, fh)
    offer.close()
    check("the other window's file stays", os.path.exists(localchannel.window_file()))


# -- Linux: a real unix socket ---------------------------------------------------- #
linux_only = pytest.mark.skipif(not LINUX or (LINUX and os.geteuid() == 0),
                                reason="the person's own socket, on Linux, not as root")


@pytest.fixture
def runtime_dir(monkeypatch, tmp_path_factory):
    """The person's runtime folder AND root's, both the test's own: the client tries
    root's socket first, and a window open as root on this machine must not answer.

    Not ``tmp_path``: with the test's name in it, and the worker's under pytest-xdist, the
    socket's path is longer than the 107 characters Linux takes."""
    own = tmp_path_factory.mktemp("s")
    folder = own / "run"
    folder.mkdir(mode=0o700)
    os.chmod(folder, 0o700)
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(folder))
    monkeypatch.setattr(_linux(), "ROOT_DIR", str(own / "root-run"))
    return folder


def _linux():
    from beantester.localchannel import linux
    return linux


@linux_only
def test_linux_a_question_gets_its_answer_and_the_kernel_says_who_asked(runtime_dir):
    linux = _linux()
    echo = _Echo()
    listener = linux.Listener(echo)
    try:
        check("the person's own folder", os.path.dirname(listener.name) == str(runtime_dir))
        mode = stat.S_IMODE(os.lstat(listener.name).st_mode)
        check("the socket is the person's only", mode == 0o600, f"({oct(mode)})")
        conn = linux.connect(1.0)
        check("the client knows the window's pid", conn.peer_pid == os.getpid())
        check("answered", _ask(conn).get("echo") == "hello")
        check("the window knows the client's pid", echo.conns[0].peer_pid == os.getpid())
    finally:
        listener.close()
    check("the socket is gone", not os.path.exists(listener.name))
    with pytest.raises(localchannel.Unreachable, match="not open"):
        linux.connect(0.5)


@linux_only
def test_linux_a_socket_a_closed_window_left_is_cleared(runtime_dir):
    linux = _linux()
    path = linux.own_path(os.getuid())
    stale = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    stale.bind(path)
    stale.close()                           # the file stays, nobody listens
    listener = linux.Listener(_Echo())
    try:
        check("it took the path", listener.name == path)
        check("and answers", _ask(linux.connect(1.0)).get("echo") == "hello")
    finally:
        listener.close()


@linux_only
def test_linux_a_live_window_is_never_pushed_aside(runtime_dir):
    linux = _linux()
    first = linux.Listener(_Echo())
    try:
        with pytest.raises(localchannel.Taken):
            linux.Listener(_Echo())
        check("the first still answers", _ask(linux.connect(1.0)).get("echo") == "hello")
    finally:
        first.close()


@linux_only
def test_linux_a_window_that_answers_nobody_is_not_pushed_aside_either(runtime_dir):
    # Its socket is there and nobody accepts on it (a window between bind and
    # listen, or one whose accept is behind): asked "do you answer?", it looked
    # closed and lost its socket. The claim beside it is what counts now.
    linux = _linux()
    path = linux.own_path(os.getuid())
    held = common.Claim(linux.lock_path(path))
    silent = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    silent.bind(path)
    try:
        with pytest.raises(localchannel.Taken):
            linux.Listener(_Echo())
        check("its socket is left where it is", os.path.exists(path))
    finally:
        silent.close()
        held.release()
    canary = linux.Listener(_Echo())        # the claim let go: the socket left is cleared
    canary.close()


@linux_only
def test_linux_a_folder_others_can_write_is_refused(runtime_dir, monkeypatch):
    # The folder is SEEN as others' to write (its mode as lstat reports it): the
    # check is the code's, and no folder is ever made writable for everyone.
    linux = _linux()
    real = os.lstat

    def lstat(path, *args, **kwargs):
        st = real(path, *args, **kwargs)
        if str(path) != str(runtime_dir):
            return st
        return os.stat_result((st.st_mode | stat.S_IWOTH,) + tuple(st)[1:])
    monkeypatch.setattr(os, "lstat", lstat)
    with pytest.raises(localchannel.Unavailable, match="not private"):
        linux.Listener(_Echo())
    monkeypatch.setattr(os, "lstat", real)
    canary = linux.Listener(_Echo())        # the same folder, seen as it is
    canary.close()


@linux_only
def test_linux_something_that_is_not_a_socket_is_left_alone(runtime_dir):
    linux = _linux()
    path = linux.own_path(os.getuid())
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("the person's file")
    with pytest.raises(localchannel.Unavailable, match="not a socket"):
        linux.Listener(_Echo())
    with open(path, encoding="utf-8") as fh:
        check("untouched", fh.read() == "the person's file")
