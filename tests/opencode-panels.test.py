"""critter's panels and the way back to the launcher, in the real OpenCode. Usage: python3 tests/opencode-panels.test.py"""
import glob, html, http.server, io, json, os, re, sqlite3, threading, time

from opencode_screen import INK, READY, T, Model, OpenCode, check, critter, moves, request, run


WARN, TEXT, WIDE = INK["warn"], INK["text"], 42  # WIDE: columns of the sidebar
GOAL = "- Launch the new client site by February, with a booking form and one page for each service."  # three lines in the sidebar


class Connector(Model):
    """An MCP server without tools. /login wants a sign-in, the rest answers once `go` is set."""
    go = threading.Event()

    def do_GET(self): self.send_error(405)

    def do_POST(self):
        b = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if self.path == "/login": return self.send_error(401)
        self.go.wait(20)
        got = {"initialize": {"protocolVersion": "2025-11-25", "capabilities": {"tools": {}}, "serverInfo": {"name": "stand-in", "version": "1"}}, "tools/list": {"tools": []}}.get(b["method"])
        if got: self.reply(json.dumps({"jsonrpc": "2.0", "id": b["id"], "result": got}), "application/json")
        else: self.send_response(202); self.end_headers()


class Asks(Model):
    """The AI asks a question, and goes on once it has the answer."""
    def answer(self, said, sums, tools, out):
        if not tools or not said: return super().answer(said, sums, tools, out)
        ask = {"questions": [{"question": "Which colour?", "header": "Colour", "options": [{"label": "Red", "description": "Like a barn"}]}]}
        out({"tool_calls": [{"index": 0, "id": "c1", "type": "function", "function": {"name": "question", "arguments": json.dumps(ask)}}]}); out({}, "tool_calls")


class Counts(Model):
    """Counts how often the sidebar asks whether the model is there."""
    def do_GET(self):
        self.server.asked = getattr(self.server, "asked", 0) + (self.path == "/health"); super().do_GET()


class Keeps(Model):
    """Keeps the text of what the AI is sent; a request for a name is left out."""
    def answer(self, said, sums, tools, out):
        if tools: self.server.got.append("\n".join(m["content"] if isinstance(m["content"], str) else json.dumps(m["content"], ensure_ascii=False) for m in self.chat if m.get("content")))
        super().answer(said, sums, tools, out)

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"])); self.rfile = io.BytesIO(body); self.chat = json.loads(body)["messages"]; super().do_POST()


def side(o): return [r[o.cols - WIDE:] for r in o.screen().split("\n")]


def boxes(o):
    """The boxes of the sidebar as (title, first row, last row)."""
    rows = side(o); tops = [(re.match(r"═ (.+?) ═", r[3:]), y) for y, r in enumerate(rows) if r[2:3] == "╔"]
    return [(t[1] if t else "", y, next((n for n in range(y, len(rows)) if rows[n][2:3] == "╚"), None)) for t, y in tops]


def painted(o):
    """Whether every cell of the sidebar has critter's own background; the bars have others, and the tank (half blocks) its own."""
    own = {INK[k] for k in ("screen", "track", "text", "warn")}
    return all(p[0] in own for r, q in zip(o.cells[1:], o.pens[1:]) for ch, p in zip(r[o.cols - WIDE:], q[o.cols - WIDE:]) if ch != "▄") and {p[0] for r in o.pens[1:] for p in r[o.cols - WIDE:][:2] + r[-2:]} == {INK["screen"]}


def cut(o, *texts):
    """Those of the texts that do not end inside a border."""
    return [t for t in texts if not any(re.search("║ *" + re.escape(t) + r"[^║]*║", re.sub(" +", " ", r)) for r in side(o))]


def sidebar():
    web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Connector); web.daemon_threads = True; threading.Thread(target=web.serve_forever, daemon=True).start()
    at = lambda url, **more: {"type": "remote", "protocol": "legacy", "url": url, **more}; here = f"http://127.0.0.1:{web.server_port}"
    o = OpenCode("sidebar", goal=GOAL, mcp={"docs": at(here), "gone": at("http://127.0.0.1:9"), "mail-and-calendar": at(here + "/login"), "switched-off": at(here, disabled=True)})
    has = lambda name, state: lambda s: re.search(rf"║ {name} +{state} +║", s)
    o.until(READY); o.type("hello"); o.until("52,430 of")
    check(all(o.until(has(*r)) for r in (("docs", "○ connecting"), ("gone", "○ error"), ("mail-and-ca…", "○ sign in"))), "the status has a row for each connector, a long name cut")
    check("switched-off" not in o.screen() and "Connected" not in o.screen() and "Disabled" not in o.screen(), "none for a disabled one, and OpenCode's own block does not repeat them")
    ink = {w: o.pens[y][r.index(w)][2] for y, r in enumerate(o.screen().split("\n")) for w in ("○ error", "○ sign in", "○ connecting") if w in r}
    check([ink.get(w) for w in ("○ error", "○ sign in", "○ connecting")] == [WARN, WARN, TEXT], "error and sign in are warnings")
    Connector.go.set(); check(o.until(has("docs", "● connected")), "a row follows its connector live")
    o.until(lambda s: "Open MCP servers" not in s)  # OpenCode's own pop-ups about them cover the top
    now = boxes(o); check([b[0] for b in now] == ["GOAL", "STATUS", "CONTEXT"] and "◄ PROJECTS ═╝" in side(o)[now[1][2]], f"without a critter the sidebar has its goal, its status with the way back on its edge, and its context, in this order {now}")
    check(now[2][2] == 38 and all(a[2] + 1 == b[1] for a, b in zip(now, now[1:])) and not "".join(side(o)[1:now[0][1]]).strip() and "client-site" not in "\n".join(side(o)), "they stand on the bottom, with one empty row below them, no gap and no project path")
    check(painted(o), "the whole sidebar has one background")
    check(re.match(r"═══╗", side(o)[now[0][1]][35:]) and all(r[-3:] == "   " for r in side(o)[1:]), "the boxes leave three columns free on the right")
    o.click("○ error"); check(o.until("Search MCP servers", 3), "a click on a connector opens OpenCode's list"); o.close()


class Full(Model):
    """Every reply fills the chat."""
    used = 200000


def brain():
    """The status says how much the project's brain holds."""
    b = f"{T}/brain/projects/client-site/brain"
    def write(name, n): f = f"{b}/notes/{name}.md"; os.makedirs(os.path.dirname(f), exist_ok=True); open(f, "w").write("x" * n)
    write("a", 3050); open(b + "/INDEX.md", "w").write("".join(f"## {part}\n\n" for part in "Goal Doing Next Done Decisions Notes".split()))
    o = OpenCode("brain"); o.until(READY); o.type("hello"); o.until("52,430 of")
    shows = lambda text: o.until(lambda s: re.search(f"║ Brain +{text} +║", s), 8)
    check(shows("3.1K chars"), "the status says how much the brain holds")
    write("old/b", 41000); os.symlink(f"{b}/notes/old/b.md", b + "/notes/link.md"); check(shows("44K chars"), "files in folders of notes/ count, links do not")
    write("c", 1_150_000); check(shows("1.2M chars"), "a big one, too"); o.close()


def panel_order():
    o = OpenCode("order", goal="- Launch the site by February.", live=critter("Mapmoth")); o.until(READY); o.type("hello"); o.until("74%")
    def fits(rows):
        now = boxes(o); gap = "".join(side(o)[now[0][2] + 1:now[1][1]]) if len(now) == 3 else "?"
        return [b[0] for b in now] == ["IDLE", "GOAL", "STATUS"] and now[0][1] == 2 and not gap.strip() and now[2][1] == now[1][2] + 1 and now[2][2] == rows - 2 and "◄ PROJECTS ═╝" in side(o)[rows - 2] and painted(o)
    check(o.until(lambda s: fits(40), 3), f"at 40 rows the critter is at the top, the rest at the bottom, the free rows between them {boxes(o)}")
    check(o.pens[5][o.cols - WIDE - 1][0] != INK["screen"] and o.pens[5][o.cols - WIDE][0] == INK["screen"], "narrow: the sidebar has 42 of 140 columns, the chat 98")
    o.resize(140, 48); check(o.until(lambda s: fits(48), 5), f"and after growing to 48 {boxes(o)}")
    o.resize(140, 30); o.until("ctrl+p")
    check(o.until(lambda s: " IDLE " in side(o)[2] and "Memory" not in s and "◄ projects" in s, 5), "at 30 rows the rest is cut below, and the bottom line still has the way back")
    os.write(o.fd, b"\x1b[<65;115;10M" * 9); check(o.until("║ Brain", 3) and "◄ PROJECTS" in side(o)[28] and " IDLE " not in o.screen(), "the wheel scrolls to the rest"); o.close()


def nothing_cut_off():
    """The longest texts there can be."""
    web = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Connector); web.daemon_threads = True; threading.Thread(target=web.serve_forever, daemon=True).start()
    mail = {"mail-and-calendar": {"type": "remote", "protocol": "legacy", "url": f"http://127.0.0.1:{web.server_port}/login"}}
    o = OpenCode("uncut", server=Full, mcp=mail, goal=GOAL, live=critter("Worldwright", done=1), CRITTER_SANDBOX="off", CRITTER_SWITCH=f"{T}/uncut.req")
    o.until(READY); o.resize(140, 52); o.type("slow"); o.until("100%"); o.until("○ sign in"); o.click("[turn on]"); o.until("[stop the reply?]", 3)
    left = cut(o, "Worldwright, Myth", "Stamina 100%", "mail-and-ca… ○ sign in", "Sandbox SANDBOX OFF", "Tor OFF [stop the reply?]", "Methhead OFF [turn on]", "Performance OFF", "AI model ● 48 tok/s")
    check(not left and "service. ║" in re.sub(" +", " ", "\n".join(side(o))), f"no text in the sidebar is cut off {left}"); o.close()
    o = OpenCode("full", server=Full, goal=GOAL); o.until(READY); o.type("hello"); o.until("200,000 of")
    check(not cut(o, "200,000 of 200,000 tokens (100%)"), "nor is a full context, without a critter"); o.close()


def name():
    """The chat's name is in its tab only. Every drawing counts, as it may not flash up either."""
    above = set()  # what the sidebar had above its first box
    each = lambda s: above.add("".join(r[o.cols - WIDE:] for r in s.split("\n")[1:]).split("╔═ GOAL")[0].strip()) if "╔═ GOAL" in s else None
    tab = lambda name, n=1: lambda s: s.split("\n")[0].count(name) == n
    def after(what, *signs):
        there = all([o.until(w) for w in signs]) and "◄ PROJECTS ═╝" in "\n".join(side(o))
        check(there and above == {""}, f"no name in the sidebar, not even for a moment: {what} {above - {''} or ''}"); above.clear()
    o = OpenCode("name"); o.each = each
    o.until(READY); o.type("hello"); after("a new chat", "Reply number one.", tab("A chat"))
    o.ctrl_x("n"); o.until("Ask anything"); o.type("second"); after("a second one", "Reply number one.", tab("A chat", 2))
    o.ctrl_x("1"); after("the first tab", "┃  hello"); o.ctrl_x("2"); after("the second tab", "┃  second")
    gone = lambda s: "◄ projects" in s and "STATUS" not in s
    o.resize(100, 40); o.until(gone); o.resize(140, 40); after("a narrow window and a wide one again", "STATUS")
    o.ctrl_x("b"); o.until(gone); o.ctrl_x("b"); after("the sidebar hidden and shown", "STATUS")
    o.type("/rename Garden shed"); after("a new name", tab("Garden shed"))
    o.resize(100, 40); after("the sidebar over the chat in a narrow window", "STATUS"); o.close()
    o = OpenCode("name", CRITTER_UI="1"); o.each = each; after("the next start", "Reply number one.", tab("Garden shed"), "STATUS"); o.close()


def animal():
    """The critter in its tank."""
    env = {"CRITTER_NET": "tor", "AGENT_PERF": "1"}
    o = OpenCode("animal", goal="- Launch the site by February.", live=critter("Nib"), **env)
    o.until(READY); o.type("work"); seen = []
    def note(s):
        now = next((w for w in ("THINKING", "DOING", "IDLE") if f" {w} " in s), None)
        if now and seen[-1:] != [now]: seen.append(now)
        return "DOING" in seen and seen[-1] == "IDLE"  # it may think again after the command
    check(o.until(note, 15) and seen.index("THINKING") < seen.index("DOING"), f"the critter goes from thinking to doing to idle {seen}")
    check(o.until("Launch the site by February.") and "not the goal" not in o.screen(), "the goal comes from the project's brain, that section only")
    def art(): return [pen for r, p in zip(o.cells, o.pens) for ch, pen in zip(r[98:], p[98:]) if ch == "▄"]
    check(len(art()) == 35 * 14 and all(pen[1] for pen in art()), "a Baby's tank is 14 lines, its half blocks underlined, so no thin lines show through")
    check(o.until("74%") and re.search("║ Nib, Baby +║", o.screen()) and "CONTEXT" not in o.screen(), "below it stand its name and the stamina, and there is no context box")
    o.live(critter("Panoptyr")); check(o.until("Panoptyr, Myth", 4) and o.until(lambda s: len(art()) == 35 * 21, 2), f"a Myth shows in full detail in a tank of 21 lines, and it follows the file {len(art())}")
    open(o.files[1], "r+").write("{half"); o.until(lambda s: False, 1.5); check("Panoptyr, Myth" in o.screen(), "a file that is just being written changes nothing")
    check(re.search(r"Tor +ON", o.screen()) and re.search(r"Performance +ON", o.screen()), "Tor and performance show as on")
    check(re.search(r"Memory +\d+ of \d+ GB", o.screen()) and "48 tok/s" in o.screen(), "memory and model speed show")
    check(o.until(lambda s: re.search(r"◄ projects +Tor +Perf +\d+/\d+ GB", s)), "the bottom line shows the same, short")
    o.type("/compact"); check(o.until("Stamina after the next reply"), "after a summary the stamina is unknown until the next reply")
    o.type("hello"); check(o.until("74%"), "and known again with it")
    o.click("◄ PROJECTS"); check(o.until(None, 5) and o.code == 0, "the sidebar button leaves"); o.close()


def tired():
    o = OpenCode("tired", server=Full, live=critter("Nib")); o.until(READY); o.type("hello")
    check(o.until(" WORN OUT ") and "║ Nib, Baby" in o.screen(), "a full chat wears the critter out")
    y = next(y for y, r in enumerate(side(o)) if "Stamina" in r); check(re.search("Stamina +0%", side(o)[y]) and o.pens[y][o.screen().split("\n")[y].index("0%")][2] == WARN, "and its stamina is a warning"); o.close()


def less_motion():
    o = OpenCode("still", live=critter("Nib"), CRITTER_STILL="1"); o.until(READY); o.type("hello"); o.until("74%"); o.until(" IDLE ")
    tank = lambda: [p[o.cols - WIDE:] for p in o.pens[3:17]]
    one = tank(); o.until(lambda s: False, 2); check(tank() == one, "with CRITTER_STILL=1 nothing moves"); o.close()
    o = OpenCode("moving", live=critter("Nib")); o.until(READY); o.type("hello"); o.until("74%"); o.until(" IDLE ")
    one = tank(); o.until(lambda s: False, 2); check(tank() != one, "without it, it does")
    drawn = [0]; o.each = lambda s: drawn.__setitem__(0, drawn[0] + 1); o.until(lambda s: False, 4); check(8 < drawn[0] < 32, f"while idle it is drawn 6 times a second, half as often as at work: {drawn[0]} in 4 s"); o.close()


def tank(o):
    """The pictures of the critter's tank in the sidebar: how much of it glows, as only an evolution does."""
    return sum(bool(c) and c[1] > 235 for r, q in zip(o.cells, o.pens) for ch, p in zip(r[o.cols - WIDE:], q[o.cols - WIDE:]) if ch == "▄" for c in (p[0], p[2]))


def glows(o, secs, least=90):
    """Whether the tank shows an evolution within this time."""
    return o.until(lambda s: tank(o) > least, secs)


def life(o): o.click("► LIFE"); return o.until("esc close", 5)


def evolves():
    """It waits for the button, and then everything happens in the sidebar."""
    o = OpenCode("evolves", live=critter("Nib")); o.until(READY); o.type("hello"); o.until("74%"); o.type("half a thought", enter=False)
    check(" Evolve " not in o.screen(), "no button without a reason"); o.live(critter("Periscrawl", moves=moves("Nib", "Periscrawl")))
    check(o.until(lambda s: re.search("║ Nib, Baby +Evolve +║", s), 5) and not glows(o, 5, 40) and "Periscrawl" not in o.screen() + o.raw and o.seen() == "0", "it can evolve: a button stands beside its name, nothing plays by itself, and nothing tells into what")
    y = o.at(" Evolve ")[1]; check(o.pens[y][o.screen().split("\n")[y].index(" Evolve ") + 1][0] == TEXT, "the button has the bright colour")
    o.click(" Evolve "); check(o.until("Nib is evolving", 2) and o.until(" EVOLVING ", 1) and glows(o, 6, 60) and " Evolve " not in o.screen() and "esc close" not in o.screen() and o.seen() == "0", "a click plays it in the sidebar, and opens no page")
    check(o.until("It became Periscrawl!", 8) and o.seen() == "2" and "half a thought" in o.screen(), f"then it says what it became, descriptor 8 has its number, and half-typed text stays {o.seen()!r}")
    check(o.until(lambda s: re.search("║ Periscrawl, Teen +║", s) and " IDLE " in s, 6), "and its name is there")
    check(life(o) and "Nib became Periscrawl." in o.screen(), "the page tells what happened")
    o.click("[Replay]"); check(o.until("Nib is evolving", 3) and "[Replay]" not in o.screen() and o.until("Nib became Periscrawl.", 12) and o.until("[Replay]", 5) and o.seen() == "2", "and plays it again, large")
    os.write(o.fd, b"\x1b"); check(o.until(lambda s: "esc close" not in s, 3), "esc closes the page"); o.close()


def under(o):
    """The rows below the critter's tank: its name, and what stands there."""
    rows = side(o); end = boxes(o)[0][2]; return [re.sub(" +", " ", r.strip(" ║")) for r in rows[max(y for y in range(end) if "▄" in rows[y]) + 1:end]]


MOVING = ["Egg", "Something is moving in there.", ""]


def hatches():
    """The first prompt hatches the egg, and nobody has to press a button."""
    o = OpenCode("hatches", live=critter("Egg")); o.until(READY); o.type("!true")  # a chat, and no prompt in it
    check(o.until("║ your critter", 5) and under(o) == ["Egg", "Send your first prompt to hatch", "your critter"] and " IDLE " in o.screen(), f"an egg asks for the first prompt, in place of its stamina {under(o)}")
    buttons = []; o.each = lambda s: buttons.append(" Evolve " in s)
    o.type("slow", enter=False); o.until(lambda s: False, .4); began = time.time(); os.write(o.fd, b"\r")
    check(o.until(" HATCHING ", 1), f"it begins to hatch within a second of the Enter key: {time.time() - began:.2f}"); began = time.time()
    check(o.until(lambda s: under(o) == MOVING, 1), f"and the text goes {under(o)}")
    o.until(lambda s: False, 1); o.live(critter("Nib", moves=moves("Egg", "Nib")))
    check(o.until("Egg is hatching", 8) and time.time() - began > 3 and " HATCHING " in o.screen() and o.seen() == "0", f"it cracks for 4 seconds before it hatches: {time.time() - began:.1f}")
    check(glows(o, 6, 60) and o.until("It became Nib!", 8) and " HATCHING " in o.screen() and o.seen() == "1", "it hatches by itself, and descriptor 8 has its number")
    check(o.until("║ Nib, Baby", 6) and o.until(" THINKING ", 1) and under(o) == ["Nib, Baby", "Stamina 100%"], f"then its name and its stamina are there, while the AI still replies {under(o)}")
    check(life(o) and "Egg became Nib." in o.screen(), "the page tells it"); o.click("[Replay]")
    check(o.until("Egg is hatching", 3) and o.until("Egg became Nib.", 12) and buttons and not any(buttons), "and plays it again in the same words; there never was a button"); o.close()


def starter():
    """A starter of another line than Loam's hatches and evolves like Nib."""
    o = OpenCode("starter", live=critter("Egg")); o.until(READY); o.type("hello"); o.until("74%"); o.live(critter("Peepsqueak", moves=moves("Egg", "Peepsqueak")))
    check(o.until("It became Peepsqueak!", 20), "a Peepsqueak hatches")
    o.live(critter("Flapjacket", moves=moves("Peepsqueak", "Flapjacket")))
    check(o.until(lambda s: re.search("║ Peepsqueak, Baby +Evolve +║", s), 8), "its name and the Evolve button stand on one row"); o.close()


def hatches_later():
    """The keeper takes its time."""
    o = OpenCode("later", live=critter("Egg")); o.until(READY); o.type("hello"); o.until(" HATCHING ", 2); began = time.time()
    check(o.until(" IDLE ", 33) and time.time() - began > 29 and under(o) == MOVING, f"without an answer the egg calms down after 30 seconds: {time.time() - began:.1f}")
    o.live(critter("Nib", moves=moves("Egg", "Nib"))); came = o.until(" HATCHING ", 3); began = time.time()
    check(came and o.until("Egg is hatching", 8) and time.time() - began > 3, f"and still hatches when it comes, after 4 seconds of new cracks: {time.time() - began:.1f}"); o.close()
    o = OpenCode("later", CRITTER_UI="1", CRITTER_STILL="1", live=critter("Nib", moves=moves("Egg", "Nib"))); check(o.until(" HATCHING ") and o.seen() == "0", "one that was cut off in the middle begins again with the next start"); began = time.time()
    bright = []; o.each = lambda s: bright.append(tank(o) > 90)
    came = o.until("║ Nib, Baby", 8); took = time.time() - began
    check(came and took > 3 and o.seen() == "1" and not o.until(lambda s: any(bright), 1), f"and with less motion the Baby simply appears, after the cracks: {took:.1f}"); o.close()


def hatches_still():
    """With less motion the cracks do not grow."""
    o = OpenCode("hatches-still", CRITTER_UI="1", CRITTER_STILL="1", live=critter("Egg")); o.until("║ your critter"); o.until(lambda s: False, 1)
    dark = lambda: sum(bool(c) and max(c) < 24 for r, q in zip(o.cells, o.pens) for ch, p in zip(r[o.cols - WIDE:], q[o.cols - WIDE:]) if ch == "▄" for c in (p[0], p[2]))
    calm = dark(); o.type("hello"); o.until(" HATCHING "); o.until(lambda s: False, .5); first = dark(); o.until(lambda s: False, 2.5)
    check(0 < calm and calm + 5 < first == dark() and " HATCHING " in o.screen(), f"with less motion the egg has all its cracks at once: {calm}, {first}, {dark()} dark"); o.close()


def hatches_asked():
    """The AI waits for an answer, which goes first."""
    o = OpenCode("hatches-asked", server=Asks, live=critter("Egg")); o.until(READY); o.type("hello"); o.until("Which colour?"); o.live(critter("Nib", moves=moves("Egg", "Nib")))
    check(not o.until("Egg is hatching", 7) and " NEEDS YOU " in o.screen() and under(o) == MOVING and o.seen() == "0", f"while a question is open the egg waits {under(o)}")
    check(life(o) and "Egg is hatching" in o.screen() and " Evolve " not in o.screen(), "its page says so, and has no button"); os.write(o.fd, b"\x1b"); o.until(lambda s: "esc close" not in s, 3)
    os.write(o.fd, b"\r"); check(o.until(" HATCHING ", 5) and o.until("║ Nib, Baby", 20) and o.seen() == "1", "after the answer it hatches"); o.close()


def old_prompt():
    """A new egg in a chat that is older."""
    o = OpenCode("old-prompt", live=critter("Nib")); o.until(READY); o.type("hello"); o.until("74%"); o.live(critter("Egg", laid=time.time()))
    check(o.until("║ Egg ", 4) and under(o) == ["Egg", "Send a prompt to hatch your", "critter"] and not o.until(" HATCHING ", 2), f"a prompt from before the egg does not hatch it {under(o)}")
    o.type("hello"); check(o.until(" HATCHING ", 1) and under(o) == MOVING, "the next one does"); o.close()


def waits():
    """Nobody presses the button."""
    o = OpenCode("waits", live=critter("Nib")); o.until(READY); o.type("hello"); o.until("74%"); o.close()
    o = OpenCode("waits", CRITTER_UI="1", live=critter("Nib")); o.until("║ Nib, Baby")
    o.live(critter("Farseer", moves=moves("Nib", "Periscrawl", "Farseer"))); o.until(" Evolve ", 4); o.click(" Evolve "); o.until("is evolving", 2); o.until(lambda s: False, 3); o.close()
    check(o.seen() == "0", "one that is cut off in the middle does not count as watched")
    o = OpenCode("waits", CRITTER_UI="1", live=critter("Farseer", moves=moves("Nib", "Periscrawl", "Farseer")), seen=None); told = []
    check(o.until(lambda s: re.search("║ Nib, Baby +Evolve +║", s)), "it waits after the next start"); life(o)
    check(o.until("It is ready to change.", 3) and re.search(r"Traits +\?", o.screen()), "the page says so, and does not tell the trait")
    o.each = lambda s: told.append(bool("is evolving" in s and re.search(r"Traits +Stubborn", s))); page = next((r[:98].index(" Evolve ") + 2, y) for y, r in enumerate(o.screen().split("\n")) if " Evolve " in r[:98]); o.click_at(*page)
    check(o.until("Nib is evolving", 3) and o.until(lambda s: "Periscrawl" in s and "It is ready to change." in s, 14) and o.seen() == "2" and told and not any(told), f"it can evolve on the page too, and the next one has a button of its own {o.seen()!r}"); o.each = None; o.close()
    o = OpenCode("waits", CRITTER_UI="1", live=critter("Farseer", moves=moves("Nib", "Periscrawl", "Farseer")), seen="3")
    check(o.until("║ Farseer, Adult") and not o.until(" Evolve ", 2), "one that was watched has none, even if the keeper has not looked yet"); o.close()
    o = OpenCode("waits", CRITTER_UI="1", live=critter("Farseer", moves=moves("Nib", "Periscrawl", "Farseer")), seen="99")
    check(o.until(" Evolve ", 5), "a number that cannot be counts as none seen"); o.close()
    o = OpenCode("waits", CRITTER_UI="1", CRITTER_STILL="1", live=critter("Periscrawl", moves=moves("Nib", "Periscrawl")))
    o.until(" Evolve "); o.live(critter("Periscrawl", moves=[{"n": 9, "why": ""}, None, *moves("Nib", "Periscrawl")])); o.until(lambda s: False, 2)  # damaged ones are passed over
    o.click(" Evolve "); check(o.until("║ Periscrawl, Teen", 3) and o.seen() == "2" and not glows(o, 1), "with less motion the new form simply appears"); o.close()


def companion():
    more = {"mark": "Striped", "ancestor": "Mapmoth", "gift": "Roaming", "traits": ["Roaming", "Stubborn"]}
    o = OpenCode("companion", live=critter("Eonwyrm", **more)); o.until(READY); o.type("hello"); o.until("74%"); life(o)
    row = lambda name, value: re.search(f"{name} +{value}", o.screen())
    check(o.until("52,430 of 200,000 tokens", 3) and row("Stamina", "74%"), "the page has the stamina with its exact tokens")
    check(all(row(*r) for r in (("Stage", "Myth"), ("Age", "12 days"), ("Traits", "Roaming, Stubborn"), ("Marking", "Striped"), ("Ancestor", "Mapmoth, who"), ("Ordeals", "2 survived"))), "and who the critter is")
    page = "\n".join(r[26:114] for r in o.screen().split("\n")[:-2]); check("XP" not in page and re.findall(r"\d+%", page) == ["74%"] and "[Replay]" not in page, "no XP and no per cent but the stamina's, and nothing to replay yet")
    wide = [(y, m.start()) for y, r in enumerate(o.screen().split("\n")) for m in re.finditer("▄{35}", r[:97])]
    check(len(wide) == 24 and len({x for _, x in wide}) == 1, f"the whole picture is there at 140 x 40 {len(wide)}")
    os.write(o.fd, b"\x1b"); o.until(lambda s: "esc close" not in s, 3)
    o.resize(100, 30); o.until("ctrl+p"); o.ctrl_x("b"); o.until("► LIFE", 5); life(o); lit = lambda: sum("▄" * 35 in r[:97] for r in o.screen().split("\n"))
    top = lit(); before = [r[:60] for r in o.screen().split("\n")]; os.write(o.fd, b"\x1b[F"); o.until(lambda s: False, 1)
    check(5 < top < 25 and "esc close" in o.screen() and [r[:60] for r in o.screen().split("\n")] != before, f"at 100 x 30 the page scrolls {top}"); o.close()


def context():
    o = OpenCode("context", goal="- Launch the site by February. Then show it to the neighbours, e.g. at a party.")
    o.until(READY); o.type("hello")
    check(o.until("52,430 of 200,000 tokens (26%)"), "the context shows as tokens and percent of where the chat is summarised")
    y = next((y for y, r in enumerate(o.screen().split("\n")) if "52,430 of" in r), 1); bar = [p[0] for p in o.pens[y - 1]]
    full, empty = bar.count(TEXT), bar.count(INK["track"])
    check(full + empty > 25 and abs(full - .26 * (full + empty)) <= 1, f"the bar above it is filled to match ({full} of {full + empty})")
    check("% used" not in o.screen(), "OpenCode's own context block does not repeat it")
    check(o.until("Launch the site by February.") and "neighbours" not in o.screen(), "the sidebar has the goal's first sentence only")
    o.click("GOAL"); check(o.until("when the chat reaches its limit, or with /compact.") and "neighbours, e.g. at a party." in o.screen(), "a click on the goal shows all of it, and that there is no summary yet")
    os.write(o.fd, b"\x1b"); check(o.until(lambda s: "Latest summary" not in s, 3), "esc closes the pop-up")
    o.type("/compact"); check(o.until("Counted after the next reply"), "after a summary the size is unknown until the next reply")
    popup = lambda text: lambda s: any(text in r[26:114] for r in s.split("\n"))  # the chat behind it shows the summary too
    o.click("GOAL"); check(o.until(popup("Build the shed")) and not popup("Step 60 is done")(o.screen()), "the click now shows the chat's latest summary")
    os.write(o.fd, b"\x1b[F"); check(o.until(popup("Step 60 is done"), 3), "which scrolls to its end")
    o.close()


def context_small():
    o = OpenCode("context-small", context=65536)
    o.until(READY); o.type("hello")
    check(o.until("52,430 of 39,536 tokens"), "a smaller context is counted to 26,000 short of it"); o.close()


def goal():
    """The AI has the project's goal word for word, also after a summary."""
    def held(text): return f"The primary goal of this project, word for word:\n{text}\nKeep every step in line with it."
    def write(text): open(f"{T}/goal/projects/client-site/brain/INDEX.md", "w").write(f"# Brain index\n\n## Goal\n{text}\n\n## Doing\n- not the goal\n")
    def ask(o, text):
        """What the AI is sent with this message."""
        n = len(o.model.got); o.until(lambda s: False, 1); o.type(text); o.until(lambda s: len(o.model.got) > n and "interrupt" not in s); return o.model.got[-1]
    def begin(**env): o = OpenCode("goal", server=Keeps, goal="- Launch the site.\n- Then <b>rest</b> & see.", **env); o.model.got = []; o.until(READY); return o
    first, new, CHANGED = held("Launch the site.\nThen <b>rest</b> & see."), held("Paint the shed."), "The project's goal has changed"
    o = begin(); o.type("work"); o.until(lambda s: len(o.model.got) > 1, 15); one, two = (o.model.got + ["", ""])[:2]
    check(one and "primary goal" not in one and "Launch the site" not in one, "a chat's first request is without the goal")
    check(two.count(html.escape(first, False)) == 1 and "┃  second" not in o.screen(), "the next one has it word for word, after a tool call in the first turn")  # OpenCode writes & < > so in a message, and plain after a summary
    said = ask(o, "second"); check(said.count("primary goal") == 1, "the next turn too")
    o.until(lambda s: False, 3.5); said = ask(o, "third"); check(said.count("primary goal") == 1 and CHANGED not in o.screen(), "and it is given once only")
    n = len(o.model.got); o.type("/compact"); o.until(lambda s: len(o.model.got) > n); o.until("Counted after the next reply"); said = ask(o, "fourth")
    check(said.count(first) == 1 and "conversation-checkpoint" in said, "after a summary it is still there, once")
    write("- Paint the shed."); check(o.until(CHANGED, 8), "a changed goal is said on the screen")
    said = ask(o, "fifth"); check(said.count(new) == 1 and said.rfind(new) > said.rfind(first) > 0, "and is in the next request")
    o.until(lambda s: CHANGED not in s, 10); write(""); check(o.until(CHANGED, 8), "so is one that is gone")
    said = ask(o, "sixth"); check(said.rfind('"critter.goal" no longer applies') > said.rfind(new) > 0, "and it is taken out"); o.close()
    write("- Paint the shed."); o = begin(CRITTER_UI="1"); o.until("┃  sixth"); said = ask(o, "seventh")
    check(said.rfind(new) > said.rfind("no longer applies") and CHANGED not in o.screen(), "a chat that is opened again has the goal of the day"); o.close()


def small():
    o = OpenCode("small", cols=80, rows=24, ALL_PROXY="socks5h://127.0.0.1:9", CRITTER_NET="open")  # a proxy of the user's own is no Tor
    o.until(READY); o.type("hello"); o.until("Reply number one.")
    check(o.until(lambda s: re.search(r"◄ projects +\d+/\d+ GB", s)) and "STATUS" not in o.screen(), "an 80x24 window has the bottom line, without Tor and Perf when off")
    o.click("◄ projects"); check(o.until(None, 5) and o.code == 0, "the bottom button leaves"); o.close()
    o = OpenCode("small", cols=80, rows=24, CRITTER_UI="1")
    check(o.until("Reply number one."), "a project opens at its last chat")
    o.until("◄"); o.ctrl_x("p")
    check(o.until(None, 5) and o.code == 0, "ctrl+x p leaves"); o.close()


class Bodies(Model):
    """Keeps each request for a reply as it was sent."""
    def answer(self, said, sums, tools, out):
        if tools: self.server.got.append(self.body)
        super().answer(said, sums, tools, out)

    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"])); self.rfile = io.BytesIO(body); self.body = json.loads(body); super().do_POST()


def chats_of(name):
    """How many chats this run of OpenCode has in its database."""
    dbs = (sqlite3.connect(f) for f in glob.glob(f"{T}/{name}/d/**/*.db", recursive=True))
    return sum(d.execute("select count(*) from session_v2").fetchone()[0] for d in dbs if d.execute("select 1 from sqlite_master where name = 'session_v2'").fetchone())


def first_page():
    """A project with a critter and no chats opens in an empty chat, as the sidebar is in a chat only."""
    ui, egg = {"CRITTER_UI": "1"}, critter("Egg")
    o = OpenCode("first", server=Bodies, live=egg, **ui); o.model.got = []
    check(o.until("║ your critter") and under(o) == ["Egg", "Send your first prompt to hatch", "your critter"], f"a new project opens with its egg and what to do, without a key pressed {under(o)}")
    o.type("hello"); check(o.until("Reply number one.") and "Switched" not in o.screen(), "the first prompt goes to that chat, with no line about a switched agent or model")
    check(o.model.got and "reasoning_effort" not in o.model.got[0], "and names no thinking level, so that the server's own counts"); o.close()
    for _ in range(3):
        o = OpenCode("first-again", live=egg, **ui); o.until("║ Egg"); o.close()
    check(chats_of("first-again") == 1, f"opened again without a prompt it is the same empty chat {chats_of('first-again')}")
    o = OpenCode("first-gone", live=egg, CRITTER_CHAT="ses_doesnotexist", **ui)
    check(o.until("║ Egg") and chats_of("first-gone") == 1, "a chat asked for that is gone: without any other the egg shows"); o.close()
    o = OpenCode("first-older", live=egg, CRITTER_CHAT="new", **ui); o.until(READY); o.until(lambda s: False, 1.5)
    check("Ask anything" in o.screen() and chats_of("first-older") == 0, "CRITTER_CHAT=new stays on the start screen, with a critter too")
    o.type("older"); o.until("Reply number one."); o.close()
    o = OpenCode("first-older", live=egg, CRITTER_CHAT="ses_doesnotexist", **ui)
    check(o.until("┃  older") and chats_of("first-older") == 1, "a chat asked for that is gone: the last chat opens"); o.close()
    o = OpenCode("first-none", **ui); o.until(READY); o.until(lambda s: False, 1.5)
    check("Ask anything" in o.screen() and chats_of("first-none") == 0, "without a critter a new project stays on the start screen"); o.close()
    stash = f"{T}/first-stash/s/opencode/prompt-stash.jsonl"; os.makedirs(os.path.dirname(stash))
    os.makedirs(f"{T}/first-stash/projects/client-site/brain")
    prompt = {"text": "only half typed", "files": [], "agents": [], "skills": [], "pasted": [], "mode": "normal"}
    open(stash, "w").write(json.dumps({"prompt": prompt, "timestamp": int(time.time() * 1000)}) + "\n")
    o = OpenCode("first-stash", live=egg, **ui)
    check(o.until(lambda s: "║ Egg" in s and "only half typed" in s), "a half-typed message is put back in the empty chat too"); o.close()
    o = OpenCode("first-fast", live=egg, **ui); o.until(READY); o.type("hello")
    check(o.until("Reply number one.") and o.until("║ Egg") and "┃  hello" in o.screen() and chats_of("first-fast") == 1, "typed at once, the prompt is sent in the one chat and its reply shows"); o.close()
    o = OpenCode("first-half", live=egg, **ui); o.until(READY); o.type("typedatonce", enter=False); o.until(lambda s: False, 3)
    check("typedatonce" in o.box()[0], "typed at once and not sent, the text stays in the message box"); o.close()


def first_slow():
    """Typed while the empty chat is being made. To force that order, this run's copy of the plugin waits once the chat is there."""
    home = f"{T}/first-slow"; os.makedirs(home + "/s/opencode"); os.makedirs(home + "/projects/client-site/brain")
    stash, prompt = home + "/s/opencode/prompt-stash.jsonl", {"text": "stashed before", "files": [], "agents": [], "skills": [], "pasted": [], "mode": "normal"}
    open(stash, "w").write(json.dumps({"prompt": prompt, "timestamp": int(time.time() * 1000)}) + "\n")
    o = OpenCode("first-slow", live=critter("Egg"), CRITTER_UI="1")
    f, made = home + "/cfg/plugins/critter-status/tui.tsx", "model: { providerID, id } })\n"  # OpenCode has not read it yet
    src = open(f).read(); assert made in src
    open(f, "w").write(src.replace(made, made + "await new Promise((r) => setTimeout(r, 3000))\n"))
    o.until(READY); check(o.until(lambda s: chats_of("first-slow") == 1 and "Ask anything" in s and "Stand-in" in o.box()[1]), "the empty chat is made while the start page still shows")
    o.type("typedatonce", enter=False)
    check(o.until(lambda s: chats_of("first-slow") == 0), "typed before it opens: it is removed, so that it is not the newest one next time")
    o.until(lambda s: False, 1.5)
    check("typedatonce" in o.box()[0] and "stashedbefore" not in o.box()[0] and "stashed before" in open(stash).read(), "what was typed stays, and the stashed message stays in the stash"); o.close()


def fresh():
    o = OpenCode("fresh", cols=80, rows=24, CRITTER_UI="1")
    o.until(READY); o.until(lambda s: False, 1.5)
    check("Ask anything" in o.screen() and "Expected" not in o.screen(), "a project with no chats opens on the start screen, with no error")
    o.type("/projects"); check(o.until(None, 5) and o.code == 0, "/projects leaves"); o.close()


def running():
    o = OpenCode("running", busy=True)
    o.until(READY); o.type("slow"); o.until(" THINKING ")
    o.click("◄ PROJECTS"); check(o.until(lambda s: "Stop the reply?" in s and "◄ stop the reply?" in s, 5) and o.code is None, "a running reply gives a warning first")
    check(o.until("◄ PROJECTS", 7) and o.code is None, "the warning goes away by itself")
    check("● ready" in o.screen(), "a model too busy to give its speed still shows as ready")
    check("None yet." in o.screen(), "no goal gives a hint")
    o.click("◄ PROJECTS"); o.until("Stop the reply?", 3); o.click("Stop the reply?")
    check(o.until(None, 5) and o.code == 0, "the second press leaves"); o.close()


def running_small():
    o = OpenCode("running-small", cols=80, rows=24)
    o.until(READY); o.type("slow"); o.until("interrupt")
    for want in ("stop the reply?", None):
        o.ctrl_x("p"); ok = o.until(want, 5)
        if want: check(ok and "again to leave" in o.screen(), "the warning fits an 80x24 window")
    check(ok and o.code == 0, "by key, too, the second press leaves"); o.close()
    o = OpenCode("running-twice", cols=80, rows=24); o.until(READY); o.type("slow"); o.until("interrupt")
    x, y = o.at("◄ projects"); o.click_at(x, y); o.click_at(x, y); check(o.until(None, 5) and o.code == 0, "two quick presses leave, though a double click selects a word elsewhere"); o.close()


def dead():
    o = OpenCode("dead", model=False, goal="1. Ask Dr. Huber. Then paint it.")
    o.until(READY); o.type("hello"); check(o.until("not answering", 8), "a dead model shows as not answering")
    check("1. Ask Dr. Huber." in o.screen() and "paint" not in o.screen(), "a number or a short form does not end the goal's first sentence"); o.close()


def row(o, name):
    """The row of a switch in the sidebar, and where on the screen its button is."""
    y, r = next((y, r) for y, r in enumerate(o.screen().split("\n")) if re.search(f"║ {name} +(ON|OFF) ", r))
    return r, (r.find("[") + 2, y)


def routes():
    """CRITTER_NET alone says which switches are on."""
    for net, tor, proxy in ((None, False, False), ("open", False, False), ("tor", True, False), ("proxy", False, True), ("tor-proxy", True, True), ("Tor", False, False)):
        # A proxy of the user's own is none of critter's.
        env = {"CRITTER_NET": net} if net else {"ALL_PROXY": "socks5h://127.0.0.1:9"}
        o = OpenCode(f"route-{net}", CRITTER_SWITCH=f"{T}/routes.req", **env); o.until(READY); o.type("hello"); o.until("52,430 of")
        want = lambda name, on: re.search(f"║ {name} +{'ON  .turn off' if on else 'OFF .turn on'}. +║", o.screen())
        side_ok = o.until(lambda s: want("Tor", tor) and want("Proxy", proxy)) and row(o, "Proxy")[1][1] == row(o, "Tor")[1][1] + 1
        o.resize(80, 24)
        label = "+".join(n for n, on in (("Tor", tor), ("Proxy", proxy)) if on)  # one label, so that neither hides without the other
        line = " +" + re.escape(label) if label else ""
        ok = o.until(lambda s: "STATUS" not in s and re.search(f"◄ projects{line} +\\d+/\\d+ GB", s))
        check(side_ok and ok, f"CRITTER_NET={net}: Tor {'ON' if tor else 'OFF'}, Proxy {'ON' if proxy else 'OFF'}, in the sidebar and the bottom line {(bool(side_ok), bool(ok))}")
        if net == "tor-proxy":
            o.type("slow"); o.until("interrupt"); o.until(lambda s: False, 1)
            check(re.search(r"esc interrupt +◄ projects +Tor\+Proxy ", o.screen()) and not re.search(r"Tor(?!\+Proxy)", o.screen()), "during a reply at 80x24 the bottom line has Tor+Proxy, never Tor alone")
        o.close()


def switches():
    tor, ids = {"CRITTER_NET": "tor"}, []
    ui = {"CRITTER_UI": "1", "CRITTER_SWITCH": f"{T}/switches.req"}
    for env, button, want in (({}, "[turn on]", "tor on"), (tor, "[turn off]", "tor off")):
        o = OpenCode("switches", **ui, **env, CRITTER_CHAT=ids[0] if ids else "")
        o.until(READY)
        if not ids: o.type("hello")
        o.until("Reply number one."); s = o.screen()
        state = re.search(rf"║ Tor +{'ON  .turn off' if env else 'OFF .turn on'}. +║", s)
        o.click(button); ended = o.until(None, 5) and o.code == 0; got = request("switches") or ""
        check(state and "ngrok" not in s and ended and re.fullmatch(want + r" ses_\w+", got), f"the sidebar shows the Tor switch and no ngrok, and a click asks for: {want}, and closes OpenCode")
        ids.append(got.split(" ")[-1]); o.close()
    for net, was, want in (("tor", "OFF .turn on", "proxy on"), ("tor-proxy", "ON  .turn off", "proxy off")):
        o = OpenCode("switches", **ui, CRITTER_NET=net, CRITTER_CHAT=ids[0])
        o.until(READY); o.until("Reply number one."); o.until(lambda s: re.search(r"║ Proxy ", s))
        r, button = row(o, "Proxy")
        state = re.search(rf"║ Proxy +{was}. +║", r)
        o.click_at(*button); ended = o.until(None, 5) and o.code == 0; got = request("switches") or ""
        check(state and ended and got == f"{want} {ids[0]}", f"a click on the proxy's button asks for: {want}, and closes OpenCode"); o.close()


def switches_small():
    o = OpenCode("small-tor", cols=80, rows=24, CRITTER_SWITCH=f"{T}/small-tor.req")
    o.until(READY); o.type("hello"); o.until("Reply number one."); o.type("/tor")
    check(o.until(None, 5) and o.code == 0 and re.fullmatch(r"tor on ses_\w+", request("small-tor") or ""), "/tor works in an 80x24 window"); o.close()
    for net, want in ((None, "proxy on"), ("proxy", "proxy off")):
        o = OpenCode(f"small-proxy-{net}", cols=80, rows=24, CRITTER_SWITCH=f"{T}/small-proxy-{net}.req", **({"CRITTER_NET": net} if net else {}))
        o.until(READY); o.type("hello"); o.until("Reply number one."); o.type("/proxy")
        check(o.until(None, 5) and re.fullmatch(want + r" ses_\w+", request(f"small-proxy-{net}") or ""), f"/proxy asks for {want} in an 80x24 window"); o.close()
    o = OpenCode("small-palette", cols=80, rows=24, CRITTER_SWITCH=f"{T}/small-palette.req")
    o.until(READY); os.write(o.fd, b"\x10"); o.until(lambda s: False, .5); o.type("turn", enter=False)
    check(o.until(lambda s: re.search("Turn Tor on +Reopen the chat with Tor on +critter", s), 3) and "ngrok" not in o.screen(), "the Tor switch is in the palette too, and fits, with no ngrok one")
    check(re.search("Turn Proxy on +Reopen the chat with Proxy on +critter", o.screen()), "and the proxy switch"); o.close()
    o = OpenCode("small-ngrok", cols=80, rows=24, CRITTER_SWITCH=f"{T}/small-ngrok.req")
    o.until(READY); o.type("/ngrok", enter=False); o.until(lambda s: False, 1.5)
    check("with ngrok" not in o.screen(), "/ngrok is no command"); o.close()


def chats():
    ui = {"CRITTER_UI": "1", "CRITTER_SWITCH": f"{T}/chats.req"}
    o = OpenCode("chats", **ui)
    o.until(READY); o.type("/tor"); check(o.until(None, 5) and request("chats") == "tor on new", "from the start screen the request ends in new"); o.close()
    o = OpenCode("chats", **ui)
    o.until(READY); o.type("older"); o.until("Reply number one."); o.type("/tor"); o.until(None, 5); old = (request("chats") or "").split(" ")[-1]; o.close()
    o = OpenCode("chats", **ui, CRITTER_CHAT="new")
    o.until(READY); o.until(lambda s: False, 1.5); check("Ask anything" in o.screen(), "CRITTER_CHAT=new stays on the start screen")
    o.type("newest"); o.until("Reply number one."); o.close()
    for chat, want in ((old, "older"), ("", "newest")):
        o = OpenCode("chats", **ui, CRITTER_CHAT=chat)
        check(o.until(f"┃  {want}"), f"{'the chat asked for' if chat else 'with none asked for the last chat'} opens")
        if chat: o.type("/tor"); check(o.until(None, 5) and request("chats") == f"tor on {old}", "a request names the chat that is open, though there is a newer one")
        o.close()


def half_typed():
    ui, f = {"CRITTER_UI": "1", "CRITTER_SWITCH": f"{T}/half.req"}, f"{T}/half/s/opencode/prompt-stash.jsonl"
    o = OpenCode("half", **ui)
    o.until(READY); o.type("hello"); o.until("Reply number one."); o.type("only half typed", enter=False); o.until("half typed", 3)
    o.click("[turn on]"); o.until(None, 5); o.close(); chat = (request("half") or "").split(" ")[-1]
    o = OpenCode("half", **ui, CRITTER_CHAT=chat)
    check(o.until("Reply number one.") and o.until(lambda s: "only half typed" in s and not open(f).read().strip(), 5), "a half-typed message is back in the box after a switch"); o.close()
    by_hand = {"text": "stashed by hand", "files": [], "agents": [], "skills": [], "pasted": [], "mode": "normal"}
    open(f, "w").write(json.dumps({"prompt": by_hand, "timestamp": 1}) + "\n"); o = OpenCode("half", **ui, CRITTER_CHAT=chat)
    o.until("Reply number one."); check(not o.until("stashed by hand", 2) and "stashed by hand" in open(f).read(), "one stashed by hand earlier stays in the stash")
    o.type("again half typed", enter=False); o.until("again half typed", 3); o.click("◄ PROJECTS"); o.until(None, 5); o.close()
    o = OpenCode("half", **ui); check(o.until("again half typed", 8), "it is back after a visit to the projects, too"); o.close()


def running_switch():
    o = OpenCode("running-switch", CRITTER_SWITCH=f"{T}/running-switch.req")
    o.until(READY); o.type("slow"); o.until(" THINKING "); o.click("[turn on]")
    check(o.until(lambda s: re.search(r"Tor +OFF .stop the reply\?. *║", s) and "again for Tor" in s, 3) and o.code is None and request("running-switch") is None, "during a reply a switch gives a warning first, and asks for nothing")
    o.click("◄ PROJECTS"); check(o.until("Press again", 3) and "[stop the reply?]" not in o.screen() and o.code is None, "Projects after that warns again")
    o.click("[turn on]"); o.until("[stop the reply?]", 3); o.click("[stop the reply?]")
    check(o.until(None, 5) and o.code == 0 and (request("running-switch") or "").startswith("tor on ses_"), "the second press on the switch goes ahead"); o.close()
    o = OpenCode("running-proxy", CRITTER_SWITCH=f"{T}/running-proxy.req")
    o.until(READY); o.type("slow"); o.until(" THINKING "); o.until(lambda s: re.search(r"║ Proxy ", s)); o.click_at(*row(o, "Proxy")[1])
    check(o.until(lambda s: re.search(r"Proxy +OFF .stop the reply\?. *║", s) and "again for Proxy" in s and re.search(r"Tor +OFF .turn on.", s), 3) and o.code is None and request("running-proxy") is None, "so does the proxy's, on its own button only")
    o.click_at(*row(o, "Proxy")[1]); check(o.until(None, 5) and (request("running-proxy") or "").startswith("proxy on ses_"), "and its second press goes ahead"); o.close()
    o = OpenCode("running-command", cols=80, rows=24, CRITTER_SWITCH=f"{T}/running-command.req")
    o.until(READY); o.type("slow"); o.until("interrupt"); o.type("/tor")
    check(o.until("again for Tor", 3) and request("running-command") is None, "a switch's warning fits an 80x24 window")
    o.type("/tor"); check(o.until(None, 5) and (request("running-command") or "").startswith("tor on ses_"), "the command given again goes ahead"); o.close()


def dragged():
    o = OpenCode("dragged"); o.until(READY); o.type("hello"); o.until("Reply number one."); o.drag("Reply number one.", "◄ PROJECTS")
    check(not o.until(None, 1.5) and "Copied to clipboard" in o.screen(), "a text selection that ends on a button is no click")
    o.click("◄ PROJECTS"); check(o.until(None, 5) and o.code == 0, "the click after it is one"); o.close()


def question():
    o = OpenCode("question", server=Asks, live=critter("Nib"), CRITTER_SWITCH=f"{T}/question.req")
    o.until(READY); o.type("hello"); o.until("Which colour?"); check(o.until(" NEEDS YOU ", 3), "the critter says that the AI waits for an answer"); o.click("[turn on]"); o.click("[stop the reply?]")
    check(o.until(None, 5) and o.code == 0 and (request("question") or "").startswith("tor on ses_"), "a switch closes OpenCode while the AI asks a question, too"); o.close()


def again():
    """An update of critter changes the plugin's files while a chat is open, and OpenCode loads them again."""
    o = OpenCode("again", server=Counts, CRITTER_UI="1"); f = f"{T}/again/cfg/plugins/critter-status/tui.tsx"; src = open(f).read()
    o.until(READY); o.type("first"); o.until("Reply number one."); o.ctrl_x("n"); o.until("Ask anything"); o.type("second"); o.until("┃  second"); o.until("Reply number one."); o.ctrl_x("1"); o.until("┃  first")
    came = []
    for word in ("Return", "Walk"): open(f, "w").write(src.replace("◄ PROJECTS", f"◄ {word.upper()}")); came.append(o.until(f"◄ {word.upper()}", 8))
    o.until(lambda s: False, 1); n = o.model.asked; o.until(lambda s: False, 9.2); n = o.model.asked - n
    check(came == [True, True] and "┃  first" in o.screen() and 2 <= n <= 4, f"changed files are loaded again: the chat stays, and the old ones no longer run {came} {n}"); o.close()


def unsandboxed():
    """The project was opened once without the sandbox, and the sidebar says so."""
    o = OpenCode("unsandboxed", rows=30, goal=GOAL, CRITTER_SANDBOX="off"); o.until(READY); o.type("hello"); o.until("52,430 of")
    def says():
        y = next((y for y, r in enumerate(side(o)) if re.search("║ Sandbox +SANDBOX OFF +║", r)), None)
        return y is not None and o.pens[y][o.screen().split("\n")[y].index("SANDBOX OFF")][2] == WARN
    check(says(), "without the sandbox the status says SANDBOX OFF, as a warning")
    os.write(o.fd, b"\x1b[<65;115;10M" * 9); o.until("AI model", 3); check(says(), "after a scroll too")
    o.ctrl_x("n"); o.until("Ask anything"); o.type("second"); o.until("┃  second"); o.until("52,430 of"); check(says(), "and in a new chat"); o.close()
    for env in {}, {"CRITTER_SANDBOX": "on"}:
        o = OpenCode("sandboxed", **env); o.until(READY); o.type("hello"); o.until("AI model")
        check("STATUS" in o.screen() and not re.search("Sandbox|SANDBOX", o.screen()), f"with the sandbox there is no such row {env}"); o.close()


def unsandboxed_small():
    """An 80 x 24 window has no sidebar, so the bottom line says it."""
    line = lambda o: next((y for y, r in enumerate(o.screen().split("\n")) if "◄ " in r), None)
    def says(o):
        y = line(o); r = "" if y is None else o.screen().split("\n")[y]
        return "SANDBOX OFF" in r and len(set(o.pens[y][r.index("SANDBOX OFF")][2])) > 1  # the other text there is grey
    o = OpenCode("unsandboxed-small", cols=80, rows=24, CRITTER_SANDBOX="off"); o.until(READY)
    check(o.until(lambda s: says(o)), "at 80x24 the bottom line says SANDBOX OFF in a colour of its own, on the start screen")
    o.type("hello"); o.until("Reply number one.")
    check(o.until(lambda s: says(o) and re.search(r"◄ projects +SANDBOX OFF +\d+/\d+ GB", s)) and "ctrl+p" in o.screen(), "first after the button, and the shortcuts stay")
    o.ctrl_x("n"); o.until("Ask anything"); check(o.until(lambda s: says(o)), "and in a new chat")
    o.type("slow"); o.until("interrupt"); o.until(lambda s: False, 1)
    check(o.until(lambda s: says(o) and re.search(r"esc interrupt +◄ +SANDBOX OFF .*ctrl\+p commands", s)), "while it replies the button is only its arrow, so SANDBOX OFF and the shortcuts stay whole")
    o.resize(100, 24); check(o.until(lambda s: says(o) and re.search(r"esc interrupt +◄ projects +SANDBOX OFF", s)), "with room for both it keeps its word")
    o.resize(80, 24); o.until(lambda s: re.search(r"◄ +SANDBOX OFF", s))
    def arrow(): y = line(o); o.click_at(o.screen().split("\n")[y].index("◄"), y)
    arrow(); check(o.until("stop the reply?", 3) and says(o) and "again to leave" in o.screen() and o.code is None, "a click on the arrow warns, beside SANDBOX OFF")
    arrow(); check(o.until(None, 5) and o.code == 0, "and the second one leaves"); o.close()
    o = OpenCode("unsandboxed-done", cols=80, rows=24, CRITTER_SANDBOX="off"); o.until(READY); o.type("slow"); o.until(lambda s: re.search(r"◄ +SANDBOX OFF", s))
    os.write(o.fd, b"\x1b"); o.until(lambda s: "again" in s, 2); os.write(o.fd, b"\x1b")
    check(o.until(lambda s: re.search(r"◄ projects +SANDBOX OFF", s) and "interrupt" not in s, 5), "once the reply ends the button has its word again"); o.close()
    for env in {}, {"CRITTER_SANDBOX": "on"}:
        o = OpenCode("sandboxed-small", cols=80, rows=24, **env); o.until(READY); o.type("hello"); o.until("Reply number one.")
        check(o.until(lambda s: re.search(r"◄ projects +\d+/\d+ GB", s)) and "SANDBOX" not in o.screen(), f"with the sandbox the bottom line does not {env}")
        o.type("slow"); o.until("interrupt"); o.until(lambda s: False, 1); check(re.search(r"esc interrupt +◄ projects", o.screen()), f"nor does its button change during a reply {env}"); o.close()


def no_switches():
    o = OpenCode("no-switches")
    o.until(READY); o.type("hello"); o.until("Reply number one.")
    check(o.until(lambda s: re.search(r"Tor +OFF +║", s) and re.search(r"Proxy +OFF +║", s)) and o.screen().count("[turn") == 1 and "ngrok" not in o.screen(), "without CRITTER_SWITCH Tor and Proxy show their state only")
    o.type("/tor", enter=False); check(o.until("/editor", 3) and "with Tor" not in o.screen(), "and /tor is no command"); o.close()
    o = OpenCode("no-proxy"); o.until(READY); o.type("/proxy", enter=False); o.until(lambda s: False, 1.5)
    check("with Proxy" not in o.screen(), "nor is /proxy"); o.close()
    o = OpenCode("no-switches", CRITTER_UI="1", CRITTER_SWITCH=f"{T}/missing/req")
    o.until("Reply number one."); o.click("[turn on]")
    check(o.until("Tor was not switched", 3) and not o.until(None, 1), "a request that cannot be written is said, and OpenCode stays open"); o.close()


run(sidebar, brain, panel_order, nothing_cut_off, name, animal, tired, less_motion, evolves, hatches, starter, hatches_later, hatches_still, hatches_asked, old_prompt, waits, companion, context, context_small, goal, small, fresh, running, running_small, dead, routes, switches, switches_small, chats, half_typed, running_switch, dragged, question, again, first_page, first_slow, no_switches, unsandboxed, unsandboxed_small)
