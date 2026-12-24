# BeanNetworkTester.spec - build with:  pyinstaller BeanNetworkTester.spec
#
# Four deliberate choices, each of them a bug fix:
#
# 1. console=True (NOT --noconsole).
#    A GUI-subsystem exe has no stdout/stderr, and cmd.exe/PowerShell do not
#    even WAIT for it - a CI step could never read its output nor its exit code.
#    The one binary therefore lives in the console subsystem and the GUI detaches
#    from the console at startup (winenv.detach_console), so a double-click does
#    not leave a black window behind.
#
# 2. onedir (COLLECT), NOT --onefile.
#    pydivert ships WinDivert.dll + WinDivert64.sys. With --onefile they were
#    unpacked into %TEMP%\_MEIxxxxx on every start and the KERNEL loaded the
#    driver from there - so the kernel kept an open handle on the .sys file and
#    the temp directory could not be deleted (not by the app, not by the user,
#    not until a reboot). Shipping a folder keeps the driver at a stable path
#    next to the exe.
#
# 3. uac_admin=False (asInvoker).
#    requireAdministrator always spawns a NEW elevated process: the caller's
#    pipes and exit code are lost, which breaks CI - and --simulate needs no
#    admin at all. The GUI asks for elevation itself (winenv.elevate_self) and
#    the CLI fails fast with exit code 7 (PERMISSION) when it needs rights it
#    does not have.
# 4. version_info.
#    Without it the exe's Properties -> Details sheet is EMPTY: no product name,
#    no author, no version. A tool that asks for Administrator rights had better
#    be able to say who wrote it. The number itself comes from VERSION.txt (via
#    appinfo) - never edit a version literal here.
#
# 5. The legal files travel WITH the program.
#    LICENSE, THIRD-PARTY-NOTICES.md and licenses/ are bundled so the GUI ("About")
#    and "--license" can show them from any copy of the app. build.py additionally
#    places human-readable copies NEXT TO the exe: PyInstaller 6 puts datas inside
#    _internal/, and a licence nobody can find is a licence nobody reads.
#
# 6. One spec for both systems.
#    The Linux .tar.gz is this same onedir bundle. On Linux there is no version
#    resource or .ico (PyInstaller's win32 module does not even import there:
#    "cannot import name 'win32api'", measured), and the bundle takes the font
#    stack from the system instead of carrying it (tools/linux_bundle.py says why).
import os
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs

WINDOWS = sys.platform == "win32"

sys.path.insert(0, os.path.abspath("."))
from beantester.appinfo import (APP_NAME, AUTHOR, COPYRIGHT, EXE_NAME,
                                VERSION_FILE, __version__)

# Off the search path again at once: the analysis below must not find tools/ there.
sys.path.insert(0, os.path.abspath("tools"))
import linux_bundle
sys.path.remove(os.path.abspath("tools"))

if __version__ == "0.0.0":
    raise SystemExit("BeanNetworkTester.spec: VERSION.txt is missing or malformed "
                     "(expected x.y.z). Refusing to build an exe with no version.")

_v = tuple(int(part) for part in __version__.split(".")[:3]) + (0,)

version_info = None
if WINDOWS:
    from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo,
                                                     StringStruct, StringTable,
                                                     VarFileInfo, VarStruct,
                                                     VSVersionInfo)
    version_info = VSVersionInfo(
        ffi=FixedFileInfo(filevers=_v, prodvers=_v, mask=0x3F, flags=0x0, OS=0x40004,
                          fileType=0x1, subtype=0x0),
        kids=[
            StringFileInfo([StringTable("040904B0", [
                StringStruct("CompanyName", AUTHOR),
                StringStruct("FileDescription", f"{APP_NAME} - poor network conditions simulator"),
                StringStruct("FileVersion", __version__),
                StringStruct("InternalName", "BeanNetworkTester"),
                StringStruct("LegalCopyright", COPYRIGHT),
                StringStruct("OriginalFilename", EXE_NAME),
                StringStruct("ProductName", APP_NAME),
                StringStruct("ProductVersion", __version__),
            ])]),
            VarFileInfo([VarStruct("Translation", [1033, 1200])]),
        ],
    )

datas = [("lang", "lang"), (VERSION_FILE, "."), ("LICENSE", "."),
         ("THIRD-PARTY-NOTICES.md", "."), ("licenses", "licenses"),
         ("scenarios", "scenarios"), ("data", "data")]
for icon in ("bean.png", "bean.ico"):
    if os.path.exists(icon):
        datas.append((icon, "."))

# WinDivert.dll / WinDivert64.sys live inside the pydivert package
datas += collect_data_files("pydivert")
binaries = collect_dynamic_libs("pydivert")

a = Analysis(
    ["bean_network_tester.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    # jeepney (Linux): imported only inside functions of the helper's portal route
    # (beantester/globalkeys/portal.py), so it is named rather than left to the scan.
    hiddenimports=["pydivert", "psutil"] + ([] if WINDOWS else ["jeepney.io.threading"]),
    hookspath=[],
    runtime_hooks=[],
    # The app's only hashing is crashlog's sha1 fingerprint, which `hashlib` computes
    # via the built-in `_sha1` module when `_hashlib` is absent (verified), so
    # `_hashlib` stays out. `ssl` and `_ssl` are in since 2026-11-10: the NAT and STUN
    # tool asks a TURN server over TLS, importing `ssl` only in that step
    # (nettools/nat.py; tests/test_no_telemetry.py holds it to one place and one
    # call), and `import ssl` needs no `_hashlib` (measured). On Windows the bundle
    # carries Python's own OpenSSL (libssl-3 and libcrypto-3, about 7.3 MB); the Linux
    # bundle takes the system's (tools/linux_bundle.py says why).
    excludes=["pytest", "_hashlib"]
             + ([] if WINDOWS else list(linux_bundle.NOT_NEEDED_MODULES)),
    noarchive=False,
)

# Performance > size (PROJECT_NOTES): a trim may only shrink the release footprint,
# never touch startup or runtime. onedir does NOT unpack at launch, so dropping
# files does not speed startup - it only makes the folder next to the exe smaller.
# A Tcl 8.6 build bundles the full IANA timezone database (_tcl_data/tzdata) and its
# own msgcat message catalogs (_tcl_data/msgs, _tk_data/msgs). This tool uses
# Python's time (never Tcl's [clock]) and its own i18n (lang/*.json), so those files
# are dead weight. Encodings are KEPT (Tk needs them), and so is OpenSSL, for the
# NAT and STUN tool's TLS - see the note at the Analysis `excludes` above.
#
# 🔴 On Tcl 9 this filter is a NO-OP, and the sentence above used to claim it saved
# "~750 files" unconditionally. MEASURED 2026-08-17 (Python 3.14.7, Tcl 9.0.4,
# PyInstaller 6.22.1): Tcl 9 keeps its library scripts in a zip archive embedded in
# tcl90.dll, so `tcltk_info.data_files` is 0, there is no _tcl_data/ or _tk_data/ in
# the bundle at all, and this comprehension drops NOTHING. The built _internal/
# carries exactly two Tcl files, tcl90.dll and tcl9tk90.dll.
# The filter stays because `requires-python = ">=3.10"` (see the ADR on the tested vs
# supported split) still permits an interpreter that ships Tcl 8.6, and there it does
# bite - NOT re-measured here, so treat the size saving as true for 8.6 and zero for 9.
# Nothing guards this comment. If a future Python moves the Tcl data again, the number
# to re-read is `len(tcltk_info.data_files)`, not this paragraph.
_TCL_CRUFT = ("_tcl_data/tzdata/", "_tcl_data/msgs/", "_tk_data/msgs/")
a.datas = [d for d in a.datas
           if not any(part in d[0].replace("\\", "/") for part in _TCL_CRUFT)]

if not WINDOWS:
    a.binaries = [b for b in a.binaries if not (linux_bundle.taken_from_system(b[0])
                                                or linux_bundle.not_needed(b[0]))]

pyz = PYZ(a.pure)

# The symbol tables stripped from the Linux program and libraries, never on Windows
# ("not recommended for Windows", PyInstaller's own words for --strip). Measured
# 2026-10-28: the package built with setup-python's 3.15 came to 30 MB, one built
# with Ubuntu's own Python, whose libraries arrive stripped, to 13 MB. The dynamic
# symbols ctypes looks up stay; the Linux CI job runs the package and a real capture
# on the stripped bundle.
STRIP = not WINDOWS

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,          # onedir
    name="BeanNetworkTester",
    icon="bean.ico" if WINDOWS and os.path.exists("bean.ico") else None,
    console=True,                   # the CLI must have stdout/stderr and an exit code
    uac_admin=False,                # asInvoker - the app elevates itself when needed
    version=version_info,           # exe Properties -> Details (author, version)
    debug=False,
    strip=STRIP,
    upx=False,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=STRIP,
    upx=False,
    name="BeanNetworkTester",       # dist\BeanNetworkTester\BeanNetworkTester.exe
)
