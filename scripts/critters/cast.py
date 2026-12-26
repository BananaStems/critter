#!/usr/bin/env python3
"""The cast: every critter's art and words (cast.json), rare markings, and which form a life takes."""
import json, os

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "cast.json"), encoding="utf-8") as f: CAST = json.load(f)
MARKS = ("Striped", "Spotted", "Pale", "Shadow")
_MARK = {"Striped": lambda c, x, y: "b" if c == "a" and (x + y * 2) % 7 < 2 else c,
         "Spotted": lambda c, x, y: "w" if c == "a" and ((x >> 1) * 7 + (y >> 1) * 5) % 11 == 0 else c,
         "Pale": lambda c, x, y: {"a": "w", "b": "a"}.get(c, c),
         "Shadow": lambda c, x, y: {"a": "b", "b": "c"}.get(c, c)}
# the big drawings' spots would leave three minis without one
_MINI = dict(_MARK, Spotted=lambda c, x, y: "w" if c == "a" and (x + 3 * y) % 5 == 2 else c)
_TEEN = {"Scout": "Periscrawl", "Maker": "Borer", "Keeper": "Bookworm"}
_ADULT = {("Scout", "Scout"): "Farseer", ("Maker", "Scout"): "Pathwright", ("Keeper", "Scout"): "Mapmoth",
          ("Maker", "Maker"): "Anvilhorn", ("Keeper", "Maker"): "Runesmith", ("Keeper", "Keeper"): "Vaultback"}
_TITAN = {"Scout": "Omenwing", "Maker": "Forgehulk", "Keeper": "Archivore"}
_MYTH = {"Scout": "Panoptyr", "Maker": "Worldwright", "Keeper": "Eonwyrm"}

def look(name: str, mark: str = "", mini: bool = False) -> list:
    g = CAST[name]["mini" if mini else "art"]
    if not mark or name == "Egg": return list(g)
    f = (_MINI if mini else _MARK)[mark]
    return ["".join(f(c, x, y) for x, c in enumerate(r)) for y, r in enumerate(g)]

def form(picks: list) -> str:
    if not picks: return "Nib"
    if len(picks) == 1: return _TEEN[picks[0]]
    if len(picks) == 2: return _ADULT[tuple(sorted(picks))]
    if len(picks) == 3 and len(set(picks)) == 3: return "Tricrown"
    top = max(reversed(picks), key=picks.count)  # a tie goes to the latest
    return (_TITAN if len(picks) == 3 else _MYTH)[top]
