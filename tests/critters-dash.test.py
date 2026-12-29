"""The critters' pages in the launcher (key C): Life so far, Field guide, Habitat, and retiring. Usage: python3 tests/critters-dash.test.py [test names]
Runs the launcher on a copy of the scripts, as one-app.test.py does, with made-up diaries in a home of its own."""
import curses, os, re, shutil, subprocess, sys, time

from launcher_screen import ROOT, T, Critter, check, guard, results
sys.dont_write_bytecode = True; sys.path[:0] = [ROOT + "/scripts", ROOT + "/scripts/critters"]
import keep, life
from cast import CAST, MARKS, look
from dash import critters, ui

SMALL, LARGE = (24, 80), (40, 140)
RIGHT, LEFT, UP, DOWN = ("\x1bO" + c for c in "CDAB")
DAY0 = time.mktime((2026, 3, 2, 12, 0, 0, 0, 0, -1))
LINE = [("Egg", "Nib", "", {}, "Set up the shed", ""), ("Nib", "Bookworm", "Keeper", {"Scout": 20, "Maker": 10, "Keeper": 70}, "Sort the notes", ""), ("Bookworm", "Mapmoth", "Scout", {"hard": 100, "stamina": 0}, "Find the old map", "Enduring"),
        ("Mapmoth", "Omenwing", "Scout", {"hard": 60, "stamina": 45}, "", "Exacting"), ("Omenwing", "Panoptyr", "Scout", {"hard": 50, "stamina": 25}, "Chart the coast", "Stubborn")]


def evolved(n): return [{"k": "evolve", "ts": DAY0 + i * 10 * 86400, "n": i, "from": a, "to": b, "pick": pick, "mix": mix, "job": job, "trait": trait} for i, (a, b, pick, mix, job, trait) in enumerate(LINE[:n], 1)]


def raise_(w, name, n, mark="", heir=None, waiting=0, retired=None, deleted=False):
    """A project whose critter has changed n times, the last ones of them not yet watched. Returns its key."""
    life.HOME = w.d + "/home/Library/Application Support/critter/critters"; p = f"{w.kit}/projects/{name}"; os.makedirs(p + "/brain", exist_ok=True)
    git = lambda *a: subprocess.run(["git", "-C", p + "/brain", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.hooksPath=/dev/null", *a], capture_output=True, text=True, check=True).stdout
    git("init", "-q"); git("commit", "-q", "--allow-empty", "-m", name); key = life.key(p); records = [{"k": "hatch", "ts": DAY0, "line": "Loam", "mark": mark, "heir": heir}, *evolved(n)]
    if retired is not None: records.append({"k": "retire", "ts": DAY0 + 60 * 86400, "gift": retired})
    for r in records: life.add(key, r)
    life.save(key, {**life.view(records), "key": key, "project": name, "moves": [{f: e[f] for f in ("n", "from", "to")} for e in evolved(n)[n - waiting:]]})
    if deleted: shutil.rmtree(p)
    return key


def open_(name, before, size=LARGE, projects=("alpha", "beta"), key="c"):
    w = Critter(name, before=before, size=size, projects=projects); w.home(); w.type(key); w.shows("Field guide", "[Q] Go back"); return w


def click(w, y, x):
    if b"\x1b[?1006" in w._all: w.type(f"\x1b[<0;{x + 1};{y + 1}M\x1b[<0;{x + 1};{y + 1}m")
    else: os.write(w.fd, b"".join(b"\x1b[M" + bytes((b, 33 + x, 33 + y)) for b in (32, 35)))


def find(w, text): return next((y, l.index(text)) for y, l in enumerate(w.screen().split("\n")) if text in l)
def alive(w): return w.code is None and b"Traceback" not in w._all
def done(w): w.type("q"); back = w.shows("PRE-FLIGHT"); w.type("q"); return back and w.until(None) and w.code == 0 and b"Traceback" not in w._all


def life_(size=LARGE):
    heir = {"key": "x", "ts": 1, "gift": "Recalling", "name": "Borer", "mark": ""}
    w = open_(f"life-{size[1]}", lambda w: raise_(w, "alpha", 5, "Pale", heir), size)
    check(w.shows("Panoptyr, Myth, Pale", "Traits: Recalling, Enduring, Exacting, Stubborn.", "Recalling comes from Borer,") and "ancestor." in w.screen(), f"life, {size[1]} columns: the critter"); seen = ""
    dates = ["02/03/2026" if not i else time.strftime("%d/%m/%Y", time.localtime(DAY0 + i * 864000)) for i in range(1, 6)]
    for i in range(5): seen += w.screen(); w.type(UP); w.until("\0", .4)
    seen += w.screen(); lost = [t for t in [*dates, *(CAST[b]["why"] for _, b, *_ in LINE), "First finished task: Set up the shed", "Biggest job: Sort the notes", "Ordeal: Find the old map", "Ordeal: one that was not finished yet", "Trait: Exacting",
                                             "Since the change before: hard work 100%, stamina used 0%", "Since the change before: hard work 60%, stamina used 45%"] if t not in seen]
    check(lost == [], f"life: each evolution whole {lost}"); check("Egg, the" not in seen and "Keeper 70%" not in seen, "life: a change from before luck decided shows no numbers")
    w.type(DOWN * 5); w.until("\0", .6); w.type("\n"); label = lambda: re.findall(r"(Omenwing, Titan|Panoptyr, Myth)(?! *,)", "\n".join(l[-44 if size == LARGE else -26:] for l in w.screen().split("\n")))[-1:]
    got, end = [], time.time() + 4
    while time.time() < end:
        now = label()
        if now and (not got or got[-1][0] != now[0]): got.append((now[0], time.time()))
        w.until("\0", .02)
    names = [n for n, _ in got]; names = names[1:] if names[0].startswith("Pan") else names; gaps = [b - a for (_, a), (_, b) in zip(got, got[1:])]
    check(names == ["Omenwing, Titan", "Panoptyr, Myth"] * 3, f"life: ENTER shows old and new in turn, 6 changes, and ends on the new one {names}"); check(got[-1][1] - got[-len(names)][1] >= 5 / 3 - .1, f"life: at most 3 changes a second {[round(g, 2) for g in gaps]}")
    y, x = find(w, "Mapmoth, Adult"); click(w, y, x); w.until("\0", .4); check("Mapmoth, Adult" in "\n".join(l[-44 if size == LARGE else -26:] for l in w.screen().split("\n")), "life: a click chooses an evolution"); check(done(w), "life: Q goes back")


def small_window(): life_(SMALL)


def pictures():
    """Every form on the page, in both sizes: whole, and in a small window its mini."""
    class Win:
        def __init__(s, size): s.size = size
        def getmaxyx(s): return s.size
        def getbegyx(s): return 0, 0
        def addstr(s, *a): pass
        def erase(s): pass
        refresh = erase
    real = ui.C, ui.pixels, ui.block, curses.has_colors, getattr(curses, "COLORS", None); bad = []; drawn = []
    outline = lambda rows: {(y - a, x - b) for a, b in [(min(y for y, r in enumerate(rows) if "c" in r), min(r.index("c") for r in rows if "c" in r))] for y, r in enumerate(rows) for x, c in enumerate(r) if c == "c"}
    try:
        ui.C, ui.pixels, ui.block, curses.has_colors, curses.COLORS = lambda *a: 0, lambda win, y, x, rows: drawn.append((y, x, rows)), lambda: 0, lambda: True, 256
        for size in (SMALL, LARGE):
            p = critters.Pages.__new__(critters.Pages); p.win, p.name, p.still, p.view, p.top, p.flips, p.home = Win(size), "alpha", True, 0, [0, 0, 0], 0, []
            for name in critters.FORMS:
                for mark in ("", *MARKS):
                    d = critters.drawn(name, mark); p.me = {**critters.EGG, "events": [{"date": "", "old": d, "new": d, "lines": []}]}; p.at = [0, 0, 0]; drawn.clear(); p.draw(); y, x, rows = drawn[-1]
                    want = d["mini"] if size == SMALL else d["art"]; breath = round(len(want) * .7)
                    whole = [f for a in (want, want[:breath] + want[breath + 1:]) for f in (outline(a), outline([r[::-1] for r in a]))]
                    if outline(rows) not in whole and mark != "Shadow" or y + len(rows) // 2 > size[0] - 2 or x + len(rows[0]) > size[1] - 1: bad.append((name, mark, size))
    finally: ui.C, ui.pixels, ui.block, curses.has_colors, curses.COLORS = real
    check(bad == [], f"small_window: every picture whole {bad[:3]}")
    dark = critters.dark(look("Eonwyrm", mini=True)); check(len({c for r in dark for c in r} - {"."}) == 1 and [[c == "." for c in r] for r in dark] == [[c == "." for c in r] for r in look("Eonwyrm", mini=True)], "guide: a form not met has one tone and its own outline")


def guide():
    for size in (LARGE, SMALL):
        w = open_(f"guide-{size[1]}", lambda w: (raise_(w, "alpha", 3), raise_(w, "beta", 4, waiting=1)), size); w.type(RIGHT)
        check(w.shows(f"Met 3 of {len(critters.FORMS)}", "Nib, Baby", CAST["Nib"]["text"][:20]), f"guide, {size[1]} columns"); seen, sees = "", []
        def tells(name):
            text = w.screen(); flat = re.sub(r"[║\s]+", " ", "\n".join(l[-31:] if size == LARGE else l for l in text.split("\n"))); want = CAST[name]
            return text, f"{name}, " in flat and want["why"] in flat if name in ("Nib", "Bookworm", "Mapmoth") else "???" in flat and "Rumour: " + want["rumour"] in flat
        for name in critters.FORMS:
            end = time.time() + 2
            while not (told := tells(name))[1] and time.time() < end: w.until("\0", .03)
            seen += told[0]
            if not told[1]: sees.append(name)
            w.type(DOWN)
        check(sees == [], f"guide: every form's words {sees}"); names = [n for n in critters.FORMS if n in seen]; check(names == ["Nib", "Bookworm", "Mapmoth"], f"guide: no name of a form not met, nor of one that waits to be watched {names}"); check(done(w), "guide: Q goes back")
    w = open_("strange", lambda w: raise_(w, "alpha", 4, waiting=1)); check(w.shows("It is ready to change. Open the project and press Evolve.", "Mapmoth, Adult") and "Omenwing" not in w.screen(), "guide: Life so far does not give it away either"); done(w)


def habitat():
    heir = {"key": "x", "ts": 1, "gift": "Recalling", "name": "Borer", "mark": ""}
    def before(w): raise_(w, "alpha", 3, "Pale", heir, retired="Enduring"); raise_(w, "beta", 5, retired="", deleted=True); raise_(w, "gone", 2, deleted=True, waiting=1); raise_(w, "egg", 0, deleted=True); raise_(w, "here", 1); time.sleep(1.1); raise_(w, "gone", 0)  # made anew: git counts in whole seconds
    for size in (LARGE, SMALL):
        w = open_(f"habitat-{size[1]}", before, size); w.type(RIGHT * 3); check(w.shows("3 critters", "Panoptyr", "Bookworm", "Mapmoth"), f"habitat, {size[1]} columns: the retired, and the one whose project was deleted"); seen = []
        for _ in range(3): seen.append(re.sub(r"[║\s]+", " ", "\n".join(l[-31:] if size == LARGE else l for l in w.screen().split("\n")))); w.type(DOWN); w.until("\0", .4)
        find_ = lambda text: next((s for s in seen if text in s), "")
        a, b, c = find_("Mapmoth, Adult, Pale"), find_("Panoptyr, Myth"), find_("Bookworm, Teen"); day = lambda n: time.strftime("%d/%m/%Y", time.localtime(DAY0 + n * 86400))
        check(all(t in a for t in ("It lived in alpha.", "60 days old.", "Traits: Recalling, Enduring.", "Recalling comes from Borer, its ancestor.", f"Retired on {day(60)}, and passed on Enduring.", *(f"{day(n)} {name}" for n, name in ((10, "Nib"), (20, "Bookworm"), (30, "Mapmoth"))))), f"habitat: a life story {a}")
        check("Its project was deleted: beta." in b and f"{day(50)} Panoptyr" in b and "passed on" not in b and "Its project was deleted: gone." in c and "Retired" not in c, f"habitat: it says when its project was deleted {b} {c}"); check(done(w), "habitat: Q goes back")
    w = open_("empty", None); w.type(RIGHT * 2); check(w.shows("Nobody lives here yet."), "habitat: empty"); done(w)


def retire():
    w = open_("retire", lambda w: raise_(w, "alpha", 4)); w.type("r"); check(w.shows("Retire Omenwing from alpha?", "► Enduring", "Exacting", "[Y] Retire it"), "retire: asks, with its traits"); k = life._keys(".jsonl")[0]
    w.type("\n "); w.until("\0", .4); w.type("\x1b"); w.shows("Life so far", "[R] Retire"); w.until("\0", .3); check(not life.live(k)["retired"], "retire: ENTER and ESC do not")
    w.type("r"); w.shows("[Y] Retire it"); w.type(DOWN + "y"); check(w.shows("1 critter ", "and passed on", " Exacting.") and life.live(k)["retired"]["gift"] == "Exacting", "retire: then it is in the Habitat")
    w.type(LEFT * 2); check(w.shows("Retired on", "Opening the project brings it back."), "retire: and its page says so"); w.type("r"); w.until("\0", .4); check("Retire Omenwing" not in w.screen(), "retire: once"); w.type("q"); w.shows("PRE-FLIGHT")
    w.type("n"); w.shows("New project name"); w.type("gamma\n"); w.shows("Folder with"); w.type("\n"); w.shows("PRE-FLIGHT", " gamma "); new = [life.live(x) for x in life._keys(".live.json") if x != k]
    check([(c["name"], c["project"], c["gift"], c["ancestor"], c["traits"]) for c in new] == [("Egg", "gamma", "Exacting", "Omenwing", ["Exacting"])], "retire: the next new project has its gift"); w.type("c"); check(w.shows("Exacting comes from Omenwing, its ancestor."), "retire: and says from whom"); check(done(w), "retire: the end")
    w = open_("retire-click", lambda w: raise_(w, "alpha", 4)); click(w, *find(w, "[R]")); w.shows("[Y] Retire it"); time.sleep(.6); click(w, *find(w, "Exacting")); w.until("\0", .4); check("► Exacting" in w.screen(), "retire: a click chooses the trait")
    click(w, *find(w, "[Y]")); check(w.shows("and passed on", " Exacting."), "retire: by click"); click(w, *find(w, "Life so far")); check(w.shows("Opening the project brings it back."), "each page by click"); click(w, *find(w, "[Q]")); check(w.shows("PRE-FLIGHT"), "Q by click"); w.type("q"); w.until(None)


def retire_without_traits():
    w = open_("no-traits", lambda w: raise_(w, "alpha", 2)); w.type("r"); check(w.shows("It has no trait to pass on yet."), "retire_without_traits"); w.type(DOWN + "y"); check(w.shows("1 critter ", "Bookworm") and "passed on" not in w.screen() and life.live(life._keys(".jsonl")[0])["retired"]["gift"] == "", "retire_without_traits: nothing passed on"); check(done(w), "and Q")


def retire_while_open():
    w = open_("open", lambda w: raise_(w, "alpha", 4)); k = life._keys(".jsonl")[0]; held = keep.lock(k); was = open(f"{life.HOME}/{k}.jsonl").read(); w.type("r"); w.shows("[Y] Retire it"); w.type("y")
    check(w.shows("Close the project first") and open(f"{life.HOME}/{k}.jsonl").read() == was and not life.live(k)["retired"], "retire_while_open: nothing changes"); held.close(); w.type("\n"); w.shows("Life so far"); check(done(w), "retire_while_open: and back")


def new_project_hatches():
    w = Critter("hatches", size=LARGE); w.home(); life.HOME = w.d + "/home/Library/Application Support/critter/critters"; w.type("n"); w.shows("New project name"); w.type("gamma\n"); w.shows("Folder with"); w.type("\n"); w.shows("PRE-FLIGHT", " gamma ")
    seen = life.everyone(); check([(c["name"], c["project"], c["key"]) for c in seen] == [("Egg", "gamma", life.key(w.kit + "/projects/gamma"))], "new_project_hatches: an Egg of its own at once"); w.type("q"); w.until(None)


def not_opened_yet():
    def before(w): raise_(w, "alpha", 0); shutil.rmtree(life.HOME)
    w = open_("not-opened", before); check(w.shows("alpha", "Egg", "It has not changed yet."), "not_opened_yet: an Egg"); w.type("r\n"); w.until("\0", .5); check(alive(w) and "Retire Egg" not in w.screen(), "not_opened_yet: R does nothing"); check(done(w) and not os.path.exists(life.HOME), "not_opened_yet: nothing is written")


def broken():
    w = open_("unreadable", lambda w: (raise_(w, "alpha", 3), os.chmod(life.HOME, 0)), key=""); w.type("c"); check(w.shows("The critters cannot be shown", "[Q] Go back"), "broken: a page that says so")
    check(done(w), "broken: Q goes back"); os.chmod(life.HOME, 0o700)
    def before(w):
        raise_(w, "alpha", 3); raise_(w, "beta", 3, retired=""); k = life.key(w.kit + "/projects/alpha")
        for i, seen in enumerate(({**life.live(k), "mark": "Red"}, {**life.live(k), "events": [{"n": 1}]}, {**life.live(k), "retired": {"ts": "x"}}, {"key": [], "project": {}}, {**life.live(k), "moves": 3})): life.save(f"bad{i}", seen)
        life.save(k, {"name": "Nib", "events": 7})
    w = open_("damaged", before); check(w.shows("Egg"), "broken: a live file without sense is an Egg"); w.type(RIGHT); check(w.shows(f"Met 3 of {len(critters.FORMS)}"), "broken: the others count"); w.type(RIGHT); check(w.shows("1 critter "), "broken: and live in the Habitat"); check(done(w), "broken: the end")
    w = open_("hostile", lambda w: (raise_(w, "alpha", 1), life.save(life.key(w.kit + "/projects/alpha"), {**life.live(life.key(w.kit + "/projects/alpha")), "events": [{**evolved(1)[0], "job": "a\x1b]0;x\x07\u202eb" + "y" * 300}]}))); check(w.shows("First finished task: a?]0;x??b") and "\u202e" not in w.screen(), "broken: a job's name moves nothing"); done(w)


def eight_colours():
    for term in ("xterm", "vt100"):
        for size in (SMALL, LARGE):
            w = Critter(f"plain-{term}-{size[1]}", before=lambda w: (w.env.update(TERM=term), raise_(w, "alpha", 5), raise_(w, "beta", 3, retired="Enduring")), size=size); w.home(); w.type("c"); ok = w.shows("Panoptyr, Myth", CAST["Panoptyr"]["why"]); w.type("\n"); w.until("\0", .4)
            w.type(RIGHT + DOWN); ok = ok and w.shows(f"Met 5 of {len(critters.FORMS)}", "???", "Rumour: "); w.type(RIGHT); ok = ok and w.shows("1 critter ", "and passed on", " Enduring."); check(ok and "▄" not in w.screen(), f"eight_colours: {term}, {size[1]} columns"); w.type(LEFT * 2 + "r"); check(w.shows("► Enduring"), "the same keys"); w.type("\x1b"); w.shows("Life so far"); w.until("\0", .3); check(done(w), "no exception")


def no_project():
    w = open_("no-project", lambda w: raise_(w, "beta", 3, retired="", deleted=True), projects=("beta",), key=RIGHT + "c"); check(w.shows(f"Met 3 of {len(critters.FORMS)}") and "Life so far" not in w.screen(), "no_project: the guide first")
    w.type("r\n" + LEFT * 3); w.until("\0", .4); check(f"Met 3 of {len(critters.FORMS)}" in w.screen() and "Retire" not in w.screen(), "no_project: no R, and no page before it"); w.type(RIGHT); check(w.shows("1 critter "), "no_project: the Habitat"); w.type("r\n"); w.until("\0", .4); check(done(w), "no_project: no exception")


def resized():
    w = open_("resized", lambda w: raise_(w, "alpha", 5)); w.size(20); check(w.shows("Make the window bigger"), "a window that is too small says so"); w.type("r"); w.until("\0", .4); w.type("y"); w.until("\0", .4); check(not life.live(life._keys(".jsonl")[0])["retired"], "no yes to a page that cannot be read"); w.type("\x1b"); w.size(24); check(w.shows("Panoptyr, Myth", "[Q] Go back"), "and comes back"); done(w)


def life_page(): life_()


def hatched():
    def before(w): k = raise_(w, "alpha", 1); life.save(k, {**life.live(k), "events": [{**evolved(1)[0], "job": ""}]})
    w = open_("by-prompt", before); check(w.shows("Hatched on your first prompt.") and "First finished task" not in w.screen(), "hatched: a prompt hatched the egg, and the page says so"); done(w)
    for n, name, says in ((1, "egg", "It is hatching. Open the project and watch."), (2, "nib", "It is ready to change. Open the project and press Evolve.")):
        w = open_(f"waiting-{name}", lambda w: raise_(w, "alpha", n, waiting=1)); check(w.shows(says), f"hatched: a waiting {name}"); done(w)


tests = {"life": life_page, "hatched": hatched, "small_window": small_window, **{t.__name__: t for t in (pictures, guide, habitat, retire, retire_without_traits, retire_while_open, new_project_hatches, not_opened_yet, broken, eight_colours, no_project, resized)}}
try:
    for name, t in tests.items():
        if not sys.argv[1:] or name in sys.argv[1:]: guard(t)
finally: shutil.rmtree(T, ignore_errors=True)
print("all passed" if results and all(results) else "FAILED", flush=True)
os._exit(0 if results and all(results) else 1)
