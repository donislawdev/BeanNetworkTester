"""Global shortcuts under Wayland: the desktop's portal, ``org.freedesktop.portal.
GlobalShortcuts`` (issue #311). Runs in the person-side helper (``person_helper``).

Under Wayland no program can hear a key another program has the focus for; the
desktop can, and the portal is how a program asks it to. What that means, measured
by the owner's Naughty Keyboard on Ubuntu 26.04 (GNOME 50, its OBS-217) and read in
the portal documentation:

* the program needs an id the desktop can find: ``Registry.Register`` succeeds
  only once ``<id>.desktop`` exists in the person's applications folder - so the
  helper writes it (``desktop.install``) when the person turned the shortcuts on;
* the program OFFERS a chord (``preferred_trigger``) and the desktop decides; it
  may show its own window first, and the person may change the chord there. So a
  bind can wait minutes, and it runs on a thread of its own;
* what the desktop gave comes back as ``trigger_description``, words for a person
  ("Press <Control><Alt>s"), shown in Settings as they are;
* a registration never says "another program has it": a chord the system itself
  uses is accepted and never fires. Settings says the desktop GAVE it, not that it
  works;
* the session lives as long as THIS connection does - which is why it is a
  library connection in a process that stays, and not one ``gdbus`` call each;
* ``Register`` is once per connection, and the first portal call on it: the portal
  refuses a second one and a late one with "Connection already associated with
  an application ID" (xdg-desktop-portal's ``registry.c`` and its
  ``test_no_reregister`` / ``test_late_register``, read 2026-12-02);
* Ubuntu 24.04 (portal backend 46.2) has no GlobalShortcuts at all (measured
  2026-12-01): the interface's ``version`` cannot be read, and Settings says "not
  available on this system".

ONE thread makes the calls, always for the NEWEST request: while the desktop's
window waits for the person, the person may change a chord twice, and only the
last table counts. The answer carries the request's ``seq``.
"""
import itertools
import queue
import threading

from .. import crashlog, desktop, hotkeys
from .common import CANCELLED, FAILED, NEEDS_ENTRY, NOT_GIVEN, OK, UNAVAILABLE

DEST = "org.freedesktop.portal.Desktop"
PATH = "/org/freedesktop/portal/desktop"
IFACE = "org.freedesktop.portal.GlobalShortcuts"
REGISTRY = "org.freedesktop.host.portal.Registry"
CREATE_S, BIND_S = 30.0, 300.0         # the desktop may ask the person first
_STOP = object()

_MODS = {"Ctrl": "CTRL", "Alt": "ALT", "Shift": "SHIFT", "Win": "LOGO"}


def trigger(chord):
    """``Ctrl+Alt+S`` -> ``CTRL+ALT+s``: the XDG shortcut syntax, a keysym last."""
    key = chord.key
    keysym = (hotkeys.NAMED_KEYS[key] if key in hotkeys.NAMED_KEYS
              else key.lower() if len(key) == 1 else key)
    return "+".join([_MODS[m] for m in chord.mods] + [keysym])


def _connect():                       # pragma: no cover - a real session bus
    from jeepney.io.threading import DBusRouter, open_dbus_connection
    return DBusRouter(open_dbus_connection(bus="SESSION"))


class _Cancelled(Exception):
    """The person closed the desktop's window without adding the shortcuts."""


class PortalShortcuts:
    def __init__(self, out, connect=None):
        self.out = out
        self._connect = connect or _connect
        self._router = None                 # set = registered and listening
        self._session = None
        self._tokens = itertools.count(1)
        self._wanted = None
        self._wake = threading.Condition()
        self._worker = None

    def bind(self, table, entry, seq=None):
        with self._wake:
            self._wanted = (list(table), entry, seq)
            if self._worker is None:
                self._worker = threading.Thread(target=self._work, name="bnt-portal",
                                                daemon=True)
                self._worker.start()
            self._wake.notify()

    def close(self):
        """The helper is leaving. Its connection closes with it, and the portal
        ends the session of a connection that closed - so nothing waits here for
        a call the desktop's window may still hold."""
        with self._wake:
            self._wanted = _STOP
            self._wake.notify()

    def _work(self):
        while True:
            with self._wake:
                while self._wanted is None:
                    self._wake.wait()
                wanted, self._wanted = self._wanted, None
            if wanted is _STOP:
                return
            table, entry, seq = wanted
            try:
                results = self._apply(table, entry)
            except _Cancelled:
                results = [[action, FAILED, CANCELLED] for action, _c, _d in table]
            except Exception as exc:        # said to the window, which shows it in Settings
                crashlog.note(exc, "globalkeys.portal")
                detail = str(exc)[:200] or type(exc).__name__
                results = [[action, FAILED, detail] for action, _c, _d in table]
            self.out({"op": "bound", "seq": seq, "results": results})

    # -- the calls ------------------------------------------------------------- #
    def _apply(self, table, entry):
        from jeepney import DBusAddress, new_method_call
        self._close_session()
        if not table:
            return []
        if self._router is None:
            self._router = self._connect()
            try:
                refusal = self._refusal(entry)
                if refusal is None:
                    self._listen()
            except BaseException:
                self._drop()
                raise
            if refusal is not None:
                self._drop()
                return [[action, *refusal] for action, _c, _d in table]
        portal = DBusAddress(PATH, DEST, IFACE)
        token = f"bnt{next(self._tokens)}"
        answer = self._request(new_method_call(
            portal, "CreateSession", "a{sv}",
            ({"handle_token": ("s", token), "session_handle_token": ("s", token)},)),
            token, CREATE_S)
        self._session = str(answer["session_handle"][1])
        shortcuts = [(action, {"description": ("s", description),
                               "preferred_trigger": ("s", trigger(hotkeys.parse(chord)))})
                     for action, chord, description in table]
        token = f"bnt{next(self._tokens)}"
        answer = self._request(new_method_call(
            portal, "BindShortcuts", "oa(sa{sv})sa{sv}",
            (self._session, shortcuts, "", {"handle_token": ("s", token)})),
            token, BIND_S)
        given = {str(sid): props for sid, props in answer.get("shortcuts", ("", []))[1]}
        results = []
        for action, _chord, _description in table:
            props = given.get(action)
            if props is None:
                results.append([action, FAILED, NOT_GIVEN])
            else:
                words = props.get("trigger_description", ("s", ""))[1]
                results.append([action, OK, str(words)])
        return results

    def _drop(self):
        """Forget a connection that is not registered and listening. It is never
        used again - it may have spent its one ``Register`` - so the next bind (the
        person turning the switch off and on) starts on a new one."""
        router, self._router = self._router, None
        with crashlog.quiet("globalkeys.portal"):
            router.close()

    def _refusal(self, entry):
        """``[status, detail]`` when this connection cannot have shortcuts, else None."""
        if not self._register(entry):
            return [FAILED, NEEDS_ENTRY]
        from jeepney import DBusAddress, Properties
        from jeepney.wrappers import DBusErrorResponse, unwrap_msg
        try:            # a portal without the interface has no "version" to read
            unwrap_msg(self._router.send_and_get_reply(
                Properties(DBusAddress(PATH, DEST, IFACE)).get("version"), timeout=CREATE_S))
        except DBusErrorResponse as exc:
            self.out({"op": "note", "text": f"GlobalShortcuts: {str(exc)[:200]}"})
            return [UNAVAILABLE, ""]
        return None

    def _register(self, entry):
        """Tell the portal this connection is ``desktop.ENTRY_ID`` - the first call
        on it, and the only ``Register`` (see the module's docstring). The portal
        knows an id only through its menu entry, so the entry is written first when
        no folder has one and the person agreed (``entry``): the portal's error for
        a missing entry is worded differently from one version to the next, so it
        is never read for this. True when registered."""
        from jeepney import DBusAddress, new_method_call
        from jeepney.wrappers import DBusErrorResponse, unwrap_msg
        if entry and desktop.find_entry() is None:
            written, why = desktop.install()
            if written is None:
                self.out({"op": "note", "text": f"menu entry not written: {why}"})
            else:
                self.out({"op": "entry", "path": written})
        try:
            unwrap_msg(self._router.send_and_get_reply(new_method_call(
                DBusAddress(PATH, DEST, REGISTRY), "Register", "sa{sv}",
                (desktop.ENTRY_ID, {})), timeout=CREATE_S))
        except DBusErrorResponse as exc:
            self.out({"op": "note", "text": f"Register: {str(exc)[:200]}"})
            return False
        return True

    def _request(self, message, token, timeout):
        """Send a portal call and wait for its ``Request.Response``; its results."""
        from jeepney import MatchRule
        from jeepney.bus_messages import message_bus
        from jeepney.wrappers import unwrap_msg
        router = self._router
        sender = router.unique_name[1:].replace(".", "_")
        path = f"{PATH}/request/{sender}/{token}"
        rule = MatchRule(type="signal", interface="org.freedesktop.portal.Request",
                         member="Response", path=path)
        # The filter and the match go in BEFORE the call: the answer can come first.
        with router.filter(rule, bufsize=4) as answers:
            unwrap_msg(router.send_and_get_reply(message_bus.AddMatch(rule), timeout=5))
            try:
                unwrap_msg(router.send_and_get_reply(message, timeout=timeout))
                try:
                    code, results = answers.get(timeout=timeout).body
                except queue.Empty:
                    raise RuntimeError(
                        f"no answer from the desktop in {timeout:.0f} s") from None
            finally:
                # The bus keeps a match until it is taken back, and caps how many
                # one connection may hold: every chord change would cost two.
                with crashlog.quiet("globalkeys.portal"):
                    router.send_and_get_reply(message_bus.RemoveMatch(rule), timeout=5)
        if code == 1:
            raise _Cancelled()
        if code != 0:
            raise RuntimeError(f"the desktop answered {code}")
        return results

    def _close_session(self):
        if self._session is None:
            return
        from jeepney import DBusAddress, new_method_call
        session, self._session = self._session, None
        with crashlog.quiet("globalkeys.portal"):      # a session already gone is fine
            self._router.send_and_get_reply(new_method_call(
                DBusAddress(session, DEST, "org.freedesktop.portal.Session"), "Close"),
                timeout=5)

    def _listen(self):
        from jeepney import MatchRule
        from jeepney.bus_messages import message_bus
        from jeepney.wrappers import unwrap_msg
        rule = MatchRule(type="signal", interface=IFACE, member="Activated", path=PATH)
        presses: "queue.Queue" = queue.Queue(maxsize=64)
        self._router.filter(rule, queue=presses)
        unwrap_msg(self._router.send_and_get_reply(message_bus.AddMatch(rule), timeout=5))
        threading.Thread(target=self._presses, args=(presses,), name="bnt-portal-keys",
                         daemon=True).start()

    def _presses(self, presses):
        while True:
            session, shortcut, _timestamp, _options = presses.get().body
            if session == self._session:     # not a press of a session closed since
                self.out({"op": "fired", "action": str(shortcut)})
