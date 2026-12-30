# Third-Party Notices

Bean Network Tester is free software licensed under the **GNU General Public
License, version 3** (see `LICENSE`), but it does not stand on its own: it ships
and uses components written by other people, under their own licences. This file
names every one of them, says which licence it is used under, and tells you where
to get its source code. The full licence texts are in the `licenses/` directory
next to the program.

Nothing in the Bean Network Tester licence limits your rights under any of the
licences below. Where they conflict, the licence below wins for that component.

To see the exact versions bundled in the copy you are holding, run:

    BeanNetworkTester.exe --license          (Windows)
    ./BeanNetworkTester --license            (Linux)

The Windows zip and the Linux `.tar.gz` carry different libraries. Each section says
which of the two carries it; one that says nothing is in both. The Linux package takes
some libraries from the system it runs on instead (OpenSSL, fontconfig, freetype, GLib,
D-Bus, the C++ library, and the display's own, such as libxcb and OpenGL); those are not
shipped.

---

## WinDivert (`WinDivert64.dll`, `WinDivert64.sys`, the Windows zip)

* Copyright (c) basil (basil@reqrypt.org)
* Used under: **GNU Lesser General Public License, version 3 (LGPLv3)**
  (WinDivert is dual-licensed under LGPLv3 or GPLv2, at the user's choice; this
  program uses it under the LGPLv3.)
* Licence text: `licenses/WinDivert-LICENSE.txt` (contains LGPLv3, GPLv3 and GPLv2)
* Homepage: https://reqrypt.org/windivert.html
* Source code: https://github.com/basil00/WinDivert
* Shipped as: a stand-alone DLL and a stand-alone kernel driver, in
  `_internal\pydivert\windivert_dll\`. They are **not** compiled into
  `BeanNetworkTester.exe`.

**Your LGPL rights, in practice.** You may modify WinDivert and use your modified
version with this program: build (or download) an interface-compatible
`WinDivert64.dll` / `WinDivert64.sys` and replace the two files in
`_internal\pydivert\windivert_dll\`. The program loads them from that folder at
run time and will use whatever it finds there. You may reverse engineer Bean
Network Tester to the extent necessary to debug such modifications.

**Where the folder is.** `_internal` sits next to `BeanNetworkTester.exe`. That the
libraries are separate files you can swap, rather than code melted into the
executable, is the reason this program is built as a folder and not as a single
file: it is what makes the paragraph above something you can actually do.

**Driver signing.** The `WinDivert64.sys` driver shipped here is the official,
digitally signed build from the WinDivert project. If you replace it with a driver
you compiled yourself, Windows will refuse to load it unless it is signed (or the
machine is in test-signing mode). That is a Windows requirement, not ours.

---

## eBPFDivert (`libebpfdivert.so`, the Linux package)

* Copyright (c) Fabio Falcinelli and eBPFDivert contributors
* Used under: **GNU Lesser General Public License, version 3 or later
  (LGPL-3.0-or-later)**
  (eBPFDivert is dual-licensed under GPL-2.0-or-later or LGPL-3.0-or-later; this
  program uses it under the LGPL. It contains WinDivert's filter code, which carries
  the same dual licence.)
* Licence text: `licenses/LGPL-3.0.txt`, `licenses/GPL-3.0.txt`, `licenses/GPL-2.0.txt`
* Source code: https://github.com/ffalcinelli/ebpfdivert
* Shipped as: one library, `_internal/pydivert/bpf/libebpfdivert.so`, which comes
  with PyDivert's Linux wheel and is used unmodified. Its version is printed by
  `./BeanNetworkTester --license`. eBPFDivert 0.0.5 carries libbpf 1.7.0,
  elfutils 0.192 (libelf and libeu), Zstandard 1.5.7 and zlib 1.2.11 inside it:
  its release script builds the first three from their own sources and links the
  zlib of the manylinux_2_28 image it is built in (their sections are below).

**Your LGPL rights, in practice.** The library is a separate file the program loads
from that folder at run time. You may build an interface-compatible
`libebpfdivert.so` from eBPFDivert's source - with a modified libbpf, libelf,
Zstandard or zlib inside, if you like - and replace the file. You may reverse
engineer Bean Network Tester to the extent necessary to debug such modifications.

**Written offer:** for at least three years from the date of this release, the
Author will supply, on request and at no charge beyond the cost of delivery, the
complete corresponding source of the eBPFDivert version in this build, with the
libbpf and libelf it carries. The source is public at the address above. Contact:
https://donislawdev.com/

---

## PyDivert

* Copyright (c) Fabio Falcinelli and PyDivert contributors
* Used under: **GNU Lesser General Public License, version 3 or later
  (LGPL-3.0-or-later)**
  (PyDivert is dual-licensed under LGPL-3.0-or-later or GPL-2.0-or-later, at the
  user's choice; this program uses it under the LGPL.)
* Licence text: `licenses/PyDivert-LICENSE.txt`, `licenses/LGPL-3.0.txt`,
  `licenses/GPL-3.0.txt`, `licenses/GPL-2.0.txt`
* Homepage / source code: https://github.com/ffalcinelli/pydivert
* Released source of the exact version used in this build:
  `https://pypi.org/project/pydivert/<version>/#files` (the version is printed by
  `BeanNetworkTester.exe --license`)
* PyDivert is used **unmodified**.

**Your LGPL rights, in practice.** PyDivert is a pure-Python library, and its code
is compiled into `BeanNetworkTester.exe` rather than left on disk beside it. That
matters for how you replace it, so here is the accurate answer rather than the
convenient one: **dropping a modified `pydivert` package into `_internal\` does
not work.** The copy inside the executable wins, and it wins quietly - the
replaced module even reports the path you put your files at, so it looks like it
was picked up when it was not. (Measured against a frozen build, 2026-08-04.)

What does work, and what the licence entitles you to:

* **Rebuild this application against your version.** The complete source of Bean
  Network Tester is public at https://github.com/donislawdev/BeanNetworkTester
  under the GPLv3, and the build is one command (`pyinstaller
  BeanNetworkTester.spec`). Install your modified PyDivert into the build
  environment and the result uses it.
* **Or run it from source**, where PyDivert is an ordinary installed package and
  replacing it needs nothing but `pip install`.

**Written offer:** for at least three years from the date of this release, the
Author will supply, on request and at no charge beyond the cost of delivery, the
complete corresponding source of the PyDivert version used in this build. You do
not need to take up that offer to get it - the released source of the exact
version is linked above. Contact: https://donislawdev.com/

---

## psutil

* Copyright (c) 2009, Jay Loden, Dave Daeschler, Giampaolo Rodola
* Used under: **BSD 3-Clause License**
* Licence text: `licenses/psutil-LICENSE.txt`
* Source code: https://github.com/giampaolo/psutil
* Used unmodified. Bean Network Tester uses it to resolve process names and, on
  non-Windows platforms and in tests, socket tables.

---

## Jeepney (the Linux package)

* Copyright (c) 2017 Thomas Kluyver
* Used under: **MIT License**
* Licence text: `licenses/jeepney-LICENSE.txt`
* Source code: https://gitlab.com/takluyver/jeepney
* Used unmodified. Bean Network Tester uses it to ask the desktop, under Wayland,
  for the shortcuts that work while another program is in front.

---

## Python (CPython)

* Copyright (c) 2001-2026 Python Software Foundation. All Rights Reserved.
* Used under: **PSF License Agreement**
* Licence text: `licenses/Python-LICENSE.txt`
* Source code: https://www.python.org/downloads/source/
* The Python interpreter and standard library are embedded in the executable. In
  the Linux package the interpreter is `_internal/libpython3.*.so`.

---

## Qt

* Copyright (C) The Qt Company Ltd. and other contributors
* Used under: **GNU Lesser General Public License, version 3 (LGPL-3.0)**
  (Qt is also available under the GPL and under a commercial licence; this program
  uses it under the LGPL.)
* Licence text: `licenses/LGPL-3.0.txt`, `licenses/GPL-3.0.txt`
* Homepage: https://www.qt.io/
* Released source of the exact version used in this build:
  `https://download.qt.io/official_releases/qt/` (the version is printed by
  `BeanNetworkTester.exe --license`)
* Draws the window: Qt Core, Qt Gui, Qt Widgets and Qt Svg, with the plugins that open
  a window on the system and, on Linux, Qt D-Bus.
* Shipped as: separate libraries in `_internal\PySide6\` (`Qt6Core.dll`, `Qt6Gui.dll`,
  `Qt6Widgets.dll`, `Qt6Svg.dll` and `plugins\`), in the Linux package in
  `_internal/PySide6/Qt/` (`lib/` and `plugins/`). They come from the packages of Qt for
  Python and are used **unmodified**.

**Your LGPL rights, in practice.** The libraries are files of their own that the
program loads from that folder when its window opens. You may build Qt of the same
version from its source, changed as you like, and replace the files. You may reverse
engineer Bean Network Tester to the extent necessary to debug such modifications.

**Written offer:** for at least three years from the date of this release, the
Author will supply, on request and at no charge beyond the cost of delivery, the
complete corresponding source of the versions of Qt and of Qt for Python in this
build. You do not need to take up that offer to get it - the source is public at the
addresses above and below. Contact: https://donislawdev.com/

---

## Qt for Python (PySide6, Shiboken6)

* Copyright (C) The Qt Company Ltd. and other contributors
* Used under: **GNU Lesser General Public License, version 3 (LGPL-3.0)**, with the
  same choice as Qt
* Licence text: `licenses/LGPL-3.0.txt`, `licenses/GPL-3.0.txt`
* Released source: `https://download.qt.io/official_releases/QtForPython/pyside6/`
* What lets this program, written in Python, use Qt. Used **unmodified**.
* Shipped as: separate libraries in `_internal\PySide6\` and `_internal\shiboken6\`,
  which you may replace as described for Qt above. The few lines of Python that come
  with them are compiled into the executable: to change those, rebuild the program or
  run it from source, as described for PyDivert above.

---

## Libraries inside Qt

* Qt carries the work of others compiled into its own libraries: FreeType, HarfBuzz,
  PCRE2, libpng, zlib, the Unicode data and some forty more
* Used under: **each part's own licence**. Nearly all of them are permissive, such as
  MIT, BSD and zlib. The Wayland KDE DBus Menu protocol, which only the Linux package
  has, is under the GNU Lesser General Public License, version 2.1 or later. For
  FreeType, which leaves the choice, the FreeType licence
* Every part, its owners and its licence text: `licenses/Qt-third-party.txt`
* Source code: with Qt's, in `src/3rdparty/`

---

## Feather icons

* Copyright (c) 2013-2023 Cole Bemis
* Used under: **MIT License**
* Licence text: `licenses/Feather-LICENSE.txt`
* Source code: https://github.com/feathericons/feather
* Some of the icons in the window are Feather's, redrawn for it.

---

## PyInstaller (bootloader)

* Copyright (c) 2010-2023, PyInstaller Development Team;
  Copyright (c) 2005-2009, Giovanni Bajo; based on previous work under
  copyright (c) 2002 McMillan Enterprises, Inc.
* Used under: **GPL 2.0 or later, with the PyInstaller bootloader exception**,
  which explicitly permits using PyInstaller to build and distribute
  non-free (proprietary) programs.
* Licence text: `licenses/PyInstaller-COPYING.txt`
* Source code: https://github.com/pyinstaller/pyinstaller
* Only the PyInstaller bootloader is part of the shipped executable.

---

## zlib

* Copyright (C) 1995-2024 Jean-loup Gailly and Mark Adler
* Used under: **zlib licence** (permissive)
* Licence text: `licenses/zlib-LICENSE.txt`
* Source code: https://www.zlib.net/
* In the Windows zip it is inside CPython's own library. `--license` reports its
  version, which can read `1.3.1.zlib-ng`: that is zlib-ng, under the same licence.
* In the Linux package: `libz.so.1` from Debian 12 (zlib 1.2.13), and zlib
  1.2.11 inside `libebpfdivert.so` (Copyright (C) 1995-2017 Jean-loup Gailly and
  Mark Adler, as its own strings say).

---

## libffi

* Copyright (c) 1996-2022 Anthony Green, Red Hat, Inc and others
* Used under: **MIT-style licence**
* Licence text: inside `licenses/Python-LICENSE.txt`, in CPython's section for
  incorporated software - libffi arrives with CPython and is licensed there
* Source code: https://github.com/libffi/libffi
* Ships as `libffi-8.dll`; it is what `ctypes` calls into, and this project
  reaches the WinDivert driver and several Windows APIs through `ctypes`. In the
  Linux package: `libffi.so.8` from Debian 12 (libffi 3.4.4), through which `ctypes`
  reaches eBPFDivert.

---

## OpenSSL (`libssl-3.dll`, `libcrypto-3.dll`, the Windows zip)

* Copyright (c) 1998-2025 The OpenSSL Project Authors, Copyright (c) 1995-1998
  Eric A. Young, Tim J. Hudson
* Used under: **Apache License 2.0**
* Licence text: inside `licenses/Python-LICENSE.txt`, in CPython's section for
  incorporated software - OpenSSL arrives with the CPython Windows runtime and is
  licensed there
* Source code: https://github.com/openssl/openssl (the version in this build:
  `BeanNetworkTester.exe --license`)
* Used unmodified, by Python's `ssl` module, for one thing: the NAT and STUN tool's
  TURN test over TLS, which checks the TURN server's certificate against the root
  certificates Windows trusts. Nothing else in the program uses TLS.
* The Linux package carries no OpenSSL: it uses the system's own `libssl.so.3`,
  with the system's certificates. A system without it shows the TLS rows as not
  checked.

---

## ICU (the Linux package)

* Copyright (c) 1991-2023 Unicode, Inc.
* Used under: **Unicode licence (Unicode-DFS-2016)**
* Licence text: `licenses/ICU-LICENSE.txt`, with those of the parts ICU itself contains
* Source code: https://github.com/unicode-org/icu
* Ships as `_internal/PySide6/Qt/lib/libicudata.so.73`, `libicui18n.so.73` and
  `libicuuc.so.73`, which come with Qt. Qt Core reads texts of all languages with it.

---

## X.Org libraries (`libX11`, `libxcb-*`, `libxkbcommon`, the Linux package)

* Copyright: the X Consortium, The Open Group, the XCB and xkbcommon authors and many
  others; each library's holders are listed in its own section of the licence file
* Used under: **MIT and X11-style permission notices** (permissive)
* Licence text: `licenses/X.Org-libraries.txt` - the copyright files Debian 12
  ships with these libraries, unchanged
* Source code: https://gitlab.freedesktop.org/xorg/lib (libX11, libxcb and its helper
  libraries) and https://github.com/xkbcommon/libxkbcommon
* Ship in `_internal/` as Debian 12 builds them: libX11 and libX11-xcb, the extensions
  and helpers of libxcb (`libxcb-cursor`, `-icccm`, `-image`, `-keysyms`, `-randr`,
  `-render`, `-render-util`, `-shape`, `-shm`, `-sync`, `-util`, `-xfixes`, `-xkb`),
  libxkbcommon and libxkbcommon-x11. Qt opens its window through them.

---

## libbpf (inside `libebpfdivert.so`, the Linux package)

* Copyright (c) the libbpf authors (Facebook, Isovalent and others)
* Used under: **GNU Lesser General Public License, version 2.1 (LGPL-2.1)**
  (libbpf is dual-licensed under LGPL-2.1 or BSD-2-Clause)
* Licence text: `licenses/LGPL-2.1.txt`, `licenses/libbpf-LICENSE.txt`
* Source code: https://github.com/libbpf/libbpf, version 1.7.0 (eBPFDivert 0.0.5's
  `third_party/libbpf` submodule points at the commit of its v1.7.0 tag)
* What eBPFDivert loads its kernel programs with. Replacing it means rebuilding
  `libebpfdivert.so` - see eBPFDivert above.

---

## elfutils (libelf, inside `libebpfdivert.so`, the Linux package)

* Copyright (c) Red Hat, Inc. and the elfutils contributors
* Used under: **GNU Lesser General Public License, version 3 or later
  (LGPL-3.0-or-later)** (libelf is dual-licensed under LGPL-3.0-or-later or
  GPL-2.0-or-later)
* Licence text: `licenses/LGPL-3.0.txt`, `licenses/GPL-2.0.txt`,
  `licenses/elfutils-LICENSE.txt`
* Source code: https://sourceware.org/elfutils/, version 0.192 (the release
  tarball eBPFDivert 0.0.5 builds libelf and libeu, elfutils' helper library, from)
* What libbpf reads the kernel programs' object file with. Replacing it means
  rebuilding `libebpfdivert.so` - see eBPFDivert above.

---

## Zstandard (the Linux package)

* Copyright (c) Meta Platforms, Inc. and affiliates
* Used under: **BSD 3-Clause License** (Zstandard is dual-licensed under
  BSD-3-Clause or GPL-2.0)
* Licence text: `licenses/zstd-LICENSE.txt`
* Source code: https://github.com/facebook/zstd, version 1.5.7 (the release
  tarball eBPFDivert 0.0.5 builds it from)
* libelf's decompression, inside `libebpfdivert.so`. A second copy, `libzstd.so.1` from
  Debian 12 (Zstandard 1.5.4), is there for Qt Core. Nothing in this program calls either
  directly.

---

## Microsoft C Runtime (`ucrtbase.dll`, `VCRUNTIME140*.dll`, `MSVCP140*.dll`, `api-ms-win-*.dll`, the Windows zip)

* Copyright (c) Microsoft Corporation
* Used under: **Microsoft's redistributable terms** for the Visual C++ runtime
  and the Universal CRT, which permit shipping these files alongside an
  application
* Licence text: not bundled - Microsoft distributes the terms rather than a text
  to include; see the link below
* Terms: https://learn.microsoft.com/cpp/windows/redistributing-visual-cpp-files
* These arrive with the CPython Windows runtime and with Qt, not from this project
  directly. They are the C and C++ runtime the interpreter, its extension modules and
  Qt are built against.
* It is a larger set than it looks: `ucrtbase.dll`, `VCRUNTIME140.dll`,
  `VCRUNTIME140_1.dll`, the `MSVCP140` files beside Qt and 39 `api-ms-win-core-*` /
  `api-ms-win-crt-*` ApiSet stubs. The stubs are easy to mistake for Windows itself rather
  than for something shipped alongside the program, which is exactly why they are
  named here.

---

## IEEE Registration Authority: public assignment lists (`data/makers.txt`)

- **What it is:** which maker each start of a MAC address belongs to, for the Devices tool
- **Source:** https://standards.ieee.org/products-programs/regauth/ (the public MA-L, MA-M and MA-S
  listings)
- **Changed:** shortened to the makers' names and their assignments, without the postal addresses,
  by `tools/update_makers.py`

The names in it belong to their owners. The program reads this file and downloads nothing.

## Artwork and everything else

The application icon, the themes, the translations and all remaining source code are the
work of the Author and are covered by `LICENSE`. No font is bundled: the window uses the
fonts already installed on the system.

## Telemetry

None. Bean Network Tester does not phone home. It contains no analytics, no crash
reporting service, no update check and nothing that sends on its own: the traffic it
captures on your own machine never leaves the machine. Something goes out only when
you ask for it. One way is a page opened in **your** browser - the support page
(`https://donislawdev.com/support/`) or the project's page on GitHub
(`https://github.com/donislawdev/BeanNetworkTester`) - when you click the button for
it yourself. Another is these tools on the Tools tab, each only after you press its
button and at most until Stop:

- **Ping**: ICMP echo requests to the address you type.
- **NAT and STUN**: a few STUN and TURN requests to the two servers you type and
  small test packets to this network's own public address.
- **Port scan**: a TCP connection or a UDP datagram to each port you choose on the
  address you type, and once more to a port that gave no answer and is asked again.
- **Devices**: an empty UDP datagram to every address of the network you choose, two
  pings to each device it finds and a question for its name.
- **Where is the problem?**: every two seconds (twice a second for the first ten
  rounds), a ping to your router, to the first device of your provider's network, to
  1.1.1.1 (Cloudflare), to 8.8.8.8 (Google) and to the server you type, and a question to
  your DNS server.
- **Lag under load**: pings to 1.1.1.1 (Cloudflare), or to 8.8.8.8 (Google) when that
  one does not answer.
- **Compare servers**: pings to the servers you type.

Where a ping is not answered, the last three open a TCP connection instead (to port 443
or 80, or to the port you typed) and close it at once. On a network without IPv4 the IPv6
addresses of Cloudflare and Google are asked. A name you type is looked up first, as for
any program.

The last way is an AI assistant app, if you add one and turn on **Allow AI assistants to
read and plan** in **Settings > AI assistants**: what Bean Network Tester tells it (test
results, program names, addresses) goes to the AI service that app uses. With the second
switch on too, the network checks it asks for go where it asks. NAT and STUN and Where is
the problem? do not pass on this network's public addresses, and Devices does not pass on
hardware (MAC) addresses or the names you gave.