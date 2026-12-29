"""The launcher's animal tanks, one letter per pixel: a, b, c, w are the critter's own (cast.json), l the air in it, k darker air, f faint plants behind,
r the rock, g moss and grass, s soil, p a pebble in it, t the text's colour, d dotted, ? the sign itself, and a dot is the empty screen. t counts pictures at 4 a second."""
import random

import cast

EGG = cast.look("Egg", mini=True)
HOP = (0, 1, 2, 3, 4, 3, 1, 0)


GRASS, ROCK = ("g....", "g..g.", "gg.gg"), ("..gg..", ".rrrg.", "rrrrrr")


def scene(w, h, seed):
    """A dry tank: soil with pebbles, moss, grass and a rock, and behind them faint ferns and vines. Nothing in it moves but the critter."""
    luck, soil = random.Random(seed), 2   # the critter stands in the upper row: above it, it would seem to float
    rows = [["k" if y < h // 3 and (x + y) % 2 and luck.random() < 1 - 3 * y / h else "l" for x in range(w)] for y in range(h)]
    for x in luck.sample(range(1, w - 1), w // 9 + 1):   # ferns
        for j in range(luck.randint(h // 4, h // 2)):
            for i in (-1, 0, 1) if j % 3 == 1 and 0 < x < w - 1 else (0,): rows[h - soil - 1 - j - abs(i)][x + i] = "f"
    for x in (0, 2, w - 3, w - 1):   # vines
        for j in range(luck.randint(2, h // 3)): rows[j][min(w - 1, x + j // 3 % 2)] = "f"
    rows[-1] = ["p" if luck.random() < .12 else "s" for _ in range(w)]
    rows[-2] = ["g" if luck.random() < .8 else "s" for _ in range(w)]
    for art, x in zip((GRASS, ROCK)[::-1 if seed % 2 else 1], (0, w - (5 if seed % 2 else 6))): laid(rows, art, h - soil - len(art), x)
    for row in (rows[0], rows[-1]): row[0] = row[-1] = "."
    return rows


def laid(rows, art, y, x):
    """The rows as text, with the art on them."""
    for j, line in enumerate(art, y):
        for i, c in enumerate(line, x):
            if c != ".": rows[j][i] = c
    return ["".join(row) for row in rows]


def framed(rows, w):
    """The chosen tank's outline. A small one has it above and below only: its sides are needed."""
    for row in (rows[0], rows[-1]): row[1:-1] = "t" * (w - 2)
    if w > 17:
        for row in rows[1:-1]: row[0] = row[-1] = "t"


def tank(mini, seed, t, chosen, resting, sign="", w=22, since=99):
    """18 rows of w (22 or 17) letters. since: pictures since it was chosen, for its hop."""
    egg, rest, t = mini == EGG, resting and not chosen, t + seed * 13
    room, high, up = w - 2 - len(mini[0]), max(0, 16 - len(mini) - bool(sign)), 0
    x, rows = room // 2, scene(w, 18, seed)
    if egg: x += {0: -1, 1: 1}.get(t % 24, 0)
    elif not rest and room > 1:
        x = t // 3 % (2 * room)
        if x >= room: x, mini = 2 * room - x, [row[::-1] for row in mini]
    if chosen and since < len(HOP): up = min(high, HOP[since])
    if not egg and (t % (16 if rest else 8) > (7 if rest else 3) or sign and len(mini) > 15):  # breathing out: one row less. A tall one holds it, clear of its sign
        cut = round(len(mini) * .7); mini = mini[:cut] + mini[cut + 1:]
    if chosen: framed(rows, w)
    rows = laid(rows, mini, 17 - up - len(mini), 1 + x)
    if sign: rows[0] = rows[0][:w - 3] + sign + rows[0][w - 2:]; rows[1] = rows[1][:w - 3] + "l" + rows[1][w - 2:]  # one character, over the two topmost rows
    return rows


def new(w, chosen):
    """The last tank: a plus sign in a dotted outline."""
    rows = [["d" if (a + b) % 4 < 2 and (a in (0, w - 1) or b in (0, 17)) else "." for a in range(w)] for b in range(18)]
    for row in (rows[0], rows[-1]): row[0] = row[-1] = "."
    if chosen: framed(rows, w)
    for b in range(5, 13):
        for a in range(w):
            u, v = abs(a - (w - 1) / 2), abs(b - 8.5)
            if u < 1.1 or v < 1.1 and u < 4: rows[b][a] = "t"
    return ["".join(row) for row in rows]


def portrait(name, art, t, w=38, h=36):
    """The critter in full detail in a tank of its own. It stands still, but for its blinking. name "": only the tank."""
    rows = scene(w, h, 2)
    if not name: return laid(rows, [], 0, 0)
    art = [list(row) for row in art]
    if t % 30 == 26:
        for x, y, wide, high, *fill in cast.CAST[name]["eyes"]:
            lid = "b" if fill == ["c"] else "c"
            for j in range(high): art[y + j][x:x + wide] = (lid if j == high // 2 and fill != ["."] else (fill or ["a"])[0]) * wide
    full = [j for j, row in enumerate(art) if set(row) != {"."}]
    left = min(i for row in art for i, c in enumerate(row) if c != "."); right = max(i for row in art for i, c in enumerate(row) if c != ".")
    art = [row[left:right + 1] for row in art[full[0]:full[-1] + 1]]
    return laid(rows, art, h - 1 - len(art), (w - len(art[0])) // 2)
