For certifcate:
Project Link: https://github.com/donislawdev/BeanNetworkTester
Name: Dominik Babiarz
e-mail: dominik.babiarz[at]donislawdev.com

# Security Policy

## Supported versions

Bean Network Tester has a single active line of development. Security fixes are made
against the **latest release** and the `master` branch. Please confirm you can
reproduce an issue on the latest version before reporting it.

**Older releases receive nothing.** When a new version is published, the one before it
stops being supported that day: no security updates, no backports, no patched builds. The
supported version is whichever release is currently the latest, for as long as it is the
latest. There is no long-term support line and none is planned, so the upgrade path for a
security fix is always to move to the newest release.

## Reporting a vulnerability

**Please do not open a public issue for security problems.**

Use GitHub's private vulnerability reporting: open the **Security** tab of this
repository and choose **Report a vulnerability**. This keeps the report private until
a fix is available. If you cannot use that channel, reach the author through
https://donislawdev.com/.

Please include:

- the version (`BeanNetworkTester.exe --version`, on Linux `./BeanNetworkTester --version`)
  and your Windows version or Linux distribution,
- whether you ran the GUI or the CLI, and whether it was elevated (administrator),
- a clear description and the smallest steps to reproduce,
- the impact you believe it has.

You can expect an initial response within 14 days or fewer. Once a fix is ready it ships in
the next release, and the advisory is published crediting the reporter (unless you
prefer to remain anonymous).

## Secrets and credentials

The project uses as few of these as it can, and the release path deliberately keeps the
most sensitive one away from any machine we do not control.

**What exists.** One repository secret, read by one workflow: an OAuth token for the
code-review assistant. Everything else in CI runs on the per-job token GitHub issues for
the run, and nothing else is stored in the repository.

**How access is scoped.** Every workflow declares a read-only permission set at the top
(`contents: read`, or `read-all` in the one that only reads), so a job added to any of
them later is read-only unless somebody says otherwise. A write scope is raised on the
individual job that needs it and nowhere else: publishing a release, attesting a build,
deploying the project site, uploading the scorecard and OSV-Scanner results, and opening an
issue when the dependency audit or the weekly run finds something. No workflow grants a write scope at
the top of the file, where a later job would inherit it without anyone deciding.

**The code-signing certificate never reaches CI.** It lives on a hardware token held by
the maintainer, and the release is split into separate phases precisely so that the build
happens on a runner while the signature happens on the maintainer's own machine. No
workflow in this repository can sign anything, and none is given the chance to.

**How the signing identity is checked.** The certificate's SHA-256 is pinned in the
source, as `CODESIGN_SHA256` in `beantester/legal.py`. The signing script reads the
certificate back out of the file it has just signed and refuses to go any further unless
it hashes to that pin, so a second code-signing certificate on the same machine cannot
sign a release by accident. The published release is checked against the same pin again
after it goes out.

**How it is rotated.** The current certificate expires on **2027-08-19**. The signing
script prints the remaining life on every run, warns inside the expiry window, and
refuses to sign at all once the date has passed, so the certificate cannot quietly lapse
in the middle of a release. Renewal issues a new certificate with a new fingerprint, and
the pin above is updated in the same change that first uses it.

**Rotating the repository secret** is manual, and happens when its issuer rotates the
token or when the workflow that reads it is removed.

## Scope: the nature of this tool

Bean Network Tester deliberately degrades network traffic and **loads a signed
kernel-mode driver (WinDivert)** to do so. Running it interrupts connectivity on the
machine by design - that is the tool working, not a vulnerability. Issues in the driver
itself belong upstream: https://github.com/basil00/WinDivert.

The program has **no telemetry** and sends nothing on its own. These tools on the Tools page send,
and only while the user runs them:

- **Ping** sends echo requests to the address the user types.
- **NAT and STUN**, when the user presses Check, sends a few STUN and TURN requests to the two
  servers in its boxes and small test packets to the public address the STUN server reports for
  this network.
- **Port scan** sends a TCP connection or a UDP datagram to each port the user chooses on the
  address the user types.
- **Devices** sends an empty UDP datagram to every address of the network the user chooses (one
  this computer is attached to, at most 1022 addresses), then pings the devices it finds and asks
  the system's resolver for their names.
- **Where is the problem?** asks the router, the first device of the provider's network, 1.1.1.1
  and 8.8.8.8, this computer's DNS server and the server the user types, every two seconds (twice
  a second for the first ten rounds).
- **Lag under load** pings 1.1.1.1, or 8.8.8.8 when that one does not answer.
- **Compare servers** asks the servers the user types.

Where a ping is not answered, the last three open a TCP connection to port 443 or 80, or to the
port the user typed, and close it at once with nothing sent on it. On a network without IPv4 the
IPv6 addresses of the same two public services (Cloudflare and Google) are asked instead.

One more way out is an AI assistant app, if the user adds one and turns on **Allow AI assistants to
read and plan** in Settings > AI assistants: what the program tells it goes to the AI service that
app uses. With the second switch on too, the same checks it asks for go where it asks.

**AI assistants (MCP).** With `--mcp`, an assistant app on the same computer starts the program
and talks to it over standard input and output. Nothing listens on the network, and every request
is refused until the user turns on the first switch in Settings > AI assistants, which lets the
assistant read and plan. Tests and network checks also need the second switch. While the window
is open and both switches are on, the window offers the assistant a local channel for its tests -
a named pipe on Windows, a Unix socket on Linux - open to the user's own account, and to
administrators (root on Linux), who can reach any account anyway. While it is offered, any
program running under that account can ask for a test the same way. That is by design: such a
program could start the tool itself. The NAT and STUN check and Where is the problem? do not pass
on this network's public addresses, and Devices does not pass on hardware (MAC) addresses or the
names the user gave to devices, nor public addresses when the network scanned has such.

**Devices the program remembers.** Devices keeps what it found (addresses, MAC addresses, names,
when each was seen) in `bean_network_tester_devices.json` in the user's own folder, a file of its
own so that it does not travel with a settings file pasted into a bug report. **Forget devices...**
deletes everything in it, and the copies a damaged file was set aside as.

NAT and STUN is also the program's only use of TLS: its TURN rows over TLS connect to the TURN
server in its box, with Python's default context (the server's certificate checked against the
roots the system trusts and against the server's name, TLS 1.2 at least), and a test keeps every
other way of making a context out of the code. The Windows zip carries the OpenSSL that comes with
its Python, so an OpenSSL fix reaches it with the next release built on a fixed Python. The Linux
package uses the system's OpenSSL, which the distribution updates.

Reports that are in scope include, for example: a way to make the tool affect traffic
it was not told to target, a crash that corrupts a user's files (profiles, config,
CSV), or unsafe handling of the files it reads and writes. For AI assistants: reaching the
assistant channel from another account or over the network, starting a test or a network check
while the switches are off, or the public address reaching the assistant.

## Where you install it matters

The program asks for administrator rights and then loads `WinDivert.dll` from its own
folder. So anything that can write to that folder **without** administrator rights can
leave a DLL there for the elevated copy to load. That is a property of every user-scope
install, not of this program in particular - but this program is the one that elevates,
so it is worth saying plainly.

Measured on 2026-08-26:

| How you installed it | Folder | Writable without admin rights |
|---|---|---|
| `winget install` (default) | `%LOCALAPPDATA%\Microsoft\WinGet\Packages\` | **yes** |
| `winget install --scope machine` | `%PROGRAMFILES%\WinGet\Packages\` | no |
| Chocolatey | `C:\ProgramData\chocolatey\lib\` | no |
| Zip unpacked in your profile | wherever you put it | **yes** |

If that matters on your machine, install with `winget install --scope machine`, use
Chocolatey, or unpack the zip somewhere only administrators can write.
`BeanNetworkTester.exe --doctor` tells you which of the two your copy is in - run it
**without** administrator rights, or it can only report that it could not tell.
