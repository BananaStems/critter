"""The launcher's look: tanks, layout, keys, clicks, switches and what it says of a project. Usage: python3 tests/launcher.test.py [test names]
Runs the launcher on a copy of the scripts, as one-app.test.py does."""
import json, os, re, shutil, sqlite3, subprocess, sys, textwrap, threading, time

from launcher_screen import ROOT, T, Critter, check, guard, results
sys.path[:0] = [ROOT + "/scripts", ROOT + "/scripts/critters"]; sys.dont_write_bytecode = True
from dash import art, state, tanks, ui
import cast

SMALL, LARGE = (24, 80), (40, 140)
RIGHT, LEFT, UP, DOWN = ("\x1bO" + c for c in "CDAB")
KEYS = dict(zip((RIGHT, LEFT, UP, DOWN), ("KEY_RIGHT", "KEY_LEFT", "KEY_UP", "KEY_DOWN")))


def folk(w): return w.d + "/home/Library/Application Support/critter/critters"


def raise_(project, hours=0, chats=0, goal="", **seen):
    """A project with a brain, a critter and chats, to do before the launcher starts."""
    def do(w):
        p = f"{w.kit}/projects/{project}"; os.makedirs(p + "/brain"); os.makedirs(folk(w), exist_ok=True)
        open(p + "/brain/INDEX.md", "w").write(f"# Brain\n\n## Goal\n- {goal}\n")
        git = lambda *a: subprocess.run(["git", "-C", p + "/brain", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.hooksPath=/dev/null", *a], capture_output=True, text=True, check=True).stdout
        git("init", "-q"); git("add", "-A"); git("commit", "-qm", project)
        with open(f"{folk(w)}/{git('rev-parse', 'HEAD')[:12]}.live.json", "w") as f: json.dump({"name": "Egg", "mark": "", **seen}, f)
        if chats:
            os.makedirs(p + "/.sessions/data/opencode"); db = sqlite3.connect(p + "/.sessions/data/opencode/opencode.db"); db.execute("CREATE TABLE session_v2 (id, parent_id, time_updated, time_archived)"); db.execute("CREATE TABLE session_message (session_id, type)")
            db.executemany("INSERT INTO session_v2 VALUES (?, NULL, ?, NULL)", [(i, int((time.time() - (hours + i) * 3600) * 1000)) for i in range(chats)]); db.executemany("INSERT INTO session_message VALUES (?, 'user')", [(i,) for i in range(chats)]); db.commit(); db.close()
    return do


def find(w, text):
    for y, line in enumerate(w.screen().split("\n")):
        if text in line: return y, line.index(text)
    raise AssertionError(f"{text} is not on the screen")


def click(w, y, x, button=0, end=True):
    """A press at that place, and its release, in the form the launcher asked for."""
    if b"\x1b[?1006" in w._all: w.type(f"\x1b[<{button};{x + 1};{y + 1}M" + f"\x1b[<{button};{x + 1};{y + 1}m" * end)
    else: os.write(w.fd, b"".join(b"\x1b[M" + bytes((32 + b, 33 + x, 33 + y)) for b in (button, 3)[:1 + end]))


def left(w): return w.cols - (24 if w.cols < 120 else 42)
def side(w): return "\n".join(l[left(w) + 2:-1].rstrip() for l in w.screen().split("\n"))
def quit_(w): w.type("q"); return w.until(None) and w.code == 0


def tanks_whole():
    def outline(rows):
        at = [(y, x) for y, r in enumerate(rows) for x, c in enumerate(r) if c == "c"]; top, side = min(y for y, _ in at), min(x for _, x in at)
        return frozenset((y - top, x - side) for y, x in at)
    bad, still, sunk = [], [], []
    for name in cast.CAST:
        mini = cast.look(name, mini=True); n = round(len(mini) * .7); forms = [mini, mini[:n] + mini[n + 1:]]
        whole = {outline(f) for f in forms + [[r[::-1] for r in f] for f in forms]}
        for w in (17, 22):
            for chosen, resting, sign in ((0, 0, ""), (1, 0, ""), (0, 1, ""), (1, 1, ""), (0, 0, "?"), (1, 0, "?")):
                if sign and cast.CAST[name]["stage"] == 5: continue  # nothing comes after a Myth
                for t in range(200):
                    rows = tanks.tank(mini, 3, t, chosen, resting, sign, w, t % 12)
                    if len(rows) != 18 or {len(r) for r in rows} != {w} or outline(rows) not in whole or ("?" in "".join(rows)) != bool(sign) or sign and any(c in "abcw" for c in rows[1]): bad.append((name, w, chosen, resting, t))
                    if (not chosen or t % 12 in (0, 7)) and "c" not in rows[16]: still.append((name, w, t))  # it stands on the soil, but for its hop
                    if "c" in rows[17]: sunk.append((name, w, sign, t))
        for t in range(60):
            rows = tanks.portrait(name, cast.look(name), t); c = "".join(rows).count("c")
            if len(rows) != 36 or {len(r) for r in rows} != {38} or (c != "".join(cast.look(name)).count("c") if t % 30 != 26 else not c): bad.append((name, "in detail", t))
    check(bad == [], f"tanks_whole: every critter whole in every picture {bad[:3]}"); check(still == [], f"rests: on the bottom {still[:3]}"); check(sunk == [], f"rests: never into the soil {sunk[:3]}")
    check(all(tanks.portrait("", [], 0) == tanks.portrait("", [], t) for t in range(60)), "dry: nothing in a tank moves but the critter")
    eyes = [n for n, c in cast.CAST.items() if c["eyes"] and tanks.portrait(n, cast.look(n), 26)[2:35] == tanks.portrait(n, cast.look(n), 25)[2:35]]
    check(eyes == [] and all(len(tanks.new(w, on)) == 18 and {len(r) for r in tanks.new(w, on)} == {w} for w in (17, 22) for on in (0, 1)), "they blink, and the last tank has its size")
    check(set("".join(art.LOGO)) == {"t", "."} and "c" not in "".join(tanks.new(22, True)), "logo, plus sign and frame take the text's colour")


def layout():
    check([state.grid(*a) for a in ((80, 24), (140, 40), (140, 51), (200, 40), (119, 40))] == [(3, 2), (4, 3), (4, 4), (4, 3), (4, 3)], "layout: tanks across and down")
    every = [f"p{i:02}" for i in range(17)] + ["a-very-long-name-for-a-small-project", "q\u6f22\u5b57\u6f22\u5b57\u6f22\u5b57\u6f22\u5b57\u6f22\u5b57\u6f22\u5b57", "z"]
    def one(n, size):
        names = sorted(every[-n:]) if n else []; w = Critter(f"layout-{n}-{size[1]}", size=size, projects=names); lost, crossed = [], []
        w.home(); more = "more" in w.screen(); room = state.grid(size[1], size[0])
        for i, name in enumerate(names + ["New project"]):
            wide = 15 if size == SMALL else 20; want = ui.cut(name, wide).replace("\0", "")
            if not w.shows(f" {want} ", secs=4): lost.append(name)
            if name[:10] not in side(w): lost.append(f"{name} at the right")
            for l in w.screen().split("\n")[1:-1]:
                at = 0; cells = []
                for c in l: cells += [c] + [""] * (ui.columns(c)[1:] == "\0")
                if len(cells) != w.cols or [cells[k] for k in (0, left(w) - 1, left(w), w.cols - 1)] != ["║"] * 4: crossed.append(l)
            w.type(RIGHT); time.sleep(.05); w.until("\0", .1)
        check(lost == [] and crossed == [] and w.code is None, f"layout: {n} projects at {size[1]} columns: {lost[:2]} {crossed[:1]}")
        check(more == (n + 1 > room[0] * room[1]) and ("▼" not in w.screen()) and ("▲ more" in w.screen()) == more, f"layout: {n} projects, more above and below")
        check(f"{n} project{'s' * (n != 1)} " in w.screen() and quit_(w), "layout: their number")
    jobs = [threading.Thread(target=guard, args=(lambda n=n, size=size: one(n, size),)) for n in (0, 1, 3, 12, 20) for size in (SMALL, LARGE)]
    for j in jobs: j.start()
    for j in jobs: j.join()


def cuts():
    bad = [(w, n) for n in range(1, 12) for start in ("", "a") for w in range(4, 24) for t in [ui.cut(start + "\u6771" * n, w)] if sum(2 if c == "\u6771" else c != "\0" for c in t) > w or len(t) > w]
    check(bad == [], f"cuts: a name of wide letters fits its columns {bad[:3]}")


def arrows():
    st = state.State([f"p{i}" for i in range(9)]); st.across = 4
    def go(*keys):
        for k in keys: st.handle_key(k)
        return st.selected
    check([go("KEY_RIGHT") for _ in range(10)] == [1, 2, 3, 4, 5, 6, 7, 8, 9, 9] and st.name == "", "arrows: right reaches every tank and stops at the last")
    check([go("KEY_UP") for _ in range(3)] == [5, 1, 1] and [go("KEY_DOWN") for _ in range(3)] == [5, 9, 9] and [go("KEY_LEFT") for _ in range(10)][-2:] == [0, 0], "up and down move by a row, and stop at the edge")
    st.selected = 7; check(go("KEY_DOWN") == 9 and go("KEY_DOWN") == 9, "down to a shorter last row takes its last tank")


def new_tank():
    for n in (0, 3):
        w = Critter(f"new-{n}", projects=[f"p{i}" for i in range(n)]); w.home(); w.type(RIGHT * n); w.until("\0", .5)
        check("An egg is waiting" in side(w) and w.shows("ENTER  New project"[:18]), f"new_tank, with {n} projects")
        w.type("o"); w.until("\0", .5); check(not w.read("finder") and "PRE-FLIGHT" in w.screen(), "O does nothing there")
        for key, want in (("s", r"Sandbox +OFF"), ("t", r"Tor +ON"), ("t", r"Tor +OFF"), ("p", r"Performance +ON"), ("p", r"Performance +OFF"), ("v", "PRE-FLIGHT"), ("u", "PRE-FLIGHT"), ("b", "PRE-FLIGHT"), ("m", "PRE-FLIGHT")):
            w.type(key); w.until("\0", .4)
            if not re.search(want, w.screen()): check(False, f"{key} on the new tank: {want}")
        for key, want in (("x", "Proxy login"), ("k", "Proxy login"), ("c", "Field guide"), ("n", "New project name"), ("s\n", "New project name")):
            w.type(key); check(w.shows(want, "["), f"{key!r} there opens {want}"); w.type("\x1b"); w.shows("PRE-FLIGHT"); w.until("\0", .3)
        w.type("\n"); w.shows("New project name"); w.type("gamma\n"); w.shows("Folder with"); w.type("\n"); w.shows("PRE-FLIGHT")
        check(w.shows(" gamma ") and "gamma" in side(w) and quit_(w), "Enter makes a project, and it is the chosen one")


def clicks():
    def one(python, form):
        w = Critter("clicks-" + form, size=LARGE, projects=("alpha", "beta", "gamma"), python=python); w.home()
        check((b"\x1b[?1006" in w._all) == (form == "new"), f"clicks: {python} asks for the {form} form")
        y, x = tank = find(w, "beta"); click(w, y - 4, x); w.until("\0", .4); check("beta" in side(w) and not w.read("sessions"), "clicks: one chooses"); click(w, y, x)
        check(w.until("SESSION-OPEN") and w.read("sessions")[-1].startswith("projects/beta "), "a second one opens"); w.leave(); w.home()
        for b in (64, 65, 1, 2): click(w, y, find(w, "alpha")[1], b)
        if form == "new": w.type("\x1b[<0;10;10m")
        w.until("\0", .4); check("beta" in side(w) and w.code is None, "wheel, release and the other buttons do nothing")
        for text, want in (("[S] Sandbox", r"Sandbox .*OFF"), ("[T] Tor", r"Tor .*ON"), ("[P] Performance", r"Performance .*ON")):
            click(w, *find(w, text)); w.until("\0", .4); check(re.search(want, w.screen()), f"{text} by click")
        y, x = find(w, "[P] Performance"); click(w, y, x + 36); w.until("\0", .4); check(re.search("Performance .*OFF", w.screen()), "so does the end of the row, column 137")
        w.type("t"); w.until("\0", .3)
        for text, want in (("[N] New", "New project name"), ("[C] Critters", "Life so far"), ("[K] Login", "Proxy login")):
            click(w, *find(w, text)); ok = w.shows(want, "[E"); place = find(w, next(k for k in ("[Q]", "[ESC]", "[ENTER]") if k in w.screen())); click(w, *place)
            check(ok and w.shows("PRE-FLIGHT"), f"{text} by click, and back by click")
        click(w, *find(w, "[O] Output")); any(w.read("finder") or time.sleep(.1) for _ in range(30)); check(len(w.read("finder")) == 1, "[O] by click")
        w.until("\0", .3); y, x = find(w, "ENTER  Open beta"); click(w, y + 1, x - 8); check(w.until("SESSION-OPEN"), "the whole button opens"); w.leave(); w.home()
        w.type("s"); w.until("\0", .4); click(w, *tank); w.shows("without the sandbox?", "[Y]"); y, x = find(w, "[Y]"); click(w, y, x)
        check(not w.until("SESSION-OPEN", .6), "a click that comes with the page does not answer it"); click(w, y - 1, x); check(not w.until("SESSION-OPEN", .5) and "without the sandbox?" in w.screen(), "nor does one beside the keys")
        click(w, y, x + 5); check(w.until("SESSION-OPEN") and w.read("sandbox")[-1] == "off", "[Y] by click does"); w.leave(); w.home()
        click(w, *find(w, "[Q] Quit")); check(w.until(None) and w.code == 0, "[Q] by click")
    forms = {subprocess.run([p, "-c", "import curses; curses.setupterm('xterm-256color'); print('new' if curses.tigetstr('XM') else 'old')"], capture_output=True, text=True).stdout.strip(): p for p in ("/usr/bin/python3", sys.executable)}
    for form, python in forms.items(): one(python, form)


def switches():
    st = state.State(["a"]); st.lists = {"a": "tor"}
    def starts(): env = state.start_command(st, "/k")[1]; return tuple(env[k] for k in ("CRITTER_SANDBOX", "START_TOR", "START_PROXY", "CRITTER_LIST"))
    st.handle_key("t"); check((st.tor, st.sandbox, st.lists) == (True, True, {}), "switches: T")
    st.proxy, st.lists = True, {"a": "tor"}; was = starts(); st.handle_key("s"); check(was == ("on", "y", "y", "tor") and starts() == ("off", "n", "n", "") and st.net == "open" and st.handle_key("\n") == "no-sandbox", "with S off there is no Tor, no proxy and no private chat")
    st.handle_key("s"); check(starts() == was and st.net == "tor-proxy", "S on brings all of it back")
    st.handle_key("s"); st.handle_key("T"); check(starts() == ("on", "y", "y", "") and st.handle_key("\n") == "start", "T on turns the sandbox on, and the proxy that was on before"); st.handle_key("t"); check(starts()[:3] == ("on", "n", "y"), "T off leaves it on")
    w = Critter("switches", size=LARGE); w.home(); w.type("sx"); w.shows("Proxy login"); w.type("\x1b"); w.shows("PRE-FLIGHT"); w.until("\0", .3)
    check(re.search(r"Sandbox .*OFF", w.screen()) and re.search(r"Proxy .*OFF", w.screen()), "Esc in the login box leaves both as they were")
    w.type("x"); w.shows("Proxy login"); w.type("8.8.8.8:1080:u:p\n"); w.shows("PRE-FLIGHT"); w.until("\0", .4)
    check(re.search(r"Sandbox .*ON", w.screen()) and re.search(r"Proxy .*ON", w.screen()) and w.shows("Sites see the proxy, it sees your IP."), "X on turns the sandbox on")
    w.type("k"); w.shows("Proxy login"); w.type("remove\n"); w.shows("PRE-FLIGHT"); w.until("\0", .4); check(re.search(r"Proxy .*OFF", w.screen()) and re.search(r"Sandbox .*ON", w.screen()), "remove turns the proxy off")
    w.type("x"); w.shows("Proxy login"); w.type("8.8.8.8:1080:u:p\n"); w.shows("Sites see the proxy"); w.type("sk"); w.shows("Proxy login"); w.type("remove\n"); w.shows("PRE-FLIGHT"); w.type("s"); w.until("\0", .4)
    check(re.search(r"Proxy +no login yet .*ON", w.screen()), "a login removed while S is off does not turn the proxy off unseen"); w.type("k"); w.shows("Proxy login"); w.type("\x1b"); w.shows("PRE-FLIGHT"); w.until("\0", .4); check(re.search(r"Proxy .*ON", w.screen()), "nor does Esc in the box")
    w.type("\n"); w.shows("Proxy mode"); w.type("\n"); check(w.until("No proxy login is saved") and w.until("Press Enter") and not w.read("sessions"), "and nothing opens without it"); w.type("\n"); w.home(); quit_(w)


def sandbox_page():
    w = Critter("page", size=LARGE); w.home(); w.type("ts\n")
    check(w.shows("Open alpha without the sandbox?", "Tor and the proxy are off: websites will see this Mac's own IP address.", "until you leave the project, new chats included", "anything you can do on this Mac", "[Y] Open without the sandbox"), "sandbox_page")
    time.sleep(.6); w.type("\nn "); check(not w.until("SESSION-OPEN", 1), "only Y opens"); w.type("y"); check(w.until("SESSION-OPEN") and w.read("sandbox") == ["off"] and "START_TOR=n" in w.read("env"), "and Y does")
    w.leave(); w.home(); check(re.search(r"Sandbox .*ON", w.screen()) and re.search(r"Tor .*ON", w.screen()) and "Websites see a Tor address." in w.screen(), "after it the sandbox and Tor are on again, and the screen says so")
    w.type("\n"); check(w.shows("Tor mode", "Go back"), "the Tor page was not read yet"); w.type("\n"); check(w.until("SESSION-OPEN") and w.read("sandbox") == ["off", "on"] and w.read("sessions")[-1].startswith("--tor "), "the next opening has the sandbox, and Tor"); w.leave(); w.home(); quit_(w)


def back_to_tor():
    """Every way out of an opening without the sandbox, with Tor on before it: nothing after it uses the home address."""
    def login(w): d = w.d + "/home/Library/Application Support/critter"; os.makedirs(d); open(d + "/proxy-login", "w").write("8.8.8.8\n1080\nu\np\n"); open(w.d + "/bin/sleep", "w").write("#!/bin/bash\n"); os.chmod(w.d + "/bin/sleep", 0o755)
    w = Critter("back", size=LARGE, before=login); w.home(); w.type("t\n"); w.shows("Go back"); w.type("\n"); w.until("SESSION-OPEN"); w.leave(); w.home(); spare = w.kit + "/scripts/new.sh"
    on = lambda: bool(re.search(r"Sandbox .*ON", w.screen()) and re.search(r"Tor .*ON", w.screen()))
    tor = lambda: w.read("sandbox")[-1] == "on" and "START_TOR=y" in w.read("env")
    def out(changes=False):
        w.type("s\n"); w.shows("without the sandbox?"); w.type("y"); ok = w.until("SESSION-OPEN") and w.read("sandbox")[-1] == "off" and "START_TOR=n" in w.read("env")
        if changes: open(spare, "w").close()
        if not ok: check(False, "it did not open without the sandbox")
    w.type("s"); check(w.shows("Next opening: AI can reach your files.") and re.search(r"Tor .*OFF", w.screen()), "S off shows Tor off"); w.type("s"); check(w.shows("Websites see a Tor address.") and on(), "S on shows it on again")
    w.type("s\n"); w.shows("without the sandbox?"); w.type("\x1b"); w.home(); check(re.search(r"Sandbox .*OFF", w.screen()), "Esc on the page leaves S off"); w.type("s"); w.shows("Websites see a Tor address."); check(on(), "until S")
    for how in ("", "fail", "kill"):
        out(); w.leave(how)
        if how: w.until("Press Enter"); w.type("\n")
        w.home(); check(on() and w.open() and tor(), f"left by {how or 'leaving the project'}: the next opening goes through Tor"); w.leave(); w.home()
    for ask in ("", "tor on ses_a1"):
        out(True); w.wish(ask); w.leave(); w.shows("Files of critter changed"); n = len(w.read("sessions")); w.type("\x1b"); w.home(); check(on() and len(w.read("sessions")) == n and w.open() and tor(), f"left by the page about changed files, asked for: {ask or 'nothing'}"); w.leave(); w.home(); os.unlink(spare)
    out(); w.ask("tor on ses_a1"); check(w.opened(True, "chat=ses_a1 list=open") and tor(), "Tor asked for in the chat: the same chat, through Tor"); w.leave(); w.home()
    out(); w.ask("tor off ses_a1"); check(w.shows("Turn Tor off?"), "a request to turn it off, which only the AI can make there, is asked"); w.type("\x1b"); check(w.opened(True, "chat=ses_a1 list=open") and tor(), "and Esc keeps Tor"); w.leave(); w.home()
    out(); w.ask("proxy on ses_a1"); w.shows("Turn the proxy on?"); w.type("y"); w.shows("Proxy mode"); w.type("\n"); check(w.opened(True, "chat=ses_a1 list=open") and "START_PROXY=y" in w.read("env"), "the proxy asked for: through Tor to the proxy"); w.leave(); w.home(); w.type("x"); w.until("\0", .4)
    out(); w.leave(); w.home(); open(w.d + "/tor-down", "w").close(); n = len(w.read("sessions")); w.type("\n"); check(w.until("Tor did not connect", 20) and w.until("Press Enter") and len(w.read("sessions")) == n, "when Tor does not connect after it, nothing opens"); w.type("\n"); w.home(); check(on() and quit_(w), "and Tor stays on")
    w = Critter("back-unread", size=LARGE); w.home(); w.type("ts\n"); w.shows("without the sandbox?"); w.type("y"); w.until("SESSION-OPEN"); w.ask("tor on ses_a1"); check(w.shows("Tor mode", "Go back"), "a Tor page that was not read comes before the chat"); w.type("q")
    check(w.home() and len(w.read("sessions")) == 1 and re.search(r"Tor .*ON", w.screen()), "Q there opens nothing, and Tor stays on"); quit_(w)


def left_out():
    """A folder copied into a new project: what stays out and what fails is said."""
    def before(w):
        for f in ("a.txt", "output/report.txt", "Brain/x", "site/b.txt", "site/.git/config"): os.makedirs(os.path.dirname(f"{w.d}/src/{f}"), exist_ok=True); open(f"{w.d}/src/{f}", "w").close()
        os.symlink("a.txt", w.d + "/src/site/link"); os.makedirs(w.d + "/plain"); open(w.d + "/plain/a.txt", "w").close()
    w = Critter("left-out", before=before); w.home()
    def make(name, src): w.type("n"); w.shows("New project name"); w.type(name + "\n"); w.shows("Folder with"); w.type(f"'{w.d}/{src}'\n")
    make("one", "src"); check(w.shows("Copied 2 files.", "Left out: Brain, output, site/.git, site/link", "[ENTER] Continue"), "left_out: all of it is named"); w.type("\n"); w.shows("PRE-FLIGHT", " one ")
    make("two", "plain"); check(w.shows("PRE-FLIGHT", " two ") and "Copied" not in w.screen(), "left_out: nothing left out, nothing said")
    os.chmod(w.d + "/src/a.txt", 0); make("three", "src"); check(w.shows("Copied 1 file, 1 failed", "a.txt: Permission denied", "Left out: Brain, output"), "left_out: a file that fails is named, with the reason"); w.type("\n"); w.shows("PRE-FLIGHT", " three "); quit_(w)
    os.makedirs(T + "/many/projects/p"); os.makedirs(T + "/much/.git"); n = 99
    for i in range(n): os.symlink("x", f"{T}/much/link{i:02}")
    left = state.copy_into(T + "/much", T + "/many/projects/p", T + "/many")[1]; check(len(left) == n + 1 and len(ui.copied(0, left, [])[1].split("\n")) <= 2 and "and more" in ui.copied(0, left, ["x: no"])[1], "left_out: a long list is cut to its lines")


def list_changes():
    """Projects that come, go and are renamed while the launcher is open, in Finder or in another window."""
    w = Critter("list", size=LARGE, projects=("alpha", "beta")); p = w.kit + "/projects/"; w.home(); w.type(RIGHT); w.until("\0", .3); os.makedirs(p + "aaa"); check(w.shows(" aaa ", "3 projects", "Open beta"), "list_changes: a new one appears, and the choice stays")
    os.rename(p + "beta", p + "gamma"); check(w.shows(" gamma ", "ENTER  New project") and "beta" not in w.screen(), "a renamed one shows its new name only"); w.type("\n"); check(w.shows("New project name") and not os.path.exists(p + "beta") and not w.read("sessions"), "and Enter does not make the old one anew"); w.type("\x1b"); w.home()
    w.type(LEFT + "t\n"); w.shows("Tor mode", "Go back"); shutil.rmtree(p + "gamma"); w.type("\n"); check(w.shows("gamma is not there any more") and not w.read("sessions") and not os.path.exists(p + "gamma"), "one deleted while a page stands there does not open"); w.type("\n"); check(w.shows("2 projects"), "and goes"); quit_(w)
    many = [f"p{i:03}" for i in range(100)]; kit = T + "/hundred"; [os.makedirs(f"{kit}/projects/{n}") for n in many]; st = state.State(many); t = time.process_time()
    for _ in range(100): ui.refresh(st, kit, "p050")
    t = time.process_time() - t; check(t < 1 and st.projects == many, f"looking takes {t * 10:.2f} ms with 100 projects")


def elsewhere_updating():
    w = Critter("elsewhere", size=LARGE); w.home(); w.open(); os.makedirs(w.kit + "/.git", exist_ok=True); open(w.kit + "/.git/critter-update", "w").write("x 1\n")
    w.ask("tor on ses_a1"); w.shows("Tor mode", "Go back"); w.type("\n"); check(w.shows("critter is updating in another window") and len(w.read("sessions")) == 1, "elsewhere_updating: a switched chat does not open"); w.type("\n"); w.home()
    w.type("t\n"); check(w.shows("critter is updating in another window") and len(w.read("sessions")) == 1, "nor does a project"); w.type("\n"); w.home(); os.unlink(w.kit + "/.git/critter-update"); check(w.open(), "after it, it does"); w.leave(); w.home(); quit_(w)


def busy():
    """Keys pressed while critter works on something are no answer to what comes after it."""
    def before(w):
        s = open(w.kit + "/scripts/start.sh").read(); assert s.count("--stop-model) stop_model;") == 1; open(w.kit + "/scripts/start.sh", "w").write(s.replace("--stop-model) stop_model;", "--stop-model) sleep 2;"))
        s = open(w.kit + "/scripts/dash/state.py").read(); assert s.count("shutil.copy2(a, b)") == 1; open(w.kit + "/scripts/dash/state.py", "w").write(s.replace("shutil.copy2(a, b)", "__import__('time').sleep(2); shutil.copy2(a, b)"))
        open(w.kit + "/scripts/dash/status.py", "a").write("\n\ndef model(): return {'state': 'ready', 'tps': None}\n"); os.makedirs(w.d + "/src"); open(w.d + "/src/a", "w").close()
    w = Critter("busy", before=before); w.home(); w.until("\0", .5); w.type("m"); w.shows("Stop the AI model?"); w.type("\n"); w.shows("Stopping the AI model"); w.type("\n"); check(w.home() and not w.until("SESSION-OPEN", 1), "busy: Enter while the model stops opens nothing")
    w.type("n"); w.shows("New project name"); w.type("gamma\n"); w.shows("Folder with"); w.type(f"'{w.d}/src'\n"); w.shows("Copying files"); w.type("\n"); check(w.shows("PRE-FLIGHT", " gamma ") and not w.until("SESSION-OPEN", 1), "nor does Enter while files are copied"); quit_(w)


def leaving():
    for python in ("/usr/bin/python3", sys.executable):
        w = Critter("ctrl-c-" + str(len(python)), python=python, lpm=(0, 1)); w.home(); w.type("\x03"); check(w.until(None) and b"Traceback" not in w._all and w.code == 130, "leaving: Ctrl-C ends critter without a word"); w.all = b""; w.start(); w.home(); took = []
        for _ in range(3): w.type("k"); w.shows("Proxy login"); t = time.time(); w.type("\x1b"); w.shows("PRE-FLIGHT"); took.append(time.time() - t)
        check(min(took) < .9, f"Esc does not wait for a second: {min(took):.2f}"); quit_(w)
    w = Critter("finder", before=lambda w: (open(w.d + "/bin/open", "w").write("#!/bin/bash\nexec sleep 30\n"))); w.home(); w.type("o"); w.until("\0", 11); check(w.code is None and quit_(w), "a Finder that does not answer does not end critter")


def project_info():
    long = "Plan a week of dinners from what is in the fridge, and write a list of what is missing for the shop."
    def before(w): raise_("alpha", 2, 14, long, name="Mapmoth")(w); raise_("beta", 30, 1, "Short.", name="Nib", mark="Shadow")(w)
    w = Critter("info", size=LARGE, before=before); w.home()
    check(w.shows("Mapmoth, Adult   14 chats, 2 hours ago"), "project_info"); goal = [l for l in side(w).split("\n") if l in textwrap.wrap(long, 38, max_lines=2, placeholder="…")]
    check(len(goal) == 2 and goal[1].endswith("…") and "for the shop" not in w.screen(), f"the goal in two lines: {goal}")
    w.type(RIGHT); check(w.shows("Nib, Baby", "Short.") and re.search("1 chat, (yesterday|2 days ago)", side(w)), "of the other project too"); w.type(LEFT); quit_(w)
    w = Critter("info-small", before=before); w.home(); check(w.shows("Mapmoth, Adult", "2 hours ago", "14 chats") and "dinners" not in w.screen(), "the smallest window leaves out the goal")
    w.type(RIGHT + "\n"); w.until("SESSION-OPEN"); db = sqlite3.connect(w.kit + "/projects/beta/.sessions/data/opencode/opencode.db"); db.execute("INSERT INTO session_v2 VALUES (9, NULL, ?, NULL)", (int(time.time() * 1000),)); db.execute("INSERT INTO session_message VALUES (9, 'user')"); db.commit(); db.close()
    w.leave(); w.home(); check(w.shows("2 chats", "just now"), "read again after a session"); quit_(w)
    def private(w): raise_("alpha", 1, 1)(w); os.makedirs(w.kit + "/projects/alpha/.sessions/tor"); os.rename(w.kit + "/projects/alpha/.sessions/data", w.kit + "/projects/alpha/.sessions/tor/data")
    w = Critter("info-private", before=private); w.home(); check(w.shows("no normal chats yet") and "opened" not in w.screen(), "a project with a Tor chat only is not said to be new"); quit_(w)
    day, now = 86400, time.time(); noon = time.mktime(time.localtime(now)[:3] + (12, 0, 0, 0, 0, -1))
    check([ui.ago(t) for t in (now + 99, now - 59, noon - day, noon - 9 * day)] == ["just now", "just now", "yesterday", "9 days ago"], "ago")


def one_line():
    st, bad, says = state.State(["a"]), [], {}
    snap = {"warn": None, "updates": None}
    for st.sandbox, st.tor, st.proxy, st.perf, warn, updates, small in ((not n & 1, *(bool(n & b) for b in (2, 4, 8)), ("OpenCode 9 was", "llama.cpp 9 was", None)[k], up, sm) for n in range(16) for k in range(3) for up in (None, [1]) for sm in (False, True)):
        text, _ = ui.line(st, {"warn": warn, "updates": updates}, small); says[st.sandbox, st.net, st.perf, warn, bool(updates), small] = text
        if len(textwrap.wrap(text, 20 if small else 38)) > (2 if small else 1): bad.append(text)
    check(bad == [], f"one_line: each text is whole {bad}")
    get = lambda net="open", sandbox=True, perf=False, warn=None, up=False, small=False: says[sandbox, net, perf, warn, up, small]
    check((get("tor", warn="OpenCode 9 was"), get("tor", warn="OpenCode 9 was", up=True), get(sandbox=False, perf=True, warn="OpenCode 9 was", up=True), get(perf=True), get(small=True), get("tor", perf=True, small=True)) ==
          ("OpenCode is untested: press V", "An update is ready: press U", "Next opening: AI can reach your files.", "Quits your apps to free memory.", "No proxy login yet: press K", "Websites see a Tor address. Slower."), "one_line: the first that is true")
    st = state.State(["a"]); st.perf = st.kept = True; check(ui.line(st, snap, False)[0] == "Websites see your own IP address.", "one_line: apps that were quit already are not quit again")
    def odd(w): open(w.d + "/bin/opencode", "w").write("#!/bin/bash\necho opencode v9.9.9\n"); os.chmod(w.d + "/bin/opencode", 0o755)
    w = Critter("warning", before=odd); w.home(); check(w.shows("OpenCode is", "untested: press V"), "a version nobody tried is said above ENTER"); w.type("v")
    check(w.shows("OpenCode 9.9.9 was not tested with critter. Run: bash tests/sandbox.test.sh"), "V shows it whole, also without a version history"); w.type("q"); w.shows("PRE-FLIGHT"); quit_(w)


def disk_low():
    def full(w): open(w.kit + "/scripts/dash/status.py", "a").write("\n\ndef machine(): return {'ram_used_gb': 100.2, 'ram_total_gb': 128.0, 'disk_free_gb': 29.4}\n")
    for size, memory in ((SMALL, "Memory ✓ 100 GB used"), (LARGE, "✓ 100 of 128 GB")):
        w = Critter(f"disk-{size[1]}", before=full, size=size); w.home(); check(w.shows("! 29 GB free", memory), "disk_low"); quit_(w)


def not_spoiled():
    w = Critter("spoiled", size=LARGE, before=raise_("alpha", 1, 1, name="Borer", moves=[{"n": 2, "from": "Nib", "to": "Borer", "why": "x"}])); w.home()
    check(w.shows("Nib, Baby", "?") and "Borer" not in w.screen(), "not_spoiled: the old name, and a sign"); y, x = find(w, "?"); check(5 <= y <= 6 and x < 23, "the sign is in the tank"); quit_(w)
    me = ui.creature({"name": "Borer", "mark": "Pale", "moves": [{"from": "Nib", "to": "Borer"}]}); check((me["mini"], me["art"]) == (cast.look("Nib", "Pale", mini=True), cast.look("Nib", "Pale")), "and its pictures")


def rests():
    st, seen = state.State(["old", "new", "never"]), {}; now = time.time(); st.selected = 3
    for name, at in (("old", now - 7 * 86400 - 1), ("new", now - 7 * 86400 + 99), ("never", None)): st.info[name] = {"goal": "", "chats": 0, "opened": at, **ui.creature({})}
    class Win:
        def getmaxyx(self): return LARGE
        def addstr(self, *a): pass
    real = tanks.tank, ui.C, ui.pixels, ui.block
    try:
        tanks.tank = lambda mini, i, t, chosen, resting, *a: seen.update({st.projects[i]: resting}) or real[0](mini, i, t, chosen, resting, *a); ui.C, ui.pixels, ui.block = lambda *a: 0, lambda *a: None, lambda: 0
        ui.projects(Win(), st, 98, False, False, 5)
    finally: tanks.tank, ui.C, ui.pixels, ui.block = real
    check(seen == {"old": True, "new": False, "never": False}, f"rests: after a week, and never one that was not opened {seen}")


def bad_data():
    for what, spoil in (("a folder that cannot be read", lambda w: os.chmod(folk(w), 0)), ("a damaged file", lambda w: [open(f"{folk(w)}/{f}", "w").write('{"name": "Bor') for f in os.listdir(folk(w))]),
                        ("a name that is none", lambda w: [open(f"{folk(w)}/{f}", "w").write('{"name": ["Borer"], "mark": 7, "moves": 3}') for f in os.listdir(folk(w))])):
        w = Critter("bad-" + what[2:6].strip(), size=LARGE, before=lambda w: (raise_("alpha", 1, 1, "Goal here", name="Borer")(w), spoil(w))); w.home()
        check(w.shows("Goal here", "1 chat, ") and re.search(r"^Egg  ", side(w), re.M) and w.open(), f"bad_data, {what}: an egg, and the project opens"); w.leave(); w.home(); quit_(w)
        if os.path.exists(folk(w)): os.chmod(folk(w), 0o700)
    check([ui.creature(x)["form"] for x in ({}, {"moves": []}, {"name": "Nib"}, {"name": "Nib", "mark": "Red"}, {"name": "Nib", "mark": "", "moves": {}}, {"name": "x", "mark": ""}, None, [])] == ["Egg"] * 4 + ["Nib"] + ["Egg"] * 3, "a live file without sense is an egg")


def plain():
    for term in ("xterm", "vt100"):
        for size in (SMALL, LARGE):
            w = Critter(f"plain-{term}-{size[1]}", before=lambda w: w.env.update(TERM=term), size=size, projects=[f"p{i:02}" for i in range(45)]); w.home()
            check("► p00" in w.screen() and "p10" in w.screen() and "▄" not in w.screen() and "▼ more" in w.screen(), f"plain: {term} lists the names")
            w.type(DOWN + RIGHT + "s"); w.until("\0", .5); check("► p02" in w.screen() and re.search(r"Sandbox .*OFF", w.screen()) and "p02" in side(w), "the same keys"); w.type("s"); w.until("\0", .3)
            w.type(DOWN * 50); w.until("\0", .6); check("► New project" in w.screen() and "▲ more" in w.screen(), "to the last one"); w.type(UP); w.until("\0", .3); check(w.open() and w.read("sessions")[-1].startswith("projects/p44 "), "Enter opens")
            w.leave(); w.home(); check(quit_(w) and b"Traceback" not in w._all, "no exception")


def still():
    words = lambda w: re.sub(r"\d+", "", w.screen())  # without the numbers: this Mac's free memory and disk change by themselves
    for name, before, moves in (("moving", None, True), ("still", lambda w: open(w.d + "/still", "w").close(), False)):
        w = Critter(name, size=LARGE, before=before); w.home(); w.type(RIGHT); w.until("\0", 3); n, was = len(w._all), words(w); w.until("\0", 4 if moves else 2); now = words(w)  # two resting eggs can lie still for almost 3 seconds
        changed = [f"{a.strip()} > {b.strip()}" for a, b in zip(was.split("\n"), now.split("\n")) if a != b]
        check((len(w._all) > n) == moves and now == was, f"still: {name} {len(w._all) - n} bytes, changed: {changed[:3]}"); quit_(w)


def grows_once():
    for size, n in ((SMALL, 1), (LARGE, 0)):
        w = Critter(f"grows-{n}", size=size); w.home(); first = w._all.count(b"\x1b[8;40;140t"); w.open(); w.leave(); w.home(); quit_(w)
        check((first, len(re.findall(rb"\x1b\[8;\d+;\d+t", w._all))) == (n, n), f"grows_once: from {size[1]} columns {n} times")


def mouse_given_back():
    w = Critter("mouse"); on = lambda: re.findall(rb"\x1b\[\?(?:1006;)?1000([hl])", w._all)[-1:] == [b"h"]
    w.home(); a = on(); w.open(); b = on(); w.leave(); w.home(); c = on(); quit_(w); check((a, b, c, on()) == (True, False, True, False), "mouse_given_back in a project and at the end")


def contrast():
    def light(n):
        rgb = (8 + 10 * (n - 232),) * 3 if n >= 232 else [(0, 95, 135, 175, 215, 255)[(n - 16) // d % 6] for d in (36, 6, 1)]
        return sum(k * (v / 255 / 12.92 if v <= 10 else ((v / 255 + .055) / 1.055) ** 2.4) for k, v in zip((.2126, .7152, .0722), rgb))
    ratio = lambda a, b: (max(light(a), light(b)) + .05) / (min(light(a), light(b)) + .05)
    for what, a, b in (("text", ui.TEXT, ui.SCREEN), ("quiet text", ui.QUIET, ui.SCREEN), ("warnings", ui.WARN, ui.SCREEN), ("the sign in the tank", ui.TEXT, ui.AIR)): check(ratio(a, b) >= 4.5, f"contrast: {what} {ratio(a, b):.1f} to 1")


tests = [tanks_whole, layout, arrows, new_tank, clicks, switches, sandbox_page, back_to_tor, left_out, list_changes, elsewhere_updating, busy, leaving, cuts, project_info, one_line, disk_low, not_spoiled, rests, bad_data, plain, still, grows_once, mouse_given_back, contrast]
try:
    for t in tests:  # one after the other: some look at time
        if not sys.argv[1:] or t.__name__ in sys.argv[1:]: guard(t)
finally: shutil.rmtree(T, ignore_errors=True)
print("all passed" if results and all(results) else "FAILED", flush=True)
os._exit(0 if results and all(results) else 1)
