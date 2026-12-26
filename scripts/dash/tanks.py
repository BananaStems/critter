"""The launcher's aquariums, one letter per pixel: a, b, c, w are the critter's own (cast.json), l water, g its surface, gravel and plants,
t the text's colour, d dotted, ? the sign itself, and a dot is the empty screen. t counts pictures at 4 a second."""
import math

import cast

EGG = cast.look("Egg", mini=True)
HOP = (0, 1, 2, 3, 4, 3, 1, 0)


def water(w, h, seed, t):
    """A surface that moves, gravel, swaying plants and a bubble."""
    rows = [["l"] * w for _ in range(h)]
    rows[0] = ["g" if (i + t // 2 + seed) % 6 < 3 else "l" for i in range(w)]
    rows[-1] = ["g"] * w
    for row in (rows[0], rows[-1]): row[0] = row[-1] = "."
    bubble = (t + seed * 9) % 40
    if bubble < h - 3: rows[h - 3 - bubble][(seed * 5 + 3 + bubble // 4 % 2) % (w - 4) + 2] = "g"
    tall = 4 + seed % 3
    for at, high in ((2, tall + 6), (4, tall + 2), (w - 4, tall + 4)) if h > 20 else ((1 if seed % 2 else w - 2, tall),):
        for j in range(h - 1 - high, h - 1): rows[j][at + (0 if (j + t // 4 + seed) % 4 < 2 else 1 if at < w / 2 else -1)] = "g"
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
    room, high, up = w - 2 - len(mini[0]), 16 - len(mini) - bool(sign), 0
    x, rows = room // 2, water(w, 18, seed, t - seed * 13)
    if egg: x += {0: -1, 1: 1}.get(t % 24, 0)
    elif not rest:
        up = max(0, min(high, round(1 + math.sin(t / 7) * 1.4)))
        if room > 1:
            x = t // 3 % (2 * room)
            if x >= room: x, mini = 2 * room - x, [row[::-1] for row in mini]
    if chosen and since < len(HOP): up = min(high, HOP[since])
    if not egg and t % (16 if rest else 8) > (7 if rest else 3):  # breathing out: one row less
        cut = round(len(mini) * .7); mini = mini[:cut] + mini[cut + 1:]
    if chosen: framed(rows, w)
    rows = laid(rows, mini, 17 - up - len(mini), 1 + x)
    if sign: rows[0] = rows[0][:w - 3] + sign + rows[0][w - 2:]  # one character, over the two topmost rows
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
    """The critter in full detail in a tank of its own. It stands still, but for its blinking. name "": only the water."""
    rows = water(w, h, 1, t)
    if not name: return laid(rows, [], 0, 0)
    art = [list(row) for row in art]
    if t % 30 == 26:
        for x, y, wide, high, *fill in cast.CAST[name]["eyes"]:
            lid = "b" if fill == ["c"] else "c"
            for j in range(high): art[y + j][x:x + wide] = (lid if j == high // 2 else (fill or ["a"])[0]) * wide
    full = [j for j, row in enumerate(art) if set(row) != {"."}]
    left = min(i for row in art for i, c in enumerate(row) if c != "."); right = max(i for row in art for i, c in enumerate(row) if c != ".")
    art = [row[left:right + 1] for row in art[full[0]:full[-1] + 1]]
    return laid(rows, art, h - 1 - len(art), (w - len(art[0])) // 2)
