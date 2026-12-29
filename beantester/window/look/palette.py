"""The theme files, read and checked. No toolkit here, so the contrast ruler uses the same reader.

A theme is one JSON file in ``themes/``: no code and no list to add it to. ``based_on`` names
another theme, and then only the colours that differ are written. Beside colours it may pick one of
two kinds of letters and one of two kinds of corners. Anything else is refused, so no text from a
file reaches the style sheet.
"""
import json
import pathlib
import re

FOLDER = pathlib.Path(__file__).parent / "themes"
HEX = re.compile(r"#[0-9A-Fa-f]{6}\Z")
DEFAULT = "dark"
PICKS = {"scheme": ("dark", "light"), "font": ("system", "fixed"), "corners": ("round", "square")}
KNOWN = {"id", "title", "order", "based_on", "colors", *PICKS}


def read_themes(folder=FOLDER):
    """{id: theme}, every one with every colour, in the order a person sees them."""
    files = [json.loads(path.read_text(encoding="utf-8")) for path in sorted(folder.glob("*.json"))]
    raw = {data["id"]: data for data in files}
    roles = set(raw[DEFAULT]["colors"])
    out = {}
    for data in sorted(files, key=lambda d: (d.get("order", 100), d["title"])):
        if set(data) - KNOWN:
            raise ValueError(f"{data['id']}: a theme cannot set {sorted(set(data) - KNOWN)}")
        parent = raw[data["based_on"]] if "based_on" in data else {"colors": {}}
        if "based_on" in parent:
            raise ValueError(f"{data['id']}: based on {parent['id']}, which is based on another theme itself")
        colors = {**parent["colors"], **data["colors"]}
        picks = {name: data.get(name) or parent.get(name) or allowed[0] for name, allowed in PICKS.items()}
        _check(data["id"], colors, picks, roles)
        out[data["id"]] = {"id": data["id"], "title": data["title"], "colors": colors, **picks}
    return out


def _check(name, colors, picks, roles):
    """Every colour is there and is one, every pick is one of those there are. ``ValueError`` says which is not."""
    if set(colors) != roles:
        raise ValueError(f"{name}: colours missing or unknown: {sorted(set(colors) ^ roles)}")
    for role, value in colors.items():
        if not (isinstance(value, str) and HEX.match(value)):
            raise ValueError(f"{name}: {role} is not a #RRGGBB colour")
    for pick, picked in picks.items():
        if picked not in PICKS[pick]:
            raise ValueError(f"{name}: {pick} is one of {', '.join(PICKS[pick])}")
