"""The tools that run from their button to an end or Stop: Devices, Where is the problem?,
Lag under load and Compare servers (``gui/toolbox/run.py`` and the four panels on it).

What they compute has its own files (``test_nettools_devices.py`` and its neighbours). Here is
what the window makes of it: what is shown while the work runs, what Stop and a rebuild of the
window do, and that nothing goes out before the button. Every system is stood in: no test here
sends anything.
"""
import textwrap

from gui_harness import run_gui

COMMON = """
import threading, time
from beantester import capabilities
from beantester.i18n import T
from beantester.nettools import ping, reach
for cap in capabilities.CAPABILITIES.values():
    cap.module.supported = lambda: True
app._build_ui()

def open_tool(name):
    app.select_page("tools")
    page = app.pages["tools"]
    page.select(name)
    page._on_subpage()
    return page.panels[name]

def until(said, what="it never happened"):
    deadline = time.monotonic() + 30
    while not said():
        assert time.monotonic() < deadline, what
        time.sleep(0.005)

def settle(panel):
    until(lambda: not panel.pending(), "the worker never answered")
    panel.refresh()

def text(widget):
    return widget.cget("text")

def cells(table):
    return [table._render(item) for item in table.items]

def closed(widget):
    return "disabled" in widget.states
"""

DEVICES = COMMON + """
from beantester.gui import csv_export, dialogs
from beantester.nettools import devicebook, devices
NET = devices.Network("Ethernet", 7, "192.0.2.20", "00-03-93-00-00-20", "192.0.2.0/24", "192.0.2.1", True)
OTHER = NET._replace(adapter="Wi-Fi", own="198.51.100.20", network="198.51.100.0/24", internet=False)
ROUTER = devices.Device("192.0.2.1", "00-1A-2B-00-00-01", "", "Ayecom", 1, devices.ROUTER)
TV = devices.Device("192.0.2.14", "3C-5A-B4-00-00-14", "", "Google", 34)
ME = devices.Device("192.0.2.20", "00-03-93-00-00-20", "desk", "Apple", None, devices.THIS)
PHONE = devices.Device("192.0.2.31", "6E-11-22-33-44-55", "phone")
here, scanned, hold = [ROUTER, TV, ME], [], threading.Event()
hold.set()
listed = [NET, OTHER]

def fake_scan(network, progress, system=None):
    scanned.append(network)
    progress.planned, progress.made, progress.found = 253, 120, 2
    while not hold.wait(0.005) and not progress.stopped:
        pass
    return devices.Scan(network, 253, "", tuple(here), time.time(), 1.0, progress.stopped)

devices.networks, devices.scan = lambda: tuple(listed), fake_scan
panel = open_tool("devices")
"""


def test_devices_are_listed_after_scan_and_nothing_is_asked_before_it():
    run_gui(DEVICES + textwrap.dedent("""
        settle(panel)
        assert scanned == [], "looking at the tab is not a scan"
        assert panel.network.get() == "192.0.2.0/24 (Ethernet)", panel.network.get()
        assert closed(panel.with_answer[0]), "nothing to copy yet"
        panel.run_or_stop()
        settle(panel)
        assert scanned == [NET], scanned
        rows = cells(panel.list)
        assert [r[1] for r in rows] == ["192.0.2.1", "192.0.2.14", "192.0.2.20"], rows
        assert rows[0][2] == T("tools.devices.role.router"), rows[0]
        assert rows[2][0] == "desk" and rows[2][2] == T("tools.devices.role.this"), rows[2]
        assert T("tools.devices.found", n=2, network="192.0.2.0/24") in text(panel.summary)
        assert T("tools.devices.first") in text(panel.note), text(panel.note)
        assert not closed(panel.with_answer[0])
        # The next scan: a phone nobody saw before, and the TV is off.
        here[:] = [ROUTER, ME, PHONE]
        panel.run_or_stop()
        settle(panel)
        rows = {r[1]: r for r in cells(panel.list)}
        assert rows["192.0.2.31"][2] == T("tools.devices.new"), rows
        assert rows["192.0.2.31"][3] == T("tools.devices.random_mac"), rows
        assert T("tools.devices.away", time="")[:5] in rows["192.0.2.14"][2], rows
        assert T("tools.devices.new_ones", n=1) in text(panel.summary), text(panel.summary)
        assert T("tools.devices.first") not in text(panel.note)
        tags = {e.device.address: panel.list._tag_of(e) for e in panel.list.items}
        assert tags == {"192.0.2.1": "", "192.0.2.20": "", "192.0.2.31": "new", "192.0.2.14": "away"}, tags
    """))


def test_a_scan_says_how_far_it_is_and_stop_and_a_rebuild_keep_it():
    run_gui(DEVICES + textwrap.dedent("""
        settle(panel)
        hold.clear()
        panel.run_or_stop()
        until(lambda: scanned)
        panel.refresh()
        assert text(panel.status.label) == T("tools.devices.progress", made=120, planned=253, n=2)
        assert text(panel.run_btn) == T("tools.common.stop") and not closed(panel.run_btn)
        assert panel.box.cget("state") == "disabled" and closed(panel.with_answer[0])
        app._build_ui()
        rebuilt = open_tool("devices")
        assert rebuilt is not panel and text(rebuilt.run_btn) == T("tools.common.stop")
        rebuilt.run_or_stop()
        rebuilt.refresh()
        assert closed(rebuilt.run_btn), "one press of Stop is enough"
        assert text(rebuilt.status.label) == T("tools.common.stopping")
        settle(rebuilt)
        assert text(rebuilt.status.label)[:4] == T("tools.common.status_stopped", time="")[:4]
        assert len(rebuilt.list.items) == 3 and text(rebuilt.run_btn) == T("tools.portscan.scan")
        assert rebuilt.box.cget("state") == "readonly"
        assert len(scanned) == 1, scanned
    """))


def test_the_network_chosen_is_scanned_and_one_that_is_gone_is_not_kept():
    run_gui(DEVICES + textwrap.dedent("""
        settle(panel)
        panel.box.current = lambda: 1
        panel._chose()
        panel.run_or_stop()
        settle(panel)
        assert scanned == [OTHER], scanned
        listed[:] = [NET]
        panel._read_networks()          # the list was opened
        settle(panel)
        assert panel.network.get() == "192.0.2.0/24 (Ethernet)", panel.network.get()
        listed[:] = []
        panel._read_networks()
        settle(panel)
        assert text(panel.status.label) == T("tools.devices.no_network") and closed(panel.run_btn)
    """))


def test_a_name_given_to_a_device_stays_and_forget_asks_first():
    run_gui(DEVICES + textwrap.dedent("""
        settle(panel)
        panel.run_or_stop()
        settle(panel)
        tv = next(e for e in panel.list.items if e.device == TV)
        panel._entry = lambda: tv
        asked = []
        dialogs.ask_string = lambda parent, title, prompt, value="": (asked.append(value), "TV" + chr(10) + "salon ")[1]
        panel.rename()
        assert next(r for r in cells(panel.list) if r[1] == TV.address)[0] == "TV salon", cells(panel.list)
        settle(panel)
        path = devicebook.beside(app.ui.path)
        assert devicebook.load(path)[0]["names"] == {TV.mac: "TV salon"}
        dialogs.ask_string = lambda *a: None                    # Cancel changes nothing
        panel.rename()
        assert not panel.job.busy()
        panel.run_or_stop()
        settle(panel)
        assert next(r for r in cells(panel.list) if r[1] == TV.address)[0] == "TV salon"
        dialogs.ask_yes_no = lambda *a, careful=False: (asked.append(careful), False)[1]
        panel.forget()
        assert devicebook.load(path)[0]["names"] and asked[-1] is True, "a careful question, and No keeps all"
        dialogs.ask_yes_no = lambda *a, careful=False: True
        panel.forget()
        settle(panel)
        assert not devicebook.load(path)[0]["names"] and not devicebook.load(path)[0]["networks"]
        assert next(r for r in cells(panel.list) if r[1] == TV.address)[0] == "", "the row stays, its name goes"
        assert text(panel.status.label) == T("tools.devices.forgotten")
    """))


def test_what_the_row_menu_offers_and_where_it_leads():
    run_gui(DEVICES + textwrap.dedent("""
        from beantester.gui.toolbox import devices as mod
        settle(panel)
        panel.run_or_stop()
        settle(panel)
        shown = []
        mod.popup = lambda menu, allowed, x, y, area: shown.append(allowed)
        tv = next(e for e in panel.list.items if e.device == TV)
        panel._entry = lambda: tv
        panel._show_menu(0, 0)
        assert all(shown[-1][at] for at in (mod.NAME_IT, mod.PING_IT, mod.SCAN_IT)), shown
        panel._entry = lambda: None
        panel._show_menu(0, 0)
        assert not any(shown[-1][at] for at in (mod.NAME_IT, mod.PING_IT, mod.SCAN_IT)), shown
        panel._entry = lambda: tv
        opened = []
        mod.ping_from = lambda window, address: opened.append(address)
        panel._open(mod.ping_from)
        assert opened == [TV.address]
        panel._open(mod.scan_from)
        page = app.pages["tools"]
        assert page.current() == "portscan" and page.panels["portscan"].address.get() == TV.address
        assert not page.panels["portscan"].job.busy(), "the ports are the person's to choose"
    """))


def test_the_device_list_is_sorted_copied_and_saved_as_it_is_on_screen():
    run_gui(DEVICES + textwrap.dedent("""
        import csv, os, tempfile
        settle(panel)
        here.append(PHONE._replace(host="=cmd()"))      # a name out of somebody's phone
        panel.run_or_stop()
        settle(panel)
        panel.list.sort = {"col": "rtt", "reverse": True}
        panel._sorted("devices_", panel.list.sort)
        order = [e.device.address for e in panel.list.items]
        assert order[:2] == [TV.address, ROUTER.address], order
        path = os.path.join(tempfile.mkdtemp(), "out.csv")
        csv_export.ask_path = lambda *a: path
        panel.export().join(30)
        with open(path, encoding="utf-8", newline="") as handle:
            rows = list(csv.reader(handle))
        assert rows[0] == csv_export.DEVICES_CSV_HEADER, rows[0]
        assert [r[1] for r in rows[1:]] == order, rows
        phone = next(r for r in rows if r[1] == PHONE.address)
        assert phone[0] == "'=cmd()" and phone[3] == "yes", phone
        panel.copy_report()
        copied = root.clipboard_get()
        assert "192.0.2.14" in copied and "192.0.2.0/24" in copied, copied
        here[:] = [ROUTER, ME]
        panel.run_or_stop()
        settle(panel)
        panel.copy_report()
        copied = root.clipboard_get()
        assert len(copied.splitlines()) == 1 + len(panel.list.items) == 5, copied
        assert "192.0.2.14" in copied and "not found now" in copied, copied
        # A row that cannot be made is said, and the next export is not kept out.
        lines = []
        app.log = lines.append
        whole, csv_export._device_cells = csv_export._device_cells, lambda *a: 1 / 0
        panel.export().join(30)
        csv_export._device_cells = whole
        assert any(T("log.csv_error") in line for line in lines), lines
        panel.export().join(30)
        assert any(path in line for line in lines), lines
    """), allow_faults=("division by zero",))


def test_a_scan_that_fails_says_why_and_keeps_the_rows():
    run_gui(DEVICES + textwrap.dedent("""
        settle(panel)
        panel.run_or_stop()
        settle(panel)
        def broken(network, progress, system=None):
            raise OSError("no neighbour table")
        devices.scan = broken
        panel.run_or_stop()
        settle(panel)
        assert "no neighbour table" in text(panel.status.label), text(panel.status.label)
        assert len(panel.list.items) == 3 and not closed(panel.run_btn)
        app._build_ui()
        rebuilt = open_tool("devices")
        assert "no neighbour table" in text(rebuilt.status.label), "a rebuild does not hide it"
    """), allow_faults=("no neighbour table",))


TROUBLE = COMMON + """
from beantester.nettools import trouble
from beantester.gui.toolbox import trouble as trouble_panel
runs, script = [], []

def look(word, rounds, outages=(), route=trouble.Route("Ethernet", 7, "192.0.2.20", "192.0.2.1")):
    down = trouble.SILENT if word == trouble.LINE_DOWN else trouble.OK
    steps = (trouble.Step("computer", trouble.SILENT if route.trouble else trouble.OK, route.own),
             trouble.Step("router", trouble.OK, "192.0.2.1", 1, ping.Stats()),
             trouble.Step("internet", down, "1.1.1.1", None if down == trouble.SILENT else 9, ping.Stats()))
    return trouble.Look(route, steps, word, tuple(outages), trouble.Forgotten(), rounds, 1000.0, 2000.0, False)

class FakeCheck:
    def __init__(self, site=None, progress=None, system=None):
        self.site, self.progress = site, progress
        runs.append(self)
    def run(self, rounds=0):
        while not self.progress.stopped:
            if script:
                self.progress.look = script.pop(0)
            time.sleep(0.002)
        return self.progress.look

trouble.Check = FakeCheck
panel = open_tool("trouble")
"""


def test_the_problem_finder_shows_each_round_and_goes_on_until_stop():
    run_gui(TROUBLE + textwrap.dedent("""
        assert runs == [], "nothing is asked before Check"
        script.append(look(trouble.FINE, 1))
        panel.run_or_stop()
        until(lambda: runs and runs[0].progress.look)
        panel.refresh()
        assert text(panel.summary) == T("tools.trouble.verdict.fine"), text(panel.summary)
        assert panel.summary.cget("style") == "Good.TLabel"
        assert [row[0] for row in cells(panel.steps)] == [
            T(f"tools.trouble.step.{name}") for name in ("computer", "router", "internet")]
        outage = trouble.Outage(1500.0, None, trouble.LINE_DOWN)
        script.append(look(trouble.LINE_DOWN, 2, [outage]))
        until(lambda: runs[0].progress.look.rounds == 2)
        app.select_page("control")                  # it goes on behind another page
        panel = open_tool("trouble")
        assert text(panel.summary) == T("tools.trouble.verdict.line"), text(panel.summary)
        assert panel.summary.cget("style") == "Status.Bad.TLabel"
        assert T("tools.trouble.hint.login") in text(panel.note), text(panel.note)
        row = cells(panel.outages)[0]
        assert row[1] == T("tools.trouble.going_on") and row[3] == T("tools.trouble.short.line"), row
        # Another order is drawn at once, not with the next round.
        script.append(look(trouble.LINE_DOWN, 3, [trouble.Outage(1100.0, 1400.0, trouble.ROUTER_DOWN), outage]))
        until(lambda: runs[0].progress.look.rounds == 3)
        panel.refresh()
        starts = lambda: [item[0].started for item in panel.outages.items]
        assert starts() == [1500.0, 1100.0], starts()
        panel.outages.sort = {"col": "started", "reverse": False}
        panel._sorted("trouble_outages_", panel.outages.sort)
        assert starts() == [1100.0, 1500.0], starts()
        panel.run_or_stop()
        settle(panel)
        assert not panel.job.busy() and text(panel.run_btn) == T("tools.trouble.check")
        assert len(panel.outages.items) == 2, "the list stays after Stop"
        assert text(panel.status.label)[:4] == T("tools.common.status_stopped", time="")[:4]
    """))


def test_the_problem_finder_takes_a_server_and_refuses_what_is_not_one():
    run_gui(TROUBLE + textwrap.dedent("""
        for typed, key in (("host:99999", "tools.reach.bad_port"), ("a b", "tools.ping.refused.bad_name")):
            panel.site.set(typed)
            panel.typed()
            panel.run_or_stop()
            assert runs == [] and not panel.job.busy(), typed
            assert text(panel.status.label) == T(key, typed=typed), text(panel.status.label)
        panel.site.set(" play.example.com:443 ")
        panel.typed()
        panel._enter()
        until(lambda: runs)
        assert (runs[0].site.target.name, runs[0].site.port) == ("play.example.com", 443), runs[0].site
        assert closed(panel.inputs[0]), "the box stays as it was asked"
        panel._enter()
        assert len(runs) == 1 and not runs[0].progress.stopped, "Enter never stops a run"
        app._build_ui()
        rebuilt = open_tool("trouble")
        assert rebuilt.site.get() == " play.example.com:443 "
        rebuilt.run_or_stop()
        settle(rebuilt)
    """))


def test_a_check_stopped_before_its_first_answer_keeps_what_was_there():
    run_gui(TROUBLE + textwrap.dedent("""
        panel.run_or_stop()
        until(lambda: runs)
        panel.run_or_stop()
        settle(panel)
        assert text(panel.summary) == "" and closed(panel.with_answer[0]), text(panel.summary)
        assert text(panel.status.label)[:4] == T("tools.common.status_stopped", time="")[:4]
        script.append(look(trouble.FINE, 1))
        panel.run_or_stop()
        until(lambda: runs[-1].progress.look)
        panel.run_or_stop()
        settle(panel)
        panel.run_or_stop()                         # and once more, stopped at once
        until(lambda: len(runs) == 3)
        panel.run_or_stop()
        settle(panel)
        assert len(panel.steps.items) == 3 and not closed(panel.with_answer[0])
        app._build_ui()
        assert len(open_tool("trouble").steps.items) == 3, "a rebuild shows it too"
    """))


def test_a_run_stopped_with_no_answer_of_its_own_says_it_was_stopped():
    """The answer on screen is then the one from before, which was not stopped: the status
    line said "Done" about a run that found nothing."""
    run_gui(TROUBLE + textwrap.dedent("""
        script.append(look(trouble.FINE, 1))
        panel.job.value["run"] = script[-1]
        panel.run_or_stop()
        until(lambda: runs)
        panel.run_or_stop()
        settle(panel)
        stopped = T("tools.common.status_stopped", time="")[:4]
        assert text(panel.status.label)[:4] == stopped, text(panel.status.label)
        panel.start("other", lambda: None)          # work that is not a run has no Stop...
        assert panel.running() is None and closed(panel.run_btn)
        settle(panel)
        app._build_ui()                             # ...and does not change what the run said
        assert text(open_tool("trouble").status.label)[:4] == stopped
    """))


def test_every_word_and_state_of_the_problem_finder_has_its_sentence():
    run_gui(TROUBLE + textwrap.dedent("""
        said = lambda key: T(key) != key
        for word in trouble.VERDICTS:
            assert said(f"tools.trouble.verdict.{word}"), word
            assert trouble.works(word) or said(f"tools.trouble.short.{word}"), word
            panel.show(look(word, 3))
            assert text(panel.summary), word
        for state in trouble_panel.STATES:
            assert said(f"tools.trouble.state.{state}"), state
        for name in trouble.STEPS:
            assert said(f"tools.trouble.step.{name}"), name
        off = look(trouble.NO_ADAPTER, 1, route=trouble.Route(trouble=trouble.NO_ADAPTER))
        panel.show(off)
        assert cells(panel.steps)[0][1] == T("tools.trouble.state.off"), cells(panel.steps)
    """))


def test_closing_the_window_stops_the_check_and_a_session_is_mentioned():
    run_gui(TROUBLE + textwrap.dedent("""
        from beantester.gui import toolbox
        script.append(look(trouble.FINE, 1))
        panel.run_or_stop()
        until(lambda: runs and runs[0].progress.look)
        panel.refresh()
        assert T("tools.common.session_on") not in text(panel.note)
        app.running = True
        panel.refresh()
        assert T("tools.common.session_on") in text(panel.note), text(panel.note)
        app.running = False
        panel.refresh()
        assert T("tools.common.session_on") not in text(panel.note)
        toolbox.stop_sending(app)
        assert runs[0].progress.stopped, "a worker outlives the window: it must not go on asking"
        settle(panel)
    """))


COMPARE = COMMON + """
from beantester.nettools import compare
asked, held = [], threading.Event()
held.set()

def row(typed, *times, how="ping", problem=()):
    stats = ping.Stats()
    for ms in times:
        reach.add(stats, reach.Answer(ms))
    place = reach.parse(typed)
    place = place._replace(target=place.target._replace(address="" if problem else "192.0.2.1"))
    return compare.Row(place, stats, how if stats.replies else "", 0, problem)

ROWS = [row("far.test", 80, 82, 80), row("near.test", 9, 10, 9), row("dead.test", None, None),
        row("typo.test", problem=("tools.ping.refused.not_found", {"name": "typo.test"}))]

def fake_compare(places, rounds, progress):
    asked.append(([p.typed for p in places], rounds))
    progress.planned, progress.made, progress.rows = rounds, 1, compare.best_first(ROWS[:1])
    while not held.wait(0.005) and not progress.stopped:
        pass
    return compare.Comparison(compare.best_first(ROWS), rounds, 1000.0, 1.0, progress.stopped)

compare.compare = fake_compare
panel = open_tool("compare")

def type_in(panel, typed):
    panel.places.set(typed)             # as a paste with the mouse does: no key is pressed
"""


def test_servers_are_compared_best_first_and_another_order_is_a_click():
    run_gui(COMPARE + textwrap.dedent("""
        assert closed(panel.run_btn), "nothing typed, nothing to compare"
        type_in(panel, "far.test, near.test dead.test typo.test")
        assert not closed(panel.run_btn)
        held.clear()
        panel.run_or_stop()
        until(lambda: asked)
        panel.refresh()
        assert [r[0] for r in cells(panel.list)] == ["far.test"], "the rows so far"
        assert text(panel.status.label) == T("tools.compare.progress", made=1, planned=20)
        assert panel.choices[0].cget("state") == "disabled"
        held.set()
        settle(panel)
        assert asked == [(["far.test", "near.test", "dead.test", "typo.test"], 20)], asked
        assert [r[0] for r in cells(panel.list)] == ["near.test", "far.test", "dead.test", "typo.test"]
        assert text(panel.summary) == T("tools.compare.best", place="near.test", second="far.test",
                                        ms=ROWS[0].score - ROWS[1].score), text(panel.summary)
        assert T("tools.ping.refused.not_found", name="typo.test") == text(panel.note), text(panel.note)
        rows = cells(panel.list)
        assert rows[2][5] == T("tools.compare.silent") and rows[3][5] == T("tools.compare.no_address"), rows
        assert panel.choices[0].cget("state") == "readonly"
        panel.list.sort = {"col": "average", "reverse": True}
        panel._sorted("compare_", panel.list.sort)
        assert [r[0] for r in cells(panel.list)] == ["far.test", "near.test", "dead.test", "typo.test"]
        panel.copy_report()
        copied = root.clipboard_get()
        assert "near.test" in copied and "typo.test" in copied, copied
    """))


def test_what_cannot_be_compared_is_refused_in_words():
    run_gui(COMPARE + textwrap.dedent("""
        for typed, said in ((" , ; ", T("tools.compare.refused_none")),
                            (" ".join(f"h{n}.test" for n in range(21)),
                             T("tools.compare.refused_many", n=21, most=20)),
                            ("ok.test bad:port", T("tools.reach.bad_port", typed="bad:port"))):
            type_in(panel, typed)
            panel.run_or_stop()
            assert asked == [] and text(panel.status.label) == said, (typed, text(panel.status.label))
    """))


LOADLAG = COMMON + """
from beantester.nettools import loadlag
from beantester.gui.toolbox import loadlag as loadlag_panel
progresses, result = [], []

def stats(*times):
    made = ping.Stats()
    for ms in times:
        reach.add(made, reach.Answer(ms))
    return made

def answer(quiet, loaded, address="1.1.1.1", quiet_speed=0, stopped=False):
    return loadlag.Result(address, quiet, loaded, loadlag.Speed(quiet_speed), loadlag.Speed(9e7), False, 1000.0, stopped)

def fake_measure(progress):
    progresses.append(progress)
    while not result and not progress.stopped:
        time.sleep(0.002)
    return result.pop() if result else answer(stats(), stats(), stopped=True)

loadlag.measure = fake_measure
panel = open_tool("loadlag")
"""


def test_lag_under_load_leads_through_its_steps_and_the_button_works_in_one():
    run_gui(LOADLAG + textwrap.dedent("""
        assert closed(panel.busy_btn)
        panel.run_or_stop()
        until(lambda: progresses)
        progress = progresses[0]
        progress.share = 0.4
        panel.refresh()
        assert text(panel.status.label) == T("tools.loadlag.quiet", percent=40), text(panel.status.label)
        assert closed(panel.busy_btn), "only while it waits for a download"
        progress.phase, progress.speed = loadlag.WAITING, loadlag.Speed(1.5e6)
        panel.refresh()
        assert text(panel.status.label) == T("tools.loadlag.waiting", speed="1.5")
        assert not closed(panel.busy_btn)
        panel.say_busy()
        assert progress.said_busy
        progress.phase, progress.share, progress.idle = loadlag.LOADED, 0.5, True
        panel.refresh()
        assert text(panel.status.label) == T("tools.loadlag.idle", percent=50, speed="1.5")
        assert closed(panel.busy_btn)
        progress.idle = False
        panel.refresh()
        assert text(panel.status.label) == T("tools.loadlag.loaded", percent=50, speed="1.5")
        result.append(answer(stats(10, 10, 12), stats(150, 160, 170)))
        settle(panel)
        assert text(panel.summary) == T("tools.loadlag.verdict.bad", ms=150, lost="0%"), text(panel.summary)
        assert text(panel.note) == T("tools.loadlag.advice"), text(panel.note)
        rows = cells(panel.parts)
        assert rows[0][1:3] == (10, 12) and rows[1][4] == "90.0", rows
    """))


def test_every_end_of_the_lag_measurement_has_its_words():
    run_gui(LOADLAG + textwrap.dedent("""
        ends = {"no_answer": answer(stats(), stats(), address=""),
                "no_load": answer(stats(10, 11), stats()),
                "good": answer(stats(10, 11), stats(12, 14)),
                "noticed": answer(stats(10, 11), stats(60, 61)),
                "bad": answer(stats(10, 11), stats(210, None)),
                "cut": answer(stats(10, 11), stats(None, None))}
        assert set(ends) == set(loadlag.VERDICTS)
        for word, given in ends.items():
            assert loadlag.verdict(given) == word, word
            panel.show(given)
            said = T(f"tools.loadlag.verdict.{word}", ms=given.extra_ms,
                     lost=f"{given.loaded.lost_pct():.0f}%")
            assert text(panel.summary) == said and "{" not in said and "None" not in said, (word, said)
            assert len(cells(panel.parts)) == 2, word
        panel.show(answer(stats(10, 11), stats(60, 61), quiet_speed=8e6))
        assert T("tools.loadlag.busy_before", speed="8.0") in text(panel.note), text(panel.note)
        panel.show(answer(stats(10, 11), stats(), quiet_speed=8e6))     # it is why no load was seen
        assert T("tools.loadlag.busy_before", speed="8.0") in text(panel.note), text(panel.note)
        panel.run_or_stop()
        until(lambda: progresses)
        panel.run_or_stop()                         # Stop in the quiet part
        settle(panel)
        assert progresses[0].stopped and text(panel.run_btn) == T("tools.loadlag.start")
    """))
