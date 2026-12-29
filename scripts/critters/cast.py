#!/usr/bin/env python3
"""The cast: every critter's art and words (cast.json, and secrets.txt, packed so that nobody reads it by accident), rare markings, and which form a life takes."""
import base64, json, os, zlib

_HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(_HERE, "cast.json"), encoding="utf-8") as f: CAST = json.load(f)
with open(os.path.join(_HERE, "secrets.txt")) as f: _hidden = json.loads(zlib.decompress(base64.b64decode(f.read())))   # packed, so that nobody reads them by accident
SECRETS = tuple(_hidden); CAST |= _hidden
MARKS = ("Striped", "Spotted", "Pale", "Shadow")
_MARK = {"Striped": lambda c, x, y: "b" if c == "a" and (x + y * 2) % 7 < 2 else c,
         "Spotted": lambda c, x, y: "w" if c == "a" and ((x >> 1) * 7 + (y >> 1) * 5) % 11 == 0 else c,
         "Pale": lambda c, x, y: {"a": "w", "b": "a"}.get(c, c),
         "Shadow": lambda c, x, y: {"a": "b", "b": "c"}.get(c, c)}
# the big drawings' spots would leave three minis without one
_MINI = dict(_MARK, Spotted=lambda c, x, y: "w" if c == "a" and (x + 3 * y) % 5 == 2 else c)
_FORMS = {(c["line"], c["stage"], *c["draws"]): name for name, c in CAST.items() if c["stage"] and name not in SECRETS}
LINES = tuple(c["line"] for c in CAST.values() if c["stage"] == 1)

def look(name: str, mark: str = "", mini: bool = False) -> list:
    g = CAST[name]["mini" if mini else "art"]
    if not mark or name == "Egg": return list(g)
    f = (_MINI if mini else _MARK)[mark]
    return ["".join(f(c, x, y) for x, c in enumerate(r)) for y, r in enumerate(g)]

def form(picks: list, line: str = "Loam", outlasted: bool = False):
    """The form of this line for these draws, None while it is not drawn yet. outlasted: at least one of its Ordeals was, and such a Myth is of no line."""
    n = len(picks) + 1
    draws = [max(reversed(picks), key=picks.count)] if n == 5 or n == 4 and len(set(picks)) < 3 else sorted(picks)  # a tie goes to the latest
    return _FORMS.get(("" if n == 5 and outlasted else line, n, *draws))
