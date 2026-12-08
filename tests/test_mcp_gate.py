"""What decides whether ``--mcp`` answers, and how a person turns it on.

* ``mcp/gate.py`` - the two switches, read from the window's own state file,
  failing closed on every doubt, and never moving that file;
* ``mcp/connect.py`` - the text a person pastes into an assistant app;
* ``cli.py`` - ``--mcp`` alone starts the server, with anything else it is a
  usage error;
* the Settings card writes exactly what the gate reads (through the real window,
  on the fake tkinter).
"""
import io
import json
import os
import shlex

import pytest

from beantester import cli, crashlog, exitcodes, linuxenv, mcp
from beantester.gui import prefs
from beantester.mcp import connect, gate
from fakes import check
from gui_harness import run_gui


def _write(path, data):
    with open(path, "w", encoding="utf-8") as f:
        f.write(data if isinstance(data, str) else json.dumps(data))
    return str(path)


# -- the gate ---------------------------------------------------------------- #

@pytest.mark.parametrize("data, read, act", [
    ({"pref.mcp_read": True, "pref.mcp_act": True}, True, True),
    ({"pref.mcp_read": True}, True, False),
    ({"pref.mcp_read": True, "pref.mcp_act": False}, True, False),
    ({"pref.mcp_act": True}, False, False),                  # act needs read
    ({"pref.mcp_read": "true", "pref.mcp_act": True}, False, False),
    ({"pref.mcp_read": 1}, False, False),
    ({}, False, False),
    ([True], False, False),
])
def test_only_a_literal_true_turns_a_switch_on(tmp_path, data, read, act):
    levels = gate.read_levels(_write(tmp_path / "ui.json", data))
    check(f"{data!r}: read", levels.read is read, f"({levels})")
    check(f"{data!r}: act", levels.act is act, f"({levels})")


def test_a_missing_file_is_off_without_a_problem(tmp_path):
    levels = gate.read_levels(str(tmp_path / "absent.json"))
    check("off", levels == gate.Levels(False, False, "", ""), f"({levels})")


def test_a_broken_file_is_off_and_stays_where_it_is(tmp_path):
    """``read_json`` would move it aside: this process must never touch the window's files."""
    path = _write(tmp_path / "ui.json", '{"pref.mcp_read": true')
    levels = gate.read_levels(path)
    check("off", not levels.read and not levels.act, f"({levels})")
    check("the problem is said", "could not be read" in levels.problem, f"({levels})")
    check("the file was not moved aside", os.listdir(tmp_path) == ["ui.json"],
          f"({os.listdir(tmp_path)})")


def test_the_window_language_comes_along(tmp_path):
    levels = gate.read_levels(_write(tmp_path / "ui.json", {"language": "pl"}))
    check("language", levels.language == "pl", f"({levels})")
    levels = gate.read_levels(_write(tmp_path / "ui.json", {"language": 5}))
    check("a language that is not text is ignored", levels.language == "", f"({levels})")


def test_the_switch_keys_are_the_preference_registrys_own():
    for key in (gate.READ, gate.ACT):
        pref = prefs.PREFS_BY_KEY[key]
        check(f"{key}: a switch, off by default", pref.kind == prefs.BOOL
              and pref.default is False, f"({pref})")
        check(f"{key}: on every platform", pref.platforms == ())
    groups = dict(prefs.PREF_GROUPS)
    check("both in the assistants card, read first",
          groups["prefs.group_assistants"] == (gate.READ, gate.ACT))


@pytest.mark.parametrize("stored", ["false", "true", 1, [True], None])
def test_the_window_reads_a_switch_by_the_gates_rule(tmp_path, stored):
    """Only a literal true is on, in the window as in the server: ``bool("false")``
    is True, and the window showed a switch on that the server saw as off."""
    path = _write(tmp_path / "ui.json", {"pref.mcp_read": stored})
    shown = prefs.coerce(prefs.PREFS_BY_KEY[gate.READ], stored)
    check(f"{stored!r}: the window and the server agree",
          shown is gate.read_levels(path).read, f"(window {shown!r})")


@pytest.mark.parametrize("language, words", [
    ("en", "Allow AI assistants to read and plan"),
    ("pl", "Pozwól asystentom AI czytać i planować"),
])
def test_the_refusal_names_the_switch_in_the_window_language(language, words):
    text = gate.refusal(gate.Levels(False, False, "", language), gate.READ)
    check(f"{language}: the label", words in text, f"({text!r})")
    act = gate.refusal(gate.Levels(True, False, "", language), gate.ACT)
    check(f"{language}: the second switch has its own sentence", act != text
          and gate.label_key(gate.ACT) != gate.label_key(gate.READ), f"({act!r})")


# -- what the person pastes -------------------------------------------------- #

def test_the_command_is_absolute_from_sources_and_frozen(tmp_path):
    exe = str(tmp_path / "python")
    argv = connect.server_argv(frozen=False, executable=exe, root=str(tmp_path))
    check("interpreter, launcher, flag", argv == [
        exe, str(tmp_path / "bean_network_tester.py"), mcp.FLAG], f"({argv})")
    frozen = connect.server_argv(frozen=True, executable=exe)
    check("the program and the flag", frozen == [exe, mcp.FLAG], f"({frozen})")
    check("relative becomes absolute", os.path.isabs(
        connect.server_argv(frozen=True, executable="BeanNetworkTester.exe")[0]))


ARGV = ["/opt/Bean Network Tester/BeanNetworkTester", "--mcp"]


@pytest.mark.parametrize("client", [connect.CLAUDE_DESKTOP, connect.VS_CODE, connect.GEMINI_CLI,
                                    connect.GROK_BUILD, connect.KIMI_CODE, connect.QWEN_CODE])
def test_the_json_snippets_start_exactly_the_command(client):
    entry = json.loads(connect.snippet(client, ARGV, "linux"))["mcpServers"][connect.NAME]
    check("command", entry["command"] == ARGV[0], f"({entry})")
    check("arguments", entry["args"] == ARGV[1:], f"({entry})")
    vs_code = client == connect.VS_CODE
    check("VS Code says stdio", (entry.get("type") == "stdio") == vs_code)
    check("VS Code offers every tool", (entry.get("tools") == ["*"]) == vs_code)


@pytest.mark.parametrize("argv", [
    ARGV,
    ["C:\\Program Files\\Bean\\BeanNetworkTester.exe", "--mcp"],
    ['/opt/a "quoted" $HOME `x`\\tail', "zażółć 漢字", "del" + chr(0x7F) + "x", "--mcp"],
])
def test_the_codex_snippet_is_toml_that_starts_exactly_the_command(argv):
    import tomllib
    text = connect.snippet(connect.CODEX, argv, "win32")
    entry = tomllib.loads(text)["mcp_servers"][connect.NAME]
    check("command", entry["command"] == argv[0], f"({text!r})")
    check("arguments", entry["args"] == argv[1:], f"({text!r})")
    check("ASCII only, nothing for an editor's encoding to break", text.isascii(), f"({text!r})")


def test_the_claude_code_command_splits_back_into_the_same_words():
    line = connect.snippet(connect.CLAUDE_CODE, ARGV, "linux")
    words = shlex.split(line)
    check("claude mcp add, user scope, stdio", words[:8] == [
        "claude", "mcp", "add", "--transport", "stdio", "--scope", "user", connect.NAME])
    check("the command after --", words[8:] == ["--"] + ARGV, f"({words})")


def test_the_claude_code_command_quotes_its_double_dash_on_windows():
    """PowerShell eats a bare -- on its way into npm's claude.ps1, and claude then
    refuses --mcp as its own option (measured 2026-12-08; the probe that runs the text
    through PowerShell 7, 5.1, cmd, npm's shims and claude.exe is in internal_tools/
    sondy/2026-12-08-mcp-k6/). Quoted, every one of them passes it on."""
    exe = "C:\\Program Files\\Bean\\BeanNetworkTester.exe"
    line = connect.snippet(connect.CLAUDE_CODE, [exe, "--mcp"], "win32")
    check("a quoted -- between the name and the command",
          f'{connect.NAME} "--" "{exe}" --mcp' in line, f"({line!r})")
    check("no bare -- left for PowerShell to take", " -- " not in line, f"({line!r})")


@pytest.mark.parametrize("word, written", [
    ("C:\\Tools\\BeanNetworkTester.exe", "C:\\Tools\\BeanNetworkTester.exe"),
    ("C:\\Program Files\\Bean\\BeanNetworkTester.exe",
     '"C:\\Program Files\\Bean\\BeanNetworkTester.exe"'),
    ("C:\\Tools\\Jo$e\\b.exe", "'C:\\Tools\\Jo$e\\b.exe'"),
    ("C:\\Apps\\O'Neil $x\\b.exe", "'C:\\Apps\\O''Neil $x\\b.exe'"),
    ("--mcp", "--mcp"),
])
def test_windows_words_survive_powershell(word, written):
    check(f"{word!r}", connect.command_line([word], "win32") == written,
          f"(got {connect.command_line([word], 'win32')!r})")


def test_every_app_has_a_snippet_and_a_line_on_where_it_goes():
    from beantester import i18n
    for client in connect.CLIENTS:
        check(f"{client.id}: a snippet with the flag",
              mcp.FLAG in connect.snippet(client.id, ARGV, "linux"))
        check(f"{client.id}: where it goes, in English",
              i18n.translate(client.where, "en") != client.where)
    with pytest.raises(ValueError):
        connect.snippet("no-such-app", ARGV)


# -- the command line -------------------------------------------------------- #

def test_mcp_alone_starts_the_server_and_nothing_else(monkeypatch):
    done = []
    monkeypatch.setattr(crashlog, "install", lambda: None)
    monkeypatch.setattr(linuxenv, "restore_library_path", lambda: None)
    monkeypatch.setattr(mcp, "main", lambda: done.append("mcp") or 0)
    monkeypatch.setattr(cli, "run_cli", lambda argv: done.append("cli") or 0)
    monkeypatch.setattr(cli, "_run_gui", lambda argv, relaunched: done.append("gui") or 0)
    check("exit code of the server", cli.main([mcp.FLAG]) == 0)
    check("the server ran, not the window or the CLI", done == ["mcp"], f"({done})")


def test_mcp_with_anything_else_is_a_usage_error():
    out, err = io.StringIO(), io.StringIO()
    code = cli.run_cli([mcp.FLAG, "--loss", "30"], out=out, err=err)
    check("USAGE", code == exitcodes.USAGE, f"({code}, {err.getvalue()!r})")
    check("the reason names the flag", mcp.FLAG in err.getvalue(), f"({err.getvalue()!r})")
    check("nothing on stdout", not out.getvalue().strip(), f"({out.getvalue()!r})")


# -- the Settings card, through the real window ------------------------------ #

def test_the_settings_card_writes_what_the_gate_reads():
    run_gui("""
        from beantester.mcp import gate
        panel = app.open_window("settings")
        rows = panel.assistant_rows
        assert rows is not None, "no AI assistants card"
        path = app.ui.path
        assert gate.read_levels(path)[:2] == (False, False), "on before anyone asked"
        assert "disabled" in rows.boxes[gate.ACT].state(), "run tests offered while read is off"

        rows.read.set(True)
        rows._toggle_read()
        assert gate.read_levels(path)[:2] == (True, False), gate.read_levels(path)
        assert "disabled" not in rows.boxes[gate.ACT].state(), "still greyed out"

        rows.act.set(True)
        rows._toggle_act()
        assert gate.read_levels(path)[:2] == (True, True), gate.read_levels(path)

        # Turning read off takes the second switch with it, so turning read on
        # again later does not bring back the power to run tests.
        rows.read.set(False)
        rows._toggle_read()
        assert app.pref(gate.ACT) is False and rows.act.get() is False
        rows.read.set(True)
        rows._toggle_read()
        assert gate.read_levels(path)[:2] == (True, False), gate.read_levels(path)
    """)


def test_a_change_that_is_not_saved_shows_what_the_server_still_reads():
    run_gui("""
        from beantester.mcp import gate
        rows = app.open_window("settings").assistant_rows
        path = app.ui.path
        rows.read.set(True)
        rows._toggle_read()
        rows.act.set(True)
        rows._toggle_act()
        assert gate.read_levels(path)[:2] == (True, True), gate.read_levels(path)
        assert rows.unsaved.cget("text") == "", "a saved change is reported as not saved"

        # The disk refuses the write: turning "read" off must not show off.
        from beantester.gui import ui_state
        ui_state.write_json = lambda *args, **kwargs: "disk full"
        rows.read.set(False)
        rows._toggle_read()
        assert gate.read_levels(path)[:2] == (True, True), "the file changed after all"
        assert rows.read.get() is True and rows.act.get() is True, "the window shows off"
        assert app.pref(gate.READ) is True and app.pref(gate.ACT) is True, "memory says off"
        assert "disk full" in rows.unsaved.cget("text"), rows.unsaved.cget("text")
    """)


def test_turning_read_off_takes_both_switches_off_in_one_write():
    run_gui("""
        from beantester.mcp import gate
        rows = app.open_window("settings").assistant_rows
        rows.read.set(True)
        rows._toggle_read()
        rows.act.set(True)
        rows._toggle_act()
        writes = []
        real = app.ui.persist
        app.ui.persist = lambda: writes.append(dict(app.ui.data)) or real()
        rows.read.set(False)
        rows._toggle_read()
        assert len(writes) == 1, f"{len(writes)} writes"
        assert writes[0].get("pref.mcp_read") is False and writes[0].get("pref.mcp_act") is False
    """)


def test_the_settings_card_shows_the_text_for_the_chosen_app():
    run_gui("""
        from beantester.mcp import connect
        from beantester.gui.assistant_rows import client_name
        rows = app.open_window("settings").assistant_rows
        assert "--mcp" in rows.code.cget("text")
        for client in connect.CLIENTS:
            rows.client.set(client_name(client))
            rows.show()
            assert rows.code.cget("text") == connect.snippet(client.id, rows.argv)
            assert rows.where.cget("text"), client.id
        rows.client.set("something else")
        assert rows.chosen() is connect.CLIENTS[0]
    """)
