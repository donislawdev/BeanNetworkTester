"""The open window's side of the AI assistant channel (``beantester/localchannel/``).

While the window is open AND both assistant switches are on (Settings, "AI
assistants"), it offers the channel, and an assistant's MCP server
(``mcp/window.py``) asks the WINDOW to run its test. Why the window: on Windows an
assistant app runs without administrator rights and cannot start a real test
itself; the window got them when it started, and the person sees here what runs
and can stop it.

The rules, each kept here and not left to the caller:

* the channel's threads never touch Tk: they put what arrived on a queue, which
  the Tk thread empties every ``POLL_MS`` while the channel is open (the
  ``global_shortcuts`` pattern). Answers are queued on the connection - ``send``
  never blocks - so a client that stops reading cannot freeze the STOP button;
* the window checks again what the MCP server checked: both switches, a target in
  the settings and in every scenario step, nothing else running or starting;
* a test belongs to the connection that started it, and only that connection may
  change or stop it. The person's STOP and the START/STOP shortcut always stop it;
  the person's "Apply changes" (a profile shortcut that applies, too) makes it the
  person's test, and from then on the assistant can no longer change or stop it;
* nothing an assistant started outlives it: its connection closing (its app quit),
  a switch turned off or the window closing stops its test;
* the test runs through the window's own form, scenario and START, so the person
  sees exactly what runs, and the summary, the report and the exports all work.
  What the form held before is given back when the test ends - unless the person
  changed the form meanwhile, or took the test over.

The App calls five hooks: ``sync`` (startup, a switch changed), ``close``
(the window closes), ``settled`` (the session's state changed, from
``_sync_running_ui``), ``start_failed`` (no dialog for an assistant's start - the
person may not be looking; the log says it) and ``person_applied``.
"""
import functools
import queue

from .. import appinfo, clicontrol, crashlog, driver, localchannel, winenv
from ..eventlog import SessionEvents
from ..i18n import T, translate
from ..mcp import gate
from ..repro import build_repro_report, session_command
from ..scenario import every_state, first_unaimed
from ..settings import fixed_while_running, validate_settings
from . import advice, banners, session_repro

AREA = "gui.assistant_link"
POLL_MS = 100
MAX_CONNECTIONS = 5             # the pipe's own cap on Windows (``windows.MAX_INSTANCES``)
EVENTS_LIMIT = 500

_CONNECTED, _CLOSED = object(), object()

# Why an assistant's test ended, as the assistant reads it.
ENDS = {
    "assistant": "the assistant stopped it",
    "quit": "the assistant app closed its connection to the window",
    "switch": "the person turned off running tests by AI assistants",
    "person": "the person stopped it in the window",
    "duration": "its duration ran out",
    "fault": "a fault stopped it",
    "failed": "it did not start",
    "taken": ("the person changed it in the window, so it is the person's test now: it "
              "may still run, and you can no longer change or stop it"),
}
NO_RIGHTS = ("this window cannot capture traffic: it was not started as administrator "
             "(root on Linux). Ask the person to start Bean Network Tester again with "
             "those rights")


class Refused(Exception):
    """A command the window does not carry out; the message says why, in English."""


def _state(app):
    link = getattr(app.root, "_bnt_assistant_link", None)
    if link is None:
        link = Link(app)
        app.root._bnt_assistant_link = link
    return link


def _existing(app):
    return getattr(getattr(app, "root", None), "_bnt_assistant_link", None)


def allowed(app):
    """Both switches on: the channel may be open."""
    return bool(app.pref(gate.READ) and app.pref(gate.ACT))


# -- the App's hooks --------------------------------------------------------------- #

def sync(app):
    """Open the channel when it may be, close it when it may not (a switch went off)."""
    if app.session.closing or not localchannel.supported():
        return
    link = _state(app)
    if allowed(app) and link.offer is None:
        link.open()
    elif not allowed(app):
        link.problem = None
        if link.offer is not None or link.conns:
            link.shut("switch")


def close(app):
    """The window closes: no channel, no connection. ``on_close`` stops the test."""
    link = _existing(app)
    if link is not None:
        link.shut(None)


def settled(app):
    link = _existing(app)
    if link is not None:
        link.settled()


def start_failed(app, err):
    """True when the start that failed was an assistant's: the log says it, and the
    caller shows no dialog."""
    link = _existing(app)
    if link is None or link.owner is None or link.phase != "starting":
        return False
    link.start_error = str(err).strip() or type(err).__name__
    # The log is the person's, so it gets what the dialog would have said: the
    # advice that fits the error first (run as administrator, the driver...), then
    # the error. The assistant gets the error itself, in its own words.
    said = advice.start_failure_message(err, app._is_admin)
    app.log(T("log.assistant_start_failed", e=" ".join(said.split())))
    return True


def test_running(app):
    """Is a test of an assistant in this window now?"""
    link = _existing(app)
    return link is not None and link.owner is not None and bool(link.phase)


def person_applied(app):
    """The person applied changes to the running session: it is theirs from now."""
    link = _existing(app)
    if link is not None and not link.applying and link.owner is not None \
            and link.phase == "running":
        link.taken()


def card_text(app):
    """The Settings card's line about the channel, "" when there is nothing to say."""
    link = _existing(app)
    if not localchannel.supported() or not allowed(app) or link is None:
        return ""
    if link.offer is not None:
        return T("prefs.mcp_window_open")
    if link.problem is None:
        return ""
    kind, detail = link.problem
    switch = T("prefs.mcp_act")         # off and on again: ``sync`` offers the channel anew
    return T("prefs.mcp_window_other", switch=switch) if kind == "taken" \
        else T("prefs.mcp_window_failed", switch=switch, problem=detail)


# -- the form: what the assistant's test fills, and what is given back -------------- #

def _form_state(app):
    """Everything an assistant's start changes in the window, as values (the filter
    by its key: its text is the language's)."""
    return {"vars": {key: var.get() for key, var in app.vars.items() if key != "filter"},
            "toggles": {key: var.get() for key, var in app.toggles.items()},
            "filter": app._filter_cli_key(), "scenario": app._scenario,
            "scenario_name": app._scenario_name, "loop": bool(app.loop_var.get()),
            "profile": app._profile_key}


def _restore(app, state):
    for key, value in state["vars"].items():
        app.vars[key].set(value)
    for key, value in state["toggles"].items():
        app.toggles[key].set(value)
    app.set_filter_cli_key(state["filter"])
    _use_scenario(app, state["scenario"], state["scenario_name"], state["loop"])
    if app.form is not None:
        app.form.validate_all()
        app.form.apply_overrides()
    app.on_form_changed()


def _use_scenario(app, scen, name, loop):
    session_repro.use_scenario(app, scen, name)
    app.loop_var.set(loop)


def _fill(app, s, before):
    """``s`` into the form, read back as the window will run it. ``Refused``, with the
    form as ``before`` again, when the form does not hold exactly ``s``."""
    app._settings_to_widgets(s)
    try:
        got = app._settings_from_widgets()
    except ValueError as exc:
        _restore(app, before)
        raise Refused(f"the window's form refused them: {exc}") from None
    differ = sorted(key for key, value in s.items() if got.get(key) != value)
    if differ:
        _restore(app, before)
        raise Refused("the window's form cannot hold these settings as they are: "
                      + ", ".join(differ))


def _line(event):
    t, _wall, kind, text = event
    return f"{t:g} s {kind}: {translate(text, 'en')}"


# -- the link ------------------------------------------------------------------------ #

class Link:
    def __init__(self, app):
        self.app = app
        self.offer = None
        self.problem = None         # (kind, detail) why there is no channel, while wanted
        self.generation = 0         # one per opening: a command of an older one is dropped
        self.inbox = queue.SimpleQueue()
        self.conns = set()
        self.greeted = set()
        self.ends = {}              # connection -> its last test that ended
        self.polling = False
        self.banner = None
        self._clear_test()

    def _clear_test(self):
        self.owner = None           # the connection whose test is in the window
        self.phase = ""             # "starting", "running", "stopping"
        self.saved = None           # the form before the test, given back after it
        self.filled = None          # the form as the assistant left it
        self.stop_code = ""         # why the link asked the test to stop (``ENDS``)
        self.stop_when_settled = ""
        self.start_error = ""
        self.applying = False

    # -- the channel ------------------------------------------------------------ #
    def open(self):
        self.generation += 1
        generation = self.generation
        try:
            self.offer = localchannel.Offer(lambda conn: self._connected(generation, conn))
        except localchannel.Taken:
            self.problem = ("taken", "")
        except localchannel.Unavailable as exc:
            self.problem = ("failed", str(exc))
        else:
            self.problem = None
            self._poll_soon()

    def shut(self, code):
        """No channel from now. ``code``: stop the assistant's test for that reason
        (None when the caller stops it itself - the window closing)."""
        self.generation += 1
        if self.offer is not None:
            with crashlog.quiet(AREA):
                self.offer.close()
            self.offer = None
        for conn in list(self.conns):
            conn.close()
        self.conns.clear()
        self.greeted.clear()
        self.ends.clear()
        if code is None:
            self._clear_test()
        elif self.owner is not None and self.phase:
            self.app.log(T("log.assistant_switch_off"))
            self.stop(code)

    def _connected(self, generation, conn):
        """A client connected - on the channel's thread, so only queues."""
        self.inbox.put((generation, conn, _CONNECTED, None))
        conn.start(lambda message, problem: self.inbox.put((generation, conn, message, problem)),
                   lambda: self.inbox.put((generation, conn, _CLOSED, None)),
                   name="assistant-window-connection")

    def _poll_soon(self):
        if not self.polling:
            self.polling = True
            self.app.root.after(POLL_MS, self._poll)

    def _poll(self):
        self.polling = False
        with crashlog.quiet(AREA):
            self.drain()
            self.settled()          # a backstop: the App's hook says it first
        if self.offer is not None or self.conns:
            self._poll_soon()

    def drain(self):
        """Carry out what arrived. Tk thread only."""
        while True:
            try:
                generation, conn, message, problem = self.inbox.get_nowait()
            except queue.Empty:
                return
            if generation != self.generation:
                if message is _CONNECTED:
                    conn.close()        # accepted as its channel closed
                continue
            if message is _CONNECTED:
                if len(self.conns) < MAX_CONNECTIONS:
                    self.conns.add(conn)
                else:
                    conn.close()
            elif message is _CLOSED:
                self._gone(conn)
            elif conn in self.conns:
                with crashlog.quiet(AREA):
                    conn.send(self.answer(conn, message, problem))

    def answer(self, conn, message, problem):
        if message is None:
            return {"id": None, "ok": False, "error": problem}
        number = message.get("id")
        op = message.get("op")
        try:
            if op != "hello" and conn not in self.greeted:
                raise Refused("say hello first")
            command = COMMANDS.get(op) if isinstance(op, str) else None
            if command is None:
                raise Refused(f"no such command: {str(op)[:40]!r}")
            out = command(self, conn, message)
        except (Refused, ValueError) as exc:
            return {"id": number, "ok": False, "error": str(exc)}
        except Exception as exc:        # a bug here must not end the window
            crashlog.note(exc, AREA)
            return {"id": number, "ok": False, "error": f"{type(exc).__name__}: {exc}"}
        return dict(out, id=number, ok=True)

    def _gone(self, conn):
        self.conns.discard(conn)
        self.greeted.discard(conn)
        self.ends.pop(conn, None)
        if self.owner is conn and self.phase:
            self.app.log(T("log.assistant_gone"))
            self.stop("quit")

    # -- the test ------------------------------------------------------------- #
    def busy(self, conn):
        """Why no new test can start in the window now, "" when one can."""
        app = self.app
        if self.owner is conn and self.phase:
            return "your test still runs in the window: stop it first, or change it"
        if self.owner is not None:
            return "another AI assistant app's test runs in the window"
        if app.session.transition is not None:
            return "a test in the window is starting or stopping"
        if app.running:
            return "the person's test runs in the window"
        return ""

    def view(self, conn):
        """The test in the window as ``conn`` may see it, None when there is none."""
        app = self.app
        if not app.running and app.session.transition is None:
            return None
        whose = ("yours" if self.owner is conn else "another assistant app's"
                 if self.owner is not None else "the person's")
        state = self.phase or {"starting": "starting", "stopping": "stopping"}.get(
            app.session.transition, "running")
        settings = (session_repro.settings_of(app) if app.running
                    else app.session.starting_with)
        return {"whose": whose, "state": state, "settings": dict(settings or {})}

    def mine(self, conn):
        """The record of ``conn``'s test that ended, or None while it is in the window;
        ``Refused`` when ``conn`` has no test."""
        if self.owner is conn and self.phase:
            return None
        end = self.ends.get(conn)
        if end is None:
            raise Refused("no test of yours is in the window")
        return end

    def running_mine(self, conn):
        """``Refused`` unless ``conn``'s test runs now."""
        end = self.mine(conn)
        if end is not None:
            raise Refused(f"your test has ended: {end['why']}")
        if self.phase != "running":
            raise Refused(f"your test is {self.phase}")

    def stop(self, code):
        """Stop the assistant's test for ``code`` (``ENDS``): now, or once its start
        has settled (``stop`` does nothing while one is in flight)."""
        self.stop_code = self.stop_code or code
        app = self.app
        if self.phase == "starting" or app.session.transition == "starting":
            self.stop_when_settled = code
        elif app.session.transition is None and app.running:
            self.phase = "stopping"
            app.session.stop()

    def settled(self):
        """The window's session changed state (or the poll's backstop asks)."""
        app = self.app
        if self.owner is not None and app.session.transition is None:
            if app.running and self.phase == "starting":
                self.phase = "running"
                if self.stop_when_settled:
                    self.stop(self.stop_when_settled)
            elif not app.running and self.phase:
                self._ended()
        self.show_banner()

    def _ended(self):
        code = (self.start_error and "failed") or self.stop_code or {
            "duration": "duration", "fault": "fault"}.get(self.app.engine.stop_reason, "person")
        detail = self.start_error if code == "failed" else \
            str(self.app.engine.fault or "") if code == "fault" else ""
        why = f"{ENDS[code]}: {detail}" if detail else ENDS[code]
        if self.owner in self.conns:
            self.ends[self.owner] = self._record(why, ran=code != "failed")
        if self.saved is not None:
            if _form_state(self.app) == self.filled:
                _restore(self.app, self.saved)
                self.app.log(T("log.assistant_form_back"))
            else:
                self.app.log(T("log.assistant_form_kept"))
        self._clear_test()

    def taken(self):
        if self.owner in self.conns:
            self.ends[self.owner] = self._record(ENDS["taken"], ran=True, taken=True)
        self._clear_test()          # nothing given back: the form is the person's now
        self.app.log(T("log.assistant_taken"))
        self.show_banner()

    def _record(self, why, ran, taken=False):
        """What the assistant can still read of its test once it has ended. A person may be writing beside a bug
        moment right then, so its events are not a copy - but one that was ``taken`` goes on as the person's."""
        if not ran:
            return {"why": why, "summary": None, "report": None, "events": SessionEvents()}
        engine = self.app.engine
        settings = session_repro.settings_of(self.app) or {}
        counters = engine.stats_snapshot()
        return {"why": why,
                "summary": {"packets": counters.get("seen", 0), "counters": counters,
                            "fault": engine.fault, "stop_reason": engine.stop_reason,
                            "repro_command": session_command(engine, settings)},
                "report": build_repro_report(engine, settings),
                "events": engine.events.session(frozen=taken)}

    def show_banner(self):
        label = getattr(self.app, "assistant_warning", None)
        text = T("warn.assistant_test") if test_running(self.app) else ""
        if self.banner != (label, text):
            self.banner = (label, text)
            banners.show_assistant(self.app, text)


# -- the commands (``mcp/window.py`` sends them; one answer each) ---------------- #

def _hello(link, conn, message):
    program = message.get("program")
    if message.get("version") != localchannel.VERSION or program != appinfo.__version__:
        raise Refused(f"this window runs Bean Network Tester {appinfo.__version__} and the "
                      f"assistant's server {str(program)[:20]}: restart the assistant app, "
                      "or the window, so both run the same version")
    link.greeted.add(conn)
    return dict(_window_status(link, conn, message), version=localchannel.VERSION,
                program=appinfo.__version__)


def _window_status(link, conn, _message):
    return {"can_run_tests": bool(link.app._is_admin), "driver_opened": driver.opened_here(),
            "test": link.view(conn)}


def _start(link, conn, message):
    app = link.app
    if not allowed(app):
        raise Refused("the person has turned off running tests by AI assistants")
    busy = link.busy(conn)
    if busy:
        raise Refused(busy)
    if not app._is_admin:
        raise Refused(NO_RIGHTS)
    s, scen = clicontrol.request({"settings": message.get("settings", {}),
                                  "scenario": message.get("scenario")})
    where = first_unaimed(every_state(s, scen))
    if where:
        raise Refused(f"{where} name no target")
    before = _form_state(app)
    _fill(app, s, before)
    if scen is not None:
        _use_scenario(app, scen, session_repro.scenario_label(
            T("fields.scenario_from_assistant"), scen), scen.loop)
    else:
        _use_scenario(app, None, "", before["loop"])
    link.owner, link.phase, link.saved, link.filled = conn, "starting", before, _form_state(app)
    app.log(T("log.assistant_starting"))
    app.session.start()
    # A start that is quick can also be over here already: ``start`` polls once
    # at once, and that poll settles it - running (``settled`` made it "running"),
    # or failed (``_ended`` kept why, and the status says it). Only a start that
    # never began leaves the test "starting" with nothing in flight.
    never_began = (link.owner is conn and link.phase == "starting"
                   and app.session.transition is None and not app.running and not link.start_error)
    if never_began:
        _restore(app, before)
        link._clear_test()
        raise Refused("the window did not start it")
    with crashlog.quiet(AREA):
        # the person may be looking elsewhere
        (getattr(app, "flash", None) or functools.partial(winenv.flash_taskbar, app.root))()
    link.show_banner()
    return {"state": link.phase or "ended"}    # "ended": it failed at once, status says why


def _status(link, conn, _message):
    end = link.mine(conn)
    if end is not None:
        return {"state": "ended", "why": end["why"], "summary": end["summary"]}
    out = {"state": link.phase, "settings": dict(session_repro.settings_of(link.app) or {})}
    if link.app.running:
        out.update(clicontrol.status_of(link.app.engine))
    return out


def _apply(link, conn, message):
    app = link.app
    link.running_mine(conn)
    s, _none = clicontrol.request({"settings": message.get("settings")})
    validate_settings(s, "en")
    changed = fixed_while_running(s, session_repro.settings_of(app) or {},
                                  app.engine.capture_narrowed())
    if changed:
        raise Refused(clicontrol.TAKEN_AT_START + ", ".join(changed))
    where = first_unaimed(every_state(s, app._scenario))
    if where:
        raise Refused(f"{where} name no target")
    if app._is_dirty():         # filling the form would wipe what the person typed
        raise Refused("the person is editing the form in the window: ask them to apply "
                      "or undo their edits first")
    _fill(app, s, _form_state(app))
    link.applying = True
    try:
        app.apply_if_running()
    finally:
        link.applying = False
    link.filled = _form_state(app)
    app.log(T("log.assistant_changed"))
    return {}


def _reset(link, conn, message):
    link.running_mine(conn)
    clicontrol.reset(message.get("seconds"), link.app.engine)
    link.app.log(T("log.assistant_reset", seconds=f"{float(message['seconds']):g}"))
    return {}


def _connections(link, conn, message):
    limit = clicontrol.connections_limit(message)
    end = link.mine(conn)
    if end is None:
        return {"connections": link.app.engine.connections_snapshot(limit=limit)}
    return {"connections": ((end["report"] or {}).get("connections") or [])[:limit]}


def _session_of(link, conn):
    """Whose events this assistant may read."""
    end = link.mine(conn)
    if end:
        return end["events"]
    if link.phase == "starting":    # the log is still the one of the session before, maybe the person's own
        return SessionEvents()
    return link.app.engine.events.session()


def _events(link, conn, message):
    since, limit = message.get("since", 0), message.get("limit", EVENTS_LIMIT)
    notes = message.get("notes_since", 0)
    for name, value, low, high in (("since", since, 0, None), ("limit", limit, 1, EVENTS_LIMIT),
                                   ("notes_since", notes, 0, None)):
        if not isinstance(value, int) or isinstance(value, bool) or value < low \
                or (high is not None and value > high):
            raise Refused(f"{name} must be a whole number of at least {low}"
                          + (f" and at most {high}" if high else ""))
    session = _session_of(link, conn)
    events, newest, noted = link.app.engine.events.after(since, limit, notes, session)
    return {"session": session.number, "events": [[n, _line(event)] for n, event in events], "newest": newest,
            "notes": [[n, at, _line(event)] for n, at, event in noted]}


def _report(link, conn, _message):
    end = link.mine(conn)
    if end is not None:
        return {"report": end["report"]}
    return {"report": build_repro_report(link.app.engine,
                                         session_repro.settings_of(link.app) or {})}


def _stop(link, conn, _message):
    end = link.mine(conn)
    if end is not None:
        return {"state": "ended", "why": end["why"]}
    link.app.log(T("log.assistant_stopping"))
    link.stop("assistant")
    return {"state": link.phase or "stopping"}


COMMANDS = {"hello": _hello, "window_status": _window_status, "start": _start,
            "status": _status, "apply": _apply, "reset": _reset,
            "connections": _connections, "events": _events, "report": _report,
            "stop": _stop}
