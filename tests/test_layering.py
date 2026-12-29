"""Layering guard: enforce the allowed dependency direction.

Allowed direction (nothing points back up):

    utils -> core -> engine -> cli / gui

Invariants pinned here (all true today; keep them true):

* ``core`` stays pure: among internal modules it may import only ``utils``,
  ``matchers`` and ``ice`` (its decision leaf deps; ``ice`` reads a packet's bytes
  for the call scope and imports nothing of the package but ``utils``). It must
  never reach up to ``settings``, ``engine``, ``cli`` or ``gui``.
* ``engine`` never imports ``gui`` or ``cli``.
* No top-level (non-gui) module imports ``gui`` at module load. ``cli`` may launch
  the GUI, but only through a lazy import inside a function.
* ``tkinter`` is never imported at module load outside ``gui/`` (lazy imports
  inside functions are fine - that is how ``cli`` and ``legal`` probe for Tk).

Lazy imports (inside a function body) are intentionally ignored: they do not
create a load-time dependency, so they do not pull tkinter into ``import
beantester`` and do not form an import cycle.
"""
import ast
import glob
import os

from fakes import ROOT, check
from source_imports import internal_imports as _internal_imports
from source_imports import package_modules as _package_modules


def _module_level(path):
    """Return (internal_module_names, imports_tkinter_at_load) for one file.

    Only imports that run at module load count: anything nested inside a
    function/method definition is skipped on purpose.
    """
    tree = ast.parse(open(path, encoding="utf-8").read())
    intra = set()
    tk = [False]

    def add(dotted):
        parts = dotted.split(".")
        if parts[0] == "beantester" and len(parts) > 1:
            intra.add(parts[1])

    def walk(nodes):
        for n in nodes:
            if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue  # lazy imports inside functions are allowed
            if isinstance(n, ast.Import):
                for a in n.names:
                    if a.name.split(".")[0] == "tkinter":
                        tk[0] = True
                    add(a.name)
            elif isinstance(n, ast.ImportFrom):
                mod = n.module or ""
                if mod.split(".")[0] == "tkinter":
                    tk[0] = True
                if n.level > 0:
                    if mod:
                        add("beantester." + mod)
                    else:
                        for a in n.names:
                            intra.add(a.name)  # from . import core, engine
                elif mod.startswith("beantester"):
                    add(mod)
            for attr in ("body", "orelse", "finalbody"):
                child = getattr(n, attr, None)
                if isinstance(child, list):
                    walk(child)
            if isinstance(n, ast.Try):
                for h in n.handlers:
                    walk(h.body)

    walk(tree.body)
    return intra, tk[0]


def _pkg_file(name):
    return os.path.join(ROOT, "beantester", name)


def _top_level_modules():
    return glob.glob(os.path.join(ROOT, "beantester", "*.py"))


def test_core_stays_pure():
    intra, _ = _module_level(_pkg_file("core.py"))
    allowed = {"utils", "matchers", "ice", "wire", "flow_table"}
    check("core.py imports only utils/matchers/ice/wire/flow_table internally",
          intra <= allowed, f"(also imports {sorted(intra - allowed)})")
    # ...and ice stays a leaf, or core would reach whatever it grew to import
    leaf, _ = _module_level(_pkg_file("ice.py"))
    check("ice.py imports only utils internally", leaf <= {"utils"},
          f"(also imports {sorted(leaf - {'utils'})})")
    # ...and wire and flow_table import nothing of ours at all: one reads bytes, the
    # other is a dict that forgets
    for name in ("wire.py", "flow_table.py"):
        leaf, _ = _module_level(_pkg_file(name))
        check(f"{name} imports nothing from the package", not leaf, f"(imports {sorted(leaf)})")


def test_engine_never_imports_gui_or_cli():
    intra, _ = _module_level(_pkg_file("engine.py"))
    check("engine.py does not import gui/cli",
          not (intra & {"gui", "cli", "app"}),
          f"({sorted(intra & {'gui', 'cli', 'app'})})")


def test_gui_not_imported_at_module_load_outside_gui():
    offenders = []
    for path in _top_level_modules():
        intra, _ = _module_level(path)
        if "gui" in intra:
            offenders.append(os.path.basename(path))
    check("no top-level module imports gui at load (cli launches it lazily)",
          not offenders, f"({offenders})")


# The logic behind the Tools tab. It exists as its own package so that a tool's
# answer is computed once, below the window, and a command-line form of the same
# tool (costed, not built) could call it - both break the day a module in here
# reaches up. LAZY imports count too, unlike the checks above: "not at load" is
# the rule for the CLI launching the GUI, while this package must not know the
# window exists at all.
NETTOOLS_MAY_NOT_REACH = ("gui", "engine", "cli")


def _nettools_violations(path):
    """Upward imports of one file, eager or lazy, plus any tkinter import at all."""
    eager, lazy = _internal_imports(path)
    upward = sorted(m for m in eager | lazy
                    if m.split("/")[0] in NETTOOLS_MAY_NOT_REACH)
    tree = ast.parse(open(path, encoding="utf-8").read())
    for node in ast.walk(tree):
        names = ([a.name for a in node.names] if isinstance(node, ast.Import)
                 else [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
        upward += [n for n in names if n.split(".")[0] == "tkinter"]
    return upward


def test_nettools_never_reaches_up_into_the_window():
    files = sorted(glob.glob(os.path.join(ROOT, "beantester", "nettools", "*.py")))
    check("the nettools package was found", len(files) >= 2, f"({files})")
    offenders = {os.path.relpath(p, ROOT): v for p in files
                 if (v := _nettools_violations(p))}
    check("nettools imports no gui/engine/cli and no tkinter, even lazily",
          not offenders, f"({offenders})")
    # The canary: the same check on a file that DOES reach into the window must
    # say so, or an extractor that resolves nothing would pass everything above.
    # One assertion per half - the page imports tkinter as well, and that alone
    # kept a single "anything found?" green while the gui/ half saw nothing.
    page = os.path.join(ROOT, "beantester", "gui", "pages", "toolbox.py")
    seen = _nettools_violations(page)
    check("the check resolves an upward import of the package",
          any(v.split("/")[0] == "gui" for v in seen), f"({seen})")
    check("the check sees a tkinter import",
          any(v.split(".")[0] == "tkinter" for v in seen), f"({seen})")


# The new window. Each layer names what it may import of the window; whatever else of the window it
# reaches is a fault, lazy or not. ``shell`` knows no page, or a page could never be added by writing
# one file. The rest of the package is open to them, but for what only ``core`` may start.
WINDOW_LAYERS = {
    "core": {"core", "words"},
    "look": {"look"},
    "widgets": {"widgets", "look", "words"},
    "pages": {"pages", "widgets", "look", "core", "words"},
    "shell": {"shell", "widgets", "look", "core", "words"},
}
TOOLKITS = ("PySide6", "tkinter")
ONLY_CORE_STARTS = {"engine", "driver", "capture_backend", "adapters", "processes", "nettools"}


def _window_faults(path, layer):
    """What one file of the window imports against the rules of its layer."""
    eager, lazy = _internal_imports(path)
    faults = []
    for name in sorted(eager | lazy):
        parts = name.split("/")
        if parts[0] == "window":
            faults += [] if parts[1:2] and parts[1] in WINDOW_LAYERS[layer] else [name]
        elif parts[0] == "cli" or (layer != "core" and parts[0] in ONLY_CORE_STARTS):
            faults.append(name)
    barred = TOOLKITS if layer == "core" else ("tkinter",)
    return faults + [name for name in _outside_imports(path) if name in barred]


def _outside_imports(path):
    """The top names of every absolute import in a file, wherever it stands."""
    names = []
    for node in ast.walk(ast.parse(open(path, encoding="utf-8").read())):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and not node.level:
            names.append(node.module or "")
    return sorted({name.split(".")[0] for name in names})


def test_the_layers_of_the_new_window_point_one_way():
    offenders, seen = {}, 0
    for layer in WINDOW_LAYERS:
        # with every folder inside: the tools of the window have one of their own in two of the layers
        files = glob.glob(os.path.join(ROOT, "beantester", "window", layer, "**", "*.py"), recursive=True)
        seen += len(files)
        offenders.update({os.path.relpath(p, ROOT): f for p in files if (f := _window_faults(p, layer))})
    check("the layers of the window were found, the tools among them", seen >= 75, f"({seen} files)")
    check("core has no toolkit, widgets know no core, the shell knows no page", not offenders, f"({offenders})")


def test_the_rules_of_the_window_can_fail():
    """The canary: a file that is right where it stands breaks the rules of another layer."""
    window = os.path.join(ROOT, "beantester", "window")
    page, session = (os.path.join(window, *name) for name in (("pages", "live.py"), ("core", "session.py")))
    check("a page put into core shows its toolkit", "PySide6" in _window_faults(page, "core"))
    check("a page put among widgets shows what it knows",
          any(name.startswith("window/core") for name in _window_faults(page, "widgets")))
    check("a page put into the shell shows its neighbours",
          any(name.startswith("window/pages") for name in _window_faults(page, "shell")))
    check("core put into a page shows the engine", "engine" in _window_faults(session, "pages"))
    check("a file of the old window shows tkinter",
          "tkinter" in _window_faults(os.path.join(ROOT, "beantester", "gui", "dialogs.py"), "pages"))


def test_only_the_window_knows_its_toolkit():
    """Everything else runs where PySide6 is not installed, so not even a lazy import is allowed."""
    offenders, window = [], os.path.join("beantester", "window") + os.sep
    for path in _package_modules().values():
        name = os.path.relpath(path, ROOT)
        if not name.startswith(window) and "PySide6" in _outside_imports(path):
            offenders.append(name)
    check("PySide6 is imported inside window/ only", not offenders, f"({offenders})")
    check("the check sees an import of PySide6",
          "PySide6" in _outside_imports(os.path.join(ROOT, window, "start.py")))


def test_tkinter_never_imported_at_module_load_outside_gui():
    offenders = []
    for path in glob.glob(os.path.join(ROOT, "beantester", "**", "*.py"),
                          recursive=True):
        if os.sep + "gui" + os.sep in path:
            continue  # gui/ is the tkinter layer
        _, tk = _module_level(path)
        if tk:
            offenders.append(os.path.relpath(path, ROOT))
    check("tkinter is only imported lazily outside gui/",
          not offenders, f"({offenders})")


# --------------------------------------------------------------------------- #
# Cycles. The four checks above pin the DIRECTION between four named layers; none
# of them can see a loop, and a loop is the other way a dependency graph stops
# being a graph anybody can reason about. Added 2026-09-06 after an audit measured
# both numbers for the first time: zero at module load, two behind lazy imports.
#
# 🔴 The zero is the point. It has held on its own through five releases and 68
# modules, and nothing was watching it - the first import cycle would have been
# found by whoever hit the ImportError, which on this package means at GUI start
# in a frozen build. A guard costs nothing while nothing loops.
# --------------------------------------------------------------------------- #

# The lazy cycles that exist today, each with the reason it is allowed. A NEW one
# reddens this test, which is the whole point: a lazy import is invisible to every
# other check in this file, so a loop hidden behind one can be built by accident
# and stays working right up until somebody hoists the import to the top of its
# file for tidiness.
KNOWN_LAZY_CYCLES = {
    frozenset({"appinfo", "crashlog", "paths"}):
        "paths needs TOOL_ID to build the user data directory and appinfo needs "
        "resource_path to find its own files, so one of the two has to defer - "
        "the reason is written at paths.py's lazy import. crashlog sits in the "
        "same knot because it writes THROUGH paths and stamps records with the "
        "version from appinfo.",
    frozenset({"capture_backend", "driver"}):
        "driver.py is WinDivert's lifecycle, and the Windows capture backend calls "
        "it lazily, at START (the driver-used marker) and when an open fails (its "
        "advice), exactly as the engine and the CLI used to; driver.doctor in turn "
        "asks the platform's backend for the rows of a platform that is not Windows. "
        "The deferred edge is the backend's, so either module can be imported first.",
    frozenset({"gui/pages", "gui/pages/conns", "gui/pages/control"}):
        "the Ctrl+F dispatcher. `focus_search` lives in the page registry, which "
        "imports every page to list them, and the two pages with a search box "
        "bind the shortcut to it while they build. Lazily, because at their import "
        "the registry is still loading and `focus_search` is not defined yet. One "
        "dispatcher is what stops the two boxes taking Ctrl+F from each other "
        "(gui/pages/__init__.py).",
}


def _cycles(graph):
    """Strongly connected components with more than one member.

    Iterative rather than recursive: this walks 68 modules today and a recursive
    Tarjan would be one deep subpackage away from the interpreter's limit.
    """
    index, low, stack, on_stack, found, counter = {}, {}, [], set(), [], [0]

    def connect(root):
        work = [(root, iter(graph.get(root, ())))]
        index[root] = low[root] = counter[0]
        counter[0] += 1
        stack.append(root)
        on_stack.add(root)
        while work:
            node, children = work[-1]
            descended = False
            for child in children:
                if child not in index:
                    index[child] = low[child] = counter[0]
                    counter[0] += 1
                    stack.append(child)
                    on_stack.add(child)
                    work.append((child, iter(graph.get(child, ()))))
                    descended = True
                    break
                if child in on_stack:
                    low[node] = min(low[node], index[child])
            if descended:
                continue
            work.pop()
            if work:
                low[work[-1][0]] = min(low[work[-1][0]], low[node])
            if low[node] == index[node]:
                component = []
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    component.append(member)
                    if member == node:
                        break
                found.append(component)

    for node in graph:
        if node not in index:
            connect(node)
    return [frozenset(c) for c in found if len(c) > 1]


def _graphs():
    eager, combined = {}, {}
    for name, path in _package_modules().items():
        at_load, deferred = _internal_imports(path)
        eager[name] = at_load
        combined[name] = at_load | deferred
    return eager, combined


def test_the_package_has_no_import_cycle_at_module_load():
    """Zero, and it has been zero for five releases with nothing watching it."""
    eager, _ = _graphs()
    check("the import scan actually read the package (an empty graph passes)",
          sum(len(v) for v in eager.values()) > 50,
          f"({sum(len(v) for v in eager.values())} edges)")
    loops = _cycles(eager)
    check("no module-load import cycle",
          not loops,
          f"({[sorted(c) for c in loops]} - an eager loop is an ImportError "
          "waiting for whichever module happens to be imported first)")


def test_every_lazy_import_cycle_is_one_this_file_knows_about():
    """The half no other check here can see - see KNOWN_LAZY_CYCLES.

    A lazy import creates no load-time edge, so the four direction checks above
    pass straight through it. That is right for what they measure and wrong as a
    complete picture: the loop is still there, and the day somebody moves the
    import to the top of the file for tidiness it becomes an ImportError.
    """
    _, combined = _graphs()
    loops = set(_cycles(combined))
    known = set(KNOWN_LAZY_CYCLES)
    check("the lazy graph is not empty (an empty scan passes everything)",
          loops, "(no cycle found at all - the scan probably broke)")
    new = sorted(sorted(c) for c in loops - known)
    check("no lazy import cycle without a declared reason", not new,
          f"({new} - add it to KNOWN_LAZY_CYCLES with the reason, or break it)")
    gone = sorted(sorted(c) for c in known - loops)
    check("a cycle that was broken is removed from the list as well", not gone,
          f"({gone} - the knot is gone, so its entry is now a stale excuse)")


def test_a_package_init_resolves_its_relative_imports_inside_itself():
    """The canary for the resolver both graphs above stand on.

    An ``__init__`` IS its package, so its `.` is itself (``source_imports``).
    Resolved one level too high, the page registry pointed at ``gui/toolbox`` - a
    module it never imports - and the tools registry at nothing at all, and both
    cycle checks passed on those edges.
    """
    gui = os.path.join(ROOT, "beantester", "gui")
    registry, _ = _internal_imports(os.path.join(gui, "toolbox", "__init__.py"))
    check("the tools registry's edges are its panels",
          {"gui/toolbox/diagnostics", "gui/toolbox/exprtest"} <= registry,
          f"({sorted(registry)})")
    pages, _ = _internal_imports(os.path.join(gui, "pages", "__init__.py"))
    check("the page registry points at its own pages, not at a neighbour",
          "gui/pages/toolbox" in pages and "gui/toolbox" not in pages, f"({sorted(pages)})")
    page, _ = _internal_imports(os.path.join(gui, "pages", "toolbox.py"))
    check("an ordinary module's `..` is still its package's parent",
          "gui/toolbox" in page, f"({sorted(page)})")
