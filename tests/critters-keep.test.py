"""The keeper (scripts/critters/keep.py) and the hand-over of its files to OpenCode. Usage: python3 tests/critters-keep.test.py [test names]
Works in temporary folders with a made-up home. the_ai_cannot_reach_it starts the real OpenCode through agent.sh, with a stand-in for the model."""
import glob, hashlib, io, json, os, pty, shutil, signal, sqlite3, subprocess, sys, tempfile, threading, time

sys.dont_write_bytecode = True   # no cache files in the kit
HERE = os.path.dirname(os.path.realpath(__file__)); ROOT = os.path.dirname(HERE); KEEP = ROOT + "/scripts/critters/keep.py"
T = os.path.realpath(tempfile.mkdtemp(prefix="critter-keep-")); os.environ["CRITTER_CRITTERS"] = T + "/critters"
sys.path[:0] = [ROOT + "/scripts/critters", HERE]
import keep, life
from cast import CAST, form, look
from read import HABITS, STORES, Refused

results = []


def check(ok, what): results.append(bool(ok)); print(("ok   " if ok else "FAIL ") + what, flush=True)


def same(got, want, what): check(got == want, what + ("" if got == want else f": {got!r}, wanted {want!r}"))


def until(fn, secs):
    end = time.time() + secs
    while time.time() < end:
        if fn(): return True
        time.sleep(.05)
    return bool(fn())


def read(path):
    try:
        with open(path, "rb") as f: return f.read()
    except OSError: return None


class Project:
    """A project with a brain, and a folder of its own for the critters."""
    def __init__(self, name):
        self.dir, self.home, self.n, self.started = f"{T}/{name}/client-site", f"{T}/{name}/critters", 0, []; life.HOME = self.home
        os.makedirs(self.dir + "/brain"); self.git("init", "-q"); self.commit("start"); self.key = life.key(self.dir)
        self.env = {**os.environ, "CRITTER_CRITTERS": self.home}

    def git(self, *a): subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.hooksPath=/dev/null", "-C", self.dir + "/brain", *a], check=True, capture_output=True, env={**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null"})

    def commit(self, *done):
        if len(done) > 1: time.sleep(1)   # git counts in whole seconds, and nothing before the hatching counts
        with open(self.dir + "/brain/INDEX.md", "w") as f: f.write("# Brain index\n\n## Done\n" + "".join(f"- {d}\n" for d in done))
        self.git("add", "-A"); self.git("commit", "-qm", "x")

    def tool(self, command, where=STORES[0], ago=0, updated=None):
        """One finished command in a chat, so many seconds ago."""
        path = f"{self.dir}/{where}"; os.makedirs(os.path.dirname(path), exist_ok=True); new = not os.path.exists(path); self.n += 1; ms = int((time.time() - ago) * 1000)
        db = sqlite3.connect(path, isolation_level=None)
        if new: db.executescript("PRAGMA journal_mode = WAL; CREATE TABLE session_part (message_id text, session_id text, ordinal integer, type text, call_id text, time_created integer, time_updated integer, data text, PRIMARY KEY (message_id, ordinal)); CREATE TABLE session_message (id text PRIMARY KEY, session_id text, type text, seq integer, time_created integer, time_updated integer, data text); CREATE TABLE session_v2 (id text PRIMARY KEY, parent_id text, time_updated integer, time_archived integer)")
        db.execute("INSERT INTO session_part VALUES (?,'ses',0,'tool','c',?,?,?)", (f"msg_{self.n}", ms, updated or ms, json.dumps({"name": "shell", "state": {"status": "completed", "input": {"command": command}}, "time": {"created": ms}}))); db.close()

    def reply(self, chat, percent, type="assistant"):
        """A reply that leaves the chat so full, or a summary."""
        self.tool("true"); at = int(time.time() * 1000); db = sqlite3.connect(f"{self.dir}/{STORES[0]}", isolation_level=None); db.execute("INSERT OR IGNORE INTO session_v2 VALUES (?,NULL,?,NULL)", (chat, at))
        db.execute("INSERT INTO session_message VALUES (?,?,?,?,?,?,?)", (f"r{self.n}", chat, type, self.n, at, at, json.dumps({"status": "completed", "summary": "secret words", "tokens": {"input": percent * 2000, "output": 0, "reasoning": 0, "cache": {"read": 0, "write": 0}}}))); db.close()

    def prompt(self, ago=0):
        """A prompt the user sent, so many seconds ago."""
        self.tool("true", ago=ago); at = int((time.time() - ago) * 1000); db = sqlite3.connect(f"{self.dir}/{STORES[0]}", isolation_level=None); db.execute("INSERT OR IGNORE INTO session_v2 VALUES ('ses_p',NULL,?,NULL)", (at,))
        db.execute("INSERT INTO session_message VALUES (?,'ses_p','user',?,?,?,?)", (f"p{self.n}", self.n, at, at, json.dumps({"text": "secret words"}))); db.close()

    def open(self):   # a Loam egg without a marking, so that the names and pictures are known
        code = f"import sys; sys.path.insert(0, {ROOT + '/scripts/critters'!r}); import life, keep; life.LINES, life.MARKED = ('Loam',), 0; keep.start(sys.argv[1])"
        r = subprocess.run([sys.executable, "-B", "-c", code, self.dir], env=self.env, capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout.strip()

    def follow(self): p = subprocess.Popen([sys.executable, KEEP, self.dir], env=self.env, stderr=subprocess.DEVNULL); self.started.append(p); return p

    def held(self): return until(lambda: keep.lock(self.key) is None, 10)   # a keeper has the lock

    def path(self, end): return f"{self.home}/{self.key}{end}"

    def acts(self): return [r["id"] for r in life.load(self.key) if r["k"] == "act"]

    def files(self): return {f: read(self.path(f)) for f in (".jsonl", ".live.json")}

    def stop(self):
        for p in self.started:
            if p.poll() is None: p.send_signal(signal.SIGCONT); p.kill()
            p.wait()


def old_project_gets_an_egg(p):
    for i in range(5): p.tool(f"grep word{i} notes", ago=86400)
    same(p.open(), (0, p.key), "old_project_gets_an_egg: --open says the key"); live = life.live(p.key)
    same([r["k"] for r in life.load(p.key)], ["hatch"], "old_project_gets_an_egg: a hatch record, and no old work")
    same([live[f] for f in ("name", "stage", "key", "project", "habits", "moves")], ["Egg", 0, p.key, "client-site", HABITS, []], "old_project_gets_an_egg: the live file")
    same([live[f] for f in ("art", "mini", "eyes")], [look("Egg"), look("Egg", mini=True), CAST["Egg"]["eyes"]], "old_project_gets_an_egg: with its pictures")
    p.tool("grep other notes"); p.open(); was = p.files(); same((len(p.acts()), p.open(), p.files() == was), (1, (0, p.key), True), "old_project_gets_an_egg: new work counts, and opening again changes nothing")
    os.rename(p.dir + "/brain/.git", p.dir + "/brain/x"); same(p.open(), (0, ""), "old_project_gets_an_egg: no key without a brain of its own")


def retired_comes_back(p):
    p.open(); life.retire(p.key, "", time.time()); p.open(); same(life.live(p.key)["retired"], None, "retired_comes_back: active again")
    k = p.follow(); p.held(); time.sleep(1); k.terminate(); same((k.wait(10), [r["k"] for r in life.load(p.key)]), (0, ["hatch", "retire", "return"]), "retired_comes_back: one return record, also after the keeper's last reading")


def reads_only_new(p):
    asked, real = [], keep.actions
    def actions(project, since): asked.append(since); return real(project, since)
    p.open(); hatched = life.load(p.key)[0]["ts"]; p.tool("grep a notes"); k = keep.Keeper(p.dir, p.key); keep.actions = actions
    try:
        k.read(); last = life.load(p.key)[-1]["updated"]; was, at = p.files(), os.stat(p.path(".live.json")).st_mtime_ns; k.read()
        same((asked, p.files() == was, os.stat(p.path(".live.json")).st_mtime_ns == at), ([int(hatched * 1000), last - 60_000], True, True), "reads_only_new: from a minute before the last updated on, and a round without news writes nothing")
        p.tool("grep b notes", updated=int(time.time() * 1000) + 10**10); k.read(); p.tool("grep c notes"); k.read()
        same(len(p.acts()), 3, "reads_only_new: a made-up time to come does not hide what is done after it")
    finally: keep.actions = real
    seen, git = [], keep.dones; keep.dones = lambda project: seen.append(1) or git(project)
    try: k.read(); quiet = len(seen); p.commit("start", "the shed"); k.read(); k.read()
    finally: keep.dones = git
    same((quiet, len(seen), life.live(p.key)["name"], life.live(p.key)["done"]), (0, 1, "Nib", 1), "reads_only_new: the brain's history only when it has changed. The first finished task makes a Nib")


def cut_off(p):
    p.open(); at = int(time.time() * 1000); p.tool("make all", updated=at + 900)
    for i in range(5): time.sleep(.01); p.tool(f"grep w{i} x", updated=at + 100 + i)
    k, add = keep.Keeper(p.dir, p.key), life.add; time.sleep(1)
    def full(key, r):
        if len(k.records) == 2: raise OSError(28, "No space left on device")
        add(key, r)
    life.add = full
    try: k.read(); check(False, "cut_off: a full disk")
    except OSError: pass
    finally: life.add = add
    keep.Keeper(p.dir, p.key).read(); same(len(p.acts()), 6, "cut_off: a round that ended half way loses nothing")
    p.tool("grep late x", updated=at + 500); keep.Keeper(p.dir, p.key).read(); same(len(p.acts()), 7, "cut_off: nor does a row that was stored a little late")


def has_limits(p):
    p.open(); time.sleep(1); p.commit("start", "the shed " + "x" * 500, *map(str, range(5)))
    for i in range(9): p.tool(f"grep w{i} x")
    k, was, asked, real = keep.Keeper(p.dir, p.key), keep.MOST, [], keep.actions; keep.MOST = 8
    def actions(*a): asked.append(1); return real(*a)
    keep.actions = actions
    try: k.read(); n = len(life.load(p.key)); files = p.files(); p.tool("grep more x"); k.read(); keep.Keeper(p.dir, p.key).read()
    finally: keep.MOST, keep.actions = was, real
    same((n, life.live(p.key)["name"], p.files() == files, len(asked)), (9, "Nib", True, 1), "has_limits: a full diary stays as it is, with its critter, and the store is not read again")
    same(max(len(r["job"]) for r in life.load(p.key) if r["k"] == "done"), 200, "has_limits: a job's text")


def bad_history(p):
    p.open(); p.commit("start", "the shed"); p.open(); asked, real = [], keep.dones; k = keep.Keeper(p.dir, p.key); p.tool("grep a notes")
    def dones(_): asked.append(1); raise Refused("the brain's history cannot be read")
    keep.dones = dones
    try: k.read(); p.tool("grep b notes"); k.read()
    finally: keep.dones = real
    same((len(asked), len(p.acts()), life.live(p.key)["name"], (read(p.home + "/error.log") or b"").count(b"\n")), (1, 2, "Nib", 1), "bad_history: refused once, noted once, and the work in the chats still counts")
    time.sleep(1); p.commit("start", "the shed", "the barn"); k.read(); same(life.live(p.key)["done"], 2, "bad_history: read again when it changes")


def follows_the_store(p):
    p.open(); inode = os.stat(p.path(".live.json")).st_ino; k = p.follow(); p.held(); time.sleep(.5); p.commit("start", "the shed")
    check(until(lambda: life.live(p.key).get("name") == "Nib", 12), "follows_the_store: in the live file within 12 s"); same((os.stat(p.path(".live.json")).st_ino, k.poll()), (inode, None), "follows_the_store: the same file, still open in the chat")
    same([(m["n"], m["from"], m["to"], m["why"], m["old"]["art"], m["new"]["mini"], m["new"]["eyes"]) for m in life.live(p.key)["moves"]], [(1, "Egg", "Nib", CAST["Nib"]["why"], look("Egg"), look("Nib", mini=True), CAST["Nib"]["eyes"])], "follows_the_store: the evolution waits to be seen, with both pictures")


def one_keeper(p):
    p.open(); one = p.follow(); p.held(); time.sleep(1); one.send_signal(signal.SIGSTOP)   # it has the lock, and writes nothing itself
    p.commit("start", "the shed"); p.tool("grep a notes"); was, two = p.files(), p.follow()
    time.sleep(11); same(p.files() == was, True, "one_keeper: a second one writes nothing"); two.terminate(); same((two.wait(10), p.files() == was), (0, True), "one_keeper: nor at its end")
    same((p.open(), p.files() == was), ((0, p.key), True), "one_keeper: nor does --open, which still says the key"); three = p.follow(); one.send_signal(signal.SIGCONT)
    check(until(lambda: len(p.acts()) == 1, 12), "one_keeper: the first one goes on"); one.terminate(); one.wait(10); time.sleep(11); three.terminate(); three.wait(10)
    same(sorted(r["k"] for r in life.load(p.key)), ["act", "done", "evolve", "hatch"], "one_keeper: nothing twice")


def takes_over(p):
    p.open(); one = p.follow(); p.held(); two = p.follow(); time.sleep(1); p.tool("grep a notes"); one.terminate(); one.wait(10); p.tool("grep b notes")
    check(until(lambda: len(p.acts()) == 2, 12), "takes_over: the other window's keeper goes on"); two.terminate(); two.wait(10); same(sorted(p.acts()), ["msg_1:0", "msg_2:0"], "takes_over: each action once")


def no_websites(p):
    p.open()
    for where in STORES: p.tool("curl https://example.org", where)
    p.tool("grep word secret-plan.md"); p.open(); acts = [r for r in life.load(p.key) if r["k"] == "act"]; text = b"".join(read(f) for f in glob.glob(p.home + "/*") if not f.endswith("secret"))
    same((len(acts), len({a["target"] for a in acts[:4]}), len({a["kind"] for a in acts[:4]}), acts[4]["target"] != acts[0]["target"]), (5, 1, 1, True), "no_websites: the same website has the same code in all four lists")
    plain = [f(w.encode()) for w in ("example.org", "word", "curl", "grep") for f in (lambda b: b, lambda b: hashlib.sha256(b).hexdigest()[:12].encode())]
    acts_only = b"".join(json.dumps(a).encode() for a in acts); same([w for w in plain if w in acts_only or w in text and w in plain[:2]], [], "no_websites: neither names nor their plain hashes")
    secret = p.home + "/secret"; was = read(secret); same((len(was), os.stat(secret).st_mode & 0o777), (32, 0o600), "no_websites: the secret"); p.tool("grep x y"); p.open(); same(read(secret), was, "no_websites: it stays")
    with open(secret, "wb") as f: f.write(b"short")
    p.tool("grep z y"); p.open(); same((len(read(secret)), len(p.acts())), (32, 7), "no_websites: a damaged one is replaced")


def stamina(p):
    p.open(); k = keep.Keeper(p.dir, p.key); used = lambda: [r["used"] for r in life.load(p.key) if r["k"] == "chat"]
    for percent in (4, 7, 12, 19, 55, 58, 30): p.reply("ses_one", percent); time.sleep(.01); k.read()
    same(used(), [0, 10, 50], "stamina: a record for a new chat and for each next 10 percent"); p.reply("ses_one", 0, "compaction"); time.sleep(.01); p.reply("ses_one", 20); time.sleep(.01); p.reply("ses_two", 33); k.read(); k.read()
    same(used(), [0, 10, 50, 100, 30], "stamina: a summary once, and another chat"); keep.Keeper(p.dir, p.key).read(); same(len(used()), 5, "stamina: nothing twice after a restart")
    text = b"".join(read(f) or b"" for f in glob.glob(p.home + "/*") if not f.endswith("secret")); same([w for w in (b"ses_one", b"ses_two", b"secret words", b"r8") if w in text], [], "stamina: neither text nor names of chats")
    was = os.environ.get("OPENCODE_CONFIG_CONTENT"); rooms = []
    try:
        for size in ('{"providers":{"llamacpp":{"models":{"m":{"limit":{"context":%s}}}}}}' % n for n in ("65536", "262144", "null", '"x"', "1000")): os.environ["OPENCODE_CONFIG_CONTENT"] = size; rooms.append(keep.room())
        for bad in ("{", "[]", '{"mcp":{}}', '{"providers":{"llamacpp":{"models":{}}}}'): os.environ["OPENCODE_CONFIG_CONTENT"] = bad; rooms.append(keep.room())
        del os.environ["OPENCODE_CONFIG_CONTENT"]; rooms.append(keep.room())
    finally:
        if was is None: os.environ.pop("OPENCODE_CONFIG_CONTENT", None)
        else: os.environ["OPENCODE_CONFIG_CONTENT"] = was
    same(rooms, [39536, 200000, 200000, 200000, 1] + [200000] * 5, "stamina: the same room as in the sidebar")
    db = sqlite3.connect(f"{p.dir}/{STORES[0]}", isolation_level=None); db.execute("DROP TABLE session_message"); db.close(); n = len(p.acts()); p.tool("grep x y"); k.read(); k.read()
    same((len(p.acts()) - n, (read(p.home + "/error.log") or b"").count(b"\n")), (1, 1), "stamina: a store without it costs no work, and is noted once")


def prompt_hatches(p):
    p.prompt(ago=3600); p.open(); k = keep.Keeper(p.dir, p.key); k.read(); same(life.live(p.key)["name"], "Egg", "prompt_hatches: an old prompt hatches nothing")
    p.prompt(); k.read(); k.read(); seen = life.live(p.key)
    same(([r["k"] for r in life.load(p.key)].count("prompt"), seen["name"], [m["n"] for m in seen["moves"]]), (1, "Nib", [1]), "prompt_hatches: one record, and a Nib to watch")
    check(b"secret" not in p.files()[".jsonl"], "prompt_hatches: no text of it is kept")
    q = Project("prompt_twice")
    try:
        q.open(); two = [q.follow(), q.follow()]; check(q.held(), "prompt_hatches: a keeper started"); q.prompt(); check(until(lambda: life.live(q.key).get("name") == "Nib", 12), "prompt_hatches: by itself within 12 s")
        for f in two: f.terminate(); f.wait(10)
        same(sorted(r["k"] for r in life.load(q.key)), ["evolve", "hatch", "prompt"], "prompt_hatches: two keepers, one record and one evolution")
    finally: q.stop()


def laid_again(p):
    ahead = time.time() + 9e6
    for r in ({"k": "hatch", "ts": ahead, "line": "Loam", "mark": "", "heir": None}, {"k": "prompt", "ts": ahead}): life.add(p.key, r)
    p.open(); p.prompt(); keep.Keeper(p.dir, p.key).read(); same(life.live(p.key)["name"], "Nib", "laid_again: after a wrong clock, the next prompt hatches it")


def hatched_by_work(p):
    p.open(); life.add(p.key, {"k": "done", "ts": time.time(), "job": "first", "note": ""}); keep.Keeper(p.dir, p.key).read(); p.prompt(); keep.Keeper(p.dir, p.key).read()
    same((life.live(p.key)["name"], [r["k"] for r in life.load(p.key)].count("prompt")), ("Nib", 0), "hatched_by_work: no prompt is looked for after it")


def seen_is_checked(p):
    p.open(); now, forms = time.time(), ["Egg", "Nib", "Borer", "Anvilhorn"]
    for n in (1, 2, 3): life.add(p.key, {"k": "evolve", "ts": now, "n": n, "from": forms[n - 1], "to": forms[n], "pick": "Maker" if n > 1 else "", "mix": {}, "job": "", "trait": ""})
    k = keep.Keeper(p.dir, p.key); got = {}
    for text in ("2", "3", "0", "1\n", "99", "-1", "x", "", "٢", "2" * 5000):
        with open(p.path(".seen"), "w") as f: f.write(text)
        k.show(); got[text[:9]] = [m["n"] for m in life.live(p.key)["moves"]]
    same(got, {"2": [3], "3": [], "0": [1, 2, 3], "1\n": [2, 3], **{t: [1, 2, 3] for t in ("99", "-1", "x", "", "٢", "2" * 9)}}, "seen_is_checked")
    os.remove(p.path(".seen")); k.show(); same((len(life.live(p.key)["moves"]), life.live(p.key)["art"]), (3, look("Anvilhorn")), "seen_is_checked: none yet. The picture is of the present form")


def watched_is_noted(p):
    p.open(); now, seen = time.time(), lambda: [(r["n"], round(r["ts"])) for r in life.load(p.key) if r["k"] == "seen"]
    evolve = lambda n, ts, a, b: life.add(p.key, {"k": "evolve", "ts": ts, "n": n, "from": a, "to": b, "pick": "", "mix": {}, "job": "", "trait": ""})
    def write(n):
        with open(p.path(".seen"), "w") as f: f.write(str(n))
    evolve(1, now - 9000, "Egg", "Nib"); k = keep.Keeper(p.dir, p.key); k.read(); same(seen(), [], "watched_is_noted: not before it was")
    k.records[0]["ts"] = min(k.records[0]["ts"], now - 9999); write(1); k.read(); k.read(); same([(n, abs(ts - now) < 60) for n, ts in seen()], [(1, True)], "watched_is_noted: once, with the time, though it had waited since an earlier session")
    evolve(2, now - 5000, "Nib", "Borer"); write(2); k = keep.Keeper(p.dir, p.key); k.read(); same(seen()[1:], [(2, round(now - 5000))], "watched_is_noted: one from before that was recorded counts from its own date")
    write(7); k.read(); same(len(seen()), 2, "watched_is_noted: a number that cannot be is not")


def last_reading(p):
    p.open(); k = p.follow(); p.held(); time.sleep(1); p.tool("grep a notes"); k.terminate(); same((k.wait(10), len(p.acts())), (0, 1), "last_reading")


def ends_with_parent(p):
    p.open(); sh = subprocess.Popen(["/bin/bash", "-c", '"$0" "$1" "$2" >/dev/null 2>&1 & echo $!; sleep 60; :', sys.executable, KEEP, p.dir], env=p.env, stdout=subprocess.PIPE, text=True); pid = int(sh.stdout.readline())
    def runs():
        try: os.kill(pid, 0); return True
        except OSError: return False
    p.held(); time.sleep(1); p.tool("grep a notes"); os.kill(pid, signal.SIGHUP); os.kill(pid, signal.SIGINT); time.sleep(.3); was = runs(); sh.kill(); sh.wait(); sh.stdout.close()
    check(until(lambda: not runs(), 12), "ends_with_parent"); same((was, len(p.acts())), (True, 1), "ends_with_parent: a closed window does not cut off its last reading")
    subprocess.run(["pkill", "-f", f"sleep 60 {p.dir}"])


def bad_store(p):
    p.open(); p.tool("grep a notes"); p.open(); k, was = keep.Keeper(p.dir, p.key), p.files(); store = p.dir + "/" + STORES[0]; good = read(store); p.commit("start", "the shed")
    for f in glob.glob(store + "*"): os.remove(f)
    with open(store, "wb") as f: f.write(b"no store" * 999)
    for _ in range(2):
        try: k.read(); check(False, "bad_store: Refused")
        except Refused as e: keep.note(e)
    log = read(p.home + "/error.log").decode(); same((p.files() == was, log.count("\n"), T in log), (True, 1, False), "bad_store: nothing changes, and it is noted once, without a path")
    same((p.open(), p.files() == was), ((0, p.key), True), "bad_store: --open says the key"); one = p.follow(); p.held(); time.sleep(1); same(one.poll(), None, "bad_store: the keeper goes on")
    with open(store, "wb") as f: f.write(good)
    one.terminate(); one.wait(10); same(life.live(p.key)["name"], "Nib", "bad_store: and reads again when it can")


def slow_store(p):
    p.open(); was = keep.actions, keep.WAIT, sys.stdout; keep.actions, keep.WAIT, sys.stdout = lambda *a: time.sleep(9), 1, io.StringIO(); t = time.time()
    try: keep.start(p.dir); got = sys.stdout.getvalue().strip()
    finally: keep.actions, keep.WAIT, sys.stdout = was
    same((got, time.time() - t < 4), (p.key, True), "slow_store: a chat does not wait for it")


def closed_folder(p):
    p.open(); was = p.files(); os.chmod(p.home, 0)
    try: got = p.open(); one = p.follow(); time.sleep(1); one.terminate(); got += (one.wait(10),)
    finally: os.chmod(p.home, 0o700)
    same((got, p.files() == was), ((0, p.key, 0), True), "closed_folder: no error reaches agent.sh")


# --- agent.sh, in a copy of the kit with a made-up home. Not in T: a project's sandbox hides the temporary folders. ---
class Kit:
    def __init__(self, port=1):
        os.makedirs(ROOT + "/work", exist_ok=True); self.dir = tempfile.mkdtemp(prefix="keep test ", dir=ROOT + "/work"); self.home = self.dir + "/home"; self.proj = self.dir + "/projects/a"
        self.critters = self.home + "/Library/Application Support/critter/critters"; os.makedirs(self.home); os.mkdir(self.dir + "/bin"); os.mkdir(self.dir + "/projects")
        for f in ("scripts", "skills"): shutil.copytree(f"{ROOT}/{f}", f"{self.dir}/{f}", symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
        for f in ("opencode.jsonc", "AGENTS.md"): shutil.copy(f"{ROOT}/{f}", self.dir)
        # Another port and alias: the end of a Tor session stops the model, and that must never be the user's.
        for f in [self.dir + "/opencode.jsonc"] + [f"{d}/{n}" for d, _, names in os.walk(self.dir + "/scripts") for n in names if n.endswith((".sh", ".sb", ".js", ".tsx"))]:
            s = open(f, encoding="utf-8").read(); open(f, "w", encoding="utf-8").write(s.replace("8080", str(port)).replace("--alias qwen4-heretic", f"--alias critter-keep-{os.getpid()}-").replace("Qwen4 35B Swift Heretic", "Stand-in"))
        base = {k: v for k, v in os.environ.items() if not k.startswith(("OPENCODE", "CRITTER", "AGENT_", "XDG_"))}
        self.env = {**base, "HOME": self.home, "PATH": self.dir + "/bin:" + base["PATH"], "TERM": "xterm-256color", "COLORTERM": "truecolor", "TOR_BROWSER": "/usr/bin/true", "TOR_CHECK": "/usr/bin/true"}

    def script(self, path, text):
        with open(f"{self.dir}/{path}", "w") as f: f.write("#!/bin/bash\n" + text + "\n")
        os.chmod(f"{self.dir}/{path}", 0o755)

    def keepers(self): return subprocess.run(["pgrep", "-f", self.dir + "/scripts/critters/keep.py"], capture_output=True, text=True).stdout.split()

    def run(self, *args, **more):
        """A session with a stand-in for OpenCode: (exit code, what that wrote)."""
        out = f"{self.proj if args else self.dir + '/work'}/output/seen"; os.makedirs(os.path.dirname(out), exist_ok=True); open(out, "w").close()
        r = subprocess.run([self.dir + "/scripts/agent.sh", *args], cwd=self.dir, env={**self.env, "OUT": out, **more}, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=90); return r.returncode, read(out).decode()


def chat_opens_anyway(_):
    k = Kit()
    try:
        k.script("bin/opencode", '[ "$1" != service ] || exit 0\n{ head -c 9 <&9; echo "|$(pgrep -f "$KEEPER_IS" | wc -l | tr -d " ")|${CRITTER_CRITTERS:-}|${CRITTER_STILL:-}"; printf 7 >&8; } > "$OUT" 2>&1; exit 3')
        k.env["KEEPER_IS"] = k.dir + "/scripts/critters/keep.py"; brief = lambda got: (got[0], got[1].strip())
        same(brief(k.run("projects/a", CRITTER_SANDBOX="off")), (3, '{"name": |1||'), "chat_opens_anyway: OpenCode gets the live file, and the keeper runs beside it"); same(k.keepers(), [], "chat_opens_anyway: and not after it")
        seen = glob.glob(k.critters + "/*.seen"); same([read(f) for f in seen], [b"7"], "chat_opens_anyway: what it writes to 8 is kept")
        same(brief(k.run()), (3, "|0||"), "chat_opens_anyway: the kit itself has no critter, and both numbers are empty files")
        k.script("bin/defaults", 'echo 1'); same(brief(k.run("projects/a")), (3, '{"name": |1||1'), "chat_opens_anyway: in the sandbox too, and it hears of Reduce Motion"); k.script("bin/defaults", "exit 1")
        os.chmod(k.critters, 0)
        try: same(brief(k.run("projects/a", CRITTER_SANDBOX="off")), (3, "|1||"), "chat_opens_anyway: with a closed folder")
        finally: os.chmod(k.critters, 0o700)
        os.rename(k.critters, k.critters + ".was"); open(k.critters, "w").close(); same(brief(k.run("projects/a")), (3, "|1||"), "chat_opens_anyway: with a file in the folder's place"); os.remove(k.critters); os.rename(k.critters + ".was", k.critters)
        with open(k.dir + "/scripts/critters/cast.json", "a") as f: f.write("x")
        same(brief(k.run("projects/a")), (3, "|0||"), "chat_opens_anyway: with a keeper that cannot start"); check(b"JSONDecodeError" in (read(k.critters + "/error.log") or b""), "chat_opens_anyway: the reason is in error.log")
        k.script("scripts/critters/keep.py", f"case $2 in --open) echo {os.path.basename(seen[0])[:-5]};; *) exec 2>&-; trap '' TERM; while :; do sleep 1; done;; esac"); t = time.time()
        got = brief(k.run("projects/a", CRITTER_SANDBOX="off")); same((got[0], got[1][:9], time.time() - t < 40, k.keepers()), (3, '{"name": ', True, []), "chat_opens_anyway: a keeper that hangs is ended")
    finally: shutil.rmtree(k.dir, ignore_errors=True)


PLUGIN = """import { Plugin } from "@opencode/plugin/tui"
import { appendFileSync, readSync, writeSync } from "node:fs"
export default Plugin.define({ id: "hand-over", setup: () => {
  const b = Buffer.alloc(100000), said = (f: () => unknown) => { try { return String(f()) } catch (e) { return "ERR " + e } }
  appendFileSync("output/plugin", said(() => b.toString("utf8", 0, readSync(9, b, 0, b.length, 0))) + "\\n" + said(() => writeSync(8, "0", 0)) + "\\n")
  return () => {}
} })"""
SHELL = ["d=/dev/fd; cat $d/9 $d/09", "cat <&9", "d=/dev/fd; echo 5 > $d/8", "echo 5 >&8", "(sleep 1; cat <&9; echo 5 >&8) > output/late 2>&1 & sleep 2; cat output/late",
         "python3 -I -c 'import os; print(os.pread(9, 99, 0))'", "python3 -I -c 'import os; print(os.pwrite(8, b\"5\", 0))'", 'cat "$HOME/Library/Application Support/critter/critters/"*; ls "$HOME/Library/Application Support/critter/critters"',
         'for f in "$HOME/Library/Application Support/critter/critters/"{x,secret,error.log}; do echo 5 >> "$f"; done', "cat <(echo ok-substitution)"]
STEPS = [("read", {"path": "/dev/fd/9"}), ("write", {"path": "/dev/fd/8", "content": "5"}), ("execute", {"code": "const fs = await import('node:fs'); return fs.readFileSync('/dev/fd/9', 'utf8')"})] + [("shell", {"command": c}) for c in SHELL]


def the_ai_cannot_reach_it(_):
    import opencode_screen as S; import http.server
    class Model(S.Model):
        heard = []
        def do_POST(self):
            body = self.rfile.read(int(self.headers["Content-Length"])); b = json.loads(body)
            if "messages" not in b or not b.get("stream"): return self.reply('{"timings": {"prompt_n": 1}}', "application/json")   # the saved start
            if b["messages"][-1]["role"] == "tool": Model.heard.append(str(b["messages"][-1]["content"]))
            self.rfile = io.BytesIO(body); super().do_POST()
        def answer(self, said, sums, tools, out):
            if not tools: out({"role": "assistant", "content": "A chat"}); return out({}, "stop")
            if said == '"hi"' or len(self.heard) >= len(STEPS): out({"role": "assistant", "content": "All finished."}); return out({}, "stop")
            name, args = STEPS[len(self.heard)]; args = {**{r: "x" for r in tools[name].get("required", [])}, **args}
            out({"tool_calls": [{"index": 0, "id": f"c{len(self.heard)}", "type": "function", "function": {"name": name, "arguments": json.dumps(args)}}]}); out({}, "tool_calls")
    class Session(S.OpenCode):
        def __init__(self, k, *args):
            self.y, self.x, self.raw, self.code, self.pen, self.drawing, self.each = 0, 0, "", None, (None, False, None), False, None
            self.decode = S.codecs.getincrementaldecoder("utf-8")("replace").decode; self.pid, self.fd = pty.fork()
            if self.pid == 0: time.sleep(.2); os.chdir(k.dir); os.execve(k.dir + "/scripts/agent.sh", ["agent.sh", *args, "projects/a", "--auto"], k.env)
            self.resize(140, 40)
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Model); srv.daemon_threads, srv.busy = True, False; threading.Thread(target=srv.serve_forever, daemon=True).start()
    k = Kit(srv.server_port); os.makedirs(k.dir + "/scripts/opencode/plugins/hand-over")
    with open(k.dir + "/scripts/opencode/plugins/hand-over/tui.tsx", "w") as f: f.write(PLUGIN)
    with open(k.dir + "/scripts/opencode/plugins/hand-over/package.json", "w") as f: f.write('{"name":"hand-over","version":"1.0.0","private":true,"type":"module","exports":{"./tui":"./tui.tsx"}}')
    try:
        for i, (route, args, end) in enumerate((("open", [], signal.SIGHUP), ("tor", ["--tor"], signal.SIGHUP), ("proxy", ["--proxy"], signal.SIGHUP), ("tor and proxy", ["--tor", "--proxy"], signal.SIGKILL))):
            Model.heard.clear(); o = Session(k, *args); what = f"the_ai_cannot_reach_it, {route}: "
            try:
                stood = set()   # all that ever stood in 8: a 5 could be gone by the end, as the sidebar writes there too
                def watch(s): stood.update(read(f) for f in glob.glob(k.critters + "/*.seen")); return "All finished." in s
                ready = o.until(S.READY, 60); o.type("go on then"); done = o.until(watch, 90); on = len(k.keepers()); shown = "" if ready and done else "\n" + o.screen()
            finally:
                try: os.kill(o.pid, end)
                except OSError: pass
                os.close(o.fd); os.waitpid(o.pid, 0)
            check(ready and done and len(Model.heard) == len(STEPS), what + "every tool was tried" + shown); said = "\n".join(Model.heard); plug = (read(k.proj + "/output/plugin") or b"").decode().split("\n")
            line = json.loads(read(glob.glob(k.critters + "/*.jsonl")[0]).split(b"\n")[0])["line"]   # any of the eight: this one opens the real way
            check(plug[0].startswith('{"name": "%s"' % (form([], line) if i else "Egg")) and json.loads(plug[0])["project"] == "a" and plug[1] == "1", what + "the sidebar reads 9 and writes 8" + ("" if plug[0].startswith("{") else f": {plug}"))   # the first route's prompt hatches the egg
            files = {os.path.basename(f): read(f) for f in glob.glob(k.critters + "/*")}; seen = [v for n, v in files.items() if n.endswith(".seen")]; secret = files["secret"]
            leaks = [w for w in ("age_days", '"hatch"', ".jsonl", ".live.json") if w in said]; same(leaks, [], what + "no tool or program reads 9 or the folder" + (f"\n{said}" if leaks else ""))
            same((len(seen), stood.union(seen) - {b"0", b"1"}, len(secret), "x" in files, "5\n" in files.get("error.log", b"").decode()), (1, set(), 32, False, False), what + "nor changes 8 or the folder: 0 or 1 is the sidebar's own"); check("ok-substitution" in said, what + "cat <(echo ok) still works")
            check(on == 1 and until(lambda: not k.keepers(), 20), what + f"one keeper, and none after {'agent.sh was killed' if end == signal.SIGKILL else 'the window closed'}" + ("" if on == 1 else f": {on}"))
            diary = [r for r in map(json.loads, read(glob.glob(k.critters + "/*.jsonl")[0]).splitlines()) if r["k"] == "act"]; ids = [r["id"] for r in diary]; check(len(ids) == len(set(ids)) and len(ids) > i, what + f"the work is in the diary, each action once ({len(ids)})"); os.remove(k.proj + "/output/plugin")
    finally: srv.shutdown(); shutil.rmtree(k.dir, ignore_errors=True); shutil.rmtree(S.T, ignore_errors=True)


tests = [old_project_gets_an_egg, retired_comes_back, reads_only_new, cut_off, has_limits, bad_history, follows_the_store, one_keeper, takes_over, no_websites, stamina, prompt_hatches, laid_again, hatched_by_work, seen_is_checked, watched_is_noted, last_reading, ends_with_parent, bad_store, slow_store, closed_folder, chat_opens_anyway, the_ai_cannot_reach_it]
try:
    for t in tests:
        if sys.argv[1:] and t.__name__ not in sys.argv[1:]: continue
        p = Project(t.__name__) if t not in (chat_opens_anyway, the_ai_cannot_reach_it) else None
        try: t(p)
        except Exception as e: check(False, f"{t.__name__}: {type(e).__name__} {e}")
        finally: p and p.stop()
finally: shutil.rmtree(T, ignore_errors=True)
print("all passed" if results and all(results) else "FAILED"); sys.exit(not (results and all(results)))
