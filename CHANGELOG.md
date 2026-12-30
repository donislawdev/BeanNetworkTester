# Changelog

All notable changes to Bean Network Tester.
The format follows [Keep a Changelog](https://keepachangelog.com/); versions follow SemVer.

## [Unreleased]

### Added

- **Type the run time the way you say it.** Besides seconds, the "Run time" field and `--duration`
  take `30m`, `1h30m` or `1:30:00`. A settings file takes them too, and what was saved in seconds
  still works.
- **Mark a bug from any page, and say at once what you saw.** While a session runs, "Mark bug" stands
  beside "Stop session" and in the small session window, and `Ctrl+M` does the same. Each bug has a
  number, and you can add a few words then or later. Settings > Shortcuts from any program has a
  shortcut that works while another program is in front: `Alt+Shift+M` on Windows, `Ctrl+Alt+M` on
  Linux. A short sound says that the bug was marked, if sounds are on.
- **One button copies what a bug report needs.** "Copy for bug report" on the Live page copies the
  network with its values, every change with its time, your bugs with the notes, and a command for each
  network a bug was seen in. The name and the addresses of your computer are not in it.
- **You can look up later what was simulated.** Session details now begin with the network, its values
  and the bugs you marked, and "Copy all" takes them too. The list of events says which network ran
  from the start, after each change, and when you saw each bug.
- **AI assistants see how many connections the traffic you chose has**, so they notice sooner that a
  test reaches nothing.
- **Copy one value, and choose what to export from Live.** Each detail of the session has a copy
  button, and so has each counter when you point at it. "Export CSV" lets you choose the counters, the
  speed over time or the events, and still adds a line with the counters to the file that grows.
- **One question about support, once.** On the 14th different day you use the program, after you finish
  something in it, a window asks whether you would like to support its development. It never asks when
  the program starts, and it does not come back. The days are counted only on your computer and are
  sent nowhere.

### Changed

- **The program has a new window.** Its pages stand in a panel on the left, which folds to icons when
  you want more room. "Simulation" is for choosing the network and says in words what will change for
  which programs, "Live" has the charts and the counters, and connections and tools have pages of
  their own. A value you change during a session is marked until you apply it. Settings offer seven
  themes, a size of the interface and a size of the text. F1 explains the page you are on. Your
  settings and the profiles you saved stay.
- **Two tools have clearer names.** "Port check" is now "Is a port free?", and "Sockets" is now "Open
  sockets".
- **You see it when the program cannot keep up, and what you can do about it.** If packets waited too
  long in the Windows driver, a notice above the page says that some may have been lost. Until now only
  the log and the list of events said so. This notice and the others about lost packets now have
  buttons that lead to the two settings that help: the kind of traffic, and capturing only the servers
  you chose.
- **After you stop a session, the program says that your network is back to normal**, how long the
  session was and how many bugs you marked.
- **Times read better.** A session of several days shows "3 d 2:12:05" instead of 74 hours, and one
  shorter than a minute shows tenths of a second.
- **The Linux package starts on older systems**: Ubuntu 22.04, Debian 12 and others with glibc 2.35 or
  newer. The last version needed glibc 2.38.

### Fixed

- **Saving a profile no longer takes more memory.** From the first profile you saved until you closed
  the program, it held about 8 MB it did not need.
- **A raised digit such as ², or a number with thousands of digits, no longer ends in a Python error
  when you type it into a filter.** As a target, a raised digit is a part of a program's name now, and
  a port filter says what is wrong. Ping and "Port scan" say so too when it stands after the `%` of an
  IPv6 address.
- **The short description of your settings says "+100 ms latency", not "+100 ms ping".** The delay is
  added to every packet, on the way out and on the way back, so ping grows by about twice as much.

## [1.3.0] - 2026-12-24

### Added

- **Four new tools on the Tools tab, for home networks and games.** "Devices" lists what is
  connected to your network and marks what is new. "Where is the problem?" says in one sentence
  whether it is your computer, router, provider or the page, and records outages with their times.
  "Lag under load" measures how much slower answers get while somebody downloads. "Compare servers"
  shows which of the servers you type answers best from here. AI assistants can run all four, but do
  not see your public address, the hardware addresses of devices or the names you gave them.
- **The window speaks 16 more languages**: Brazilian Portuguese, Czech, Dutch, French, German,
  Indonesian, Italian, Japanese, Korean, Romanian, Russian, Spanish, Traditional Chinese, Turkish,
  Ukrainian and Vietnamese. On the first start the program picks the language of your system, and
  you can choose another in Settings. If the file of a language is damaged, the window says so and
  keeps the language it has. The command line stays in English.
- **NAT filtering: let in only answers, the way a home router does.** A new switch under
  Advanced (NAT / connections) drops UDP coming from where this computer has not sent first and
  TCP connections it did not try to open itself, so you can see whether a peer-to-peer call or a
  multiplayer game still connects when the other side cannot start. A second switch lets every
  port of an address answer, as some routers do. Dropped packets show as "NAT filtered".
  Command line: `--nat-filter` and `--nat-filter-any-port`.
- **Path ladder for calls.** A "Path ladder..." button next to "Load scenario..." builds a
  scenario that blocks the ways a call takes through the network one at a time (the other
  computer, this network's public address, the TURN server) and then opens them again. AI
  assistants can build the same scenario with the new `path_ladder` MCP tool.
- **Arrange every table your way.** Drag a column heading to move the column, right-click it to
  hide it, or click the button in the table's corner to choose columns from a list. A double click
  on the line between two headings fits the column to its text. The order, the hidden columns and
  the widths are remembered for each table.
- **Five new columns in Connections.** The share of packets lost is shown at once. Average speed,
  the time of the first and the last packet and the kind of network the address belongs to are
  hidden until you choose them. `net:` in the search box finds rows by that kind.
- **More in the tables' right-click menus.** Copy the value you clicked, copy rows with the column
  names, and in Connections show only the rows with that value or hide them. Ctrl+A selects every
  row.

### Changed

- **A new icon**: a network signal with a bean where its dot would be, and two lost packets. It is
  sharp on screens set to 125% or more, where the old one was blurred in the title bar.
- **Tables are easier to read**: striped rows, headings lined up with their columns, and no
  sideways scrollbar when every column fits.
- **Copying rows copies what you see**: the columns on screen, in their order. Saving to CSV has
  not changed.
- **More room for tables in a low window**, such as on a laptop with a 768-pixel-high screen: the
  log at the bottom then shows three lines instead of six. You can still scroll through all of it.
- **Linux is no longer marked as experimental.** The program no longer prints a note about it
  when it starts, and Diagnostics no longer shows it as a warning. What works on Linux has not
  changed.
- **On Linux, a session with a target process says what it can miss.** Which program a new
  connection belongs to is known a moment after it opens, so its first packets can get past the
  target. This was described only in the README.
- **The Chocolatey and WinGet pages describe the whole program**, including the network tools, the
  ways to break a connection, the command line and the server for AI assistants. Until now they named
  little more than lag, packet loss and speed limits.

### Fixed

- **A session that captured nothing no longer reports one packet.** On some Windows 11 computers,
  stopping a session could add a packet that never existed. `--min-packets 1` and
  `--fail-on-no-traffic` then passed although the filter had matched nothing, and the summary said
  "In scope: 0 of 1 captured packets".
- **Polish texts read better.** About 170 labels, tooltips and messages were corrected: grammar,
  quotation marks, sentences that were hard to follow, and names that did not match what is on
  the screen.
- **Chinese texts read better.** About 140 labels, tooltips and messages were corrected: sentences
  that said something else than meant, several words for one thing, and names that did not match
  what is on the screen.
- **In Chinese, lists you choose from no longer cut their longest entry.** The list of profiles and
  "Opened or closed" in Tools > Sockets lost their last characters.
- **The help for "Buffer" no longer says that the speed you set is always reached.** That speed is a
  limit: slower traffic stays slower, whatever the buffer is.
- **The Statistics counter "Buffer overflow" is now "Queue overflow".** It counts packets lost
  because the tool's own latency queue was full, not because of the "Buffer" you set for the speed
  limit. That one has its own counter, "Rate-limit drop".
- **A session with a time limit now always ends on time.** Selecting text in the console, which
  pauses it, or a slow answer from the system about open ports could keep the session running, and
  your network impaired, past `--duration`.
- **Other programs keep their connection when the target is slowed so much that the packet queue
  fills up.** Their packets used to be dropped together with the target's.
- **The packet queue is also limited to 512 MB**, so a long delay on very fast traffic can no longer
  take more than a gigabyte of memory.
- **The Connections table shows TCP and UDP traffic to the same address and port as two rows.** They
  were added together under one protocol name.
- **Very long sessions no longer pause the traffic for a moment** when the oldest connections are
  removed from a full Connections table.
- **"Target this process" and "Leave this process alone" now mean only that program.** A name that is
  part of another one, such as `host.exe` in `svchost.exe`, also picked the other program, and a
  name such as `1234` or `render,worker` was read as a process ID or as two names. The target is
  then written as an exact match, and the log says so.
- **More regular expressions that could hold up your traffic for seconds are refused.** A pattern
  such as `re:^(b+)+$` was accepted, because it was tried only on digits and on the letter `a`.
- **Stop works at once in Ping, NAT and STUN and Port scan while a name is being looked up.** A DNS
  server that did not answer held them for many seconds, and the next run waited behind it.
- **A name that leads to an address no single computer has, such as `0.0.0.0`, is refused with the
  reason** in Ping, NAT and STUN and Port scan, as it already was when you typed the address.
- **Ping's line about the session follows the target.** After "Apply changes" it still said what was
  true for the target before.
- **Setting the computer's clock back no longer stops Ping** for as long as the clock went back.
- **TCP health never watches more than 20 connections.** Adding many of them quickly let more in. A
  connection that could not be added is now named in the log.
- **The window closes at once when you quit.** It could stand there for a few seconds without
  answering while the session stopped and the driver was unloaded.
- **A session started right after another one ended no longer fails now and then on Windows** with
  "[WinError 1058] The service cannot be started". It mostly hit scripts that run one session
  after another.
- **When Windows has the WinDivert driver's service disabled, the program now says what to do.**
  Until now it showed only the Windows error, and START kept failing until you closed the window.
- **A damaged settings or profiles file no longer keeps the window from opening.** A value of the
  wrong kind, or a number hundreds of digits long, stopped the program at startup. Now that value
  is replaced by its default (a damaged profile is skipped) and everything else in the file is kept.
- **The command that repeats a session now works for a program name that starts with a dash**, such
  as `-x.exe`. The copied command was refused with "expected one argument".
- **The connections table no longer stops refreshing** when the row limit in Settings is `inf` or a
  number too large to use. The default limit applies until you correct it.
- **Columns get narrower again when you make the window smaller.** They stayed as wide as in the
  largest window, so the table had to be scrolled sideways.
- **Copying tens of thousands of rows no longer freezes the window.**
- **The log at the bottom no longer stops when the number of lines to keep has a fraction**, such as
  `50.5`. The fraction is now left out.

## [1.2.0] - 2026-12-14

### Added

- **AI assistants (MCP), off unless you turn them on.** Two switches in Settings > AI
  assistants: one lets assistant apps (`--mcp`) read and plan tests, the other run tests on a
  program, address or port (never their own app unless you agree) and Ping, Port scan and NAT
  and STUN, which keeps your public address from them.
  Their real tests run in the open window, where STOP ends them; otherwise Windows needs the
  assistant app as administrator. Simulated and background tests run apart. Switching off or
  quitting the assistant stops what it started. Nothing listens on the network.
- **Start the program from the Python package.** `pip install beannetworktester` now also
  installs a `beannetworktester` command, which starts the program the package carries:
  `beannetworktester` opens its window, `beannetworktester --mcp` serves an AI assistant app.
  With uv, `uvx beannetworktester --mcp` needs no install first. The program is also listed in
  the official MCP Registry, where assistant apps can find it.
- **Start and stop a session from a game or any other program.** Settings > Shortcuts from any
  program turns on shortcuts that work while another program is in front: START / STOP, the
  session window, and three that switch to a profile you pick. Each needs two of `Ctrl`, `Alt`
  and `Shift` (`Alt+Shift+S` starts and stops on Windows, `Ctrl+Alt+S` on Linux), and Settings
  says whether each one works or another program already has it. They are off until you turn
  them on, because each combination is taken from every other program while Bean Network
  Tester runs.
- **On Linux with Wayland, the desktop assigns these shortcuts.** Turning them on may open the
  desktop's own window for adding them, and Settings shows the combination it assigned, which
  can differ from yours. The desktop assigns them only to programs in its applications menu, so
  turning them on adds Bean Network Tester there, and turning them off offers to remove it.
  Ubuntu 24.04 cannot assign them under Wayland.
- **Keyboard shortcuts you can change.** Settings has a new "Keyboard shortcuts" card: click a
  box and press the keys, or press Backspace to remove a shortcut. START / STOP is now
  `Ctrl+E` instead of `F5`, which was easy to press by accident; `Ctrl+L` no longer clears the
  log unless you give it that shortcut. New: `Ctrl+Tab` / `Ctrl+Shift+Tab` move between tabs,
  `Ctrl+,` opens Settings and `Ctrl+T` turns the session window on or off. A shortcut pressed
  in a text field no longer also changes the text there.
- **How long the session has left.** Next to START / STOP the window shows the time left of the
  run time, or how long the session has been running when it has no time limit.
- **A session window above other programs** (off unless you turn it on in Settings): while a
  session runs, a small window shows the time and a STOP button. It goes away at STOP. Drag it
  anywhere.
- **Start and stop sounds** (off unless you turn them on): three short notes going up when a
  session starts, two lower notes going down when it stops, and a low double note when START
  fails.

### Fixed

- **A proxy password with a `;` in it is hidden whole.** The Adapters tool on the Tools tab, and
  a report with the proxy settings added, showed the user name and the part of the password
  before the `;`.
- **The test packages slow a `localhost` server in the browser on Linux too.** A server given as
  `localhost` is now slowed on both of the computer's own addresses, 127.0.0.1 and ::1. On Linux,
  the system often names only 127.0.0.1 for `localhost`. Chromium reaches a server that listens
  on both over ::1, so the page loaded at full speed. The npm README's own example did this. The
  fix is in both the PyPI and the npm package.

- **The test packages say how the program ended when it had to be stopped by force.** When the
  program does not end at the end of a test, the package asks it to end and, if needed, ends it.
  The test's error then said "exit code null" in the npm package, and a negative number such as
  "exit code -15" in the PyPI package. It now names the signal that ended the program, for
  example "stopped by signal SIGTERM". On Windows this is the case for every forced end from
  the npm package.

- **On Linux, stopping a run no longer writes an entry to the crash log.** Now and then, an
  ordinary stop added a "Divert handle is not open" entry to the crash log, although nothing
  had gone wrong. The run itself and its traffic were not affected.

- **On Linux, the program no longer promises that the next session always removes the eBPF
  programs of a killed session.** `--cleanup-driver`, the note in the Diagnostics tool and the
  README said so. Inside a container, such as the Docker image used as a sidecar, they can stay
  for as long as the network the session ran in exists. They let traffic through all the
  while: within about 3 seconds of the kill, traffic flows normally, as before. The text now
  says so.

## [1.1.0] - 2026-11-28

### Added

- **"All traffic except loopback".** A new choice under "Traffic to modify"
  (`--filter no-loopback`) captures everything that goes over the network, so your settings act
  on it as with "All traffic", and leaves alone the programs on this computer that talk to
  each other: a local development server, a database, a tool that reaches its own background
  process over 127.0.0.1. A connection to the computer's own network address counts as
  loopback too. That traffic does not even reach the tool, so a busy local database no longer
  uses up what the session can handle.

- **The log says when the traffic filter leaves a setting nothing to work on.** For example
  SYN drop with "UDP only" (only TCP has a SYN), Download with "Outbound only", a port with
  "ICMP only" (ping has no ports), or call targeting with "TCP only". The line names each
  setting and the section it is in, and says what to do: choose another option under "Traffic
  to modify", or clear the setting. The run still starts.

- **Tools: Port scan.** A new tool in the Network group shows which ports of another
  computer answer. Type an address or a name and the ports, or fill in the common ports,
  1-1024 or every port, tick TCP or UDP, and press "Scan". Each port reads open, closed or no
  answer, with its usual service, and a line above the table explains the result. A computer
  behind a router is scanned slowly so its router is not flooded, and a long scan asks first.
  An unreachable address ends the scan early. It sends only to the address you type.

- **Tools: Port check can check every port.** "All ports" checks ports 1 to 65535 in a few
  seconds to about a minute. The status line says how far it is, and "Stop" ends it early.
  Ports next to each other with the same result are one row (`49152-49999`), "Hide free
  ports" leaves the rest, and the new "listens on" column says where the program holding a
  port waits: all networks, this computer only, or one network adapter. "Save CSV" saves the
  rows on screen. Where Windows may log every permitted connection, the tool asks before
  checking thousands of ports.

- **Tools: more from the Sockets table.** "Show" lists only the sockets that are listening, the
  connections, or the ones that opened or closed since the tab was first read. Press "Mark
  now", then start your program, to see what it opens and closes. The new "opened" column
  says when a program opened its socket (on Linux, when the table first saw it), and
  svchost.exe shows the service it runs for, such as
  `svchost.exe (Dnscache)`. "Save CSV" writes the rows on screen to a file, and the row menu
  can reset a connection, as on the Connections page.

- **Payload size targeting.** A new card on the Control page aims the impairments at packets
  by how many bytes of data they carry, with one field for UDP and one for TCP
  (`--payload-udp`, `--payload-tcp`). Both take the usual filter syntax: `64-1472` leaves a
  game's small keepalives alone, and `!0` on TCP leaves bare acknowledgements alone. Filling
  in one field leaves the other protocol untouched.

- **A link outage can hold packets instead of dropping them.** Tick "Hold packets during an
  outage and deliver them when it ends" in the Link outages card (`--flap-hold`) and packets
  that arrive during an outage wait and arrive together when it ends, in order, as after a
  Wi-Fi handover. Latency is added after the wait and a speed limit spreads the burst out.
  One outage holds at most 10,000 packets. The Statistics page and the stats CSV count them
  as "Delayed by outage" (`held_link_outage`), a total that only grows. "Queued" shows how
  many are waiting right now.

- **Tools: the Sockets table can refresh itself.** Tick "Refresh automatically" and choose
  1, 2 or 5 seconds. It then reads itself while the tab is on screen: on another tab, or
  with the window minimized, nothing is read. A socket that appeared is green for a few
  seconds, "new" in the new "change" column, and one that closed stays a few seconds,
  grey, "closed" and the time. A TIME_WAIT row, what a closed connection
  leaves behind, is neither. A connection open only between two reads is never shown.
  With tens of thousands of sockets it reads less often.

- **Tools: NAT and STUN, how this network's router treats a call.** Press **Start** and in a
  few seconds the table shows this computer's public address, whether the router keeps one
  public port for every server, whether devices behind it reach each other through it, and
  on which transports a TURN server answers. A line above the table then says what it can
  mean for a call. Right-click a row to copy the public address. The servers can be changed
  from Cloudflare's. Nothing goes out before Start, and About and `--license`
  list the tool among what the program sends.

- **NAT and STUN asks the TURN server over TLS too.** The TURN rows include TLS on 5349 and
  443 (and on a typed port), with the server's certificate checked the way a call app checks
  it: a certificate this computer does not trust can mean a proxy or a firewall that reads
  TLS. The line above the table says when the TURN server answers only over TCP or TLS, or
  only over TLS. The Windows zip includes OpenSSL for this, and the Linux package uses the
  system's.

- **Connections: an ICE column shows which path a call takes.** For a call or another ICE
  connection (WebRTC and the like), the column says what each connection is: LAN (to this
  network), NAT (to this network's own public address, which the router sends back in), WAN
  (to someone else's public address), TURN (to a relay) or STUN (a question to a STUN
  server). The program reads the STUN messages it captures and sends nothing. Search with
  `ice:turn` to see the relays only. A TURN relay over TCP or TLS is not recognised.

- **The event log says when a call moves to another path.** A PATH entry, for example
  `ICE path: LAN 192.168.0.20:50000 -> TURN 203.0.113.10:3478`, names the path that now
  carries the call's data, also in the reproduction report. A path is the address and port
  at the other end, so two connections to one relay port are one path. The entry also says
  when data stops and comes back. A path the session blocks is never named: it delivers
  nothing. A call already going when the session started gets its labels a few seconds
  later, through a relay too.

- **The ICE column in the CSV, in `--log-conns` and in a saved column layout.** The
  connections CSV has a new last column, `ice`, and `--log-conns` ends the line of such a
  connection with `ice=TURN`. If you chose which columns the table shows, the new column is
  shown once; hide it and it stays hidden.

- **Impair one part of a call.** Three new switches, in "Call targeting (ICE)" on the
  Control page and as `--call-checks`, `--call-turn-control` and `--call-media`, aim every
  impairment at one part of the calls that use ICE (WebRTC and the like): the STUN checks
  (a call whose consent checks get no answers), the TURN control messages (a relay that
  runs out), or the media (a call already going that looks connected while its picture
  freezes). Every program's STUN counts as a check. QUIC and VPNs are left alone. A call
  over TCP is not recognised.

- **The Call targeting card says when nothing ticked has matched.** A red line in the card
  shows while no packet of a ticked part has matched the targeting (the target process and
  the destination count too), because such a session impairs nothing.

- **A Docker image (experimental).** From 1.1.0 every stable release is also
  `ghcr.io/donislawdev/beannetworktester`, tagged with its version and `latest`. Release
  candidates get none. It is the Linux command line, unchanged, for x86_64. Started in another
  container's network (`--network container:<name>`, or `network_mode: "service:<name>"` in
  Docker Compose), it slows down every program in that network, unless `--dst-ip`, `--dst-port`
  or `--target` narrow it. It needs `--cap-add BPF --cap-add PERFMON --cap-add NET_ADMIN`, not
  `--privileged`. The README's "Docker image" section covers one program, the Linux host, Docker
  Desktop and Apple silicon.
- **`beannetworktester` on PyPI, for tests.** From 1.1.0 every stable release is also a Python
  package: `pip install beannetworktester`. In pytest, the `bad_network` fixture slows the real
  network for one test, aimed at a server (`server="http://localhost:3000"`), an API's port or
  a process, and stops when the test ends. It works with Playwright for Python and any Python code, on
  Windows x64 and Linux x64, and carries the release's own program. It needs administrator
  rights on Windows, and root or `sudo` without a password on Linux, as on GitHub's runners.
- **`beannetworktester` on npm, for Playwright Test.** From 1.1.0 every stable release is also
  an npm package: `npm install --save-dev beannetworktester`. Import `test` from
  `beannetworktester/playwright`, and the `badNetwork` fixture slows the real network for one
  test, aimed at a server, an API's port or the test's own browser, in Chromium, Firefox and
  WebKit alike, WebSockets included. It stops when the test ends and attaches its summary to the report. The
  program comes in a package of its own for Windows x64 and Linux x64. It needs the same rights
  as the Python package.
- **The packages for tests are under MPL-2.0.** The code of both `beannetworktester` packages, the
  part your tests import, is under the Mozilla Public License 2.0, so it can be used in the tests of
  any project, closed-source ones included. The program they carry stays under GPLv3.
- **`--stop-on-stdin-close`, and a `start` record in `--format json`.** For a program that
  starts this one, such as a test runner. With the flag, the session ends when its standard
  input closes, as a normal end with a summary whose `stop_reason` is `stdin`. If the program
  that started it dies, the session ends at once instead of running on until `--duration`. In
  `--format json` the first line is now a `start` object, written once the capture is running,
  so that program knows when to send the traffic it wants slowed.

### Changed

- **New names in "Traffic to modify".** The first choice reads "All traffic, loopback included
  (TCP, UDP, ICMP)" instead of "Both directions (TCP+UDP+ICMP)", next to the new "All traffic
  except loopback". What it captures, and `--filter both`, are unchanged.

- **Exporting a table asks where to save it.** "Export connections CSV", and "Save CSV" on
  Sockets, Port check and Port scan, open a save window with a name that carries the date and
  time, in the folder you used last, so a new export no longer replaces the previous one
  unless you choose that file. The button is unavailable while the table is empty. "Export CSV" on Statistics still adds a row
  to its one file in your own folder.

- **Profiles ask before they are lost.** Saving under the name of one of your profiles asks
  before it replaces it, and "Delete" asks before it removes one. Enter answers "No". Once you
  change a value the profile sets, the list shows "(changed)" after its name.

- **The bar at the top says what runs and what is waiting.** During a session, after you
  change something, it reads "Active: ... After "Apply changes": ...", so you can tell what
  runs now from what starts after you apply. With no session it always starts with
  "Preview:", and a field with an error is left out of it. A text longer than the bar ends
  with "..." and shows in full when you point at it.

- **A session that reaches every connection says so on every tab.** With no target, no
  destination and no run time, a red line under the bar says that the session impairs every
  connection on this computer, for as long as it runs. The log says it once the session has
  started - not before a START that then fails.

- **The log at the bottom wraps long lines,** so warnings, errors and the paths of saved
  files can be read to the end.

- **Ping's button reads "Ping" and NAT and STUN's reads "Check",** so neither looks like the
  session's START beside it.

- **A refused START says first what to do.** The message begins with the advice and puts the
  system's own error under "Technical details". On Linux it says to close the program and open
  it again, then type your password when it asks (or to start it with sudo), and the red line
  at the top no longer names an internal part.

- **What needs a session says so.** "Apply changes" and "Mark bug moment" are unavailable
  while no session runs, and "Copy CLI command" says when it copied the command for the
  settings in the form. The Events table says what will appear in it, and the Connections
  table says to press START when no session runs.

- **Clearer messages.** A regular expression that does not work says why, for example that a
  "(" has no ")", and the hint about escaping a comma appears only where a comma cut the
  pattern in two. A file that is not valid JSON is refused with its line and column. Tools >
  Diagnostics shows a healthy row's values in the window's language. Closing the window asks
  about the "session", as everything else calls it, the upload fields read "Upload latency"
  and so on, and two section titles are shorter (the syntax stays under "?").

- **Charts and boxes.** Chart axes count in even steps, such as 0, 10, 20, 30, 40, and an
  empty Ping chart no longer shows "-0". Port scan shows how many ports its box holds, and
  the "Buffer" box is as wide as the other numbers.

- **Tools: Sockets shows a remote address only where there is one.** On Windows a TCP socket
  that is bound to a port and not connected yet showed "0.0.0.0" and port 0 as its other
  end. It now shows none, as a listening socket always did. A socket whose row names
  another end is shown with it, whatever state Windows reports for it.

- **Tools: the tools are in three groups.** A row of tabs above the tools: **Network**
  (Ping, NAT and STUN), **This computer** (Sockets, TCP health, Port check, Adapters) and
  **This program** (Filter tester, Diagnostics). Each group remembers the tool you left open
  in it, and the program opens on the tool you used last, as before.

- **Connections: "impaired?" says how much of a connection was in scope.** A connection
  with only some of its packets in scope shows the share, such as 97%, instead of "yes":
  a call with only its checks targeted, or a connection that was already open when a
  target was set. "yes" now means all of its packets. The connections CSV has a new last
  column, `packets_in_scope`, and its `impaired` column keeps "yes" for any packet in
  scope. The connections in `--format json` and in the reproduction report carry
  `scoped_packets`.

- **The command line says when any targeting caught nothing.** At the end of a run, "the
  targeting caught nothing" now also covers a destination nobody talked to, the IPv4 and
  IPv6 switches and the call switches, not only a process target. The `In scope` line names
  them too.

### Fixed

- **A scenario step no longer changes what the session says about its traffic filter.** A step
  that sets the traffic filter, the seed or the run time is ignored, as the warning on opening
  the file says. Until now the warnings about the filter and the event log still described
  that step's filter, although the session kept the one it started with.

- **The tooltip of "Traffic to modify" names the right section.** It sent you to "Target
  destination" (in Polish and Chinese, to other names that do not exist either). It now says
  "Destination targeting", the section that takes a single port or address.

- **Saving a CSV can no longer be redirected into another file.** The Connections export and
  the Sockets table's "Save CSV" first wrote to a temporary file whose name was known in
  advance, and followed a link someone had placed under that name. With the rights the program
  runs with, that could overwrite another file. Each save now creates a temporary file of its
  own.

- **Linux: under sudo, saving settings can no longer be redirected into another file.** The
  window state, profiles, saved configurations and reproduction reports were
  written through a temporary file that was handed to you and then opened again by its name.
  Any program running under your account could swap it for a link in between, and this
  program, running as root, wrote through that link. Each save now writes the file first and
  hands it to you after.

- **"Show only the targeted traffic" counts only the packets in scope.** After the target
  changed during a session, the downloaded and uploaded figures, the chart and the CSV kept
  counting the connections of the old target until the session ended. Now each packet counts
  by whether it was in scope.

- **The translated READMEs name all four capabilities a Linux capture needs.** Exit code 7 in
  the seven translations listed three of them, without CAP_PERFMON. `--simulate` there no
  longer speaks of WinDivert, which Linux does not use.

- **A damaged column layout in the window state file no longer stops the program from
  starting.** A column entry the program cannot read is left out, and with none left the
  Connections table shows every column.

- **Filter tester: an empty Blocked IP or Blocked port field no longer reads "Matches".**
  The tester said "Matches" and "An empty field matches everything", but a session blocks
  nothing by an empty block field. Now it says "Does not match" and that an empty block
  field blocks nothing. An empty target or destination field still matches everything,
  as a session treats it.

- **Long lines of notes are no longer cut at the right edge.** The last letters of a long
  line could be cut off: in the status line and notes of every tool on the Tools tab, the
  notes above the Statistics and Connections tables, the notes and red lines of the Control
  page and Settings (a value not accepted, no process matching the target) and the About
  window. On Linux the Polish note under "Clean up the driver" lost its last letters. These
  lines now wrap a little earlier, inside the window, also on a scaled-up display.

- **Linux, experimental: one clear message when a capture starts without the rights.** Two
  lines from the BPF library came before the program's own message, and the second one said
  to make sure the kernel supports BPF, which it does. Now only the program's message is
  shown: it names the rights a capture needs, and the exit code is 7 as before. When the
  program has the rights and the kernel still refuses, the library's lines are still shown,
  because then they say why.

- **`--simulate`, `--dry-run` and the help for `--simulate` and `--doctor` no longer name
  WinDivert on Linux.** `--simulate` said "no WinDivert", and `--dry-run` and the two help
  lines named WinDivert or administrator rights. They now say "capture driver" and
  "rights", which fit both Windows and Linux.

- **TCP reset (RST) resets a connection that opens while it is on.** A connection a
  program made after the reset was switched on never opened: its connect attempt waited
  until it timed out, and the counters showed resets that the program never received.
  Now the connection opens and is reset, so the program sees "connection reset", the
  same as a connection that was already open. On Windows and Linux.

- **Linux, experimental: no crash report when the window opens without administrator
  rights.** When the copy started as administrator could not reach your screen, the
  window opened without administrator rights as it should, but the terminal first said
  "The window could not open", then that pkexec did not start the window, and a crash
  report was left in your data folder. Now one line says that the window could not open
  as administrator and opens without administrator rights, and no crash report is left.

- **Port check no longer says Free when Windows did not list its sockets.** Windows keeps
  four lists of sockets (TCP and UDP, IPv4 and IPv6), and one of them can fail to load
  while the others load. The rows of that list read Free or Reserved by Windows, although
  the list that names a program holding the port was missing. They now read Unknown, the
  count above the table shows them as unknown instead of not free, and a line above the
  table says which list is missing. Press Check again.

- **Linux, experimental: Port check names a server that listens on both IP versions.** A
  server on `[::]` that takes IPv4 connections too, as Node does, showed its IPv4 row as
  "In use (owner not shown)". That row now names the program, as on Windows. Once such a
  server stops, its IPv4 port reads Closing while its last connections finish, like its
  IPv6 port. While an earlier IPv4 connection on the port is still closing, the IPv4 row
  reads Closing too, and a server on `[::]` that takes IPv6 only is not named there.

- **Linux, experimental: Ping over IPv6 shows the real round trip.** Each reply read up to
  about 10 ms too long: the time the program spent preparing the request was counted as time
  on the network. IPv4 was not affected.

- **TCP health on Windows: Data sent counts what really went out.** On a connection that lost
  data it read up to about 5% too much, and a little too much without losses: Windows' own
  count of the data sent includes bytes that never left. It is now the data the other end
  confirmed, the data still on its way and the data sent again.

- **TCP health: counts that pass 4 GiB more than once stay whole.** On a long watch, a count
  that went past its limit a second time read 4 GiB too little for each time after the first.
  On Windows that is the data sent again (the Resent column), and with it Data sent.

- **Linux, experimental: the right capabilities for capturing without root.** Capturing
  needs CAP_BPF, CAP_PERFMON, CAP_NET_ADMIN and CAP_NET_RAW. The program asked only for
  CAP_BPF, CAP_NET_ADMIN and CAP_NET_RAW: with just those, START was refused, and the
  message asked for the same three. Diagnostics, `--doctor`, the messages and the README
  now name all four.

- **Linux, experimental: a session that cannot put packets back stops and says why.**
  Without CAP_NET_RAW a session started, held all of its target's traffic and ended "ok".
  It now stops at the first such packet with exit code 7, the code for missing rights, and
  says which capability is missing.

- **Linux, experimental: root without the capabilities is told so.** In a container started
  without them, Diagnostics said capturing was allowed, and a refused START blamed the
  kernel's security policy. Both now say that root is missing the capabilities, and a
  refused START ends with exit code 7, the code for missing rights, instead of 1.

- **Linux, experimental: what happens after a killed session, said as it is.** Diagnostics
  said the kernel removes a killed session's programs within about 3 seconds. Traffic does
  flow normally again within about 3 seconds, but the programs stay until the next session
  removes them. A session that stops removes its own at once.

- **The `--preset` example in `--help` works.** It showed `--preset 3g`, which the program
  refuses as an unknown preset. It now shows `--preset presets.3g`. A preset is given by its id,
  such as `presets.3g`, or by its name in any language of the window, such as "3G network".

### Docs

- **The README's "Filter syntax" chapter says what the parser does.** An empty place between two
  commas is skipped, so `80,,443` is read as `80,443`. Only a `!` with nothing after it, as in
  `80,!`, is refused. A comma left without a backslash in a `re:` pattern splits it into two
  patterns that both load, with no warning. In every language of the README.

- **The README's feature list names the network tools.** A new line lists what the Tools tab
  offers: a continuous ping with a chart, jitter and packet loss, a TCP and UDP port scanner, a
  NAT and TURN check for calls, the sockets of this computer with their programs, a check of
  which local ports are free, the health of each TCP connection and the network adapters. The
  "No telemetry" line is now short; what each network tool sends, and when, is still said in
  the Tools tab's description and in "Privacy: no telemetry". In every language of the README.

- **The README's Linux section names every tool that works there.** NAT and STUN and Port scan
  work on Linux too, and the list of the Tools tab's tools in that section now says so.

## [1.0.0] - 2026-11-03

### Added

- **Linux, experimental: the command line impairs real traffic.** From source, on Linux 5.10
  or newer with BTF, it captures through pydivert's eBPFDivert. It needs root or CAP_BPF,
  CAP_NET_ADMIN and CAP_NET_RAW, or it stops with exit code 7. `--doctor` shows what is
  missing and ends with exit code 1. Under overload, the log, the JSON counters and the
  repro report count the packets that went around the tool and those the driver dropped.
  `--target` reads the socket table, so a new connection's first exchange can pass first.
  `--cleanup-driver` has nothing to do: the kernel cleans up.

- **Linux, experimental: the window.** Start it with sudo, or a red line says it cannot
  capture, and a refused START says what to do. The Statistics page and its CSV count
  packets that went around the tool and those the driver dropped, with a red line while
  either grows. Its files stay yours, and GitHub and Donate print the address instead of
  starting a browser as root.

- **Linux, experimental: Diagnostics speaks of Linux.** Its help explains what stops a
  session there - capture rights, the kernel, BTF and pydivert - and what to do, and
  **Clean up the driver** says why there is nothing to clean up.

- **Linux, experimental: Ping works.** It sends through the system's ping socket, which needs
  no sudo where the system lets your group send pings (`net.ipv4.ping_group_range`), and under
  sudo through a raw socket, so it works on Ubuntu 24.04 too. Replies, losses and what a router
  answers show as on Windows, and the round trip is the kernel's own. Where it may not send,
  the tab says how to allow it. An IPv6 zone can be an interface's name (`fe80::1%eth0`), and
  **Ping this address** works in the row menus. Its tips and help name Windows only where
  Windows differs.

- **Linux, experimental: Reset this connection works.** On the Connections page it resets TCP
  connections over IPv4 and IPv6, as root or with CAP_NET_ADMIN. The program using the
  connection gets `ECONNABORTED` and the other end a reset, which heavy loss in a session can
  drop on the way, as on Windows. A connection still opening or closing is not reset. Where the
  kernel cannot reset connections (WSL's), the entry is greyed out. A connection missing from
  the system's list has closed or belongs to another network namespace, such as a container's.

- **Linux, experimental: Adapters and its Proxy row work, without sudo.** The adapters, their
  addresses, gateways and the route to the internet are what `ip addr` and `ip route` show,
  and each DNS server is listed at the adapter its questions leave through. The Proxy row
  shows the desktop's proxy settings (GNOME) and the proxy variables in `/etc/environment`
  and the `environment.d` folders, also under sudo as yours. **Add network adapters** and
  **Add proxy settings** in Diagnostics work too.

- **Linux, experimental: TCP health works, without sudo.** It shows what the kernel keeps for a
  connection, as `ss -ti` does, also for other users' programs, and **Show TCP health** works
  in the row menus. Linux keeps no newest or highest round trip and counts no fast resends or
  duplicate ACKs, so those rows are not there. It does count the segments sent again, in a
  row of its own. The lowest round trip is the lowest of the last 5 minutes, and timeouts are
  counted from Linux 6.7 on.

- **Linux, experimental: the window asks for the administrator password.** Started without
  sudo, it shows the desktop's own password dialog, as Windows shows UAC, and opens as root.
  **Cancel** opens it without root, as before. Where there is no such dialog, as in WSL or over
  ssh, it opens without root at once. `BEAN_NO_ELEVATE=1` turns the question off. The files it
  saves stay yours, as under sudo.

- **Linux, experimental: a package to download.** Each release now carries
  `BeanNetworkTester-vX.Y.Z-linux-x64.tar.gz`: unpack it and run `./BeanNetworkTester`, with no
  Python to install. It runs on Ubuntu 24.04 and 26.04 and other systems with glibc 2.38 or
  newer. `--install-desktop` adds it to the applications menu, and `--remove-desktop` removes
  it. Your files go to `~/.config/BeanNetworkTester`. `SHA256SUMS.txt` and an attestation
  check the download, as for the zip.

- **Linux: a window the desktop can tell apart.** The window now has a class of its own, not
  the "Tk" every Tk program shares, so the desktop does not group it with other Tk windows.
  When the window cannot open because the system lacks a library it needs, the line names
  that library instead of saying tkinter is missing, and the command line still works.

- **Ping on the Tools tab, to see the session's latency and loss arrive.** Type an address or a
  name and press **Start**: each ping is a row with its round trip and what came back, the last
  60 are charted, and the totals say what was lost. The ping goes on while another tab is in
  front. A line says what the running session does to these pings. **Ping this address** in
  the row menu of Sockets and Connections pings the far end. It sends echo requests only to
  the address you type, from Start to Stop.

- **Ping compares the time before and after a session change.** When the session starts,
  stops or gets its changes applied during a ping, the numbers show the time since then and
  how much the round trip and the loss moved, and the chart marks the moment. Ping also
  shows the jitter, the round trip 95% of replies stayed within and the longest run of
  losses. **Size** sets the bytes each ping carries, to see a speed limit or a packet size
  limit at work, and **Pings** stops it after 10, 100 or 1000.

- **TCP health on the Tools tab.** Shows what Windows measures for a TCP connection: the
  round-trip time and its chart, data sent again, timeouts and bytes. Windows stops measuring
  a connection whose round trip suddenly grows by 200 ms or more, and the tool says so: start
  the session first, then open the connection. Right-click a connection on the Sockets tab or
  the Connections page, then **Show TCP health**. The numbers are read once a second while the
  tool is on screen, or always with **Keep reading when hidden**. It needs administrator
  rights and sends nothing.

- **The Tools tab lists the network adapters.** The new **Adapters** tool shows every network
  adapter on this computer (Windows only): the one your internet traffic leaves through first,
  then the ones that are up. Choose one to see its addresses, gateway, DNS servers, DHCP, MAC
  address, MTU and link speed. A note warns when another device uses the same address.
  Right-click a gateway or a DNS server to put its address into the destination IP field on
  the Control page. **Copy report** copies every adapter in English. Right-click an adapter in
  the list to copy everything about that one.

- **Diagnostics can add the network adapters to the environment report.** Tick **Add network
  adapters** before **Copy environment report**. It is off until you tick it, because the
  addresses and MAC addresses say which network this computer is on, and the report is meant
  for public bug reports.

- **The Adapters tool shows the proxy.** Its first row, **Proxy**, says whether programs on
  this computer go through a proxy: this account's proxy settings (automatic detection, a
  setup script, a proxy server and the names that go around it), the proxy Windows services
  use (WinHTTP) and the `HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY` and `NO_PROXY` variables. A
  program that uses a proxy connects to the proxy, not to your target - right-click the proxy
  server to limit the impairments to its address. Passwords in an address are hidden, and a
  proxy given as a name is not looked up. Nothing is sent.

- **Diagnostics can add the proxy settings to the environment report.** Tick **Add proxy
  settings**. It is off until you tick it, like the adapters, and passwords are hidden. Both
  boxes are now on a line of their own under the buttons.

- **Reset one connection from the Connections page.** Right-click a row and choose **Reset this
  connection** to break it at once and see what your program does. The program gets an error
  right away and the other end gets a TCP reset, with or without a session running. During a
  session the reset goes through the impairments like any other packet, so heavy loss can drop
  it. Only TCP over IPv4 can be reset (Windows cannot reset an IPv6 connection), so the entry
  is greyed out on other rows. It needs administrator rights.

- **A GitHub button opens the project's page.** It sits next to **Donate** in the window header
  and in the About window, and opens the project's page on GitHub in your browser: the source
  code, the releases and the place to report a bug. Like Donate, it opens a page only when you
  click it. The program itself sends nothing on its own.

### Changed

- **The privacy promise names the one tool that sends.** The program sends nothing on its own:
  no telemetry, no update checks, no external services, and the traffic it captures never
  leaves your computer. The About window, `--license`, the README and the third-party notices
  now also say that the Ping tool sends echo requests to the address you type, from Start to
  Stop, and that a name you type is looked up first, as for any program.

- **PyDivert, the library that captures the traffic, is updated to 4.0.1.** The WinDivert
  driver that comes with it is the same version 2.2 as before, file for file. `--license`
  names the new version. When a packet is split into IP fragments, the later pieces no
  longer show up as TCP or UDP with ports read from their data: they are counted as IP
  traffic, so they no longer add a made-up connection to the table.

- **The program is built and tested with Python 3.15.** The released program runs on
  Python 3.15.2 instead of 3.14. Installing from source still works on Python 3.10 and
  newer.

### Fixed

- **The window opens wider, and the lists on the Tools tab show every column whole.** At 760
  pixels the TCP health list lost its last column in every language, and words such as
  "jeszcze bez pomiaru" (TCP health) and "Ustawienia proxy" (Adapters) were cut. The window
  now opens 960 pixels wide at 100% and cannot be made narrower. Each column fits the longest
  word it can show, and an empty list's note wraps inside it. A window size saved by an older
  version grows to the new width and stays on its screen.

- **Linux, experimental: the texts say what Linux does.** The Sockets note says that Linux
  shows the programs of other accounts only to root, and that a connection that is closing,
  or a socket held from outside the system, as in WSL, may have no program at all. A socket
  in TIME_WAIT shows PID 0, as on Windows. The process field, its "?" help and `--help` show
  `chrome`, which finds the program on Windows and on Linux. TCP health on a kernel without
  the socket list says so.

- **Linux, experimental: Copy CLI command gives a command Linux can run.** It is the command
  the README starts the program with: `sudo .venv/bin/python -B bean_network_tester.py`,
  without sudo for `--simulate`. Its values are in single quotes, so bash keeps a `!`, a `$`
  or a backslash in them as it is.

- **Texts that were not true on every system.** The process field's tip no longer says it
  requires psutil, which comes with the program and which Windows does not use for it. On a
  system other than Windows and Linux, `--doctor` and the Tools tab say that capture and the
  tools work on Windows and Linux.

- **The names of the tools on the Tools tab are whole.** On Linux in Polish, and in every
  language but Chinese once the window was made narrow, each name lost its last letters, such
  as "Zdrowie TCI" for "Zdrowie TCP". The tabs inside a page are now narrower than the page
  tabs above them, so the seven tools fit in one row. The main window can no longer be made
  narrower than it opens, on any screen and at any display scaling.

- **The log no longer says a page opened when no browser started.** After a click on **Donate**
  the log said the support page was opened even when the browser did not start. It now says the
  browser could not be opened and shows the address, so you can copy it from the log.

- **The window header fits itself after a resize in one step.** After maximizing, restoring or
  snapping the window, the header could keep the author line and cut the **Donate** button
  short, or hide the author line on a wide window. It now makes room as soon as the window has
  its new size.

### Docs

- **The README says how the program's dependencies are checked for known vulnerabilities.**
  They are now also scanned against the OSV vulnerability database every week, on every change
  to the main branch and on every pull request. Findings on the main branch appear in the
  repository's Security tab, and a pull request that brings in a new one fails its check.

- **The README in seven more languages.** Simplified Chinese (`README.zh-Hans.md`), Japanese
  (`README.ja.md`), German (`README.de.md`), Korean (`README.ko.md`), French (`README.fr.md`),
  Brazilian Portuguese (`README.pt-BR.md`) and Spanish (`README.es.md`). A language bar at the
  top of every README links between them, and the link to the website in each translation opens
  the website in that language. The command line and the program's own labels stay in English,
  as the program shows them.

- **The README's title names no single system.** The program runs on Windows and, as an
  experiment, on Linux, so the title of the README in every language no longer ends in
  "(Windows)".

## [0.8.0] - 2026-10-03

### BREAKING

- **A config or scenario file with a value of the wrong kind is now an error.** A switch took
  any text, so `"lan_mode": "false"` turned LAN mode on and `"loop": "false"` looped. A switch
  now takes `true` or `false` (or `1` and `0`), `filter` one of the `--filter` choices, `seed` a
  whole number, and a `--rate-schedule` step a time above 0 with speeds from 0 to 10000000
  KB/s. A wrong value stops the run with code `3` (`4` in a scenario), naming the setting.
  Files this tool saved keep loading, a seed saved as `42.0` included.

- **A scenario reset must last more than 0 and at most 3600 seconds.** A `reset_tcp` step
  with `"duration": 0` reset nothing, and a longer one could run on into the next session. A
  scenario file with such a step now stops with code `4`, naming the step.

### Added

- **The website in 20 more languages.** The guides at beannetworktester.donislawdev.com now
  come in Simplified and Traditional Chinese, Japanese, Korean, German, French, Spanish,
  Brazilian Portuguese, Italian, Dutch, Russian, Ukrainian, Czech, Romanian, Turkish,
  Vietnamese, Thai, Hindi, Indonesian and Arabic (written right to left), besides English and
  Polish. Profile and setting names stay as the program shows them: where the program has no
  translation yet, a page uses the English names. The scenarios page now counts the scenario
  files that ship instead of stating a number.

- **Two new website guides, in all 22 languages.** One shows which program holds a port and
  how to tell a port in use from one Windows reserved, with the `netstat` and PowerShell
  commands and the **Sockets** and **Port check** tools. The other maps `tc netem` and Network
  Link Conditioner onto the program's settings and flags, including the places where the
  numbers differ. Link previews of the site now show a wide card instead of a small icon, and
  the demo recording is new.

- **The loopback filter says what it cannot do.** Windows hands over both directions of
  loopback traffic as outgoing. With the loopback filter, **Download**, the download column of
  the schedule, **NAT timeout** and the main values next to separate upload values have no
  effect, the **Upload** limit slows both directions together, and a target process is affected
  only in what it sends. Applying such settings with this filter now says so in the log, and
  the README explains it.

- **`--doctor` and the Diagnostics tool say how finely the clock measures time.** Run from
  source on Windows with Python 3.10 to 3.12, the program times every packet with a clock that
  moves in 15.6 ms steps, so latency, jitter and speed limits finer than that come out in whole
  steps. The new **Clock** row warns when that is the case. The `.exe` is not affected.

### Changed

- **Built with the newest Python 3.14 update.** The release build now takes the latest Python
  3.14 release at build time, with its security fixes, instead of an older one the build
  machine had at hand.

- **A big Connections table no longer holds packets back.** With a latency set and a very
  large table on the **Connections** page, each refresh of the table stopped packet handling
  for up to 30 ms. The table is now sorted in smaller pieces, refreshed less often the larger
  it is (every 1 to 5 seconds), and not at all after **STOP**. With 170 000 connections, 8000
  packets a second and 500 ms, the slowest packet in a hundred was 24 ms late and is now 6 to
  7 ms late. Sorting and searching still update the table at once.

- **The window opens sooner and reacts faster.** Before the window appeared, drawing the red
  dot of the "running" icon took about a quarter of a second and loading the `pydivert`
  package about a tenth. The icon now takes a few milliseconds, and `pydivert` is loaded at
  the first **START**. Typing in a setting, the counters on **Statistics** and the log at the
  bottom now redraw only what changed. The program names in **Connections** are looked up
  once per program instead of once per connection, and only while that page is open.

- **Address filters and long speed schedules take less time per packet.** With a destination
  IP or port, a block, LAN mode or **Internet only**, the program worked the answer out again
  for every packet, even for an address it had just seen. It now remembers it for each
  address and port, which makes judging a packet two to six times faster. A speed schedule
  with many steps no longer slows every packet either: the program finds the current step
  instead of reading the list from the start.

- **Less processor time with a latency set on a busy link.** The part that sends delayed
  packets back woke up for every new packet only to find nothing due yet; it now wakes when
  the next packet is due. Measured at 8000 packets a second and 500 ms, with the change
  above: about a third less processor time per packet, the slowest one in a hundred arrives
  sooner than before, and the average packet up to 0.1 ms later, as a packet on a quiet link
  always did.

- **A process target takes less processor time.** The program updates the target's
  connections up to 20 times a second. Each update asked about a parent process once for every
  one of its children, and once a second it read the whole process list looking for parents
  that had already closed. It now asks about each process once per update and skips processes
  Windows reports as closed: with 36 programs holding connections, an update makes a third of
  the checks and takes a third of the time. A scenario step keeping the same target no longer
  looks it up.

### Fixed

- **Installing with WinGet or Chocolatey now puts Bean Network Tester in the Start Menu.**
  Before, it could only be started from a terminal. WinGet now installs the `.msi`, which asks
  for administrator rights once. Chocolatey adds the entry on install and on `choco upgrade`,
  and removes it on uninstall. Installed with WinGet before? Run
  `winget uninstall DonislawDev.BeanNetworkTester`, then
  `winget install DonislawDev.BeanNetworkTester`; your profiles stay.

- **Targeting a program by name no longer takes in programs through a parent that has
  closed.** A program belongs to the target when one of its parent processes does. When such a
  parent had closed and Windows gave its process number to a new process with the target's
  name, the old parent's other programs were counted in. The program checks for exactly this,
  but the check could run on only about one parent in five; it now runs on all of them.

- **A connection that has just opened is no longer forgotten too early.** The program drops a
  connection from its own list only when two readings of the Windows connection list in a row
  miss it. One reading could be counted twice, so a single reading that missed a brand-new
  connection dropped it, and its traffic could leave the target until a later reading listed
  it again.

- **The latency you set is the latency packets get, also on a busy link.** With a long
  **Latency** and many packets waiting, the program paused every few seconds to free memory,
  and packets that came in during a pause arrived over 100 ms later than set. Measured
  at 8000 packets a second and 500 ms: one packet in a thousand was over 120 ms late before,
  and is under 20 ms late now. The first error recorded during a capture no longer holds the
  capture up for up to 0.15 s either.

- **The event log window and the Connections tab show everything they hold.** The
  **Copy row** button under the **Event log** table came out cut in half and vanished in a
  shorter window, and the delivered totals under the **Connections** table were not shown on
  small screens. Both now keep their place. The type and description columns of both event
  tables sort by the words they show, the search in the event log finds the type as shown,
  and **Copy row** with no row selected leaves the clipboard as it was.

- **Freeze keeps the Connections table still, and its headers still sort.** A refresh that
  was already on its way when **Freeze** was ticked still changed the frozen table, and a
  click on a column header under **Freeze** turned the arrow without moving a row. Now the
  frozen table changes only when you sort it: a header click puts the rows on screen in the
  new order, and the count and the totals stay as they were.

- **Deleting the loaded profile no longer relabels its values.** After **Delete**, the
  profile list read "Perfect network" while the form still held the deleted profile's
  impairments, and START applied them under that name. Now no profile is shown until you pick
  or save one. The next start still opens on "Perfect network".

- **Searching the Control page finds Polish words typed without ł, and Sockets keeps its
  newest view.** "wysylanie" now finds "Wysyłanie" and eight other labels with ł. On
  **Tools > Sockets**, a computer clock set back (time sync, a resumed virtual machine) no
  longer brings an older list back to the screen.

- **A process whose name uses letters outside the system code page keeps its name.** Such
  a name came back with `?` in place of those letters, or cut short when it was long, so
  targeting the process by name missed it and the Tools tab showed it wrong. The name is
  now read as it is.

- **A duplicated packet is no longer counted as lost or as reordered.** With *Duplicate* on,
  the second copy of a packet that the driver refused was counted in "Send failed" and in the
  connection's dropped packets, and the warning about failing sends fired for it. A copy still
  queued at STOP was counted in "Dropped at stop". And almost every copy was counted in
  "Reordered", because it leaves after the packet that came next. These counters now count
  packets, and a copy that is not delivered is not a lost packet.

- **A speed limit's queue now adds to the latency.** A packet waiting in the speed-limit
  buffer got its latency during that wait, so the two overlapped: with 200 ms of latency and a
  full 150 ms buffer every packet arrived after 200 ms. Now it arrives after about 350 ms, as on
  a real link. Profiles that combine a speed limit with latency (3G, satellite, roaming) show a
  higher ping while the link is busy. An idle link is unchanged.

- **NAT timeout keeps a busy connection open.** Switched off and on again during a session,
  *NAT timeout* dropped incoming packets of connections that had been busy the whole time,
  until each of them next sent something. And UDP traffic kept a silent TCP connection's
  mapping open when both used the same ports and the same remote end. Each now has its own
  mapping, and switching NAT timeout on starts every mapping fresh.

- **The "Active:" bar describes a block on an address and a port correctly.** A packet is
  blocked when its address matches or its port does, but the bar wrote "blocking
  203.0.113.0/24:8080", which reads as both at once. It now says "blocking 203.0.113.0/24 (any
  port) and port 8080 (any IP)".

- **`--simulate` traffic comes in from the remote end.** Incoming simulated packets came from
  this computer's own address, so `--lan` cut only outgoing traffic, `--internet-only` only
  incoming, `--dst-ip` and `--block-ip` matched outgoing traffic only, and NAT timeout never
  paired a reply with its request. Both directions now behave as they do on a real connection.

- **The window opens after the administrator prompt however the program was started.**
  Started with `python -m beantester` or with the `bean-network-tester` command a pip install
  adds, the program asked for administrator rights and then no window appeared: the copy with
  the rights was started from a file that does not run. It now starts the same way as the
  first one, and never asks again. Where Windows starts it without the rights (User Account
  Control switched off for an account that is not an administrator), it opens without them, as
  after "No" in the prompt.

- **A window that cannot open now says why.** Any failure before the window appeared was
  reported as "No tkinter" and kept nowhere, and `BeanNetworkTester.exe` closed without a word.
  Now only a Python without Tk says "No tkinter". Any other failure names the error and is
  saved in the `crashes/` folder, and `BeanNetworkTester.exe` shows the same text in a message
  box.

- **Closing the console window stops a command-line run cleanly.** Closing the window ended
  the program at once: no summary, no `--repro-out` report, and after a real capture the
  WinDivert driver stayed loaded. It now ends the run the way Ctrl+Break does: the capture
  stops, the summary and any `--repro-out` report or `--log-file` you asked for are written, the
  driver is unloaded, the log says "Terminated (console window closed).", and the exit code is
  `143`. Windows allows about 5 seconds for this cleanup. Signing out or shutting down still ends
  the program at once.

- **`--cleanup-driver` and "Clean up the driver" say what really happened.** Every line
  said "stopped", also when Windows refused the stop, for example while another program
  was still using the driver. Each line now says whether the WinDivert service stopped,
  is still unloading, was not running, or could not be stopped and why. When one could
  not be stopped, one more line says that restarting Windows unloads it. The exit code of
  `--cleanup-driver` is still `0` in every case, so read the lines.

- **Closing the program no longer stops another program's WinDivert driver.** On exit it
  stopped every WinDivert service it knew by name, including `WinDivert1.4` and
  `WinDivert1.1`, which belong to other programs. It now unloads only its own `WinDivert`
  service, and leaves it loaded if another copy of this program has started a session in
  the meantime. `--cleanup-driver` still cleans up all of them.

- **The reports during a command-line run count every packet the link drops.** With
  `--max-size` or `--flap-period`, the line printed every interval showed no losses while
  packets were being dropped, and only the final summary had them. The text line now shows
  `mtu=` and `flap=`, and each NDJSON `sample` carries `drop_mtu` and `drop_flap`. The fields
  that were already there are unchanged.

- **A command-line run notices the end of its scenario, a fault or Ctrl+Break at once.**
  It slept until the next report before looking, so a scenario that ended after one
  second ran on to the next report, up to `--interval` later, and Ctrl+Break took just as
  long to stop the run. It now looks four times a second. Ctrl+Break is also logged as
  "Terminated (Ctrl+Break)" instead of "Terminated (SIGTERM)". The exit code stays `143`.

- **A SIGTERM or Ctrl+C while a command-line run starts is handled like one during the
  run.** SIGTERM just as the capture opened ended with code `1` and "cannot start the
  capture:", and while the scenario started with code `4` and "scenario error:". Ctrl+C
  there gave no summary. Each time the capture was left running, so the WinDivert driver
  could stay loaded after the run. Such a run now stops the capture first and ends with
  `143` or `130`, and one stopped while its scenario starts still writes its summary. A
  second SIGTERM or Ctrl+Break no longer interrupts the cleanup.

- **`--interval` finer than the clock no longer hangs the run.** `--interval 1e-300
  --duration 1` never ended and wrote no summary. Such an interval now reports on every
  pass until `--duration` or Ctrl+C ends the run.

- **A running target with no connection open is no longer called "not running".** The red
  note under Target process and the log line at START said that no running process
  matched, which was false for a program idle between two connections. They now say that
  no matching process has a connection open, which is true either way. On the command
  line the mid-run warning no longer says "from here on": when the target opens a
  connection again, the tool adds it within milliseconds, and only the first packets of
  that connection can pass untouched.

- **`--target *.exe` now gets the warning about impairing the whole machine.** `*.exe`,
  `exe` and `re:\.exe$` match every program with a connection except Windows itself, yet
  counted as a target, so `--loss 100 --target *.exe` started without a word. It now warns
  like a run with no target, and the Filter tester says it narrows nothing. The warning now
  begins "Nothing in this run narrows it", because "This run has no target" was false
  whenever a target was set but covered everything.

- **A target with tens of thousands of connections no longer slows the tool down.**
  Each new connection of such a target, a load generator for example, made the tool copy
  the whole list of the target's connections. At 60 000 of them that took about half a
  millisecond per new connection, which slowed packet handling and let the live watching
  of connections fall behind. A new connection now takes the same short time at any size.

- **A server under test stays in the target when one of its connections closes.** A
  program that listens on a port, or uses one port for both TCP and UDP or for both IPv4
  and IPv6, dropped out of the Target process for about half a second each time one of
  those connections or sockets closed, and its other connections went through untouched
  meanwhile. It now stays in until the last of them closes. If the tool's live watching
  of connections stops during a session, it now switches to its regular scans at once.

- **A target set by PID no longer impairs another program that gets that PID later.**
  Windows gives the PID of a closed program to a new one, often within a minute. A PID in
  the Target process field now means the program that had it when you set the target; one
  that gets it later is left alone, with its child processes. Nor is a program impaired
  because a new target process got the PID of its long-closed parent. A closed program's
  name no longer stays with its PID for up to 30 seconds once another program takes it.

- **New connections of the target process are no longer missed while its list is
  updated.** The tool rebuilds this list several times a second. A connection opened
  during a rebuild, or the first one of a program that had just started, was left
  untouched until the next rebuild - a short one for its whole life. After STOP, the
  "Targeting" line of the next START counted the connections open at that STOP, not the
  current ones. When reading the system's connection list fails, a connection closed since
  the last good read is no longer brought back.

- **START no longer holds your traffic while it looks up the target process.** The
  lookup ran after the WinDivert driver had started catching packets, and nothing passed
  them on until it finished, which took tens of milliseconds. It now runs first. The first
  packets also no longer count as waiting in the driver's queue, so a slow START does not
  raise `driver_wait_peak_ms` or show the warning that WinDivert held a packet. A console
  paused by selecting text at START no longer holds the traffic either.

- **A session stuck while sending a packet back out now ends on its own.** If putting
  one packet back on the wire got stuck, for example because the WinDivert driver stopped
  answering, or because the console window was paused by selecting text while the tool
  was reporting a failed packet, the session kept running and the traffic in the filter
  went nowhere. After 10 seconds stuck, the session now stops, the network goes back to
  normal, and the log says why. A packet that fails to go out at once is still only
  counted and reported.

- **STOP is quicker, also when part of the session is stuck.** An ordinary STOP waited up
  to about a fifth of a second for a background check to finish, and no longer does. When
  parts of a session were stuck, STOP waited 2 seconds for each of them, up to 6 seconds.
  It now waits 2 seconds for all of them together. The network is restored first either
  way. If a stuck part is still running at the next START, the log says so: it may keep
  using the processor until you restart the program.

- **A quick STOP and START no longer lets the previous session act on the next one.**
  A scenario step that was still running when you pressed STOP could set its target
  process or its values in the next session, which then impaired something you did not
  ask for and logged a scenario step it never had. A stuck part of the previous session
  could also read the next session's traffic, or mark a healthy session as failed. At
  most one packet the previous session was holding can still pass through the next one.

- **Closing the window while START is still getting ready no longer leaves the WinDivert
  driver loaded.** A START that was still looking up the target process when the window
  closed went on to open the driver after the window was gone. Nothing unloaded it, so
  the program's folder could not be deleted until a restart. Now a START that has not
  opened the driver when the window closes never opens it, and one that is already
  opening it is stopped once it has, and the driver is unloaded as usual.

- **A scenario that cannot start now ends the session.** The session used to keep
  running without its scenario while the button said START, and clicking it stopped the
  session. The session now stops, as it does on the command line, and the log says why.

- **Resizing the window no longer changes what START does.** When the Control page
  switched between one and two columns, the Filter went back to the previous choice, it
  became editable during a session, the scenario label said "Scenario: (none)", and "Delete" came
  back for a built-in profile. "Reset window layout" put the previous Filter back too, and
  it now also resets the open windows' positions and the table sorting.

- **"Peak down/up" stays right when you switch "Show only the targeted traffic".** It could
  show a huge number until the next START. Each view now keeps its own peak.

- **"Apply changes" no longer treats as applied what the session did not get.** A value
  typed while the session was starting counted as applied, and so did a Filter set by a
  config loaded during the session. Now the button stays lit: "Apply changes" sends the
  value, and the Filter waits for the next START.

- **"Apply changes" during a scenario is no longer undone by its next step.** Each step put
  back the settings START gave the session, the target process and destination targeting
  included. Now the later steps build on what you applied, and "Copy CLI command" and the
  repro report take it too. "Load scenario...", "Clear", "Loop" and "Seed" only act at START,
  so they are locked while a session runs. Before, they changed the label or the field while
  the session went on as it started.

- **A looping scenario now plays its last step.** The loop started over before the last
  step's settings and action were applied, and each round ran a little longer than the file
  said. The last step now runs just before each restart, and the rounds keep time.

- **"Apply changes" no longer restarts the speed schedule.** Every Apply, and every scenario
  step, sent the schedule back to its first step, so it could stay there for good. Only a
  changed schedule starts over now.

- **A connection reset no longer carries into the next session.** A reset still running when
  a session stopped cut the next session's connections too.

- **A scenario step that sets something a step cannot change now says so.** `filter`,
  `duration`, `narrow_filter`, `row_limit` and `seed` in a step changed nothing, silently. The
  file still loads, and the log names the step. `failing-dns.json` set the traffic filter this
  way, so its description now says "port 53" rather than "UDP port 53".

- **Nothing goes missing from the command line's output on Windows.** With the output sent to
  a file, a line holding a character the system's code page cannot show - a Chinese process
  name, a Cyrillic folder - was left out without a word, and with `--format json` the whole
  record was lost while the run still ended with code 0. Such a character is now written as a
  `\u` escape. In `--format json` every record is plain ASCII and reads back the same.

- **Files saved by Notepad or PowerShell now load.** A config, scenario, profile or window
  state file saved as "UTF-8 with BOM" (Notepad, PowerShell's `-Encoding UTF8`) or as UTF-16
  (`>` in Windows PowerShell 5.1) was refused, and a profiles file like that was set aside as
  broken, so every profile disappeared from the program. They all load now.

- **Profiles are no longer lost when their file is locked.** If a broken profiles file could
  not be moved aside (for example while an antivirus was scanning it), the next save wrote
  over it. Now nothing is saved until the file has been moved aside.

- **A damaged table sort in the window state file no longer stops the program from
  starting.** The sort goes back to the default instead.

- **A number typed with a comma now counts everywhere.** A loss of "2,5" reached the engine as
  2.5%, but the line describing the settings said "no impairments". Blocking an address from a
  table, switching the language or "Reset window layout" turned the field into "0", so the
  next "Apply changes" sent 0. Numbers now stay exactly as you typed them. The comma is the
  decimal point, so "10,000" is ten. "inf" in a number field no longer stops a table action
  halfway.

- **A config file's seed no longer blocks START.** A seed loaded from a file showed as "42.0",
  which the Seed field refuses, so START stayed blocked until the field was edited by hand.

- **A failure before the session starts is no longer called the end of the run.** The command
  line said "while finishing the run" about a run that never began. It now says "outside the
  session".

- **Enter in a question window presses the button you are on.** With the
  keyboard moved to "No", Enter still answered "Yes" - for example when closing
  the window during a session or unloading the driver, and Enter on "Cancel" saved
  a profile name anyway. The default button is highlighted when the window opens,
  and the Enter key on the number pad works too.

- **The command that repeats a session now repeats all of it.** It now names the
  scenario file and `--loop`, and the report saved with `--repro-out` keeps
  `--simulate`, so a simulated run no longer turns into a real one when pasted. In the
  window, the report and "Copy CLI command" use the settings the session ran with:
  a change you did not apply, or a profile loaded after STOP, is left out. A pattern
  such as `re:^edge` is quoted, so `cmd.exe` no longer drops the `^`, and a fractional
  "Max size" no longer makes the command fail.

- **A scenario that ships with the program opens from any folder.** `--scenario
  scenarios\cafe-wifi.json`, and the `_internal\scenarios\...` name the window copies,
  used to work only in the program's folder. A file with that path in the current
  folder still comes first.

- **Every row of a table can be scrolled into view, and tables work from the
  keyboard.** The last rows of every table (Connections, the event log, Port check,
  Sockets) could not be reached, a short table could not scroll at all, and Page Down
  skipped rows. Up, Down, Page Up, Page Down, Home and End now move the selection, and
  with Shift they select a range across pages. A selected row stays selected when it
  scrolls out of view, so Ctrl+C and Shift+F10 keep working on it.

- **100% loss with "Losses in a row" set now loses every packet.** A run length used to
  let 11 to 33% of packets through, including during the full outage in the
  `mobile-lte-to-3g` scenario, and the log and the summary described runs of loss that
  did not exist. A saved "Reproduce:" command with this combination now repeats a run
  that loses every packet. The tooltip of the "Loss runs" counter says that a zero can
  also mean 100% loss.

- **With Asymmetry on, the upload's runs of loss are described too.** The log now says
  when the upload loss cannot reach the number you set in runs that short, and how far
  apart its runs will be, and the summary shows the upload's run length. Before, only
  the download was described.

- **Patterns with a repeat inside a repeat are refused as too slow.** Patterns such as
  `re:^(\w+)+$` used to pass the speed check, then took seconds on a single name or
  address and could stall the network. They are now refused when you type them. A
  pattern that cannot be built at all, such as `re:a{99999999999}`, is reported as an
  invalid expression, and the command line exits with the configuration error code.

- **An expression that cannot be read no longer switches its field off during a
  session.** When a destination, block or target expression could not be read as
  settings were applied, the field was switched off, and a destination or target
  switched off meant all traffic was impaired. The field now keeps its previous value,
  and the log says so.

- **A command-line run stops on time even while its console window is paused.**
  Selecting text in the console window pauses the program's output until the selection
  ends. A run that reached its `--duration`, or hit a failure, used to wait for that
  output before stopping, so traffic stayed impaired for as long as the console was
  paused. The run now stops first and prints the reason afterwards. When a scenario
  fails, its "Scenario stopped" line now comes after "Stop.".

- **Editing "Target process" during a session changes nothing until you click "Apply
  changes".** The field used to reach the running session on its own. Clearing it to type
  a new name, or stopping halfway through an expression such as `re:^fire(`, switched
  process targeting off, so every connection on the computer was impaired, while the
  note under the field said traffic was not being impaired. The field now works like
  every other field: "Apply changes" lights up, and the session keeps its target until
  you click it.

- **The note under "Target process" tells the truth when targeting cannot be used.**
  When an applied target cannot narrow the session, for example because psutil is not
  installed, every connection in the traffic filter is impaired, and the note now says
  so. It used to say that no traffic was being impaired. The note also goes away when
  the session stops.

- **Starting the program again after a crash keeps what the crashed one was doing.** Every
  copy wrote its state to one `breadcrumb.json` in the `crashes` folder, so the next start
  replaced the crashed copy's state and its clean exit deleted the file. Only the stack in
  `native-crash.txt` was left. Each copy now writes its own `breadcrumb-<start>-<pid>.json`
  and deletes only its own. A leftover file is deleted after 30 days.

- **The program no longer freezes while it records an internal error.** Writing a crash
  report used to read the Control page form. If a field held a value the program cannot
  accept, such as a letter typed into Loss, or if a background task hit an error at the
  wrong moment, the window stopped responding and STOP did nothing. Crash reports still
  carry the settings. When a field is invalid, the report now says so instead.

## [0.7.0] - 2026-09-25

### Added

- **A Tools tab, with a filter tester.** Pick a field from the Control page, type an
  expression and a value, and see at once whether they match - and which part of the
  expression decided it, for example the `!10.0.5.0/24` that excluded `10.0.5.7`. A value
  that is not an address, a port or a PID is reported as that, not as "does not match".
  "Use in the Control field" puts the expression into that field.

- **Sockets, on the Tools tab.** Every TCP and UDP socket on this computer, like
  `netstat -ano`, with no session needed: what is listening, what is connected, its state
  and the program that owns it. See which port your application listens on before you
  impair it, or which program holds a port. Search it the way you search the connection
  table (`lport:8080`, `state:listen`), and right-click a row to target its program or to
  limit to or block its remote address. It is the first tab of the Tools page.

- **Port check, on the Tools tab.** Type a port, a list or a range (`8080`, `80, 443`,
  `9000-9100`) and see, for TCP and UDP on IPv4 and IPv6, whether a program can use each
  one: free, in use by which program, or reserved by Windows. A server that will not start
  on a port nothing seems to use is often in a range Windows set aside, and this shows it
  at once. Nothing is sent over the network. It is the second tab of the Tools page.

- **Diagnostics, on the Tools tab.** When START will not work, this shows why without a
  console: the same checks as `--doctor`, each marked OK, Warning or Problem, with a "?"
  that explains them in plain words. "Clean up the driver" unloads a WinDivert driver that
  was left loaded. "Copy environment report" copies the version and the checks, ready to
  paste into the "Environment report" field of a bug report.

- **An installer (`.msi`), next to the zip.** It installs the program for everyone on the
  computer, puts `BeanNetworkTester` on `PATH` so it works from any command prompt, and
  adds a Start Menu entry. It shows up in "Apps and features", and removing it there takes
  the files, the `PATH` entry and the shortcut with it. Your profiles, window state and CSV
  exports are never touched. It needs Administrator rights; company IT usually asks for
  this format. The zip is unchanged and is still the simplest way to run the program
  without installing anything.

- **Different values for uploads and downloads.** A new "Asymmetry" card. Leave it off and
  one set of numbers applies both ways, as before. Tick it and the fields above it describe
  downloads only, while seven new ones describe uploads: latency, jitter, spike chance and
  size, loss, corruption and duplication. They start as copies of what you already typed, so
  nothing changes until you edit them. Reach for it when an app browses fine but struggles to
  send: a video call, a file upload. On the command line: `--asym`, then `--loss-up`,
  `--latency-up` and the rest. Profiles remember it.

- **A blocked connection can be refused instead of ignored.** A new "Refuse blocked
  connections" checkbox in the Block card, and `--block-reject`. Without it a blocked
  connection gets no answer and the program you are testing waits until it gives up on its
  own; with it, the program reports "connection refused" in about two seconds, the same as
  for a port that is really closed. Most applications treat those as two different failures,
  and testing one is not testing the other. Connections this computer starts, over TCP only:
  UDP and connections arriving from outside are still blocked in silence.

- **A "connections_refused" column in the stats CSV** counts the refusals a session sent.
  An existing stats CSV is rotated to a dated backup the first time the new column is
  written.

### Changed

- **A warning when a one-way traffic filter would ignore half your asymmetry settings.**
  The "Outgoing only" and "Incoming only" traffic filters work inside the driver, so the other
  direction never reaches the tool at all. With asymmetry on, that means half the values you
  typed describe traffic this session cannot see - and until now nothing said so: the session
  description still listed them and the counters looked like the tool ignoring its own form.
  The run now says it once, and still runs, because impairing one direction on purpose is a
  perfectly good thing to ask for.

- **Some shortened command-line options no longer work. The full ones still do.** Adding the
  upload flags means `--latency` is no longer the only option starting with "latency", so
  short forms like `--lat`, `--jit`, `--j`, `--cor` and `--spike-p` are now ambiguous and are
  refused. Every full flag still works, so saved reproduction commands and every example in
  this documentation are unaffected - only hand-typed abbreviations need writing out in full.

- **A middle click on the connection table no longer opens its row menu.** The menu opens
  on a right click, or from the keyboard with Shift+F10 or the menu key, as before.

- **The start message about the WinDivert queue says what its numbers mean.** They are the
  most the driver will hold, not a delay added to every packet: while the tool keeps up,
  packets barely wait there. The message also says when the tool warns about that wait.

### Fixed

- **Right-click menus no longer show blurred entries.** An entry that does not apply to
  the row you clicked, like "Target this process" on a port nobody holds, is now plain
  grey instead of blurred. This affects the connection table and the Sockets and Port
  check tables.

### Docs

- **The README now points at the website.** A link after the quick start leads to the guides,
  for anyone who wants a walkthrough of a single task instead of the full manual. They cover
  packet loss, latency, speed limits, aiming at a single app and testing with no internet, each
  with the numbers worth trying and the command that does it.

- **The website's front page now shows the command it was talking about.** It said one command is
  enough to check that a service survives 10 percent packet loss, and then did not print one,
  which every other page on the site does. It now shows the command, says that the run stops
  itself when the time is up, and points at the rehearsal switch that changes no real traffic.

- **The website's download page describes the release as it is.** It mentions the installer
  next to the zip and lists every file a release carries. The command it gave for checking a
  download failed for everyone. It is now the same command as in the README, which is run
  against every published release.

- **The website no longer says the program is unsigned.** It has been signed since 0.5.0. The
  download and questions pages now say so, and explain that Windows can still warn for a while
  because the certificate is new.

## [0.6.0] - 2026-09-04

### Added

- **Lose packets in runs instead of one at a time.** A new "Losses in a row" field, and
  `--loss-burst`, sets how many packets are lost in a row on average. "Loss" still decides how
  much goes missing overall, so 5 percent stays 5 percent and simply arrives in clusters. Spread
  out, most connections absorb it. In runs of twenty it stalls transfers and forces reconnects,
  which is usually what you meant to test. Set 0, the default, to spread it evenly as before.
  Profiles remember it, and the log says how often to expect a run.

- **The wireless presets now lose in runs.** Weak WiFi, Cafe, Train/metro, In-flight Wi-Fi, 3G,
  Roaming and Satellite pick a run length to match the way a radio link really fails, so picking
  one of them now stalls a transfer the way the real thing does instead of sprinkling single
  losses. The wired ones - DSL and 56k modem - keep their loss evenly spread, because there it
  is a full queue rather than a radio going away. Loss rates are unchanged, and the Wi-Fi
  figures come from a published measurement.

- **A "Loss runs" counter** on the Statistics tab, in the stats CSV and in the reproduction
  report, says how many runs of lost packets a session actually produced. Zero there, with a
  run length set, means the session was too short to see one rather than the setting doing
  nothing.

- **Aim at one address family.** Two new switches under the destination target, in the GUI
  and on the command line, impair IPv4 only or IPv6 only. The other family keeps flowing
  untouched: nothing is blocked and nothing is slowed, it is simply left alone. They work
  with the address field empty too, which means all addresses. Turning both on excludes
  everything and the log says so. Left alone, the program does what it always did and
  covers both families.

- **Simplified Chinese interface translation.** The GUI now ships with a complete `zh` language
  file alongside English and Polish. A system set to Simplified Chinese selects it
  automatically. A system set to Traditional Chinese starts in English instead, because the
  bundled file is Simplified and the two are different scripts rather than two spellings of
  one. Either way the language list in Settings switches at any time, and the command line
  remains in English.

- **A "Reordered" figure on the Statistics page, and a `packets_reordered` column in the
  stats CSV.** Jitter and the latency spike change the order packets go out in, but nothing
  ever said whether that actually happened, and it depends on how busy the traffic is rather
  than on the setting alone. Zero with jitter set now means the packets were too far apart to
  overtake each other, instead of looking the same as an application that coped. An existing
  stats CSV is rotated to a dated backup the first time the new column is written.

### Changed

- **The scrollbar on the Control page now runs the whole height of the page.** It used to start
  below the "Search" row, so there was an empty strip beside the search box. Nothing about
  scrolling changes, the bar is simply where the page ends.
- **The search row no longer repeats the Ctrl+F shortcut on its right.** Hovering the search box
  still tells you the shortcut, and that spot still shows which match you are on ("2 / 7") while
  you are searching.
- **The "Losses in a row" field is now called "Losses in a row (burst)".** The same setting and
  the same `--loss-burst` flag, but the name now carries the word most people go looking for -
  and typing "burst" into the search box on the Control page finds it.
- **The "Latency (ping)" card is now "Latency (ping) and packet order", and the spike
  tooltip says what the spike is good for.** Delaying a slice of packets is how you test a
  protocol that has to survive out-of-order delivery, and the field search matches names
  rather than tooltips - so searching the Control page for "order" (or "kolejnosc") found
  nothing at all, in either language. It now finds the card and all four fields in it.
- **A speed unit you can pick: `KB/s`, `Mbit/s` or `MB/s` (Settings window).** The Statistics
  page, the chart, the session peak and average, and a grey readout beside Download and Upload all
  follow it. It changes what you READ, never what you type - the limits stay in KB/s, which is what
  a saved config file, the schedule, the scenarios, `--down`/`--up` and the NDJSON output carry.
  `K` here is 1024 and a megabit is a decimal million, so 1024 KB/s reads as 8.39 Mbit/s, not 8.

### Docs

- **The README's "What it can do" list now covers what the tool actually does.** It had grown
  stale as settings were added, so the front page advertised a smaller program than the one you
  get. Burst loss, latency spikes, the buffer, the MTU black hole, dropped new connections, NAT
  timeouts, the speed-limit schedule, "internet only", picking one address family, the
  reproduction report, the CSV exports and the event log are all named now.

### Removed

- **The Polish README is gone and the documentation here is English only.** Everything it
  covered is in `README.md`, and the Polish walkthroughs live on the project website, which has
  a full Polish version. The program itself is untouched and still speaks Polish, Chinese and
  English.

### Fixed

- **Two copies of the program running at once could damage your saved files.** Settings, profiles
  and window state are written to a temporary file and then swapped into place, so a crash halfway
  through cannot leave half a file. That temporary file was named after the one being saved, so two
  copies saving at the same moment wrote into one and either could end up with a mixture. The same
  collision could damage a profile carried over from an older version on first start. Each save now
  uses a temporary file of its own.

- **Changing settings mid-session could judge a packet by half the old settings and half the new.**
  Applying settings set about fifteen values one after another, so a packet arriving in between met
  a mixture: the new loss with the old destination filter, say. The window was tiny, but a scenario
  step is exactly where somebody is watching, and it meant a run could not be reproduced from its
  seed. Settings now change as one. Process targeting still follows a moment later, because it
  means asking the operating system which connections a process owns.

- **When targeting a process, a closed connection could stay targeted after trouble reading the
  system's connection list.** The tool keeps a short list of connections learned between two scans,
  and only a scan that worked cleared it. If scans kept failing it held old entries, so once one
  succeeded, a connection that had closed meanwhile could still count as the target's - and on
  Windows its port may belong to another program by then. The list is now cleared at the start of
  every scan.

- **A scenario could apply one more step after it was stopped.** Stopping a session or a scenario
  asked the timeline to end and moved on without waiting, so it could still change the settings
  once more - which showed up as a scenario line in the log after the session had already
  stopped. Stopping now waits for it, and the wait is too short to notice.

- **A crash while the program was closing could leave no report at all.** The part that records
  a crash with no error message - the kind that just makes the program vanish - was switched off
  a moment before the network capture was released, which is one of the places such a crash can
  happen. It is now switched off last.

- **A long session could fill the crash log with copies of one fault.** Repeated faults are
  counted rather than written out again, but that stopped working once the program had seen a
  great many different ones: from then on, anything new was written to the log on every single
  occurrence. It now keeps counting the faults that are actually happening and forgets the
  oldest ones instead.

- **Saving could close the program instead of reporting a problem.** A value that cannot be
  written to a settings or profile file used to escape as a crash rather than an error message.
  It is now reported the same way every other bad save already was.

- **Exporting connections to CSV froze the window.** On a big table the export could take
  seconds, and during those seconds nothing responded - including STOP. It now runs in the
  background and tells you in the log when the file is written. A second click while one export
  is still running is refused with a message instead of two exports fighting over the same file.

- **Searching the connection table is about twice as fast.** With something typed in the search
  box the table was filtered twice on every refresh, once for the rows and once for the totals
  under them. Now it is filtered once. With an empty box nothing changes.

- **The connection table could quietly stop updating.** If a refresh failed in an unusual way,
  the table kept showing what it had and never rebuilt again for the rest of the session, with
  no sign that anything was wrong. It now recovers on the next refresh.

- **Switching language left timers running against windows that no longer existed.** Changing
  the language rebuilds the whole interface. The parts being replaced were never told, so the
  connection table's refresh, the chart redraw and the field search were still scheduled against
  widgets that had just been thrown away. They are now put away first.

- **One glitch could bury you in error windows.** When something in the interface failed
  repeatedly, and some things fail on every mouse move, each occurrence opened its own error
  window to close by hand. You now get one window per problem. Repeats still go to the log and
  the crash report, which is where the count of them lives.

- **A failed start or stop could kill the START button for good.** If the work behind the button
  ended in an unusual way, the program stayed convinced a start was still in progress, and START
  and STOP did nothing for the rest of the session - possibly with the driver still loaded. The
  outcome is now always reported back, so the button always comes back.

- **A frozen capture could keep a session looking healthy forever.** The program already stops
  itself and hands the network back when the thread reading packets dies. A thread that is still
  alive but no longer doing anything looked fine to it, even though the effect on you is the
  same: traffic piles up in the driver, the machine loses its connection and the window stops
  responding. That state is now detected too, and it ends the session and releases the driver
  the way any other failure does.

- **A filter expression could freeze the whole program.** A regular expression in a target,
  address or port field runs on every packet. Some perfectly valid patterns take practically
  forever on ordinary input, and one of those stopped the capture: the machine quietly lost its
  network and the window stopped responding, with no way out but Task Manager. The tool now tries
  a pattern before accepting it, and refuses one that is too slow with a message saying why.
  Patterns people actually write are unaffected.

- **`--interval nan` ran forever at full CPU and printed nothing.** The report interval was
  checked only for being above zero, so `nan` and `inf` got through. With `nan` the run spun on a
  full processor core, printed no reports, and without `--duration` never ended. With `inf`, or a
  huge value like `1e18`, the session ended as an internal failure. The interval must now be
  greater than 0 and at most 86 400 seconds, the same ceiling `--duration` has. A longer one
  could never report even once, so it is refused with a clear message.

- **`--doctor` now tells you whether your copy can be tampered with.** The program asks for
  administrator rights and then loads its network driver from its own folder, so a folder
  anyone can write to without those rights is worth knowing about. Run `--doctor` without
  administrator rights and it says which case yours is, and what to install differently if you
  want the other one. `SECURITY.md` has the same in a table. Run it elevated and it says it
  could not tell, rather than pretending everything is fine.

- **Asking for administrator rights could change your command line.** When the program needs
  administrator rights it restarts itself with the same arguments. An argument ending in a
  backslash broke the quoting, so the restarted copy could receive different flags than the
  ones you typed - including a flag you never passed. Arguments are now quoted the way Windows
  reads them back.

- **A translation file could reach into the program.** Adding a language means dropping a JSON
  file into `lang/`, so a translation is something you get from somebody else. Its text was
  being run through a formatter powerful enough to print the program's own internals into a
  label, and one wrong character in it could stop the program. Translations now fill in names
  and nothing else.

- **An exported CSV could carry a formula.** The connections export writes the names of the
  programs it saw, and a spreadsheet runs any cell that starts with `=`, `+`, `-` or `@` - all
  of them legal first characters for a file name on Windows. These exports are made to be
  shared, so such a name became a payload for whoever opened the file. Those cells are now
  marked as text; numbers stay numbers.

- **A scenario file checked the names of your settings but not their values.** A misspelled
  setting was refused with a suggestion; a nonsense VALUE went straight to the engine. Too
  large a number was simply used, and a value of the wrong kind stopped the timeline mid-run -
  the session kept damaging traffic to a plan that no longer existed, and nothing said so.
  Values are now checked when you open the file, by the same rules the form uses, and the
  message names the step. A timeline that breaks stops the session instead of disappearing.

- **A damaged file could stop the program from opening, and keep stopping it.** Some broken
  JSON - a profile, the window state, a config or a scenario somebody sent you - took the
  program down instead of being refused, and the step that rescues your data by moving the
  file aside never ran, so the next start failed the same way. Every file the program reads
  now goes through one reader: too large, nested too deeply or carrying values JSON cannot
  hold, it is refused, moved aside, and the program opens.

- **Tooltips opened on the wrong monitor.** With the window moved to a second monitor,
  hovering a "?" put the explanation on the main monitor instead of next to what you were
  pointing at. The program asked Windows how big "the screen" is, and that answer is always
  the main monitor, whichever one you happen to be using. Tooltips now open on the monitor
  the window is on, including a monitor placed to the left of or above the main one. While
  fixing it: a tooltip near the bottom of the screen no longer slides under the taskbar.

- **A window left on a second monitor came back on the main one.** The program remembers where
  you left each window, then threw that away at the next start if the position was outside the
  main monitor - which every position on a second monitor is. Windows now open where you left
  them, and the check that saves you from a window restored onto a monitor you have unplugged
  still does its job. Settings, Event log and About open on the monitor the program is on too.

- **The command for checking your download did not work.** Both READMEs told you to run
  `gh attestation verify <file> -R donislawdev/BeanNetworkTester`, and it answers `HTTP 404`.
  It looks for proof the file was built on a runner, and the file you download is signed on
  the maintainer's own machine, so what travels with it is proof of the bill of materials
  instead. The command now says which proof to ask for, and every published release is
  checked with the exact commands the README gives you, so a broken one cannot ship again.

## [0.5.0] - 2026-08-20

**The short version.** Three things, and the first is about not losing your files when the
program is updated: profiles, window state and the CSV exports now live in your own user
folder instead of the program folder, an older version's files are copied over the first time
you start this one, and both the About window and `--doctor` tell you which folder is in use.

The second is about trusting what you downloaded. **The executable is signed now**, so Windows
names the publisher instead of saying "Unknown publisher", and the release carries proof you
can check yourself - a checksum, a bill of materials, and an attestation bound to the exact
file, verifiable without asking anyone. Groundwork for installing through WinGet and
Chocolatey is in place as well, though nothing is published on either yet.

The third is a new switch. **"Internet only" cuts your local network and leaves the internet
up** - the mirror of "LAN mode", for testing an app whose intranet server, NAS or printer has
gone away. Anything talking to itself on your own machine keeps working, but your router is on
the local network, so if your PC asks it for DNS, name lookups stop with it.

The rest is the usual: the Statistics figures can be copied, settings can be searched by name,
and a batch of table and layout fixes.

### Added
- **"Internet only (no local network)" - a new checkbox under "Traffic to modify", the mirror of
  LAN mode.** It drops traffic to and from local addresses and leaves the internet up, so you can
  test an app whose intranet server, NAS or printer has gone away. On the command line:
  `--internet-only`. Its counter is "Local network cut".
- **Two things to know before ticking it.** Loopback keeps working, so anything talking to itself
  on your own machine is untouched. But your router is on the local network, so if your PC asks it
  for DNS, name lookups stop with everything else. Both checkboxes can be on at once - that cuts
  everything except loopback, and the log says so when you apply it.

- **The search box on the Control page can be switched off.** Settings (the cog) has a new
  "Show the search box on the Control page" switch under Display. It is on by default, and
  turning it off takes the box away at once - Ctrl+F then goes to the search box in the
  Connections tab, the way it does from any other page.
- **The figures on the Statistics page can be copied.** Right-click any value on "Session" or
  "Live" for "Copy value" or "Copy the whole tab", or use the button on the panel itself - "Copy
  session details" beside the repro buttons, "Copy counters" under the grid. The text is exactly
  what the tab shows, one line per row, captions and units included, so it can go straight into a
  bug report. Until now every figure was a plain label: the computer name, the addresses and the
  counters could not even be selected, let alone copied.

- **You can now search for a setting on the Control page.** The box at the top right takes part of
  a field or section name, or a `--flag`. Every match is highlighted, the one you are on is filled
  in, and the `1 / 4` counter points at it. `Enter` goes to the next, `Shift+Enter` back, `Escape`
  clears, `Ctrl+F` focuses the box. A folded section opens for the search and folds back after it.
  Accents are optional: `opoznienie` finds `Opóźnienie`. A setting that lives in the Settings
  window is named rather than missed.

- **The download is signed.** From this version the executable carries a code-signing signature, so
  Windows names the publisher instead of saying "Unknown publisher". The key lives on a hardware
  card, so the signing is done by hand and the release page fills in two steps. Know what it does
  not buy: a new certificate has no SmartScreen reputation yet, so a warning can still appear for a
  while - it now says who signed the file. The attestation you check with `--bundle` is made after
  signing, over the exact bytes you download.

- **You can now check where a download came from, not just that it is unchanged.** Every
  release archive carries a signed build attestation, so one command answers "was this really
  built from that source":
  `gh attestation verify BeanNetworkTester-v0.5.0-windows-x64.zip -R donislawdev/BeanNetworkTester`.
  A checksum proves the file matches the release page; this proves the page came out of this
  repository's workflow, from a specific commit. The proof also ships **as a file**,
  `BeanNetworkTester-vX.Y.Z.sigstore.json`, so the archive can be checked against evidence that
  travelled with it. The README gives the exact command - it needs `--repo` and
  `--predicate-type` as well as `--bundle`.

- **Every release now carries an SBOM, signed against the download.** A standard SPDX file listing
  each third-party component with its version, licence and source - the same list `--license`
  prints, in a form tools can read. It is signed together with the archive, so
  `gh attestation verify` can prove that this build and this list belong to each other and came
  out of this repository. A checksum says the file arrived unchanged; the attestation says where
  it came from. Both READMEs show the command.

- **A run that would break everything now says so first.** Start with impairment on, nothing to
  aim it at and no time limit, and both the command line and the window say: this affects every
  connection on this machine, set a target or a time limit to narrow it. A warning, not a
  refusal. Silent in `--simulate`, and once the run is aimed or timed. The same line appears when
  a running session becomes unbounded, and in `--dry-run`. "LAN mode" counts as impairment here:
  on its own it cuts every connection that leaves the local network.
- **Ctrl+F, and the row menu from the keyboard.** Ctrl+F brings Connections forward and puts the
  caret in its search box, and does the same inside the event-log window. Shift+F10, or the menu
  key, opens the row menu on the selected connection. Nothing in the table needed a mouse before.
- **An empty table says why it is empty.** "0 of N" under the table was the only sign that a
  search had simply matched nothing, which reads the same as something being broken. It tells the
  two cases apart: nothing captured yet, or nothing matching what you typed.
- **`--help` starts with worked examples.** It used to open with 24 lines listing every flag,
  before a single readable sentence. Four examples now come first - a safe trial run, one aimed
  at an application, one aimed at a destination, and one for a pipeline - and the flag list
  follows. A mistyped flag shows the error instead of burying it under the same wall.
- **Numbers in the tables line up on the right.** Packets, bytes, ports, PIDs and times were
  anchored left, so 9 and 1000000 began at the same pixel and a column of numbers could not be
  scanned down. Addresses stay on the left where they read properly, and the short columns beside
  a number - protocol, "impaired?", the timestamp - sit centred so the two never touch. Applies to
  Connections and to both views of the event log.
- **An impaired row no longer relies on colour alone.** It is shown in bold as well as in orange,
  so it stays recognisable whichever columns you have chosen to show - including with the
  "impaired?" column hidden.
- **Connections: the search box can search one column at a time.** Plain text works as before,
  and now a term can name its column: `port:443`, `ip:10.0.0.0/8`, `pid:>4000`, `scoped:yes`,
  `dropped:>0`. Values use the same notation as the Control page fields, and several terms narrow
  together. A new "?" button lists the column names with examples. The search used to look at 6 of
  the table's 17 columns, so a PID was on screen and could not be searched for.
- **Connections: you can choose which columns the table shows.** Right-click, "Choose
  columns...", tick what you need. The choice is remembered for next time, and at least one
  column always stays. The table has seventeen of them, which is more than fits comfortably
  on a 1366x768 screen.
- **Connections: two new right-click actions on a row.** "Block this IP address" adds it to the
  blocking field, and "Leave this process alone" excludes that process from impairment. Both ADD
  to what is already in the field, so you can build a list one row at a time, and a repeat is
  ignored rather than duplicated. Like every other row action they fill the form only - press
  "Apply changes" to put them into a running session.

### Changed
- **Traffic in Connections is shown in the unit that fits the number.** A big flow used to read
  `5242880.0` under a `[KB]` heading, and a ninety-byte DNS answer read `0.0`. Every cell now
  carries its own unit - `5.00 GB`, `340 MB`, `90 B` - and so does the total line under the table.
  The `[KB]` has left the headers, because the number says it. `avg` is a packet size and stays in
  bytes. Sorting is unchanged, and the CSV export still holds raw bytes for your spreadsheet.

- **Your profiles, window state and CSV exports now live in your own user folder**
  (`%LOCALAPPDATA%\BeanNetworkTester`) instead of the program folder. Files from an earlier
  version are copied over on first start, and the originals stay where they were, so going back
  to an older build still finds them. The reason is updates: a package manager owns the program
  folder and replaces it, which would take your profiles with it. Both CSV exports now log the
  whole path. Set `BEAN_DATA_DIR` to keep everything somewhere else, for example on a stick.
- **"About" and `--doctor` now tell you which folder your files are in.** The folder belongs to
  the Windows account the program runs as, so starting it elevated on an account that is not an
  administrator uses that administrator's folder instead of yours. Nothing used to say so, which
  made saved profiles look lost. Both READMEs explain it, and an administrator can set
  `BEAN_DATA_DIR` system-wide to give every account one shared folder.
- **The SBOM published with each release now names the version of the tool that built it.** That
  component ships a piece of itself inside the executable, under its own licence, and the file
  could not say which version you were given. The two entries that still say "no assertion" say
  it because the files they describe carry no version at all, which is the honest answer rather
  than a guess.
- **The two LAN switches sit side by side.** "LAN mode" and "Internet only" are one decision seen
  from two sides, so they now share a row under "Traffic to modify" instead of being stacked with
  half a card of empty space beside each.
- **The search box on the Control page moved to the left of its row**, where the Connections tab
  keeps its own, and the right end of that row now shows `Ctrl+F` when you are not searching. The
  box used to sit alone against the right margin with the rest of the row empty, which read as
  something dropped onto the page rather than part of it.

### Docs
- **One more component named in the licence list.** `libtommath` now appears in the About window,
  in `--license` and in the third-party notices, with its licence and where its source lives. It
  ships with the program because the graphical interface needs Tk, and Tk brings it along - it is
  public-domain software and nothing here calls it directly. Nothing about how the program works
  has changed. It was missing from the list, and a list that claims to be complete has to be.

- **Four more guides on the website: no internet, timed scenarios, game lag and chaos testing.**
  How to take the internet away from one app while the local network keeps working, how a scenario
  file changes conditions on a timeline (with the seven that ship listed straight from the folder),
  what to set when testing a game client, and how to inject network faults repeatably in a pipeline.
  Each one also says what it cannot do.
- **The comparison page now answers "I came from another tool".** A table putting this next to
  netem on Linux, Clumsy, NetLimiter and proxies like Fiddler, with what each one is for and what to
  expect here - including the cases where one of them is the better answer.
- **The website has a download page and reference tables.** The download page says the price, the
  system, the rights it needs and what is in the release, with the two commands that check the
  archive is the file we built. The reference page lists all seventeen profiles with the values they
  set, every setting with its flag, unit and range, and every exit code - generated from the program
  itself, so they cannot disagree with it. The footer now links the project's accounts.
- **Eight guides on the website, in English and Polish.** Packet loss, latency and jitter, speed
  limits, breaking connections, aiming at one application, running network tests in a pipeline, how
  this compares with other Windows tools, and the questions people ask before downloading. Each one
  says which numbers are worth trying and gives the command that does it. The field and profile names
  in them come from the program's own language files, so they cannot drift from what the window
  actually says.
- **The project has a website: <https://beannetworktester.donislawdev.com/>** In English and
  Polish, dark like the program, with the download one click away. It says what the tool does to a
  network and how to start in three steps. It loads nothing from anywhere else - no trackers, no
  cookies, no outside fonts - and sets no cookies of its own. Polish version: `/pl/`.
- **The licence notices now list everything the download actually contains.** Scanning the built
  package turned up three things shipping in every release that no list mentioned: zlib, libffi and
  Microsoft's C runtime - 42 files of the latter, over half the bundle. All permissive or
  redistributable, so nothing was ever breached; the notices simply were not complete. The bundled
  Python licence was also a truncated copy, missing the part covering software Python itself
  includes; it is now the full text. `--license` reports the WinDivert driver version instead of
  the word "bundled".
- **Every number in the presets says where it came from.** The comment block in
  `beantester/presets.py` now carries authors, venue and a DOI for each study, and the Ookla
  figures name the period and the date they were read. Three entries looked like citations without
  being ones - the bufferbloat figures are marked as a typical range and the 3G latencies as
  general knowledge, rather than dressed up as sourced. Both READMEs gained a trademark note: the
  names say whose measurements these are, and the project is not affiliated with them.
- **The buffer help sheet no longer promises more lag than the buffer can give.** It told you to
  enter how many ms of lag you want, which is right for a small buffer and optimistic for a large
  one: the number is the most the queue can add, and one small download may never fill it.
  Measured against a real link, 2000 ms gives a single ordinary download about a quarter of that,
  and several downloads at once nearly all of it. The sheet now says so in one added line.
- **`--help` reads like ordinary writing.** Six flags described themselves with a semicolon
  joining two halves of a sentence: `--preset`, `--filter`, `--buffer`, `--dst-ip`, `--block-ip`
  and `--block-port`. They now use a full stop or a comma, like the rest of the program's text.
- Both READMEs now say in the licence section that **what you make with the tool is yours**.
  Scenarios you write, saved profiles and config files, reproduction reports, CSV exports, logs
  and screenshots are your own work: the GPL covers the program, not its output, and using the
  tool does not oblige you to publish anything. The example scenarios shipped in `scenarios/`
  are part of the project and stay GPLv3.

### Fixed
- **A filter ending in a backslash no longer swallows the one after it.** Type a Windows path with
  its trailing separator and a second name - `C:\, chrome.exe` - and the tool showed two filters
  while using one, because that backslash ate the comma between them. The stray backslash is now
  dropped as the filter is read. It never meant anything on its own, so nothing you can usefully
  write is affected, and what the filter line says is what the filter does.

- **Column tooltips in Connections no longer describe the wrong column.** With any column hidden,
  every header to its right explained its neighbour instead - and with only a couple of columns
  left, the tooltip could describe a column that was not on screen at all. The tooltip now follows
  the header the pointer is actually on, whichever columns you have chosen to show. The same fix
  applies to the event log.

- **The Settings window no longer scrolls off the top of itself.** Dragging its scrollbar upwards
  pushed everything down and left a blank band above the first setting, as if the window had lost
  its contents. It now stops at the top, and the same fix applies to the Control page.

- **Hiding columns in Connections no longer leaves the table half empty.** The columns you keep now
  widen to fill the space the hidden ones left, instead of huddling on the left with bare background
  beside them. A column you have dragged to a width of your own keeps it - widening happens when you
  change which columns are shown or resize the window, never behind your back. Columns still stop at
  three times their normal width, so with only one or two narrow columns on screen some space is
  left over rather than stretching them absurdly wide.

- **The row limit no longer says the same thing twice.** The field read
  `50000 rows (0 = off)   0 = no limit`. The unit is now just `rows`, and the note beside it still
  explains what 0 does.


- **Blocking everything now warns you, like every other way of affecting everything.** A block
  normally limits its own damage, because it names an address or a port - so it never raised the
  "this affects every connection" warning. But `*` names everything: it cut the whole machine and
  said nothing, while a 50% loss, which only slows things down, warned. Any blocking expression
  that matches everything now counts as affecting everything. A real block - `172.*`, one subnet,
  one port - is unchanged and still silent, and so is a block with a target or a time limit.

- **The labels on the Control page are punctuated the same way now.** Ten of them were missing
  the colon the others had, so "Loss", "Corruption" and "Duplication" sat directly beside
  "Latency:" and "Jitter:", and the link-drop section contradicted itself in two adjacent
  boxes - "Period:" next to "Downtime percent". Tickboxes keep their plain caption, which is
  right: nothing follows them. Messages that name a field drop the colon, so an out-of-range
  value now reads `Field 'Latency' must be between 0 and 600000` instead of `Field 'Latency:'`.

- **A run with several bad values now names them all at once.** `--loss 500 --latency -5
  --dup 900` reported the latency and stopped, so you fixed one, ran again, and met the next.
  All of them come back in one message. The window still reports the field you are typing in and
  nothing else, which is what you want while typing.

- **A mistyped preset suggests the one you probably meant.** It used to answer with the full list
  of seventeen ids and leave you to find the difference. The tool already did this for a mistyped
  setting in a config file, so preset names were the odd one out.

- **A target that means "everything" no longer counts as aiming at something.** Start with
  impairment on and a target of `*`, and the tool stayed quiet, because a target was set - to
  every program on the machine. The warning about affecting every connection now appears for any
  expression that does not narrow anything: `*`, a regular expression matching all, a PID range
  covering all, or a destination of `0.0.0.0/0`. A real target is unaffected and still silences
  it, and so does a real target with an exclusion beside it.

- **The "process" column now says when its answer was taken.** The name is read once, when the
  connection first shows up, and never again - which is why a row can still name a program that
  has since closed. The tooltip said none of that, so a name that outlived its program looked
  like a mistake.

- **Two unsafe things the window did while closing.** A tooltip could build a new, invisible
  window at the exact moment its own window was being taken apart, and the tool kept a reference
  to every tooltip window it had ever made, including the closed ones. Neither has been shown to
  cause the crash they were found while looking for - both are simply wrong, and both are gone.

- **A crash of the window itself used to leave nothing behind.** Some crashes happen below
  Python, and the file that catches those was only switched on once a capture started - so the
  window could die with nothing running and leave no record anywhere. It is switched on when the
  window opens now, and beside it the tool keeps a short note of what it was doing: which tab was
  open, whether a session was running, which extra windows. A normal exit still removes both.

- **A connection could be handed to "System" in the middle of its life.** Windows announces some
  connections twice - once for the program that opened it, once for the system itself - and the
  tool believed the second one. From that moment the connection belonged to "System": it stopped
  being impaired even though your target opened it, and that is the name the Connections tab
  showed for it. It happened to two to four connections out of every twelve here.
- **Short connections of the process you target are no longer missed.** A browser opens a new
  connection for almost every page, often from a brand new process, and many of them are over in
  well under a second. The tool used to notice them a fraction too late, so the shortest ones
  finished untouched - listed with the right process name and "impaired? no" beside it. It now
  learns each new connection the moment it appears. Measured with 12 fresh processes opening one
  short connection each: 4 escaped before, 1 out of 96 after.
- **Closing one copy of the tool no longer breaks the one that is still running.** The WinDivert
  driver is shared by the whole machine, and the copy that closed was unloading it out from under
  the copy that was working - which is why a second window could not start any more, and said
  "run as Administrator" while doing it. Whoever leaves last now does the unloading, and a copy
  that leaves early says so in its log. The driver still gets unloaded, so the program's folder
  can still be deleted afterwards.
- **A start that arrives a moment too early now waits instead of failing.** If another program
  using WinDivert is still shutting the driver down, START waits up to half a second for it
  rather than reporting an error you would fix by trying again.
- **`--doctor` no longer calls a machine healthy while nothing can start.** A driver caught
  mid-unload was reported as fine - the one state in which every start fails. It is now a warning
  that says what it means and what to wait for.
- **A failed START now tells you what actually went wrong.** Whatever the reason, the window said
  "Run as Administrator" - including to people who already were. The commonest case is not about
  rights at all: close one copy of the tool while another still runs, and Windows reports that the
  device does not exist, because the shared driver is still shutting down. That case now says so,
  and says to try again in a few seconds. A rejected traffic filter, a missing driver file and a
  blocked driver each get their own sentence too.
- **The licence notices now point at the files that are actually there.** The instructions for
  replacing WinDivert with your own build named `WinDivert.dll` in `_internal\pydivert\`; the
  program ships `WinDivert64.dll` in `_internal\pydivert\windivert_dll\`. Replacing the library
  is a right the LGPL gives you, and directions you cannot follow are not much of one.
- **The PyDivert replacement instructions were wrong, and quietly so.** They said you could drop a
  modified `pydivert` package into `_internal\`. Measured against a real build: the copy inside
  the executable wins, and the replaced module even reports the path you used, so it looks like it
  worked. The notices now give the two routes that do work - rebuild the application against your
  version, or run it from source - and the written offer of source now lasts the three years the
  licence asks of an offer.
- **"About" now carries the no-warranty notice.** The GPL defines a legal notice as four things
  together: copyright, no warranty, your right to pass the program on, and where to read the
  licence. The window had three of them.
- **Error messages say what to do instead of who is at fault.** A config file with an unusable
  number answered "Invalid value for 'loss'". It now says the setting needs a number between 0
  and 100, and quotes back what it got. A misspelled setting in a scenario file gets the same
  "did you mean" suggestion config files have always had, an unknown scenario action lists the
  ones that exist, and saving a profile names the field instead of "Values must be numbers".
- **A skipped expression no longer names the wrong feature.** The line about an expression that
  could not be read claimed targeting was switched off, even when the expression was a blocking
  rule.
- **A broken scenario file no longer starts the session first.** `--scenario` with a file the tool
  cannot read used to open the capture, impair traffic and only then report the problem. The file
  is now read before anything starts, exactly as `--dry-run` already checked it. Same exit code as
  before.
- In the Settings window, "Capture only the targeted traffic" stayed clickable after you pressed
  START, if the window was already open at the time. Ticking it did nothing until the next
  session. It now greys out for as long as the session runs, with the same "locked while running"
  note as every other option that is only read at start.
- **The two LAN checkboxes were touching.** "Internet only" started right where the "LAN mode"
  label ended, with nothing between them, so the pair read as one control. They now have the same
  gap as any other two settings sharing a row.
- The right-click copy menu on the Statistics page opened with a white background instead of the
  dark one used everywhere else. It now looks like the menu in the Connections table, on both
  Live and Session.
- **A reproduction command left out `--narrow-filter`.** A session started with "Capture only the
  targeted traffic" produced a command that re-ran a WIDER capture, so the packet counts of the
  re-run could not match the report they came from.

## [0.4.0] - 2026-08-01

**The short version.** This release is about numbers you can trust and targeting that catches what
you aimed at. If you read nothing else:

- **Aiming at a process now catches a connection from its first packet**, TCP and UDP alike.
  "Drop SYN" combined with a process target previously did nothing at all, and DNS and QUIC walked
  past untouched.
- **"Effective loss" was wrong and is now right.** It counts every impairment, over the traffic you
  aimed at. A session losing 90% of its traffic to a speed limit used to report 0.0%.
- **Presets and the shipped scenarios were recalculated** against published measurements. Latency
  was applied twice, and three presets were eight times too fast.
- **A session moves about 1.3x more packets a second**, and a delay you ask for arrives without the
  old few-millisecond surcharge.
- **New: "Capture only the targeted traffic".** On a real run without it, the driver threw away 43%
  of the traffic you had aimed at before this tool ever saw it.
- **New: "Show only the targeted traffic"**, five new presets, a "Driver queue wait" reading, and a
  warning when your target shares a port with another program.
- **Config and scenario files now reject a typo** instead of ignoring it.
- Plus a long list of fixes to the counters, the Connections table and session start/stop.

**If you script this tool, read the BREAKING section**: presets, "Effective loss", profiles, the
statistics CSV, the connections CSV and the reproduction report all changed shape or meaning.

### BREAKING

- **A misspelled setting in a config file is now an error.** `"latancy": 300` used to load in
  silence, so `--dry-run` said *"Configuration is valid"* and the run went out with no latency at
  all. Unknown settings now fail with code `3`, naming the key and suggesting the near miss. Files
  this tool saved keep loading. A hand-written file with an unknown name will not.

- **A mistake in a scenario file now says so instead of doing nothing.** `"duraton"` used to leave a
  reset at its default and `"lop"` used to turn looping off, both silently, so the tool looked like
  it was ignoring your file. Unknown keys, in a step or at the top level, are now an error naming
  the key. A correct file keeps working.

- **A scenario that ends now ends the run.** A non-looping scenario with a timeline used to print
  "Scenario finished." and then run forever, which in a pipeline is a job that hangs to its own
  timeout and writes no `summary`. Such a run now stops with `stop_reason: "scenario_done"` and says
  so at the start. `--duration` still wins wherever you pass it.

- **The old `reset_now` scenario action is gone.** `reset_tcp` does the same thing and is now the
  only action. A file still using `reset_now` will not load and says which step to fix. The
  "Reset TCP now" button is unaffected.

- **The presets were wrong and are now checked against published measurements.** Latency was set as
  if it were a ping, but it is added in both directions, so "Satellite link" at 600 ms delivered a
  1200 ms ping. Three presets held kilo**bits** where the field wants kilo**bytes**, making them
  eight times too fast. **If you scripted `--preset`, your traffic changes.** Ids are unchanged, but
  `--preset "Satellite link"` is now "Satellite (geostationary)".

- **The shipped scenarios in `scenarios/` were recalculated** the same way, so a scenario and a
  preset describe the same network with the same numbers. The ping you get is now the number written
  in the file.

- **"Effective loss" now means what its name says, and your numbers will change.** It used to be the
  configured Loss percentage over every packet seen, ignoring speed limits, blocking, LAN cut, link
  outages, resets, dropped SYNs and expired NAT. It now counts every impairment, over the traffic you
  aimed at. `effective_loss_pct` and `effective_corruption_pct` moved with it, so reports from before
  and after are not comparable.

- **"Duplicated" counts packets actually sent twice, not packets the tool decided to duplicate.**
  Under load the copy was thrown away while the counter rose anyway: 40 packets in, "Duplicated"
  read 40, nothing reached the wire. This matches "Corrupted", which always counted only real
  changes. Reports from before and after are not comparable on that field.

- **Profiles now remember more of the link:** latency spikes, link outages (flapping) and the buffer,
  on top of the original seven fields. Outages are why it was worth doing - a profile can finally
  describe a link that cuts out. Old profiles load exactly as before. Picking a preset now clears
  all of these, so "Perfect network" really does clear everything, and `--preset` finally does what
  the window does.

- **The Connections table now shows what arrived AND what was offered.** "down", "up" and "total"
  held *captured* bytes under headings meaning delivered, so a row could read 5 MB while the
  application got 0.4 MB. Those three are now delivered, and new **"down seen"** / **"up seen"**
  hold what was captured. **The connections CSV changed shape**: the three old byte columns are
  replaced by six `delivered_*` and `captured_*` ones, renamed rather than reused.

- **The reproduction report's "connections reset" counted packets, not connections.** One reset
  connection could report itself as 50. The report now carries three keys that answer three
  questions: `connections_reset`, `rst_packets_dropped` and `rst_sent`. The statistics CSV gained a
  matching `connections_reset` column. Nothing on screen changed.

- **The statistics CSV gained `capture_narrowed` and `packets_in_scope` columns.** The first records
  whether "Capture only the targeted traffic" was in effect, without which two rows under one header
  can count completely different traffic. Your existing file is moved aside with a timestamp and a
  fresh one started, as it already is whenever columns change, so no row misaligns. A script reading
  by column position needs the new offsets.

- **`--gui` no longer accepts any other option.** `--gui --loss 30 --duration 600` used to open no
  window and quietly impair in the background, with no STOP button anywhere. It now stops with a
  usage error (code `2`) and says what to do instead. If a script relied on this, delete `--gui`
  from it.

### Added

- **Five new presets:** Satellite (low orbit), Distant server (another continent), Congested home
  link (bufferbloat), Train / metro (tunnels) and In-flight Wi-Fi. Two are worth a note: bufferbloat
  only bites once you really saturate the link, and Train / metro is the only preset that takes the
  connection fully down, so your application has to reconnect rather than just slow down.

- **"Show only the targeted traffic"** (Settings, off by default) points the counters, the chart, the
  Connections table and the connections CSV at your target alone. It changes what you **see**, never
  what is captured or impaired. Three things deliberately do not follow it: "Queue overflow",
  "Dropped at stop" and "Send failed" always cover everything, because they count the tool's own
  losses. The statistics CSV carries both totals instead. Reports and `--format json` are unchanged.

- **"Capture only the targeted traffic"** (`--narrow-filter`) pushes your destination IP and port
  into WinDivert, so traffic that could never be impaired is not handed over at all. It is a
  correctness fix, not just a speed one: measured on a real run, without it the driver threw away
  **43% of the traffic you aimed at** before the tool saw it. It applies at START, and does nothing
  for a process target, a wildcard or an `re:` pattern - the run says which.

- **"Driver queue wait (peak)"** in the Session tab shows how long packets waited inside WinDivert
  before the tool saw them. That is the one delay the tool adds and counted nowhere. It is measured,
  not estimated. Expect a fraction of a millisecond when idle; above 50 ms the log says so. Blank
  under `--simulate`.

- **A session now records the WinDivert queue it ran behind** (length, time and size) in the log and
  in the reproduction report, so a report from a machine you do not have in front of you says which
  queue produced its numbers.

- **The tool now warns when your target shares a port with another program.** Windows lets several
  programs hold one local port - that is how mDNS, SSDP and DHCP work - and this tool decides what to
  break from the port number. On this machine four ports out of 127 were shared, one of them by five
  programs. Applying a target now names the port and who holds it, so you know that part of the
  result is a coin toss.

- **The command line says when your target stops matching**, instead of finishing green in silence.
  Measured: aiming by process id and restarting the program left five out of five new connections
  untouched with nothing in the output. Aiming by **name** recovers on its own and costs only the
  first connection. Aiming by **process id** never recovers. If the program under test restarts, aim
  by name.

- **Every run with a process target ends by saying how much of the captured traffic was yours** -
  "In scope: 40 of 500 captured packets" - and calls it out when that is zero. A run where your
  target caught nothing looks exactly like a run where your application coped. It is a warning, not
  a failure, because a quiet target is perfectly ordinary.

### Changed

- **The checkbox is now called "Capture only the targeted traffic"**, not "Narrow the driver filter
  to the target". The old name described the machinery. The `--narrow-filter` flag is unchanged, and
  its tooltip was rewritten to say what it does and when it will not apply.

- **A session moves about a third more packets a second.** The tool handles packets on two threads,
  and Python left one waiting up to 5 ms for its turn - that waiting, not the work, was the limit. A
  session now asks for shorter turns and hands the setting back at STOP. Measured on loopback and a
  real card: **1.33x to 1.36x, in 24 comparisons out of 24**, at slightly less processor time per
  packet.

- **A packet you did not ask to change goes back on the wire exactly as it arrived**, and the session
  moves about 12% more traffic for it. Checksums used to be recomputed for every packet, including
  untouched ones, which also meant a session with nothing configured did not quite pass traffic
  through unchanged. Measured: **1.12x more packets a second, 8 comparisons out of 8**, and 24 MiB of
  TCP arrived byte for byte over a real card.

- **Targeting a process no longer competes with the traffic it is measuring.** Working out which
  sockets belong to your target used to happen on the thread handling your packets, dozens of times a
  second. It now runs on its own thread. A freshly opened connection is still impaired within tens of
  milliseconds and STOP stays immediate.

- **Semicolons are gone from the interface texts and both READMEs.** Twenty-one tooltips and about
  eighty lines of documentation used them to join sentences, which is not how people write. Code
  samples keep theirs, where a semicolon is syntax.

- **"Spike chance" and "Spike size" moved to "Latency (ping)"** from "Advanced (NAT / connections)",
  because a spike is latency. Nothing about how they work changed, nor their flags, nor their place
  in a profile.

- **"Blocking (firewall)" starts collapsed** on a fresh install, like the other advanced panels. If
  you have used the tool before, your own choices are remembered.

- **The Latency and Jitter tooltips say the thing that was easy to get wrong:** ping rises by about
  twice the latency you set, because both the request and the reply are delayed, while jitter widens
  the wobble by about 1.4x rather than doubling it. Both READMEs explain it too.

### Fixed

- **Aiming at a process missed the first packet of every new connection.** Measured: 20 fresh
  connections with "Drop SYN" at 100% produced 20 successful connections and not one dropped SYN, so
  **"Drop SYN" plus a process target did nothing at all**. The first packet is now checked against
  the live socket map.
  **What changes for you:** connections aimed at a process now take longer to open and a minority
  fail outright, which is what a bad network does. If a test measured "time to first byte" under
  impairment, expect it to move.

- **Aiming at a process did not touch the first packet of a UDP exchange** - and DNS and QUIC take a
  fresh port every time, so it did not touch them at all. If you tested a game, a video call or a
  browser over QUIC and the impairment seemed weaker than configured, this is why. Ordinary TCP data
  is deliberately still not re-checked: measuring showed it would cost throughput for nothing.

- **The live "which app owns this port" map could be dragged backwards by a stale reading**, so a
  connection was briefly credited to the wrong application. A periodic sweep of the socket table,
  always a little behind, was applied on top of the live signal from the driver. Measured over 25
  seconds of ordinary traffic: **919 times**. Readings are now weighed by when they were taken.

- **Targeting could follow a process id after the process was gone**, and Windows hands those numbers
  out again. A restarted target could come back under a remembered number and **not be impaired**,
  while an unrelated program inheriting that number **was**. The tool now checks the process is still
  the same one, and forgets it when it closes its last connection.

- **Three fixes to short-lived and freshly opened connections.** Targeting now follows the system's
  socket events instead of scanning a few times a second, so a connection that opens and closes
  between two scans is no longer missed. The Connections table fills in the owning program from the
  first packet instead of leaving the row blank. And setting a process target no longer makes the
  first START pause for a second or two.

- **The "impaired?" column now reflects the whole session, not just this instant.** It asked whether
  the port was in the target *right now*, so a row flipped to "no" the moment its connection closed
  and a run impairing all of Chrome looked like it caught almost nothing. The column, the row
  highlight, the sort and the CSV now read one record, so they cannot disagree.

- **The tool kept pausing itself and then blaming WinDivert.** Every so often it spent up to half a
  second working out which program owns which connection, stopped collecting packets while it did,
  and then told you the driver's queue was backing up and to narrow your filter. The delay was its
  own. Measured over 95 seconds with programs constantly starting: the worst pile-up dropped from
  **508 ms to 17 ms** and the warning stopped appearing.

- **The "driver held a packet" warning described lost accuracy when what you were losing was
  traffic.** Measured on a deliberately overloaded run: at 138,000 packets a second offered, the tool
  moved about 14,000 and **91.75% was thrown away by the driver before the tool saw it**, while every
  drop counter on screen read zero. The warning now says a full driver queue means dropped packets,
  not just late ones.

- **With "Capture only the targeted traffic" on, the Statistics and Connections tabs said the exact
  opposite of the truth**, keeping their "counters cover ALL captured traffic" line while the driver
  had been told to hand over nothing else. The checkbox tooltip promised the opposite and both
  READMEs contradicted themselves. Both notes, the chart caption and the READMEs now describe what
  the figures actually cover, including the case where a process target is set as well.

- **Four fixes to the Scope settings.** The two "only the targeted traffic" switches now sit in one
  **Scope** card instead of separate panels a few rows apart, with a line that tells you **before
  START** whether your destination can actually be narrowed. The Settings window scrolls, so no group
  falls off the bottom. Starting a session logs which of the two outcomes you got. And the Session
  panel gained a **"Capture"** row, so a saved run says which traffic it counted.

- **Three counters were lying about how much was lost.** "Buffer overflow" and "Dropped at stop"
  charged for duplicate copies as well as packets, so a run duplicating everything reported nearly
  twice as many dropped as captured. A connection's "dropped" count ignored packets its own queue
  threw away. And packets the tool failed to re-inject left the arithmetic entirely - those now have
  a **"Send failed"** counter, a banner and an event-log entry, throttled so they cannot flood the
  log.

- **Three tooltips were telling you things that were not true.** "Dropped" claimed to count link
  outages, which have had their own counter for a while. "Downloaded (MB)" promised a figure that
  never appeared. And "Effective loss" read as "never reached the far end" when it measures damage
  done on this machine - loss out in the network never arrives here, so nothing here can count it.
  No numbers changed.

- **The delay you set is the delay you get.** Windows rounds up the wait used to hold a packet back,
  and it was a fixed surcharge rather than a percentage, so it barely showed at 100 ms and swamped
  small settings. Measured with a plain `ping`: asking for 10 ms used to cost 12.6 ms extra and now
  costs 1 ms, the same 1 ms as at 50 ms. Jitter below about 15 ms used to vanish into the noise.

- **Long cut-offs and NAT blackouts now last as long as you set them.** The tool forgets a connection
  it has not seen for a while, and a forgotten connection looks brand new - so a reset cooldown above
  about half a minute resumed after roughly 30 seconds however long you asked for, and "NAT mapping
  expiry" at 30 seconds never blocked a single packet.

- **"NAT mapping expiry" now really cuts the incoming direction.** The packet rejected for "the
  mapping has expired" was itself counted as activity, so the mapping reopened on the spot: an app
  that never sent a keep-alive lost about one packet every five seconds and otherwise worked, passing
  a test it should have failed. Incoming traffic now stays cut until the application sends something.

- **"Reset connections" now works where it claimed to.** It no longer fires on a connection that is
  still opening, where the forged reset carries no acknowledgement number and Windows is entitled to
  ignore it - measured, the connection hung until its own timeout. And it now really resets **local
  (loopback) connections**, which previously just went quiet for the cooldown while the tool reported
  an RST as sent. Connections to other machines were never affected.

- **Ping traffic never appeared in the Connections tab**, which claims to list all of them - anything
  without ports was silently left out. Thirty seconds of pinging left the tab empty while the
  counters ticked up beside it. Portless traffic is now listed as one row per address with the port
  cells empty.

- **The Connections tab could empty itself instead of dropping its oldest rows.** When many rows
  carried the same timestamp they all fell on the same side of the "old" estimate, so far more went
  than intended - in the extreme, everything. It now refuses to drop below the level it is trimming
  to.

- **When the capture could not start, the tool told you the wrong reason.** A handle that failed to
  open produced `WinDivert handle is not open` - a symptom naming nothing - while the real cause went
  to a diagnostic file nobody reads. The helpful messages both interfaces already had, including the
  window's "run as Administrator" hint, could therefore never appear. Starting now fails immediately,
  with the reason.

- **Four ways a session mishandled its own start and stop.** A failed start could leave the tool
  holding your traffic without impairing it, refusing every later START. Ending a session kept hold
  of your traffic for a moment while tidying up, so a connection could stall. STOP could take two
  seconds in two different races. And the log could print a fault above its own "Start" line.

- **An unforeseen error during a run is now an exit code, not a stack trace.** A failure inside the
  reporting loop escaped as a raw traceback with code `1`, which is also "the session could not
  start", so a pipeline could not tell an internal bug from a driver that would not open. It is now
  `runtime` (`1`) with a line saying what happened, **and the run still writes its complete
  `summary`** - a `--format json` file no longer ends mid-stream.

- **Three fixes to `--dry-run` and `--doctor` claiming more than they checked.** `--dry-run` said
  "Configuration is valid" about a command that then exits `7`, so it now says which half it checked
  and points at `--doctor`. It also reads your `--scenario` file now, which it never opened.
  `--doctor` no longer calls a driver "not loaded" when Windows simply refused to let it look.

- **Three fixes to the shared-port warning.** It listed your own target among the strangers, because
  a program like Chrome runs several processes. It offered two possible outcomes when the socket
  table already decides which one applies. And it printed bare numbers, so `5353` read like a fault
  rather than mDNS. It now says `5353 (mDNS)`, names the program, and states the one outcome that is
  true.

- **Three files could stop the program from starting, and no longer do.** A translation file with a
  malformed header, a window-layout file with an entry in the wrong shape, and a `--config` file that
  was valid JSON but not a set of settings - the last one reported the tool as having crashed. Each
  is now skipped or reported clearly, and the rest of your setup is kept.

- **Four smaller interface fixes.** The throughput chart could be squeezed until it vanished on a
  narrow window (the Live tab now scrolls). "Close" was cut in half at the bottom of the Settings
  window. The profile picker cut long names off at 24 characters. And "Save profile..." opens with
  the cursor already in the name box.

- **Two things left litter behind.** A failed "Export connections CSV" left a stray `.tmp` file next
  to the real one, and stopping a session could file a crash report in `crashes/` for an ordinary
  STOP. Neither happens now.

- **Starting a second scenario without stopping the first is no longer possible.** The engine
  replaced the running one and left the old one going in the background, so two scenarios fought over
  the same settings. Nothing in the program does this today, so it is a guard rather than a bug you
  could have hit.

### Docs

- **Both READMEs now document the scenario file format, the seven shipped scenarios, both CSV exports
  and all 17 Connections columns** - none of which were written down anywhere. The column meanings
  existed only as tooltips, and the CSV headers only in the code.

- **Three corrections to what the READMEs claimed.** A connection is in scope "the moment it opens"
  only for a program the tool already recognises, not for that program's *first* connection. An
  exclusion like `!chrome` also covers every connection whose owner could not be identified, so do
  not use one to protect an application - name the one you *do* want broken. And both files explained
  greyed-out fields with an "Enable" checkbox that no longer exists.

- **The Requirements and Tests sections now match reality.** `psutil` is not what makes process
  targeting work on Windows - the socket table and process names come from the OS, and targeting
  keeps working without it. Source installs work on Python 3.10 and newer while CI tests and builds
  on 3.14 only, which is the version frozen into the released `.exe`. The Tests section also now
  covers the GUI render check and how a release is produced.

## [0.3.0] - 2026-07-20

### Changed

- **Bean Network Tester is now free and open-source software under the GNU GPL v3.** It was
  previously released under a proprietary "free to use, no resale" licence; it is now the GNU
  General Public License, version 3, so you may also study the source, change it, and redistribute
  it - including modified versions - as long as you pass it on under the same terms. The "About"
  window and the `--license` command show the new licence.

### Added

- **New "Settings" window (gear icon, top-right).** App preferences now live in one place,
  reached from a gear button in the header where the language box used to be. The language box is
  no longer in the header, and the row limit is no longer on the Control page. It holds:
  - **Interface language** and the **table row limit** (moved here).
  - **Chart history** - how many seconds of throughput the graph keeps (default 120 s).
  - **Log lines kept** - how many lines the log strip at the bottom holds (default 500).
  - **Ask before closing while running** - turn the close confirmation on or off.
  - **Restore the last profile on startup** - reopen with your last picked profile already filled
    in (it does not start a capture - you still press START).
  - **Reset window layout** - forget the remembered window size/position, collapsed sections and
    table sorting, and recentre the window (your settings and session are kept).

  Chart history, log length and the switches are remembered across restarts.

- **New "Dropped at stop" statistic.** Packets that were still waiting in the delay queue
  when you press STOP are now counted (and shown in Statistics) instead of quietly disappearing
  from the totals. They were not lost in the network - the session just ended before they were
  sent. Expect a small nonzero value whenever you stop a run that uses latency or a speed limit.

- **A "?" help button next to the speed-limit "Buffer" field.** Hovering it shows a short
  description; clicking it opens a plain-language guide to what the buffer does and which value
  to pick for which kind of test (capping speed, faking a laggy link, or seeing packet loss).

- **The window shows at a glance when a capture is running.** While a session is live the
  title bar gains a "● RUNNING" tag and the app icon (title bar and taskbar) switches to a
  bean with a red recording dot, so it is obvious the tool is working even when the window is
  minimised. It reverts the moment you press STOP.

- **New "Loopback only (127.0.0.1/::1)" traffic filter.** A new choice in "Traffic to modify"
  (and `--filter loopback` on the command line) captures only loopback traffic, for testing
  communication between processes on the same machine. Covers IPv4 and IPv6, like every filter.

- **Buttons now show their keyboard shortcut in the tooltip.** Hovering START/STOP, "Apply
  changes", "Save file..." or "Load file..." shows its shortcut (`F5`, `Ctrl+Enter`, `Ctrl+S`,
  `Ctrl+O`) on a second line, so the shortcuts stop being hidden.

- **This machine's name and private IP shown in Statistics -> Session.** The Session
  sub-page now lists the computer name and this machine's private IPv4 and IPv6 addresses,
  so you can tell at a glance which machine and network a capture is running on. Nothing is
  sent anywhere to find them (no public-IP lookup) - an address that does not exist on this
  box, for example IPv6 on an IPv4-only network, shows as "-".
- **Block traffic to chosen ports and IP addresses** - a firewall inside the tool. A new
  "Blocking (firewall)" section on the Control page, and `--block-ip` / `--block-port` on the
  command line, drop all traffic to the destinations you list. Blocking triggers on IP OR port
  (leaving one field empty means "any"), accepts the same syntax as targeting (lists, ranges,
  CIDR, wildcards, `!` to exclude, IPv4 and IPv6), and respects process targeting - point the
  tool at your app and only its traffic to those destinations is cut. A new "Blocked" counter
  (CSV column `dropped_block`, NDJSON `drop_block`) reports how many packets a block dropped.
  Ships with a new example scenario, `scenarios/blocked-endpoint.json` (a backend/API endpoint
  goes dark, then recovers), and blocking examples in both READMEs.
- **Separate download and upload columns in the Connections table.** Each connection
  now shows received traffic ("down[KB]") and sent traffic ("up[KB]") side by side,
  each sortable on its own. The old "KB" column, which was already the sum of both, is
  relabelled "total[KB]" so it is clear it means the combined traffic.
- **More per-connection detail in the Connections table.** New columns: **impaired?**
  (whether the connection is in your targeting scope - being broken, not just watched -
  with those rows subtly highlighted), **dropped** (packets dropped on that connection by
  the active impairments), **PID** (process id, so two instances of the same program are
  told apart) and **avg** (average packet size in bytes). A footer under the table sums
  download, upload and total traffic across every connection your search matches - not just
  the rows shown under the display limit.
- **Export the connection list to CSV.** A new "Export connections CSV" button on the
  Connections page saves the current view (honouring your search and sort) to
  `bean_network_tester_connections.csv`. The file mirrors the table: a column for every
  field on screen - process, PID, impaired?, dropped, download/upload/total as separate raw
  byte columns, and average packet size - for analysis in a spreadsheet.
- **Link buffer for the speed limit** (`buffer` field / `--buffer`, default 2000 ms,
  0 = unlimited). The rate limiter now models a finite link buffer: offered traffic
  above the limit is dropped once the buffer fills, which bounds the added latency to
  ~`buffer` ms and lets a mid-session rate INCREASE take effect within that window.
- **"Rate-limit drop" counter** (`drop_rate`, CSV `dropped_rate_limit`) for packets
  dropped by a full speed-limit buffer - counted separately from "Loss" and from the
  tool's own "Buffer overflow".

### Changed

- **The default link buffer for the speed limit is now 1000 ms (was 2000 ms).** It only affects
  runs that use a download/upload limit or a schedule; it halves the extra latency a rate-limited
  link can build up and lets throughput schedules with ~1 s steps track more closely. Set
  `--buffer` (or the Buffer field) to any value to override.

- **Clearer "Corrupted" tooltip.** It now explains that packets without a payload (e.g. bare
  ACKs) cannot be corrupted, so the count can sit below the corruption percentage you set.

- **The interface was reworked for clarity and everyday use (GUI overhaul).** A pass over
  the whole GUI from earlier development: it now scales crisply on high-DPI and mixed
  multi-monitor setups, the Statistics tab is split into Live / Session / Events sub-pages
  so panels are no longer clipped on smaller screens, the Control page groups settings into
  collapsible sections, disabled controls now clearly look disabled, and the window remembers
  its size, position and layout between runs.
- **Secondary windows (About, and any future one) can no longer be maximised or stretched
  without bound.** They now have a maximum size and no maximise button, matching the main
  window. The profile dropdown was also cleaned up: it is now a plain, crisp list (presets,
  then your own profiles, divided by a line) with no washed-out "-- presets --" headings and
  no awkward tick mark - the current profile is shown on the button itself.

### Fixed

- **"Chart history" and "Log lines kept" now say what went wrong, not just turn red.** Typing a
  value they do not accept outlined the box in red and left it at that, so the only way to find
  the allowed range was to guess - while "Row limit", one card above in the same window, has
  always spelled it out. Both now show the same sentence under their card, naming the field and
  the range it accepts, and it disappears as soon as the value is good again. As before, a value
  that is not accepted is never saved.
- **The app icon now shows the red dot while a capture is running.** The dot was only ever
  reaching windows opened after you pressed START - which is why it turned up on the "close the
  app?" box and nowhere else. The icon in the title bar and on the taskbar stayed the resting
  bean for the whole session, so a minimised window gave no sign the tool was still touching
  your traffic. It now switches on START and back on STOP, and going back drops you on the
  original crisp icon rather than a blurrier copy of it.
- **Making the chart history longer now widens the chart immediately.** Setting "Chart history"
  to a bigger number left the graph on its old span: the label under the left edge still read
  "-28 s" and crawled towards the new value one tick at a time, taking minutes to get there,
  while the caption above the graph already said "last ~250 s". The graph now covers the full
  span at once, with the time you have not recorded yet drawn as a flat zero line - exactly how
  it looks right after the app starts. Shortening the history was never affected.
- **The window menu is now dark, like the rest of the app.** Clicking the bean icon in the title
  bar (or pressing Alt+Space) opened a bright white "Minimise / Maximise / Close" menu in every
  window, and the right-click menu on the Connections table had a light rim around it. Both now
  match the dark interface. The file pickers ("Save file...", "Load file...") are dark too.
- **The "About" window no longer cuts off its text.** The licence sentence and the "sends no
  data anywhere" line ran off the right edge and were simply chopped - in Polish, where the
  sentences are longer than the English they were translated from. They now wrap to the width
  of the window, at any size and any display scaling.
- **A button no longer stays lit after you close the window it opened.** Clicking "About" or the
  settings gear left the button looking as if the mouse were still hovering over it, for the rest
  of the session.
- **Keyboard focus and mouse hover no longer look the same.** Every button lit up in exactly the
  same way whether the mouse was over it or the keyboard had landed on it, so you could not tell
  the two apart - and a button that kept focus looked as if the cursor were parked on it. Hover
  still fills the button; keyboard focus now draws a thin outline inside it instead.
- **Tooltips no longer pop up far away from the text they explain.** The summary line under the
  title ("Active: ...") stretched across the whole window even when it was one short sentence, so
  hovering the empty space beside it - halfway across the header - still brought up its tooltip.
  The same went for the notes above the Statistics counters and the Connections table. Those
  tooltips now appear only over the text itself.

- **"Restore the last profile on startup" now works for your own profiles.** Saving a profile
  makes it the one you are using, but the tool remembered only profiles picked from the list -
  so after "Save...", closing and reopening the app brought back whichever ready-made profile you
  had picked before saving. Your choice is also written to disk the moment you make it, so it
  survives even if the app is killed rather than closed. Deleting a profile no longer leaves the
  setting pointing at it, and a profile that disappears while the app is closed is simply
  ignored on the next start, as before.

- **Secondary windows now open with the dark title bar right away.** The About, Settings and
  Event-log windows briefly showed a white Windows title bar until you clicked them; they now
  paint dark from the moment they open.

- **The Control page no longer jumps when you start or stop a session.** Starting a capture
  shows a "locked while running" note under the traffic filter, and stopping hides it again.
  That note used to be added to and removed from the layout, so the whole form shifted up and
  down by a line on every START/STOP (and briefly smeared as it repainted). Its space is now
  always reserved, so nothing moves.

- **The profile picker now matches the traffic-filter dropdown.** Its drop-down arrow was drawn
  as a raised, light-grey button that stood out oddly next to the flat filter box, and its open
  list was a paler shade. The picker is now a flat dark field with a plain arrow, and its list
  uses the same dark colour as the other dropdowns.

- **Faster startup.** Launching the interface no longer loads the graphical toolkit twice.
  When the app asks for Administrator rights it briefly starts a second, elevated copy of
  itself; the first copy used to build up the whole interface before handing over, only for the
  elevated copy to load it all again. It now hands over immediately, so the window appears sooner.

- **START and STOP no longer freeze the window.** Starting a session loads the WinDivert
  driver, and stopping it waits for the capture threads to finish; both used to run on the
  interface thread, so the window locked up for up to a second on every click. They now run in
  the background - the window stays responsive and the button flips between START and STOP as
  soon as the work completes.

- **The Connections table and its CSV export now agree on the "avg" column.** The average
  bytes-per-packet was rounded on screen but floored in the exported file, so a flow could show
  768 in the table and 767 in the CSV. Both now round to the same number.

- **Tooltips no longer cover an open dropdown.** A field's tooltip could pop up on top of the
  list you had just opened (for example the presets/profile picker), hiding the very options
  you were about to choose. Tooltips now stay hidden while any dropdown is open.
- **The scenario picker opens in the bundled scenarios folder.** "Load scenario..." used to open
  wherever the system last left it, so the example scenarios that ship with the tool (under
  `_internal/scenarios`) were effectively impossible to find. It now opens straight to them.
- **The traffic-filter dropdown no longer keeps a highlight after you pick a value.** The
  combobox held keyboard focus after a selection, leaving it outlined as if still active.
- **Short dropdowns no longer show a stray scrollbar.** Lists that already fit (traffic filter,
  profiles, language) used to draw a light scrollbar strip down the side for nothing.
- **The profile list now looks exactly like the traffic-filter list.** It was built differently
  under the hood, so it opened as a pale, system-drawn list with a light border, a width of its
  own and no highlight on the profile you are using. It is now the same kind of dropdown as
  every other one in the app: same dark colours, same width as the box above it, and your
  current profile highlighted when it opens.
- **The profile list no longer has "Presets" and "My profiles" rows.** They were headings you
  could click and get nothing from. The list is now just the profiles themselves - the ready-made
  ones first, your own saved ones after them.
- **The Connections highlight follows the current target, not a flow's last packet.** A connection
  that was in scope before you narrowed the target (e.g. to `chrome`) kept its amber highlight and
  "yes" in the scope column while sitting idle, so unrelated apps like `firefox` looked like they
  were being hit. The highlight and that column are now recomputed against the target as it stands.
- **Connection rows are highlighted only when a target is actually narrowing the traffic.**
  With no target set, every connection is in scope, so the whole table used to be
  highlighted for nothing. The highlight now appears only when some connections are targeted
  and some are not, and uses a cleaner amber instead of the muddy brown tint.
- **Empty rows in the Connections table can no longer be selected.** Clicking below the last
  row used to leave a blank row looking selected.
- **The throughput chart reads cleanly at any window size.** An idle chart used to stack
  duplicate "1 1 0 0" numbers up the Y axis; the axis labels are now distinct, the chart
  drops to two labels when the window is short, and the caption tracks the chosen history
  length (e.g. "last ~120 s") so it always matches the axis.
- **No `crashes/` folder appears just from launching the tool.** The `crashes/native-crash.txt`
  file used to be created on every launch, which looked as if something had crashed. Native
  crash capture is now armed only when a real capture starts (the only moment a hard crash can
  happen), and the empty file is removed again on a clean exit - so opening the app, or a
  `--simulate` run, leaves no `crashes/` folder at all.

- **A rate increase is no longer swallowed.** The old token bucket could run tens of
  seconds ahead at a low rate and keep gating every later high-rate step, so a
  variable-throughput schedule (or "Apply changes" raising the cap) never recovered
  to the higher rate. The bounded buffer caps how far the bucket can run ahead.
- **Bounded queueing delay.** A speed limit below the offered load no longer injects
  unbounded latency (100 s+ was possible); it is capped by the buffer.
- **A tiny positive speed limit no longer becomes "unlimited"** - a sub-byte/s value
  now floors at 1 B/s instead of rounding to 0.
- **RST injection and SYN dropping are now exercised off Windows.** Synthetic traffic
  (`--simulate`) carries a real protocol mix (TCP/UDP/ICMP), and the RST packet is
  built through the traffic source, so `rst_sent` moves in tests and simulation
  instead of only on Windows with WinDivert.

### Docs

- Documented that corruption only affects payload-bearing packets, that jitter
  reorders packets and clips negative swings at zero (so jitter above latency raises
  the mean delay), and the new buffer behaviour, in both READMEs.

## [0.2.0] - 2026-07 - first public release

First public release of Bean Network Tester: a Windows tool for simulating poor
network conditions (latency, jitter, packet loss, corruption, duplication,
bandwidth limits, link flapping, TCP resets, MTU black holes and more), built on
WinDivert, with a windowed interface and a full command-line mode for CI/CD.

Highlights:

- **GUI and CLI in one executable.** Double-click for the interface; run it with
  flags for scripted, reproducible test runs. Every CLI outcome has a documented
  exit code, and machine-readable NDJSON output is available for pipelines.
- **Target what you test.** Filter by traffic direction and protocol, by
  destination IP or port, or by process (including a process and its children),
  using a compact expression language (lists, ranges, wildcards, regex, CIDR,
  IPv4 and IPv6).
- **Presets, profiles and timeline scenarios.** Start from a named preset, save
  your own link profiles, or drive changing conditions over time from a JSON
  scenario. Six example scenarios ship in `scenarios/`.
- **Reproducible.** A seed makes randomised impairment repeatable, and a
  reproduction report captures exactly what happened so a bug can be re-run.
- **Built to stay out of your way when it fails.** Fail-open design: nothing is
  allowed to leave your connection broken with the UI claiming it is running.
- **No telemetry.** The tool sends no data anywhere. It captures traffic on your
  own machine, and that data never leaves it.
- Bilingual interface (English and Polish), dark theme, DPI-aware down to
  1366x768.
