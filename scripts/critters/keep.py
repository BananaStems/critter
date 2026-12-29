#!/usr/bin/env python3
"""The keeper: brings a critter's diary and live file up to date with the work in its project. scripts/agent.sh starts it, outside the AI's sandbox.
  keep.py <project folder> --open   gives the project an egg, or brings its critter back, and prints the critter's key ("" without one)
  keep.py <project folder>          follows the project until SIGTERM, or until the program that started it has ended
One keeper at a time holds <key>.lock and writes. What the chat's screens have shown stands in <key>.seen, the number of an evolution."""
import fcntl, hashlib, hmac, json, math, os, random, re, signal, sys, time, traceback

sys.dont_write_bytecode = True   # a cache file new in the kit would count as a change after a session without the sandbox
import life
from cast import CAST, look
from read import HABITS, MOST, Refused, actions, chats, dones, prompted

EVERY, WAIT = 10, 20   # seconds: between two rounds, and the longest that a chat waits for its critter
TEXT = 200   # characters of a finished task that are kept


def lock(key):
    """The open lock, to be kept, or None while another keeper has it."""
    os.makedirs(life.HOME, 0o700, exist_ok=True); f = open(f"{life.HOME}/{key}.lock", "w")
    try: fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB); return f
    except BlockingIOError: f.close()


def secret():
    """Codes made with it cannot be guessed back to a website or a file, as plain hashes can. A new one only makes old targets count as new once."""
    path = life.HOME + "/secret"
    with life._locked():
        try:
            with open(path, "rb") as f: found = f.read()
        except FileNotFoundError: found = b""
        if len(found) != 32:
            found = os.urandom(32)
            with open(os.open(path + ".new", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600), "wb") as f: f.write(found)
            os.replace(path + ".new", path)
    return found


def room():
    """The tokens at which a chat is summarised, as used() in critter-status/tui.tsx counts them. scripts/agent.sh passes on a context set by hand."""
    try: size = int(next(iter(json.loads(os.environ["OPENCODE_CONFIG_CONTENT"])["providers"]["llamacpp"]["models"].values()))["limit"]["context"])
    except (KeyError, ValueError, TypeError, AttributeError, StopIteration): size = 262144
    return max(1, size - (62144 if size >= 262144 else 26000))


class Keeper:
    def __init__(self, project, key):
        self.project, self.key, self.records, self.secret, self.shown, self.history, self.full = project, key, life.load(key), secret(), life.live(key), None, False
        self.room, self.levels = room(), {}
        for r in self.records:
            if r["k"] == "chat": self.levels[r["id"]] = max(r["used"], self.levels.get(r["id"], 0))
        self.before = self.watched()   # watched in an earlier session, and perhaps before that was recorded
        self.heard = max((int(r["ts"] * 1000) for r in self.records if r["k"] == "chat"), default=0)   # ms: the newest reply counted for stamina

    def code(self, text): return hmac.new(self.secret, text.encode("utf-8", "surrogatepass"), hashlib.sha256).hexdigest()[:12]

    def read(self):
        """One round. When the store is refused, nothing changes. When the brain is, the work in the chats still counts.
        A full diary is read once more, for what is due, and then left as it is."""
        now, born = time.time(), next((r["ts"] for r in reversed(self.records) if r["k"] == "hatch"), None)
        if born is None or self.full: return   # only an opening hatches an egg
        self.full, new = len(self.records) >= MOST, []
        # A minute back, as a row can be stored a little after a newer one.
        since = max((r["updated"] - 60_000 for r in self.records if r["k"] == "act" and r["updated"] <= now * 1000), default=int(born * 1000))   # a made-up time to come would hide all work until then
        if not self.full: new = [{"k": "act", **a._asdict(), "kind": self.code(a.kind), "target": self.code(a.target)} for a in actions(self.project, since) if a.habit and a.ts >= born]
        try: s = os.lstat(self.project + "/brain/.git/logs/HEAD"); history = s.st_mtime_ns, s.st_size, s.st_ino
        except OSError: history = None   # git keeps none: look each time
        if not self.full and (history is None or history != self.history):
            try: new += [{"k": "done", "ts": d.ts, "job": d.job[:TEXT], "note": d.note[:TEXT]} for d in dones(self.project) if d.ts >= born]
            except Refused as e: note(e)
        name = lambda r: (r["k"], r.get("id") or r.get("job", "")[:TEXT]); known = {name(r) for r in self.records if r["k"] in ("act", "done")}
        for r in sorted(new, key=lambda r: r.get("updated", r["ts"] * 1000)):   # as `since` goes on from the newest: a round that is cut off must lose nothing
            if name(r) not in known and len(self.records) < MOST: self.add(r); known.add(name(r))
        # Looked for until this egg has one. By place in the diary: one from before the egg was laid again may bear a later time.
        if not self.full and life._last(self.records, "prompt", "hatch")["k"] == "hatch" and not any(r["k"] == "evolve" for r in self.records):
            try:
                ts = prompted(self.project, math.ceil(born * 1000), int(now * 1000))
                if ts: self.add({"k": "prompt", "ts": ts})
            except Refused as e: note(e)
        if not self.full:
            try: self.listen(now, born)
            except Refused as e: note(e)
        n = self.watched()
        if n and not any(r["k"] == "seen" and r["n"] == n for r in self.records): self.add({"k": "seen", "ts": next(r["ts"] for r in self.records if r["k"] == "evolve" and r["n"] == n) if n == self.before else now, "n": n})
        for r in life.grow(self.records, now): self.add(r)
        self.history = history; self.show()

    def listen(self, now, born):
        """Stamina: a record when a chat is new or passes the next 10 percent."""
        for ts, updated, id, used in chats(self.project, max(int(born * 1000), min(self.heard, int(now * 1000)) - 60_000), self.room):
            id, used = self.code(id), used // 10 * 10
            if born <= ts <= now and used > self.levels.get(id, -1) and len(self.records) < MOST: self.add({"k": "chat", "ts": ts, "id": id, "used": used}); self.levels[id] = used
            self.heard = max(self.heard, updated)

    def watched(self):
        """The last evolution that the chat's screens have shown, 0 for none and for a number that cannot be: better an evolution twice than none."""
        try:
            with open(f"{life.HOME}/{self.key}.seen", "rb") as f: text = f.read(9).strip()
        except OSError: text = b""
        n = int(text) if re.fullmatch(rb"[0-9]+", text) else 0
        return n if any(r["k"] == "evolve" and r["n"] == n for r in self.records) else 0

    def add(self, record): life.add(self.key, record); self.records.append(record)

    def show(self):
        """Brings the live file up to date, if anything in it has changed."""
        seen = life.view(self.records); events, picture = seen["events"], lambda name: {"art": look(name, seen["mark"]), "mini": look(name, seen["mark"], mini=True), "eyes": CAST[name]["eyes"]}
        last = self.watched()
        moves = [{**{f: e[f] for f in ("n", "from", "to")}, "why": CAST[e["to"]]["why"], "old": picture(e["from"]), "new": picture(e["to"])} for e in events if e["n"] > last]
        seen.update(key=self.key, project=os.path.basename(os.path.realpath(self.project)), habits=HABITS, moves=moves, **picture(seen["name"]))
        if seen != self.shown: life.save(self.key, seen); self.shown = seen


said = None
def note(e):
    """One line in error.log, once for the same reason in a row. Only Refused has a text that names no file."""
    global said
    what = str(e) if isinstance(e, Refused) else "{0}, {1.name} line {1.lineno}".format(type(e).__name__, traceback.extract_tb(e.__traceback__)[-1])
    if what == said: return
    said = what
    try:
        with open(life.HOME + "/error.log", "a") as f: f.write(f"{time.strftime('%d/%m/%Y %H:%M:%S')} {what}\n")
    except OSError: pass


def start(project):
    """On opening. Another window's keeper has done all this already."""
    def late(*_): raise TimeoutError
    signal.signal(signal.SIGALRM, late); signal.alarm(WAIT); key = life.key(project)
    try:
        held = key and lock(key)
        if held: life.begin(key, project, time.time(), random.Random()); keeper = Keeper(project, key); keeper.show(); keeper.read()
    except Exception as e: note(e)   # too late: the keeper reads the rest
    signal.alarm(0); print(key)


def follow(project):
    # A closed window and Ctrl-C reach it too, and must not cut off the last reading. SIGTERM waits until a round is over.
    for s in (signal.SIGHUP, signal.SIGINT): signal.signal(s, signal.SIG_IGN)
    signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGTERM])
    parent, key, held, keeper, over = os.getppid(), life.key(project), None, None, False
    ended = lambda: signal.SIGTERM in signal.sigpending() or os.getppid() != parent or parent == 1
    while key:
        over = ended()
        try:
            held = held or lock(key)
            if held and not keeper: keeper = Keeper(project, key)
            if keeper: keeper.read()
        except Exception as e: note(e)
        if over: return
        end = time.monotonic() + EVERY
        while time.monotonic() < end and not ended(): time.sleep(.1)


if __name__ == "__main__": (start if sys.argv[2:] == ["--open"] else follow)(sys.argv[1])
