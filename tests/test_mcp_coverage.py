"""``--mcp`` keeps up with the program: what the window and the command line offer,
an AI assistant can reach too - or a written reason says why not.

A server that falls behind does harm quietly: the model does not know a feature
exists, tells the person it cannot be done, or guesses. So the decision is taken
once per feature, here, the day the feature lands. The test lists what the program
offers from its own registries - the Tools tab's tools, the window's pages, the
command line's flags that are not settings, the settings themselves - and each must
name the MCP tools that do the same, or carry a reason it has none
(``Without``). A new tool, page or flag is red here until someone decides.

It also holds ``beantester/mcp/rights.py`` to the catalogue: each tool a limit
names exists and says in its own description that it needs administrator rights or
root - a model that reads only the descriptions still learns it.
"""
from typing import Dict, Iterable, NamedTuple, Tuple, Union

from beantester import cli
from beantester.fields import FIELD_DEFS
from beantester.mcp import catalogue, plan, rights
from fakes import check


class Without(NamedTuple):
    """No MCP tool, on purpose: ``why`` says what the assistant does instead."""
    why: str


Covered = Union[Tuple[str, ...], Without]

# The Tools tab (beantester/gui/toolbox/__init__.py): the tool's id -> the MCP tools.
TOOLS_TAB: Dict[str, Covered] = {
    "ping": ("ping",),
    "nat": ("nat_check",),
    "portscan": ("port_scan",),
    "devices": ("network_devices",),
    "trouble": ("find_problem",),
    "loadlag": ("lag_under_load",),
    "compare": ("compare_servers",),
    "sockets": ("list_sockets",),
    "tcphealth": ("tcp_health",),
    "portcheck": ("check_port",),
    "adapters": ("list_adapters",),
    "exprtest": ("test_filter",),
    "diagnostics": ("check_setup", "clean_up_driver"),
}

# The window's pages (beantester/gui/pages/__init__.py). The Tools page is the tools
# above, each with its own entry.
PAGES: Dict[str, Covered] = {
    "control": ("list_presets", "list_settings", "explain_settings", "preview_target",
                "start_session", "update_session", "stop_session",
                # the scenario row's "Path ladder..." window
                "path_ladder"),
    "statistics": ("session_status", "session_report"),
    "connections": ("session_connections", "reset_connections"),
    "tools": tuple(sorted({name for names in TOOLS_TAB.values()
                           if isinstance(names, tuple) for name in names})),
}

_EXIT_RULE = Without("an exit-code rule for scripts: session_status and session_report "
                     "give the packet counts it judges by")
_LOG = Without("the command line's own log: session_events gives a test's events")

# The command line's flags that are not settings (a setting's flag is a field of
# beantester/fields.py, which the settings schema below covers whole).
CLI_FLAGS: Dict[str, Covered] = {
    "help": Without("the command line's help: the tool descriptions are the assistant's"),
    "version": ("get_status",),
    "license": Without("prints the licence text: nothing to test or plan"),
    "install-desktop": Without("a one-time Linux setup the person does: a menu entry"),
    "remove-desktop": Without("removes that menu entry: the person's setup too"),
    "gui": Without("opens the window, which is the person's to open: once it is open, "
                   "window_status and start_session with place 'window' use it"),
    "mcp": Without("starts this server"),
    "config": Without("the assistant passes settings as an object; a file path from the "
                      "model would let it make the program read any file"),
    "save-config": Without("writes a file: explain_settings gives the settings and the "
                           "command line, session_report a test's command"),
    "preset": ("list_presets", "explain_settings", "start_session", "update_session"),
    "scenario": ("list_scenarios", "check_scenario", "start_session"),
    "loop": ("check_scenario", "start_session"),
    "interval": Without("how often the command line prints a report: session_status "
                        "reads the counters at any moment"),
    "log-conns": ("session_connections",),
    "repro-out": ("session_report",),
    "simulate": ("start_session",),
    "verbose": _LOG,
    "quiet": _LOG,
    "log-level": _LOG,
    "log-file": _LOG,
    "format": Without("the command line's output format: every MCP result is JSON"),
    "dry-run": ("explain_settings",),
    "print-config": ("explain_settings",),
    "min-packets": _EXIT_RULE,
    "fail-on-no-traffic": _EXIT_RULE,
    "stop-on-stdin-close": Without("how a program that starts a run stops it: this server "
                                   "stops its own tests (stop_session, and all of them "
                                   "when the connection ends)"),
    "doctor": ("check_setup",),
    "cleanup-driver": ("clean_up_driver",),
}

# Settings fields kept out of the settings schema (``ui_only``): the window's own.
UI_ONLY_FIELDS: Dict[str, str] = {
    "row_limit": "how many rows the window's connection table keeps; "
                 "session_connections takes its own limit",
}


def gaps(section: str, offered: Iterable[str], covered: Dict[str, Covered],
         tools: Iterable[str]) -> list:
    """What is wrong with one section's map: a feature with no entry, an entry for a
    feature that is gone, a tool the catalogue does not have, an empty reason."""
    offered, known = set(offered), set(tools)
    out = [f"{section}: {name!r} has no entry - name its MCP tools, or say Without why"
           for name in sorted(offered - set(covered))]
    out += [f"{section}: {name!r} is no longer offered - remove its entry"
            for name in sorted(set(covered) - offered)]
    for name, entry in sorted(covered.items()):
        if isinstance(entry, Without):
            if not entry.why.strip():
                out.append(f"{section}: {name!r} says Without but not why")
            continue
        if not entry:
            out.append(f"{section}: {name!r} names no tool")
        out += [f"{section}: {name!r} names {tool!r}, which the catalogue does not have"
                for tool in entry if tool not in known]
    return out


def _cli_flags() -> set:
    settings_flags = {field.cli for field in FIELD_DEFS if field.cli}
    flags = set()
    for action in cli.build_arg_parser()._actions:
        long = [o[2:] for o in action.option_strings if o.startswith("--")]
        if long and long[0] not in settings_flags:
            flags.add(long[0])
    return flags


def _catalogue() -> set:
    return {tool.name for tool in catalogue.TOOLS}


def test_every_tools_tab_tool_has_its_mcp_tools():
    from beantester.gui.toolbox import TOOLS
    found = gaps("Tools tab", (tool.id for tool in TOOLS), TOOLS_TAB, _catalogue())
    check("every tool of the Tools tab is reachable over MCP, or says why not",
          not found, "\n" + "\n".join(found))


def test_every_page_has_its_mcp_tools():
    from beantester.gui.pages import PAGES as WINDOW_PAGES
    found = gaps("pages", (page.id for page in WINDOW_PAGES), PAGES, _catalogue())
    check("every page of the window is reachable over MCP, or says why not",
          not found, "\n" + "\n".join(found))


def test_every_command_line_flag_has_its_mcp_tools():
    flags = _cli_flags()
    check("the parser was read at all", {"doctor", "simulate"} <= flags, f"({flags})")
    found = gaps("command line", flags, CLI_FLAGS, _catalogue())
    check("every flag that is not a setting is reachable over MCP, or says why not",
          not found, "\n" + "\n".join(found))


def test_every_setting_is_in_the_settings_schema():
    """The schema is derived from the field registry today; this keeps it so if
    someone writes it out by hand, and holds each field left out to a reason."""
    schema = catalogue.BY_NAME["start_session"].input_schema["properties"]["settings"]
    named = set(schema["properties"])
    engine = {field.key for field in FIELD_DEFS if not field.ui_only}
    ui_only = {field.key for field in FIELD_DEFS if field.ui_only}
    check("start_session takes every setting a test uses", engine <= named,
          f"(missing {sorted(engine - named)})")
    check("and no field that is not one", named <= engine,
          f"(extra {sorted(named - engine)})")
    check("plan's list is the same set", {f.key for f in plan.ENGINE_FIELDS} == engine)
    check("each field kept out has a reason, and only those",
          set(UI_ONLY_FIELDS) == ui_only and all(UI_ONLY_FIELDS.values()),
          f"(kept out: {sorted(ui_only)}, reasons: {sorted(UI_ONLY_FIELDS)})")


def test_the_check_can_fail():
    """Canary: the same check on a made-up program goes red for each kind of fault -
    so the green above is a verdict, not a check that cannot see."""
    tools = {"ping", "port_scan"}
    good = {"ping": ("ping",), "license": Without("nothing to do")}
    check("a clean map is clean", not gaps("x", {"ping", "license"}, good, tools))
    cases = {
        "a new feature with no entry": ({"ping", "license", "trace"}, good),
        "an entry for a feature that is gone": ({"ping"}, good),
        "a tool the catalogue lacks": ({"ping", "license"},
                                       {**good, "ping": ("pingx",)}),
        "an empty reason": ({"ping", "license"}, {**good, "license": Without("  ")}),
        "an entry naming no tool": ({"ping", "license"}, {**good, "ping": ()}),
    }
    for fault, (offered, covered) in cases.items():
        check(f"red on {fault}", gaps("x", offered, covered, tools), "(green)")


# -- rights.py and the catalogue ------------------------------------------------- #

def test_each_limit_names_real_tools_that_say_so():
    for limit in rights.LIMITS:
        check(f"{limit.feature}: names at least one tool", limit.tools)
        for name in limit.tools:
            tool = catalogue.BY_NAME.get(name)
            check(f"{limit.feature}: {name} is in the catalogue", tool is not None)
            words = tool.description.lower() if tool else ""
            check(f"{limit.feature}: {name}'s description says what it needs",
                  "administrator" in words or "root" in words, f"({words[:120]}...)")


def test_get_status_says_what_does_not_work_without_rights(monkeypatch):
    """Not elevated: the limits that hold come back with the tools and the ways
    around them; elevated, none of the rights-bound ones."""
    def state(elevated):
        monkeypatch.setattr(rights, "_elevated", lambda: elevated)
        monkeypatch.setattr(rights.tcphealth, "blocker",
                            lambda: "" if elevated else "needs administrator rights")
        return rights.summary()

    plain = state(False)
    check("not elevated says so", plain["elevated"] is False)
    held = {row["feature"] for row in plain["limited_here"]}
    if rights.WINDOWS:
        check("Windows without rights: UDP, TCP health, names and cleanup held",
              {"closed UDP ports", "TCP health", "names of other accounts' programs",
               "driver cleanup"} <= held, f"({sorted(held)})")
    else:
        check("Linux without root: the names of other accounts' programs held",
              "names of other accounts' programs" in held, f"({sorted(held)})")
    check("the ways around come with them", plain.get("ways_around") == rights.WAYS_AROUND)
    for row in plain["limited_here"]:
        check(f"{row['feature']}: why is said", row["why"].strip())
    admin = state(True)
    left = {row["feature"] for row in admin["limited_here"]}
    check("elevated: no rights-bound limit is left",
          not left & {"closed UDP ports", "TCP health",
                      "names of other accounts' programs", "driver cleanup"},
          f"({sorted(left)})")
