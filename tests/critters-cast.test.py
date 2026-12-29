#!/usr/bin/env python3
import itertools, os, re, sys
sys.dont_write_bytecode = True
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "critters"))
from cast import CAST, LINES, MARKS, SECRETS, look, form

HEIGHTS = [(13, 13), (13, 17), (18, 22), (22, 27), (29, 30), (32, 33)]
GROWN = [n for n in CAST if n != "Egg"]
STAGE = lambda s: [n for n in CAST if CAST[n]["stage"] == s]
HABITS = ("Scout", "Maker", "Keeper")

def complete():
    assert len(CAST) == 146 and len(GROWN) == 145
    for n, c in CAST.items():
        assert len(c["art"]) == 44 and all(len(r) == 44 and set(r) <= set(".abcw") for r in c["art"]), n
        assert all(len(e) >= 4 for e in c["eyes"]), n
        if n != "Egg": assert c["text"] and c["why"] and c["rumour"], n
        assert not any(re.search(r"\([lrtb]\)", c.get(k, "")) for k in ("text", "why", "rumour")), n   # a column of the roster, out of place
    assert not {"Tuskmaster", "Oaktopus", "Voltergeist"} & set(CAST) and [(CAST[n]["stage"], CAST[n]["line"]) for n in ("Tusktonic", "Eightcorn", "Ampparition")] == [(3, "Frost"), (5, "Thorn"), (5, "Static")]

def heights():
    for n, c in CAST.items():
        lo, hi = HEIGHTS[c["stage"]]
        assert lo <= sum(set(r) != {"."} for r in c["art"]) <= hi, (n, sum(set(r) != {"."} for r in c["art"]))

def minis():
    for n, c in CAST.items():
        g = c["mini"]
        assert len(g) <= 16 and len({len(r) for r in g}) == 1 and len(g[0]) <= 16 and set("".join(g)) <= set(".abcw"), n
    side = lambda n: max(len(CAST[n]["mini"]), len(CAST[n]["mini"][0]))
    for s in range(5): assert max(map(side, STAGE(s))) <= min(map(side, STAGE(s + 1))), s

def mini_marks():
    assert MARKS == ("Striped", "Spotted", "Pale", "Shadow")
    for m in MARKS:
        assert look("Egg", m, True) == CAST["Egg"]["mini"] and look("Egg", m) == CAST["Egg"]["art"]
        for n in GROWN:
            old, new = "".join(CAST[n]["mini"]), "".join(look(n, m, True))
            assert sum(a != b for a, b in zip(old, new)) >= 4, (n, m)
            assert all(b == "c" for a, b in zip(old, new) if a == "c"), (n, m)

def closed():
    bad = []
    for n in CAST:
        for m in ("",) + MARKS:
            for mini in (False, True):
                g = look(n, m, mini)
                at = lambda x, y: g[y][x] if 0 <= y < len(g) and 0 <= x < len(g[y]) else "."
                bad += [(n, m, mini, x, y) for y, r in enumerate(g) for x, p in enumerate(r)
                        if p in "abw" and "." in (at(x - 1, y), at(x + 1, y), at(x, y - 1), at(x, y + 1))]
    assert not bad, bad[:20]

def every_route():
    seen = set()
    for line in LINES:
        for k in range(5):
            for p in itertools.product(HABITS, repeat=k):
                for outlasted in (False, True):
                    n = form(list(p), line, outlasted); seen.add(n)
                    assert (CAST[n]["stage"], CAST[n]["line"]) == (k + 1, "" if k == 4 and outlasted else line), (line, p, n)
    assert form([]) == "Nib" and seen == set(GROWN) - set(SECRETS) and len(SECRETS) == 6

def order_free():
    assert form(["Scout", "Maker"]) == form(["Maker", "Scout"]) == "Pathwright"

def balanced():
    for p in itertools.permutations(HABITS): assert form(list(p)) == "Tricrown"

def tie_to_latest():
    assert form(["Scout", "Scout", "Maker", "Maker"]) == "Worldwright"

failed = 0
for t in (complete, heights, minis, mini_marks, closed, every_route, order_free, balanced, tie_to_latest):
    try: t(); print("ok   " + t.__name__)
    except AssertionError as e: failed += 1; print("FAIL " + t.__name__, e)
print("%d failed" % failed if failed else "all passed")
sys.exit(1 if failed else 0)
