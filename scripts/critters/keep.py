#!/usr/bin/env python3
"""The keeper: brings a critter's diary and live file up to date with the work in its project. scripts/agent.sh starts it, outside the AI's sandbox.
  keep.py <project folder> --open   gives the project an egg, or brings its critter back, and prints the critter's key ("" without one)
  keep.py <project folder>          follows the project until SIGTERM, or until the program that started it has ended
One keeper at a time holds <key>.lock and writes. What the chat's screens have shown stands in <key>.seen, the number of an evolution."""
import fcntl, hashlib, hmac, os, random, re, signal, sys, time, traceback

sys.dont_write_bytecode = True   # a cache file new in the kit would count as a change after a session without the sandbox
import life
from cast import CAST, look
from read import HABITS, MOST, Refused, actions, dones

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


class Keeper:
    def __init__(self, project, key):
        self.project, self.key, self.records, self.secret, self.shown, self.history, self.full = project, key, life.load(key), secret(), life.live(key), None, False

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
        for r in life.grow(self.records, now): self.add(r)
        self.history = history; self.show()

    def add(self, record): life.add(self.key, record); self.records.append(record)

    def show(self):
        """Brings the live file up to date, if anything in it has changed."""
        seen = life.view(self.records); events, picture = seen["events"], lambda name: {"art": look(name, seen["mark"]), "mini": look(name, seen["mark"], mini=True), "eyes": CAST[name]["eyes"]}
        try:
            with open(f"{life.HOME}/{self.key}.seen", "rb") as f: text = f.read(9).strip()
        except OSError: text = b""
        last = int(text) if re.fullmatch(rb"[0-9]+", text) else 0
        if events and last > events[-1]["n"]: last = 0   # better an evolution twice than none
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
