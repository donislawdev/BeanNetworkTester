#!/usr/bin/env python3
"""Write an SPDX 2.3 SBOM for the build, from the licence registry.

Why the registry and not a scanner
----------------------------------
Both were measured on 2026-08-11 before this was written, and neither is
sufficient alone:

* a scanner (Syft) reading the BUILT BUNDLE finds CPython, Tcl and Tk with exact
  versions, and misses psutil, PyDivert and PyInstaller entirely, because
  PyInstaller strips ``.dist-info``. It sees ``WinDivert64.dll`` with no version,
  never sees ``WinDivert64.sys`` at all, and attaches **no licence to anything**;
* the registry (``beantester.legal.COMPONENTS``) carries the licences, the SPDX
  expressions and the source URLs - the half a scanner cannot infer - and is the
  list a human has actually reviewed.

So the SBOM is generated from the registry, and the scanner's job is to be its
GUARD: ``tools/sbom.py --audit-bundle`` fails when the built bundle contains a
component the registry does not know. That direction is the one that has already
paid - the same scan found zlib, libffi and 42 Microsoft runtime files shipping
in every release while every list claimed to be complete.

An SBOM that omits what it cannot see is worse than no SBOM: it is a document
that claims completeness. This one is only as complete as the registry, and the
registry now has three tests holding it to the bundle.

Usage:
    python tools/sbom.py                       # SPDX JSON to stdout
    python tools/sbom.py -o sbom.spdx.json     # ...or to a file
    python tools/sbom.py --audit-bundle dist/BeanNetworkTester   # guard mode

Each describes the build for the system it runs on - the Windows zip on Windows,
the Linux .tar.gz on Linux (``legal.components``) - or ``--platform``'s.
"""
import argparse
import datetime
import hashlib
import json
import os
import re
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from beantester import appinfo, legal                              # noqa: E402

SPDX_VERSION = "SPDX-2.3"
DATA_LICENSE = "CC0-1.0"

# The one licence with no SPDX identifier: Microsoft distributes terms rather
# than a text to include, so SPDX requires it to be declared as a LicenseRef with
# the text spelled out here.
EXTRACTED = {
    "LicenseRef-Microsoft-Redistributable":
        "Microsoft Visual C++ runtime and Universal CRT files, redistributed "
        "under Microsoft's redistributable-code terms for Visual Studio. "
        "Microsoft publishes the terms rather than a licence text to bundle: "
        "https://learn.microsoft.com/cpp/windows/redistributing-visual-cpp-files",
    # Permission notices of the MIT and X11 kind, each with its own wording and
    # holders: one reference with the texts beside it, rather than an SPDX expression
    # nobody read the files to choose.
    "LicenseRef-X.Org-libraries":
        "libX11, the extensions and helper libraries of libxcb and libxkbcommon as "
        "Debian 12 ships them, under the MIT and X11-style permission notices in their "
        "copyright files; the Linux package carries the full texts in "
        "licenses/X.Org-libraries.txt.",
    # Some forty parts, each with its licence named by Qt itself.
    "LicenseRef-Qt-third-party":
        "The code of others inside Qt (FreeType, HarfBuzz, PCRE2, libpng and more), each "
        "part under its own permissive licence. Every part, its owners and its full text "
        "are in licenses/Qt-third-party.txt, which both packages carry.",
}


def _spdx_id(prefix, name):
    """``SPDXRef-...`` - the identifier grammar allows only letters, digits, . and -."""
    return "SPDXRef-%s-%s" % (prefix, re.sub(r"[^A-Za-z0-9.-]", "-", name).strip("-"))


def _package(name, version, url, spdx_expression):
    return {
        "SPDXID": _spdx_id("Package", name),
        "name": name,
        "versionInfo": version or "NOASSERTION",
        "downloadLocation": url or "NOASSERTION",
        # False, and deliberately: this describes COMPONENTS, not the individual
        # files they arrive as. Claiming otherwise would oblige us to list and
        # checksum every file, and a half-filled file list reads as a complete one.
        "filesAnalyzed": False,
        "licenseConcluded": spdx_expression or "NOASSERTION",
        "licenseDeclared": spdx_expression or "NOASSERTION",
        "copyrightText": "NOASSERTION",
    }


def build(namespace_seed=None, platform=None):
    """The SBOM as a dict, ready for ``json.dump``."""
    platform = sys.platform if platform is None else platform
    linux = platform.startswith("linux")
    version = appinfo.__version__
    root_id = _spdx_id("Package", appinfo.APP_NAME)
    created = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    # The namespace must be unique per document. Seeded from the build when the
    # caller has something stable to offer (a tag), so two runs on the same tag
    # produce the same URI instead of a random one nobody can correlate.
    seed = namespace_seed or created
    if linux:                  # two documents per release: each its own namespace
        seed += "|linux"
    digest = hashlib.sha256(("%s|%s" % (version, seed)).encode("utf-8")).hexdigest()[:16]

    packages = [{
        "SPDXID": root_id,
        "name": appinfo.APP_NAME,
        "versionInfo": version,
        "downloadLocation": "https://github.com/donislawdev/BeanNetworkTester",
        "filesAnalyzed": False,
        "licenseConcluded": "GPL-3.0-only",
        "licenseDeclared": "GPL-3.0-only",
        "copyrightText": "NOASSERTION",
    }]
    relationships = [{
        "spdxElementId": "SPDXRef-DOCUMENT",
        "relationshipType": "DESCRIBES",
        "relatedSpdxElement": root_id,
    }]

    rows = {name: version for name, version, _lic, _url in legal.component_rows(platform)}
    shipped = legal.components(platform)
    for name, _module, _prose, url, spdx_expression in shipped:
        reported = rows.get(name, "")
        packages.append(_package(
            name,
            "" if reported in ("bundled", "-", "present") else reported,
            url, spdx_expression))
        relationships.append({
            "spdxElementId": root_id,
            "relationshipType": "CONTAINS",
            "relatedSpdxElement": _spdx_id("Package", name),
        })

    used = {c[4] for c in shipped}
    document = {
        "spdxVersion": SPDX_VERSION,
        "dataLicense": DATA_LICENSE,
        "SPDXID": "SPDXRef-DOCUMENT",
        "name": "%s-%s%s" % (appinfo.APP_NAME, version, "-linux" if linux else ""),
        "documentNamespace":
            "https://github.com/donislawdev/BeanNetworkTester/spdx/%s-%s" % (version, digest),
        "creationInfo": {
            "created": created,
            "creators": ["Tool: beantester-sbom", "Organization: DonislawDev"],
            "comment": "Generated from beantester.legal.COMPONENTS, the reviewed "
                       "list of what this build ships. See tools/sbom.py for why "
                       "that is the source rather than a filesystem scan.",
        },
        "packages": packages,
        "relationships": relationships,
    }
    extracted = [{"licenseId": key, "extractedText": text}
                 for key, text in sorted(EXTRACTED.items()) if key in used]
    if extracted:
        document["hasExtractedLicensingInfo"] = extracted
    return document


# --------------------------------------------------------------------------- #
# guard mode: the scanner checks the registry, not the other way round
# --------------------------------------------------------------------------- #

# What a Syft scan of the bundle reports, mapped to the registry entry that
# accounts for it. Everything the scan can produce must land somewhere here, or
# the registry has a hole - which is exactly how zlib, libffi and the Microsoft
# runtime were found.
BUNDLE_PATTERNS = (
    (r"^api-ms-win-|^ucrtbase|^vcruntime140|^msvcp140|c runtime|c\+\+ runtime|apiset stub", "Microsoft C Runtime"),
    (r"^python$|^python3", "Python"),
    (r"pyside6|shiboken6", "Qt for Python (PySide6, Shiboken6)"),
    (r"^qt6?\b|qt6[a-z]|^qt[a-z]", "Qt"),
    (r"windivert", "WinDivert"),
    (r"^zlib", "zlib"),
    (r"libffi", "libffi"),
    # The NAT and STUN tool's TLS (2026-11-10): in the Windows zip only - a Linux scan
    # that finds it means the bundle carries the OpenSSL it must take from the system.
    (r"openssl|libssl|libcrypto", "OpenSSL"),
    (r"^pydivert", "PyDivert"),
    # The Linux .tar.gz.
    (r"ebpfdivert", "eBPFDivert"),
    (r"libx11|libxcb|xkbcommon|x\.org", "X.Org libraries"),
    (r"^icu|libicu", "ICU"),
    (r"libbpf", "libbpf"),
    (r"elfutils|libelf", "elfutils (libelf)"),
    (r"zstd|zstandard", "Zstandard"),
    (r"^psutil", "psutil"),
    (r"pyinstaller", "PyInstaller (bootloader)"),
    (r"^bean network tester$|^beannetworktester", None),      # the program itself
)


def audit_bundle(scan_json, platform=None):
    """Names in a Syft scan that no registry entry accounts for."""
    with open(scan_json, encoding="utf-8") as handle:
        scan = json.load(handle)
    known = {name for name, *_ in legal.components(platform)}
    if not scan.get("artifacts"):       # every build carries Python: this one was not looked at
        return ["the scan names nothing at all, so it says nothing about the build"]
    unaccounted = []
    for artifact in scan["artifacts"]:
        name = str(artifact.get("name", "")).strip()
        low = name.lower()
        for pattern, entry in BUNDLE_PATTERNS:
            if re.search(pattern, low):
                if entry is not None and entry not in known:
                    unaccounted.append("%s -> registry has no %r" % (name, entry))
                break
        else:
            unaccounted.append(name)
    return sorted(set(unaccounted))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("-o", "--output", help="write here instead of stdout")
    parser.add_argument("--namespace-seed",
                        help="stable seed for the document namespace (e.g. the tag)")
    parser.add_argument("--audit-bundle", metavar="SYFT_JSON",
                        help="guard mode: fail when a Syft scan names something "
                             "the registry does not account for")
    parser.add_argument("--platform", choices=("win32", "linux"),
                        help="the build to describe (default: this system's)")
    args = parser.parse_args()

    if args.audit_bundle:
        missing = audit_bundle(args.audit_bundle, args.platform)
        if missing:
            print("The built bundle contains components the licence registry does "
                  "not account for.\nAdd them to beantester/legal.py, "
                  "THIRD-PARTY-NOTICES.md and licenses/ before releasing:\n")
            for line in missing:
                print("  %s" % line)
            return 1
        print("bundle audit: every component maps to a registry entry")
        return 0

    document = build(args.namespace_seed, args.platform)
    text = json.dumps(document, indent=2, sort_keys=False) + "\n"
    if args.output:
        with open(args.output, "w", encoding="utf-8") as handle:
            handle.write(text)
        print("wrote %s (%d packages)" % (args.output, len(document["packages"])))
    else:
        sys.stdout.write(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
