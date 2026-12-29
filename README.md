<p align="center">
  <b>English</b> | <a href="README.zh-Hans.md">简体中文</a> | <a href="README.ja.md">日本語</a> | <a href="README.de.md">Deutsch</a> | <a href="README.ko.md">한국어</a> | <a href="README.fr.md">Français</a> | <a href="README.pt-BR.md">Português (Brasil)</a> | <a href="README.es.md">Español</a>
</p>

# Bean Network Tester 🫘 - bad network conditions simulator with network tools + MCP
<p align="center">
  <b>Follow me:</b>
  &nbsp
  <a href="https://discord.gg/bDTu8HX"><img src="https://cdn.simpleicons.org/discord/5865F2" alt="Discord" height="26" align="absmiddle"></a>
  &nbsp
  <a href="https://facebook.com/donislawdev"><img src="https://cdn.simpleicons.org/facebook/0866FF" alt="Facebook" height="26" align="absmiddle"></a>
  &nbsp
  <a href="https://x.com/donislawdev"><picture><source media="(prefers-color-scheme: dark)" srcset="https://cdn.simpleicons.org/x/FFFFFF"><img src="https://cdn.simpleicons.org/x/000000" alt="X (Twitter)" height="26" align="absmiddle"></picture></a>
  &nbsp
  <a href="https://bsky.app/profile/donislawdev.bsky.social"><img src="https://cdn.simpleicons.org/bluesky/0285FF" alt="Bluesky" height="26" align="absmiddle"></a>
  &nbsp
 <a href="https://store.steampowered.com/developer/DonislawDev"><picture><source media="(prefers-color-scheme: dark)" srcset="https://cdn.simpleicons.org/steam/FFFFFF"><img src="https://cdn.simpleicons.org/steam/000000" alt="Steam" height="26" align="absmiddle"></picture></a>
</p>

[![CI](https://github.com/donislawdev/BeanNetworkTester/actions/workflows/ci.yml/badge.svg)](https://github.com/donislawdev/BeanNetworkTester/actions/workflows/ci.yml)
[![Latest release](https://img.shields.io/github/v/release/donislawdev/BeanNetworkTester?sort=semver)](https://github.com/donislawdev/BeanNetworkTester/releases/latest)
[![Downloads](https://img.shields.io/github/downloads/donislawdev/BeanNetworkTester/total)](https://github.com/donislawdev/BeanNetworkTester/releases)
[![License: GPLv3](https://img.shields.io/badge/License-GPLv3-blue.svg)](LICENSE)
[![OpenSSF Scorecard](https://api.securityscorecards.dev/projects/github.com/donislawdev/BeanNetworkTester/badge)](https://scorecard.dev/viewer/?uri=github.com/donislawdev/BeanNetworkTester)
[![OpenSSF Best Practices](https://www.bestpractices.dev/projects/14154/badge)](https://www.bestpractices.dev/projects/14154)
![Platform: Windows](https://img.shields.io/badge/platform-Windows-0078D6)
![Platform: Linux](https://img.shields.io/badge/platform-Linux-FCC624)

**Bean Network Tester** is a tool for testers and developers: check how your application behaves
on a poor connection. Like Clumsy or NetLimiter, it lets you deliberately degrade the network -
add ping, drop packets, cap the speed, tear connections down, and more. It works by intercepting
traffic with the **[WinDivert](https://www.reqrypt.org/windivert.html)** driver (via
**[PyDivert](https://github.com/ffalcinelli/pydivert)**), and offers both a clear windowed
interface with tooltips and a command-line mode for CI.

⭐ **If it saved you time, leave a star.** That is how the next tester who needs it finds out it
exists.

**What it can do**

- **Add lag and jitter** - fixed or random delay, plus occasional spikes.
- **Drop, corrupt or duplicate packets** - loss can arrive in bursts, the way a real wireless
  link fails.
- **Cap download/upload speed** - throttle to a set KB/s, with a buffer that adds queuing delay
  before it starts dropping.
- **Tear connections down** - TCP resets, a dead link, or new connections that never come up.
- **Flap the link on and off** - outages that come and go, and either drop what arrives
  meanwhile or hold it and deliver it late.
- **Break the path, not only the packets** - an MTU black hole, NAT-style idle timeouts and a NAT that lets in only answers.
- **Block ports or IPs** - a small built-in firewall, plus LAN mode (no internet) and internet
  only (no local network).
- **Aim at what you choose** - one app or many (by process name or PID), remote IPs and ports, one
  address family, or one part of a call (its STUN checks, its TURN control messages, its media).
  Choose nothing and it covers the whole computer.
- **Presets and saved profiles** - 56k modem, Cafe WiFi, Satellite, In-flight Wi-Fi and more.
- **Run scripted scenarios** - timed steps that change the network on their own.
- **Schedule the speed limit** - a repeating timeline of rates, without writing a scenario.
- **Reproducible by seed** - replay the exact same random loss and jitter.
- **Hand a bug over** - a report with every setting, the counters and the command line that
  repeats the run.
- **Watch it live** - chart, counters, a searchable connections table and an event log.
- **Export to CSV** - session statistics and a snapshot of the connections table.
- **Command-line mode** - scriptable for CI, with exit codes and JSON output.
- **In your tests** - a pytest fixture and a Playwright Test fixture slow the real network
  for one test, aimed at one server.
- **With your AI assistant** - Claude, Codex, Copilot in VS Code and other assistant apps can
  plan a test with you and run it, once you turn that on in Settings.
- **Network tools in the same window** - a continuous ping with a chart, jitter and packet loss,
  a TCP and UDP port scanner, a list of the devices in your network, a NAT and TURN check for
  calls, every socket on this computer with the program that holds it, a check of which local
  ports are free, the health of each TCP connection, and the network adapters.
- **For home networks and games** - where a broken connection breaks (this computer, the router,
  the provider or the server), how much slower everything answers while somebody downloads, and
  which of several game servers answers best from here.
- **No telemetry** - the program sends nothing on its own.

<p align="center">
  <img src="docs/demo.gif" alt="Bean Network Tester adding lag and packet loss to a live ping" width="820">
</p>

<p align="center">
  <a href="https://github.com/donislawdev/BeanNetworkTester"><img src="docs/star.gif" alt="Like it? Star Bean Network Tester on GitHub" width="820"></a>
</p>

**Table of contents**

- [Quick start (3 steps)](#quick-start-3-steps)
- [Language](#language)
- [Requirements](#requirements)
- [The window](#the-window)
- [All options explained](#all-options-explained)
- [Filter syntax (process / IP / port)](#filter-syntax-process--ip--port)
- [Statistics (what the counters mean)](#statistics-what-the-counters-mean)
- [Configuration file](#configuration-file)
- [Command-line mode (CLI)](#command-line-mode-cli)
- [AI assistants (MCP)](#ai-assistants-mcp)
- [Connections columns](#connections-columns)
- [CSV exports](#csv-exports)
- [Scenario file format](#scenario-file-format)
- [CI/CD recipes](#cicd-recipes)
- [Building an .exe](#building-an-exe)
- [Gotchas (read before filing a bug)](#gotchas-read-before-filing-a-bug)
- [Tests](#tests)
- [Project layout](#project-layout)
- [How it works (in brief)](#how-it-works-in-brief)
- [Notes and limitations](#notes-and-limitations)
- [Articles about Bean Network Tester](#articles-about-bean-network-tester)
- [Contributing](#contributing)
- [Support the project](#support-the-project)
- [Author](#author)
- [License](#license)
- [Third-party components](#third-party-components)
- [Privacy: no telemetry](#privacy-no-telemetry)
- [A note on SmartScreen and antivirus](#a-note-on-smartscreen-and-antivirus)

## Quick start (3 steps)

1. Download `BeanNetworkTester`: the **zip** runs without installing anything, the **`.msi`**
   installs it for everyone on the computer, on `PATH` and in the Start Menu (needs
   Administrator rights). Or build it: `pyinstaller --noconfirm BeanNetworkTester.spec`.
   On Linux, the **`.tar.gz`**: see [the Linux package](#linux-package).
2. Run `BeanNetworkTester.exe` - the program **asks for administrator rights by itself**
   (WinDivert needs them). From the repository: `python bean_network_tester.py`.
3. Pick a preset from the "Profiles" list (e.g. "3G network") and click **START**.

The **same file** runs the text mode: `BeanNetworkTester.exe --simulate --loss 10 --duration 5`.

At the top of the window an "Active: ..." bar summarises what you are doing right now
(e.g. *Active: +150 ms ping, 1% loss, download <= 384 KB/s*). Hover any field to get a
tooltip explaining what it does.

> Note: selecting a preset only fills in the fields - impairment starts only on **START**.
> Without administrator rights the WinDivert driver will not load.

Looking for one specific task rather than the full manual below? The
[guides on the website](https://beannetworktester.donislawdev.com/) walk through packet loss,
latency, speed limits, aiming at a single app and testing with no internet, each with the numbers
worth trying and the command that does it. Two more cover finding which program holds a port, and
what to use in place of `tc netem` or Network Link Conditioner. The guides are written in 22
languages, from English and Polish to Arabic and Vietnamese.

## Language

The window speaks **19 languages**: English, Brazilian Portuguese, Chinese (Simplified and
Traditional), Czech, Dutch, French, German, Indonesian, Italian, Japanese, Korean, Polish, Romanian,
Russian, Spanish, Turkish, Ukrainian and Vietnamese. Until you choose one, the program starts in the
language of your system when it has it, and in English when it does not. The **Language** list in
the Settings window (the gear in the top-right corner) switches it at any time and your choice is
remembered - the UI rebuilds in the chosen language while keeping your current settings.

Each language is one file, **`lang/<code>.json`**. On startup the app **scans the `lang/`
directory** and lists every language it finds there.

**Everything** in the interface is translated: tabs, labels, buttons, tooltips, column headers,
statistics, the session panel, the event log, log messages, dialogs, and error messages
(exceptions shown to the user). The code uses **keys** only (e.g. `app.tabs.statistics`) and the
text comes from the language file. When a key is missing in the chosen language English is used,
and as a last resort the key itself. (The command line - CLI - is **always in English**,
regardless of system and UI language.)

**Adding a new language** needs no code changes: copy `lang/en.json` to e.g. `lang/sv.json`,
translate the values and fill in the header `"_meta": {"code": "sv", "name": "Svenska"}` - the
language appears in the list after a restart. A damaged language file is not used and does not
crash the app: when you choose that language, the window says so and keeps the one it has.

## Requirements

- Windows 10/11 (64-bit), Python 3.10+ (with the tcl/tk option)
- Administrator rights
- `pydivert` (traffic capture), `psutil` (a fallback, see below)

Installing from source works on Python 3.10 and newer. CI tests and builds on **3.15 only** -
that is the version the released `.exe` is frozen with, so older ones are supported but not
re-proven on every commit.

On Windows, Python 3.10 to 3.12 measure time in steps of 15.6 ms. Every packet is timed by that
clock, so latency, jitter and speed limits finer than a step come out in whole steps, and
`--doctor` warns about it. Python 3.13 and newer, and the `.exe`, measure in microseconds.

`psutil` is installed with the tool but is not what makes process targeting work on Windows. There
the socket table and the process names come straight from the OS, and targeting keeps working with
`psutil` removed entirely (measured: 310 ports mapped, 37 of 37 names resolved). It is the fallback
for everything else, which is how the engine's tests run with no driver at all - and on
Linux it is what `--target` reads.

### Linux package

From 1.0.0 every release carries `BeanNetworkTester-vX.Y.Z-linux-x64.tar.gz`: the same program,
frozen with its own Python and Tk, so nothing needs installing first. It is built on
Ubuntu 24.04 and checked on Ubuntu 24.04 and 26.04, for x86_64. It needs glibc 2.38 or newer, so other distributions that new often run it
too, and older ones such as Ubuntu 22.04 and Debian 12 do not.

```bash
tar -xzf BeanNetworkTester-v1.0.0-linux-x64.tar.gz
cd BeanNetworkTester
./BeanNetworkTester --install-desktop
./BeanNetworkTester
sudo ./BeanNetworkTester --dst-ip 203.0.113.10 --latency 100 --duration 30
```

- `--install-desktop` adds **Bean Network Tester** to the desktop's applications menu, for you,
  so run it without `sudo`. The entry starts the program in this folder: move the folder and run
  it again from the new place. `--remove-desktop` takes the entry away.
- Started without `sudo`, from the menu or as `./BeanNetworkTester`, the window asks for an
  administrator's password through polkit's `pkexec`, as described below. A capture from the
  command line needs `sudo`, and a `--simulate` session does not.
- Your files (window state, profiles, settings) are in `~/.config/BeanNetworkTester`
  (`$XDG_CONFIG_HOME` when it is set), and stay yours under `sudo` and `pkexec`.
- The desktop's fonts and its connection to the display (fontconfig, FreeType, libxcb) come from
  the system, as every desktop has them. The kernel needs what the program from source needs:
  Linux 5.10 or newer with BTF, and root or the four capabilities below.
- The commands it shows to repeat a session (the **Reproduce** line, the copied command) name
  this folder's program, with `sudo` where the session needs it.

To check the download, compare its line in the release's `SHA256SUMS.txt`, then the attestation
that binds it to its bill of materials (the commands are explained in
[the note on SmartScreen](#a-note-on-smartscreen-and-antivirus)):

```bash
sha256sum -c --ignore-missing SHA256SUMS.txt
gh attestation verify BeanNetworkTester-v1.0.0-linux-x64.tar.gz --bundle BeanNetworkTester-v1.0.0-linux.sigstore.json --repo donislawdev/BeanNetworkTester --predicate-type https://spdx.dev/Document/v2.3
gh attestation verify BeanNetworkTester-v1.0.0-linux-x64.tar.gz -R donislawdev/BeanNetworkTester --predicate-type https://spdx.dev/Document/v2.3
```

There is no code signature on Linux. The package is the file the release workflow built, and its
build provenance in this repository's attestation store says which commit and which workflow
produced it.

### Docker image

From 1.1.0 every stable release is also a container image, `ghcr.io/donislawdev/beannetworktester`,
tagged with its version and `latest`. Release candidates get no image. It is the Linux package
above, unchanged, on Ubuntu 24.04, for x86_64. It runs the command line
only: the window is not in it, and with no arguments the image prints `--help`.

A capture needs three capabilities on top of Docker's defaults, and no `--privileged`. To slow down
the traffic of a container named `api` to one address:

```bash
docker run --rm --network container:api --cap-add BPF --cap-add PERFMON --cap-add NET_ADMIN \
  ghcr.io/donislawdev/beannetworktester:1.3.0 --dst-ip 203.0.113.10 --latency 100 --duration 60
```

The same in Docker Compose, next to the service it slows down. With no `--dst-ip` or `--dst-port`,
as here, all of that service's traffic is slowed:

```yaml
services:
  api:
    image: your-api-image
  slow-network:
    image: ghcr.io/donislawdev/beannetworktester:1.3.0
    network_mode: "service:api"
    cap_add: [BPF, PERFMON, NET_ADMIN]
    command: ["--latency", "200", "--loss", "2", "--duration", "300"]
```

- **Which traffic it reaches.** `--network container:<name>` (in Compose `network_mode:
  "service:<name>"`) puts the program into that container's network. It reaches every program in
  that network, including any other container started in it the same way, and never the host or
  containers with a network of their own. `--dst-ip`, `--dst-port` and `--target` narrow it.
  Measured: at `--latency 100` the container's ping to the address rose from 0.07 ms to 200.8 ms,
  and its ping to another address stayed under 1 ms.
- **One program in that container.** `--target <name>` also needs `--pid container:<name>`.
  Without it the program sees no process of the other container, and says that it impairs nothing.
- **A program on the Linux host itself.** Run with `--network host --pid host`, and add
  `--cap-add SYS_PTRACE --security-opt apparmor=unconfined`: reading the connections of a program
  outside the container is refused without both (measured on Ubuntu 26.04). With `--network host`
  the session changes the host's own traffic, so keep it narrow (`--target`, `--dst-ip`,
  `--dst-port`) and short (`--duration`).
- **Docker Desktop on Windows and macOS.** The containers run in Docker's own virtual machine, and
  "host" means that machine. The image changes the traffic of containers, never that of Windows or
  macOS programs. For a Windows program, use the Windows build.
- **Apple silicon and other arm64 machines.** The image is x86_64, so Docker runs it under
  emulation there, and a capture may not work. Measured on an M2 Mac with Colima's QEMU emulation:
  the image starts and `--simulate` works, but a capture stops at once with
  `Function not implemented`, while `--doctor` still reports every row OK.
- **Files.** Mount a folder at `/work` (`-v "$PWD:/work"`) for `--log-conns`, `--repro-out`, CSV
  files or a `--scenario` file. The program runs as root in the image, so the files it writes
  belong to root.
- **Stopping.** `docker stop` ends the session cleanly (exit code 143), and the traffic is normal
  at once. After `docker kill` it flows again within about 3 seconds.
- `--doctor` names what is missing, such as a capability the container was started without. A
  **Reproduce** line starts with the program's name, which the image runs by itself: to repeat it,
  give the image only what follows the name, with the same `docker run` options in front.

Each image is made from the published Linux package after its checksum and build provenance are
checked, and is run on a Linux kernel the way this section describes before it is pushed. To check
an image you pulled:

```bash
gh attestation verify oci://ghcr.io/donislawdev/beannetworktester:1.3.0 --owner donislawdev --predicate-type https://slsa.dev/provenance/v1
```

### In tests: pytest and Playwright

From 1.1.0 every stable release is also a Python package and an npm package, both called
`beannetworktester`, for tests that need a slow, lossy or broken network. Each carries the
release's own program for Windows x64 and Linux x64, and runs it for one test: aimed at a server
or at the test's own process, never at the whole machine, and stopped when the test ends.

```python
# pip install beannetworktester
def test_checkout_survives_a_slow_api(bad_network):
    bad_network(server="http://localhost:8000", latency=300, loss=2)
    ...
```

```js
// npm install --save-dev beannetworktester
import { test, expect } from 'beannetworktester/playwright';

test('the spinner shows on a slow network', async ({ page, badNetwork }) => {
  await badNetwork({ server: 'http://localhost:3000', latency: 800 });
  await page.goto('http://localhost:3000');
});
```

- The settings are this program's own flags by name, such as `latency`, `jitter`, `loss` and
  `preset`.
- Changing the network needs administrator rights on Windows, and root or `sudo` without a
  password on Linux. GitHub's Windows and Ubuntu runners have them.
- Playwright on its own can take a page offline or slow Chromium. This works on the network
  itself, so Chromium, Firefox and WebKit are slowed the same way, WebSockets included.
- One session runs at a time on a machine, so parallel test workers wait for each other.

Each package's own page covers the rest: [PyPI](https://pypi.org/project/beannetworktester/) and
[npm](https://www.npmjs.com/package/beannetworktester).

### Linux, from source

The command line and the window also capture on Linux, through pydivert's eBPFDivert backend.
It needs:

- Linux 5.10 or newer built with BTF (`/sys/kernel/btf/vmlinux` exists), x86_64 or aarch64,
  glibc 2.28 or newer
- root, or the capabilities CAP_BPF, CAP_PERFMON, CAP_NET_ADMIN and CAP_NET_RAW
- run from a checkout, in a virtual environment (the window also needs Tk: `python3-tk` on
  Ubuntu):

```bash
python3 -m venv .venv
.venv/bin/python -m pip install --require-hashes -r requirements.txt
sudo .venv/bin/python -B -m beantester --doctor
sudo .venv/bin/python -B -m beantester --dst-ip 203.0.113.10 --latency 100 --duration 30
sudo .venv/bin/python -B bean_network_tester.py
```

The last line opens the window. `-B` keeps root from leaving Python's cache folders in your
checkout, which you could then not delete without `sudo`. Plain `sudo` keeps the two settings
the window needs to reach the desktop, `DISPLAY` and `XAUTHORITY`, on Ubuntu 24.04 and 26.04,
also under Wayland. Ubuntu 26.04's `sudo` refuses `-E`, and nothing here needs it.

Started without `sudo` (`.venv/bin/python bean_network_tester.py`), the window asks for an
administrator's password in the desktop's own dialog, through polkit's `pkexec`, as Windows
asks through UAC, and opens as root. **Cancel** opens it without root, as before. Where no such
dialog exists, such as in WSL or over ssh, it opens without root at once, and
`BEAN_NO_ELEVATE=1` turns the question off.

`--doctor` lists what the machine still lacks, and while something stops a capture it ends with
exit code 1, as on Windows without administrator rights. Where Linux differs from Windows:

- Without root or those capabilities a session stops with exit code 7 and says to use `sudo`.
  Root that runs without them (a container started without them) also stops with exit code 7,
  and is told that instead. Without CAP_NET_RAW alone a session can start but cannot put
  packets back, so it stops at the first one, also with exit code 7, and says why. If the
  kernel refuses root itself (kernel lockdown, SELinux, AppArmor), it stops with exit code 1
  and says so.
- `--target` reads the socket table, so the first exchange of a new connection can pass before the
  target applies.
- When the tool cannot keep up, the kernel lets packets go around it unimpaired. The log, the
  Statistics page, the JSON counters and the repro report say how many, and how many the driver
  dropped.
- If a session is killed, the traffic it was holding stays held for about 3 seconds, then flows
  again. Its eBPF programs stay attached and let traffic through, and the next session removes
  them. Inside a container they can stay for as long as the network the session ran in exists:
  the next session finds them through `/sys/fs/bpf`, which a container started with Docker's
  defaults does not have (measured on Ubuntu 26.04). Either way there is nothing for
  `--cleanup-driver` to do.
- IP fragments always pass through the tool, even those its filter does not match.
- In the window, the files it saves (window state, profiles, CSV) stay yours under `sudo` and
  `pkexec`, and GitHub and Donate print their address instead of starting a browser as root.
- Every tool on the Tools tab works.
  Ping works without `sudo` where the system lets your group send pings (the setting
  `net.ipv4.ping_group_range`: Ubuntu 26.04 allows it, 24.04 does not). With `sudo` it sends
  through a raw socket, which needs the capability CAP_NET_RAW: root has it unless the system
  takes it away, as some containers do. A ping Linux refuses shows its own word for it:
  `EPERM` usually means a firewall rule on this computer. Where pings are not allowed, Devices
  still finds the devices and leaves the ping column empty, while Ping, Where is the problem?, Lag
  under load and Compare servers say how to allow them.
  A zone of an IPv6 address can be the interface's name (`fe80::1%eth0`). The
  Diagnostics help explains the Linux checks: capture rights, the kernel, BTF and pydivert.
- **"Reset this connection"** on the Connections page works on Linux for TCP over IPv4 and IPv6,
  as root or with the capability CAP_NET_ADMIN. The program using the connection gets
  `ECONNABORTED`, and the other end gets a reset. It needs a kernel built with
  `CONFIG_INET_DIAG_DESTROY`: Ubuntu's is, WSL's is not, and there the entry is greyed out. A
  connection that is not in this system's list of connections has closed, or belongs to a
  container or another network namespace, and cannot be reset from here.
- **Adapters** on the Tools tab works on Linux, without `sudo`. The adapters, their addresses,
  the gateways and the route to the internet come from the kernel's own tables, as `ip addr`
  and `ip route` show them, and the MAC address is written the way `ip` writes it. An adapter
  whose driver reports no state, such as the loopback or a WireGuard tunnel, is Up when it has
  a link (`ip` shows it as UNKNOWN). Each DNS server is listed at the adapter its questions
  leave through: when systemd-resolved answers for this computer, `127.0.0.53` is at the
  loopback and the servers it asks are at their own adapters. DHCP is Yes when an IPv4
  address has a lease or the default route came from DHCP. The DHCP server and the DNS suffix
  are not shown: only NetworkManager's own files hold them.
- The **Proxy** row of Adapters shows the desktop's proxy settings (GNOME) and the proxy
  variables in `/etc/environment`, the `environment.d` folders and your
  `~/.config/environment.d`. Variables set in a shell's startup files, such as `~/.bashrc`, are
  not read. The desktop's settings are read with `gsettings`, as you, also under `sudo`: this
  is the one program the tool starts, and it sends nothing. There is no proxy for services as
  on Windows (WinHTTP).
- **TCP health** on the Tools tab works on Linux, without `sudo`, also for connections of other
  users' programs: the kernel keeps these numbers for every TCP connection from the moment it
  opens, as `ss -ti` shows them. Linux keeps no newest single round trip and no highest one,
  and does not count fast resends or duplicate ACKs, so those rows are not shown. It does
  count the segments sent again, which is a row of its own there. The lowest round trip is
  the lowest of the last 5 minutes. Timeouts are counted from Linux 6.7 on and count every
  time the resend timer ran out. Linux kept measuring when the round trip of an open
  connection jumped by 200 ms, so there is no "not measured" note on Linux. The bytes received
  do not count data received twice. A connection whose program has closed it reads as Ended.

## The window

The window **adapts to the screen and to system scaling (DPI)**. The initial size is computed
from the resolution (fits on 1366x768 and grows on Full HD / 2K / 4K), and every dimension -
column widths, table row heights, chart margins, text wrapping - scales with the font. The
program declares itself **Per-Monitor-V2 DPI aware**, so moving the window to a second monitor
with different scaling does not blur the interface.

Window size and position, the selected tab, language, collapsed sections, the log/tabs split, the
sort order of the Connections table and of the event log, and how every table is arranged are
remembered in `bean_network_tester_ui.json` (next to the profiles). The saved geometry is validated
before use - a window left on a second monitor opens there again, and if that monitor is gone it
returns to the centre of the current screen.

**Every table can be arranged your way.** Drag a column heading to move the column, and
right-click it to hide it or move it by one place. The button in the table's top right corner
opens a list of all its columns, where you choose which ones to show and in what order. Drag the
line between two headings to set a width, or double-click it to make the column as wide as the
text on screen needs. Each table keeps its own order, hidden columns and widths for the next run.

`Ctrl+A` selects every row and `Ctrl+C` copies the selected rows. The right-click menu also copies
the single value you clicked, or the rows with the column names above them. What you get is what
you see: the visible columns, in their order.

- **Control** - all impairment settings, grouped into **collapsible sections** (the collapsed
  state is remembered). On a wide window the sections lay out **in two columns** (instead of one
  narrow column and an empty right half), so there is far less scrolling. The whole tab scrolls -
  including with the **mouse wheel**.
- **Statistics** - three sub-tabs, so nothing is clipped on small screens:
  - **Live** - counters (packets, lost, corrupted, torn down...) and a throughput chart. The
    counter grid picks its column count to fit the window width. An "Export CSV" button.
  - **Session** - seed, duration, data used, peaks + "Mark bug moment", "Save repro report", "Copy
    CLI command" buttons.
  - **Events** - the event log (START/STOP/CHANGE/SCENARIO/BUG/RESET/PATH).
- **Connections** - a view of which IP:port the tested system talks to. Every column is documented
  in [Connections columns](#connections-columns) below, and each one also has a tooltip on its
  header. Traffic that has no ports at all - ping (ICMP) - is listed too, one
  row per address with the port cells left empty.
  - **"down"/"up"/"total" are what the application actually got**, the same quantity the session
    panel calls "Downloaded (MB)". **"down seen"/"up seen" are what the tool captured** before
    impairing anything. With nothing set they are equal. The moment you add loss or a speed limit
    they part, and **the gap between them is the damage on that connection**. Hover any of them for
    the full sentence. (Before this split there was one pair, holding the captured bytes under
    headings that meant delivered: a row could read 5 MB received while its application got 0.4 MB.) Plus a search box (debounced, so it does not churn the table on every keystroke),
  click-to-sort headers, **"Freeze"** (rows stop escaping from under the cursor) and a
  **right-click menu**: copying, **"Show only"** and **"Hide"** for the value you clicked (they
  write it into the search box for you), **"Target this process"**, **"Limit to this IP:port"** -
  fills the filter fields with one click. **"Reset this connection"** breaks that one
  connection at once, with or without a session running: the program using it gets an error,
  and the other end gets a TCP reset. During a session that reset goes through the impairments
  like any other packet, so heavy loss can drop it on the way. On Windows it works for TCP over
  IPv4 only - Windows has no way to reset an IPv6 connection - so the entry is greyed out on other
  rows, and it needs administrator rights. On Linux it works for IPv6 too (see the Linux
  section). **"Show TCP health"** opens **TCP health** on the Tools tab
  for that connection (TCP over IPv4 and IPv6), and **"Ping this address"** starts **Ping**
  on the Tools tab for the row's remote address.
  The table is **virtualised**: it draws only the rows actually on screen, so scrolling is instant
  whether it holds 400 rows or a few hundred thousand. The old hard 400-row limit is gone - how
  many to show is set with the **"Row limit"** field (*Tables* section, 0 = no limit, default
  50 000).
- **Tools** - small helpers for questions you have before or during a test, in four groups of
  sub-tabs: **Network** (Ping, NAT and STUN, Port scan, Devices), **Home and games** (Where is the
  problem?, Lag under load, Compare servers), **This computer** (Sockets, TCP health, Port check,
  Adapters) and **This program** (Filter tester, Diagnostics). Only **Ping**, **NAT and STUN**,
  **Port scan**, **Devices**, **Where is the problem?**, **Lag under load** and **Compare servers**
  on this tab send anything over the network, each only after you press its button. **Ping** sends
  echo requests to the address you type, from Ping to Stop. **NAT and STUN** sends a few requests to
  the two servers you type and small test packets to this network's own public address, when you
  press Check. **Port scan** connects to the ports you choose on the address you type, from Scan to
  the end or Stop. **Devices** asks every address of the network you choose whether a device is
  there, then pings the ones it finds and looks up their names, from Scan to the end or Stop.
  **Where is the problem?** asks your router, your provider's network, 1.1.1.1 (Cloudflare), 8.8.8.8
  (Google), your DNS server and the server you type, from Check to Stop. **Lag under load** pings
  1.1.1.1 or 8.8.8.8, from Measure to the end or Stop. **Compare servers** asks the servers you
  type, from Compare to the end or Stop. Today:
  - **Ping** - does the session's latency and loss really reach the traffic? Type an IP
    address or a host name, choose how often to ping, how long to wait for a reply, how
    many bytes of data each ping carries (**Size**, 32 like ping.exe, up to 65 500) and how
    many pings to send (**Pings**, or until Stop), and press **Ping**. Each ping is a row -
    when it went out, its round trip, its TTL and what came back - the round trips of the
    last 60 are charted, and a line above the table gives the numbers: sent, replies, lost,
    the longest run of losses, the lowest, average and highest round trip, the jitter (how
    much the round trip moves from one reply to the next) and the round trip that 95% of
    the replies stayed within. The ping goes on while another tab is in front, so you can
    start it, go to Control, change the latency and come back to see it arrive. When the
    session starts, stops, gets its changes applied or moves to a scenario's next step
    during the run, the line shows the time since then and how it differs from the time
    before - the average round trip and the share lost - and the chart marks the moment
    with a dashed line. A ping that was out at that moment counts in neither. Another line
    says what the running session does to these pings, from what the session itself
    captured: impairs them, sees them but leaves them alone (outside its target), or does
    not capture them (its traffic filter leaves them out). With the two-way filter a ping
    carries the latency twice - 100 ms of latency adds about 200 ms to the round trip - and
    loss hits the request and the reply separately, so 20% of loss loses about a third of
    the pings.
    A session that targets a program never impairs a ping: a ping belongs to no program's
    connection. A reply whose data came back different (the session's corruption) says so.
    A bigger ping shows the speed limit and the packet size limit: on the wire a ping is its
    size plus 28 bytes (48 with IPv6), so with a 1400-byte limit 1372 bytes get through and
    1373 are lost. Duplication does not show - only the first reply to each ping counts.
    Windows waits for a reply in steps of half a second, so the wait is offered in whole
    seconds. A reply that comes after the wait counts as lost - with a long latency, choose a
    longer wait. A name is looked up once, when you press Ping, the way any program does, and the
    address it gave is shown. Right-click a row of **Sockets** or of the Connections page
    and choose **"Ping this address"** to ping its far end. **"Copy results"** copies the
    rows, each part's numbers and the run's, in English.
  - **NAT and STUN** - how does this network's router treat a call (WebRTC and the like)?
    Type a STUN server and a TURN server at another address (Cloudflare's are filled in) and
    press **Check**. In a few seconds the table shows the public address the router gives
    this computer and whether it keeps the port. The NAT mapping row says whether one socket
    gets the same public port for every server (then devices behind other routers can
    usually connect directly) or a new one for each (then a call may need a relay). The two
    hairpin rows say whether two devices behind this router reach each other through its
    public address, both sending at once and one side first: a router that closes the way
    after one side went first leaves such a call to the local network or a relay. The TURN
    rows say whether the TURN server answers on UDP 3478 and 443, on TCP 3478 and 80 and over
    TLS on 5349 and 443 (with a port typed, on that port only). It is asked for a relay
    without a login, and its answer "401, login needed" shows it is there. Over TLS the
    server's certificate is checked against the root certificates this computer trusts, as a
    call app checks it: a certificate this computer does not trust can mean a proxy or a
    firewall on the way that reads TLS.
    When the run ends, a line above the table sums it up in plain words. Two sockets of this
    computer stand in for two devices, and behind a provider's NAT or a VPN the result
    describes that whole chain. The tool does not check the router's filtering (whether it
    lets in datagrams from an address this computer has not sent to), and the two servers
    see this network's public address. Before each hairpin test, each socket
    sends one datagram that stops at the router (TTL 1), so this computer's firewall already
    knows the way the answer comes back.
    **"Copy results"** copies the table in English - with this network's public address in it.
    Right-click a row for **"Copy public address"**, which copies the address alone (without
    the port, which belonged to a socket of the test), and **"Copy row"**.
  - **Port scan** - which ports of another computer answer? Type its address or name and the
    ports, the way you type ports on the Control page, or fill them in with **Common ports**
    (common services and development servers), **Ports 1-1024** or **All ports**. Tick
    **TCP**, **UDP** or both and press **Scan**. Each port is marked **Open**, **Closed**, **No
    answer** (on TCP usually a firewall), **Cannot be reached** or **Not allowed here**, with
    the service the port usually carries. Ports next to each other with the same answer are
    one row, and a line above the table says what the result means. For each port the tool
    makes a TCP connection that it closes at once with nothing sent on it, or sends a UDP
    datagram: a real request for DNS, NTP, NetBIOS, mDNS and SSDP, an empty one for any other
    port. On UDP, **Open** means a service replied, and no answer can mean open, closed or
    blocked. A computer in a network this one is attached to is asked 256 ports at a time,
    with 1 s for each. One behind a router is asked 32 at a time, at most 20 new a second,
    with 3 s for each, so the router's table of connections does not fill up. A scan that can
    take more than five minutes asks first, and **Stop** ends it early with the ports it asked.
    When 64 ports read **Cannot be reached** and no other port answered, the computer is not
    there: the scan stops asking it, UDP included, and a line above the table says so.
    When only a few ports gave no answer and the rest did, those few are asked once more,
    slower, with a second connection or datagram.
    On Windows a closed UDP port reads **Closed** only when the program runs as
    administrator: the firewall keeps that message from programs, and the tool then reads it
    from a copy of the network traffic. Scan only computers you are allowed to test.
    **Copy results** copies the table in English, and **Save CSV** writes the rows to a file
    (see "CSV exports" below).
  - **Devices** - what else is in your network? Choose the network and press **Scan**. In about
    ten seconds every device that is on and connected is a row, also one that does not answer
    pings: its name, its address, its maker, how fast it answers a ping and its MAC address. The
    router and this computer are marked. The maker comes from a list inside the program, by the
    start of the MAC address, and is often the maker of the network chip. Phones and newer
    computers make up a random MAC address for each Wi-Fi network, so there the maker cannot be
    told.
    The program remembers the devices it found, on this computer only, in
    `bean_network_tester_devices.json` beside its settings. A device first seen in this network in
    the last 24 hours is marked **new**, and one that an earlier scan found and this one did not
    stays in the list with the time it was last seen. Right-click a row to give the device a name
    of your own, ping it or scan its ports. A device you have not named is forgotten 30 days
    after it was last seen, and **Forget devices...** deletes all of it at once. The program
    knows a network by its router: when a scan does not find the router, nothing is marked new
    and nothing is remembered.
    A network with more than 1022 addresses is scanned only around this computer (254 addresses).
    Guest networks and public Wi-Fi hide devices from each other, so there you may see only the
    router. Scan only networks you are allowed to test. **Copy results** copies the table in
    English, and **Save CSV** writes the rows to a file (see "CSV exports" below).
  - **Where is the problem?** - is it this computer, the router, the provider or the page itself?
    Press **Check** and read the sentence in bold: it says where the connection breaks and what
    to do about it. The table shows each place in order (this computer, the router, the
    provider's network, the internet, the DNS server) with its answer time, and its lost answers
    and jitter over the last 60 rounds, about two minutes. When one
    server or game gives you trouble, type its address first, and the check also says whether the
    problem is on its side. Many routers ignore pings and work, so a silent place with answering
    places behind it is not called a fault.
    The check runs until **Stop**, also behind other tabs. Every outage of two rounds in a row
    or more (usually about four seconds) goes into the table below with its start, end and
    length. Leave it running when the internet drops from time to time, then send your provider the list from
    **Copy results**. The list is kept until the next check or until the program closes.
  - **Lag under load** - does a game stutter as soon as somebody at home watches a film? The
    speed of the line is often enough, but the router keeps a long queue and your game waits in
    it (known as bufferbloat). A speed test does not show that. Press **Measure**: the quiet line
    is measured for ten seconds, then the tool asks you to start a big download, such as a game
    update, and measures the busy line for fifteen. The answer is how much longer replies take
    while the line is busy: under 30 ms nobody notices, from 100 ms games and calls stutter. The
    tool itself downloads nothing. When the download runs on another device, press **The line is
    busy now**, because this computer cannot see that traffic.
  - **Compare servers** - Frankfurt, Warsaw or Stockholm? Type the servers you can pick from, up
    to 20, and press **Compare**. All of them are asked at the same moment, twice a second, for
    10, 20, 50 or 100 rounds, and the best one is at the top. The score is the average time in ms,
    plus the jitter, plus 10 for every percent of lost answers, so a near server that loses
    answers can come out below a farther one that does not. A server that does not answer pings is
    asked by opening a TCP connection to port 443 or 80, or to the port you add
    (`eu.example.com:27015`). Ports of games that use UDP only cannot be asked this way.
  - **Sockets** - every TCP and UDP socket on this computer, like `netstat -ano`, and no
    session is needed: what is listening, what is connected, its state (LISTEN,
    ESTABLISHED, TIME_WAIT...) and the program that owns it. Use it to see which port your
    application listens on before you impair it, or which program holds a port. The table
    is read when you open the tab and when you press **Refresh**. Tick **Refresh
    automatically** and it reads itself every 1, 2 or 5 seconds, but only while the tab is on
    screen: on another tab, or with the window minimized, nothing is read. A socket that
    appeared since the read before is green for a few seconds, with `new` in the **change**
    column, and one that closed stays for a few seconds, grey, with `closed` and the time,
    so sorting by that column shows the latest changes first. A TIME_WAIT row is what a
    closed connection leaves behind, so it is never new or closed: the connection closed in
    its program's row. A connection that opens and closes between two reads is never shown.
    When one read takes long (tens of thousands of sockets) the table reads less often by
    itself and the status line says so. **Show** narrows the list to the sockets that are
    listening (no other end, every UDP socket included), the connections (an address at the
    other end), or the ones that **opened or closed** since the tab was first read, keeping
    the closed ones. Press **Mark now**, then start or use your program, and that list
    starts again from the click. The **opened** column is when the program opened the
    socket, as Windows records it. Linux does not record it, so there it shows `~` and the
    time of the read that first saw the socket. For
    `svchost.exe` the process column adds the Windows service the socket belongs to, such
    as `svchost.exe (Dnscache)`, when the program runs as administrator. **Save CSV**
    writes the rows on screen to a file (see "CSV exports" below). Search it the way you
    search the connection table (`lport:8080`, `state:listen`, `proc:chrome`, and plain
    text finds a service too), and right-click a row to target its program, leave it alone,
    limit to or block its remote address, reset its connection (as on the Connections
    page), watch a TCP connection in **TCP health** or ping its far end in **Ping**.
    Program names are shown without administrator rights.
  - **TCP health** - what Windows measures for a TCP connection (on Linux, what the kernel
    keeps: see the Linux section): the round-trip time
    (smoothed, newest, lowest and highest, charted for the last minute), the bytes sent
    again, timeouts, duplicate ACKs, the segment size and the bytes sent and received (data
    sent again included). Windows measures a round trip only from data it sent once: when
    the round trip of a connection that is already open suddenly grows by about 200 ms or
    more - as when you start a session on it - Windows sends each piece of data again after
    about 200 ms, before the confirmation can arrive, and measures nothing until the delay
    goes down. The details then say for how long the round trip has not been measured, and
    the connection's row is highlighted. A connection opened while the session runs is
    measured exactly, so start the session first and then open the connection. Put a
    connection on the list from the row menu of **Sockets** or of the Connections page
    (**"Show TCP health"**), up to 20 at a time. A connection stays on the list after it
    ends, with its last numbers, until you press **Stop watching**. The numbers are read
    once a second while the tool is on screen, or all the time with **Keep reading when
    hidden** ticked. Counters count from the moment watching began, and a number in
    brackets is how much one grew since the last read. Watching needs administrator
    rights: Windows counts for a connection only when a program with those rights asks it
    to, and keeps counting until the connection closes. Windows measures a round trip when
    this computer's data is confirmed, in whole milliseconds, so a connection that only
    receives has no measurements and one under a millisecond shows **< 1 ms**.
    **"Copy report"** copies every watched connection in English.
  - **Port check** - can your program use a port? Type one port, a list or a range, the
    way you type ports on the Control page (`8080`, `80, 443`, `9000-9100`), and press
    **Check** (or Enter), or press **All ports** to check every port from 1 to 65535. That
    takes from a few seconds to about a minute. The status line says how far it is, and
    **Stop** ends it early with the ports it reached. Each port is checked for the
    protocols and IP versions ticked (TCP and UDP, IPv4 and IPv6), and marked **Free**,
    **In use** (with the program that holds it and its PID) or **Reserved by Windows** - a
    range Windows set aside, the usual reason a server will not start on a port nothing
    seems to use. The ranges are per protocol, so a port can be free for UDP and not for
    TCP. Ports next to each other with the same result are one row (`49152-49999`), and
    **Hide free ports** hides the rows marked **Free** and keeps every other result,
    **Unknown** included. **Listens on** says where the program that holds a port waits for
    connections: all networks, this computer only, or one network adapter by name - not
    whether a firewall lets anyone in. For each port the tool asks the system on this
    computer's own loopback address and gives the port back at once. Who holds a port
    comes from the same table as **Sockets**. On a Windows that writes every permitted
    connection to its Security log (an audit setting some organisations turn on), the check
    adds an entry there for each port, protocol and IP version it checks, so the tool asks
    before a check that would add thousands of entries: as administrator when it sees that
    setting on, and without administrator rights always, because it cannot see the setting
    then. Right-click a row to
    target the program that holds the port or leave it alone. **Save CSV** writes the
    rows on screen to a file (see "CSV exports" below).
  - **Adapters** - every network adapter on this computer and the settings a test depends
    on, the kind `ipconfig /all` prints (on Linux, `ip addr` and `ip route`). The adapter
    your internet traffic leaves through is at the top, then the ones that are up. Choose
    one to see its addresses with their prefixes, the
    gateway, the DNS servers, DHCP, the MAC address, the MTU and the link speed. A note
    warns when another device uses the same address. The list is read when you open the tab
    and when you press **Refresh**. Right-click a gateway or a DNS server to put its address
    into the destination IP field on the Control page (the port there stays). The first
    row, **Proxy**, shows whether programs go through a proxy: this account's settings
    (automatic detection, a setup script, a proxy server and what goes around it), the
    proxy Windows services use (WinHTTP) and the `HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`
    and `NO_PROXY` variables. A program that uses a proxy connects to the proxy, not to
    your target - right-click the proxy server to limit the impairments to its address.
    A proxy given as a name is not looked up, and passwords in an address are hidden.
    **"Copy report"** copies every adapter and the proxy settings in English - the text
    contains this computer's addresses and MAC addresses. Right-click an adapter in the
    list to copy only that one, in the same words.
  - **Filter tester** - pick a field from the Control page (target process, destination
    IP or port, blocked IP or port), type an expression and a value, and see at once whether
    they match. It also shows which part of the expression selected the value, which `!` part
    excluded it, and how the program reads what you typed. A value that is not an address, a
    port or a PID is reported as that, not as "does not match". **"Use in the Control
    field"** puts the expression into that field, replacing what is there. What you type
    stays until you close the program, even if you switch the language.
  - **Diagnostics** - why START will not work, without a console. It runs the same checks
    as `--doctor` (administrator rights, the WinDivert driver, leftovers in the temp
    folder...) and marks each one OK, Warning or Problem. **"Clean up the driver"** unloads
    a WinDivert driver that was left loaded (administrator only, never during a session).
    **"Copy environment report"** copies the `--version` line and the `--doctor` output,
    ready to paste into a bug report. The report includes folder paths, and a path can
    contain your Windows user name. Tick **"Add network adapters"** or **"Add proxy
    settings"** to put the adapters or the proxy into the report too - both are off until
    you tick them, because addresses say which network this computer is on.
- At the bottom: **START/STOP**, **Apply changes** and **Load/Save file**, with the log beneath.
  This bar is anchored to the bottom edge - no tab can cover it.

### When changes take effect

**Nothing applies itself.** A preset, profile, LAN mode and a loaded config file **only fill the
form**. They reach a running session only through **"Apply changes"** - the button **highlights**
when the form differs from what the engine is actually doing. The bar under the title tells you
what you are looking at:

| Prefix | Meaning |
|---|---|
| `Preview:` | the app is stopped - this describes what will happen after START. A field with an error is left out, and the bar says so |
| `Active:` | this is exactly what is applied to traffic right now |
| `After "Apply changes":` | you changed the form during a session - it comes after "Active: ...", which still describes what runs, and says what will run once you click "Apply changes" |

The bar holds three lines. A longer text ends with "..." there, and the whole of it shows when
you point at the bar.

While a session runs **two elements are locked** (they unlock on STOP): the **traffic filter**
(applied only at START) and the **language selector** (changing language rebuilds the whole UI).
The STOP button is red - it cannot be confused with START.

A field another setting has taken over is **greyed out together with its label**, with a note
saying which setting took it - "Download"/"Upload" do this when a Schedule is set, because the
throughput then comes from the schedule steps. You can see at a glance what is actually in
effect.

### Keyboard shortcuts

| Shortcut | Action |
|---|---|
| `Ctrl+E` | START / STOP |
| `Ctrl+Enter` | Apply changes |
| `Ctrl+S` / `Ctrl+O` | Save / Load config file |
| `Ctrl+Tab` / `Ctrl+Shift+Tab` | Next / previous tab |
| `Ctrl+,` | Open Settings |
| `Ctrl+T` | Turn the session window on or off (it shows while a session runs) |
| `Ctrl+F` | Search: the field search on Control, the table search on Connections, the socket search on Tools > Sockets |
| `Up` / `Down`, `Page Up` / `Page Down`, `Home` / `End` | In a table: move the selection. With `Shift`, select a range, which can run past one screen. `Ctrl+C` copies the selected rows and `Shift+F10` opens the right-click menu |
| `Enter` / `Tab` / `Escape` | In a question or message window: `Enter` presses the highlighted button (the default one when the window opens), `Tab` moves to the next button, `Escape` closes it, answering "No" or "Cancel" where it asks |

**Changing them.** Settings > Keyboard shortcuts: click a box and press the keys, `Backspace` removes a shortcut. Clearing the log has no shortcut until you give it one. **From a game or another program:** Settings > Shortcuts from any program turns on shortcuts that work while another program is in front - START / STOP, the session window, marking a bug moment (`Alt+Shift+M` on Windows, `Ctrl+Alt+M` on Linux) and three profiles - each with two of `Ctrl`, `Alt` and `Shift` (`Alt+Shift+S` starts and stops on Windows, `Ctrl+Alt+S` on Linux). They are off until you turn them on, because each one is taken away from every other program while Bean Network Tester runs. On Linux with Wayland the desktop decides: turning them on may open a window of its own for adding them, and it may assign another combination than yours - Settings shows the one it assigned. It assigns them only to programs in its applications menu, so turning them on also adds Bean Network Tester there, and turning them off offers to remove it. Ubuntu 24.04 cannot assign them under Wayland.

**Finding a setting.** The box at the top of the Control page searches the settings by name -
type part of a field or section name, or the command-line flag such as `--loss`. Every match is
highlighted and the one you are on is filled in, so the `1 / 4` counter always points at something
you can see. `Enter` goes to the next match, `Shift+Enter` back, `Escape` clears the box. A folded section opens while the search lasts and folds itself back afterwards. Accents are
optional. If what you are after is one of the settings that live in the Settings window, the
search tells you so.

### Field validation

Numeric fields are checked **live, together with their range** (e.g. loss 0-100%, latency
0-600000 ms): a bad field turns red and the reason appears under the section. The same applies to
filter expressions. The same range applies in the CLI - `--loss 250` is now an error, not a silent
clamp to 100%.

## All options explained

**Traffic to modify** - which traffic to capture at all. Options: all traffic, loopback included
(TCP+UDP+ICMP), all traffic except loopback, outbound only, inbound only, TCP only, UDP only, ICMP
only (ping), loopback only (127.0.0.1/::1 - for testing communication between local processes).
Every filter covers **IPv4 and IPv6**. (If ping "does not react", it is almost always because the
chosen filter does not include ICMP.)

**All traffic except loopback** captures everything that goes over the network, so your settings
act on it exactly as with "All traffic", and leaves alone the programs on this computer that talk
to each other - a local development server, a database, a tool that reaches its own background
process over 127.0.0.1 - so they keep working at full speed. A connection to this computer's own network address (its 192.168.x address,
say) is loopback too, on Windows and on Linux, so it is left alone as well - and the "loopback
only" filter catches it.

**When the filter leaves a setting nothing to work on**, the log says so when the settings are
applied, naming the setting and its section. For example: SYN drop with "UDP only" (only TCP has
a SYN), Download with "Outbound only", or a port with "ICMP only" (ping has no ports).

**Loopback traffic counts as upload.** Windows hands over both directions of a conversation
between two programs on this computer as outgoing, whichever filter is chosen. For that traffic
**Download**, the download column of the schedule and **NAT timeout** have no effect, and neither
do the main values when upload has separate values. The **Upload** limit applies to both
directions together, and a target process is affected only in what it sends. With the loopback
filter the program says so when such settings are applied.

> **Note:** port presets ("DNS/HTTP/HTTPS only") do not exist - to narrow by port use the **Port**
> field in "Destination targeting", which understands lists, ranges and exclusions
> (`80,443,8000-8100`, `!53`). Two places deciding about ports, with different semantics, would only
> confuse.

**Traffic filter** is applied at start, so while running it is **locked** - to change it, stop
(STOP), pick another and start again (START).

**LAN mode** - a "LAN mode (local network only, no internet)" checkbox. It rejects traffic to/from
public (internet) addresses and passes the local network: 10.0.0.0/8, 172.16-31.x, 192.168.x,
loopback, link-local and CGNAT. It simulates "LAN works, internet is down" - a test of how the app
behaves without internet access (e.g. no gateway/WAN, a captive portal).

**Internet only** - the mirror of it, an "Internet only (no local network)" checkbox in the same
section. It drops traffic to/from those same local addresses and leaves the internet working, so
you can test an app that talks to an intranet server, a NAS or a printer while the WAN is fine.
Two things it does not do, and both matter:

- **Loopback keeps working.** 127.x and `::1` pass either way, so a local development server, a
  database on your own machine and anything using loopback to talk to itself are untouched. That
  is deliberate: your own machine talking to itself is not "the local network".
- **The router is on the local network.** If your PC asks the router for DNS, name lookups stop
  working with it, and the internet then looks broken even though internet traffic is being let
  through. Use a public resolver while testing this if that gets in the way.

Both checkboxes can be on at once. That is allowed and it cuts everything except loopback - the
program says so in the log when you apply it, and each of the two counters reports its own half.

**Target process** - narrow the effect to chosen apps: process name (e.g. `chrome.exe`), PID, a
comma-separated list, PID range, wildcard or regular expression - see
[Filter syntax](#filter-syntax-process--ip--port). The rest of the machine's traffic stays
untouched. Empty field = all traffic. On Linux a process name has no `.exe` (`chrome`,
`firefox`), and a bare name such as `chrome` finds the program on both systems.

**Speed limit** - maximum throughput separately for download (inbound) and upload (outbound), in
KB/s. 0 = no limit. Ping is small packets, so a speed limit barely changes it - to test the limit
use a file download. A positive value always limits something: an extremely small limit (below
1 B/s) is floored to 1 B/s, it does not silently turn into "no limit".

**Speed unit (Settings window)** - whether the Statistics page, the chart and the readout next to
these two fields show throughput in `KB/s`, `Mbit/s` or `MB/s`. It changes what you READ, never
what you type: the limits themselves stay in KB/s, because that is the number a saved
configuration file, the throughput schedule, the shipped scenarios, `--down`/`--up` and the NDJSON
output all carry. Pick a unit and a grey `(= 8.39 Mbit/s)` appears beside the field, so you can
type the number the tool wants while reading the number your link is sold in.

> **`K` here is 1024, and a megabit is a decimal million** - the two conventions do not cancel out,
> so 1024 KB/s is **8.39 Mbit/s**, not 8. That is the honest conversion, not a rounding error: a
> byte is 8 bits, `1024 x 1024 x 8 = 8 388 608` bits per second, and megabit means 10^6 bits
> everywhere a link is sold. Divide by 8.39, not by 8, when you want a limit to match an
> advertised speed.

**Buffer** - the capacity of the link buffer for a speed limit, in milliseconds (0 = unlimited
buffer). It sets how much queueing delay may build up on a rate-limited link before it starts
dropping the excess (bufferbloat). Without this buffer the token bucket could "run away" tens of
seconds into the future: packets carried extreme delay, and raising the limit mid-session (e.g. a
"link recovers" schedule step) had no effect, because the backlog swallowed every faster step. With
an `N` ms buffer the delay is bounded to ~`N` ms, the excess goes as "Rate-limit drop" (a separate
counter, not "Loss" nor "Queue overflow"), and after raising the limit throughput recovers within
~`N` ms. Default 1000 ms. Active only with a download/upload limit or a schedule set. The time in
the buffer comes on top of *Latency*, as on a real link: with 200 ms of latency and a full 150 ms
buffer a packet arrives after about 350 ms.

**Latency (ping) and packet order** - *Latency*: how many ms to add to every packet. *Jitter*:
random variation of the delay (+/- ms), which makes ping jump and reorders packets. Three things
worth knowing:

(0) **Ping rises by about twice the latency you set.** The delay is added to every packet, and with
the default two-way traffic filter that is both the request and the reply - so `--latency 100`
shows up as roughly +200 ms of ping (measured: `--latency 200` took a loopback ping from under
1 ms to ~408 ms). Pick half the ping you want. Jitter does **not** double the same way: each packet
draws its own value, so the wobble grows by about 1.4x, reaching 2x only at the extremes. The
built-in presets are dialled this way - `Satellite (geostationary)` carries 340 ms and delivers the
~680 ms ping a real geostationary link has.

(1) jitter adds an independent random delay to each packet, so packets can overtake one
another in the queue - jitter inherently **reorders packets** (a real network does the same).
(2) Negative swings are clipped to zero, so when jitter is **larger than latency** the average
added delay rises above latency itself (e.g. latency 0, jitter 50 ms gives ~half the packets with
no delay and a mean of ~12 ms, not 0). When latency is larger than jitter the effect is negligible.

*Latency spike* lives in the same section, because a spike is latency too - an occasional large
one. With the given probability it appends extra delay (ms) to a **single packet**, which is how
momentary "lag" actually arrives. The chance is per packet and applies **in each direction**, so a
round trip hits it about twice as often as the number suggests.

**Testing out-of-order delivery** - this is what the spike pair is for, and it is the reason the
section is called "Latency (ping) and packet order". A spiked packet arrives after packets that
were sent later than it, so *Spike chance* and *Spike size* reorder traffic **without** smearing
every other packet's delay the way jitter does - which matters when the thing under test is a UDP
protocol that has to survive reordering on its own: a game, QUIC, telemetry, voice. Set a spike
size larger than the gap between your packets, or nothing will overtake anything.

Whether that actually happened is a separate question from whether it was configured, so the tool
counts it: **Reordered** on the Statistics page (and `packets_reordered` in the stats CSV). 0 with a
spike set means your traffic was too sparse for any packet to overtake another - not that the
setting was ignored. The count is per direction, so two busy connections can overtake each other
without either end seeing anything out of order.

**Impairments** - *Loss*: percentage of packets vanishing without a trace (5% is already a
clearly failing network). *Corruption*: percentage of packets with a flipped data bit - it affects
**only payload-bearing packets**. Packets with no data (e.g. pure ACK, SYN) have nothing to flip,
so they pass untouched and are **not counted as corrupted**. *Duplication*: percentage of packets
sent twice.

**Losses in a row (burst)** - real links rarely lose packets one at a time. A microwave oven, a
lift or a switch between transmitters takes the connection away for a moment, and everything sent
in that moment is gone. This field says how many packets are lost in a row **on average**, while
*Loss* still decides how much is lost in total. It matters more than it looks: 5% spread out is
something most connections absorb, while the same 5% in runs of twenty stalls a transfer, breaks a
live connection and sends an application down its reconnect path. Set 0 to spread the loss evenly,
which is what the tool did before this setting existed.

Two limits worth knowing, and the log states both when you apply the settings. A very high loss
cannot arrive in very short runs, because runs that short leave too little room between them, so
the run says what it will really deliver. And a long run length puts the runs far apart, so a short
session may not see one at all. Each direction gets its own runs, so a run of twenty means twenty
in a row in that direction, and with Asymmetry on the log states both limits for the upload too.
At 100% loss every packet is lost, so the run length changes nothing.

**Link outages (flapping)** - cyclic total loss of traffic: every *Period* seconds the link is dead
for the given percentage of the time. Simulates a flickering connection. This is **not** the same as
losses in a row: flapping is a fixed cycle you can predict, the runs above are random and short in
the middle of otherwise normal traffic.

Tick **Hold packets during an outage and deliver them when it ends** and an outage stops
dropping: packets that arrive during it wait, and leave when it ends, in the order they came. That
is what a Wi-Fi handover, or a radio that sleeps to save power, looks like to a program: nothing
is lost, everything is late, and then it all arrives at once.
- Latency and jitter are added after the wait, not hidden inside it.
- A speed limit carries the burst at the link's rate, and its buffer drops what does not fit, as
  a real link does after a stall. Set one to spread the burst out.
- With *Downtime percent* at 100 the link delivers only in bursts, once per period.
- One outage holds at most 10,000 packets. The rest of that outage is dropped and counted as
  "Link outage", and the log says so when the session stops. The limit keeps a held burst from
  filling the queue that also carries the traffic you did not aim at.
- A large burst takes a moment to send, and while it leaves, the other traffic this tool
  captured waits behind it, once, when the outage ends. Measured on one PC: about 45 ms behind
  1,000 held packets, about 0.2 s behind 5,000 and about 0.5 s behind 10,000.
- Pressing STOP drops what is still waiting.
- The Statistics page counts held packets as "Delayed by outage". It is a total that only grows.
  "Queued" shows how many are waiting right now, and falls back when an outage ends.

**Advanced (NAT / connections):**
- *Destination targeting* - impair only traffic to/from chosen servers. Both fields accept
  lists, ranges, CIDR, wildcards, comparisons, exclusions and regular expressions - see
  [Filter syntax](#filter-syntax-process--ip--port). E.g. IP `10.0.0.1-10.0.0.50,!10.0.0.7`, port
  `80,443,8000-8100`. Empty = any.
- *Dropped TCP SYN* - percentage of dropped connection-opening packets. Simulates a connection
  that will not establish (retry testing) - useful for tests from behind NAT.
- *Max size (MTU)* - drop packets larger than N bytes. Reproduces an "MTU black hole" from
  tunnels/VPN/behind NAT (small ones pass, large ones vanish). 0 = disabled.
- *NAT timeout* - if a connection is silent for more than N seconds, the next inbound packet is
  dropped (the mapping "disappears"). A keep-alive test. 0 = disabled.
- *Let in only answers to what this computer sent (NAT filtering)* - drops what comes in
  uninvited, the way a home router does: UDP gets in only from an address and port this computer
  sent to first, from the same port, and a TCP connection only if this computer tried to open it.
  Answers and connections already open pass, and so do loopback and DHCP. For testing whether a
  peer-to-peer call or a multiplayer game still connects when the other side cannot start the
  conversation. *Let in any port of an address this computer sent to* lets every port of that
  address answer, as some routers do. Aim it at the computer you test with (*Destination
  targeting*): without one it also stops every other computer that tries to reach this one first.
  Counted as "NAT filtered".
- *TCP reset (RST)* - percentage of connections abruptly torn with an RST packet. Forces
  reconnects. **TCP only** (RST is a TCP concept, UDP cannot be "torn" - use loss or link flapping).
  The **Reset TCP now** button resets all active TCP connections for ~3 s.
- *Schedule* - throughput that changes over time: `time:download:upload` in KB/s, comma-separated.
  E.g. `2:100:0, 2:500:0` = 2 s at 100 KB/s, then 2 s at 500, in a loop. When the schedule is
  non-empty it **overrides** the fixed "Download/Upload" fields - the GUI greys them out and says
  so explicitly. A step's time is more than 0 and at most 86400 s, and each speed is from 0 (no
  limit) to 10000000 KB/s, like the fixed fields. A step outside that is refused and named.

**Call targeting (ICE)** - three switches that aim the impairments at one part of the calls that
use ICE (WebRTC and similar). With any of them ticked, only the ticked parts are impaired and the
rest of the traffic is left alone, blocking and LAN mode included. With all three off, everything
is impaired as usual. Each one reads the packet itself, sent straight or carried by a TURN relay.
The packet does not say which program sent it, so STUN and TURN from a program that is not in a
call count too, for example a game asking a STUN server for its public address. Set the target
process to keep to one program:
- *Checks (STUN)* - STUN messages: the connectivity checks ICE uses to find and keep a path, the
  consent checks a call sends every few seconds, keepalives and questions to a STUN server. With
  them lost a call cannot connect, and a call already going has to stop sending 30 seconds after
  its consent last got an answer (RFC 7675).
- *TURN control* - the messages that get and keep a relay: Allocate, Refresh, CreatePermission
  and ChannelBind, not what the relay carries. Lost from the start, they leave a call with no
  relay even when STUN to the same server works. Lost during a call through a relay, it stops
  passing data within about 5 minutes, when its permission runs out (RFC 8656).
- *Media* - what a call carries once it is connected: the DTLS handshake, audio and video (RTP)
  and data channels. At 100% loss a call already going still looks connected, because its checks
  get answers, and its picture freezes. A call that starts during that loss never finishes its
  DTLS handshake, so its media never starts. With some loss or delay it tests the jitter buffer
  and leaves the consent alone.

Media counts only on a connection that has carried STUN, so QUIC, VPNs on DTLS and other UDP that
happens to look like media are left alone. A call that was already going when the session started
counts from its next consent check, a few seconds later. The switches combine with the target
process and the destination: a packet has to match all of them. Not recognised, and so never
reached by these switches: a call without ICE (plain SIP and RTP), ICE over TCP, a relay reached
over TCP or TLS, and IP fragments. Aim at those by their address or port. `--simulate` makes no
call traffic, so nothing in it is part of a call.

While no packet of a ticked part has matched the targeting, the card says so in red: such a
session impairs nothing. The target process and the destination count too, so a call they leave
out never matches. At the end of a command-line run, a targeting that caught nothing is called out, and the
`In scope` line says how many of the captured packets it reached.

**Payload size targeting** - two fields that aim the impairments at packets by how many bytes of
data they carry (the payload: what is left after the IP and UDP or TCP headers), one for UDP and
one for TCP. Both take the [filter syntax](#filter-syntax-process--ip--port): `64-1472` is a range,
`!0` is everything except empty packets, `0, 64-1472` is a list. Fill in one field and only that
protocol's matching packets are impaired, while the other protocol is left alone. Fill in both and
each packet is checked against the field of its own protocol. With both empty there is no such
filter.
- UDP `64-1472` - impair a game's or a call's data and leave its small keepalives alone.
- TCP `!0` - impair the segments that carry data and leave bare acknowledgements alone. TCP `0`
  does the opposite.
- UDP `>=0` - impair all UDP and no TCP. Unlike the traffic filter, this can change with
  "Apply changes" in the middle of a session.

It combines with the target process, the destination and call targeting: a packet has to pass
every one that is set. Packets whose size cannot be read are never impaired: ICMP, IP fragments
and IPv6 behind an extension header. `--simulate` makes packets with no real headers, so nothing
in it matches. A size filter alone does not count as narrowing a session: `>=0` still reaches
every UDP packet on the computer, so the warning about impairing all traffic stays. At the end of
a command-line run, a size filter that caught nothing is called out by name.

The size is the one this computer's network stack hands over, and that differs between systems:
- **Windows** - the size the application sent. TCP arrives one segment at a time (up to 1460
  bytes on an ordinary network), and a UDP datagram larger than the MTU is seen whole, in both
  directions.
- **Linux** - TCP is handed over in pieces much larger than one segment, because
  the kernel splits and merges segments below the point where this tool captures. Use the TCP
  field there to tell data from bare acknowledgements (`0`, `!0`), not to pick out segment
  sizes. A UDP datagram larger than the MTU is seen as fragments, and fragments are left alone.

**Session:**
- *Run time* - after this time (seconds, or for example `30m`, `1h30m` or `1:30:00`) the program
  **stops itself** (exactly as if you clicked STOP): impairment disappears, the driver is released. `0` = runs until STOP (the previous, default
  behaviour). The CLI equivalent is `--duration`. Like the traffic filter, it is taken into account
  **only at START** ("Apply changes" does not touch it). The value is saved in the config file and
  in the reproduction command.

**Reproducibility & scenario:**
- *Seed* - set any number so every run randomises the same way (a bug becomes reproducible). Empty =
  different every time. Taken **only at START**, so it is locked while a session runs.
- *Scenario* - a JSON file that changes settings in real time (e.g. after 10 s add ping, after 20 s
  tear down). "Loop" replays it endlessly. Examples in `scenarios/` (cafe Wi-Fi, mobile LTE->3G,
  congested VPN, failing DNS, overloaded game server, upload dropped midway, blocked backend/API).
  "Load scenario...", "Clear" and "Loop" act at START, so they are locked while a session runs.
  "Apply changes" during a scenario works: see [Scenario file format](#scenario-file-format).
- *Path ladder...* - writes a scenario for testing calls: it blocks the ways a call takes through
  the network one at a time and then opens them again. See
  [A path ladder for calls](#a-path-ladder-for-calls).

**Profiles** - ready presets **sorted from best (top) to worst (bottom)**: Perfect network,
Good WiFi, 5G network, Home DSL (VDSL), LTE / 4G, Satellite (low orbit),
Distant server (another continent), Weak WiFi, Cafe (crowded WiFi), Congested home link
(bufferbloat), Train / metro (tunnels), 3G network, Foreign roaming, Satellite (geostationary),
In-flight Wi-Fi, 56k modem, Terrible network - plus your own (saved under a name). The program
**always starts on "Perfect network"** (nothing is impaired until you set something). Built-in
presets cannot be deleted - the "Delete" button is disabled for them.

The wireless ones also lose **in runs** rather than one packet at a time, because that is what a
radio link does: fading, interference and handovers take the channel away for a stretch. The
wired ones (DSL, 56k modem) keep their loss evenly spread, because there the loss is a full queue
rather than a radio going away.

Their numbers come from published measurements wherever measurements exist (Ookla® Speedtest®
medians for satellite and mobile, peer-reviewed studies for Starlink's 15-second reconfiguration,
for in-flight Wi-Fi and for how many Wi-Fi packets are lost in a row). Every figure is attributed in the comment block at the top of
`beantester/presets.py`, with the authors, the venue and a DOI, so you can check it rather than
trust it. Where no such figure exists - "weak Wi-Fi" is not a measurable quantity - the comment
next to the value says so instead of inventing a source. A few of them are worth a sentence:

- **Satellite (low orbit)** - modelled on Starlink. Its steady state is good (about 40 ms of ping,
  100 Mbit/s). What makes it distinctive is the reconfiguration every 15 seconds, which briefly
  stops transmission and shows up as an occasional latency spike rather than as loss.
- **Distant server (another continent)** - a fast link with nothing broken, just far away
  (~120 ms of ping). This is the one that exposes chatty protocols and code that assumes the server
  is next door.
- **Congested home link (bufferbloat)** - idle it looks fine (20 ms of ping). The impairment is the
  queue. ⚠️ **It only bites once your application actually saturates the link**, because the buffer
  is part of the speed limiter: send a trickle of test traffic and you will see a plain
  8 Mbit/s down, 1 Mbit/s up link and nothing else. Saturate the 1 Mbit/s upload and watch ping
  climb towards two seconds - the "the video call dies when somebody starts a backup" case.
- **Train / metro (tunnels)** - the only preset that takes the link fully down for seconds at a time
  (3 s out of every 30), so the application has to **reconnect**, not merely slow down.
- **In-flight Wi-Fi** - the classic satellite kind: ~750 ms of ping and 7% loss, which is the
  measured median, not a worst case. Aircraft with newer low-orbit equipment behave like
  "Satellite (low orbit)" instead.

A profile stores **what the link is like**: loss, how much of it arrives in a row, corruption,
duplication, latency, jitter, latency
spikes, link outages (flapping, and whether they hold packets), the speed limits and the buffer. Everything else - the target, the
destination, blocking, RST, MTU, NAT expiry, the schedule, the seed - stays out of it. Saving a
profile warns you about the ones you currently have switched on. Use **"Save file..."** for the
complete configuration. Picking a profile or a preset sets **all** of those fields at once,
including the ones a given preset does not mention - those go back to their default, so
"Perfect network" really means perfect. Once you change one of those fields, the list shows the
profile's name with **(changed)** after it. Saving under the name of a profile you already have asks
before it replaces it, and **Delete** asks before it removes one - neither can be undone, so Enter
answers No. Profiles saved by an earlier version load unchanged.

In the CLI (`--preset`) a preset can be given by its **canonical id** or a **name in any UI
language** (case- and Polish-diacritic-insensitive - `"Perfect network"` works too). Ids:
`presets.perfect`, `presets.good_wifi`, `presets.5g`, `presets.dsl`, `presets.lte`, `presets.leo`,
`presets.distant`, `presets.weak_wifi`, `presets.cafe`, `presets.bufferbloat`, `presets.metro`,
`presets.3g`, `presets.roaming`, `presets.satellite`, `presets.inflight`, `presets.modem56k`,
`presets.terrible`.

## Filter syntax (process / IP / port)

Three fields - **Target process**, **IP** and **port** (in "Destination targeting") - speak the same
mini-language. The same syntax will be used in every future filtering field the tool grows. It
works identically in the GUI and the CLI (`--target`, `--dst-ip`, `--dst-port`).

### Building blocks

| Notation | Meaning | Example |
|---|---|---|
| `a,b,c` | **list** - any of the values matches | `80,443` |
| `a-b` | **range**, both ends **inclusive** | `8000-8100`, `10.0.0.1-10.0.0.50` |
| `>` `<` `>=` `<=` | **comparison** (numeric, for IP by address value) | `>1024`, `<=80`, `>10.0.0.5` |
| `!` | **exclusion** - "different from" | `!53` |
| `*` `?` | **wildcard** (`*` = any run, `?` = one character) | `chrome*`, `192.168.1.*` |
| `re:` | **regular expression** (Python `re`, case-insensitive) | `re:^chrome\.exe$` |
| `x.x.x.x/n` | **CIDR** (IP field only) | `192.168.1.0/24`, `2001:db8::/32` |

An empty field = **everything** (no filtering). Spaces around commas and terms are ignored.

### How terms combine

```
matches = (no positive terms OR any positive term matches) AND no "!" term matches
```

In other words: **positives add up (OR), exclusions subtract (AND NOT)**. Term order does not
matter - `80,!53` means exactly the same as `!53,80`.

| Entry | Means |
|---|---|
| *(empty)* | everything |
| `443` | port 443 only |
| `80,443` | 80 **or** 443 only |
| `!53` | **everything except** 53 (there is no positive term) |
| `!53,!443` | everything except 53 and 443 |
| `1000-2000,!1500` | 1000-2000 but without 1500 |
| `>1024,!3389` | everything above 1024 but not 3389 |
| `80,443,8000-8100,>9000,!8080` | 80, 443, 8000-8100 and everything above 9000 - except 8080 |

### The "Target process" field

A term can be a **name** or a **PID** - you can mix them in one field.

* A **name** (without `*` and without `re:`) works as a **case-insensitive substring**: `chrome`
  catches `chrome.exe` **and** `chromedriver.exe`. (It has always worked this way - kept on purpose
  so old configs and profiles still work.)
* A **PID** - a bare number (`12345`), a range (`1000-2000`) or a comparison (`>1000`).
* **Wildcard** and **`re:`** match the process **name**.
* Comparisons `>` `<` `>=` `<=` only make sense for a **PID** (numbers). `>chrome` is an **error** -
  the tool says so explicitly instead of silently matching nothing.

```
chrome.exe                     all processes with "chrome.exe" in the name
chrome, !chromedriver          chrome but NOT chromedriver
chrome.exe, firefox.exe        two apps at once
12345                          a specific PID
12345, 6789                    two PIDs
1000-2000                      all processes with a PID in that range
>1000                          all processes with a PID > 1000
firefox*                       a name starting with "firefox"
re:^(chrome|firefox)\.exe$      exactly chrome.exe or firefox.exe
firefox, 12345                 a name and a PID in one field
```

All matching processes contribute their local ports - targeting covers the **union** of their
ports. The port set is kept current during the session from the system's socket events, so newly
opened connections of the process are caught as they open (on Linux and in a simulation the tool
re-scans the socket table a few times a second instead).

**What "its local ports" means in practice.** A packet carries addresses and ports, never a program
name, so the tool cannot match on "Chrome" directly. It looks up which **local** ports the process
owns and matches every packet on its local port.

This is why `443` never shows up here. When Chrome loads a page, `443` is the **server's** port -
Chrome's own end of that connection is a temporary port like `15597`, and that number belongs to
one process at a time, so its traffic is caught exactly.

A few ports work differently. mDNS (5353), SSDP (1900) and DHCP (67/68) are held by several
programs at once, because that is how programs find devices on your network. There the port number
no longer says whose traffic it is, so it is all or nothing: either everything on that port is
impaired or nothing on it is. The log says so when it happens and names which of the two applies.
Ordinary traffic is not affected.

### The "IP" field

**IPv4 and IPv6** are supported. A rule never matches an address from the other family - an IPv4
rule will not catch an IPv6 address and vice versa (you can safely mix them in one field).

```
1.2.3.4                        one address
1.2.3.4, 8.8.8.8               two addresses
10.0.0.1-10.0.0.50             a range (both ends inclusive)
10.0.0.1-10.0.0.50, !10.0.0.7  a range with a hole
192.168.1.0/24                 a whole subnet (CIDR)
192.168.1.*                    the same via wildcard
!8.8.8.8                       everything except 8.8.8.8
>10.0.0.5                      addresses "greater" than 10.0.0.5
2001:db8::/32                  an IPv6 subnet
2001:db8::1-2001:db8::ff       an IPv6 range
10.0.0.0/8, 2001:db8::/32      IPv4 and IPv6 in one field
re:^10\.                        anything starting with 10.
```

Address notation does not matter: `2001:0db8:0000:0000:0000:0000:0000:0001` and `2001:db8::1` are
the same address to the tool.

### The "port" field

```
443                            one port
80,443                         a list
8000-8100                      a range (both ends inclusive)
>1024                          high ports
<=1024                         privileged ports
!53                            everything except DNS
80,443,8000-8100,!8080         a mix
```

The allowed range is **0-65535**. `99999` is an error, not a silent skip.

### Regular expressions (`re:`)

The `re:` prefix is **mandatory** - without it a term is a plain value. That way `chrome.exe` is a
file name (a dot is a dot), not a regex pattern.

| Pattern | Catches |
|---|---|
| `re:^chrome` | names starting with `chrome` |
| `re:^chrome\.exe$` | **exactly** `chrome.exe` (not `chromedriver.exe`) |
| `re:^(chrome\|firefox)\.exe$` | exactly `chrome.exe` or `firefox.exe` |
| `re:(node\|python)` | names containing `node` or `python` |
| `re:^\d+$` | (in a port/PID field) a bare number |
| `re:^10\.` | (in an IP field) addresses starting with `10.` |
| `!re:^chrome` | **everything except** names starting with `chrome` |

Patterns are **case-insensitive** and look for a match anywhere (`re.search`) - if you want a
start-to-end match, use `^` and `$`.

**A comma inside a regex must be escaped with a backslash** (`\,`), because a comma separates terms:

```
re:^ch.{1\,8}e\.exe$          correct - {1,8} with a backslash before the comma
re:^ch.{1,8}e\.exe$           WRONG - it is split into "re:^ch.{1" and "8}e\.exe$"
```

Both halves are valid patterns, so nothing warns you: the field quietly matches something else.

### Cases that trip people up

* **`chrome` also catches `chromedriver`, but `chrome.exe` does not.** A bare name is a *substring*:
  the text "chrome" appears in `chromedriver.exe`, but the text "chrome.exe" does not (there it is
  `chrome` + `driver.exe`). So `chrome.exe` -> only `chrome.exe`. `chrome` -> `chrome.exe`
  **and** `chromedriver.exe`.
* **`chrome*` is broader than it looks.** The star is "any run", so `chrome*` catches
  `chromedriver.exe` exactly like `chrome`. Want exactly one app? Use `re:^chrome\.exe$` or add an
  exclusion: `chrome, !chromedriver`.
* **`8*` in a port field is a wildcard on the number's text**, so it catches `8`, `80`, `8080` and
  `8443` - but **not** `443`. You almost always meant a range: `8000-8999`. Use port wildcards
  deliberately.
* **`80,443,!8080` is just `80,443`.** An exclusion that cuts nothing is not an error - it is simply
  useless.
* **`!53` also covers traffic with no port** (e.g. ICMP/ping). "Everything except 53" literally
  means "everything that is not port 53", and an ICMP packet is not port 53. If you want only
  TCP/UDP, narrow the **Traffic filter**.
* **`80,!` is an error**: a `!` needs something after it. An empty place between two commas is
  skipped, so `80,,443` reads as `80,443`. An empty **whole field** means "everything".
* **IP and port combine with AND.** `IP=10.0.0.0/8` + `port=443` means "traffic to the 10.x network
  **and at the same time** on port 443". Want "either/or"? Leave the other field empty and do two
  runs.
* **`>chrome` is an error.** Comparisons work on numbers (PID), not names.
* **`2000-1000` is an error** (reversed range), not an empty set.
* **A wildcard is not a regex.** In `chrome*` the star means "any run". In `re:chrome*` it means
  "the letter `e` repeated 0+ times". If you write `re:`, you write a regex.
* **A repeat inside a repeat is refused as too slow**, for example `re:^(\w+)+$` or
  `re:^([0-9:]+)+$`. Such a pattern can take seconds on a single name or address that almost
  matches, and an address is checked on every packet. Write the repeat once: `re:^\w+$`.

Every syntax error is reported **immediately**: in the GUI the field turns red with the reason
beneath it (in the UI language), and the CLI ends with a readable `error: ...` - never a silent
"nothing works".

## Statistics (what the counters mean)

The throughput chart has a Y axis with values (KB/s), a grid, a "nicely" rounded scale and current
down/up readouts in the corner. Download/Upload (KB/s live), Packets (how many passed), Queued
(waiting - grows with delay/limit), Lost, Loss runs (how many RUNS that loss arrived
in - see "Losses in a row"), Corrupted, Duplicated, Queue overflow (dropped when the
tool is overloaded), Dropped at stop (were still queued when STOP was pressed), Send failed (the
tool captured them but could not put them back on the wire - the connection went down, or the driver
refused), Rate-limit drop (dropped by a full speed-limit buffer - counted separately from
loss and from "Queue overflow"), SYN dropped, MTU dropped, NAT expired, NAT filtered, RST reset,
LAN: internet cut, Local network cut, RST sent.

**Copying the figures.** Right-click any value on "Live" or "Session" to copy that value, or the
whole tab. Each panel also has a button - "Copy counters" under the grid, "Copy session details"
beside the repro buttons - which copies every row exactly as it reads on screen, captions and
units included. Handy for a bug report: the session panel carries the computer name, its
addresses, the seed and what the capture covered.

The last three of those - "Queue overflow", "Dropped at stop" and "Send failed" - are the tool
losing your packets rather than the link you asked it to simulate. They are counted, they keep the
seen/delivered/dropped arithmetic honest, and they are deliberately **not** part of
"Effective loss". Any of them being non-zero means part of the loss you are measuring is ours.

### Reproducing a bug (the "Session" panel)

Designed so that after a bug you can recreate exactly the same conditions:

- **Seed (effective)** - even if you leave the Seed field empty, the program draws and remembers a
  concrete seed. Type it into the Seed field later and run again to get the same draws.
- **Repeatable flapping** - the link-outage pattern is measured from the session start, so with the
  same settings it repeats identically between runs (it does not depend on the system clock).
- **What the seed reproduces** - the seed reproduces the engine's **decisions** (which packets get
  dropped, corrupted, duplicated, by how much delayed), not the **packet count**. The traffic that
  crosses the link depends on what your apps and system do at that moment, so two runs with the same
  seed give the same *proportions* (e.g. 15.8% loss in both) but not identical counters to the
  packet. For CI comparisons use rates (%), not raw packet counts.
- **Start / Duration / Effective loss / Queue peak / Down-up peak** - a quick picture of the run.
- **What "Effective loss" counts** - the share of the traffic you aimed at that **this tool**
  broke, across **every** impairment: the configured Loss plus rate-limit drops, blocking, LAN cut,
  local-network cut, link outages, connection resets, SYN drops, MTU drops, NAT expiry and NAT filtering. With a target set, only
  the target's traffic counts, so other applications cannot dilute it. Packets the **tool** threw
  away are deliberately excluded - "Queue overflow", "Dropped at stop" and "Send failed" are its
  own failures, not the link's, and they have their own counters. The report's `effective_loss_pct` is the same
  number, next to `packets_in_scope`.
- **Driver queue wait (peak)** - the longest a packet had **already** been waiting inside WinDivert
  when this tool received it. It is measured, not estimated: the driver stamps every packet with a
  capture time, and the tool samples that 20 times a second. On an idle machine it is a fraction of
  a millisecond (measured here: 0.05-0.16 ms). If it grows, the tool is adding delay that shows up
  in no other counter, because it happens in the driver's queue ahead of its own - and once it
  reaches 50 ms it says so in the log and the event list. Blank on `--simulate`, which has no driver.
- **It measures this machine, not the internet.** The tool sees packets crossing this computer's
  network stack, so a packet lost out on the network - the reply that never came back - never
  arrives here and nothing here can count it. A clean 30-packet ping that loses one reply shows
  **59** packets on the connection row and **zero** drops, and both numbers are right: 30 requests
  went out, 29 replies came back, and the tool broke none of them. End-to-end loss is what your
  application's own figures (or `ping`'s "Lost") are for.
- **Data used** - Downloaded (MB) / Uploaded (MB) / Total (MB) cumulatively from start plus the
  session's average throughput. You know at once how much data the app used. (The report also has
  "attempted MB" - how much the app wanted to send before loss/limits are subtracted.)
- **Event log** with timestamps: start, setting changes, scenario steps, tear-downs, and your bug
  markers - with **sorting** on a column-header click.
- **Mark bug moment** - click exactly when you see the bug. It inserts a timestamped marker
  into the log.
- **Save repro report** - a single JSON file with the lot: seed, all settings, counters,
  metrics, event log, connections and a **ready CLI command** that recreates the conditions.
  It also records **the WinDivert queue the session ran behind** (`session.driver_queue`: length,
  time and size). That is the driver's own buffer, ahead of this tool's, and the three values are
  ceilings, not a fixed delay: while the tool keeps up, packets barely wait in it (see **Driver
  queue wait (peak)** above). It fills only when the tool falls behind. Then packets wait longer,
  and once it is full the driver drops them before this tool sees them. A smaller queue would not
  remove that wait, it would turn it into lost packets that no counter can show, so the tool
  leaves the driver's own settings alone. A report from a machine you do not have in front of you
  says which queue produced its numbers. The same three values go into the log at START.
- **Copy CLI command** - straight to the clipboard: `BeanNetworkTester.exe --seed ... --loss ...
  --duration ...` (the command adapts to the build: from the repository you get
  `python bean_network_tester.py ...`, and on Linux the way this README starts it,
  `sudo .venv/bin/python -B bean_network_tester.py ...`, with no `sudo` and no `-B` for
  `--simulate`. A virtual environment outside the checkout is named from `~`, and any other
  interpreter as `python3`, so the command carries no path from your machine).
- **What the report and the command describe** - the last session, not the form: the settings
  START gave it, updated by every "Apply changes", with its seed and its scenario
  (`--scenario`, plus `--loop` if it looped). A change you typed but did not apply is left out,
  and so is a profile loaded after STOP. During a scenario, "Apply changes" becomes the base its
  later steps build on, so the command takes those settings too. A scenario that
  ships with the program is named from the program's folder (`scenarios\...` from the sources,
  `_internal\scenarios\...` next to the `.exe`), and the command finds it from any folder you
  run it in. Any other file is named by the path you picked.
  Before the first session, **Copy CLI command** copies the settings in the form.

## Configuration file

The "Save/Load file" buttons write all settings to JSON. The same file works in the CLI via
`--config`. Precedence order: defaults < file < preset < flags.

Every value is checked for its kind when the file is read, and a scenario step is checked the
same way. A switch (`lan_mode`, `internet_only`, `narrow_filter`...) is `true` or `false`, or `1`
or `0`. The text `"false"` is refused, not read as "on". `filter` is one of the `--filter`
choices, and `seed` is a whole number (`-1` for a random one). A value of the wrong kind stops
the CLI with code `3` and names the setting. The window shows the same message and leaves the
form as it was.

## Command-line mode (CLI)

The CLI runs **from the same `BeanNetworkTester.exe`** as the GUI: launching it with any argument
starts the text mode (no window, no tkinter), and with no arguments - the GUI. Messages and `--help`
are always in English.

```bat
:: GUI
BeanNetworkTester.exe

:: CLI (from the same exe)
BeanNetworkTester.exe --loss 5 --latency 100 --down 1024 --target chrome.exe
BeanNetworkTester.exe --preset "3G network" --duration 60
```

> Working from the repository (no build)? Everywhere replace `BeanNetworkTester.exe` with
> `python bean_network_tester.py` - all flags and exit codes are identical.

### Exit codes (the CI/CD contract)

Every way of ending has its own code - a pipeline does not need to parse text:

| Code | Name | When |
|---|---|---|
| `0` | ok | the session ran and every check passed |
| `1` | runtime | could not start (no `pydivert`, driver, engine failure) |
| `2` | usage | bad command line (unknown flag, wrong type) - argparse's code |
| `3` | config | invalid settings: expression, schedule, range, preset, config file |
| `4` | scenario | the scenario file is missing or malformed |
| `5` | io | an artifact could not be written (repro report, saved config) |
| `6` | assertion | the run succeeded but `--min-packets` / `--fail-on-no-traffic` did not pass |
| `7` | permission | administrator rights (Windows), or root or CAP_BPF, CAP_PERFMON, CAP_NET_ADMIN and CAP_NET_RAW (Linux), are required and missing |
| `130` | interrupted | Ctrl+C (SIGINT) |
| `143` | terminated | SIGTERM (job cancellation, `docker stop`), Ctrl+Break, or closing the console window |

`BeanNetworkTester.exe --help` prints the same codes.

### Output: logs on stderr, data on stdout

- **stderr** - the human log, prefixed `[bean]` (start, seed, errors, stop reason),
- **stdout** - data: report lines, and with `--format json` **NDJSON** (one JSON object per line:
  a `start` object once the capture is running, successive `sample` objects, and a final
  `summary` with the exit code, seed and repro command). A program that drives this one can wait
  for `start` before it sends the traffic it wants slowed.

```bat
BeanNetworkTester.exe --simulate --duration 30 --format json > run.ndjson
```

### All CLI parameters

**Link impairment**

| Flag | Unit | Description |
|---|---|---|
| `--loss` | % | percentage of dropped packets |
| `--loss-burst` | packets | average number of packets lost in a row (0 = loss spread evenly). Shapes `--loss`, it does not add to it |
| `--corrupt` | % | percentage of packets with a flipped bit |
| `--dup` | % | percentage of packets sent twice |
| `--latency` | ms | fixed delay added to every packet |
| `--jitter` | ms | random delay variation (+/-) |
| `--down` `--up` | KB/s | throughput limit (0 = no limit) |
| `--buffer` | ms | link buffer for the speed limit (0 = no limit). Bounds queue delay, the excess goes as "Rate-limit drop" |
| `--spike-prob` `--spike-ms` | % / ms | with the given probability append extra delay |
| `--syn-drop` | % | percentage of dropped TCP SYN packets |
| `--max-size` | B | "MTU black hole" - drop packets larger than N bytes (0 = off) |
| `--nat-timeout` | s | after N s of silence the NAT mapping "disappears" (0 = off) |
| `--nat-filter` `--nat-filter-any-port` | - | let in only answers, as a home router does: UDP from where this computer has not sent first and TCP connections it did not open are dropped (counted as "NAT filtered"). With `--nat-filter-any-port` added (alone it changes nothing), every port of an address this computer sent to may answer. Aim it with `--dst-ip` |
| `--rst-prob` `--rst-cooldown` | % / s | percentage of connections torn with RST and how long the tear-down is held |
| `--flap-period` `--flap-down` | s / % | cyclic link outage: how often and for what fraction of the period |
| `--flap-hold` | - | an outage holds the packets that arrive during it and delivers them when it ends, in order, instead of dropping them. Latency is added after the wait, and a speed limit spreads the burst out |
| `--rate-schedule` | - | changing throughput: `"time:download:upload,..."` in KB/s, looped. Time above 0 and at most 86400 s, speeds 0 (no limit) to 10000000 |
| `--asym` | - | give uploads their own values. Without it one set of numbers applies both ways, which is the default |
| `--loss-up` `--corrupt-up` `--dup-up` | % | the same three impairments, for packets this machine SENDS. Used only with `--asym` |
| `--latency-up` `--jitter-up` | ms | delay and its variation, for packets this machine SENDS. Used only with `--asym` |
| `--spike-prob-up` `--spike-ms-up` | % / ms | the occasional longer delay, for packets this machine SENDS. Used only with `--asym` |
| `--ipv4-only` `--ipv6-only` | - | impair one address family only. The other keeps flowing untouched - this aims the tool, it does not block a protocol. Works with `--dst-ip` empty too, which means all addresses. Both flags at once exclude each other, nothing is impaired, and the log says so |
| `--call-checks` `--call-turn-control` `--call-media` | - | impair only these parts of the calls that use ICE (WebRTC and similar): their STUN checks, their TURN control messages, their media. Any of them narrows every impairment, blocking and LAN mode included, to those packets, whichever program sends them (add `--target` to keep to one). See **Call targeting** in [All options explained](#all-options-explained) |
| `--payload-udp` `--payload-tcp` | B | impair only packets that carry this many bytes of data (the payload, without headers), in the [filter syntax](#filter-syntax-process--ip--port): `--payload-udp 64-1472`, `--payload-tcp "!0"`. One of them alone leaves the other protocol untouched. See **Payload size targeting** in [All options explained](#all-options-explained) |
| `--lan-mode` | - | LAN mode: cut off the internet (public addresses), keep the local network |
| `--internet-only` | - | the mirror: cut off the local network (10.x, 172.16-31.x, 192.168.x, link-local, CGNAT), keep the internet. Loopback keeps working. Careful: DNS asked of your router is local traffic, so the internet can stop working with it |
| `--narrow-filter` | - | push `--dst-ip`/`--dst-port` into the WinDivert filter so the driver never hands over traffic that could not be impaired (much faster at high packet rates). START-time only. While it is on, statistics and connections cover the narrowed traffic only. With `--nat-filter-any-port` it narrows by address, not by port |

**Targeting** (all three accept the full [filter syntax](#filter-syntax-process--ip--port): lists,
ranges, `!`, `>`, `<`, `>=`, `<=`, wildcards, `re:`, and `--dst-ip` additionally CIDR)

| Flag | Description | Examples |
|---|---|---|
| `--target` | processes: name, PID, PID range, wildcard, regex | `--target chrome.exe`<br>`--target "chrome,!chromedriver"`<br>`--target ">1000"` |
| `--dst-ip` | remote IP addresses (IPv4 and IPv6) | `--dst-ip 1.2.3.4`<br>`--dst-ip "10.0.0.1-10.0.0.50,!10.0.0.7"`<br>`--dst-ip "192.168.1.0/24"`<br>`--dst-ip "2001:db8::/32"` |
| `--dst-port` | remote ports (0-65535) | `--dst-port 443`<br>`--dst-port "80,443,8000-8100"`<br>`--dst-port "!53"`<br>`--dst-port ">1024"` |
| `--filter` | which traffic to capture at all (IPv4 + IPv6): `both,no-loopback,out,in,tcp,udp,ping,loopback` | `--filter tcp` |

**Blocking (firewall)** - drop all traffic to the chosen destinations. Blocking triggers on **IP OR port** (an empty field is ignored, so `--block-port 443` alone blocks 443 to any address). Same [filter syntax](#filter-syntax-process--ip--port) as above. It respects process targeting (blocks only the target's traffic).

| Flag | Description | Examples |
|---|---|---|
| `--block-ip` | block remote IP addresses (IPv4 and IPv6) | `--block-ip 1.2.3.4`<br>`--block-ip "10.0.0.0/8,!10.0.0.1"` |
| `--block-port` | block remote ports (0-65535) | `--block-port 443`<br>`--block-port "80,443,8000-8100"` |
| `--block-reject` | refuse blocked TCP connections instead of dropping them in silence | `--block-port 443 --block-reject` |

**Refused or ignored** - by default a blocked connection gets no answer at all, and the
program you are testing waits until it gives up on its own. With `--block-reject` it is
refused instead, so the program reports "connection refused" in about two seconds, the same
as it would for a port that is really closed. Those are two different code paths in most
applications, and a test suite that only ever saw one of them has only tested one of them.
The refusal covers **connections this computer starts, over TCP**: traffic over UDP, and
connections arriving from outside, are still blocked in silence.

> In `cmd.exe`/PowerShell **quote the expression** if it contains a comma, `!`, `>`, `<`, `*` or
> `^` - otherwise the shell interprets it its own way (`cmd.exe` drops a bare `^`, so `re:^edge`
> would arrive as `re:edge`). In bash use single quotes: inside double quotes bash still reads
> `$`, a backtick and `!` its own way. The command that recreates the session
> (`Copy CLI command` and the `Reproduce:` line) quotes them for you, for the shell of the system.

**Run and reporting**

| Flag | Description |
|---|---|
| `--preset NAME` | preset by canonical id or a name in any UI language |
| `--config FILE` / `--save-config FILE` | load / save settings (JSON, shared with the GUI) |
| `--scenario FILE` `--loop` | a timeline scenario (JSON) and looping it |
| `--seed N` | randomness seed - the same run can be repeated |
| `--duration TIME` | **run time**: seconds, or for example `30m`, `1h30m` or `1:30:00` (0 = until Ctrl+C, or until a `--scenario` timeline runs out). The same field is in the GUI ("Session") |
| `--row-limit N` | a **GUI-only** setting: max rows in the tables (0 = no limit, default 50 000). In headless CLI (no window) it does nothing - it is only saved to the config file and takes effect when that config is opened in the GUI. The "Row limit" field's equivalent |
| `--interval N` | how often to report, in seconds (greater than 0, at most 86 400 - the same ceiling `--duration` has, so an interval that could never fire is refused instead of accepted) |
| `--log-conns` | print the observed connections at the end |
| `--repro-out FILE` | save a reproduction report (JSON) |
| `--simulate` | synthetic traffic instead of a real capture (no capture driver, no administrator or root rights) |
| `--gui` | open the GUI. Valid **on its own only** - the GUI has its own controls, so combining it with settings flags is a usage error (exit 2) rather than a silent headless run |
| `--mcp` | let an AI assistant app (Claude Desktop, Claude Code, VS Code and others) start the program and talk to it over standard input and output. Valid **on its own only** - the app starts the program this way, so combining it with other options is a usage error (exit 2). Every request is refused until the switches in **Settings > AI assistants** are on |
| `--version` | print the version and exit |
| `--install-desktop` | the Linux package only: add the program to your desktop's applications menu, then exit. Run it **without** `sudo`, from the folder you keep the program in. After moving the folder, run it again |
| `--remove-desktop` | the Linux package only: remove that menu entry again, then exit |

**Output and diagnostics**

| Flag | Description |
|---|---|
| `-v`, `--verbose` | log what the program does: effective settings, compiled filters, resolved process ports, scenario steps, driver open/close |
| `-q`, `--quiet` | errors only: no log and no periodic reports |
| `--log-level {error,warn,info,debug}` | explicit log level (overrides `-v`/`-q`) |
| `--log-file FILE` | also append the log (and reports) to a file - a ready CI artifact |
| `--format {text,json}` | stdout format: human text or NDJSON for a pipeline |

**For CI/CD**

| Flag | Description |
|---|---|
| `--dry-run` | check the config and exit (does not touch the driver, passes no traffic) - ideal for validating config files in a pipeline. A `--scenario` is read and validated too, so the dry run and the real run agree |
| `--print-config` | print the effective settings (after `defaults < file < preset < flags`) as JSON and exit |
| `--min-packets N` | exit with code `6` if fewer than N packets were caught |
| `--fail-on-no-traffic` | shorthand for `--min-packets 1` - **catches a filter that caught nothing** |
| `--stop-on-stdin-close` | end the session when standard input closes, as a normal end: the summary is written and its `stop_reason` is `stdin`. A program that starts this one stops it by closing the pipe, and the session ends at once if that program dies, instead of running on until `--duration` |
| `--doctor` | check the environment (admin, `pydivert`, WinDivert driver state, `%TEMP%` leftovers, whether the program folder can be written without admin rights, how finely the clock measures time) and exit |
| `--cleanup-driver` | unload a stuck WinDivert driver (frees the locked `.sys` file **without a system restart**) and exit. Each line says what happened to one service. The exit code is `0` even when a service could not be stopped |

Precedence order: **defaults < `--config` < `--preset` < flags**. Full list:
`BeanNetworkTester.exe --help`.

### Targeting examples

```bat
:: only the browser, but not its test driver
BeanNetworkTester.exe --loss 10 --target "chrome,!chromedriver"

:: only HTTPS traffic to a test server and its backup address
BeanNetworkTester.exe --latency 300 --dst-ip "10.0.0.5,10.0.0.9" --dst-port 443

:: the whole test subnet except one host, on application ports
BeanNetworkTester.exe --down 128 --dst-ip "10.0.0.0/24,!10.0.0.1" --dst-port "8000-8100"

:: everything EXCEPT DNS (so name resolution works while the rest breaks)
BeanNetworkTester.exe --loss 20 --dst-port "!53"

:: high-PID processes, traffic to IPv6
BeanNetworkTester.exe --jitter 80 --target ">1000" --dst-ip "2001:db8::/32"

:: a call already going looks connected while its picture freezes (its checks still get answers)
BeanNetworkTester.exe --call-media --loss 100 --duration 60

:: consent checks unanswered: the call has to stop sending within 30 s
BeanNetworkTester.exe --call-checks --loss 100 --duration 90
```

### Blocking examples (firewall)

```bat
:: cut the app off from an external API (the server is "down")
BeanNetworkTester.exe --block-ip 203.0.113.10

:: block all HTTPS - see how the app copes with no connection
BeanNetworkTester.exe --block-port 443

:: block several ports OR the whole backend subnet (blocking is IP OR port)
BeanNetworkTester.exe --block-port "8080,9090" --block-ip 203.0.113.0/24

:: impair only your app's traffic, and cut its link to the payment server entirely
BeanNetworkTester.exe --latency 200 --target myapp.exe --block-ip 198.51.100.7
```

### The `--simulate` mode (test with no Windows and no admin)

A preview on synthetic traffic - needs neither WinDivert nor privileges:

```bat
BeanNetworkTester.exe --simulate --down 500 --loss 10 --duration 4 --interval 1
```

### Repeatability and scenarios from the CLI

```bat
BeanNetworkTester.exe --simulate --seed 42 --loss 20 --duration 10
BeanNetworkTester.exe --simulate --scenario scenarios/cafe-wifi.json
```

`scenarios/<name>.json` (or `_internal\scenarios\<name>.json`) opens a scenario that ships with
the program from any folder. If the current folder has a file under that path, that file is used.

The seed guarantees identical **per-packet decisions** for the same packet sequence. Scenario steps
are cumulative (each patches the state), and `action: reset_tcp` tears down TCP connections at that
moment. The scenario file is **validated when you open it** - random JSON ends with a readable
error, not a "scenario with 0 steps", and a step's settings are checked by the same rules the
form uses, so a value the program cannot use is named with its step number instead of stopping
the run halfway through.

Every CLI run ends by printing the **effective seed** and a ready command to reproduce it - with
the `--scenario` file as you typed it, `--loop` and `--simulate` when the run had them - and
`--repro-out file.json` saves the full reproduction report with the same command.

## AI assistants (MCP)

An AI assistant app on this computer can plan a test with you, check which programs use the
network, run a test on one program and read what it changed. That works with Claude Desktop,
Claude Code, Codex and the ChatGPT desktop app, Copilot in VS Code, Gemini CLI, Grok Build, Kimi
Code, Qwen Code and other apps that support MCP. It is **off until you turn it on**, and nothing
listens on the network: the assistant app starts the program itself (`--mcp`) and talks to it
over standard input and output.

**Setting it up.** Open **Settings > AI assistants**, pick your app under **AI assistant app** and
copy the setup text below it. The text says where it goes - for Claude Code it is one command to
run in a terminal, for most other apps a few lines to add to a settings file. Then turn on the
switches:

- **Allow AI assistants to read and plan** - the assistant sees the program's status and settings,
  which programs use the network with their addresses and ports, how their connections are doing,
  your network adapters and proxy settings (without passwords) and whether a port is free. It can
  plan a test with you, but not start one.
- **Also allow them to run tests and network checks** - the assistant can also start and stop
  tests that slow down or block the traffic of a program, an address or a port it names, and run
  the network checks of the Tools tab: Ping, Port scan, NAT and STUN, Devices, Where is the
  problem?, Lag under load and Compare servers. A test always needs a target. A test that
  would also slow down the assistant app itself is not started unless you tell the assistant it
  may. This switch works only while the first one is on.

**Where its tests run.** While the window is open, the assistant's tests run in it: you see each
one, and STOP ends it. If you change such a test and press Apply changes, it becomes your test,
and the assistant can no longer change or stop it. A simulated test, and one the assistant asks to
run in the background, runs as a separate program instead: the window does not show it, and its
STOP does not end it. With the window closed, a real test on Windows needs the assistant app to
run as administrator, and on Linux the system may ask for your password before each test. A
simulated test needs neither.

**Without administrator rights (or root on Linux)** some checks see less. Programs of other
accounts show without a name. On Windows, Port scan shows a closed UDP port as no answer, and
TCP health does not work. Some Linux systems do not let a person send a ping. The assistant is told
which of these apply on your computer, so it can plan around them or tell you what to change.

**Stopping.** Turning a switch off, or quitting the assistant app, stops the tests it started
within a second. The checks it started send nothing more, although a request already sent still
waits for its answer. A long check, such as a scan of many ports, keeps running in the
background after the first 20 seconds: the assistant asks for its result later, or stops it.

**What leaves your computer.** What the program tells the assistant - test results, program names,
addresses - goes to the AI service the assistant app uses. **NAT and STUN** and **Where is the
problem?** do not pass this network's public addresses on to the assistant. **Devices** gives it the
addresses, makers and network names of the devices in your network, but not their hardware (MAC)
addresses, public addresses or the names you gave them. While both switches are on, any program
running under your user account can ask the open window for a test in the same way, so turn them off
when you are not using an assistant.

## Connections columns

Twenty-three columns, all sortable by clicking the header, and each with the same explanation as a
tooltip on that header. Four of them are hidden until you ask for them with the button in the
table's top right corner: `network`, `avg speed`, `first packet` and `last packet`.

| column | what it holds |
|---|---|
| `process` | The process that owns the local port. `?` means the name could not be resolved - run as Administrator. |
| `PID` | Process id owning the local port, resolved when the packet was captured. |
| `proto` | Transport protocol: TCP / UDP / ICMP / IP. |
| `ICE` | For a call or another ICE connection (WebRTC and the like): which path this connection is, read from its STUN messages. `LAN` - checks to an address on this network. `NAT` - checks to this network's own public address, which the router sends back in. `WAN` - checks to someone else's public address. `TURN` - the connection to a TURN relay. `STUN` - a question to a STUN server about this network's public address. Empty when the connection carried no STUN. A TURN relay over TCP or TLS is not recognised. |
| `remote IP` | The address this machine is talking to. Right-click a row to limit the impairments to it. |
| `network` | Where the remote address is. `LAN` - a private address, so this network or a VPN. `multicast` - a group of devices on this network, used by printers, TVs and the like to find each other. `this PC` - a program here talking to another one here. `internet` - everything else, including a device at home reached by its public IPv6 address, because only the address is looked at. Search with `net:lan` (or `net:internet`...) to see one kind only. Hidden at first. |
| `r.port` | Port on the remote side (443 = HTTPS, 53 = DNS, 80 = HTTP). Empty for traffic with no ports, such as ping. |
| `l.port` | Port on this machine - what links the connection to a process. Empty for ping/ICMP, which is also why those rows usually have no process name. |
| `packets` | Packets seen on this connection since it appeared. |
| `impaired?` | How much of the connection was **in impairment scope** this session - impaired, not merely watched: `yes` for all of its packets, `no` for none, and a share such as `97%` (or `<1%`) when the targeting left some of them out. A call's checks and its media travel on one connection, so with only **Checks** ticked in **Call targeting** a call shows a small share, and a target set during the session leaves out the packets before it. The answer stays after the connection closes, as a record. While any targeting is on, every row with a packet in scope is highlighted. With no targeting set, everything is in scope. |
| `dropped` | Packets dropped on this connection by the active impairments (loss, link outage, LAN mode, "Internet only", resets, ...). |
| `loss[%]` | The share of this connection's packets that were dropped. Under 0.1 percent it reads `<0.1`, so `0` always means that nothing was dropped. |
| `down` | Data that actually **reached** the application - what it downloaded. Same quantity the session panel calls "Downloaded (MB)". |
| `up` | Data that actually **left** this machine - what the application uploaded. |
| `total` | Delivered download + delivered upload. |
| `down seen` | Data the tool **captured** coming in, before any impairment - what the connection offered. |
| `up seen` | Data the tool **captured** going out - what the application tried to send. |
| `avg[B]` | Average packet size on this connection (total bytes / packets). |
| `avg speed` | Data that got through per second, on average, from this connection's first packet to its last - not the speed right now. Empty for a connection shorter than half a second. The unit is the one chosen in Settings. Hidden at first. |
| `time[s]` | Seconds between the first and the last packet of this connection in this session. |
| `idle[s]` | Seconds since the last packet. Stops counting when the session stops. |
| `first packet` | Time of day when this session saw the connection's first packet, by this computer's clock - for comparing with a server's log. A connection that was open before the session started is older than this. From another day, the date is shown too. Hidden at first. |
| `last packet` | Time of day of the connection's last packet so far, by this computer's clock. From another day, the date is shown too. Hidden at first. |

**The five traffic columns carry their own unit.** Each cell is shown in whichever of B, KB, MB or
GB fits it, so a 5 GB flow reads `5.00 GB` instead of `5242880.0` and a ninety-byte DNS answer reads
`90 B` instead of `0.0`. The footer under the table does the same for its totals. `avg` is a packet
size and stays in bytes. Sorting and the CSV export are unaffected - both work on the raw byte
counts, never on the text in the cell.

**The delivered/seen pair is the point of the table.** With nothing impaired they are equal. Add
loss or a speed limit and they part, and **the gap between them is the damage done to that
connection**. (Before they were split there was one pair, holding captured bytes under headings that
meant delivered: a row could read 5 MB received while its application got 0.4 MB.)

**Which path a call took.** An ICE agent tries several paths to its peer at once and keeps one,
so a call can show four or five rows with an `ICE` label. A call that was already going when the
session started gets its labels a few seconds later, at the next check it sends to keep the
connection, and so does its relay. Once a second the program looks at the labelled connections
that carried media and at how much each delivered over the last three seconds (1500 bytes or more
counts as data, and the checks that keep a call alive are far less). A path is the address and
port at the other end: a call that sends and receives on two connections to one relay's address
and port, or shares its screen on a connection of its own to it, still takes one path. A path is named once it leads for two
seconds in a row, and the named one keeps its place for as long as it carries data. Each change
puts a `PATH` entry in the event log, such as
`ICE path: LAN 192.168.0.20:50000 -> TURN 203.0.113.10:3478`, and in the reproduction report.
When no path has carried data for five seconds, the entry reads `ICE path: no data (was ...)`,
and when data comes back on the same path, `ICE path: data again on ...`. A path this session
blocks delivers nothing, so it is never the one named. Search with `ice:turn` (or `ice:lan`, `ice:nat`...) to see one kind of path only.

## CSV exports

The statistics and the tables are exported **differently on purpose**. **Export CSV** on
Statistics adds a row to one file in your own folder, `%LOCALAPPDATA%\BeanNetworkTester`,
together with your profiles and the window state (or in the project root when running from
source). A table's export - **Export connections CSV**, and **Save CSV** on Tools > Sockets,
Port check, Port scan and Devices - asks where to save it, offering a name with the date and time in it
(`bean_network_tester_connections_2026-11-13_15-30-00.csv`) in the folder the last one went to,
your own folder the first time, so a second export does not replace the first. Its button is
unavailable while the table is empty. The program writes the full path into the log every time
it saves a file. Your own folder is kept out of the program folder so that updating the
program - by hand or through a package manager, which replaces that folder - cannot take your
files with it. Set `BEAN_DATA_DIR` to a folder of your choosing to keep everything somewhere
else, for example on the same stick as a portable copy.

The folder belongs to the Windows account the program is running as. On an account without
administrator rights, agreeing to the elevation prompt runs the program as the administrator
account whose password was entered, and it then uses THAT account's folder - so the profiles you
saved without elevation are not the ones you see with it. "About" and `--doctor` both print the
folder in use, so you can always tell which one you are looking at. To give every account on the
machine one shared folder, an administrator can set `BEAN_DATA_DIR` as a system-wide environment
variable.

| | **Statistics** ("Export CSV", Statistics -> Live) | **Connections** ("Export connections CSV") |
|---|---|---|
| file | `bean_network_tester_stats.csv` in your own folder | the one you choose - offered as `bean_network_tester_connections_<date>_<time>.csv` |
| mode | **Appends** a row per click - a log you can build a chart from across runs | **A file per export** - a snapshot of the table as it is now (choosing an existing file replaces it) |
| written | atomically (temp file + rename), so a crash mid-write cannot truncate it | same |
| your search / sorting | not applicable | **followed** - the file matches what you were looking at |
| "Show only the targeted traffic" | **ignored on purpose** - see below | **followed** |
| the "Row limit" field | not applicable | **ignored** - every filtered row is exported, not just the drawn ones |
| columns change between versions | the old file is renamed with a timestamp and a new one started, so rows never misalign under a stale header | not applicable |
| encoding | UTF-8 with no byte-order mark. Double-clicked, Excel reads such a file in the Windows code page and mangles letters outside it (process names in Polish or Chinese). Open it through **Data > Get Data > From File > From Text/CSV** and set **File Origin** to **65001: Unicode (UTF-8)** | same |

**Save CSV** on **Tools > Sockets** saves the way the connections export does: where you choose,
offered as `bean_network_tester_sockets_<date>_<time>.csv`, written atomically, UTF-8 with no
byte-order mark, and the rows as the table shows them - its search, its **Show** choice and its
order. Nothing is read again for it: the file holds the rows on screen. Its columns are listed in
"Sockets CSV columns" below. **Save CSV** on **Tools > Port check** saves the same way, offered
as `bean_network_tester_ports_<date>_<time>.csv`, with the rows as the table shows them - **Hide
free ports** and the order included. Its columns are in "Port check CSV columns" below. **Save
CSV** on **Tools > Port scan** saves the same way, offered as
`bean_network_tester_port_scan_<date>_<time>.csv`, the rows in the table's order. Its columns are
in "Port scan CSV columns" below. **Save CSV** on **Tools > Devices** saves the same way, offered as
`bean_network_tester_devices_<date>_<time>.csv`. Its columns are in "Devices CSV columns" below.

The statistics CSV does not follow the "show only the targeted traffic" switch because it is an
append log: a file whose columns mean one thing in some rows and another in the rest is worse than
useless for the spreadsheet it exists for. It carries **both** totals instead
(`bytes_in`/`bytes_out` and `delivered_in_scope_bytes_*`), so you can narrow it yourself and still
see which is which. **"Capture only the targeted traffic" cannot be undone that way** - it changes
what `packets_seen` counted in the first place - so every row records it in `capture_narrowed`.

### Statistics CSV columns

`time`, the session's capture scope, then every counter, in this order:

| column | meaning |
|---|---|
| `time` | wall-clock time of the click |
| `capture_narrowed` | `yes` when "Capture only the targeted traffic" was in effect for that session, so every count on the row covers your destination's traffic **only**. `no` means the row covers everything the traffic filter passed. Without this column two rows with the same `packets_seen` could describe completely different traffic |
| `packets_seen` | packets captured |
| `packets_in_scope` | of those, the ones targeting selected for impairment |
| `dropped_loss` | dropped by the Loss setting |
| `loss_runs` | how many RUNS that loss arrived in (see "Losses in a row"). 0 with a run length set means the session was too short to see one, or the loss is 100% and there are no separate runs |
| `dropped_overflow` | dropped because the tool's own queue was full (see the note on it below) |
| `corrupted` | packets whose payload was flipped |
| `duplicated` | extra copies queued |
| `packets_reordered` | packets that left the tool in a different order than they went in. 0 with jitter or a spike configured means the packets were too far apart for any of them to overtake another. Counted per direction, so two busy connections can overtake each other without either end seeing anything out of order |
| `dropped_syn` | TCP SYNs dropped ("connections that never open") |
| `dropped_mtu` | dropped for exceeding the max size (MTU black hole) |
| `dropped_nat` | dropped because the NAT mapping had expired |
| `dropped_nat_filter` | came in from where this computer had not sent first, so NAT filtering dropped it |
| `dropped_rst` | traffic swallowed while a connection was held down after a reset |
| `dropped_lan` | dropped by LAN mode (internet cut, local network alive) |
| `dropped_local_network` | dropped by "Internet only" (local network cut, internet and loopback alive) |
| `dropped_block` | dropped by the blocking (firewall) fields |
| `dropped_link_outage` | dropped during a flapping outage |
| `held_link_outage` | held by a flapping outage instead of being dropped by it. A held packet can still be lost later: to a full speed-limit buffer, to loss, or to STOP |
| `dropped_rate_limit` | dropped by a full speed-limit buffer |
| `dropped_at_stop` | queued packets discarded when the session stopped |
| `dropped_send_failed` | the driver refused to re-inject them |
| `connections_reset` | connections actually torn down |
| `connections_refused` | blocked connections that were refused instead of ignored (`--block-reject`) |
| `rst_sent` | RST packets that reached the stack |
| `bytes_in` / `bytes_out` | delivered bytes, all captured traffic |
| `bytes_in_total` / `bytes_out_total` | captured bytes, before impairment |
| `delivered_in_scope_bytes_down` / `delivered_in_scope_bytes_up` | delivered bytes, targeted traffic only |
| `queue_len` / `queue_peak` | packets waiting in the delay queue, now and at peak |
| `driver_wait_peak_ms` | the longest the driver made a packet wait before the tool saw it, counted once the tool is reading (packets caught while START was still getting ready are left out) |
| `kernel_bypassed` | Linux only, after `driver_wait_peak_ms`: packets that went around the tool without being impaired, because the kernel's buffer in front of it was full. They are not in `packets_seen` |
| `driver_dropped` | Linux only, the last column: packets the driver dropped before the tool saw them, because its queue was full. They are in neither `packets_seen` nor any `dropped_` column |

The last three drop counters - `dropped_overflow`, `dropped_at_stop`, `dropped_send_failed` - are
the **tool's own** losses rather than impairment you asked for, which is why they are counted apart.

### Connections CSV columns

Same rows as the table, but **the headers are not the table's labels** - they spell out what the
table shortens. The file always has the same columns in the same order, however the table is
arranged, and `network`, `loss[%]`, `avg speed`, `first packet` and `last packet` are not in it:

| CSV column | table column |
|---|---|
| `process`, `pid`, `proto`, `remote_ip`, `remote_port`, `local_port`, `packets` | same, unabbreviated |
| `impaired` | `impaired?` - `yes` when any of the connection's packets was in scope, `no` when none was. The share is in `packets_in_scope` |
| `dropped` | `dropped` |
| `delivered_down_bytes`, `delivered_up_bytes`, `delivered_total_bytes` | `down`, `up`, `total` - **always raw bytes here**, never the unit the screen picked |
| `captured_down_bytes`, `captured_up_bytes`, `captured_total_bytes` | `down seen`, `up seen` (plus their total) |
| `avg_bytes` | `avg[B]` |
| `duration_s`, `idle_s` | `time[s]`, `idle[s]` |
| `ice` | `ICE` (`LAN`, `NAT`, `WAN`, `TURN`, `STUN` or empty) - after the columns above, so a reader that takes them by position is not moved by it |
| `packets_in_scope` | how many of the connection's `packets` were in impairment scope - the number behind the share in `impaired?`. The **last** column, for the same reason |

### Sockets CSV columns

The rows of **Tools > Sockets**, one per socket. Times are written as `YYYY-MM-DD HH:MM:SS` in this
computer's time zone.

| CSV column | meaning |
|---|---|
| `process`, `pid` | the program that owns the socket and its id. `pid` is empty when the system would not say, `0` for a connection no program owns any more (TIME_WAIT) |
| `service` | for `svchost.exe`, the Windows service the socket belongs to (needs administrator rights), empty otherwise |
| `proto`, `local_ip`, `local_port`, `remote_ip`, `remote_port`, `state` | as in the table. The remote end is empty for a socket that is listening and for UDP, `state` for UDP |
| `opened` | when the program opened the socket, as Windows records it. Empty on Linux, which does not record it |
| `first_seen` | when the program first read the socket, if that was after the first read of the table, empty otherwise. On Linux this is the only time of opening there is |
| `closed_at` | when the program found the socket closed, empty for one that is open |

### Port check CSV columns

The rows of **Tools > Port check**, one per row of the table: ports next to each other with the
same result are one row. Words are the program's own, the same in every language of the window.

| CSV column | meaning |
|---|---|
| `first_port`, `last_port` | the ports the row stands for: the same number for a single port |
| `proto`, `ip_version` | `TCP` or `UDP`, `4` or `6` |
| `verdict` | `free`, `in_use`, `unseen` (in use, owner not shown), `reserved` (by Windows), `denied` (not allowed for this account), `closing`, `failed` (not checked) or `unread` (unknown: the system did not list who holds ports there) |
| `code` | what the system answered when the tool asked for the port: `0` when it could have it, otherwise the error number (`10013`, `10048`, `98`...) |
| `holders` | the programs that hold the port, as `name (pid)`, separated by `;` |
| `listens_on` | the addresses the holders wait for connections on, as the system lists them (`0.0.0.0` and `::` are every network). `connection` when only connections hold the port, empty when nothing does |
| `checked_at` | when the check ran, `YYYY-MM-DD HH:MM:SS` in this computer's time zone |

### Port scan CSV columns

The rows of **Tools > Port scan**, one per row of the table: ports next to each other with the
same answer are one row. Words are the program's own, the same in every language of the window.

| CSV column | meaning |
|---|---|
| `address` | the address that was scanned |
| `first_port`, `last_port` | the ports the row stands for: the same number for a single port |
| `proto` | `TCP` or `UDP` |
| `state` | `open`, `closed`, `silent` (no answer), `unreachable` (cannot be reached), `denied` (not allowed here) or `failed` (error) |
| `code` | the system's error number for the answer (`10061`, `111`, `10013`...), `0` for a connection, a reply, no answer, or a closed UDP port seen in the network traffic |
| `service` | the service the port usually carries, from the tool's own list - a name, not something the scan checked |
| `reply_bytes` | UDP: the size of the reply, `0` otherwise |
| `scanned_at` | when the scan started, `YYYY-MM-DD HH:MM:SS` in this computer's time zone |

### Devices CSV columns

The rows of **Tools > Devices**, one per device. Words are the program's own, the same in every
language of the window. The file holds the MAC addresses and the names you gave, so look at it
before you pass it on.

| CSV column | meaning |
|---|---|
| `name` | the name you gave the device, or the one the network knows. Empty when it has none |
| `address` | the device's IPv4 address in this network |
| `mac` | the hardware address of its network card |
| `random_mac` | `yes` when the device made that address up, so it names no maker |
| `maker` | the maker of the device or its network chip, from the program's own list. Empty when the list does not know it |
| `ping_ms` | how long the better of two pings took, `0` for less than 1 ms. Empty when it did not answer pings |
| `role` | `router`, `this` (this computer) or empty |
| `state` | `here`, `new` (here, and first seen in this network in the last 24 hours) or `away` (found by an earlier scan, not by this one) |
| `last_seen` | when a scan last found it, `YYYY-MM-DD HH:MM:SS` in this computer's time zone |
| `network` | the network that was scanned, such as `192.168.1.0/24` |

## Scenario file format

A scenario is a timeline: a list of steps, each with a time in seconds and what to do at that
moment. The file is JSON, either an object or a bare list of steps:

```json
{
  "loop": true,
  "steps": [
    { "at": 0,  "settings": { "latency": 20, "jitter": 15, "loss": 1, "down": 1024, "up": 256 } },
    { "at": 20, "settings": { "loss": 3, "down": 512 } },
    { "at": 45, "action": "reset_tcp", "duration": 5 },
    { "at": 60, "settings": { "loss": 0, "flap_period": 0 } }
  ]
}
```

**File level**

| key | meaning |
|---|---|
| `steps` | required - the list of steps. A bare `[ ... ]` at the top level works too, and means `loop: false`. |
| `loop` | optional, default `false`. Replays the timeline endlessly, restarting after the LAST step's `at`. The last step's settings and action are applied just before each restart, so in a loop it lasts only a moment - to hold a final phase, add a later step. |

**"Apply changes" while a scenario runs** - it is applied at once, and every later step builds on
it instead of on the settings START gave the session. A setting no step touches (the target
process, the destination targeting) keeps its new value to the end. A setting the steps set keeps
the new value only until the next step, which puts the scenario's value back.

**Step level** - a step needs `settings`, `action`, or both. One that has neither is an error, not a
pause.

| key | meaning |
|---|---|
| `at` | required - seconds from the start of the session (`>= 0`). Steps are sorted by it, so their order in the file does not matter. |
| `settings` | a **partial** settings object. **Cumulative**: each step patches the state the previous ones left, so a value stays until some later step changes it back. |
| `action` | `reset_tcp` - tear down the TCP connections in scope at that moment. **It is the only action.** The pre-1.3 spelling `reset_now` has been removed, so a file still using it fails to load with a message naming the step. |
| `duration` | seconds the reset holds connections down (default `3`), more than 0 and at most 3600. Only valid together with an `action`. |

**Which names go in `settings`** - any setting the tool has, under the **same name as the config
file** (that is, its command-line flag with the dashes turned into underscores): `loss`, `latency`, `jitter`,
`down`, `up`, `buffer`, `spike_prob`, `flap_period`, `dst_ip`, `block_port`, `target`,
`rate_schedule`, `max_size`, `nat_timeout`, `rst_prob`, `lan_mode`, `internet_only` and the
rest. Run
`--print-config` to dump the full set of names with their current values. A step cannot change
`filter`, `duration`, `narrow_filter`, `row_limit` or `seed`: a session takes the first three and
`seed` only at START, and only the window's tables read `row_limit`, never the engine. A step
that sets one of them changes nothing - the file still loads, and says so.

**Everything is validated when the file loads, and a mistake names itself.** An unknown setting, an
unknown action, an unknown key, a `duration` that is not a number, a step that does nothing, a step
list that is empty or longer than **1000** steps - each fails with a message pointing at the step
number. This matters more than it sounds: a misspelled key used to be **silent**, so `"duraton"`
quietly left the reset at its 3-second default and `"lop"` quietly turned looping off, and in both
cases the tool looked like it was ignoring the file.

Steps are applied by a timer that ticks **every 0.1 s**, so sub-second timings are honoured to about
that much. `--dry-run` validates a `--scenario` without touching the driver, which makes it a
cheap check in a pipeline.

### The scenarios that ship in `scenarios/`

All of them loop except `upload-drop-midway.json`, so you can start one and leave it running.

| file | what it reproduces |
|---|---|
| `cafe-wifi.json` | A cafe filling up over 85 s: a decent link degrades to ~240 ms of ping, 6% loss and 2 Mbit/s, with the connection cutting out entirely every 12 s at the worst point, then recovers. |
| `mobile-lte-to-3g.json` | A phone walking out of LTE coverage: 33 Mbit/s down to 3G's 0.8, then a **full outage with a TCP reset** at 60 s, then a partial recovery and back to LTE. The one for testing what your app does when the network dies mid-request. |
| `congested-vpn.json` | A VPN whose **upload** collapses while download stays fine (512 to 160 KB/s), with latency spikes, an MTU of 1400 and occasional resets. |
| `failing-dns.json` | Aimed at **port 53 only** (DNS - to leave DNS over TCP alone, set the Filter to "UDP only" before START): name resolution degrades to 60% loss and 1.5 s of ping, goes **100% dead for 13 s**, then comes back. Everything else on the machine keeps working, which is what makes it a DNS test rather than an outage test. |
| `overloaded-game-server.json` | A server sagging under load: ping, jitter, loss and duplication all climb together, with latency spikes up to 800 ms at 45% of packets. |
| `same-loss-in-runs.json` | The same 5% loss for the whole run, arriving four different ways: evenly spread, then in runs of 5, 15 and 40 packets. Nothing else changes, so whatever breaks is the SHAPE of the loss and not how much of it there is. The one for finding out whether your reconnect path works. |
| `upload-drop-midway.json` | **Does not loop** - a one-shot: an upload that starts healthy, degrades, is **cut to zero mid-transfer** with a TCP reset, then partially recovers. For testing resumable uploads and progress bars that lie. |
| `blocked-endpoint.json` | One backend (`203.0.113.0/24`) is **blocked** at 20 s while everything else keeps working, then unblocked. For testing timeouts, retries and fallbacks against a single dependency. |

### A path ladder for calls

*Path ladder...* on the Control page, next to "Load scenario...", writes a scenario for testing a
call between this computer and another one. A call has several ways through the network: straight
across the local network, through the router (STUN) and through a relay (TURN). The scenario blocks
them one at a time - first the other computer's addresses, then this network's public address,
then the TURN server - then opens these addresses again and ends one step later, so you have time
to see the call come back. Only the other computer's address is required, and each step lasts 60 seconds unless you choose another time (5 to 3600). The window
fills in what the Connections page and the NAT and STUN tool have already seen, and it warns when
an address is this computer's router, because blocking the router also blocks what this computer
asks it, such as names (DNS). Start the call, start the session and watch whether the call moves
to the next way or fails. The steps change only the IP addresses under Blocking, so ports blocked
there stay blocked. The saved file is an ordinary scenario: `--scenario path-ladder.json` runs it
from the command line, and an AI assistant builds the same one with the `path_ladder` MCP tool.

## CI/CD recipes

### 1. Link degradation in the background of E2E tests (GitHub Actions, Windows)

The tests run at 300 ms delay and 5% loss. The shaper stops itself after 120 s, so no "stuck" step
leaves a broken network on the agent.

```yaml
- name: Start the network shaper (background, self-stopping)
  shell: pwsh
  run: |
    $p = Start-Process -FilePath dist\BeanNetworkTester\BeanNetworkTester.exe `
      -ArgumentList '--latency','300','--loss','5','--duration','120',
                    '--dst-port','443','--fail-on-no-traffic',
                    '--format','json','--log-file','shaper.log' `
      -RedirectStandardOutput shaper.ndjson -PassThru
    "SHAPER_PID=$($p.Id)" >> $env:GITHUB_ENV

- name: Run the E2E suite under bad network
  run: npm run test:e2e

- name: Stop the shaper and check it actually impaired something
  if: always()
  shell: pwsh
  run: |
    Stop-Process -Id $env:SHAPER_PID -ErrorAction SilentlyContinue
    Get-Content shaper.ndjson | Select-Object -Last 1
```

> **Note:** run the background process with `--duration` - it is the safety net. Even if the "Stop"
> step never runs (job cancellation, timeout), the session closes itself, the driver is released and
> the agent gets its normal network back.

### 2. Config validation in pre-commit / PR (no driver, no admin)

```bat
BeanNetworkTester.exe --dry-run --config profiles/bad-3g.json
```
Code `0` = the file is valid. `3` = there is an error (with a readable message on stderr). A
misspelled setting counts as an error and says which key it is - it used to be dropped in silence,
so the check passed and the run then went out without that setting.

`--dry-run` checks the **settings**, not the machine: it never asks about Administrator rights or
about the driver, so it answers `0` on a build agent that could not actually run a capture. That is
deliberate - validating a config in one place and running it in another is normal. When you want
both halves answered, run the pair:

```bat
BeanNetworkTester.exe --doctor && BeanNetworkTester.exe --dry-run --config profiles/bad-3g.json
```

### 3. A short, repeatable run with an artifact

```bat
BeanNetworkTester.exe --preset presets.3g --seed 42 --duration 60 ^
  --repro-out repro.json --format json --fail-on-no-traffic > run.ndjson
```
The artifacts (`run.ndjson`, `repro.json`) are enough to recreate the conditions 1:1 - `repro.json`
contains a ready `cli_command`.

### 4. Cleaning up the agent environment

```bat
BeanNetworkTester.exe --doctor
BeanNetworkTester.exe --cleanup-driver
```

## Building an .exe

On Windows:

```bat
pip install pyinstaller pydivert psutil
pyinstaller --noconfirm BeanNetworkTester.spec
```

Result: **`dist\BeanNetworkTester\BeanNetworkTester.exe`** (a directory with the exe, the WinDivert
driver, translations and the icon). That one file runs **both GUI and CLI**.

Three deliberate build decisions (do not change them without need - each fixes a real bug):

- **console subsystem** (not `--noconsole`): otherwise the exe has no `stdout`/`stderr`, and
  `cmd.exe` and PowerShell **do not wait** for a GUI process - CI would see neither output nor exit
  code. On GUI start the program detaches from the console itself, so a double-click leaves no black
  window.
- **onedir** (not `--onefile`): `pydivert` carries `WinDivert64.sys`, and onefile unpacked it to
  `%TEMP%\_MEIxxxx`. The kernel holds an open handle to the loaded `.sys`, so the directory **could
  not be deleted** until a restart. In the directory build the driver sits next to the exe, on a
  stable path.
- **`asInvoker`** (not `--uac-admin`): `requireAdministrator` always creates a **new** process on
  elevation - losing the caller's pipes and exit code. Now the GUI asks for elevation itself, and
  the CLI ends with code `7` and a clear message when rights are missing (`--simulate` does not need
  them).

The icon can be regenerated with a Pillow script (`pip install pillow`), but Pillow is not needed
for normal operation.

## Gotchas (read before filing a bug)

- **`--duration` is a safety net, not just convenience.** Without it a session lasts until
  `Ctrl+C` / STOP. In CI **always** pass `--duration`. The one exception is a scenario with a
  timeline: `--scenario` with a file that does not loop and has more than one step now ends the
  run when the scenario ends, and says so at the start. A looping or single-step scenario has no
  end to stop at, so it warns and keeps going until you stop it.
- **Closing the console window stops a run cleanly, signing out does not.** Closing the console
  window ends the run the way Ctrl+Break does: the capture stops, the summary is printed, the
  `--repro-out` report and the `--log-file` are written if you asked for them, the WinDivert driver
  is unloaded, the log says `Terminated (console window closed).` and the exit code is `143`.
  Windows waits only about 5 seconds for this cleanup. Signing out or shutting down ends the
  program at once. Windows still closes its capture, so no traffic stays impaired, but after
  signing out the driver can stay loaded until `--cleanup-driver` or a restart.
- **No traffic = a green run.** If the filter catches not a single packet, the program works
  correctly and exits with code `0`. Want that to be an error -> `--fail-on-no-traffic`.
- **The traffic filter and duration take effect only from START** (as in the GUI): "Apply changes"
  does not touch them.
- **After STOP the packets waiting in the delay queue are dropped.** At `--latency 5000` that can be
  quite a few packets at once - this is not a leak, it is the end of the session.
- **The speed limit has a buffer (`--buffer`, default 1000 ms).** With an offered load above the
  limit, once the buffer fills the excess goes as "Rate-limit drop" (a separate counter) - this is
  clogged-link behaviour, not a bug. Raising the limit mid-session takes effect only after the
  buffer drains (up to ~`--buffer` ms). Want the old unbounded buffer (packets instead of drops, at
  the cost of growing delay)? Set `--buffer 0`.
- **`--dst-port "!53"` also catches traffic with no port** (e.g. ICMP): a packet with no port "is
  not port 53".
- **A bare process name is a substring**: `--target chrome` also catches `chromedriver.exe`.
  Precisely: `--target "re:^chrome\.exe$"`.
- **Ranges are inclusive on both ends** (`80-80` = one port), as in nmap/iptables.
- **The CLI is always in English**, regardless of GUI and system language.
- **`-q` really is quiet**: on success it prints nothing. Read the result from the exit code (or add
  `--format json`).
- **Running without admin** (and without `--simulate`) ends with code `7` - not "silence".
- **The driver locked a file in `%TEMP%`?** That is a relic of old onefile builds:
  `BeanNetworkTester.exe --cleanup-driver` frees it without a system restart.

## Tests

The engine is separate from WinDivert, so the tests run on any system (they need neither Windows,
admin nor tkinter). The suite is based on **pytest**:

```bat
pip install --require-hashes -r requirements.txt
pip install -r requirements-dev.txt
python -m pytest tests
```

They cover every mechanism: loss, latency, jitter, per-direction throttling, corruption,
duplication, filter expressions (lists, ranges, `!`, `>`, `<`, wildcards, `re:`, CIDR, IPv6),
process/destination targeting, SYN dropping, MTU, flapping, NAT expiry, RST injection, latency
spikes, the schedule, the connection log, repeatability (seed), scenarios, the config file, the
summary (PL/EN), UI translations and reproduction (effective seed, event log, report and CLI
command). A separate test also runs the GUI smoke (`smoke_gui.py`, on a fake tkinter), and repo
conventions (naming, no tkinter in the core package, allowed layering) are guarded by tests.

The **CI/CD CLI contract** is guarded separately:
- `tests/test_cli_runtime.py` - exit codes (0/1/3/4/5/6/130/143), `--duration` accuracy (not "to the
  nearest report"), stdout/stderr separation, NDJSON, `-q`/`-v`, `--dry-run`, `--print-config`,
  `--min-packets`, `--duration` precedence over the config file. The reporting loop gets an injected
  clock, so duration tests run in microseconds.
- `tests/test_failsafe.py` - the session stops itself after `duration`, a dead capture thread causes
  a *fail-open* (releasing the driver = network returns), the GUI `_tick` survives an exception, the
  targeting thread never touches tkinter, closing the window always releases the engine.

**GitHub Actions** runs the same tests on every push (`.github/workflows/ci.yml`), on a Linux +
**Windows** matrix: the suite behind a **coverage gate**, the GUI smoke on the fake tkinter,
exit-code assertions, an NDJSON check, `--doctor` and `--license`, and then **an `.exe` build with
a smoke test of the built file** (`--version`, `--simulate`, a bad config -> code 3) plus a check
that the WinDivert driver really shipped next to the exe, with a downloadable artifact.

<!-- ci-jobs:start -->
Every job in that workflow, and what a red one means:

| job | what it does |
|---|---|
| `quick-checks` | three short checks on one machine, each with its own result. **ruff**: dead code, bug shapes, the complexity ceiling and the argument ceiling fail the run, the security family is reported and never blocks. **mypy** over the package. On a pull request also its commit messages and description: English, plain hyphens, nothing private to a machine |
| `semgrep` | the default registry ruleset. ERROR, HIGH and CRITICAL fail the run, the rest is printed |
| `mutations` | breaks each guarded behaviour and proves its test reddens. A pull request runs the entries it touched, the weekly run does all of them |
| `fuzz` | the tests that feed the program random settings, packets, files and clicks, with 15 times as many inputs as a pull request gets and new ones each time. Weekly, and when started by hand |
| `audit` | **pip-audit** against the pinned set. Weekly, to ask whether the world moved under versions that did not, and on a pull request that edits a requirements file, to ask whether the set moved. The weekly run opens an issue, and a pull request that pins something vulnerable simply fails |
| `tests` | the suite, the GUI smoke, the real-Tk render check and the CLI assertions, on Linux and Windows |
| `linux-capture` | the Linux capture on a real kernel: the command line, as root, inside a network namespace of its own. The latency and the loss must reach the target and nothing else. Not required for a merge |
| `build` | the Windows executable, smoke-tested, with the driver check and the licence registry scan |
| `build-linux` | the Linux package on Ubuntu 24.04: the libraries it carries, the program run as a person runs it (command line, window, menu entry) under Xvfb, and a real capture by the packaged program in a namespace of its own. Not required for a merge |
| `cron-issue` | opens an issue when a job of the weekly run fails or is cut short, deduplicated by which jobs failed. A cron is easy to miss and nothing else announces one. It also answers to a hand-fired run, which is the only way to exercise it without waiting for a red Monday. Never runs on a pull request, and never closes an issue by itself |
<!-- ci-jobs:end -->

**Three static checks run beside the tests**, on Linux only, because they read the source rather
than run it. **ruff** fails a pull request on a dead-code or bug-shape finding (`F` and `B`) and
reports the security family (`S`, `ASYNC`) as annotations that never block. Two of its
rules are ceilings rather than opinions: `C90` for how many ways there are through a
function and `PLR0913` for how many arguments it takes, both set to the widest thing
that exists today, so they are silent until something grows past it. **mypy** type-checks
the package. **semgrep** scans with its default registry ruleset and a finding at ERROR, HIGH or
CRITICAL fails the run, while everything below that is printed in full. All three tool versions are
pinned, so a new release of a linter cannot redden a pull request that changed nothing: ruff and
mypy in `requirements-lint.txt`, which CI installs by exact file hashes, and semgrep in
`requirements-scan.txt`, pinned to a version only. Semgrep is the one place where a pin cannot
promise a stable answer anyway, because it downloads its rules when it runs.

**Dependencies are checked from three sides.** The `audit` job runs pip-audit on the runtime and
build set as installed. `review new dependencies` (`.github/workflows/dependency-review.yml`) fails
a pull request that adds a dependency with a known advisory or a licence the project cannot ship.
**OSV-Scanner** (`.github/workflows/osv-scanner.yml`) reads every pinned requirements file against
the OSV database: on `master` and every week it reports to the Security tab, and on a pull request
it fails only when that pull request brings in a new advisory.

One step is worth knowing about because no unit test can do its job: a **GUI render check on real
Tk** under a virtual screen, at the minimum supported 1366x768, **in every language**. It builds
the actual window, walks every page, opens the About window and fails the build when any button is
narrower than it asks to be, which is to say when its text is clipped. A language the runner has
no font for is opened but not measured, and the step says so. Polish labels are longer than
English ones, so that is where layouts break, and it has caught breakage that was invisible in
English.

Releases go out through a second workflow (`.github/workflows/release.yml`) on a `v*` tag. It
refuses a commit CI never passed, checks the tag against `VERSION.txt` and refuses to publish
while the changelogs are still open, all before anything is built. Then it builds and
smoke-tests the exe and, on Ubuntu 24.04, the Linux package (with a real capture in a network
namespace of its own), and opens a **draft** carrying both SPDX SBOMs and the Linux package. It
deliberately publishes no Windows archive: the signing key lives on a hardware card that no
runner can reach, so the archive is signed on the maintainer's machine (`tools/sign_release.py`)
and uploaded from there with the checksums of both archives, and a third workflow then attests
the bytes that actually ship.

A published release therefore carries the zip and the Linux `.tar.gz`, the `SHA256SUMS.txt` this
README tells you to verify, and an SBOM and an attestation bundle for each archive. A full
release carries one more file, the `.msi` installer. A release candidate does not, because
Windows Installer ignores the `-rc.1` and would treat a candidate and its release as the same
version. When a release is published, a fourth workflow downloads it and checks it the way this
README says, and on Ubuntu unpacks the Linux package and runs it.

## Project layout

The code is split into the `beantester/` package. A thin launcher `bean_network_tester.py` stays in
the root, so all existing commands (README, reproduction reports, PyInstaller) work unchanged.

```
bean_network_tester.py   launcher + compatibility facade (re-exports the public API)
beantester/              the implementation package
  core.py                pure per-packet decision core (BeanCore)
  flow_table.py          flow bookkeeping with a hard size limit, for NAT and resets (pure)
  damage.py              how much a session damaged: drop reasons, loss/corruption shares
  engine.py              capture/inject threads, statistics (BeanEngine)
  connlog.py             the session's connection log: one row per flow, and its cap
  eventlog.py           the session's list of events: what changed, and the moments you marked
  wallclock.py           the time of day of a moment the session's own clock measured
  ice.py                 the ICE column: which UDP flows carry STUN, and the path the data takes
  wire.py                how many bytes of data a captured packet carries (payload size targeting)
  stun.py                STUN and TURN messages written and read for the NAT and STUN tool (pure)
  driverwait.py          how long packets waited in the driver's queue before the tool got them
  ownloss.py             the warnings about packets the tool itself lost, each kind at most once in 5 s
  portowner.py           whose a local port is right now: the polled table or the live socket map
  capture_backend.py     which packet-capture driver this platform uses - the one place that knows
  capabilities.py        which system APIs the Tools tab's tools find here - the one place that asks
  matchers.py            filter expressions (list/range/!/>/</wildcard/re:) - shared
                         by the process, IP and port fields; a single source of truth
  settings.py            settings model, config file, apply_settings
  scenario.py  presets.py  filters.py  summary.py  repro.py  views.py
  cli.py                 CLI mode and the GUI/CLI dispatcher
  cliargs.py             the command line's options and how they become settings
  clisignals.py          SIGTERM, Ctrl+Break and a closed console end a run cleanly
  exitcodes.py           EXIT CODES - the CLI/CI-CD contract (single source of truth)
  clilog.py              CLI output: log on stderr ([bean]), data on stdout (text/NDJSON)
  clicontrol.py          a run steered over standard input: --stop-on-stdin-close ends it
                         there, and a test an AI assistant starts gets its settings there
  winenv.py              Windows: admin, elevation (UAC), console detach, DPI
  linuxenv.py            Linux: the window asks for root through polkit (pkexec)
  desktop.py             Linux package: its entry in the desktop's applications menu
  driver.py              WinDivert driver lifecycle + --doctor / --cleanup-driver
  fields.py              FIELD REGISTRY - single source of truth: type, label, unit,
                         range, form section, profile scope, CLI flag
  validators.py          number and range validation (shared by GUI, CLI and config file)
  portmap.py             socket table: local port -> PID (iphlpapi/ctypes; psutil fallback),
                         and every socket with its state for the Tools tab
  adapters.py            network adapters and the route out (iphlpapi/ctypes; on Linux the
                         kernel's tables, sysfs and the resolver's files), for the Tools tab
  proxy.py               the proxy this account and this machine use (winhttp/ctypes and the
                         registry; on Linux gsettings and the environment files), read only,
                         for the Tools tab
  tcpestats.py           what the TCP stack measures for one connection (EStats,
                         iphlpapi/ctypes; on Linux the kernel's tcp_info), for the Tools
                         tab's TCP health
  tcpreset.py            reset one TCP connection (iphlpapi/ctypes; on Linux the kernel's
                         SOCK_DESTROY), for the Connections page's row menu
  tcprow.py              one TCP connection the way Windows names it: the row layouts and
                         finding it in the socket table, without calling Windows
  sockdiag.py            the kernel's own list of TCP sockets on Linux (sock_diag over
                         netlink), read only: where a reset finds the socket it destroys,
                         and one socket's tcp_info for TCP health
  rtnetlink.py           the kernel's tables of adapters, addresses, routes and neighbours on
                         Linux, and a route lookup (what ip route get asks), read only
  netlink.py             the message socket to the Linux kernel under sockdiag and rtnetlink:
                         one request out, its answer read to its end
  icmp.py                one ICMP echo request (iphlpapi/ctypes), for the Tools tab's Ping
                         and the other tools that ping
  icmpsock.py            the same request on Linux, through the system's ping socket or a
                         raw one under sudo
  neighbours.py          the system's neighbour table (arp -a, ip neigh): which addresses of a
                         network answered and with which MAC address, read only, for Devices
  makers.py              who made a device, by the start of its MAC address, from data/makers.txt
  dnsquery.py            one question to one DNS server over UDP, for Where is the problem?
  targeting.py           live target port set: process tree, asks for a rebuild on a miss
  target_resolver.py     rebuilds that port set on its own thread, off the packet path
  upkeep.py              a session's chores (socket table, log size) on their own thread
  socketwatch.py         live local port -> PID from WinDivert SOCKET events (event-driven source)
  jsonfile.py            atomic write + quarantine of corrupted user files
  ladder.py              the path ladder: which addresses a call's scenario blocks, step by step (pure)
  crashlog.py            crash logger: quiet/note/once, quarantine, background report
  appinfo.py             app identity and version reader (one source: VERSION.txt)
  hotkeys.py             keyboard shortcuts: the written form, the rules, the actions (pure)
  globalkeys/            shortcuts that work while another program is in front, per system
  tool_registry.py       which network tools there are, in which order, and what each one needs
  tones.py               the start, stop and failure tones, made in memory as WAV (pure)
  person_helper.py       Linux: the helper that runs as you beside the root window - the
                         desktop's shortcuts (portal or X11), the tones, the menu entry
  i18n.py  paths.py  utils.py  processes.py  synthetic.py  legal.py  scenario_runner.py
  nettools/              the logic behind the Tools tab, one module per tool - no tkinter,
                         so it is tested without a window
  mcp/                   --mcp: AI assistant apps over MCP, on standard input and output
                         only - the protocol, the tools, the tests they start (in the
                         background or in the open window) and the two switches it obeys
  localchannel/          how an assistant's --mcp reaches the OPEN window: a named pipe
                         (Windows) or a unix socket (Linux) only this account can open -
                         nothing on the network
  window/                the next interface, in PySide6: being built, not switched on yet
    core/                everything behind the window, with no toolkit: the form, the session,
                         the samples, the list of connections, the settings, the networks
      shelf.py           how a person arranged a long list: favourites and folded groups
      help.py            the help of a page (F1), the shortcuts and the guide on the website
      guide_paths.py     the addresses of those guides, written by tools/window_guides.py
      support.py         the window that asks for support: when it comes, and only once
      toolbox/           what each tool asks, does and says, one file per tool
    look/                the themes, the sizes and the icons - the only place with raw values
      program_icons.py   the icon of a program, read off the window's thread
    widgets/             the parts every page is built of
      asks.py            what a tool asks before it starts, with its button
      checks.py          a list of what was looked at and how it is
      reading.py         words to read: paragraphs, columns and shortcuts, never markup
    pages/               the pages, and a hidden one that shows every part in every state
      tools.py           the list of the tools: search, groups, favourites
      toolbox/           the page of a tool: one for all of them, and the few that differ
    shell/               the frame around a page: the menu, the session bar, the log, shortcuts
      screens.py         where a window may stand, and what to do when a screen is unplugged
  gui/                   the tkinter interface
    app.py               window composition, state, start/stop, dirty-state
    logview.py           the log box: its queue, its line buffer and its widget
    form.py              form generated from fields.FIELD_DEFS
    form_search.py       matching a typed query against the field registry (pure)
    scaling.py           DPI, scaled pixels, window/chart/tooltip geometry
    wheel.py             mouse-wheel normalisation (a pure function)
    scrollable.py        ScrollableFrame + ONE global wheel dispatcher
    accordion.py         collapsible sections
    ui_state.py          window state persistence (bean_network_tester_ui.json)
    prefs.py             GUI preferences (language, chart, log) stored in ui.json
    keymap.py            the window's keyboard shortcuts, bound from those preferences
    shortcut_rows.py     the Settings rows that record a shortcut
    global_shortcuts.py  what a shortcut pressed in another program does, and when it is on
    global_rows.py       the Settings card of those shortcuts and what the system said
    assistant_rows.py    the Settings card of AI assistants: two switches and the setup text
    assistant_link.py    the window's side of that channel: an assistant's test runs through
                         the window's own form and START, and the person's STOP ends it
    session_control.py   START and STOP (off the window's thread), "Apply changes", what a session runs with
    session_feedback.py  the session's clock beside START, the floating window and the tones
    overlay.py           the small always-on-top window: state, time left, STOP
    sound.py             plays the tones off the window's thread (Linux: via person_helper)
    pages/               page registry: control, stats (3 sub-tabs), conns, toolbox (Tools)
    toolbox/             the Tools tab: one panel per tool of tool_registry.py
    tool_job.py          a tool's work off the window's thread, and what it came to
    field_actions.py     filling a Control-page field from elsewhere (table row menus, Tools tab)
    clipboard.py         copying a whole text, confirmed by reading the clipboard back
    links.py             the Donate and GitHub buttons - the only code that opens a web page
    configure.py         configuring a widget with only the options that really change
    panels/              secondary windows: "About", "Settings" and the pop-out event log
    widgets/             SortableTree (sorting, row diff, row menu), its header (order, hiding and
                         widths of columns, dragging) and copying rows
    table_layouts.py     every table's column layout, kept in ui.json between runs
    table_menu.py        the copy entries of a row's menu, the same in every table
    columns_dialog.py    the "Columns" window: which columns a table shows, and in what order
    model_worker.py      rebuilds a table's model on a worker thread (UI never blocks)
    windows.py           base class and registry for secondary windows
    dialogs.py           dark, in-app replacements for messagebox/simpledialog
    advice.py            what a person can do about a session or a file that did not open
    ladder_dialog.py     the "Path ladder" window and what it fills in
    rates.py             throughput averaging and the peak of each view (pure, testable)
    scope.py             what the numbers on screen cover (one pure verdict)
    crash.py             what the GUI tells the crash logger: report context, breadcrumb
    csv_export.py        the CSV exports and the column names they write
    session_repro.py     what the session ran with: the repro report and "Copy CLI command"
    profile_actions.py   the profile picker: what it lists and shows, save, delete
    summary_strip.py     the sentence(s) in the strip under the title
    header.py            the top line: name, author, running state, settings, Donate and GitHub
    bottom_bar.py        START/STOP with the buttons beside it, and the message log
    banners.py           the red lines under that strip: rights, dropped packets, reach,
                         a test an AI assistant started
    applied.py           what "Apply changes" compares the form with (a pure helper)
    theme.py  chart.py  tooltip.py  profiles.py  icon.py  labels.py
lang/                    translations, one file per language
data/                    makers.txt: the makers of network devices, from the public lists of the
                         IEEE, rebuilt before a release by tools/update_makers.py
python/                  the pytest helper published to PyPI (beannetworktester)
npm/                     the Playwright Test helper published to npm (beannetworktester)
tests/                   pytest tests
smoke_gui.py             GUI smoke on a fake tkinter
BeanNetworkTester.spec   the build recipe (onedir, console, asInvoker)
```

## How it works (in brief)

The core `BeanCore.decide()` is a pure function that decides a packet's fate in order:
targeting -> LAN mode -> blocking (firewall) -> NAT -> RST -> flapping -> MTU -> SYN -> loss -> corruption ->
delay/jitter/spike -> throughput limit (a token bucket with a bounded buffer, optionally from the
schedule) -> duplication. An outage that holds a packet does not end its run through the steps:
the steps after it count from the moment the outage ends. Before the first step, the function notes
where this computer sends, in scope or not, and the NAT step lets answers in by that. The capture thread reads packets and runs the decision. The re-inject
thread sends them at the chosen moment. All randomness goes through one generator (optionally
seeded).

## Notes and limitations

- It modifies traffic matching the filter. For narrower tests use "Target process" or
  "Destination targeting".
- Ping = ICMP: to affect it, pick a filter that includes ICMP.
- A speed limit is hard to see on ping (small packets) - test with a file download.
- Tearing down a real connection (RST) needs a capture driver: WinDivert on Windows, eBPFDivert on
  Linux. The logic is confirmed by tests that run everywhere.
- A tool for testing your own applications and networks.

### Behaviours worth knowing

- **The schedule loops** - after the last step it returns to the first (`2:100:0, 2:500:0` alternates
  2 s at 100 KB/s and 2 s at 500 KB/s, endlessly). Applying a changed schedule mid-session starts
  the cycle from the first step. Applying the same one again, or changing any other setting, leaves
  the cycle where it is.
- **The schedule takes precedence over a fixed limit** - when the "Schedule" field is non-empty the
  "Download/Upload" (KB/s) values are ignored, because throughput comes from the schedule steps.
- **The schedule is optional but must be valid** - an empty field = no schedule, while a bad entry
  (e.g. `1:100`, `2:abc:0`) is reported as an error: the GUI will not start the session and the CLI
  ends with a message. Nothing is silently skipped.
- **Filter expressions are validated** - an invalid entry in the process/IP/port field (e.g.
  `999.1.1.1`, `2000-1000`, `>chrome`, `re:[`) is reported as an error instead of silently doing
  nothing: in the GUI the field turns red with the reason beneath it, and the CLI ends with an
  `error: ...` message. Address comparison is notation-insensitive (a short and a full IPv6 form are
  the same address).
- **Positives add up, exclusions subtract** - `80,443,!8080` means "80 or 443 but not 8080", and
  `!53` alone means "everything except 53". Term order does not matter. Details and edge cases:
  [Filter syntax](#filter-syntax-process--ip--port).
- **Ranges are inclusive on both ends** - `8000-8100` covers 8000 and 8100 (as in nmap/iptables),
  and `80-80` is exactly one port.
- **IP and port in "Destination targeting" combine with AND** - setting both fields narrows to
  traffic that satisfies **both** conditions at once.
- **A very low speed limit = real loss** - with the default buffer (1000 ms) the excess above the
  limit is dropped once the buffer fills and counted in the **"Rate-limit drop"** statistic (a
  separate counter, not "Loss") - that is how a congested link behaves, so the effective loss can
  then be higher than the set "Loss" percentage. Only with `--buffer 0` (an unbounded buffer) does
  the tool's queue grow to its hard cap of **20 000** packets or **512 MB**, and then the excess is
  counted as **"Queue overflow"**. Traffic outside your target has as much room again, so it still
  gets through.
- **An empty Seed field = a random seed** - the program still draws a concrete value and shows it in
  the session panel. In config files the value `-1` means "randomise", so `-1` cannot be used as a
  plain seed (any other number, including a negative one, works normally).
- **Process targeting includes child processes** - a socket belongs to the target if the process
  **that opened it, or any of its ancestors**, matches. That is why `chrome.exe` (or the browser
  window's PID) also catches its network process - which is the one holding all the connections. An
  explicit exclusion wins: `chrome, !chromedriver` will not pull in `chromedriver` via a parent.
- **Process targeting is driven by socket events, not a slow poll.** WinDivert hands us a packet,
  not a PID, so we map a packet to its process by **local port**. On Windows the tool watches the
  system's socket events (connect / bind / accept / close) as they happen, so a new connection **or
  UDP flow** of a program that is **already** in scope is impaired from its very first packet - that
  covers DNS queries and QUIC, each of which takes a fresh port. The exception is the
  program's *first* connection: until it owns at least one socket there is nothing to recognise it
  by, so that one connection goes through untouched. On Linux and in a simulation the tool scans the
  socket table a few times a second instead: the first packets of any brand-new connection can slip
  through, and a very short exchange (one DNS query) can pass whole. Either way the watching runs on its own thread, never
  on the one handling your packets, so it can never turn into lost traffic.
- **If the program under test restarts, aim by NAME, not by process id.** Measured: a target that
  exits and comes back under a new process id is picked up again by itself, and the restart costs
  exactly one connection - the one it opens before it owns any socket. Aiming at a **process id**
  never recovers, because that id named the process that exited: everything after the restart is
  left untouched. A program that Windows later gives the same number is left untouched too - a
  process id only ever means the process that had it when you set the target.
  From the command line the run says so when it happens, and ends with how much of the captured
  traffic was actually in scope. In the window it is the red note under the process field.
- **An exclusion on its own also covers everything the tool cannot identify.** `!chrome` in the
  process field means "impair everything except chrome" - and "everything" includes any connection
  whose owning process could not be determined: protected system processes the tool cannot open,
  and - on the polling fallback - the first packets of a brand-new socket.
  **So do not use an exclusion to protect an application.** If you want one app left alone, name
  the app you DO want broken (`--target thatapp`) - then anything unidentified passes through
  untouched, which is the safe direction. This mirrors `!53` on ports, below.
- **Targeting that catches nothing breaks nothing** - if no matching process has a connection open,
  traffic passes untouched. That covers a program that is not running and one that is running but
  idle. When such a program opens a connection, the tool adds it within milliseconds, so the first
  packets of that connection can pass untouched and the rest is impaired. The program says so
  explicitly (a red note under the field and a log entry), because "a run in which nothing broke"
  looks identical to "the app held up".
- **A bare process name is a substring** - `chrome` also catches `chromedriver.exe`. This is kept on
  purpose (compatibility with old configs). For precision reach for `re:^chrome\.exe$` or the
  exclusion `chrome, !chromedriver`.
- **A target that names every program narrows nothing** - `*.exe`, `exe` or `*` match nearly every
  process that has a connection, so such a run gets the same start-time warning as a run with no
  target at all.
- **A session with nothing to narrow it and no run time impairs every connection on the
  computer** - the browser, a messenger, a remote desktop. The window says so in a red line under
  the bar at the top, on every tab, for as long as such a session runs (and the log once, when it
  starts). A target process, a destination or a run time takes it away.
- **Statistics and Connections show ALL captured traffic by default** - whatever the "Traffic to
  modify" filter passes. Targeting (process / IP / port) decides only **what gets broken**, not what
  is visible in the tables and counters. Two switches in Settings, in the **"Scope"** card, change
  that, and they are not the same thing:
  - **"Show only the targeted traffic"** narrows the counters, the throughput chart, the
    Connections table and the connections CSV to what your targeting selected. It changes what you
    SEE - never what is captured, never what is impaired, and you can flip it at any time.
  - **"Capture only the targeted traffic"** narrows the *capture itself*: the driver stops handing
    over anything but your destination's traffic, so the tabs cover that traffic because there is
    nothing else to cover. It is fixed when the session starts, and it only works for a destination
    the driver's filter language can express - a plain address, a list, a range or a CIDR. A
    wildcard, an `re:` pattern or targeting only a process cannot be pushed down, and then the
    option does nothing. The Scope card says which of the two you are getting **before** you press
    START, the log says it again at start, and the Session panel's **"Capture"** row records it for
    the run.

  Whichever is on, **the note above the counters and above the Connections table says what those
  figures actually cover**, including the case where the capture is narrowed *and* a process target
  is set - the tool then captures your destination's traffic from every process and impairs one
  process's share, so the counters cover more than the impairment does.
  **Three counters stay on the full traffic even with "Show only" on**: "Queue overflow",
  "Dropped at stop" and "Send failed" count packets *this tool* lost, including traffic you never
  targeted, and hiding those would hide the tool's own damage. The statistics CSV does not follow
  the "Show only" switch either - it is an append log, so it carries both totals in separate
  columns - but it does record "Capture only" per row in `capture_narrowed`, because that one
  changes what was counted at all. The reproduction report and `--format json` always carry both
  numbers.
- **The speed limit shapes the AVERAGE** - the token bucket lets short bursts through, so the
  "Download/Upload peak" (averaged over a 1 s window) can be a touch higher than the set limit.
  Duplicates count against the limit (the second copy travels the link too).
- **The window has a maximum size and cannot be maximised** - the layout (two columns + the log bar)
  stops making sense stretched to 4K, so the size is capped and the maximise button removed.
- **Duration counts from START** - changing the field mid-session does nothing (like the traffic
  filter). Once the limit is reached the program simply STOPs and leaves the results on screen.
- **STOP drops the packets waiting in the delay queue** - the end of a session is immediate. At a
  large `latency` this shows as a one-off "gap". It is not a bug.
- **A failure mid-session always ends with the network restored** - if the capture or the inject
  thread dies, or stops making progress for 10 seconds, the engine STOPs itself and releases the
  driver (*fail-open*), instead of holding an open handle no one reaches (this was a real path to
  "the user suddenly has no internet"). The reason goes to the log and the event log. A thread that
  is still stuck after STOP is left behind rather than waited for, and the next START says so in
  the log.
- **Closing the program releases the WinDivert driver** - not after every session (a session restart
  should be instant), but **once, on exit**. As long as the driver is loaded, the kernel holds the
  `WinDivert64.sys` sitting next to the exe open - and then **the program directory cannot be
  removed, even when it looks empty** (Windows lets you delete a file with an open handle: it
  vanishes from the list but stays in *pending delete* and blocks the directory). If something is
  left over, the rescue without a restart is `BeanNetworkTester.exe --cleanup-driver` (or `sc stop
  WinDivert` + `sc delete WinDivert`). On exit the program touches only the `WinDivert` service it
  loads, and leaves it loaded while another copy of this program is using it. `--cleanup-driver`
  also stops `WinDivert1.4` and `WinDivert1.1`, which other programs install.
- **"Duration" and "Traffic to modify" are taken into account only at START** - which is why during
  a session both are **locked** (an editable field that does nothing is worse than a greyed-out one).

## Articles about Bean Network Tester

- [How to Test Applications Under Poor Network Conditions with Bean Network Tester](https://www.softwaretestingmagazine.com/knowledge/how-to-test-applications-under-poor-network-conditions-with-bean-network-tester/) - Software Testing Magazine
- [Symulacja niekorzystnych warunków sieciowych podczas testowania aplikacji z Bean Network Tester](https://testerzy.pl/baza-wiedzy/narzedzia/symulacja-niekorzystnych-warunkow-sieciowych-podczas-testowania-aplikacji-z-bean-network-tester) - testerzy.pl (in Polish)

## Contributing

Contributions are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) explains how to set up the tests
and the conventions the project follows. Please also read the
[Code of Conduct](CODE_OF_CONDUCT.md). Bug reports and feature requests go through the issue
templates, and security issues are handled privately via the [security policy](SECURITY.md).

## Support the project

The project is developed by **DonislawDev** and is free. If the tool saves you time and you want
more features to appear, you can **voluntarily** support its development:

**https://donislawdev.com/support/**

Support is entirely optional - the full functionality works without it. In the program the
**Donate** button leads there (the window header and the About window). The **GitHub** button next
to it opens this project's page.

## Author

**DonislawDev** - https://donislawdev.com/

Bean Network Tester is built with an AI-assisted workflow.

## License

Bean Network Tester is **free and open-source software**, licensed under the **GNU General Public
License, version 3 (GPLv3)** - see the [LICENSE](LICENSE) file.

In short: you are free to use it for any purpose (private or commercial), to study how it works and
change it, and to redistribute copies - including modified ones - provided you pass the program on
under the same GPLv3 terms and make the corresponding source available. The program is provided
"AS IS", with no warranty and no liability on the author's part. The author is **DonislawDev**.

### Trademarks and the figures in the presets

Ookla, Speedtest, Starlink, HughesNet and Viasat are trademarks of their respective owners. They
are named in this project for one reason only: to say **whose published measurements** a preset's
numbers came from. Bean Network Tester is not affiliated with, endorsed by or sponsored by any of
them, and none of their data is redistributed here - only individual figures, cited to their
source, the way any technical document cites one.

### What you make with it is yours

**The GPL covers the program, not your output.** Scenario files you write, saved profiles and
configuration files, reproduction reports, exported CSVs, log files and screenshots are your own
work. Using Bean Network Tester does not put them under the GPL and does not oblige you to publish
anything. Keep them private, ship them with a closed-source product, sell them - your call.

The one thing to keep apart: the example scenarios that come **with** the program, in the
`scenarios/` directory, are part of the project and are GPLv3 like the rest of it. A scenario you
write yourself is not, even if you started from one of them and changed the numbers.

### The packages for tests: MPL-2.0

The code of the `beannetworktester` packages for tests (pip and npm, the part your tests import,
in `python/beannetworktester` and `npm/beannetworktester` here) is under the Mozilla Public License
2.0 (MPL-2.0), not the GPL. You can use it in the tests of any project, closed-source ones
included, and your tests stay yours. If you change one of those files and pass it on, that file
stays under MPL-2.0. The program the packages carry is the same GPLv3 program as everywhere else,
and runs as a program of its own.

## Third-party components

The program uses libraries by other authors, under their own licenses - among them
**[WinDivert](https://www.reqrypt.org/windivert.html)** and
**[PyDivert](https://github.com/ffalcinelli/pydivert)** under **LGPLv3**,
**[psutil](https://github.com/giampaolo/psutil)** (BSD), **[CPython](https://www.python.org/)** (PSF),
**[Tcl/Tk](https://www.tcl-lang.org/)**, **[OpenSSL](https://www.openssl.org/)** (Apache 2.0, in the
Windows zip, for the NAT and STUN tool's TLS - the Linux package uses the system's) and the
**[PyInstaller](https://pyinstaller.org/)** bootloader. The full list, versions and source addresses are in
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md), and the full license texts are in the `licenses/`
directory. From within the program: `--license` (CLI) or the **About** button in the interface.

The LGPL libraries can be replaced with your own interface-compatible versions, and the two are
replaced differently. **WinDivert** is a DLL and a driver loaded from disk at run time, so you swap
the files in `_internal\pydivert\windivert_dll\` - which is why the program is built as **onedir**
rather than as a single file. **PyDivert** is pure Python and is compiled into the .exe, so it is
replaced by rebuilding the program against your version, or by running it from source. Dropping a
modified copy next to the .exe does not work, and
[THIRD-PARTY-NOTICES.md](THIRD-PARTY-NOTICES.md) says so rather than leaving you to find out. GPLv3
is compatible with these components' licenses, and nothing in the project's license restricts the
rights arising from them.

## Privacy: no telemetry

Bean Network Tester **sends nothing on its own**. It has no telemetry, no update checks and no
external services. The tool captures network traffic on your computer - and that data
**never leaves it**. Something goes out only when you ask for it, in three ways.

**A page in your browser** - the support page or the project's page on GitHub, when you click the
button for it.

**The tools on the Tools tab that send something**, each only after you press its button:

- **Ping** sends echo requests to the address you type, from Ping to Stop.
- **NAT and STUN** sends, when you press Check, a few requests to the two servers you type and
  small test packets to this network's own public address.
- **Port scan** sends a TCP connection or a UDP datagram to each port you choose on the address you
  type, and once more to a port that gave no answer and is asked again, from Scan to the end or
  Stop.
- **Devices** sends one empty UDP datagram to every address of the network you choose, two pings to
  each device it finds, and a question for each device's name, from Scan to the end or Stop. The
  names are looked up the way any program does it: your router usually answers, and a DNS server
  outside your network can get the question if this computer uses one. The devices found and the
  names you give them stay in a file on this computer.
- **Where is the problem?** asks, every two seconds (twice a second for the first ten rounds)
  from Check to Stop, your router, the first device of your provider's network, 1.1.1.1
  (Cloudflare) and 8.8.8.8 (Google), your DNS server (for the name of one of those two) and the
  server you type.
- **Lag under load** pings 1.1.1.1 (Cloudflare), or 8.8.8.8 (Google) when that one does not answer,
  four times a second from Measure to the end or Stop. It downloads nothing.
- **Compare servers** asks the servers you type, twice a second from Compare to the end or Stop.

Where a place does not answer pings, the last three open a TCP connection to its port 443 or 80
instead, or to the port you typed, and close it at once. On a network without IPv4, the IPv6
addresses of Cloudflare and Google are asked.

When you type a name instead of an address, the system looks it up first, the way it does for any
program.

**An AI assistant app**, if you add one and turn on **Allow AI assistants to read and plan** in
**Settings > AI assistants**: what Bean Network Tester tells it (test results, program names,
addresses) goes to the AI service that app uses. With the second switch on too, the network checks
it asks for go where it asks. **NAT and STUN** and **Where is the problem?** do not pass on this
network's public addresses, and **Devices** does not pass on hardware (MAC) addresses, public
addresses or the names you gave. More in [AI assistants (MCP)](#ai-assistants-mcp).

## A note on SmartScreen and antivirus

**From 0.5.0 the .exe is signed**, with a certificate whose private key lives on a hardware card
that never leaves the maintainer's desk - so Windows names the publisher instead of saying "Unknown
publisher". Be aware of what that does and does not buy you: a new certificate has no SmartScreen
reputation yet, so a warning can still appear for a while, and some antivirus tools may still raise
a false alarm about a program that asks for administrator rights and loads a network driver. What
changes is that the warning now says who signed it. The **WinDivert driver itself is digitally
signed by its author**. You can still compare the release's SHA-256 checksum (`SHA256SUMS.txt`) to
confirm the file arrived unchanged.

**You can also check what the download contains, not just that it is unchanged.** Every release
archive carries a signed statement listing everything inside it, made by this repository's own
workflow over the exact bytes you downloaded:

```bash
gh attestation verify BeanNetworkTester-v0.5.0-windows-x64.zip -R donislawdev/BeanNetworkTester --predicate-type https://spdx.dev/Document/v2.3
```

A checksum proves the file matches what the release page says. This proves the bill of materials
beside it describes those same bytes, and that the statement was made by a workflow in this
repository rather than by whoever handed you the file.

`--predicate-type` is not optional. Without it `gh` looks for a build-provenance statement and
answers `HTTP 404`, because the archive you download was **signed on the maintainer's machine**,
not built on a runner - the signing key is on a card that no runner can reach. Provenance is
attested for the unsigned build inside the workflow. What travels with the release is the bill
of materials over the signed file.

That command asks GitHub which attestations exist. The proof also ships **as a file**,
`BeanNetworkTester-vX.Y.Z.sigstore.json`, so you can check the archive against evidence that
travelled with it:

```bash
gh attestation verify BeanNetworkTester-v0.5.0-windows-x64.zip --bundle BeanNetworkTester-v0.5.0.sigstore.json --repo donislawdev/BeanNetworkTester --predicate-type https://spdx.dev/Document/v2.3
```

Both extra flags are needed and neither is decoration. `--repo` names the repository the
signing identity has to match. `--predicate-type` is there because this bundle is the **SBOM**
attestation, and `gh` looks for a build-provenance one unless you say otherwise - without it you
get "no attestations found with predicate type", which is the tool being precise rather than
broken. When the file is good it prints nothing and exits 0. Change one byte and it exits 1.

Three statements, and it is worth knowing they answer different questions. The **signature** says
who stands behind the file. The **bundle above** binds this exact archive to its bill of materials,
and it is made after signing, over the bytes you downloaded. The **build provenance** says which
commit and which workflow produced the build that was then signed - it necessarily describes the
unsigned build, because signing changes the bytes, and it lives in this repository's attestation
store rather than in the download.

### What is inside the download, and how to check it

Every release carries an **SBOM** - a list, in the standard SPDX format, of every third-party
component in the build with its version, licence and where its source lives. It is the same list
`BeanNetworkTester.exe --license` prints, in a form a tool can read.

The SBOM is **signed against the archive it describes**, so the two cannot be separated:

```bash
gh attestation verify BeanNetworkTester-vX.Y.Z-windows-x64.zip --repo donislawdev/BeanNetworkTester --predicate-type https://spdx.dev/Document/v2.3
```

A checksum tells you the file arrived unchanged. The attestation tells you that *this* bill of
materials belongs to *this* archive, and that the statement was made by this repository's release
workflow. Leave `--predicate-type` out and `gh` looks for a build-provenance statement instead and
answers `HTTP 404`.
