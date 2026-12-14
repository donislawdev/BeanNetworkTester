#!/usr/bin/env python3
"""Which release a channel's workflow is about, and whether it may publish it.

One rule for every channel that is fed from a published release - the container
image (docker.yml), PyPI (pypi.yml) and npm (npm.yml): only a STABLE release is
published, a tag ``vX.Y.Z`` with nothing after it, on a release that is published
and not marked as a pre-release. A release candidate is built and tried like a pull
request, and nothing leaves the runner. Standard library only: it runs on the
runner's system Python.

    python3 tools/ci_release_channel.py decide --channel pypi --event release \\
        --tag v1.1.0 --draft false --prerelease false >> "$GITHUB_OUTPUT"

``registry`` writes the MCP Registry entry of a release (pypi.yml): server.json with
the release's version put in, after checking that the PyPI package's README names the
same server, which is how the registry tells that the package is ours.

    python3 tools/ci_release_channel.py registry --version 1.2.0 --server server.json \\
        --readme python/beannetworktester/README.md --out "$RUNNER_TEMP/server.json"
"""
import argparse
import json
import re
import sys

TAG = re.compile(r"v\d+\.\d+\.\d+(-[0-9A-Za-z.]+)?")
STABLE = re.compile(r"v\d+\.\d+\.\d+")

# What each channel calls the thing it publishes, and what not publishing means.
CHANNELS = {
    "image": {"thing": "an image", "things": "images",
              "held": "its image is built and tried and nothing is pushed"},
    "pypi": {"thing": "a PyPI package", "things": "PyPI packages",
             "held": "its wheels are built and tried and nothing goes to PyPI"},
    "npm": {"thing": "an npm package", "things": "npm packages",
            "held": "its packages are built and tried and nothing goes to npm"},
}


def decide(event, tag, draft, prerelease, channel):
    """``{"tag", "version", "publish", "notice"}`` - or ``ValueError`` saying why not.

    ``draft`` and ``prerelease`` are the API's answers for ``tag`` ("true"/"false").
    """
    words = CHANNELS.get(channel)
    if words is None:
        raise ValueError(f"{channel!r} is not a channel ({', '.join(CHANNELS)})")
    if event not in ("release", "workflow_dispatch", "pull_request"):
        raise ValueError(f"{event!r} is not an event this workflow runs on")
    if not TAG.fullmatch(tag or ""):
        raise ValueError(f'"{tag}" is not a release tag, for example v1.1.0')
    if draft != "false":
        raise ValueError(f"{tag} is not published yet, and {words['thing']} is only ever "
                         "made of what people can download")
    stable = bool(STABLE.fullmatch(tag)) and prerelease == "false"
    publish = event != "pull_request"
    notice = ""
    if not stable:
        if event == "workflow_dispatch":
            raise ValueError(f"{tag} is not a stable release, and only stable releases become "
                             f"{words['things']}. Run this workflow with the tag of one, such "
                             "as v1.1.0.")
        if publish:
            notice = (f"{tag} is not a stable release, so {words['held']}. Only stable "
                      f"releases become {words['things']}.")
        publish = False
    return {"tag": tag, "version": tag[1:], "publish": "true" if publish else "false",
            "notice": notice}


# server.json, like both packages, holds no real version: the release puts it in, so
# VERSION.txt stays the one place a version is written.
PLACEHOLDER = "0.0.0-development"
PYPI_PACKAGE = "beannetworktester"


def registry_entry(server, version, readme):
    """``server`` (server.json) with ``version`` in it - or ``ValueError`` naming
    every reason the registry would refuse it, or list something else."""
    problems = []
    if not STABLE.fullmatch("v" + (version or "")):
        problems.append(f'"{version}" is not a stable version, for example 1.2.0')
    name = server.get("name", "")
    marker = re.search(r"mcp-name:\s*(\S+?)(?=\s|-->|<|$)", readme)
    if not marker:
        problems.append("the package README has no `mcp-name:` line, so the registry "
                        "cannot tell the package is ours")
    elif marker.group(1) != name:
        problems.append(f"the package README names {marker.group(1)}, server.json {name}")
    packages = server.get("packages") or []
    pypi = [p for p in packages if p.get("registryType") == "pypi"]
    if [p.get("identifier") for p in pypi] != [PYPI_PACKAGE] or len(packages) != 1:
        problems.append(f"server.json should list exactly one package, {PYPI_PACKAGE} on PyPI")
    held = [server.get("version")] + [p.get("version") for p in packages]
    if any(v != PLACEHOLDER for v in held):
        problems.append(f"server.json holds a version ({held}): it should say {PLACEHOLDER}, "
                        "and the release puts its own in")
    if problems:
        raise ValueError("; ".join(problems))
    entry = json.loads(json.dumps(server))
    entry["version"] = version
    for package in entry["packages"]:
        package["version"] = version
    return entry


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    which = sub.add_parser("decide")
    which.add_argument("--channel", required=True, choices=sorted(CHANNELS))
    for name in ("--event", "--tag", "--draft", "--prerelease"):
        which.add_argument(name, required=True)
    listing = sub.add_parser("registry")
    for name in ("--version", "--server", "--readme", "--out"):
        listing.add_argument(name, required=True)
    args = parser.parse_args(argv)
    if args.command == "registry":
        try:
            with open(args.server, encoding="utf-8") as handle:
                server = json.load(handle)
            with open(args.readme, encoding="utf-8") as handle:
                entry = registry_entry(server, args.version, handle.read())
        except (OSError, ValueError) as exc:
            print(f"::error::{exc}", file=sys.stderr)
            return 1
        with open(args.out, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(entry, handle, indent=2)
            handle.write("\n")
        print(f"{entry['name']} {entry['version']}", file=sys.stderr)
        return 0
    # Errors and notices on stderr: the workflow appends stdout to $GITHUB_OUTPUT,
    # which takes key=value lines only.
    try:
        outputs = decide(args.event, args.tag, args.draft, args.prerelease, args.channel)
    except ValueError as exc:
        print(f"::error::{exc}", file=sys.stderr)
        return 1
    if outputs["notice"]:
        print(f"::notice::{outputs['notice']}", file=sys.stderr)
    for key in ("tag", "version", "publish"):
        print(f"{key}={outputs[key]}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
