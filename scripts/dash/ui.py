"""Curses dashboard front end for scripts/start.sh. Usage: ui.py [kit-folder]. Stdlib only."""
import curses, datetime, itertools, json, locale, os, re, shlex, signal, subprocess, sys, termios, textwrap, threading, time, unicodedata

sys.dont_write_bytecode = True  # a cache file new in the kit would count as a change after a session without the sandbox
SCRIPTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
sys.path[:0] = [SCRIPTS, os.path.join(SCRIPTS, "critters")]
sys.modules.setdefault("dash.ui", sys.modules[__name__])  # critters.py draws with this same module, which start.sh runs as a script
import cast, life, read
from dash import art, critters, state, status, tanks

HERE = os.path.dirname(os.path.abspath(__file__))
KEYS = {curses.KEY_LEFT: "KEY_LEFT", curses.KEY_RIGHT: "KEY_RIGHT", curses.KEY_UP: "KEY_UP",
        curses.KEY_DOWN: "KEY_DOWN", curses.KEY_ENTER: "KEY_ENTER"}
# All colours, as xterm-256 numbers. A terminal with 8 colours gets black, green, and yellow for warnings.
SCREEN, TEXT, QUIET, FRAME, DOTTED, WARN = 234, 151, 108, 65, 238, 167
AIR, GLOOM, FERN, STONE, MOSS, SOIL, PEBBLE = 236, 235, 237, 239, 65, 237, 240
BODY, SHADE, OUTLINE, LIGHT = 108, 65, 233, 187
PIXEL = {".": SCREEN, "t": TEXT, "d": DOTTED, "l": AIR, "k": GLOOM, "f": FERN, "r": STONE, "g": MOSS, "s": SOIL, "p": PEBBLE, "a": BODY, "b": SHADE, "c": OUTLINE, "w": LIGHT}
HITS = []  # what can be clicked on the screen now: (y, x, rows, columns, key or tank number)
STAGES = ("Egg", "Baby", "Teen", "Adult", "Titan", "Myth")
PAIRS = {}
LPM_NOTE = os.path.join(state.DATA, "low-power-mode")  # "<pid> <AC> <battery>" as it was, for the next start: a closed window cannot ask for the password
PAGE = 17  # lines of a page on screen
ROWS, COLS = 40, 140  # room for everything here, and OpenCode hides its sidebar in a smaller window
# Mouse reports, pasting, keyboard mode, colours, other screen, hidden cursor: what a killed OpenCode leaves on.
# 1047, as 1049 would also move the cursor up over the message.
RESET = "\x1b[?1000l\x1b[?1002l\x1b[?1003l\x1b[?1006l\x1b[?2004l\x1b[<u\x1b[0m\x1b[?1047l\x1b[?25h"


def C(fg, bg=SCREEN):
    """Attribute for a text and background colour; the pair is made on first use."""
    if not curses.has_colors():  # a terminal without colour (vt100) has no pairs
        return 0
    if curses.COLORS < 256:
        fg, bg = ({SCREEN: 0, WARN: 3}.get(c, 2) for c in (fg, bg))
    if (fg, bg) not in PAIRS:
        PAIRS[fg, bg] = len(PAIRS) + 1
        curses.init_pair(PAIRS[fg, bg], fg, bg)
    return curses.color_pair(PAIRS[fg, bg])


class Poller(threading.Thread):
    """Daemon thread: machine/model every 2 s, Tor every 30 s, version warning and new versions of critter once. Never raises."""
    def __init__(self, history):
        super().__init__(daemon=True)
        self.history = history
        self.snap = {"tor": None, "model": None, "machine": None, "warn": None, "updates": None}
        self.paused = False

    def run(self):
        last_tor, first = -30.0, True
        while True:
            if self.paused:
                time.sleep(.25)
                continue
            for key, fn in (("machine", status.machine), ("model", status.model)) + (
                    (("tor", status.tor),) if time.monotonic() - last_tor >= 30 else ()) + (
                    (("warn", status.version_warning), ("updates", lambda: status.updates(self.history))) if first else ()):
                try:
                    self.snap[key] = fn()
                except Exception:
                    pass
                if key == "tor":
                    last_tor = time.monotonic()
            first = False
            time.sleep(2)


def put(win, y, x, text, attr=0):
    try:
        win.addstr(y, x, text.replace("\0", ""), attr)  # see columns()
    except (curses.error, UnicodeError):
        pass  # drawing at the last cell raises; harmless


def centred(win):
    """The 80x24 area in the middle of the window, so a bigger window keeps the layout."""
    rows, cols = win.getmaxyx()
    return win.derwin(24, 80, (rows - 24) // 2, (cols - 80) // 2) if state.fits(cols, rows) else win


def clear(win):
    win.erase()
    HITS.clear()


def pixels(win, y, x, rows):
    """Draw pixel art, two pixel rows to a line of text. The lower half block: Terminal's own font leaves a gap above the upper one.
    Under the lower one it leaves a thin line, which the underline fills."""
    for j in range(0, len(rows), 2):
        low, i = rows[j + 1] if j + 1 < len(rows) else "." * len(rows[j]), x
        for (a, b), run in itertools.groupby(zip(rows[j], low)):
            n = len(list(run))
            if a == "?":
                put(win, y + j // 2, i, a, C(TEXT, PIXEL[b]) | curses.A_BOLD)
            elif a + b != "..":
                put(win, y + j // 2, i, "▄" * n, C(PIXEL[b], PIXEL[a]) | curses.A_UNDERLINE)
            i += n


def block():
    """Dark text on the text's colour: the chosen project, and what Enter does."""
    return (C(SCREEN, TEXT) if curses.has_colors() else curses.A_REVERSE) | curses.A_BOLD


def cap(win, y, x, key, text, on=True):
    """A key and what it does, which a click does too. Quiet when the key has nothing to do right now. Returns the column after it."""
    put(win, y, x, f"[{key}]", C(FRAME))
    put(win, y, x + 1, key, C(TEXT) | curses.A_BOLD if on else C(QUIET))
    put(win, y, x + len(key) + 3, text, C(TEXT if on else QUIET))
    width = len(key) + 3 + len(text)
    (y0, x0), press = win.getbegyx(), {"ENTER": "\n", "ESC": "\x1b"}.get(key, key)
    if len(press) == 1:
        HITS.append((y0 + y, x0 + x, 1, width, press))
    return x + width


def clicked():
    """The key or the tank under a click, or None. A button's release and the wheel make getmouse fail."""
    try:
        _, x, y, _, what = curses.getmouse()
    except curses.error:
        return None
    return next((hit for top, left, rows, cols, hit in HITS if top <= y < top + rows and left <= x < left + cols), None) if what & curses.BUTTON1_PRESSED else None


def pressed(k):
    """The name of a key, or what is under a click."""
    hit = clicked() if k == curses.KEY_MOUSE else KEYS.get(k) or (chr(k) if 0 <= k < 256 else "")
    return "" if hit is None else hit


def box(win, y, x, width, rows, title):
    put(win, y, x, "╔" + "═" * (width - 2) + "╗", C(FRAME))
    for i in range(y + 1, y + rows + 1):
        put(win, i, x, "║", C(FRAME)); put(win, i, x + width - 1, "║", C(FRAME))
    put(win, y + rows + 1, x, "╚" + "═" * (width - 2) + "╝", C(FRAME))
    put(win, y, x + 2, f" {title} ", C(TEXT) | curses.A_BOLD)


def columns(text):
    """Text made safe, with as many letters as it takes columns: a zero after each wide one, which put() leaves out."""
    return "".join(c + "\0" * (unicodedata.east_asian_width(c) in "WF") for c in shown(text))


def cut(text, width):
    text = columns(text)
    return text if len(text) <= width else text[:width - 1 - (text[width - 1] == "\0")] + "…"  # never half a wide letter


def ago(ts):
    past, days = time.time() - ts, (datetime.date.today() - datetime.date.fromtimestamp(ts)).days
    if days > 0:
        return "yesterday" if days == 1 else f"{days} days ago"
    n, what = (int(past // 3600), "hour") if past >= 3600 else (int(past // 60), "minute")
    return f"{n} {what}{'s' * (n != 1)} ago" if n > 0 else "just now"


def creature(seen):
    """What to draw of a live file, which may hold anything: an egg when it makes no sense.
    An evolution that nobody has watched yet is not given away: the old form, with a sign."""
    try:
        moves = [] if seen.get("retired") else seen.get("moves")
        name, mark = moves[0]["from"] if moves else seen["name"], seen["mark"]
        return {"form": name, "sign": "?" if moves else "", "mini": cast.look(name, mark, mini=True), "art": cast.look(name, mark)}
    except (AttributeError, KeyError, IndexError, TypeError):
        return {"form": "Egg", "sign": "", "mini": tanks.EGG, "art": cast.look("Egg")}


def learn(st, kit, names):
    """Reads in the background what the screen shows of these projects. Until then each has an egg."""
    def each():
        for name in names:
            path, seen = os.path.join(kit, "projects", name), {}
            try:
                seen = life.live(life.key(path))
            except Exception:  # whatever is wrong with a critter, its project opens
                pass
            st.info[name] = {**read.about(path), **creature(seen)}
    threading.Thread(target=each, daemon=True).start()


def refresh(st, kit, name):
    """The projects there are now: one can come, go or be renamed in Finder or in another window. name: the one to choose, else "New project"."""
    names = state.list_projects(kit)
    if names != st.projects:
        came = [n for n in names if n not in st.projects]
        for n in set(st.projects) - set(names):
            st.info.pop(n, None)
        st.projects = names
        st.recall(came)
        learn(st, kit, came)
    st.selected = names.index(name) if name in names else len(names)


# Who sees what with the two switches like this.
MEANS = {"open": "Websites see your own IP address.", "tor": "Websites see a Tor address. Slower.",
         "proxy": "Sites see the proxy, it sees your IP.", "tor-proxy": "Sites see the proxy. UDP skips Tor."}


def line(st, snap, small):
    """The one line above ENTER, and whether it is a warning. One line of 38 letters, or two of 20 in a small window."""
    if not st.sandbox:
        return "Next opening: AI can reach your files.", True
    if snap["updates"]:  # before the next one, as an update may settle it
        return "Update waits: files changed" if os.path.exists(state.BEFORE) else "An update is ready: press U", True
    if snap["warn"]:
        return snap["warn"].split()[0] + " is untested: press V", True
    if st.net == "open" and st.perf and not st.kept:
        return "Quits your apps to free memory.", True
    if st.net == "open" and small and not state.has_proxy_login():
        return "No proxy login yet: press K", False
    return MEANS[st.net], st.net == "proxy"


def draw(win, st, snap):
    clear(win)
    rows, cols = win.getmaxyx()
    if not state.fits(cols, rows):
        put(win, 0, 0, "Make the window bigger (80×24)")
        return win.refresh()
    small, plain = cols < state.SMALL, not curses.has_colors() or curses.COLORS < 256
    left, t = cols - (24 if small else 42), 0 if st.still else int(time.monotonic() * 4)
    box(win, 0, 0, left, rows - 2, "PROJECTS")
    if small or plain:
        put(win, 1, 2, "critter", C(TEXT) | curses.A_BOLD)
    else:
        pixels(win, 1, 3, art.LOGO)
    projects(win, st, left, small, plain, t)
    x, model = 2, (snap["model"] or {}).get("state") in ("ready", "loading")
    for key, text, on in (("N", "New", True), ("O", "Output", bool(st.name)), ("C", "Critters", True), *(() if small else (("M", "Stop model", model), ("K", "Login", True))), ("Q", "Quit", True)):
        x = cap(win, rows - 2, x, key, text, on) + (2 if small else 3)
    box(win, 0, left, cols - left, rows - 2, "PRE-FLIGHT")
    preflight(win, st, snap, left + 2, small, plain, t, model)
    win.refresh()


def more(win, y, x, below, above):
    """Left of column x: that there are more rows, which a click scrolls to."""
    for on, word, key in ((below, "▼ more", "KEY_DOWN"), (above, "▲ more", "KEY_UP")):
        if on:
            x -= 8
            put(win, y, x, word, C(TEXT) | curses.A_BOLD)
            HITS.append((y, x, 1, len(word), key))


def projects(win, st, left, small, plain, t):
    """The left side: a tank for each project, and one for a new one. plain: their names, one to a line."""
    head, count = 1 if small else 4, len(st.projects)
    st.across, down = (1, win.getmaxyx()[0] - 3 - head) if plain else state.grid(win.getmaxyx()[1], win.getmaxyx()[0])
    last, me = count // st.across, st.selected // st.across
    st.top = max(me - down + 1, min(st.top, me, max(0, last - down + 1)))
    text = f"{count} project{'s' * (count != 1)}"
    y, x = 1 if small else 2, left - 3 - len(text)
    put(win, y, x, text, C(QUIET))
    more(win, y, x, st.top + down <= last, st.top > 0)
    if st.chosen[0] != st.selected:
        st.chosen = st.selected, t
    wide, step, pitch = (17, 10, 18) if small else (22, 11, 24)
    margin = 1 + (left - 2 - st.across * pitch + pitch - wide) // 2
    for i in range(st.top * st.across, min(count + 1, (st.top + down) * st.across)):
        on, name = i == st.selected, st.projects[i] if i < count else ""
        y = 1 + head + (i // st.across - st.top) * (1 if plain else step)
        if plain:
            put(win, y, 2, f" {'►' if on else ' '} {cut(name or 'New project', left - 8)} ", block() if on else C(TEXT))
            HITS.append((y, 2, 1, left - 4, i))
            continue
        x, me = margin + i % st.across * pitch, st.info.get(name) or creature({})
        if name:
            idle = bool(me.get("opened")) and time.time() - me["opened"] >= 7 * 86400
            pixels(win, y, x, tanks.tank(me["mini"], i, t, on, idle, me["sign"], wide, 99 if st.still else t - st.chosen[1]))
        else:
            pixels(win, y, x, tanks.new(wide, on))
        label = f" {cut(name or 'New project', wide - 2)} "
        put(win, y + 9, x + (wide - len(label)) // 2, label, block() if on else C(TEXT))
        HITS.append((y, x, 10, wide, i))


def switch(win, y, x, w, key, name, on, text="", warn=False):
    """A key that turns something on or off. In a large window with a word beside it, in at most 12 letters."""
    cap(win, y, x, key, name)
    HITS.append((y, x, 1, w, key))
    if w > 26:
        put(win, y, x + w - 10 - len(text), text, C(WARN if warn else QUIET))
        if curses.has_colors() and curses.COLORS >= 256:
            pixels(win, y, x + w - 9, [".....", "dddtt" if on else "ttddd"])
    put(win, y, x + w - 3, " ON" if on else "OFF", C(WARN if key == "S" and not on else TEXT) | curses.A_BOLD)


def preflight(win, st, snap, x, small, plain, t, running):
    """The right side: the chosen project, the checks, the switches, and what Enter does."""
    rows, w, me = win.getmaxyx()[0], 20 if small else 38, st.info.get(st.name)
    tor, mod, mach = snap["tor"] or {}, snap["model"] or {}, snap["machine"] or {}
    name = textwrap.wrap(columns(st.name or "New project"), w, max_lines=2, placeholder="…") or [""]
    y = 1 if small else 3 - len(name)
    for y, text in enumerate(name, y):
        put(win, y, x, text, C(TEXT) | curses.A_BOLD)
    full = rows >= ROWS and not small and not plain  # room for the picture and the goal
    form = (me or creature({}))["form"] if st.name else ""
    if full:
        pixels(win, y + 1, x, tanks.portrait(form, (me or creature({}))["art"], t, w))
        y += 18
    y += 1
    kind = f"{form}, {STAGES[cast.CAST[form]['stage']]}" if form not in ("", "Egg") else form or "An egg is waiting"
    put(win, y, x, kind, C(QUIET) if small else C(TEXT) | curses.A_BOLD)
    if me and st.name:
        chats, last = f"{me['chats']} chat{'s' * (me['chats'] != 1)}", ago(me["opened"]) if me["opened"] else ""
        facts = [last or "no normal chats yet"] + [chats] * bool(me["chats"])
        if small:
            for i, text in enumerate(facts, 1):
                put(win, y + i, x, text, C(QUIET))
        else:
            text = ", ".join(facts[::-1])
            text = text if len(kind) + len(text) < w else facts[0]
            put(win, y, x + w - len(text), text, C(QUIET))
    if full:
        goal = ((me["goal"] or "No goal yet.") if me else "") if st.name else "Every new project starts with one."
        for i, text in enumerate(textwrap.wrap(columns(goal[:200]), w, max_lines=2, placeholder="…"), 1):
            put(win, y + i, x, text, C(QUIET))

    def check(y, name, value, sign="✓", warn=False):
        put(win, y, x, name, C(QUIET))
        put(win, y, x + len(name) + 1, "." * (w - len(name) - len(value) - 4), C(DOTTED))
        put(win, y, x + w - len(value) - 2, f"{sign} {value}", C(WARN if warn else TEXT))
    y = 6 if small else y + (4 if full else 2)
    ms, tps = mod.get("state"), mod.get("tps")
    speed = f"ready, {tps:.0f} tok/s" if tps is not None and not small else "ready"
    check(y, "AI model", *{"ready": (speed,), "loading": ("loading", "○"), "off": ("off" if small else "off, starts by itself", "○")}.get(ms, ("checking", "○")))
    used, free = (f"{mach['ram_used_gb']:.0f}" + (" GB used" if small else f" of {mach['ram_total_gb']:.0f} GB"), f"{mach['disk_free_gb']:.0f} GB free") if mach else ("checking", "checking")
    low = bool(mach) and mach["disk_free_gb"] < 30  # serve.sh then keeps no chats on disk
    check(y + 1, "Memory", used, "✓" if mach else "○"); check(y + 2, "Disk", free, "!" if low else "✓" if mach else "○", low)
    y, login = y + 4, state.has_proxy_login()
    switch(win, y, x, w, "S", "Sandbox", st.sandbox)
    switch(win, y + 1, x, w, "T", "Tor", "tor" in st.net, "connecting" if "tor" in st.net and tor.get("state") == "starting" else "")
    switch(win, y + 2, x, w, "X", "Proxy", "proxy" in st.net, "" if login else "no login yet")
    switch(win, y + 3, x, w, "P", "Performance", st.perf, "quits apps" if st.perf and not st.kept else "", True)  # the page before the start says it in full
    if small:
        cap(win, y + 4, cap(win, y + 4, x, "M", "Stop", running) + 1, "K", "Login")

    text, warn = line(st, snap, small)
    for i, text in enumerate(textwrap.wrap(text, w), rows - 7 if small else rows - 6):
        put(win, i, x, text, C(WARN if warn else QUIET))
    text = "ENTER  " + ("New project" if not st.name else "Open" if small else "Open " + st.name)
    for i in range(rows - 5, rows - 2):
        put(win, i, x, " " * w, block())
    text = cut(text, w - 2)
    put(win, rows - 4, x + (w - len(text)) // 2, text, block())
    HITS.append((rows - 5, x, 3, w, "\n"))
    put(win, rows - 2, x, f"critter {number(st.history)}" if st.history else "critter", C(QUIET))
    if st.history or snap["warn"]:
        word = "New" if small else "What's new"
        cap(win, rows - 2, x + w - 4 - len(word), "V", word)


def reveal(path, *flags):
    """Open a folder in Finder, or with -R show where it is (stubbed in tests)."""
    try:
        subprocess.run(["open", *flags, path], check=False, timeout=10)
    except subprocess.TimeoutExpired:  # Finder hangs
        pass


def show_output(kit, name):
    """Finder with the project's output folder selected. -R never opens it: an agent could have put a link to a program there."""
    proj = os.path.join(kit, "projects", name)
    out = os.path.join(proj, "output")
    reveal(out if os.path.isdir(out) else proj, "-R")


def drain(win):
    """Drop the rest of a paste, so that its next lines press no keys: until nothing comes for a moment."""
    end = time.monotonic() + 2  # a held key must not hang the box
    win.timeout(150)
    while time.monotonic() < end and win.getch() != -1:
        pass
    curses.flushinp()


def ask(win, title, text="", err="", typed=True, keys=(("ENTER", "Confirm"), ("ESC", "Cancel")), mask=False):
    """A question or notice (typed=False). mask: show * for what is typed. Returns the text, or None on Esc."""
    win.timeout(-1)
    try:
        curses.curs_set(int(typed))
    except curses.error:
        pass
    buf = ""
    while True:
        clear(win)
        w = centred(win)
        put(w, 2, 3, title, C(TEXT) | curses.A_BOLD)
        for i, line in enumerate(text.split("\n")[:2]):
            put(w, 4 + i, 3, line[:76], C(TEXT))
        if typed:
            put(w, 6, 3, "> " + ("*" * len(buf) if mask else buf)[-70:], C(TEXT))
        put(w, 8, 3, err[:76], C(WARN))
        x = 3
        for k, what in keys:
            cap(w, 10 if typed else 6, x, k, what)
            x += len(k) + len(what) + 6
        y0, x0 = w.getbegyx()
        try:
            win.move(y0 + 6, x0 + min(5 + len(buf), 77))
        except curses.error:
            pass  # the window was made smaller
        win.refresh()
        try:
            k = win.get_wch()
        except curses.error:
            continue
        if k == curses.KEY_MOUSE:
            k = clicked()
        if k in ("\n", "\r", curses.KEY_ENTER):
            break
        if k == "\x1b":
            buf = None
            break
        if k in ("\x7f", "\b", curses.KEY_BACKSPACE):
            buf = buf[:-1]
        elif typed and isinstance(k, str) and k.isprintable():
            buf += k
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    if mask:
        drain(win)
    win.timeout(250)
    return buf


def notice(win, title, text):
    ask(win, title, text, typed=False, keys=(("ENTER", "Continue"),))


def wait(win, text):
    clear(win); put(centred(win), 2, 3, text, C(TEXT)); win.refresh()


def one_folder(raw):
    """The path in what was typed or dragged in, or None for nothing."""
    parts = shlex.split(raw.strip())  # Terminal quotes or backslash-escapes a dragged path
    if len(parts) > 1:
        raise ValueError("Drop one folder only")
    return os.path.expanduser(parts[0]) if parts else None


def copied(n, left, failed):
    """The notice after a copy that is not the whole folder: its title, and at most two lines."""
    text = textwrap.wrap(columns("Left out: " + ", ".join(left)), 76, max_lines=1 if failed else 2, placeholder=" and more") if left else []
    return (f"Copied {n} file{'s' * (n != 1)}, {len(failed)} failed" if failed else
            f"Copied {n} file{'s' * (n != 1)}. Links, .git and folders critter makes itself stay out"), "\n".join([cut(f, 76) for f in failed[:1]] + text)


def new_project(win, kit):
    """Ask for a name and an optional folder, create the project. Returns its name, or None if cancelled."""
    err = ""
    while True:  # name
        name = ask(win, "New project name", "Lower-case letters, digits and hyphens, like client-site", err)
        if not name:
            return None
        err = state.valid_project_name(name.strip(), state.list_projects(kit)) or ""
        if not err:
            name = name.strip()
            break
    err = ""
    while True:  # source folder, then create
        raw = ask(win, "Folder with the project's files", "Drag a folder here from Finder, or press Enter for none", err)
        if raw is None:
            return None
        try:
            src = one_folder(raw)
            src = state.check_source(src) if src else None
        except ValueError as e:
            err = str(e)
            continue
        break
    proj = os.path.join(kit, "projects", name)
    problem, code = "", 0
    os.makedirs(os.path.join(kit, "projects"), exist_ok=True)  # a fresh install has none
    try:  # exit 1 = folders and brain exist but the first commit was blocked; anything else is fatal
        r = subprocess.run([os.path.join(kit, "scripts", "new-project.sh"), "projects/" + name], cwd=kit,
                           stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
        code = r.returncode
        if code:
            problem = (r.stderr.strip().splitlines() or ["exit %d" % code])[-1]
    except (OSError, subprocess.TimeoutExpired) as e:
        problem, code = str(e), -1
    if problem and not (code == 1 and os.path.isdir(proj) and not os.path.islink(proj)):
        notice(win, "Could not create the project", problem)
        return None
    if problem:
        notice(win, "Project created, with a warning", problem)
    try:  # its egg. Without one, the first opening lays it
        subprocess.run([sys.executable, os.path.join(kit, "scripts", "critters", "keep.py"), proj, "--open"], stdin=subprocess.DEVNULL, capture_output=True, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        pass
    n = failed = 0
    if src:
        wait(win, "Copying files, please wait...")  # a big folder takes minutes
        try:
            n, left, failed = state.copy_into(src, proj, kit)
        except ValueError as e:
            left, failed = [], [str(e)]
        curses.flushinp()  # what was pressed meanwhile is no answer to what comes now
        if left or failed:
            notice(win, *copied(n, left, failed))
    if not n and not failed:
        reveal(proj)
    return name


def page(win, lines, heads=(0,), yes=("ENTER", "Continue"), no=("Q", "Go back"), any_no=False, tall=False):
    """A page to read, with the arrow keys when it is long; True on the yes key, False on Q or Esc (any_no: on any other key).
    tall: one that is longer than PAGE starts at the top of the window, and uses 22 lines."""
    row, height, gap = (0, 22, 1) if tall and len(lines) > PAGE else (2, PAGE, 2)  # above the text, of it, below it
    top, end = 0, max(0, len(lines) - height)
    accept = (10, 13, curses.KEY_ENTER) if yes[0] == "ENTER" else (ord(yes[0]), ord(yes[0].lower()))
    curses.flushinp()  # a key pressed before the page was up is not an answer to it
    up = time.monotonic()
    win.timeout(-1)
    try:
        while True:
            clear(win)
            size = win.getmaxyx()
            fits = state.fits(size[1], size[0])
            if fits:
                w = centred(win)
                for i, line in enumerate(lines[top:top + height]):
                    put(w, i + row, 2, line, C(TEXT) | curses.A_BOLD if i + top in heads else C(TEXT))
                y = min(len(lines), height) + row + gap
                x = max(22, 2 + len(yes[0]) + 3 + len(yes[1]) + 5)  # 5 columns after the first button, so a long one is not cut off
                cap(w, y, 2, *yes); cap(w, y, x, *no)
                if end:
                    cap(w, y, max(42, x + len(no[0]) + 3 + len(no[1]) + 5), "↑↓", "read more")
            else:  # no yes to a page that is cut off
                put(win, 0, 0, "Make the window bigger (80×24)")
            win.refresh()
            k = win.getch()
            if k == curses.KEY_MOUSE:
                hit = clicked()
                if hit is None or time.monotonic() - up < .5:  # a double click on a tank may still be going on
                    continue
                k = ord(hit)
            if k in accept:
                if fits:
                    return True
            elif k in (ord("q"), ord("Q"), 27) or any_no and k not in (-1, curses.KEY_RESIZE):
                return False
            top = min(max(top + {curses.KEY_UP: -1, curses.KEY_DOWN: 1}.get(k, 0), 0), end)
    finally:
        win.timeout(250)


def shown(text):
    """Text from a file or a file's name: nothing in it may move the cursor or run past the window."""
    return "".join(c if c.isprintable() else "?" for c in text)


def check_proxy(win, st):
    """A proxy on this Mac that stays on cuts apps off, long after what set it has gone."""
    found = [p for p in status.local_proxies() if p not in st.proxy_left]
    if not found:
        return
    lines = ["A proxy on this Mac is on", "", "Every app here sends its internet traffic to an address on this Mac:", "",
             *dict.fromkeys(shown(f"- {service}: {address}")[:76] for service, _, address in found), "",
             "If nothing answers there, apps such as Claude cannot connect. Turn it off,", "unless you run a proxy of your own."]
    if not page(win, lines, yes=("Y", "Turn it off"), no=("ESC", "Leave it on")):
        st.proxy_left += found
    elif not status.proxies_off(found):
        for service in dict.fromkeys(p[0] for p in status.local_proxies() if p in found):
            notice(win, "The proxy is still on", textwrap.fill(f"Turn it off in System Settings > Network > {shown(service)[:40]} > Details > Proxies.", 76))


def no_sandbox_warning(win, name):
    return page(win, [f"Open {shown(name)[:40]} without the sandbox?", "",
                      "This is a local AI model that rarely refuses, and it makes mistakes.",
                      "Without the sandbox it can do anything you can do on this Mac:", "",
                      "- read, change and delete your files, in every project and on other drives",
                      "- read passwords and keys saved in files, and send them over the internet",
                      "- open apps, change settings, and change critter itself", "",
                      "Closed to it: the folders with your Claude skills, the saved proxy login",
                      "and the project's Tor and proxy chats. That stops an ordinary read only.", "",
                      "A bad web page could trick it into any of this. Copy your files first.",
                      "Tor and the proxy are off: websites will see this Mac's own IP address.",
                      "All this lasts until you leave the project, new chats included."], yes=("Y", "Open without the sandbox"), no=("ESC", "Go back"))


def read_note():
    """What state.BEFORE holds: None when there is none, {} when it cannot be read."""
    try:
        with open(state.BEFORE, encoding="utf-8") as f:
            note = json.load(f)
        if (isinstance(note["kit"], str) and isinstance(note["pid"], int) and isinstance(note["files"], dict)
                and all(isinstance(f, str) for f in note.setdefault("tracked", [])) and isinstance(note.setdefault("commit", ""), str)):
            return note
    except FileNotFoundError:
        return None
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        pass
    return {}


def save_note(kit, note, pid):
    """pid: the window whose session is open, or 0 when the files still wait for an answer."""
    os.makedirs(os.path.dirname(state.BEFORE), exist_ok=True)
    with open(state.BEFORE + ".new", "w", encoding="utf-8") as f:
        json.dump({**note, "kit": kit, "pid": pid}, f)
    os.replace(state.BEFORE + ".new", state.BEFORE)


def git_out(kit, *args):
    """What git prints, "" on a failure. Asked before the session only: git runs what .git/config names."""
    try:
        r = subprocess.run(["git", "-C", kit, *args], stdin=subprocess.DEVNULL, capture_output=True)
    except OSError:
        return ""
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""


def drop_note():
    try:
        os.unlink(state.BEFORE)
    except OSError:
        pass  # it is then looked at again next time


def held(note):
    """Is another window's session without the sandbox open? The command too: after a restart of the Mac the number may be another program's."""
    return bool(note) and note["pid"] not in (0, os.getpid()) and "dash/ui.py" in subprocess.run(
        ["/bin/ps", "-o", "command=", "-p", str(note["pid"])], capture_output=True, text=True, errors="replace").stdout


OTHER_WINDOW = ("Another window has a project open without the sandbox", "Close that session first, so that critter can check its files after it.")


def note_files(win, kit):
    """Before a session without the sandbox: the note that critter's files are compared with afterwards, also saved for when this window is closed.
    Files that still wait for an answer keep their earlier note. None, after saying why, when the session must not open."""
    wait(win, "Noting critter's files...")
    note = read_note()  # again: the warning may have stood there while another window opened one
    if held(note):
        return notice(win, *OTHER_WINDOW)
    if note is not None and (not note or note["kit"] != kit and os.path.isdir(note["kit"])):
        return notice(win, "Not opened: an earlier session is not settled", "Start critter again: press Y on its page, or put the files back.")
    note = note or {"files": state.fingerprint(kit), "commit": git_out(kit, "rev-parse", "HEAD").strip(),
                    "tracked": git_out(kit, "ls-tree", "-r", "-z", "--name-only", "HEAD").split("\0")[:-1]}  # the files git can put back
    try:
        save_note(kit, note, os.getpid())
    except OSError as e:
        return notice(win, "Not opened: critter could not note its files", shown(str(e)))
    return note


def restore_lines(kit, names, intro, commit=""):
    """The command that puts these files back, or with names=None all of them. A long path to critter is left to the reader.
    commit: the one from before the session, as the AI may have committed its changes. Shortened, so that the names fit beside it."""
    commit = commit[:12] if re.fullmatch(r"[0-9a-f]{40,64}", commit) else "HEAD"
    prefix, where = f"  git -C {shlex.quote(kit)} checkout {commit} -- ", " in Terminal:"
    if len(prefix) + 1 > 76 or not kit.isprintable():
        prefix, where = f"  git checkout {commit} -- ", " in critter's folder:"
    command = prefix + " ".join(map(shlex.quote, names or []))
    if names and len(command) <= 76 and command.isprintable():
        return [intro + where, command]
    return [intro + where, prefix + ".", "This also undoes your own edits to critter's files."]


def change_lines(names, kit, tracked, commit="", back=False):
    """The page about changed files, in at most 22 lines: what runs first is named first. back: a key leads to the main screen."""
    names = sorted(names, key=lambda n: 0 if n.startswith(".git/") else 1 if n.startswith("scripts/") else 2)
    in_git = bool(names) and names[0].startswith(".git/")
    new = any(n.endswith(" (new)") for n in names)
    old = [n.removesuffix(" (gone)") for n in names if not n.endswith(" (new)") and not n.startswith(".git/")]
    tracked = set(tracked)
    ours = [n for n in old if n in tracked]
    advice = ["First put right what is under .git/, as git itself runs it: delete new",
              "files in .git/hooks, and look through .git/config."] if in_git else []
    advice += restore_lines(kit, ours, "Put files back", commit) if ours else []
    if len(ours) < len(old):
        advice.append("Files that git does not track cannot be put back this way.")
    if new:
        advice.append("Then delete those marked (new)." if ours else "Delete those marked (new).")
    # ascii: a wide character takes two columns
    names = [shown(n.encode("ascii", "replace").decode()) for n in names]
    names = [n if len(n) <= 76 else "..." + n[-73:] for n in names]
    if len(names) > 12:
        names = names[:11] + [f"and {len(names) - 11} more."]
    last = f"Any other key goes {'back to critter' if back else 'on'}. The page comes back when critter starts."
    lines = ["Files of critter changed while the sandbox was off", "", *names, "", *advice, "", last]
    if len(lines) > 22:
        del lines[-2], lines[1]
    return lines


def check_files(win, kit, note, back=False):
    """After such a session: names what changed. True when nothing did, or the user says the changes are theirs.
    Otherwise the note stays, and the page comes back."""
    wait(win, "Checking critter's files...")
    names = state.changed(note["files"], state.fingerprint(kit))
    go = not names or page(win, change_lines(names, kit, note["tracked"], note["commit"], back), yes=("Y", "These changes are mine"),
                           no=("ESC", "Back to critter" if back else "Go on"), any_no=True, tall=True)
    if not held(read_note()):  # another window's session may have begun while the page stood here
        if go:
            drop_note()
        else:
            try:
                save_note(kit, note, 0)  # from memory: the session may have changed or removed the file
            except OSError:
                pass
    return go


def check_left(win, kit):
    """The check that an earlier session left open. False while another window's session without the sandbox is open."""
    note = read_note()
    if note is None:
        return True
    if held(note):
        return False
    if not note:
        if page(win, ["critter cannot check its files", "", "Its note from before a session without the sandbox is damaged.", "",
                      *restore_lines(kit, None, "If in doubt, put files back"), "", "Any other key goes on. The page comes back when critter starts."],
                yes=("Y", "Forget the note"), no=("ESC", "Go on"), any_no=True) and not held(read_note()):
            drop_note()
        return True
    check_files(win, note["kit"] if os.path.isdir(note["kit"]) else kit, note)  # its own kit, or this one when that was moved
    return True


def number(versions):
    return versions[0][1].split()[0]


def notes(versions):
    """Versions as lines for a page, and which of them are headings."""
    lines, heads = [], []
    for _, title, items in versions:
        heads.append(len(lines))
        lines.append("Version " + title)
        for item in items:
            lines += textwrap.wrap(item, 74, initial_indent="  ", subsequent_indent="    ")
        lines.append("")
    return lines[:-1], heads


def offer_update(win, st, new):
    """True for yes. U and not Enter: this page comes up by itself, maybe just as Enter is pressed to open a project."""
    lines, heads = notes(new)
    intro = [f"critter {number(new)} is ready. You have {number(st.history)}.", "",
             "It takes a few minutes and stops the AI model, so finish open chats first.", ""]
    return page(win, intro + lines, [0] + [h + len(intro) for h in heads], ("U", "Update now"), ("ESC", "Later"))


def explainer(win):
    return page(win, open(os.path.join(HERE, "tor_explainer.txt"), encoding="utf-8").read().splitlines(), (0, 5))


# The first part of the proxy page, for each route through the proxy.
ROUTE = {"proxy": ["Websites see the proxy's address. The proxy company sees yours."],
         "tor-proxy": ["Websites see the proxy's address. The proxy company sees a Tor address.",
                       "UDP skips Tor: once the AI uses it, the company sees your home address too."]}
# Who sees the home IP address once a switch has made this route.
SEES = {"open": "Websites will see this Mac's own IP address.", "tor": "Websites will see a Tor address in place of the proxy's.",
        "proxy": "The proxy company will see this Mac's own IP address.",
        "tor-proxy": "The proxy company will see the sites, and this Mac's own IP address once UDP is used."}
SEES_ON = "The proxy company will see the sites, and this Mac's own IP address."  # turning it on, straight


def proxy_page(win, st, net):
    """The page before the first chat of a run on each route through the proxy. True to go on."""
    if net not in ROUTE or net in st.shown:
        return True
    rest = open(os.path.join(HERE, "proxy_explainer.txt"), encoding="utf-8").read().splitlines()
    if not page(win, ["Proxy mode", "", *ROUTE[net], "", *rest]):
        return False
    st.shown.add(net)
    return True


def route_pages(win, st):
    """The pages before the first chat of a run on this route. True to go on."""
    if "tor" in st.net and not st.explained:
        st.explained = explainer(win)
        if not st.explained:
            return False
    return proxy_page(win, st, st.net)


def proxy_login(win):
    """The login box. True when it ends with a login saved; False on Esc, or when the login was removed."""
    err = "A login is saved. Type remove to delete it." if state.has_proxy_login() else ""
    while True:
        typed = ask(win, "Proxy login", "Paste it as address:port:username:password (choose SOCKS5 on their page).\n"
                    "It is saved on this Mac, for every project. The AI cannot read it.", err, keys=(("ENTER", "Save"), ("ESC", "Cancel")), mask=True)
        if not typed:
            return False
        try:
            state.save_proxy_login(typed)
        except ValueError as e:
            err = str(e)
            continue
        except OSError as e:
            notice(win, "The proxy login was not changed", str(e))
            return False
        return state.has_proxy_login()


def apply_request(win, st, what, on):
    """Do what the sidebar asked for. The AI can ask too, so what exposes something needs Y here: a stray Enter does nothing."""
    tor, proxy = (on, st.proxy) if what == "tor" else (st.tor, on)
    if (tor, proxy) == (st.tor, st.proxy):
        return
    net, name, to, was = state.net_name(tor, proxy), "Tor" if what == "tor" else "the proxy", "on" if on else "off", "off" if on else "on"
    if on and what == "proxy" and not (state.has_proxy_login() or proxy_login(win)):
        return
    if on and what == "tor":  # turning Tor on exposes nothing
        st.explained = st.explained or explainer(win)
        if not st.explained:
            return
    elif not page(win, [f"Turn {name} {to}?", "", *textwrap.wrap(SEES_ON if (what, on, net) == ("proxy", True, "proxy") else SEES[net], 76), "The AI can still see what was said and found in this chat."],
                  yes=("Y", f"Turn {name} {to}"), no=("ESC", f"Keep {name} {was}")):
        return
    if not proxy_page(win, st, net):
        return
    st.lists[st.name] = st.lists.get(st.name) or st.net  # the chat stays in the list it began in
    st.tor, st.proxy = tor, proxy


def performance_page(win, kit, st):
    """What performance mode is about to stop, from start.sh's dry run, which stops nothing."""
    wait(win, "Checking which apps are open...")
    argv, env = state.start_command(st, kit)
    found = {}
    try:
        r = subprocess.run(argv, env={**os.environ, **env, "START_DRYRUN": "1"}, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
        found = dict(l.split(": ", 1) for l in r.stdout.splitlines() if ": " in l)
    except (OSError, subprocess.TimeoutExpired):
        pass
    apps = found.get("would quit", "Could not list them: every open app that is not on the keep list.") or "None are open."
    lines, heads = ["Performance mode quits these apps", *textwrap.wrap(apps, 76, max_lines=6)], [0]
    background = found.get("would stop services", "").split() + found.get("would stop agents", "").split()
    if background:
        heads.append(len(lines) + 1)
        lines += ["", "and stops these background programs", *textwrap.wrap(", ".join(background), 76, max_lines=5)]
    return page(win, lines + ["", "Save your work first. Terminal, Finder, and VPN, password, security and",
                              "sync apps stay open. It may ask for your Mac password."], heads)


def low_power(kit):
    """Low Power Mode as "<AC> <battery>", 1 for on."""
    out = subprocess.run(["pmset", "-g", "custom"], capture_output=True).stdout
    return subprocess.run([os.path.join(kit, "scripts", "start.sh"), "--lpm-parse"], input=out, capture_output=True).stdout.decode().strip()


def restore_low_power(kit, st):
    """Undo what performance mode did to it. Outside curses: this may ask for the Mac password."""
    if st.lpm and "1" in st.lpm:
        ac, batt = ("1" if was + now == "10" else "0" for was, now in zip(st.lpm.split(), low_power(kit).split()))
        subprocess.run([os.path.join(kit, "scripts", "start.sh"), "--lpm-restore"],
                       env={**os.environ, "PERF_RESTORE_LPM_AC": ac, "PERF_RESTORE_LPM_BATT": batt})
        if os.path.exists(LPM_NOTE):
            os.unlink(LPM_NOTE)
    st.lpm, st.kept = None, False


def ready(win, kit, name):
    """Can a project open now? Says why not."""
    if os.path.exists(os.path.join(kit, ".git", "critter-update")):  # half of its files may be new, and in a session without the sandbox they would count as changes
        notice(win, "Not opened: critter is updating in another window", "Wait until it has finished, then close this window and open critter again.")
    elif not os.path.isdir(os.path.join(kit, "projects", name)):  # agent.sh would make it anew
        notice(win, f"{cut(name, 40)} is not there any more", "Its folder was moved, renamed or deleted.")
    else:
        return True
    return False


def save(win, st):
    try:
        st.save()
    except OSError as e:
        notice(win, "Tor and the proxy will not stay as they are now", f"The switches of {cut(st.name, 40)} could not be saved: {e.strerror}")


def session(win, kit, st, chat):
    """Lend the terminal to start.sh and OpenCode until the project is left. Returns the switch the sidebar asked for, or None."""
    name = st.name
    save(win, st)  # the window may be closed on the chat
    state.take_request(kit, name)  # drops one left from before
    curses.endwin()
    # Ctrl-C stops what runs in front, not critter. A function, since an ignored signal would be ignored by start.sh too.
    before = signal.signal(signal.SIGINT, lambda *a: None)
    try:
        if not st.perf:
            restore_low_power(kit, st)
        elif st.lpm is None:
            st.lpm = low_power(kit)
            if "1" in st.lpm:
                os.makedirs(os.path.dirname(LPM_NOTE), exist_ok=True)
                with open(LPM_NOTE, "w") as f:
                    f.write(f"{os.getpid()} {st.lpm}")
        tty = termios.tcgetattr(0)
        argv, env = state.start_command(st, kit, chat)
        code = subprocess.run(argv, env={**os.environ, **env}).returncode
        stopped = code in (130, -signal.SIGINT)  # Ctrl-C while starting: performance mode may be half set up
        st.kept = st.perf and (st.kept or not stopped)
        termios.tcsetattr(0, termios.TCSAFLUSH, tty)
        print("\x1b]0;critter\x07", end="", flush=True)  # agent.sh puts Tor in the title
        if code and not stopped:
            print(RESET + "\nPress Enter to go back to critter. ", end="", flush=True)
            sys.stdin.readline()
    finally:
        signal.signal(signal.SIGINT, before)
    win.clearok(True)  # draw everything again
    return None if code else state.take_request(kit, name)


def run(win, kit, st):
    try:
        curses.curs_set(0)
    except curses.error:
        pass
    curses.mousemask(curses.BUTTON1_PRESSED)
    curses.mouseinterval(0)  # a press counts at once
    win.bkgd(" ", C(TEXT))  # our own black behind everything, so a light Terminal theme reads the same
    check_left(win, kit)  # before the poller runs any of critter's scripts
    poller = Poller(st.history)
    poller.start()
    st.recall(st.projects)
    learn(st, kit, st.projects)
    win.timeout(250)
    check_proxy(win, st)
    while True:
        save(win, st)
        st.recall([st.name] * bool(st.name))  # only here: a project opens as the screen said
        refresh(st, kit, st.name)
        draw(win, st, poller.snap)
        k, new = win.getch(), poller.snap["updates"]
        if new and not st.offered and not os.path.exists(state.BEFORE):
            action = "update"  # once by itself; a key pressed just now is dropped
        elif k == -1:
            continue
        else:
            key = pressed(k)
            action = st.pick(key) if isinstance(key, int) else st.handle_key(key)
        if action == "quit":
            check_proxy(win, st)
            return
        if action == "update" and new:
            st.offered = True
            check_left(win, kit)  # shows what waits, or drops a note that no longer differs
            # An update's new files would count as changes, and "delete those marked (new)" would break it.
            yes = not os.path.exists(state.BEFORE) and offer_update(win, st, new)
            if os.path.exists(state.BEFORE):  # also one that another window wrote while the offer stood here
                notice(win, "The update waits", "Files of critter changed while the sandbox was off, or may be changing now.\nAnswer first: opening without the sandbox or the next start shows the page.")
            elif yes:
                return "update"
        if action == "history" and (st.history or poller.snap["warn"]):
            lines, heads = notes(st.history)
            warn = textwrap.wrap(poller.snap["warn"] or "", 76)
            page(win, warn + [""] * bool(warn) + lines, [h + len(warn) + bool(warn) for h in heads])
        if action == "critters":
            critters.pages(win, kit, st.name, st.still)
            learn(st, kit, [st.name] * bool(st.name))  # it may have retired
        if action == "new":
            net, made = state.net_name(st.tor, st.proxy), new_project(win, kit)
            refresh(st, kit, made or st.name)
            if made:  # as the screen showed, and nothing of an earlier project with this name
                st.nets[made], st.lists[made] = net, ""
        if action == "output":
            show_output(kit, st.name)
        if action == "stop-model" and (poller.snap["model"] or {}).get("state") in ("ready", "loading"):
            if ask(win, "Stop the AI model?", "This frees its memory. Any open session stops answering.", typed=False,
                   keys=(("ENTER", "Stop it"), ("ESC", "Keep it running"))) is not None:
                wait(win, "Stopping the AI model...")
                subprocess.run([os.path.join(kit, "scripts", "start.sh"), "--stop-model"], stdin=subprocess.DEVNULL, capture_output=True)
                curses.flushinp()  # Enter pressed meanwhile would load it again
        if action == "login":
            had = state.has_proxy_login()
            proxy_login(win)
            if "proxy" in st.net and had and not state.has_proxy_login():  # with S off it stays as it was: nothing then opens without a login
                st.proxy = False
                st.lists.pop(st.name, None)
        if action == "proxy":
            was = "proxy" in st.net
            on = not was and (state.has_proxy_login() or proxy_login(win))
            if on != was:
                st.proxy, st.sandbox = on, True
                st.lists.pop(st.name, None)  # back to the list of the mode chosen
        if action == "no-sandbox":
            if not check_left(win, kit):
                notice(win, *OTHER_WINDOW)
            elif no_sandbox_warning(win, st.name):
                action = "start"
        if action == "start":
            if not route_pages(win, st):
                continue
            if st.perf and not st.kept and not performance_page(win, kit, st):
                continue
            poller.paused, chat = True, ""
            while ready(win, kit, st.name):
                sandbox, before = st.sandbox, None if st.sandbox else note_files(win, kit)  # says itself why not
                if not sandbox and before is None:
                    break
                asked = session(win, kit, st, chat)
                st.sandbox = True  # off for one opening only, however that ended. With it Tor and the proxy are back as they were
                if not sandbox and not check_files(win, kit, before, back=bool(asked)):  # before anything of critter runs again
                    asked = None
                if not asked:
                    break
                if not sandbox:
                    st.lists[st.name] = "open"  # that chat is in the ordinary list (agent.sh)
                what, on, chat = asked
                apply_request(win, st, what, on)  # a no opens the chat again as it was
                if not route_pages(win, st):  # one from before S that was not read yet
                    break
            learn(st, kit, [st.name])
            check_proxy(win, st)
            poller.paused = False


def end_tor(kit):
    """Tor goes with the last window of critter. In a session of its own, as this window is about to go."""
    subprocess.Popen([os.path.join(kit, "scripts", "start.sh"), "--end-tor", str(os.getpid())], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def main():
    kit = os.path.realpath(sys.argv[1]) if len(sys.argv) > 1 else os.path.realpath(os.path.join(HERE, "..", ".."))
    try:
        locale.setlocale(locale.LC_ALL, "")
    except locale.Error:  # the shell names one macOS lacks, such as en_US.utf8 from a Linux profile
        locale.setlocale(locale.LC_ALL, "en_US.UTF-8")
    st = state.State(state.list_projects(kit))
    st.history = state.history(kit)
    try:
        with open(LPM_NOTE) as f:
            pid, was = f.read().split(" ", 1)
        os.kill(int(pid), 0)  # that window is still open and puts it back itself
    except ProcessLookupError:
        st.lpm = was
    except (OSError, ValueError):
        pass
    st.still = subprocess.run(["defaults", "read", "com.apple.universalaccess", "reduceMotion"], capture_output=True).stdout.strip() == b"1"
    cols, rows = os.get_terminal_size()
    if rows < ROWS or cols < COLS:  # once: a window made smaller later stays so
        print(f"\x1b[8;{max(rows, ROWS)};{max(cols, COLS)}t", end="", flush=True)
    def closed(*_):  # the window's red button
        end_tor(kit)
        signal.signal(signal.SIGHUP, signal.SIG_DFL)
        os.kill(os.getpid(), signal.SIGHUP)
    signal.signal(signal.SIGHUP, closed)
    os.environ.setdefault("ESCDELAY", "25")  # ms; curses waits a whole second after Esc
    try:
        try:
            action = curses.wrapper(run, kit, st)  # endwin runs on return
        finally:
            end_tor(kit)
            restore_low_power(kit, st)
    except KeyboardInterrupt:
        return 130
    if action == "update":
        script = os.path.join(kit, "scripts", "update.sh")
        os.execv(script, [script])
    return 0


if __name__ == "__main__":
    sys.exit(main())
