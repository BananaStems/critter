"""Key C: Life so far of the chosen project's critter, the Field guide and the Habitat. All of it comes from the live files (life.py); no diary is read here."""
import curses, os, textwrap, time
from concurrent.futures import ThreadPoolExecutor

import keep, life
from cast import CAST, look
from dash import state, tanks, ui

TITLES = ("Life so far", "Field guide", "Habitat")
FORMS = [name for name in CAST if name != "Egg"]
STEP = .35  # seconds between two pictures of a replay: more than three changes a second can harm


def date(ts): return time.strftime("%d/%m/%Y", time.localtime(ts))


def many(n, what): return f"{n} {what}{'s' * (n != 1)}"


def kind(name): return f"{name}, {ui.STAGES[CAST[name]['stage']]}" if name != "Egg" else name


def drawn(name, mark): return {"form": name, "art": look(name, mark), "mini": look(name, mark, mini=True)}


def critter(seen, gone=False):
    """What the pages show of a live file, or None when it makes no sense. gone: its project was deleted.
    An evolution that waits to be watched is left out, as long as somebody can still watch it."""
    try:
        name, mark, left = seen["name"], seen["mark"], seen["retired"]
        waiting = [] if left or gone else seen.get("moves") or []
        if waiting: name = waiting[0]["from"]
        events, hidden = [], [m["n"] for m in waiting]
        for e in seen["events"]:
            if e["n"] in hidden: continue
            mix = f"hard work {e['mix']['hard']}%, stamina used {e['mix']['stamina']}%" if "hard" in e["mix"] else ""   # a change from before luck decided has none
            what = "First finished task: " if e["n"] == 1 else "Biggest job: " if e["n"] == 2 else "Ordeal: "
            events.append({"date": date(e["ts"]), "old": drawn(e["from"], mark), "new": drawn(e["to"], mark),
                           "lines": [CAST[e["to"]]["why"], *["Since the change before: " + mix] * bool(mix), "Hatched on your first prompt." if e["n"] == 1 and not e["job"] else what + (e["job"] or "one that was not finished yet"), *["Trait: " + e["trait"]] * bool(e["trait"])]})
        traits = "Traits: " + ", ".join(seen["traits"]) + "." if seen["traits"] else ""
        family = f"{seen['gift']} comes from {seen['ancestor']}, its ancestor." if seen["gift"] else ""
        story = [("It lived in " if left and not gone else "Its project was deleted: " if gone else "") + seen["project"] + ".", f"{many(seen['age_days'], 'day')} old." + (f" Retired on {date(left['ts'])}" + (f", and passed on {left['gift']}." if left["gift"] else ".") if left else ""),
                 f"{many(seen['ordeals'], 'Ordeal')} and {many(seen['done'], 'finished task')}.",
                 traits, family]
        return {**drawn(name, mark), "events": events, "waiting": bool(waiting), "retired": date(left["ts"]) if left else "", "since": left["ts"] if left else 0, "traits": [str(t) for t in seen["traits"]],
                "head": f"{kind(name)}{', ' + mark if mark else ''}, {many(seen['age_days'], 'day')} old", "family": f"{traits} {family}".strip(), "story": [s for s in story if s], "key": seen["key"]}
    except Exception:  # a live file may hold anything
        return None


EGG = {**drawn("Egg", ""), "events": [], "waiting": False, "retired": "", "traits": [], "head": "Egg", "family": "", "key": ""}  # before a project's first opening


def write(win, y, x, width, lines, most, attr=None):
    """Lines of text, wrapped, in at most so many rows. Names of jobs and projects may hold anything. Returns the row after them."""
    rows = [row for text in lines for row in textwrap.wrap(ui.columns(text), width) or [""]][:max(0, most)]
    for y, row in enumerate(rows, y): ui.put(win, y, x, row, ui.C(ui.TEXT) if attr is None else attr)
    return y + bool(rows)


class Pages:
    def __init__(self, win, kit, name, still):
        self.win, self.kit, self.name, self.still, self.view, self.at, self.top, self.flips, self.next = win, kit, name, still, 0 if name else 1, [0, 0, 0], [0, 0, 0], 0, 0
        self.load()
        self.at[0] = max(0, len(self.me["events"]) - 1)

    def load(self):
        folders = state.list_projects(self.kit)
        with ThreadPoolExecutor() as pool: keys = dict(zip(folders, pool.map(lambda f: life.key(os.path.join(self.kit, "projects", f)), folders)))
        there = {key or name for name, key in keys.items()}  # a brain that cannot be read now: known by its name
        found = [(critter(seen, gone), gone) for seen in life.everyone() for gone in [there.isdisjoint((str(seen.get("key")), str(seen.get("project"))))]]
        self.met = {e["new"]["form"] for c, _ in found if c for e in c["events"]}
        self.home = sorted((c for c, gone in found if c and (c["retired"] or gone and c["events"])), key=lambda c: c["since"])
        self.key = keys.get(self.name, "")
        self.me = self.key and critter(life.live(self.key)) or EGG

    def count(self): return (len(self.me["events"]), len(FORMS), len(self.home))[self.view]

    def draw(self):
        win = self.win; ui.clear(win); rows, cols = win.getmaxyx()
        if not state.fits(cols, rows): ui.put(win, 0, 0, "Make the window bigger (80×24)"); return win.refresh()
        self.small, self.plain, self.t = cols < state.SMALL or rows < ui.ROWS, not curses.has_colors() or curses.COLORS < 256, 0 if self.still else int(time.monotonic() * 4)
        ui.box(win, 0, 0, cols, rows - 2, "CRITTERS"); x = 2
        for i, title in enumerate(TITLES):
            if i or self.name: ui.put(win, 1, x, f" {title} ", ui.block() if i == self.view else ui.C(ui.TEXT)); ui.HITS.append((1, x, 1, len(title) + 2, ("page", i))); x += len(title) + 3
        [self.show_life, self.show_guide, self.show_habitat][self.view](rows, cols)
        x = 2
        for key, text, on in (("←→", "Page", True), ("↑↓", "Choose", self.count() > 1), *((("ENTER", "Replay", self.count() > 0 and not self.plain), ("R", "Retire", self.can_retire())) if self.view == 0 else ()), ("Q", "Go back", True)): x = ui.cap(win, rows - 2, x, key, text, on) + 2
        win.refresh()

    def can_retire(self): return self.view == 0 and bool(self.me["key"]) and not self.me["retired"]

    def show_life(self, rows, cols):
        win, me, at, small = self.win, self.me, self.at[0], self.small; events, width = me["events"], 50 if small else cols - 46
        ui.put(win, 3, 2, ui.cut(self.name, width), ui.C(ui.TEXT) | curses.A_BOLD); ui.put(win, 4, 2, ui.cut(me["head"], width), ui.C(ui.QUIET))
        now = ("It is hatching. Open the project and watch." if me["form"] == "Egg" else "It is ready to change. Open the project and press Evolve.") if me["waiting"] else f"Retired on {me['retired']}. Opening the project brings it back." if me["retired"] else "" if events else "It has not changed yet."
        write(win, 5, 2, width, [now], 2)
        if small:
            for i, e in enumerate(events):
                ui.put(win, 7 + i, 2, f" {e['date']}  {kind(e['new']['form'])} ", ui.block() if i == at else ui.C(ui.TEXT)); ui.HITS.append((7 + i, 2, 1, width, i))
            if events: write(win, 13, 2, cols - 4, [ui.cut(s, cols - 4) for s in events[at]["lines"]], 5)
            write(win, 19, 2, cols - 4, [me["family"]] * bool(me["family"]), 2, ui.C(ui.QUIET))
        else:
            ui.put(win, 6, 2, ui.cut(me["family"], width), ui.C(ui.QUIET)); y = 8
            for i, e in enumerate(events):
                ui.put(win, y, 2, f" {e['date']}  {kind(e['new']['form'])} ", ui.block() if i == at else ui.C(ui.TEXT) | curses.A_BOLD); ui.HITS.append((y, 2, 1 + len(e["lines"]), width, i))
                y = write(win, y + 1, 5, width - 3, [ui.cut(s, width - 3) for s in e["lines"]], 4) + 1
        # The picture, with its name below: the old one and the new one in turn during a replay.
        seen = events[at]["old" if self.flips % 2 else "new"] if events else me
        if small: x, y, wide, art = cols - 25, 3, 22, tanks.tank(seen["mini"], 1, self.t, False, False)
        else: x, y, wide, art = cols - 41, 3, 38, tanks.portrait(seen["form"], seen["art"], self.t)
        if not self.plain: ui.pixels(win, y, x, art)
        y += len(art) // 2; ui.put(win, y, x, kind(seen["form"]), ui.C(ui.TEXT) | curses.A_BOLD)
        if not small: write(win, y + 1, x, wide, [CAST[seen["form"]]["text"]], 4, ui.C(ui.QUIET))

    def show_tanks(self, rows, cols, minis, names, count):
        """The tanks of the guide or the Habitat, or a list of names. Returns where the text about the chosen one goes: row, column, width, rows."""
        win, v, at, small = self.win, self.view, self.at[self.view], self.small
        across, down = (1, 9 if small else rows - 6) if self.plain else ((cols - 4) // 18, 1) if small else ((cols - 30) // 18, (rows - 5) // 10)
        row, last = at // across, (len(minis) - 1) // across; self.top[v] = max(row - down + 1, min(self.top[v], row, max(0, last - down + 1)))
        x = cols - 3 - len(count); ui.put(win, 1, x, count, ui.C(ui.QUIET)); ui.more(win, 1, x, self.top[v] + down <= last, self.top[v] > 0)
        for i in range(self.top[v] * across, min(len(minis), (self.top[v] + down) * across)):
            y, x, on, name = 3 + (i // across - self.top[v]) * (1 if self.plain else 10), 2 + i % across * 18, i == at, ui.cut(names[i], 15)
            if not self.plain: ui.pixels(win, y, x, tanks.tank(minis[i], i, self.t, on, False, "", 17)); ui.HITS.append((y, x, 10, 17, i))
            else: ui.HITS.append((y, x, 1, 17, i))
            ui.put(win, y + (0 if self.plain else 9), x + (0 if self.plain else (15 - len(name)) // 2), f" {name} ", ui.block() if on else ui.C(ui.TEXT))
        return (13, 2, cols - 4, rows - 15) if small else (3, cols - 28, 26, rows - 6)

    def about(self, place, head, lines, when=()):
        y, x, width, most = place; ui.put(self.win, y, x, ui.cut(head, width), ui.C(ui.TEXT) | curses.A_BOLD); write(self.win, y + 1, x, width, [*lines, *when] if self.small else [*(row for line in lines for row in (line, "")), *when], most - 1)

    def show_guide(self, rows, cols):
        name, form = FORMS[self.at[1]], lambda n: look(n, mini=True) if n in self.met else dark(look(n, mini=True))
        place = self.show_tanks(rows, cols, [form(n) for n in FORMS], [n if n in self.met else "???" for n in FORMS], f"Met {len(self.met)} of {len(FORMS)}")
        met = name in self.met
        self.about(place, kind(name) if met else "???", [CAST[name]["text"], CAST[name]["why"]] if met else ["Rumour: " + CAST[name]["rumour"]])

    def show_habitat(self, rows, cols):
        if not self.home: return write(self.win, 3, 2, cols - 4, ["Nobody lives here yet.", "When a project is finished, retire its critter with R on its page Life so far."], 6)
        place = self.show_tanks(rows, cols, [c["mini"] for c in self.home], [c["form"] for c in self.home], many(len(self.home), "critter"))
        c = self.home[self.at[2]]; when = [f"{e['date']} {e['new']['form']}" for e in c["events"]]
        self.about(place, c["head"].rsplit(", ", 1)[0], c["story"], [", ".join(when)] if self.small else when)

    def run(self):
        while True:
            self.draw(); self.win.timeout(50 if self.flips else 250); k = self.win.getch()
            if self.flips and time.monotonic() >= self.next: self.flips -= 1; self.next = time.monotonic() + STEP
            if k == -1: continue
            key = ui.pressed(k); key = key.lower() if isinstance(key, str) and len(key) == 1 else key; at, last = self.at[self.view], max(0, self.count() - 1)
            if key in ("q", "\x1b"): return
            if key in ("KEY_LEFT", "KEY_RIGHT"): key = "page", max(0 if self.name else 1, min(2, self.view + (1 if key == "KEY_RIGHT" else -1)))
            if isinstance(key, tuple): self.view, self.flips = key[1], 0
            elif isinstance(key, int) or key in ("KEY_UP", "KEY_DOWN"): self.at[self.view], self.flips = key if isinstance(key, int) else max(0, min(last, at + (1 if key == "KEY_DOWN" else -1))), 0
            elif key in ("\n", "\r", "KEY_ENTER") and self.view == 0 and self.count() and not self.plain: self.flips, self.next = (1, time.monotonic() + 2) if self.still else (5, time.monotonic() + STEP)
            elif key == "r" and self.can_retire() and retire(self.win, self.name, self.me, self.key):
                self.load(); self.view = 2; self.at[2] = next((i for i, c in enumerate(self.home) if c["key"] == self.key), 0)


def dark(mini): return ["".join("." if c == "." else "c" for c in row) for row in mini]


def retire(win, name, me, key):
    """Asks first, with the trait it passes on. True when it has retired."""
    traits, at, up = me["traits"], 0, time.monotonic()
    curses.flushinp(); win.timeout(250)
    while True:
        ui.clear(win); size = win.getmaxyx(); fits = state.fits(size[1], size[0])
        if fits:
            w = ui.centred(win); (top, left) = w.getbegyx()
            ui.put(w, 2, 2, ui.cut(f"Retire {me['form']} from {name}?", 76), ui.C(ui.TEXT) | curses.A_BOLD)
            y = write(w, 4, 2, 76, ["It moves to the Habitat and keeps its whole life. Opening this project again brings it back.", "",
                                    "Choose the trait that it passes on. A new project's egg inherits it:" if traits else "It has no trait to pass on yet."], 5) + 1
            for i, trait in enumerate(traits):
                ui.put(w, y + i, 4, f" {'►' if i == at else ' '} {ui.cut(trait, 60)} ", ui.block() if i == at else ui.C(ui.TEXT)); ui.HITS.append((top + y + i, left + 4, 1, 40, i))
            x = ui.cap(w, y + len(traits) + 2, ui.cap(w, y + len(traits) + 2, 2, "Y", "Retire it") + 5, "ESC", "Go back")
            if len(traits) > 1: ui.cap(w, y + len(traits) + 2, x + 5, "↑↓", "Choose")
        else: ui.put(win, 0, 0, "Make the window bigger (80×24)")
        win.refresh(); k = win.getch()
        if k == -1: continue
        press = ui.pressed(k)
        if k == curses.KEY_MOUSE and time.monotonic() - up < .5: continue  # a double click may still be going on
        if press in ("q", "Q", "\x1b"): return False
        if press in ("KEY_UP", "KEY_DOWN"): at = max(0, min(len(traits) - 1, at + (1 if press == "KEY_DOWN" else -1)))
        elif isinstance(press, int): at = press
        elif press in ("y", "Y") and fits: break
    held = None
    try:
        held = keep.lock(key)
        if not held: ui.notice(win, "Close the project first", "It is open in another window, where its critter is still at work."); return False
        life.retire(key, traits[at] if traits else "", time.time()); return True
    except OSError as e: ui.notice(win, "It could not retire", ui.shown(str(e))); return False
    finally:
        if held: held.close()


def pages(win, kit, name, still=False):
    """The pages for this project. name "": the guide and the Habitat only."""
    ui.wait(win, "Looking for your critters...")
    try: os.listdir(life.HOME)
    except FileNotFoundError: pass  # no project has been opened yet
    except OSError as e:
        ui.page(win, ["The critters cannot be shown", "", "critter cannot read their folder:", *textwrap.wrap(ui.shown(life.HOME), 76), "", ui.shown(e.strerror or "")[:76], "", "Your projects open as usual."]); return
    try: Pages(win, kit, name, still).run()
    finally: win.timeout(250)
