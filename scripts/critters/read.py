"""What the AI did in a project: its actions from the chat store, and the finished tasks from the brain's history.
The AI writes both. So they are only read, no link is followed, and what does not look right is refused or left out."""
import contextlib, hashlib, io, json, os, re, sqlite3, stat, subprocess, threading, time, unicodedata

from score import Action, Done

HERE = os.path.dirname(os.path.abspath(__file__))
with open(HERE + "/habits.json") as f: HABITS = json.load(f)
LEAD, TEST = re.compile(HABITS["lead"]), re.compile(HABITS["test"])
# The parts of a command: 1, 2 output into a file (1: which stream), 3 a here-document or a file as input, 4 a sign that ends the arguments, 5 a quoted text or word.
PART = re.compile(r"(\d|&)?>{1,2}\s*(&\d|'[^']*'|\"[^\"]*\"|[^\s;|&<>'\"()]+)|(<<?-?\s*(?:'[^']*'|\"[^\"]*\"|[^\s;|&<>'\"()]+))|([;|&<>()\n])|('[^']*'|\"[^\"]*\"|[^\s;|&<>'\"()]+|['\"])")
TO_BRAIN = re.compile(r"cd\s+['\"]?(?:\./)?brain(?![^\s/'\";&])")
NUMBERS = re.compile(r"[\d,-]+$")   # the value of an option, such as -n 50 or -p 80,443
LAST = ("sed", "head", "tail", "awk")   # their file comes last
TWO = ("git", "npm", "pnpm", "yarn", "bun", "cargo", "go", "swift", "pip", "pip3")   # their first argument says what to do
HOST = re.compile(r"https?://([^/\s'\"`?#:]+)", re.I)
BROWSER = re.compile(r"\bbrowser_[a-z_]+")
NOTE = re.compile(r"notes/[\w./-]+\.md")
LINE = 2000   # characters of a line in INDEX.md that are looked at
# The AI can make both as long as it likes. shortcut: a diary with MOST records gets no more, raise it when an honest project comes near.
MOST, OUTPUT = 100_000, 50_000_000   # rows of a chat list, finished tasks or records of a diary; bytes that git may print
STORES = tuple(f".sessions/{l}data/opencode/opencode.db" for l in ("", "tor/", "proxy/", "tor-proxy/"))   # the four chat lists (scripts/agent.sh)


class Refused(Exception):
    """The store or the brain is not what critter made. The text says why, without any path."""


def classify(name, input):
    """(habit, kind, target, test) of one tool call. Paths are those from the project's folder."""
    text = lambda key: input[key] if isinstance(input, dict) and isinstance(input.get(key), str) else ""
    if name == "shell": return _command(text("command"))
    page = text("url")
    call = BROWSER.search(text("code")) if name == "execute" else None   # critter's browser is reached through execute
    if call: name, page = call[0], text("code")
    host = HOST.search(page)
    target = host[1].lower() if host else page or text("pattern") or text("query") or text("path")
    habit = HABITS["tools"].get("browser_*" if name.startswith("browser_") else name)
    if habit == "Maker": habit = _written(text("path"))
    if habit == "Scout" and os.path.normpath(text("path")) == "brain/INDEX.md": habit = None   # every chat reads it
    return habit, name, _hash(target), False


def _in_brain(path): return (os.path.normpath(path) + "/").startswith("brain/")


def _written(path):
    if _in_brain(path): return None   # saving to the brain earns nothing
    path = os.path.normpath(path)
    return "Keeper" if path.startswith("output/") and path.lower().endswith(tuple(HABITS["documents"])) else "Maker"


def _command(command):
    rest = LEAD.sub("", command, count=1)
    words, into = [], None
    for part in PART.finditer(rest):
        stream, file, _, end, word = part.groups()
        if end or len(words) == 50: break
        if file:
            if stream in (None, "1", "&") and not file.startswith(("&", "/dev/")): into = file.strip("'\"")
        elif word: words.append(word.strip("'\"") if len(word) > 1 else word)
    program, args = (words[0], words[1:]) if words else ("", [])
    if into and program in ("cat", "echo", "printf"): return _written(into), "write", _hash(into), False
    brain = bool(TO_BRAIN.search(command[:len(command) - len(rest)])) or bool(into) and _in_brain(into)
    while program == "git" and args[:1] in (["-C"], ["-c"]):
        brain = brain or args[0] == "-C" and _in_brain("".join(args[1:2]))
        args = args[2:]
    plain = [a for a in args if a and not a.startswith("-") and not NUMBERS.match(a)]
    target = command if "<<" in rest.split("\n")[0] else ""
    if plain: target = plain[-1] if program in LAST else " ".join(plain[:2]) if program in TWO and plain[0] != "commit" else plain[0]
    host = HOST.search(rest) if program in ("curl", "wget") else None
    if host: target = host[1].lower()
    known = HABITS["programs"]
    habit = known.get(program) or known.get(re.sub(r"[\d.]+$", "", program)) or (known.get(f"{program} {plain[0]}") if plain else None)   # python3.11 is python
    if habit != "Scout" and any(_in_brain(a) for a in plain) or habit == "Scout" and target == "brain/INDEX.md": brain = True
    if brain: habit = None
    return habit, program, _hash(target), bool(habit and TEST.match(rest))


def _hash(s): return hashlib.sha256(s.encode("utf-8", "surrogatepass")).hexdigest()[:12]


def _path(project, inside, kind):
    """The full path, or None if it is not there. Refused if a part of it is a link, or its end is no plain file or folder."""
    path, parts = project, inside.split("/")
    for i, part in enumerate(parts):
        path += "/" + part
        try: mode = os.lstat(path).st_mode
        except FileNotFoundError: return None
        except OSError as e: raise Refused(f"cannot be read: {e.strerror}")
        if not (kind if i == len(parts) - 1 else stat.S_ISDIR)(mode): raise Refused("a link or something else stands where critter keeps its files")
    return path


@contextlib.contextmanager
def _opened(project, store, *tables):
    """A chat list, open for reading, or None if it is not there. Refused if one of these tables is not a plain one."""
    path = _path(project, store, stat.S_ISREG)
    if not path: yield None; return
    beside = [_path(project, store + end, stat.S_ISREG) for end in ("-wal", "-shm", "-journal")]
    how = "?mode=ro" if any(beside) else "?mode=ro&immutable=1"   # closed: read it without making those files
    try:
        db = sqlite3.connect("file:" + path.replace("%", "%25").replace("?", "%3f").replace("#", "%23") + how, uri=True, timeout=5)
        try:
            db.execute("PRAGMA trusted_schema = OFF")
            db.text_factory = bytes
            for table in tables:
                if db.execute("SELECT count(*) FROM sqlite_master WHERE name = ? AND type = 'table' AND rootpage > 0", (table,)).fetchone() != (1,): raise Refused("the chat list has another form")
                # A computed column would run what the AI wrote into it, for as long as it likes.
                if any(c[6] for c in db.execute(f"PRAGMA table_xinfo({table})")): raise Refused("the chat list has another form")
            yield db
        finally: db.close()
    except sqlite3.Error as e: raise Refused(f"the chat list cannot be read ({type(e).__name__})")


def actions(project, since=0):
    """The finished tool calls of all chats, oldest first; only rows changed at `since` (ms) or later."""
    project, found = os.path.realpath(project), {}
    for store in STORES:
        with _opened(project, store, "session_part") as db:
            for row in db.execute("SELECT message_id, ordinal, time_updated, data FROM session_part WHERE type = 'tool' AND time_updated >= ? LIMIT ?", (since, MOST)) if db else ():
                a = _action(project, *row)
                if a: found[a.id] = a
    return sorted(found.values(), key=lambda a: a.ts)


def chats(project, since, room):
    """How full the chats were: (ts, updated, id, percent) of each reply, oldest first, and 100 for each summary, under an id of its own.
    room: the tokens at which a chat is summarised. The AI's helpers have chats of their own, which are left out. No text leaves the store."""
    project, found = os.path.realpath(project), {}
    for store in STORES:
        with _opened(project, store, "session_message", "session_v2") as db:
            for id, chat, ts, updated, summary, data in db.execute("""SELECT id, session_id, time_created, time_updated, type = 'compaction',
                    CASE WHEN typeof(data) = 'text' AND json_valid(data) THEN json_extract(data, '$.status', '$.tokens.input', '$.tokens.output', '$.tokens.reasoning', '$.tokens.cache.read', '$.tokens.cache.write') END
                    FROM session_message WHERE type IN ('assistant', 'compaction') AND time_updated >= ? AND session_id IN (SELECT id FROM session_v2 WHERE parent_id IS NULL) LIMIT ?""", (since, MOST)) if db else ():
                try:
                    status, *tokens = json.loads(data)
                    if summary and status != "completed": continue
                    used, ts = 100 if summary else min(100, round(100 * sum(tokens) / room)), ts / 1000
                    if used > 0 and 0 < ts < 1e11 and isinstance(updated, int): found[id] = ts, updated, (id if summary else chat).decode(), used
                except (ValueError, TypeError, AttributeError, OverflowError, RecursionError): pass   # no reply yet, or damaged
    return sorted(found.values())


def prompted(project, since, until):
    """When the oldest prompt created from `since` to `until` (ms) was sent, in seconds, or None. Those of the AI's helpers are left out. No text leaves the store."""
    project, found = os.path.realpath(project), []
    for store in STORES:
        with _opened(project, store, "session_message", "session_v2") as db:
            if db: found += db.execute("""SELECT min(time_created) FROM session_message WHERE type = 'user' AND typeof(time_created) IN ('integer', 'real') AND time_created BETWEEN ? AND ?
                    AND session_id IN (SELECT id FROM session_v2 WHERE parent_id IS NULL)""", (since, until)).fetchone()
    return min((ms / 1000 for ms in found if ms is not None), default=None)


def about(project):
    """What the launcher shows of a project: its goal, the number of chats with a prompt in them, and when one was last used. "", 0 and None for what cannot be read.
    Chats through Tor or the proxy stay out of it."""
    project, goal, chats, opened = os.path.realpath(project), "", 0, None
    try: goal = _goal(project)
    except (Refused, OSError): pass
    try:
        with _opened(project, STORES[0], "session_v2", "session_message") as db:
            if db:
                end = time.monotonic() + .7   # the AI can make the list as long as it likes
                db.set_progress_handler(lambda: time.monotonic() > end, 100)   # often: one step over a huge row takes milliseconds
                n, last = db.execute("SELECT count(*), max(time_updated) FROM session_v2 WHERE parent_id IS NULL AND time_archived IS NULL"
                                     " AND EXISTS (SELECT 1 FROM session_message WHERE session_id = session_v2.id AND type = 'user')").fetchone()
                chats, opened = n, last / 1000 if isinstance(last, (int, float)) and 0 < last < 1e14 else None
    except (Refused, OSError): pass
    return {"goal": goal, "chats": chats, "opened": opened}


def _goal(project):
    """The text under "## Goal" in brain/INDEX.md, as goalOf in goal.ts reads it, without the invisible characters that move or turn text."""
    path = _path(project, "brain/INDEX.md", stat.S_ISREG)
    if not path: return ""
    with open(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK), "rb") as f: lines = f.read(100_000).decode("utf-8", "replace").split("\n")
    found = []
    for line in lines[next((i for i, l in enumerate(lines) if re.match(r"## Goal\s*$", l)), len(lines)) + 1:]:
        if line.startswith("## "): break
        line = re.sub(r"^\s*- ", "", line.replace("\t", " "))
        found.append("".join(c for c in line if unicodedata.category(c) not in ("Cc", "Cf")).strip())
    return "\n".join(filter(None, found))


def _action(project, message, ordinal, updated, data):
    """None for a call that is still running, was cut off, or makes no sense."""
    try:
        id = f"{message.decode()}:{ordinal}"
        if len(id) > 100 or not isinstance(updated, int): return None   # OpenCode's are short, and the diary keeps them
        d = json.loads(data); state = d["state"]
        if state["status"] not in ("completed", "error"): return None
        ts = d["time"]["created"] / 1000
        if not 0 < ts < 1e11: return None   # up to the year 5138: the date functions fail far beyond
        given, meta = state.get("input"), state.get("metadata")
        given = {k: v.replace(project + "/", "") if isinstance(v, str) else v for k, v in given.items()} if isinstance(given, dict) else {}
        habit, kind, target, test = classify(d["name"], given)
        failed = state["status"] == "error" or isinstance(meta, dict) and meta.get("exit") not in (None, 0)
        recall = habit == "Scout" and "brain/notes" in str(given.get("path") or given.get("command") or "")
        return Action(ts, updated, id, habit, kind, target, failed, test, recall)
    except (ValueError, TypeError, KeyError, AttributeError, OverflowError, RecursionError): return None


def brain_git(project):
    """Runs git in the project's brain, with none of the user's settings. None without a brain/.git: git would take a history from the folders above."""
    project = os.path.realpath(project)
    if not _path(project, "brain/.git", stat.S_ISDIR): return None
    settings = [x for s in ("core.fsmonitor=false", "log.showSignature=false", "core.bigFileThreshold=2m") for x in ("-c", s)]
    env = {**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_CONFIG_NOSYSTEM": "1", "GIT_NO_LAZY_FETCH": "1"}
    def git(*a):
        with subprocess.Popen(["git", *settings, "-C", project + "/brain", *a], stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, env=env, stdin=subprocess.DEVNULL) as p:
            late = threading.Timer(60, p.kill); late.start()
            try:
                out = p.stdout.read(OUTPUT + 1)
                if len(out) > OUTPUT or p.wait() < 0: raise Refused("the brain's history is too long to read")
            except BaseException: p.kill(); raise
            finally: late.cancel()
        return subprocess.CompletedProcess(a, p.returncode, out)
    return git


def dones(project):
    """Each line that ever appeared under Done in brain/INDEX.md, at the time of its commit, oldest first."""
    git = brain_git(project)
    if not git or git("rev-parse", "-q", "--verify", "HEAD").returncode: return []   # no commit yet
    # So much context shows the whole file at each commit. No --text: it would make git load a file above the threshold.
    r = git("log", "--reverse", "-p", "-U100000", "--no-color", "--no-ext-diff", "--no-textconv", "--format=@@@%ct", "--", "INDEX.md")
    if r.returncode: raise Refused("the brain's history cannot be read")
    found, seen, ts, text, under = [], set(), None, False, False
    for line in io.BytesIO(r.stdout):
        line = line.decode("utf-8", "replace").rstrip("\n")
        if line.startswith("@@@"): ts, text = int(line[3:]) if re.match(r"\d{1,11}$", line[3:]) else None, False   # None: a made-up date, passed over
        elif line.startswith("@@ "): text, under = ts is not None, False
        elif text and line[:1] in (" ", "+"):
            line = line[1:LINE]; job = line[2:].strip()
            if line.startswith("## "): under = line.strip() == "## Done"
            elif under and line.startswith("- ") and job not in seen:
                notes = NOTE.findall(job); seen.add(job); found.append(Done(ts, job, notes[0] if notes else ""))
                if len(found) == MOST: break
    return found
