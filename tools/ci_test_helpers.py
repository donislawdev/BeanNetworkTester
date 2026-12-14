"""Tries the test helpers on a runner, installed the way their READMEs tell people to.

PyPI (.github/workflows/pypi.yml), in a fresh virtual environment that holds the wheel
pip picked from the release's wheels, and nothing from the checkout:

    python ci_test_helpers.py install <version> <repo>     the package and its program
    python ci_test_helpers.py session <repo> [--playwright]

npm (.github/workflows/npm.yml), in a Playwright Test project that installed the
release's tarballs:

    python ci_test_helpers.py install-npm <version> <repo> <project>
    python ci_test_helpers.py session-npm <project>

``install`` says the package was installed (not loaded from the checkout), that its
program is the release's (``--version``) and, on Windows, that it is signed with the
project's certificate. It also runs the ``beannetworktester`` command pip put next to
the environment's Python: it must say the program's own ``--version``, and
``beannetworktester --mcp`` with nothing allowed must refuse an AI assistant app's
first message, naming the switch to turn on. ``session`` serves two local web servers and runs a real test
through the fixture: the server it aims at is slowed, the other one is not, and the
session stops with a summary. ``--playwright`` (always for npm) adds a page loaded in
Chromium. The servers are ``localhost`` and listen on IPv4 and IPv6 alike, as the README
examples' servers do, and Chromium's own requests must reach the aim over IPv6 at least
once: on Linux it takes ::1 for localhost where the system resolver names 127.0.0.1 alone. With BEANNETWORKTESTER_PROGRAM set (a pull request, whose release may be older
than the helper), the checkout's program runs instead of the packaged one.

Each judge is a function over numbers, so each can be shown to fail
(tests/test_ci_release_channels.py).
"""

from __future__ import annotations

import http.server
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import textwrap
import threading
from pathlib import Path

LATENCY_MS = 200
# A new connection crosses the impairment at least once on the way there (the SYN or
# the request). 90 % of one crossing is the floor, far above loopback's noise.
SLOWED_MIN_MS = LATENCY_MS * 0.9
UNTOUCHED_MAX_MS = 50


# --- judges ---------------------------------------------------------------------- #


def judge_install(location: str, version_line: str, version: str, from_checkout: bool,
                  installed_in: str = "site-packages"):
    """``version`` is the tag's without the v. A candidate's program carries the version
    it leads to (VERSION.txt holds three numbers), so 1.1.0-rc.1 says 1.1.0.
    ``installed_in`` is site-packages for PyPI and node_modules for npm."""
    failures = []
    if installed_in not in location.replace("\\", "/"):
        failures.append(f"beannetworktester was loaded from {location}, not from the install")
    core = version.split("-")[0]
    if not from_checkout and version_line.strip() != f"Bean Network Tester {core}":
        failures.append(f"the packaged program says {version_line.strip()!r}, not version "
                        f"{core}")
    return failures


# An AI assistant app's first message (MCP initialize), as the apps send it.
INITIALIZE = json.dumps({"jsonrpc": "2.0", "id": 1, "method": "initialize",
                         "params": {"protocolVersion": "2025-06-18", "capabilities": {},
                                    "clientInfo": {"name": "ci-try", "version": "0"}}}) + "\n"


def judge_command(found: str, direct: str, via: str, answer: str):
    """``found`` is the ``beannetworktester`` command's path ("" when pip put none),
    ``direct`` and ``via`` the program's ``--version`` run on its own and through the
    command, ``answer`` what ``beannetworktester --mcp`` wrote back to INITIALIZE with an
    empty data folder, where both AI assistant switches are off."""
    if not found:
        return ["pip put no beannetworktester command next to the environment's Python"]
    failures = []
    if not direct.strip() or via.strip() != direct.strip():
        failures.append(f"`beannetworktester --version` said {via.strip()!r}, the program "
                        f"itself {direct.strip()!r}")
    try:
        reply = json.loads((answer.splitlines() or [""])[0])
    except ValueError:
        reply = {}
    error = reply.get("error") if isinstance(reply, dict) else None
    error = error if isinstance(error, dict) else {}
    data = error.get("data")
    if not (isinstance(data, dict) and reply.get("id") == 1 and error.get("code") == -31001
            and data.get("switch") == "mcp_read"):
        failures.append("`beannetworktester --mcp` with nothing allowed did not refuse the "
                        f"first message naming the switch to turn on: {answer[:300]!r}")
    return failures


def judge_signature(status: str, digest: str, pin: str):
    failures = []
    if status != "Valid":
        failures.append(f"the packaged exe's signature is {status!r}, not Valid")
    if digest.lower() != pin.lower():
        failures.append(f"the packaged exe is signed by a certificate whose SHA-256 is "
                        f"{digest}, not the project's {pin}")
    return failures


def judge_session(r: dict):
    """Milliseconds per request before, during and after, to the aim and to the control."""
    failures = []
    if r.get("slow_aim", 0) - r.get("base_aim", 0) < SLOWED_MIN_MS:
        failures.append(f"the server aimed at was not slowed: {r.get('base_aim')} -> "
                        f"{r.get('slow_aim')} ms, expected at least +{SLOWED_MIN_MS:g}")
    if r.get("slow_control", 1e9) - r.get("base_control", 0) > UNTOUCHED_MAX_MS:
        failures.append(f"a server the session did not aim at was slowed: "
                        f"{r.get('base_control')} -> {r.get('slow_control')} ms")
    if r.get("after_aim", 1e9) - r.get("base_aim", 0) > UNTOUCHED_MAX_MS:
        failures.append(f"the server was still slow after the session stopped: "
                        f"{r.get('after_aim')} ms")
    if r.get("stop_reason") != "stdin":
        failures.append(f"the session did not stop by its input closing: "
                        f"{r.get('stop_reason')!r}")
    if not r.get("in_scope"):
        failures.append("the summary counts no packet in scope")
    return failures


def judge_page(r: dict):
    failures = []
    if r.get("slow_page", 0) - r.get("base_page", 0) < SLOWED_MIN_MS:
        failures.append(f"the page in Chromium was not slowed: {r.get('base_page')} -> "
                        f"{r.get('slow_page')} ms")
    seen = r.get("page_families", [])
    if "ipv6" not in seen:
        over = " and ".join(family.replace("ipv", "IPv") for family in seen)
        failures.append(
            (f"Chromium reached the server aimed at over {over} only" if seen
             else "No request of Chromium's to the server aimed at was recorded")
            + ", never over IPv6 (::1), so this run did not try localhost the way Chromium "
            "takes it on Linux. Check that the try server listens on :: and that ::1 answers "
            "on this runner, then run the try again.")
    return failures


# --- install ---------------------------------------------------------------------- #


def _codesign_pin(repo: Path) -> str:
    text = (repo / "beantester" / "legal.py").read_text(encoding="utf-8")
    found = re.search(r'^CODESIGN_SHA256 = "([0-9a-f]{64})"', text, re.M)
    if not found:
        raise SystemExit("could not read CODESIGN_SHA256 out of beantester/legal.py")
    return found.group(1)


def _signature(exe: str) -> tuple[str, str]:
    script = ("$s = Get-AuthenticodeSignature -LiteralPath $env:EXE; $s.Status.ToString(); "
              "$h = [System.Security.Cryptography.SHA256]::Create().ComputeHash("
              "$s.SignerCertificate.RawData); ($h | ForEach-Object { $_.ToString('x2') }) -join ''")
    done = subprocess.run(["pwsh", "-NoProfile", "-Command", script], capture_output=True,  # noqa: S603, S607
                          text=True, env=dict(os.environ, EXE=exe), check=False)
    lines = done.stdout.split()
    return (lines[0], lines[1]) if len(lines) >= 2 else (done.stdout + done.stderr, "")


def install(version: str, repo: Path) -> list[str]:
    # The package under test, installed from its wheel on the runner. It is on no path
    # mypy reads, and that is the point: the checkout's copy must not be the one tried.
    import beannetworktester  # type: ignore[import-not-found]
    from beannetworktester._program import (  # type: ignore[import-not-found]
        PROGRAM_ENV, program_command)
    from_checkout = bool(os.environ.get(PROGRAM_ENV))
    command = program_command()
    version_line = "" if from_checkout else subprocess.run(  # noqa: S603
        [*command, "--version"], capture_output=True, text=True, check=False).stdout
    failures = judge_install(beannetworktester.__file__, version_line, version, from_checkout)
    if sys.platform == "win32" and not from_checkout:
        failures += judge_signature(*_signature(command[0]), _codesign_pin(repo))
    failures += _try_command(command)
    print(f"package: {beannetworktester.__file__}\nprogram: {command}\n{version_line.strip()}")
    return failures


def _try_command(command: list[str]) -> list[str]:
    found = shutil.which("beannetworktester", path=os.path.dirname(sys.executable)) or ""
    if not found:
        return judge_command("", "", "", "")

    def run(argv, **extra):
        return subprocess.run(argv, capture_output=True, text=True, timeout=180,  # noqa: S603
                              check=False, **extra).stdout

    with tempfile.TemporaryDirectory() as empty:
        env = dict(os.environ, BEAN_DATA_DIR=empty)
        direct = run([*command, "--version"], env=env)
        via = run([found, "--version"], env=env)
        answer = run([found, "--mcp"], input=INITIALIZE, env=env)
    print(f"command: {found}\n{answer.strip()[:300]}")
    return judge_command(found, direct, via, answer)


# --- session ---------------------------------------------------------------------- #


class _Quiet(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        family = "ipv4" if str(self.client_address[0]).startswith("::ffff:") else "ipv6"
        self.server.families.add(family)
        if "Chrome" in self.headers.get("User-Agent", ""):        # HeadlessChrome too
            self.server.page_families.add(family)
        body = b"<!doctype html><title>try</title><p>ok</p>"
        self.send_response(200)
        self.send_header("Content-Type", "text/html")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class _BothFamilies(http.server.ThreadingHTTPServer):
    """One socket for IPv4 and IPv6, as Node's ``listen(port)`` and ``python -m
    http.server`` make, noting the family each request came over (IPv4 arrives mapped):
    every request's, and Chromium's on their own, since only Chromium's tell whether the
    page took ::1 for localhost."""
    address_family = socket.AF_INET6

    def __init__(self, *args, **kwargs):
        self.families: set[str] = set()
        self.page_families: set[str] = set()
        super().__init__(*args, **kwargs)

    def server_bind(self):
        self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
        super().server_bind()


def _serve() -> tuple[str, _BothFamilies]:
    server = _BothFamilies(("::", 0), _Quiet)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return f"http://localhost:{server.server_address[1]}", server


TEST_FILE = '''
import json, statistics, time, urllib.request

AIM, CONTROL, OUT = {aim!r}, {control!r}, {out!r}
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({{}}))


def ms(url, n=5):
    times = []
    for _ in range(n):
        start = time.monotonic()
        with OPENER.open(url + "/", timeout=30) as reply:
            reply.read()
        times.append((time.monotonic() - start) * 1000)
    return round(statistics.median(times), 1)


def _save(**values):
    try:
        with open(OUT, encoding="utf-8") as f:
            data = json.load(f)
    except OSError:
        data = {{}}
    data.update(values)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(data, f)


def test_the_server_aimed_at_is_slowed_and_nothing_else(bad_network):
    base_aim, base_control = ms(AIM), ms(CONTROL)
    session = bad_network(server=AIM, latency={latency}, duration=120)
    slow_aim, slow_control = ms(AIM), ms(CONTROL)
    summary = session.stop()
    _save(base_aim=base_aim, base_control=base_control, slow_aim=slow_aim,
          slow_control=slow_control, after_aim=ms(AIM), stop_reason=summary["stop_reason"],
          in_scope=summary["counters"]["scoped_seen"])
'''

PAGE_TEST = '''

def test_a_page_in_chromium_is_slowed(bad_network):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch()
        def load():
            page = browser.new_page()
            start = time.monotonic()
            page.goto(AIM + "/", wait_until="load")
            took = (time.monotonic() - start) * 1000
            page.close()
            return round(took, 1)
        base = load()
        bad_network(server=AIM, latency={latency}, duration=120)
        _save(base_page=base, slow_page=load())
        browser.close()
'''


def session(repo: Path, playwright: bool) -> list[str]:
    (aim, aim_server), (control, _) = _serve(), _serve()
    work = Path(tempfile.mkdtemp(prefix="bnt-try-"))
    out = work / "results.json"
    body = TEST_FILE.format(aim=aim, control=control, out=str(out), latency=LATENCY_MS)
    if playwright:
        body += PAGE_TEST.format(latency=LATENCY_MS)
    (work / "test_try.py").write_text(textwrap.dedent(body), encoding="utf-8")
    report = work / "report.xml"
    done = subprocess.run([sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "-v",  # noqa: S603
                           f"--junitxml={report}", "test_try.py"], cwd=work, check=False)
    failures = [] if done.returncode == 0 else [f"pytest ended with {done.returncode}"]
    results = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    results["aim_families"] = sorted(aim_server.families)
    results["page_families"] = sorted(aim_server.page_families)
    print(json.dumps(results, indent=2))
    failures += judge_session(results)
    if playwright:
        failures += judge_page(results)
    if 'name="bad_network"' not in (report.read_text(encoding="utf-8")
                                    if report.exists() else ""):
        failures.append("the JUnit report holds no bad_network property")
    return failures


# --- npm: the same judges, over a Playwright Test project that installed the tarballs --- #


def _node_program(project: Path) -> tuple[str, str]:
    system = "win32-x64" if sys.platform == "win32" else "linux-x64"
    name = "BeanNetworkTester.exe" if sys.platform == "win32" else "BeanNetworkTester"
    manifest = subprocess.run(  # noqa: S603, S607
        ["node", "-p", f"require.resolve('@beannetworktester/{system}/package.json')"],
        cwd=project, capture_output=True, text=True, check=False).stdout.strip()
    return manifest, str(Path(manifest).parent / "program" / "BeanNetworkTester" / name)


def install_npm(version: str, repo: Path, project: Path) -> list[str]:
    from_checkout = bool(os.environ.get("BEANNETWORKTESTER_PROGRAM"))
    manifest, program = _node_program(project)
    version_line = "" if from_checkout else subprocess.run(  # noqa: S603
        [program, "--version"], capture_output=True, text=True, check=False).stdout
    failures = judge_install(manifest, version_line, version, from_checkout, "node_modules")
    if sys.platform == "win32" and not from_checkout:
        failures += judge_signature(*_signature(program), _codesign_pin(repo))
    print(f"package: {manifest}\nprogram: {program}\n{version_line.strip()}")
    return failures


SPEC = '''
const {{ test }} = require('beannetworktester/playwright');
const fs = require('node:fs');
const http = require('node:http');

const AIM = {aim!r}, CONTROL = {control!r}, OUT = {out!r};

function get(url) {{
  return new Promise((done, failed) => {{
    const start = process.hrtime.bigint();
    http.get(url + '/', {{ agent: false }}, (reply) => {{
      reply.resume();
      reply.on('end', () => done(Number(process.hrtime.bigint() - start) / 1e6));
    }}).on('error', failed);
  }});
}}

async function ms(url) {{
  const times = [];
  for (let i = 0; i < 5; i++) times.push(await get(url));
  times.sort((a, b) => a - b);
  return Math.round(times[2] * 10) / 10;
}}

function save(values) {{
  let data = {{}};
  try {{ data = JSON.parse(fs.readFileSync(OUT, 'utf8')); }} catch {{ data = {{}}; }}
  fs.writeFileSync(OUT, JSON.stringify(Object.assign(data, values)));
}}

test('the server aimed at is slowed and nothing else', async ({{ badNetwork }}) => {{
  const base_aim = await ms(AIM), base_control = await ms(CONTROL);
  const session = await badNetwork({{ server: AIM, latency: {latency}, duration: 120 }});
  const slow_aim = await ms(AIM), slow_control = await ms(CONTROL);
  const summary = await session.stop();
  save({{ base_aim, base_control, slow_aim, slow_control, after_aim: await ms(AIM),
    stop_reason: summary.stop_reason, in_scope: summary.counters.scoped_seen }});
}});

test('a page in Chromium is slowed', async ({{ page, badNetwork }}) => {{
  const load = async () => {{
    const start = Date.now();
    await page.goto(AIM + '/', {{ waitUntil: 'load' }});
    return Date.now() - start;
  }};
  const base_page = await load();
  await badNetwork({{ server: AIM, latency: {latency}, duration: 120 }});
  save({{ base_page, slow_page: await load() }});
}});
'''


def session_npm(project: Path) -> list[str]:
    import shutil
    (aim, aim_server), (control, _) = _serve(), _serve()
    out = project / "results.json"
    (project / "tests").mkdir(exist_ok=True)
    (project / "tests" / "try.spec.js").write_text(
        SPEC.format(aim=aim, control=control, out=str(out), latency=LATENCY_MS), encoding="utf-8")
    report = project / "report.json"
    npx = shutil.which("npx") or "npx"
    done = subprocess.run(  # noqa: S603
        [npx, "playwright", "test", "tests/try.spec.js", "--workers=1", "--reporter=line,json"],
        cwd=project, env=dict(os.environ, PLAYWRIGHT_JSON_OUTPUT_NAME=str(report)), check=False)
    failures = [] if done.returncode == 0 else [f"playwright test ended with {done.returncode}"]
    results = json.loads(out.read_text(encoding="utf-8")) if out.exists() else {}
    results["aim_families"] = sorted(aim_server.families)
    results["page_families"] = sorted(aim_server.page_families)
    print(json.dumps(results, indent=2))
    failures += judge_session(results) + judge_page(results)
    if '"bad-network"' not in (report.read_text(encoding="utf-8") if report.exists() else ""):
        failures.append("the Playwright report holds no bad-network attachment")
    return failures


def main(argv: list[str]) -> int:
    if argv[:1] == ["install"] and len(argv) == 3:
        failures = install(argv[1], Path(argv[2]))
    elif argv[:1] == ["session"] and len(argv) in (2, 3):
        failures = session(Path(argv[1]), argv[2:] == ["--playwright"])
    elif argv[:1] == ["install-npm"] and len(argv) == 4:
        failures = install_npm(argv[1], Path(argv[2]), Path(argv[3]))
    elif argv[:1] == ["session-npm"] and len(argv) == 2:
        failures = session_npm(Path(argv[1]))
    else:
        print("usage: try_package.py install <version> <repo> | session <repo> [--playwright] | "
              "install-npm <version> <repo> <project> | session-npm <project>")
        return 2
    for failure in failures:
        print(f"::error::{failure}", file=sys.stderr)
    print("the package did what its README says" if not failures
          else f"{len(failures)} check(s) failed")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
