"""The path ladder (``beantester/ladder.py``) and its window (``gui/ladder_dialog.py``).

The ladder is a scenario that blocks a call's ways through the network one at a
time and opens them again. What it must never do is block MORE than the computers
it names - so the block each rung sets is matched here against packets, not only
read back as text.
"""
import random

from beantester import BeanCore, ladder
from beantester.core import compile_endpoint
from beantester.scenario import parse_scenario
from fakes import check
from gui_harness import run_gui

PEER, PEER6, PUBLIC, RELAY = "192.168.1.20", "fd00::20", "203.0.113.5", "141.101.90.1"


def blocked_by(block_ip, address):
    """Does the block a rung sets drop a packet to ``address``? Asked of the core."""
    core = BeanCore()
    core.set_block(bool(block_ip), *compile_endpoint(block_ip, ""))
    decision = core.decide(100, True, 50000, 0.0, random.Random(1), remote_ip=address,
                           remote_port=3478)
    return decision.drop and decision.reason == "block"


def test_each_rung_blocks_one_more_way_then_all_open_for_as_long():
    steps = ladder.rungs(f"{PEER}, {PEER6}", PUBLIC, RELAY, 30)
    check("five rungs of 30 s and the end, so the open one lasts as long as the others",
          [r.at for r in steps] == [0, 30, 60, 90, 120, 150], f"({steps})")
    played = parse_scenario(ladder.scenario(steps))
    check("a session that ends with its scenario stays open for one step",
          played.duration - 120 == 30, f"({played.duration})")
    check("each rung blocks what the one before did, and one more way",
          [r.blocked for r in steps] == [(), (PEER, PEER6), (PEER, PEER6, PUBLIC),
                                          (PEER, PEER6, PUBLIC, RELAY), (), ()])
    check("each rung says what it leaves",
          [(r.says, r.left) for r in steps]
          == [("ladder.rung_open", ""), ("ladder.rung_peer", "ladder.left_both"),
              ("ladder.rung_public", "ladder.left_relay"),
              ("ladder.rung_turn", "ladder.left_none"), ("ladder.rung_reopen", ""),
              ("ladder.rung_end", "")])


def test_what_a_step_leaves_follows_the_addresses_not_the_fields():
    """One address can be in two fields: a TURN server on the other computer, or one
    behind this network's own address. The step that blocks it takes both ways away."""
    for (public, turn), want in (
            ((PEER, RELAY), ["left_relay", "left_none"]),       # the peer IS the public one
            ((PUBLIC, PEER), ["left_router", "left_none"]),     # the relay is on the peer
            ((PUBLIC, PUBLIC), ["left_both", "left_none"]),     # ...or behind our address
            ((PUBLIC, f"{PUBLIC}, {RELAY}"), ["left_both", "left_relay", "left_none"]),
            ((PUBLIC, ""), ["left_both", "left_relay"]),
            (("", RELAY), ["left_both", "left_router"])):
        got = [r.left for r in ladder.rungs(PEER, public, turn) if r.left]
        check(f"public {public!r}, TURN {turn!r}", got == [f"ladder.{w}" for w in want],
              f"({got})")
    for lang in ("en", "pl", "zh"):
        said = ladder.lines(ladder.rungs(PEER, PUBLIC, RELAY), lang)
        check(f"{lang}: every step reads as a whole sentence",
              len(said) == 6 and not any("{" in line or "ladder." in line for line in said),
              f"({said})")


def test_a_field_left_empty_is_a_rung_left_out_without_a_pause():
    without_public = ladder.rungs(PEER, "", RELAY, 60)
    check("no public address: the relay comes next, and leaves the router's way",
          [(r.at, r.says) for r in without_public]
          == [(0, "ladder.rung_open"), (60, "ladder.rung_peer"),
              (120, "ladder.rung_turn"), (180, "ladder.rung_reopen"),
              (240, "ladder.rung_end")])
    check("the other computer alone: open, blocked, open again, the end",
          [r.says for r in ladder.rungs(PEER)]
          == ["ladder.rung_open", "ladder.rung_peer", "ladder.rung_reopen",
              "ladder.rung_end"])
    same = ladder.rungs(PEER, PEER, f"{RELAY}, {PEER}")
    check("an address an earlier rung blocked adds no rung and no duplicate",
          [r.blocked for r in same] == [(), (PEER,), (PEER, RELAY), (), ()], f"({same})")


def test_the_saved_scenario_loads_and_blocks_exactly_the_addresses_it_names():
    steps = ladder.rungs(f"{PEER}, {PEER6}", PUBLIC, RELAY)
    data = ladder.scenario(steps)
    loaded = parse_scenario(data)
    check("the scenario loads with nothing to warn about",
          len(loaded.steps) == len(steps) and not loaded.warnings, f"({loaded.warnings})")
    check("each step changes the block's addresses and nothing else",
          all(set(step) == {"at", "settings"} and set(step["settings"]) == {"block_ip"}
              for step in data["steps"]))
    full = data["steps"][3]["settings"]["block_ip"]
    for address in (PEER, PEER6, "FD00:0::20", PUBLIC, RELAY):
        check(f"the full rung blocks {address}", blocked_by(full, address))
    for address in ("192.168.1.1", "192.168.1.200", "8.8.8.8", "fd00::21", "141.101.90.2"):
        check(f"...and not {address}", not blocked_by(full, address))
    check("the first and last rung block nothing",
          not blocked_by(data["steps"][0]["settings"]["block_ip"], PEER)
          and not blocked_by(data["steps"][-1]["settings"]["block_ip"], PEER))


def test_only_single_addresses_of_other_computers_are_taken():
    """The block field takes expressions, and in its list of alternatives ``*`` or
    ``!x`` is every address and a network takes in the router. None gets through."""
    refused = {
        "10.0.0.0/8": "errors.ladder_not_an_address",
        "192.168.1.1-192.168.1.9": "errors.ladder_not_an_address",
        "*": "errors.ladder_not_an_address",
        "!192.168.1.20": "errors.ladder_not_an_address",
        "re:^192": "errors.ladder_not_an_address",
        "192.168.1.*": "errors.ladder_not_an_address",
        "example.com": "errors.ladder_not_an_address",
        "127.0.0.1": "errors.ladder_not_one_computer",
        "::1": "errors.ladder_not_one_computer",
        "0.0.0.0": "errors.ladder_not_one_computer",
        "::": "errors.ladder_not_one_computer",
        "224.0.0.251": "errors.ladder_not_one_computer",
        "ff02::fb": "errors.ladder_not_one_computer",
        "255.255.255.255": "errors.ladder_not_one_computer",
    }
    for text, key in refused.items():
        try:
            ladder.addresses(text, ladder.PEER)
            got = None
        except ladder.LadderError as exc:
            got = exc.user_key
        check(f"refused: {text!r}", got == key, f"(got {got})")
    check("a zone is dropped, the form made canonical, duplicates once",
          ladder.addresses(" FE80::1%12 ; 192.168.1.20,192.168.1.20 ", ladder.PEER)
          == ["fe80::1", PEER])
    too_many = ", ".join(f"10.0.0.{n}" for n in range(1, ladder.MAX_ADDRESSES + 2))
    try:
        ladder.addresses(too_many, ladder.PEER)
        got = None
    except ladder.LadderError as exc:
        got = exc.user_key
    check("more than the limit is refused", got == "errors.ladder_too_many", f"({got})")
    try:
        ladder.rungs("", PUBLIC, RELAY)
        got = None
    except ladder.LadderError as exc:
        got = exc.user_key
    check("no other computer, no ladder", got == "errors.ladder_no_peer", f"({got})")


def test_the_seconds_per_step_stay_within_their_bounds():
    low, high = ladder.HOLD_BOUNDS
    for value in (low, high, "7,5", " 60 "):
        check(f"taken: {value!r}", ladder.hold_seconds(value) >= low)
    for value in (low - 0.1, high + 1, "abc", "nan", "inf", "", None):
        try:
            ladder.hold_seconds(value)
            got = None
        except ladder.LadderError as exc:
            got = exc.user_key
        check(f"refused: {value!r}", got == "errors.ladder_bad_hold", f"({got})")


def test_a_refusal_names_its_field_in_the_language_asked():
    try:
        ladder.rungs(PEER, "not an address")
    except ladder.LadderError as exc:
        english, polish = exc.text("en"), exc.text("pl")
    check("English names the field", english.startswith("This network's public address"),
          f"({english})")
    check("Polish names it in Polish", polish.startswith("Adres publiczny tej sieci"),
          f"({polish})")


def test_the_fields_fill_from_what_the_connections_page_saw():
    rows = [{"ice": "LAN", "remote_ip": PEER}, {"ice": "LAN", "remote_ip": PEER},
            {"ice": "LAN", "remote_ip": "FD00::20"}, {"ice": "NAT", "remote_ip": PUBLIC},
            {"ice": "TURN", "remote_ip": RELAY}, {"ice": "WAN", "remote_ip": "8.8.8.8"},
            {"ice": "STUN", "remote_ip": "8.8.4.4"}, {"ice": None, "remote_ip": "1.1.1.1"},
            {"ice": "LAN", "remote_ip": "garbage"}, {"remote_ip": "9.9.9.9"}]
    check("LAN, NAT and TURN rows fill the three fields, once each",
          ladder.suggestions(rows) == (f"{PEER}, {PEER6}", PUBLIC, RELAY),
          f"({ladder.suggestions(rows)})")
    check("the NAT tool's answer joins the public field without a duplicate",
          ladder.suggestions(rows, " 203.0.113.5")[1] == PUBLIC)
    many = [{"ice": "LAN", "remote_ip": f"10.0.{n // 250}.{n % 250 + 1}"} for n in range(500)]
    check("a field stops filling at the limit the field takes",
          len(ladder.suggestions(many)[0].split(", ")) == ladder.MAX_ADDRESSES)


def test_the_window_previews_refuses_warns_saves_and_uses_the_ladder():
    run_gui('''
        import json
        import fake_tk
        import beantester.gui.dialogs as d
        from beantester import paths
        from beantester.scenario import load_scenario_file
        from beantester.gui import ladder_dialog as L
        from beantester.gui.toolbox import base

        class SyncPoller(base.Poller):
            """Timers never fire on the fake: wait for the worker here instead."""
            def start(self):
                import time
                deadline = time.time() + 10
                while self._job.busy() and time.time() < deadline:
                    outcome = self._job.collect()
                    if outcome is not None:
                        self._on_outcome(outcome)
                        return
                    time.sleep(0.01)

        L.Poller = SyncPoller
        L._gateways = lambda: frozenset({"192.168.1.1"})
        target = os.path.join(paths.user_data_dir(), "ladder.json")
        L.filedialog.asksaveasfilename = lambda **kw: target

        win, body = d._shell(root, "ladder")
        closed = []
        (cancel, accept), default, focus = L._build(app, win, body, closed.append,
                                                    ("192.168.1.20", "", ""))
        entries = fake_tk.find(body, lambda w: "textvariable" in w.kw)
        preview = fake_tk.find(body, lambda w: str(w.kw.get("text", "")).startswith("0:00"))
        assert focus is accept and default is accept, "filled in: the keyboard starts on Save"
        assert len(preview) == 1, fake_tk.texts(body)
        preview = preview[0]
        assert preview.kw["text"].count("\\n") == 3, preview.kw["text"]
        assert "disabled" not in accept.states

        def type_into(entry, text):
            entry.kw["textvariable"].set(text)      # no key: what a mouse paste does

        type_into(entries[0], "10.0.0.0/8")
        assert preview.kw.get("style") == "Status.Bad.TLabel", preview.kw
        assert "10.0.0.0/8" in preview.kw["text"], preview.kw["text"]
        assert "disabled" in accept.states, "no ladder, nothing to save"
        accept.invoke()
        assert not closed and not os.path.exists(target)

        type_into(entries[0], "192.168.1.20, 192.168.1.1")
        warning = fake_tk.find(body, lambda w: w.kw.get("style") == "Status.Warn.TLabel")[0]
        assert warning.pack_info is not None and "192.168.1.1" in warning.kw["text"], warning.kw
        type_into(entries[0], "192.168.1.20")
        assert warning.pack_info is None, "the warning goes with the router's address"

        type_into(entries[3], "45")
        accept.invoke()
        assert closed == [target], closed
        steps = load_scenario_file(target).steps
        assert [s["at"] for s in steps] == [0, 45, 90, 135], steps
        assert json.load(open(target, encoding="utf-8"))["steps"][1]["settings"] == \\
            {"block_ip": "192.168.1.20"}

        d.modal = lambda parent, title, build: target       # "Save and use..." answered
        L.open_ladder(app)
        assert app._scenario is not None and len(app._scenario.steps) == 4
        assert "ladder.json" in app._scenario_name, app._scenario_name
        print("ladder-window-ok")
    ''', lang="en")


def test_a_session_that_began_behind_the_window_keeps_its_own_scenario():
    """A global shortcut or an AI assistant can start one while the ladder window or the
    file dialog is open: the page must not name a scenario the session does not play."""
    run_gui('''
        import beantester.gui.dialogs as d
        from beantester import ladder, paths
        from beantester.jsonfile import write_json
        from beantester.gui import app as app_module
        from beantester.gui import ladder_dialog as L

        target = os.path.join(paths.user_data_dir(), "ladder.json")
        write_json(target, ladder.scenario(ladder.rungs("192.168.1.20")))
        d.modal = lambda parent, title, build: target
        app_module.filedialog.askopenfilename = lambda **kw: target
        said = []
        d.show_error = lambda parent, title, text: said.append(text)
        for road in (lambda: L.open_ladder(app), app.load_scenario):
            for running, transition in ((True, None), (False, "starting")):
                app.running, app.session.transition = running, transition
                road()
                assert app._scenario is None and not app._scenario_name, app._scenario_name
                assert "ladder.json" in said[-1] and "Load scenario..." in said[-1], said
            app.running, app.session.transition = False, None
        assert len(said) == 4 and os.path.exists(target), said
        app.load_scenario()
        assert len(said) == 4 and len(app._scenario.steps) == 4, "stopped: it is taken"
        print("kept-ok")
    ''', lang="en")


def test_the_scenario_row_offers_the_ladder_and_locks_it_during_a_session():
    run_gui('''
        import fake_tk
        from beantester.i18n import T
        found = fake_tk.find(root, lambda w: w.kw.get("text") == T("buttons.path_ladder"))
        assert len(found) == 1, "one Path ladder button"
        locked = [w for widgets in app.form.run_locked.values() for w in widgets]
        assert found[0] in locked, "it acts at START, so a session locks it"
        print("row-ok")
    ''', lang="en")


def test_the_window_reads_the_routers_of_every_adapter_canonically():
    run_gui('''
        from types import SimpleNamespace
        from beantester import adapters
        from beantester.gui import ladder_dialog as L
        adapters.supported = lambda: True
        adapters.read = lambda: SimpleNamespace(adapters=(
            SimpleNamespace(gateways=("192.168.1.1", "FE80::1%12")),
            SimpleNamespace(gateways=()), SimpleNamespace(gateways=("garbage",))))
        assert L._gateways() == frozenset({"192.168.1.1", "fe80::1"}), L._gateways()
        adapters.supported = lambda: False
        assert L._gateways() == frozenset()
        print("routers-ok")
    ''', lang="en")
