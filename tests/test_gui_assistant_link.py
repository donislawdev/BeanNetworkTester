"""The window's side of the AI assistant channel (``beantester/gui/assistant_link.py``).

Each test builds the App on the fake tkinter (``gui_harness.run_gui``) and talks to
the link the way the channel's threads do: what a connection says is put on the
link's queue and the Tk thread's ``drain`` answers it. One test goes through a real
pipe (a real unix socket on Linux) end to end; the harness keeps that channel in the
test's own folder, so nothing here reaches a window that is open on the machine.
"""
import textwrap

from gui_harness import run_gui

SETUP = """
import time
from beantester import appinfo, localchannel
from beantester.gui import assistant_link, dialogs
from beantester.mcp import gate

class Conn:
    def __init__(self):
        self.sent = []
        self.closed = False
    def send(self, message):
        self.sent.append(message)
        return True
    def close(self, after_sending=False):
        self.closed = True

started, stops, dialog = [], [], []
app.engine.start = lambda filt, divert=None, duration=0, **kw: started.append(filt)
app.engine.stop = lambda *a, **k: stops.append(1)
dialogs.show_start_failure = lambda *a, **k: dialog.append(a)
app._is_admin = True
app.set_pref(gate.READ, True)
app.set_pref(gate.ACT, True)
link = assistant_link._state(app)
logged = []
_log = app.log
app.log = lambda text, *a, **k: (logged.append(text), _log(text, *a, **k))

def ask(conn, op, **fields):
    link.inbox.put((link.generation, conn, dict(fields, op=op, id=len(conn.sent) + 1), None))
    link.drain()
    return conn.sent[-1]

def connect():
    conn = Conn()
    link.inbox.put((link.generation, conn, assistant_link._CONNECTED, None))
    link.drain()
    hello = ask(conn, "hello", version=localchannel.VERSION, program=appinfo.__version__)
    assert hello["ok"], hello
    return conn

def settle():
    app.session.wait_until_settled()
    link.settled()

def form(key):
    return app.vars[key].get()

def banner():
    label = app.assistant_warning
    return label.kw.get("text", "") if label.winfo_ismapped() else ""

AIM = {"target": "app-under-test.exe", "loss": 10}
"""


def _run(body, **kwargs):
    return run_gui(SETUP + textwrap.dedent(body), lang="en", **kwargs)


def test_the_switches_open_the_channel_and_a_real_client_is_answered():
    _run("""
        import threading
        assistant_link.sync(app)
        assert link.offer is not None, link.problem
        assert assistant_link.card_text(app) == bnt.T("prefs.mcp_window_open")

        client = localchannel.Client(localchannel.connect(2.0))
        out = {}
        asking = threading.Thread(target=lambda: out.update(answer=client.ask(
            "hello", 5.0, version=localchannel.VERSION, program=appinfo.__version__)))
        asking.start()
        deadline = time.monotonic() + 30
        while asking.is_alive() and time.monotonic() < deadline:
            link.drain()            # the Tk thread's poll
            time.sleep(0.02)
        assert out["answer"]["ok"] and out["answer"]["can_run_tests"] is True, out

        app.set_pref(gate.ACT, False)
        assistant_link.sync(app)
        assert link.offer is None and not link.conns
        assert assistant_link.card_text(app) == ""
        deadline = time.monotonic() + 30
        while not client.gone and time.monotonic() < deadline:
            time.sleep(0.02)
        assert client.gone, "turning the switch off closes the connection"
        try:
            localchannel.connect(0.5)
            raise AssertionError("the channel still answers with the switch off")
        except localchannel.Unreachable:
            pass
    """)


def test_the_card_says_why_there_is_no_channel():
    _run("""
        class Taken:
            def __init__(self, *_a):
                raise localchannel.Taken()
        class Broken:
            def __init__(self, *_a):
                raise localchannel.Unavailable("the pipe could not be made: denied")
        assistant_link.localchannel.Offer = Taken
        assistant_link.sync(app)
        switch = bnt.T("prefs.mcp_act")
        text = assistant_link.card_text(app)
        assert text == bnt.T("prefs.mcp_window_other", switch=switch), text
        assert switch in text, "it says which switch to turn off and on"
        assistant_link.localchannel.Offer = Broken
        link.offer = None
        link.open()
        text = assistant_link.card_text(app)
        assert text == bnt.T("prefs.mcp_window_failed", switch=switch,
                             problem="the pipe could not be made: denied"), text
        assert switch in text and "denied" in text, text
        app.set_pref(gate.READ, False)
        assistant_link.sync(app)
        assert assistant_link.card_text(app) == "", "nothing to say with a switch off"
    """)


def test_nothing_before_hello_and_never_another_version():
    _run("""
        conn = Conn()
        link.inbox.put((link.generation, conn, assistant_link._CONNECTED, None))
        link.drain()
        out = ask(conn, "window_status")
        assert not out["ok"] and "hello first" in out["error"], out
        out = ask(conn, "hello", version=localchannel.VERSION, program="0.0.1")
        assert not out["ok"] and "same version" in out["error"], out
        out = ask(conn, "hello", version=localchannel.VERSION + 1, program=appinfo.__version__)
        assert not out["ok"], out
        out = ask(conn, "no_such", )
        assert not out["ok"], out
        link.inbox.put((link.generation, conn, None, "a line longer than 64 bytes"))
        link.drain()
        assert conn.sent[-1] == {"id": None, "ok": False,
                                 "error": "a line longer than 64 bytes"}, conn.sent[-1]
    """)


def test_an_assistants_test_runs_through_the_form_and_the_form_comes_back():
    _run("""
        app.vars["target"].set("persons.exe")
        app.vars["loss"].set("3")
        conn = connect()
        out = ask(conn, "start", settings=AIM)
        assert out == {"id": 2, "ok": True, "state": "starting"}, out
        assert bnt.T("log.assistant_starting") in logged
        settle()
        assert app.running and link.phase == "running" and started, (app.running, link.phase)
        assert form("target") == "app-under-test.exe" and float(form("loss")) == 10
        assert banner() == bnt.T("warn.assistant_test"), banner()

        out = ask(conn, "status")
        assert out["ok"] and out["state"] == "running", out
        assert out["settings"]["target"] == "app-under-test.exe", out
        out = ask(conn, "window_status")
        assert out["test"]["whose"] == "yours", out

        out = ask(conn, "stop")
        assert out["ok"] and out["state"] == "stopping", out
        settle()
        assert not app.running and stops == [1]
        assert form("target") == "persons.exe" and float(form("loss")) == 3, "given back"
        assert bnt.T("log.assistant_form_back") in logged
        assert banner() == "", banner()
        out = ask(conn, "status")
        assert out["state"] == "ended" and out["why"] == assistant_link.ENDS["assistant"], out
        assert out["summary"]["repro_command"], out
        out = ask(conn, "stop")
        assert out["ok"] and out["state"] == "ended", "stopping again says it ended"
    """)


def test_a_start_is_refused_without_a_target_rights_or_the_switch():
    _run("""
        conn = connect()
        out = ask(conn, "start", settings={"loss": 10})
        assert not out["ok"] and "name no target" in out["error"], out
        scenario = {"steps": [{"at": 0, "settings": dict(AIM)},
                              {"at": 5, "settings": {"target": "", "loss": 5}}]}
        out = ask(conn, "start", settings=AIM, scenario=scenario)
        assert not out["ok"] and "5 s" in out["error"], out
        app._is_admin = False
        out = ask(conn, "start", settings=AIM)
        assert not out["ok"] and out["error"] == assistant_link.NO_RIGHTS, out
        app._is_admin = True
        app.set_pref(gate.ACT, False)
        out = ask(conn, "start", settings=AIM)
        assert not out["ok"] and "turned off" in out["error"], out
        assert not started and not app.running and link.owner is None
    """)


def test_the_persons_test_is_never_the_assistants():
    _run("""
        app.vars["target"].set("persons.exe")
        app.session.start()
        settle()
        assert app.running
        conn = connect()
        out = ask(conn, "start", settings=AIM)
        assert not out["ok"] and "the person's test" in out["error"], out
        out = ask(conn, "window_status")
        assert out["test"]["whose"] == "the person's", out
        for op in ("stop", "status", "events", "report", "connections"):
            out = ask(conn, op)
            assert not out["ok"] and "no test of yours" in out["error"], (op, out)
        assert app.running and not stops, "nothing an assistant asked stopped it"
    """)


def test_only_the_assistant_that_started_a_test_may_change_or_stop_it():
    _run("""
        first, second = connect(), connect()
        assert ask(first, "start", settings=AIM)["ok"]
        settle()
        out = ask(second, "start", settings=AIM)
        assert not out["ok"] and "another AI assistant app's test" in out["error"], out
        out = ask(second, "stop")
        assert not out["ok"] and "no test of yours" in out["error"], out
        out = ask(second, "apply", settings=dict(AIM, loss=50))
        assert not out["ok"], out
        out = ask(second, "window_status")
        assert out["test"]["whose"] == "another assistant app's", out
        out = ask(first, "start", settings=AIM)
        assert not out["ok"] and "still runs" in out["error"], out
        assert app.running and not stops
    """)


def test_the_persons_apply_makes_the_test_theirs():
    _run("""
        conn = connect()
        assert ask(conn, "start", settings=AIM)["ok"]
        settle()
        app.vars["loss"].set("40")
        app.apply_if_running()
        assert link.owner is None and banner() == "", (link.owner, banner())
        assert bnt.T("log.assistant_taken") in logged
        out = ask(conn, "status")
        assert out["state"] == "ended" and out["why"] == assistant_link.ENDS["taken"], out
        out = ask(conn, "stop")
        assert out["state"] == "ended", out
        assert app.running and not stops, "the assistant can no longer stop it"
        app.session.stop()
        settle()
        assert float(form("loss")) == 40, "the person's form is not given back over"
        assert bnt.T("log.assistant_form_back") not in logged
    """)


def test_an_assistants_apply_changes_its_test_and_never_what_start_fixed():
    _run("""
        conn = connect()
        assert ask(conn, "start", settings=AIM)["ok"]
        settle()
        out = ask(conn, "apply", settings=dict(AIM, loss=30))
        assert out["ok"], out
        assert float(form("loss")) == 30 and link.owner is conn, "still the assistant's"
        assert abs(app.engine.core.loss - 0.30) < 1e-9, ("the running test took it, "
                                                         f"not only the form: {app.engine.core.loss}")
        assert bnt.T("log.assistant_changed") in logged
        out = ask(conn, "apply", settings=dict(AIM, filter="tcp"))
        assert not out["ok"] and "filter" in out["error"], out
        out = ask(conn, "apply", settings={"loss": 30})
        assert not out["ok"] and "name no target" in out["error"], out
        app.vars["loss"].set("45")              # the person types, without applying
        out = ask(conn, "apply", settings=dict(AIM, loss=35))
        assert not out["ok"] and "editing the form" in out["error"], out
        assert form("loss") == "45", "what the person typed stays"
    """)


def test_a_form_the_person_changed_meanwhile_is_kept():
    _run("""
        app.vars["target"].set("persons.exe")
        conn = connect()
        assert ask(conn, "start", settings=AIM)["ok"]
        settle()
        app.vars["loss"].set("25")              # typed, not applied
        assert ask(conn, "stop")["ok"]
        settle()
        assert float(form("loss")) == 25 and form("target") == "app-under-test.exe"
        assert bnt.T("log.assistant_form_kept") in logged
    """)


def test_a_stop_while_the_test_starts_stops_it_once_it_has_started():
    _run("""
        import threading
        gate_open = threading.Event()
        app.engine.start = lambda filt, divert=None, duration=0, **kw: gate_open.wait(120)
        conn = connect()
        assert ask(conn, "start", settings=AIM)["ok"]
        out = ask(conn, "stop")
        assert out["ok"] and out["state"] == "starting", out
        gate_open.set()
        settle()                                # started, then asked to stop
        settle()                                # stopped
        assert not app.running and stops == [1], (app.running, stops)
        out = ask(conn, "status")
        assert out["why"] == assistant_link.ENDS["assistant"], out
    """)


def test_the_assistant_app_closing_stops_its_test():
    _run("""
        conn = connect()
        assert ask(conn, "start", settings=AIM)["ok"]
        settle()
        link.inbox.put((link.generation, conn, assistant_link._CLOSED, None))
        link.drain()
        assert bnt.T("log.assistant_gone") in logged
        settle()
        assert not app.running and stops == [1] and link.owner is None
    """)


def test_the_switch_going_off_stops_the_assistants_test():
    _run("""
        assistant_link.sync(app)
        conn = connect()
        assert ask(conn, "start", settings=AIM)["ok"]
        settle()
        app.set_pref(gate.ACT, False)
        assistant_link.sync(app)
        assert conn.closed and bnt.T("log.assistant_switch_off") in logged
        settle()
        assert not app.running and stops == [1]
    """)


def test_a_failed_start_of_an_assistant_shows_no_dialog():
    _run("""
        def refuse(filt, divert=None, duration=0, **kw):
            raise OSError("the driver refused")
        app.engine.start = refuse
        conn = connect()
        assert ask(conn, "start", settings=AIM)["ok"]
        settle()
        assert dialog == [], "the person may not be looking: the log says it"
        assert any("the driver refused" in line for line in logged), logged
        out = ask(conn, "status")
        assert out["state"] == "ended" and "the driver refused" in out["why"], out
        assert out["summary"] is None, out
        # The canary: the person's own start that fails still shows the dialog.
        app.session.start()
        settle()
        assert len(dialog) == 1, dialog
    """)


def test_a_start_that_is_over_before_the_answer_is_not_called_refused():
    # ``_start`` polls once at once: a quick worker's start is settled inside it. It
    # was answered "the window did not start it" while it ran, and its form was
    # taken back from under it.
    _run("""
        def at_once(kind, work):
            app.session.transition = kind
            err = None
            try:
                work()
            except BaseException as exc:
                err = exc
            app.session._results.put((kind, err))
            app.session._poll()
        app.session._begin = at_once

        conn = connect()
        out = ask(conn, "start", settings=AIM)
        assert out["ok"] and out["state"] == "running", out
        assert app.running and link.owner is conn and link.phase == "running"
        assert form("target") == "app-under-test.exe", "the form stays the test's"
        assert ask(conn, "stop")["ok"]
        settle()

        def refuse(filt, divert=None, duration=0, **kw):
            raise OSError("the driver refused")
        app.engine.start = refuse
        out = ask(conn, "start", settings=AIM)
        assert out["ok"] and out["state"] == "ended", out
        out = ask(conn, "status")
        assert out["state"] == "ended" and "the driver refused" in out["why"], out
        assert dialog == [], dialog

        # The canary: a start the window refuses before anything begins is refused.
        app.session.start = lambda: None
        out = ask(conn, "start", settings=AIM)
        assert not out["ok"] and "did not start" in out["error"], out
        assert link.owner is None
    """)


def test_events_are_numbered_from_start_and_bounded():
    _run("""
        conn = connect()
        assert ask(conn, "start", settings=AIM)["ok"]
        settle()
        for n in range(3):
            app.engine.log_event("INFO", f"line {n}")
        out = ask(conn, "events")
        numbers = [n for n, _line in out["events"]]
        assert numbers == list(range(1, out["newest"] + 1)), out
        out = ask(conn, "events", since=out["newest"] - 1)
        assert len(out["events"]) == 1 and "line 2" in out["events"][0][1], out
        for bad in ({"since": -1}, {"limit": 0}, {"limit": 501}, {"limit": True},
                    {"since": "1"}, {"notes_since": -1}, {"notes_since": "1"}):
            out = ask(conn, "events", **bad)
            assert not out["ok"], (bad, out)
        assert ask(conn, "stop")["ok"]
        settle()
        out = ask(conn, "events", since=0)
        assert any("line 2" in line for _n, line in out["events"]), "kept after the end"
    """)


def test_the_words_a_person_put_beside_an_event_come_after_it():
    _run("""
        conn = connect()
        assert ask(conn, "start", settings=AIM)["ok"]
        settle()
        marked = app.engine.log_event("BUG", "events.bug_marker")
        newest = ask(conn, "events")["newest"]
        app.engine.events.annotate(marked, "the photo did not load")
        out = ask(conn, "events", since=newest)
        assert out["events"] == [], out
        [(number, event, line)] = out["notes"]
        assert (number, event) == (1, newest) and "did not load" in line, out
        assert ask(conn, "events", since=newest, notes_since=1)["notes"] == []
        assert ask(conn, "stop")["ok"]
        settle()
        assert ask(conn, "events")["notes"] == [[number, event, line]], "kept after the end"
        assert ask(conn, "events", notes_since=1)["notes"] == []
    """)


def test_words_written_when_the_test_is_over_still_arrive_and_nothing_of_the_next_one():
    """Its time can run out while a person writes what they saw."""
    _run("""
        conn = connect()
        assert ask(conn, "start", settings=AIM)["ok"]
        settle()
        marked = app.engine.log_event("BUG", "events.bug_marker")
        assert ask(conn, "stop")["ok"]
        settle()
        app.engine.events.annotate(marked, "the photo did not load")
        before = ask(conn, "events")
        assert "did not load" in before["notes"][0][2], before
        app.engine.events.clear()               # a person's own session
        app.engine.events.annotate(app.engine.log_event("BUG", "x"), "nobody else reads this")
        assert dict(ask(conn, "events"), id=0) == dict(before, id=0)
    """)


def test_a_test_the_person_took_over_keeps_what_they_write_to_themselves():
    _run("""
        conn = connect()
        assert ask(conn, "start", settings=AIM)["ok"]
        settle()
        marked = app.engine.log_event("BUG", "events.bug_marker")
        app.vars["loss"].set("40")
        app.apply_if_running()
        assert ask(conn, "status")["why"] == assistant_link.ENDS["taken"]
        app.engine.events.annotate(marked, "nobody else reads this")
        app.engine.log_event("BUG", "nor this")
        out = ask(conn, "events")
        assert out["notes"] == [] and "nor this" not in str(out), out
        assert "BUG" in str(out["events"]), "what there was until then stays"
    """)


def test_while_the_test_starts_the_events_of_the_session_before_are_nobody_elses():
    _run("""
        app.engine.log_event("BUG", "what the person did before")
        conn = connect()
        link.phase, link.owner = "starting", conn
        out = ask(conn, "events")
        assert out["events"] == [] and out["newest"] == 0, out
        link.phase = "running"
        assert "before" in str(ask(conn, "events")["events"]), "canary: they were there to read"
    """)


def test_closing_the_window_closes_the_channel_first():
    _run("""
        assistant_link.sync(app)
        conn = connect()
        assert ask(conn, "start", settings=AIM)["ok"]
        settle()
        assistant_link.close(app)
        assert link.offer is None and conn.closed and link.owner is None
    """)
