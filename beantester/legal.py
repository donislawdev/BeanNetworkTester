"""Licensing surface: the texts we must ship, and the versions we actually shipped.

Three consumers, one module: the "About" window, the ``--license`` CLI flag and the
convention tests. It exists because an LGPL obligation is not met by a file sitting
in a repository - it is met by a file the *user of the binary* can find and read,
and by naming the exact library version they were given, so they can fetch that
source and replace it.

Nothing here reaches the network. Reading a bundled text file is the whole job.
"""
import sys

from .appinfo import LICENSE_FILE, NOTICES_FILE
from .paths import resource_path

LICENSES_DIR = "licenses"

# The driver version we ship, from `WinDivert64.sys`'s own version resource. The
# LGPL obligation is to name the exact version the user was given, and until
# 2026-08-11 this said "bundled" - true, and useless to somebody trying to fetch
# that source and rebuild it.
WINDIVERT_VERSION = "2.2"

# The exact bytes of the two files that version resolves to, as shipped by the
# pinned `pydivert` wheel (sha256, recorded 2026-08-19 from pydivert 3.1.3, and
# compared against the 4.0.0 wheel on 2026-10-20 and the 4.0.1 wheel on 2026-10-26:
# both files byte for byte the same each time).
#
# The version above answers "which WinDivert is this" for the licence notices.
# These answer a different question, and it is the one an attacker cares about:
# are these the same bytes the pinned wheel contained. `requirements.txt` pins
# the wheel by hash, so this is defence in depth rather than the first line -
# it catches a driver swapped in `site-packages` AFTER the install, on the
# machine that builds the release. A kernel driver is exactly the file worth
# spending a second guard on.
#
# When the pydivert pin moves: rebuild these from the new wheel, and read the
# version resource again - a driver whose bytes changed without its version
# changing is the case this exists to make loud.
WINDIVERT_SHA256 = {
    "WinDivert64.dll": "c1e060ee19444a259b2162f8af0f3fe8c4428a1c6f694dce20de194ac8d7d9a2",
    "WinDivert64.sys": "8da085332782708d8767bcace5327a6ec7283c17cfb85e40b03cd2323a90ddc2",
}

# The certificate the shipped executable is signed with, as the sha256 of its DER
# bytes (recorded 2026-08-19). Public information by construction: a certificate is
# the half of the pair that travels inside every signed file. The private key lives
# on a hardware card, cannot be exported, and is why the signing step is a person at
# a keyboard rather than a runner.
#
# 🔴 Why a pin and not a subject name: "signed" is a claim, "signed by THIS
# certificate" is a measurement. `tools/sign_release.py` refuses to publish when the
# certificate that actually signed the file hashes to something else, so a second
# code-signing certificate on the same machine - a renewal, a test one, one from
# another project - cannot quietly sign a release under this project's name.
#
# The signing tool selects a certificate by its SHA-1 thumbprint, which is what
# `signtool /sha1` takes; the script resolves this digest to that thumbprint in the
# Windows store rather than carrying two constants that can disagree.
#
# It expires 2027-08-19. A renewal issues a NEW certificate, so this digest moves
# with it - and the guard failing on that day is the point, not an inconvenience.
CODESIGN_SHA256 = "47b79ad3cfa53ef846cad03a59148f8c981d0b1196891e48b8c8d7982b10c148"

# The components the Windows zip ships, in the order a reader cares about.
# ``module`` is the import name used to report the real version at run time (None =
# not a Python package, so the version is fixed or reported by other means). The
# Linux .tar.gz ships a different set (``LINUX_COMPONENTS`` below), and
# ``COMPONENTS`` is the one for the system this runs on.
WINDOWS_COMPONENTS = (
    # (name, module, licence used, where the source lives, SPDX expression)
    # The prose licence is for a person reading `--license`; the SPDX expression is
    # for `tools/sbom.py`. Both, because neither serves the other's reader: a scanner
    # cannot parse "dual LGPL-3.0 / GPL-2.0" and a person should not have to read
    # "LGPL-3.0-only OR GPL-2.0-only".
    # WinDivert has no importable module, and its DLL carries no version resource -
    # only the DRIVER does. `WinDivert64.sys` reports FileVersion "2.2" (company
    # "Basil"), read from the shipped file on 2026-08-11. Pinned here rather than
    # read at run time because it is a property of the BUILD, and a test keeps it
    # honest: `test_license_surface.py` compares this string against the version
    # the installed pydivert's driver actually reports, so it cannot rot silently.
    ("WinDivert", None, "LGPL-3.0 (dual LGPL-3.0 / GPL-2.0)",
     "https://github.com/basil00/WinDivert",
     "LGPL-3.0-only OR GPL-2.0-only"),
    ("PyDivert", "pydivert", "LGPL-3.0-or-later (dual with GPL-2.0-or-later)",
     "https://github.com/ffalcinelli/pydivert",
     "LGPL-3.0-or-later OR GPL-2.0-or-later"),
    ("psutil", "psutil", "BSD-3-Clause",
     "https://github.com/giampaolo/psutil",
     "BSD-3-Clause"),
    ("Python", None, "PSF License",
     "https://www.python.org/downloads/source/",
     "PSF-2.0"),
    ("Tcl/Tk", None, "Tcl/Tk licence (BSD-style)",
     "https://www.tcl-lang.org/software/tcltk/",
     "TCL"),
    ("PyInstaller (bootloader)", None, "GPL-2.0+ with the bootloader exception",
     "https://github.com/pyinstaller/pyinstaller",
     "GPL-2.0-or-later WITH Bootloader-exception"),
    # 🔴 The three below were found by SCANNING THE BUILT BUNDLE (Syft, 2026-08-11),
    # not by reading a manifest - they arrive with the CPython Windows runtime and
    # no requirements file mentions them. They shipped in every release so far while
    # this list claimed to be complete. Permissive or redistributable every one, so
    # nothing was breached; the defect was the claim, not the licences.
    ("zlib", None, "zlib licence",
     "https://www.zlib.net/",
     "Zlib"),
    ("libffi", None, "MIT-style (text inside Python-LICENSE.txt)",
     "https://github.com/libffi/libffi",
     "MIT"),
    # OpenSSL (2026-11-10): the NAT and STUN tool's TURN over TLS. It arrives with the
    # CPython Windows runtime - libssl-3.dll and libcrypto-3.dll beside _ssl.pyd - and
    # its licence, the Apache License 2.0, is inside Python-LICENSE.txt as libffi's
    # is. The version is the one the bundled `ssl` module loads. The Linux package
    # uses the system's OpenSSL (tools/linux_bundle.py), so it is not listed there.
    ("OpenSSL", None, "Apache-2.0 (text inside Python-LICENSE.txt)",
     "https://github.com/openssl/openssl",
     "Apache-2.0"),
    # 🔴 Found the same way, six days later (bundle scan, 2026-08-17), and it
    # arrived without a commit of ours: Python 3.14 ships Tcl/Tk 9.0, and Tcl 9
    # links libtommath for its bignum support. `libtommath.dll` sits in the
    # CPython DLLs directory, so it lands in the bundle with everything else Tk
    # needs. Nothing in any requirements file names it - which is the whole reason
    # the scan guards this list instead of the other way round.
    # Licence read at the source (libtom/libtommath LICENSE): "This is free and
    # unencumbered software released into the public domain", pointing at
    # unlicense.org - so SPDX `Unlicense`, and compatible with GPLv3.
    ("libtommath", None, "public domain (the Unlicense)",
     "https://github.com/libtom/libtommath",
     "Unlicense"),
    # 42 files, over half the bundle by count: ucrtbase, VCRUNTIME140(_1) and 39
    # `api-ms-win-*` ApiSet stubs. The stubs were nearly missed - they are easy to
    # read as Windows itself rather than as something we redistribute.
    ("Microsoft C Runtime", None,
     "Microsoft redistributable (ucrtbase, VCRUNTIME140, api-ms-win-* stubs)",
     "https://learn.microsoft.com/cpp/windows/redistributing-visual-cpp-files",
     "LicenseRef-Microsoft-Redistributable"),
)

_SHARED = ("PyDivert", "psutil", "Python", "Tcl/Tk", "PyInstaller (bootloader)", "zlib",
           "libffi")

# The Linux .tar.gz (2026-10-28), read off a bundle built on Ubuntu 24.04 - the
# libraries it carries beside the program come from that system's packages (the
# X.Org ones' copyright files are licenses/X.Org-libraries.txt), and
# tools/linux_bundle.py says which ones the system provides instead.
# libebpfdivert.so, pydivert's Linux library, is a separate file that carries
# libbpf, elfutils' libelf, Zstandard and zlib inside it, built from their own
# sources rather than taken from a distribution (EBPFDIVERT_PARTS).
LINUX_COMPONENTS = (
    ("eBPFDivert", None, "LGPL-3.0-or-later (dual with GPL-2.0-or-later)",
     "https://github.com/ffalcinelli/ebpfdivert",
     "LGPL-3.0-or-later OR GPL-2.0-or-later"),
    *(entry for entry in WINDOWS_COMPONENTS if entry[0] in _SHARED),
    # The desktop's portal for the shortcuts that work from any program (#311).
    ("Jeepney", "jeepney", "MIT",
     "https://gitlab.com/takluyver/jeepney",
     "MIT"),
    ("X.Org libraries", None, "MIT and X11-style permission notices",
     "https://gitlab.freedesktop.org/xorg/lib",
     "LicenseRef-X.Org-libraries"),
    ("libbpf", None, "LGPL-2.1 (dual with BSD-2-Clause)",
     "https://github.com/libbpf/libbpf",
     "LGPL-2.1-only OR BSD-2-Clause"),
    ("elfutils (libelf)", None, "LGPL-3.0-or-later (dual with GPL-2.0-or-later)",
     "https://sourceware.org/elfutils/",
     "LGPL-3.0-or-later OR GPL-2.0-or-later"),
    ("Zstandard", None, "BSD-3-Clause (dual with GPL-2.0)",
     "https://github.com/facebook/zstd",
     "BSD-3-Clause OR GPL-2.0-only"),
)

# The versions inside libebpfdivert.so, read for the eBPFDivert named here
# (2026-10-28): its release script, scripts/build_release.sh at that tag, builds
# Zstandard and elfutils from their release tarballs and libbpf from its
# third_party/libbpf submodule (the commit of libbpf's v1.7.0 tag), and links the
# zlib of the manylinux_2_28 image; the library's own strings say zstd 1.5.7 and
# zlib 1.2.11. A pydivert that brings another eBPFDivert reddens
# tests/test_license_surface.py on Linux until these are read again.
EBPFDIVERT_READ = "0.0.5"
EBPFDIVERT_PARTS = {"libbpf": "1.7.0", "elfutils (libelf)": "0.192", "Zstandard": "1.5.7"}


def components(platform=None):
    """The components the build for ``platform`` (default: this one) ships."""
    platform = sys.platform if platform is None else platform
    return LINUX_COMPONENTS if platform.startswith("linux") else WINDOWS_COMPONENTS


COMPONENTS = components()


def _module_version(name):
    """Version of an installed package, or ``-`` when it is not present here."""
    module = sys.modules.get(name)
    if module is None:
        try:
            import importlib
            module = importlib.import_module(name)
        except Exception:      # noqa: BLE001 - absence is an answer, not a failure
            return "-"
    return str(getattr(module, "__version__", "present"))


def _tk_version():
    try:
        import tkinter
        return str(tkinter.TkVersion)
    except Exception:          # noqa: BLE001 - a console build has no Tk
        return "-"


def _zlib_version():
    """The zlib the build links against.

    `ZLIB_VERSION` can carry a suffix - CPython 3.14 reports "1.3.1.zlib-ng",
    because the `zlib` MODULE is built against zlib-ng while `zlib1.dll` beside
    the exe is genuine zlib (its own strings say "deflate 1.3.1 Copyright
    1995-2024 Jean-loup Gailly and Mark Adler"). Both carry the zlib licence, so
    one entry covers them; the suffix is kept rather than trimmed, because it is
    the honest answer to "what is in this build".
    """
    try:
        import zlib
        return str(zlib.ZLIB_VERSION)
    except Exception:              # noqa: BLE001 - absence is an answer
        return "-"


def _pyinstaller_version():
    """The PyInstaller that froze this bundle, when anything here can still say.

    Read from the installed distribution's METADATA rather than by importing the
    package: the answer is the same, and importing PyInstaller to ask its version
    would drag a large build-time tool into `--license` on any machine that has
    it. `importlib.metadata` does not import the package at all.

    Two environments, two honest answers. Where the release is BUILT, PyInstaller
    is installed, and `tools/sbom.py` runs in the same job minutes after the build
    - so the version it reports is the one that actually froze the archive.

    Inside the shipped executable the distribution is absent (a build tool is not
    bundled with what it builds) and the answer falls back to "bundled", which is
    what this row said before and is still true: the BOOTLOADER is in there, we
    just cannot name its version from inside. Not "-", which is this module's word
    for "not present here" and would read as though the component were absent.
    `tools/sbom.py` maps "bundled" to NOASSERTION, so the SBOM is unchanged too.
    """
    try:
        import importlib.metadata
        return str(importlib.metadata.version("pyinstaller"))
    except Exception:              # noqa: BLE001 - absence is an answer, not a failure
        return "bundled"


def _ebpfdivert_version():
    """The eBPFDivert pydivert loaded, as the library itself says, or ``-``."""
    try:
        from pydivert import bpf
        return bpf.libebpfdivert.ebpfdivert_version().decode()
    except (ImportError, AttributeError, OSError, ValueError):   # no pydivert, no library
        return "-"


def _openssl_version():
    """The OpenSSL the ``ssl`` module loads here, or ``-`` without one. Imported only
    when asked (``--license``, the About window, the SBOM): nothing else loads it.

    Read from the version TEXT ("OpenSSL 3.5.9 29 Sep 2026"): OpenSSL 3 numbers its
    patch release in the fourth field of ``OPENSSL_VERSION_INFO`` - (3, 5, 0, 9, 15)
    for 3.5.9 - so the first three fields said 3.5.0 (measured 2026-11-10)."""
    try:
        import ssl
    except ImportError:            # a system without the library the module loads
        return "-"
    words = ssl.OPENSSL_VERSION.split()
    return words[1] if len(words) > 1 and words[1][:1].isdigit() else "-"


def component_rows(platform=None):
    """``(name, version, licence, source_url)`` for every third-party component."""
    rows = []
    for name, module, licence, url, _spdx in components(platform):
        if module:
            version = _module_version(module)
        elif name == "Python":
            version = "%d.%d.%d" % sys.version_info[:3]
        elif name == "Tcl/Tk":
            version = _tk_version()
        elif name == "zlib":
            version = _zlib_version()
        elif name == "WinDivert":
            version = WINDIVERT_VERSION
        elif name == "eBPFDivert":
            version = _ebpfdivert_version()
        elif name == "OpenSSL":
            version = _openssl_version()
        elif name.startswith("PyInstaller"):
            version = _pyinstaller_version()
        elif name in EBPFDIVERT_PARTS:
            version = EBPFDIVERT_PARTS[name]
        else:
            version = "bundled"          # libffi, the MS runtime, the X.Org libraries:
                                         # no version to read
        rows.append((name, version, licence, url))
    return rows


def _read(name):
    try:
        with open(resource_path(name), encoding="utf-8") as f:
            return f.read()
    except OSError:
        return ""


def license_text():
    """The Bean Network Tester licence, or an empty string if it is missing."""
    return _read(LICENSE_FILE)


def notices_text():
    """The third-party notices, or an empty string if they are missing."""
    return _read(NOTICES_FILE)


def licenses_dir():
    """Directory holding the full third-party licence texts."""
    return resource_path(LICENSES_DIR)


def cli_report():
    """Plain-text licensing report for ``--license`` (stdout is the data channel)."""
    lines = [license_text().rstrip(), "",
             "=" * 78, "THIRD-PARTY COMPONENTS IN THIS BUILD", "=" * 78, ""]
    width = max(len(name) for name, *_ in COMPONENTS)
    for name, version, licence, url in component_rows():
        lines.append("%-*s  %-10s  %s" % (width, name, version, licence))
        lines.append("%-*s  %-10s  source: %s" % (width, "", "", url))
    lines += ["",
              "Full licence texts: %s" % licenses_dir(),
              "Full notices:       %s" % resource_path(NOTICES_FILE),
              "",
              "Telemetry: none. This program sends nothing on its own. These tools of the "
              "Tools tab send, each only after you press its button and at most until Stop:",
              "  Ping: pings to the address you type.",
              "  NAT and STUN: a few requests to the two servers you type and small test "
              "packets to this network's own public address.",
              "  Port scan: a connection or a datagram to the ports you choose on the "
              "address you type.",
              "  Devices: a question to every address of the network you choose, then pings "
              "to the devices it finds and a lookup of their names.",
              "  Where is the problem?: questions to your router, your provider's network, "
              "your DNS server, 1.1.1.1 (Cloudflare), 8.8.8.8 (Google) and the server you "
              "type.",
              "  Lag under load: pings to 1.1.1.1 or 8.8.8.8.",
              "  Compare servers: questions to the servers you type.",
              "Where a ping is not answered, the last three open a TCP connection to port 443 or "
              "80 (or to the port you typed) and close it at once. On a network without IPv4 the "
              "IPv6 addresses of Cloudflare and Google are asked.",
              "If you add an AI assistant app and turn on \"Allow AI "
              "assistants to read and plan\" in Settings > AI assistants, what this "
              "program tells it (test results, program names, addresses) goes to the AI "
              "service that app uses. With the second switch on too, the network checks "
              "it asks for go where it asks. NAT and STUN and Where is the problem? do "
              "not pass on this network's public addresses, and Devices does not pass on "
              "hardware (MAC) addresses or the names you gave."]
    return "\n".join(lines)
