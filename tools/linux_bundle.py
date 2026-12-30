"""What the Linux package carries, what it takes from the system instead - and the check that
a built one keeps to it.

``BeanNetworkTester.spec`` drops ``FROM_SYSTEM`` and ``NOT_NEEDED`` from what PyInstaller
collects on Linux, and CI runs ``check`` on the folder it built, so the list is in one place
and a package that drifts from it fails the build instead of a person's desktop. The window's
toolkit has a list of its own in ``tools/window_bundle.py``.

``GLIBC`` is the oldest C library the package promises to start with. It is the promise of
README.md and of the wheel on PyPI, and ``check`` reads out of every library what it asks for.
MEASURED 2026-12-29 on a package built in Debian 12 (.github/docker/Dockerfile.linux-package):
Python and Qt ask for 2.35 and 2.34. Only Debian's own libstdc++ asked for 2.36.

Taken from the system, and why:

* **fontconfig and freetype**, with what they read with. A bundled fontconfig reads the
  SYSTEM's configuration files, and an older one rejects a newer system's (measured
  2026-10-28: on Arch the window printed 15 "Fontconfig warning" lines and dropped those
  rules).
* **The C++ library** (libstdc++, libgcc_s). The system's graphics drivers are written in
  C++ too, and one process has one copy: an older one that came with the package would be
  the one they get. Every system with a glibc this new has a newer one than Qt asks for.
* **GLib and D-Bus**, with what they need. Every desktop runs on them, and a copy of our own
  would bring ten more libraries for nothing.
* **libXau and libXdmcp**: the system's libxcb - which PyInstaller never bundles - needs
  both, so every system that can show a window has them. libbsd and libmd come only with
  Debian's and Ubuntu's libXdmcp.
* **OpenSSL**, for the NAT and STUN tool's TURN over TLS (measured 2026-11-10): a bundled one
  looks for certificates where Fedora and Arch have none. The system's copy brings the
  system's certificates and its security fixes. A system without it loses only the TLS
  rows ("not checked"). The ``_ssl`` module itself is carried.

Carried although a desktop may have them (``CARRIED``): the small libraries of X11 that only
Qt programs ask for, and libxkbcommon, whose two halves only work in the same version.

``NOT_NEEDED_MODULES`` are standard modules the program never uses, which the standard
library only imports when it can (``shutil``, ``zipfile``, ``uuid``).

``MUST_CARRY`` are the parts a package without them would ship broken: pydivert's
``libebpfdivert.so`` for any capture, ``_ssl`` for the TLS rows, and the libraries the window
asks for that a desktop may not have. The runner that builds the package can have them, so
starting it there does not show that they are missing.

    python tools/linux_bundle.py check dist/BeanNetworkTester
"""
import os
import re
import sys

GLIBC = (2, 35)
ELF = b"\x7fELF"                          # how a program and a library of Linux begin

FROM_SYSTEM = ("libfontconfig.so", "libfreetype.so", "libexpat.so", "libpng16.so",
               "libbrotlicommon.so", "libbrotlidec.so", "libbz2.so",
               "libstdc++.so", "libgcc_s.so",
               "libglib-2.0.so", "libgthread-2.0.so", "libgobject-2.0.so", "libgmodule-2.0.so",
               "libgio-2.0.so", "libpcre2-8.so", "libmount.so", "libblkid.so", "libselinux.so",
               "libdbus-1.so", "libsystemd.so", "libcap.so", "libgcrypt.so", "libgpg-error.so",
               "liblz4.so",
               "libXau.so", "libXdmcp.so", "libbsd.so", "libmd.so",
               "libssl.so", "libcrypto.so")

NOT_NEEDED_MODULES = ("_bz2", "_lzma", "_zstd", "_uuid")
# libgbm and libdrm draw on a screen without a desktop, libxcb-glx is for OpenGL.
NOT_NEEDED_LIBRARIES = ("liblzma.so", "libuuid.so", "libgbm.so", "libdrm.so", "libxcb-glx.so")

# Every library of a system that lies beside the program, by the start of its name, and the
# component of beantester/legal.py it belongs to. One that is not here has no licence text.
CARRIED = {"libpython3": "Python", "libffi.so": "libffi", "libz.so": "zlib", "libzstd.so": "Zstandard",
           "libX11": "X.Org libraries", "libxcb-": "X.Org libraries", "libxkbcommon": "X.Org libraries"}

MUST_CARRY = ("libebpfdivert.so", "_ssl.", "libxcb-cursor.so", "libxkbcommon.so", "libxkbcommon-x11.so")


def taken_from_system(name):
    """True for a library file the package must not carry (by its file name)."""
    return os.path.basename(name).startswith(FROM_SYSTEM)


def not_needed(name):
    """True for a module or library the program never uses (by its file name)."""
    base = os.path.basename(name)
    return (base.startswith(NOT_NEEDED_LIBRARIES)
            or any(base.startswith(module + ".") for module in NOT_NEEDED_MODULES))


def libraries(folder):
    """The places of every shared library under ``folder``, relative to it."""
    found = []
    for base, _dirs, files in os.walk(folder):
        found.extend(os.path.relpath(os.path.join(base, name), folder) for name in files if ".so" in name)
    return sorted(found)


def links(folder):
    """The places of every link under ``folder``, to a file or to a folder, relative to it."""
    return sorted(os.path.relpath(os.path.join(base, name), folder)
                  for base, dirs, files in os.walk(folder) for name in (*dirs, *files)
                  if os.path.islink(os.path.join(base, name)))


def glibc_of(data):
    """The newest glibc the bytes of a program or library ask for, as (2, 35), or None."""
    asked = [tuple(int(part) for part in one.split(b".")) for one in re.findall(rb"\0GLIBC_(\d+(?:\.\d+)+)(?=\0)", data)]
    # compact relocations, which the loader knows since 2.36
    asked += [(2, 36)] if b"\0GLIBC_ABI_DT_RELR\0" in data else []
    return max(asked, default=None)


def _too_new(folder):
    for base, _dirs, files in os.walk(folder):
        for name in files:
            path = os.path.join(base, name)
            if os.path.islink(path):
                continue
            with open(path, "rb") as handle:
                asks = glibc_of(handle.read()) if handle.read(len(ELF)) == ELF else None
            if asks and asks > GLIBC:
                yield f"{name} asks for glibc {'.'.join(map(str, asks))}, and the package promises {'.'.join(map(str, GLIBC))}"


def _strangers(folder, places):
    """Libraries beside the program that no list of licences knows."""
    for place in places:
        inside = place.replace("\\", "/").split("/")
        if len(inside) == 2 and not os.path.islink(os.path.join(folder, place)) and not (
                taken_from_system(place) or not_needed(place) or inside[-1].startswith(tuple(CARRIED))):
            yield f"carries {inside[-1]}, which CARRIED does not name, so its licence is missing too"


def problems(folder):
    """What is wrong with the package in ``folder``: an empty list when nothing is."""
    if not os.path.isdir(folder):
        return [f"{folder}: no such folder"]
    places = libraries(folder)
    names = [os.path.basename(place) for place in places]
    wrong = [f"carries {name}, which must come from the system"
             for name in names if taken_from_system(name)]
    wrong += [f"carries {name}, which the program never uses"
              for name in names if not_needed(name)]
    wrong += [f"has a link {place}, and a package of PyPI or npm cannot hold one" for place in links(folder)]
    wrong += _strangers(folder, places)
    wrong += _too_new(folder)
    missing = [f"does not carry {part}" for part in MUST_CARRY
               if not any(name.startswith(part) for name in names)]
    return wrong + missing


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2 or argv[0] != "check":
        print("usage: linux_bundle.py check <bundle folder>", file=sys.stderr)
        return 2
    found = problems(argv[1])
    for line in found:
        print(f"linux bundle: {line}", file=sys.stderr)
    if not found:
        print(f"linux bundle: {len(libraries(argv[1]))} libraries, none of them the system's own, "
              f"nothing it needs is missing, starts with glibc {'.'.join(map(str, GLIBC))} or newer")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
