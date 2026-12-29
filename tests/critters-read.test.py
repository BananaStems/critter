"""Reading the chat store and the brain for the critters. Usage: python3 tests/critters-read.test.py [test names]
Works in a temporary folder. real_store starts the real OpenCode with a stand-in for the model."""
import hashlib, json, os, shutil, sqlite3, subprocess, sys, tempfile, time, unicodedata

os.environ["TZ"] = "Pacific/Auckland"; time.tzset()
sys.dont_write_bytecode = True   # no cache files in the kit
HERE = os.path.dirname(os.path.realpath(__file__)); CRITTERS = os.path.join(HERE, "..", "scripts", "critters")
sys.path[:0] = [CRITTERS, HERE]
import read
from read import Refused, about, actions, chats, classify, dones, prompted

T = os.path.realpath(tempfile.mkdtemp(prefix="critter-critters-"))
results = []
DAY0 = int(time.mktime((2026, 12, 1, 0, 0, 0, 0, 0, -1)))
STORE, TOR, PROXY, TOR_PROXY = (f".sessions/{l}data/opencode/opencode.db" for l in ("", "tor/", "proxy/", "tor-proxy/"))


at = lambda h: DAY0 + h * 3600   # that hour of 01/12/2026, in seconds


def check(ok, what): results.append(bool(ok)); print(("ok   " if ok else "FAIL ") + what, flush=True)


def same(got, want, what): check(got == want, what + ("" if got == want else f": {got!r}, wanted {want!r}"))


def refused(f, *a):
    try: f(*a)
    except Refused: return True
    return False


class Project:
    def __init__(self, name): self.dir = f"{T}/{name}"; os.makedirs(self.dir); self.n = 0

    def store(self, where=STORE):
        path = f"{self.dir}/{where}"; os.makedirs(os.path.dirname(path), exist_ok=True); new = not os.path.exists(path)
        db = sqlite3.connect(path, isolation_level=None)
        if new: db.executescript("""PRAGMA journal_mode = WAL; CREATE TABLE session_part (message_id text NOT NULL, session_id text NOT NULL, ordinal integer NOT NULL, type text NOT NULL,
            call_id text, time_created integer NOT NULL, time_updated integer NOT NULL, data text NOT NULL, PRIMARY KEY (message_id, ordinal))""")
        return db

    def tool(self, db, hour, name, input, status="completed", exit=None, id=None):
        """One finished tool call at that hour of 01/12/2026."""
        self.n += 1; ms = int((DAY0 + hour * 3600) * 1000); state = {"status": status, "input": input, **({} if exit is None else {"metadata": {"exit": exit}})}
        db.execute("INSERT INTO session_part VALUES (?,?,?,?,?,?,?,?)", (id or f"msg_{self.n}", "ses", 0, "tool", "c", ms, ms + 5, json.dumps({"name": name, "state": state, "time": {"created": ms}})))

    def git(self, *a, at=0):
        when = f"@{DAY0 + int(at * 3600)} +1300"
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.hooksPath=/dev/null", "-C", self.dir + "/brain", *a], check=True, capture_output=True,
                       env={**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_AUTHOR_DATE": when, "GIT_COMMITTER_DATE": when})

    def index(self, hour, *done, rest="## Next\n- c: notes/c.md\n"):
        """Commits an INDEX.md with these lines under Done."""
        if not os.path.exists(self.dir + "/brain/.git"): os.makedirs(self.dir + "/brain"); self.git("init", "-q")
        with open(self.dir + "/brain/INDEX.md", "w") as f: f.write("# Brain index\n\n" + rest + "\n## Done\n" + "".join(f"- {d}\n" for d in done) + "\n## Notes\n- d: notes/d.md\n")
        self.git("add", "-A"); self.git("commit", "-qm", "x", at=hour)


def habits():
    cases = json.load(open(HERE + "/habits-cases.json"))
    for c in cases:
        habit, _, _, test = classify(c["name"], c["input"])
        if (habit, test) != (c["habit"], c["test"]): check(False, f"habits: {c}: {habit}, {test}")
    check(len(cases) >= 40, f"habits: {len(cases)} examples")


def kinds_and_targets():
    def pair(name, **i): return classify(name, i)[1:3]
    h = lambda s: hashlib.sha256(s.encode()).hexdigest()[:12]
    same(pair("read", path="a.py"), ("read", h("a.py")), "a tool: its name and path")
    same(pair("grep", pattern="x", path="a.py"), ("grep", h("x")), "a search: its pattern")
    same(pair("webfetch", url="https://Example.com:80/a?b"), ("webfetch", h("example.com")), "a page: its host")
    same(pair("shell", command="/usr/bin/grep -rn 'two words' src"), ("grep", h("two words")), "a command: its program and first plain argument")
    same(pair("shell", command="curl -s -H 'A: b' https://example.com/x"), ("curl", h("example.com")), "curl: the host")
    same(pair("execute", code="await tools.obscura.browser_navigate({ url: 'https://example.com/a' })"), ("browser_navigate", h("example.com")), "the browser, called through execute")
    same(pair("shell", command="ls -la | grep x"), ("ls", h("")), "a pipe ends the arguments")
    check(pair("shell", command="python3 - <<E\n1\nE") != pair("shell", command="python3 - <<E\n2\nE"), "two scripts typed into python3 are two targets")
    t = lambda *cs: len({pair("shell", command=c) for c in cs})
    same(t("head -n 50 a.txt", "head -n 50 b.txt", "head -n 50 c.txt", "head -n 9 a.txt"), 3, "head: the file, not the number")
    same(t("sed -n '1,100p' big.log", "sed -n '101,200p' big.log"), 1, "pages of one file are one target")
    same(t("grep -A 5 foo", "grep -A 5 bar", "nmap -p 80,443 a.test", "nmap -p 80,443 b.test", "ping 10.0.0.1", "ping 10.0.0.2"), 6, "numbers after an option are no target, addresses are")
    same(t("git diff a.py", "git diff b.py", "git commit -m one", "git commit -m two", "npm run build", "npm run lint"), 5, "git and npm: the subcommand and what it is for")
    same(t("cat > a.py <<E\n1\nE", "cat > a.py <<E\n2\nE"), 1, "a file written twice is one target"); same(pair("shell", command="cat > a.py <<E\n1\nE"), pair("write", path="a.py"), "written by cat or by the tool: the same")
    same(classify("shell", {"command": ["x"]}), (None, "", h(""), False), "a command that is no text")
    check(classify("read", {"path": "\ud800"})[0] == "Scout", "half a character in a path")
    t = time.time()
    for s in ("A=1 " * 50000 + "!", "/" * 200000, "python3 " + "-a " * 50000, "python3 " + "x" * 200000, "'" * 200001, "python3 " + "te" * 100000, "cd a && " * 30000, "# x\n" * 50000, "(" * 200000, "set -e;" * 30000, "export A=1;" * 20000, ">" * 200000, "ls " + "2>a " * 50000, "cat <<" * 40000): classify("shell", {"command": s})
    check(time.time() - t < 2, f"very long commands: {time.time() - t:.2f} s")


def reads_the_fields():
    p = Project("fields"); db = p.store(); p.tool(db, 9.5, "shell", {"command": f"cat {p.dir}/a.txt"}, exit=0)
    p.tool(db, 10, "read", {"path": "a.txt"}); p.tool(db, 11, "read", {"path": p.dir + "/brain/notes/x.md"}); p.tool(db, 12, "brain_search", {"query": "x"})
    a, b, c, d = actions(p.dir)
    same((a.ts, a.updated, a.id, a.habit, a.kind, a.failed, a.test, a.recall), (DAY0 + 9.5 * 3600, int((DAY0 + 9.5 * 3600) * 1000) + 5, "msg_1:0", "Scout", "cat", False, False, False), "reads_the_fields")
    check(a.target == b.target, "one file by its full and its short path")
    p.tool(db, 13, "shell", {"command": f"cat > {p.dir}/brain/notes/y.md <<E\nx\nE"}); e = actions(p.dir)[-1]
    same((c.recall, d.recall, e.recall, e.habit), (True, False, False, None), "reading an old note is a recall. The search before every task is none, nor is writing one")


def reads_on():
    p = Project("on"); db = p.store(); p.tool(db, 9, "read", {"path": "a"}); p.tool(db, 9.1, "read", {"path": "b"}, status="running"); p.tool(db, 10, "read", {"path": "c"})
    first = actions(p.dir); last = max(a.updated for a in first)
    p.tool(db, 11, "read", {"path": "d"})
    db.execute("UPDATE session_part SET data = replace(data, 'running', 'completed'), time_updated = ? WHERE message_id = 'msg_2'", (last + 99,))
    same(([a.id for a in first], [a.id for a in actions(p.dir, last)]), (["msg_1:0", "msg_3:0"], ["msg_2:0", "msg_3:0", "msg_4:0"]), "reads_on")


def reads_all_four_lists():
    p = Project("four")
    for hour, where in enumerate((STORE, TOR, PROXY, TOR_PROXY), 9): p.tool(p.store(where), hour, "read", {"path": "a"})
    same([a.id for a in actions(p.dir)], ["msg_1:0", "msg_2:0", "msg_3:0", "msg_4:0"], "reads_all_four_lists")


def reads_both_lists():
    p = Project("both"); p.tool(p.store(), 10, "read", {"path": "a"}); tor = p.store(TOR); p.tool(tor, 9, "read", {"path": "b"}); p.tool(tor, 10, "read", {"path": "a"}, id="msg_1")
    same([a.id for a in actions(p.dir)], ["msg_2:0", "msg_1:0"], "reads_both_lists")


def skips_unfinished():
    p = Project("unfinished"); db = p.store(); p.tool(db, 9, "read", {"path": "a"}, status="running")
    bad = ["{", "[]", "null", '{"name":"read"}', '{"name":"read","state":[]}', '{"name":7,"state":{"status":"completed"}}', '{"name":"read","state":{"status":"completed","input":{}},"time":{"created":"x"}}',
           '{"name":"read","state":{"status":"completed","input":{}},"time":{"created":1e999}}', '{"name":"read","state":{"status":"completed","input":{}},"time":{"created":9e17}}', "[" * 100000, b"\xff\xfe", '{"name":"read","state":{"status":"completed","input":{}},"time":{"created":1' + "0" * 400 + "}}"]
    for i, d in enumerate(bad): db.execute("INSERT INTO session_part VALUES (?,'s',0,'tool','c',1,1,?)", (f"bad{i}", d))
    db.execute("INSERT INTO session_part VALUES ('inf','s',0,'tool','c',1,9e999,?)", ('{"name":"read","state":{"status":"completed","input":{}},"time":{"created":1764500000000}}',))
    for id, ordinal in (("m" * 101, 0), ("long", "9x" * 60)): db.execute("INSERT INTO session_part VALUES (?,'s',?,'tool','c',1,1,?)", (id, ordinal, '{"name":"read","state":{"status":"completed","input":{}},"time":{"created":1764500000000}}'))
    db.execute("INSERT INTO session_part VALUES ('text','s',0,'text','c',1,1,'{}')")
    same(actions(p.dir), [], "skips_unfinished")


def failed():
    p = Project("failed"); db = p.store(); p.tool(db, 9, "shell", {"command": "ls"}, exit=3); p.tool(db, 10, "read", {"path": "a"}, status="error"); p.tool(db, 11, "shell", {"command": "ls"}, exit=0); p.tool(db, 12, "read", {"path": "a"})
    same([a.failed for a in actions(p.dir)], [True, True, False, False], "failed")


def never_opened():
    p = Project("never"); same((actions(p.dir), dones(p.dir)), ([], []), "never_opened, no_history")


def refuses_link():
    other = Project("other"); other.tool(other.store(), 9, "read", {"path": "secret"})
    p = Project("link"); os.makedirs(p.dir + "/.sessions/data/opencode"); os.symlink(f"{other.dir}/{STORE}", f"{p.dir}/{STORE}"); check(refused(actions, p.dir), "refuses_link: the store")
    p = Project("link2"); os.makedirs(p.dir + "/.sessions"); os.symlink(other.dir + "/.sessions/data", p.dir + "/.sessions/data"); check(refused(actions, p.dir), "refuses_link: a folder on the way")
    p = Project("link3"); os.symlink(other.dir + "/.sessions", p.dir + "/.sessions"); check(refused(actions, p.dir), "refuses_link: .sessions")
    p = Project("link4"); p.store().close(); w = f"{p.dir}/{STORE}-wal"
    if os.path.exists(w): os.remove(w)
    os.symlink(f"{other.dir}/{STORE}", w); check(refused(actions, p.dir), "refuses_link: the log beside the store")
    p = Project("pipe"); os.makedirs(p.dir + "/.sessions/data/opencode"); os.mkfifo(f"{p.dir}/{STORE}"); check(refused(actions, p.dir), "refuses a pipe, which would never end")
    other.index(9, "a: notes/a.md")
    p = Project("link5"); os.symlink(other.dir + "/brain", p.dir + "/brain"); check(refused(dones, p.dir), "refuses_link: the brain")
    p = Project("link6"); os.makedirs(p.dir + "/brain"); open(p.dir + "/brain/.git", "w").write(f"gitdir: {other.dir}/brain/.git\n"); check(refused(dones, p.dir), "refuses a .git that points elsewhere")


def refuses_view():
    for name, sql in (("view", "CREATE VIEW session_part AS SELECT 1 AS message_id"), ("virtual", "CREATE VIRTUAL TABLE session_part USING fts5(message_id, ordinal, type, time_updated, data)"), ("missing", "CREATE TABLE x (a)")):
        p = Project(name); db = p.store(); db.execute("DROP TABLE session_part"); db.execute(sql); check(refused(actions, p.dir), f"refuses_view: {name}")
    p = Project("noise"); os.makedirs(p.dir + "/.sessions/data/opencode"); open(f"{p.dir}/{STORE}", "wb").write(os.urandom(9000)); check(refused(actions, p.dir), "refuses a file that is no store")


def leaves_no_trace():
    p = Project("trace"); db = p.store(); p.tool(db, 9, "read", {"path": "a"}); f = f"{p.dir}/{STORE}"
    look = lambda: [hashlib.sha256(open(f + e, "rb").read()).hexdigest() for e in ("", "-wal")]
    was = look(); db.execute("BEGIN IMMEDIATE"); got = len(actions(p.dir)); db.execute("COMMIT"); same((got, look()), (1, was), "leaves_no_trace, while another program writes")


def reads_a_closed_store():
    p = Project("closed"); db = p.store(); p.tool(db, 9, "read", {"path": "a"}); db.execute("PRAGMA wal_checkpoint(TRUNCATE)"); db.close(); d = os.path.dirname(f"{p.dir}/{STORE}")
    for f in os.listdir(d):
        if f != "opencode.db": os.remove(f"{d}/{f}")   # macOS's own SQLite leaves them there
    same((os.listdir(d), len(actions(p.dir)), os.listdir(d)), (["opencode.db"], 1, ["opencode.db"]), "reads_a_closed_store, and leaves nothing beside it")


def never_hangs():
    p = Project("computed"); db = p.store(); db.execute("DROP TABLE session_part")
    db.execute("CREATE TABLE session_part (message_id, ordinal, time_updated, data, type AS (CASE WHEN length(message_id) > 0 THEN 'tool' END))"); db.execute("INSERT INTO session_part VALUES ('m',0,1,'{}')")
    check(refused(actions, p.dir), "a store with a computed column, which could take for ever, is refused")
    p = Project("longline"); p.index(9, "notes/" * 60000, "b"); t = time.time(); same(len(dones(p.dir)), 2, "a very long line"); check(time.time() - t < 2, f"a very long line: {time.time() - t:.1f} s")


def odd_dates():
    p = Project("dates"); p.index(9, "a"); p.index((99999999999999 - DAY0) / 3600, "a", "b"); p.index(11, "a", "b", "c")
    same([(d.job, d.ts) for d in dones(p.dir)], [("a", DAY0 + 9 * 3600), ("b", DAY0 + 11 * 3600), ("c", DAY0 + 11 * 3600)], "odd_dates: a commit without a sensible time is passed over")


def dones_from_history():
    p = Project("history"); p.index(9, "a: notes/a.md"); p.index(10.5, "a: notes/a.md", "b"); p.index(12, "b"); p.index(13, "b", "a: notes/a.md")
    same([tuple(d) for d in dones(p.dir)], [(DAY0 + 9 * 3600, "a: notes/a.md", "notes/a.md"), (DAY0 + 10.5 * 3600, "b", "")], "dones_from_history")


def replaced_line():
    p = Project("replaced"); p.index(9, "a: notes/a.md", "@@@123 b"); p.index(10, "a, better: notes/a.md", "@@@123 b")
    same([d.job for d in dones(p.dir)], ["a: notes/a.md", "@@@123 b", "a, better: notes/a.md"], "replaced_line")


def has_limits():
    p = Project("flood"); db = p.store(); was = read.MOST, read.OUTPUT
    for i in range(9): p.tool(db, 9, "read", {"path": str(i)})
    p.index(9, *map(str, range(9))); p.index(10, "x" * 3_000_000); p.index(11, "after"); p.index(12, "after", "more"); same([d.job for d in dones(p.dir)][-2:], ["after", "more"], "has_limits: a version of 3 MB is passed over")
    try:
        read.MOST = 5; same((len(actions(p.dir)), len(dones(p.dir))), (5, 5), "has_limits: so many at once"); read.OUTPUT = 200; check(refused(dones, p.dir), "has_limits: a history without end")
    finally: read.MOST, read.OUTPUT = was


def own_git_settings():
    p = Project("settings"); p.index(9, "a: notes/a.md"); f = T + "/gitconfig"
    open(f, "w").write("[color]\n\tui = always\n[diff]\n\tnoprefix = true\n\texternal = false\n[log]\n\tdecorate = full\n"); os.environ["GIT_CONFIG_GLOBAL"] = f
    try: same(len(dones(p.dir)), 1, "own_git_settings")
    finally: del os.environ["GIT_CONFIG_GLOBAL"]


def chat(p, where, id, updated, parent=None, archived=None, empty=False):
    db = p.store(where); db.execute("CREATE TABLE IF NOT EXISTS session_v2 (id text PRIMARY KEY, parent_id text, time_updated integer NOT NULL, time_archived integer)")
    db.execute("INSERT INTO session_v2 VALUES (?,?,?,?)", (id, parent, updated, archived))
    db.execute("CREATE TABLE IF NOT EXISTS session_message (id text PRIMARY KEY, session_id text, type text, seq integer, time_created integer, time_updated integer, data text)")
    if not empty: db.execute("INSERT INTO session_message (id, session_id, type) VALUES (?,?,'user')", (f"u-{id}", id))
    return db


def about_a_project():
    p = Project("about"); same(about(p.dir), {"goal": "", "chats": 0, "opened": None}, "about: a project that was never opened")
    os.makedirs(p.dir + "/brain"); index = lambda text: open(p.dir + "/brain/INDEX.md", "w").write(text)
    index("# Brain\n\n## Goal \n- Build\ta shed.\n\n  - By \x07May - or June.\nPlain line\n\n## Next\n- Other\n\n## Goal\n- Second\n")
    chat(p, STORE, "a", 5000); chat(p, STORE, "b", 9000); chat(p, STORE, "helper", 99000, parent="a"); db = chat(p, STORE, "old", 88000, archived=1)
    same(about(p.dir), {"goal": "Build a shed.\nBy May - or June.\nPlain line", "chats": 2, "opened": 9.0}, "about")
    chat(p, STORE, "new", 99000, empty=True); same((about(p.dir)["chats"], about(p.dir)["opened"]), (2, 9.0), "about: an empty chat is no chat")
    q = Project("about-empty"); chat(q, STORE, "new", 99000, empty=True); same(about(q.dir), {"goal": "", "chats": 0, "opened": None}, "about: only an empty chat")
    index("# Brain\n## Goals\n- x\n"); same(about(p.dir)["goal"], "", "about: no goal")
    for bad in ("x", 9e999, -5, 10 ** 17):
        db.execute("UPDATE session_v2 SET time_updated = ?", (bad,)); same((about(p.dir)["chats"], about(p.dir)["opened"]), (2, None), f"about: {bad!r} is no time")


def about_no_routed():
    for i, where in enumerate((TOR, PROXY, TOR_PROXY)):
        p = Project(f"routed{i}"); chat(p, where, "a", 5000); same(about(p.dir), {"goal": "", "chats": 0, "opened": None}, f"about_no_routed: {where}")


def about_hostile():
    def quick(p, what, want="", within=1):
        t = time.time(); got = about(p.dir); took = time.time() - t
        check(took < within and got == {"goal": want, "chats": 0, "opened": None}, f"about_hostile: {what}, {took:.2f} s" + ("" if got["goal"] == want else f": {got!r}"[:200]))
    open(T + "/outside.md", "w").write("## Goal\n- secret\n"); os.makedirs(T + "/outside"); open(T + "/outside/INDEX.md", "w").write("## Goal\n- secret\n")
    p = Project("h-link"); os.makedirs(p.dir + "/brain"); f = p.dir + "/brain/INDEX.md"; os.symlink(T + "/outside.md", f); quick(p, "INDEX.md is a link")
    os.unlink(f); os.mkfifo(f); quick(p, "a pipe")
    os.unlink(f); open(f, "wb").write(b"## Goal\n- Big\n## Next\n" + b"x" * 50_000_000); quick(p, "50 MB", "Big")
    open(f, "wb").write(b"## Goal\n" + b"y" * 50_000_000); t = time.time(); n = len(about(p.dir)["goal"]); check(time.time() - t < 1 and n <= 100_000, "about_hostile: a goal of 50 MB")
    open(f, "w").write("## Goal\n- \x1b]8;;http://x\x07a\x1b[2J \u202eb\u200b\x9b\n"); got = about(p.dir)["goal"]
    check("a" in got and "b" in got and not [c for c in got if unicodedata.category(c) in ("Cc", "Cf")], f"about_hostile: control characters: {got!r}")
    p = Project("h-brain"); os.symlink(T + "/outside", p.dir + "/brain"); quick(p, "the brain is a link")
    for name, sql in (("view", "CREATE VIEW session_v2 AS SELECT 1 AS id, NULL AS parent_id, 5 AS time_updated, NULL AS time_archived"), ("virtual table", "CREATE VIRTUAL TABLE session_v2 USING fts5(id, parent_id, time_updated, time_archived)"),
                      ("computed column", "CREATE TABLE session_v2 (id, parent_id, time_archived, time_updated AS (length(id)))"), ("other columns", "CREATE TABLE session_v2 (id)")):
        p = Project("h-" + name); p.store().execute(sql); quick(p, name)
    for name, sql in (("the messages are a view", "CREATE VIEW session_message AS SELECT 'a' AS session_id, 'user' AS type"), ("no messages", None)):
        p = Project("h-" + name); db = chat(p, STORE, "a", 5000); db.execute("DROP TABLE session_message"); sql and db.execute(sql); quick(p, name)
    p = Project("h-slow"); db = p.store()   # no index: every chat scans the messages again, past rows that take long to step over
    db.executescript("""CREATE TABLE session_v2 (id, parent_id, time_updated, time_archived); CREATE TABLE session_message (data, session_id, type);
        WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n WHERE i < 10000) INSERT INTO session_v2 SELECT i, NULL, 5000, NULL FROM n;
        INSERT INTO session_message VALUES (zeroblob(20000000), 'x', 'user'), (zeroblob(20000000), 'x', 'user'), (zeroblob(20000000), 'x', 'user');""")
    db.close(); quick(p, "no index and large rows", within=2); shutil.rmtree(p.dir)
    p = Project("h-noise"); os.makedirs(p.dir + "/.sessions/data/opencode"); open(f"{p.dir}/{STORE}", "wb").write(os.urandom(9000)); quick(p, "random bytes")
    p = Project("h-store"); os.makedirs(p.dir + "/.sessions/data/opencode"); q = Project("h-other"); chat(q, STORE, "a", 5000); os.symlink(f"{q.dir}/{STORE}", f"{p.dir}/{STORE}"); quick(p, "the store is a link")
    same(about(T + "/not-there"), {"goal": "", "chats": 0, "opened": None}, "about_hostile: no such project")


def reply(p, db, hour, chat, tokens=None, type="assistant", data=None, parent=None):
    p.n += 1; ms = int((DAY0 + hour * 3600) * 1000); db.executescript("CREATE TABLE IF NOT EXISTS session_message (id text PRIMARY KEY, session_id text, type text, seq integer, time_created integer, time_updated integer, data text); CREATE TABLE IF NOT EXISTS session_v2 (id text PRIMARY KEY, parent_id text)")
    db.execute("INSERT OR IGNORE INTO session_v2 VALUES (?,?)", (chat, parent)); db.execute("INSERT INTO session_message VALUES (?,?,?,?,?,?,?)", (f"m{p.n}", chat, type, p.n, ms, ms + 5, data if data is not None else json.dumps({"tokens": tokens, "content": "secret words"})))


def how_full():
    t = lambda i, o=0, r=0, cr=0, cw=0: {"input": i, "output": o, "reasoning": r, "cache": {"read": cr, "write": cw}}
    p = Project("full"); same(chats(p.dir, 0, 1000), [], "how_full: never opened"); db = p.store()
    reply(p, db, 9, "a", t(100, 50, 25, 20, 5)); reply(p, db, 10, "a", t(900)); reply(p, db, 11, "a", type="compaction", data='{"status":"completed","summary":"secret words"}'); reply(p, db, 12, "a", type="compaction", data='{"status":"running"}')
    reply(p, db, 13, "helper", t(990), parent="a"); reply(p, db, 14, "b", t(5000)); reply(p, db, 15, "a", type="user", data='{"text":"secret words"}'); tor = p.store(TOR); reply(p, tor, 8, "c", t(300))
    same([(ts, id, used) for ts, _, id, used in chats(p.dir, 0, 1000)], [(at(8), "c", 30), (at(9), "a", 20), (at(10), "a", 90), (at(11), "m3", 100), (at(14), "b", 100)], "how_full: all tokens, a summary is a full one, helpers and what still runs are left out")
    same(len(chats(p.dir, int(at(11) * 1000), 1000)), 2, "how_full: only what is new"); check("secret" not in repr(chats(p.dir, 0, 1000)), "how_full: no text comes out")
    p = Project("full-bad"); db = p.store()
    for i, bad in enumerate(("{", "[]", "null", b"\xff\xfe", "{}", '{"tokens":7}', '{"tokens":{"input":"x"}}', '{"tokens":{"input":-5,"output":0,"reasoning":0,"cache":{"read":0,"write":0}}}', '{"tokens":{"input":1e999,"output":0,"reasoning":0,"cache":{"read":0,"write":0}}}', "[" * 100000)): reply(p, db, 9 + i, "a", data=bad)
    db.execute("UPDATE session_message SET time_created = 9e999 WHERE id = 'm1'"); reply(p, db, 30, "a", t(500)); same([c[3] for c in chats(p.dir, 0, 1000)], [50], "how_full: damaged ones are passed over")
    p = Project("full-old"); p.tool(p.store(), 9, "read", {"path": "a"}); check(refused(chats, p.dir, 0, 1000) and len(actions(p.dir)) == 1, "how_full: a store without them is refused, and its actions still count")
    p = Project("full-view"); p.store().executescript("CREATE VIEW session_message AS SELECT 1 AS id; CREATE TABLE session_v2 (id, parent_id)"); check(refused(chats, p.dir, 0, 1000), "how_full: a view is refused")


def first_prompt():
    p = Project("prompt"); same(prompted(p.dir, 0, 10**14), None, "first_prompt: never opened"); db = p.store()
    reply(p, db, 9, "a", {}); reply(p, db, 10, "helper", type="user", data='{"text":"secret words"}', parent="a")
    same(prompted(p.dir, 0, 10**14), None, "first_prompt: a reply and a helper's prompt are none")
    reply(p, db, 12, "a", type="user", data="{"); reply(p, db, 11, "a", type="user", data='{"text":"secret words"}'); reply(p, p.store(TOR), 13, "b", type="user", data="{}")
    ms = lambda h: int(at(h) * 1000)
    same(prompted(p.dir, 0, 10**14), at(11), "first_prompt: the oldest, whatever its text")
    same(prompted(p.dir, ms(11) + 1, 10**14), at(12), "first_prompt: only from then on")
    same(prompted(p.dir, ms(12) + 1, 10**14), at(13), "first_prompt: a Tor chat counts")
    same(prompted(p.dir, ms(13) + 1, 10**14), None, "first_prompt: none"); same(prompted(p.dir, 0, ms(10)), None, "first_prompt: none from a time to come")
    for bad in ("x", 9e999, -5): db.execute("UPDATE session_message SET time_created = ?", (bad,)); same(prompted(p.dir, 0, 10**14), at(13), f"first_prompt: {bad!r} is no time")
    p = Project("prompt-view"); p.store().executescript("CREATE VIEW session_message AS SELECT 1 AS id; CREATE TABLE session_v2 (id, parent_id)"); check(refused(prompted, p.dir, 0, 1), "first_prompt: a view is refused")
    p = Project("prompt-text"); p.store().executescript("CREATE TABLE session_message (session_id, type, time_created text); CREATE TABLE session_v2 (id, parent_id); INSERT INTO session_v2 VALUES ('a', NULL); INSERT INTO session_message VALUES ('a', 'user', '1')")
    same(prompted(p.dir, 0, 10**14), None, "first_prompt: nor is a time kept as text")


def real_store():
    import opencode_screen as S
    o = S.OpenCode("critters")
    try:
        check(o.until(S.READY, 30), "real_store: OpenCode opened"); o.type("work"); o.until("Reply number one.", 25)
        home = f"{S.T}/critters"; p = Project("real"); os.makedirs(p.dir + "/.sessions/data"); os.rename(home + "/d/opencode", p.dir + "/.sessions/data/opencode")
        same([(a.kind, a.habit, a.failed, abs(a.ts - time.time()) < 90) for a in actions(p.dir)], [("sleep", None, False, True)], "real_store: one shell action, read from its store")
        same({(used, abs(ts - time.time()) < 90) for ts, _, _, used in chats(p.dir, 0, 200000)}, {(26, True)}, "real_store: how full its chat is")
    finally: o.close(); shutil.rmtree(S.T, ignore_errors=True)


tests = [habits, kinds_and_targets, reads_the_fields, reads_on, reads_both_lists, reads_all_four_lists, skips_unfinished, failed, never_opened, refuses_link, refuses_view, leaves_no_trace, reads_a_closed_store, never_hangs, odd_dates, dones_from_history, replaced_line, has_limits, own_git_settings, about_a_project, about_no_routed, about_hostile, how_full, first_prompt, real_store]
try:
    for t in tests:
        if sys.argv[1:] and t.__name__ not in sys.argv[1:]: continue
        try: t()
        except Exception as e: check(False, f"{t.__name__}: {type(e).__name__} {e}")
finally: shutil.rmtree(T, ignore_errors=True)
print("all passed" if results and all(results) else "FAILED", flush=True); os._exit(not (results and all(results)))
