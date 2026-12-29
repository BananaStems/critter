"""A critter's life: its diary (<key>.jsonl, only added to), how it grows, and what it leaves to the next egg.
Each record has k and ts, and by its k:
  hatch   line, drawn when the egg is laid, mark, heir: the retirement it inherits from ({key, ts, gift, name, mark}), or None
  act     the fields of Action, only with a habit
  done    job, note
  prompt  nothing more: when the user's first prompt to this egg was sent. It hatches it
  chat    id, used: how full this chat has been in percent, in steps of 10. A summary is a chat of its own, with 100
  evolve  n (1 is the Baby), from, to, pick (the family that luck drew, "" for the Baby), mix {hard, stamina: percent since the last change;
          before 27/12/2026 the percent of each habit}, job, trait
  seen    n: the user has watched this evolution, or it was over before that was recorded (then with the evolution's own ts)
  retire  gift: the trait it passes on, or ""
  return
Beside it lies <key>.live.json, with what the screens show. It is written in place: the chat holds it open."""
import fcntl, json, os, random, re, time
from collections import Counter
from contextlib import contextmanager

from cast import CAST, LINES, MARKS, SECRETS, form
from read import Refused, brain_git
from score import Action, Done, day, score

HOME = os.environ.get("CRITTER_CRITTERS") or os.path.expanduser("~/Library/Application Support/critter/critters")
AWAY, LATER = 90 * 86400, 30 * 86400   # how long a retirement and a grudge must last, for two of the secrets
NEED = {2: (300, 0), 3: (1000, 1), 4: (2500, 3), 5: (5000, 6)}   # XP and Ordeals for each stage. The Baby (1) needs a prompt or a finished task
GAP = 6, 24   # hours from watching one evolution until the next can come, by luck: never two in a row
MARKED, INHERITED = 1 / 50, 1 / 4
FAMILIES = "Scout", "Maker", "Keeper"   # light work, hard work and long chats help them. The names are from when the type of work decided
FIELDS = {"hatch": {"line": str, "mark": str, "heir": (dict, type(None))}, "done": {"job": str, "note": str}, "chat": {"id": str, "used": int}, "retire": {"gift": str}, "seen": {"n": int},
          "act": {"updated": int, "id": str, "habit": str, "kind": str, "target": str, "failed": bool, "test": bool, "recall": bool},
          "evolve": {"n": int, "from": str, "to": str, "pick": str, "mix": dict, "job": str, "trait": str}}


def key(project):
    """What a critter is known by: the first commit of its project's brain. "" without one: then there is no critter."""
    try:
        git = brain_git(project)
        first = git("rev-list", "--max-parents=0", "HEAD").stdout.decode("ascii", "replace").split() if git else []
    except (Refused, OSError): return ""
    return first[-1][:12] if first else ""


def load(key):
    """The records of a diary. What is damaged is left out, and the diary as it was kept beside it."""
    if not os.path.exists(f"{HOME}/{key}.jsonl"): return []
    with _locked(): return _load(key)


def add(key, record):
    with _locked(): _add(key, record)


def begin(key, project, now, rng):
    """On opening a project: gives it an egg if it has none, and brings a retired critter back."""
    if not key: return
    with _locked():
        records = _load(key)
        born = _last(records, "hatch")
        if born and born["ts"] > now: new = {**born, "ts": now}   # the clock was ahead: nothing would count until that day
        elif not born: new = hatch(min([now] + [r["ts"] for r in records]), _legacy(key), rng, _line(records))   # its hatching was damaged: the work it still has counts
        elif _retired(records): new = {"k": "return", "ts": now}
        else: new = None
        if new: _add(key, new); records.append(new)
        save(key, {**live(key), **view(records), "key": key, "project": os.path.basename(os.path.realpath(project))})


def retire(key, gift, now):
    if not key: return
    with _locked():
        records = _load(key)
        if not records: return
        if not _retired(records): records.append({"k": "retire", "ts": now, "gift": gift}); _add(key, records[-1])
        save(key, {**live(key), **view(records), "key": key})


def hatch(now, heir, rng, line=None):
    mark = heir["mark"] if heir and heir["mark"] and rng.random() < INHERITED else rng.choice(MARKS) if rng.random() < MARKED else ""
    return {"k": "hatch", "ts": now, "line": line or rng.choice(LINES), "mark": mark, "heir": heir}


def _myth(records, problems, picks, when):
    """The last form, from the whole life. Spoiler: reading on gives the secret ones away, the first that applies wins."""
    ordeals, egg = [p for p in problems if p.ordeal_at is not None], _last(records, "hatch") or {}
    left = [r for r in records if r["k"] in ("retire", "return") and r["ts"] <= when]
    back = [b["ts"] for a, b in zip(left, left[1:]) if (a["k"], b["k"]) == ("retire", "return") and b["ts"] - a["ts"] >= AWAY]
    broke, mended = {}, False
    for a, hard in sorted(((a, p.ordeal_at is not None) for p in problems for a in p.acts), key=lambda x: x[0].ts):
        if a.failed: hard and broke.setdefault((a.kind, a.target), a.ts)
        elif a.ts - broke.pop((a.kind, a.target), a.ts) >= LATER and hard: mended = True   # any success ends the grudge
    met = (any(p.solved and p.end >= ts for p in ordeals for ts in back), CAST.get((egg.get("heir") or {}).get("name"), {}).get("stage") == max(NEED) and random.Random(f"{egg.get('ts')}:heir").random() < INHERITED,
           len({p.trait for p in ordeals if p.end is not None}) == 5, bool(egg.get("mark")), mended, len(set(picks)) == 1)
    return next((name for name, so in zip(SECRETS, met) if so), None) or form(picks, _line(records), any(p.end is not None and not p.solved for p in ordeals))


def grow(records, now):
    """The evolutions that are due: one, as the next has to wait until it was watched, and then for its gap. Writes nothing."""
    events, past, due, born = _work(records, now), _forms(records), [], (_last(records, "hatch") or {"ts": 0})["ts"]
    chats = [r for r in records if r["k"] == "chat" and r["ts"] >= born]
    while True:
        n = past[-1]["n"] + 1 if past else 1
        if n > max(NEED): return due
        if n == 1:   # the first prompt, or a finished task from before it
            when = min([r["ts"] for r in records if r["k"] == "prompt" and born <= r["ts"] <= now] + [e.ts for e in events if isinstance(e, Done)], default=None)
            if when is None: return due
        else:
            if not _reached(n, events): return due
            few, enough = 0, len(events)
            while enough - few > 1:
                half = (few + enough) // 2
                if _reached(n, events[:half]): enough = half
                else: few = half
            when = events[enough - 1].ts
            seen = next((r["ts"] for r in records if r["k"] == "seen" and r["n"] == n - 1), None)
            if seen is None: return due
            when = max(when, past[-1]["ts"], free(born, n, seen if seen <= now else 0))   # the clock was ahead: no wait until that day
            if when > now: return due
        if any(r["k"] == "evolve" and r["n"] >= n for r in records): return due   # one that cannot be shown: a second would be written every round, a lower one out of order
        new = _evolve(n, [e for e in events if e.ts <= when], past, chats, born, when, _line(records))
        if n == max(NEED): new["to"] = _myth(records, _problems([e for e in events if e.ts <= when], when), _picks([*past, new]), when)
        if not new["to"]: return due   # not drawn yet: it waits for a version that has it
        due.append(new); past.append(new)


def free(born, n, seen):
    """From when the nth form can come, if the one before was watched at `seen`. The same egg always waits as long."""
    return seen + 3600 * random.Random(f"{born}:{n}:gap").uniform(*GAP)


def view(records):
    """What the screens show. traits: all it has, with the inherited one first. gift: the inherited one. retired: its retire record, or None. laid: when the egg was laid, 0 without one."""
    now, born, events = time.time(), _last(records, "hatch") or {}, _forms(records)
    work, heir, retired = _work(records, now), born.get("heir") or {}, _retired(records)
    ordeals = [p for p in _problems(work, now) if p.ordeal_at is not None]
    traits = [heir.get("gift")] + [e["trait"] for e in events] + [p.trait for p in ordeals if p.end is not None]   # an open one can still earn another
    return {"name": _name(records), "stage": events[-1]["n"] if events else 0, "mark": born.get("mark", ""),
            "age_days": max(0, (day(retired["ts"] if retired else now) - day(born.get("ts", now))).days),
            "traits": list(dict.fromkeys(t for t in traits if t)),
            "ancestor": heir.get("name", ""), "gift": heir.get("gift", ""), "ordeals": len(ordeals), "done": sum(isinstance(e, Done) for e in work), "retired": retired, "events": events, "laid": born.get("ts", 0)}


def live(key):
    try:
        with open(f"{HOME}/{key}.live.json", "rb") as f: found = json.loads(f.read().decode())
    except (OSError, ValueError, RecursionError): return {}
    return found if isinstance(found, dict) else {}


def save(key, seen):
    """Writes the live file, in place."""
    with open(os.open(f"{HOME}/{key}.live.json", os.O_RDWR | os.O_CREAT, 0o600), "r+b") as f: f.write(json.dumps(seen).encode()); f.truncate()


def everyone():
    return [c for c in map(live, _keys(".live.json")) if c]


def _keys(end):
    try: return sorted(n[:-len(end)] for n in os.listdir(HOME) if n.endswith(end))
    except OSError: return []


@contextmanager
def _locked():
    """One writer at a time, in all windows."""
    os.makedirs(HOME, 0o700, exist_ok=True)
    with open(HOME + "/.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX); yield


def _load(key):
    path = f"{HOME}/{key}.jsonl"
    try:
        with open(path, "rb") as f: data = f.read()
    except FileNotFoundError: return []
    good = [(line + b"\n", r) for line in data.split(b"\n") for r in [_record(line)] if r]
    whole = b"".join(line for line, _ in good)
    if whole != data:
        with open(path + ".new", "wb") as f: f.write(whole); f.flush(); os.fsync(f.fileno())
        os.link(path, f"{HOME}/{key}.damaged-{time.time_ns()}"); os.replace(path + ".new", path)
    return [r for _, r in good]


def _record(line):
    try: r = json.loads(line.decode())
    except (ValueError, RecursionError): return None
    fine = isinstance(r, dict) and isinstance(r.get("k"), str) and isinstance(r.get("ts"), (int, float)) and 0 < r["ts"] < 1e11
    return r if fine and all(f in r and isinstance(r[f], t) for f, t in FIELDS.get(r["k"], {}).items()) else None


def _add(key, record):
    line = json.dumps(record).encode() + b"\n"
    with open(f"{HOME}/{key}.jsonl", "ab", buffering=0) as f:
        size = f.tell()
        try:
            if f.write(line) != len(line): raise OSError("the diary could not be written")
            os.fsync(f.fileno())
        except OSError: f.truncate(size); raise   # a full disk: half a record would spoil the next one too


def _legacy(own):
    """The oldest retirement with a gift that no egg has had yet, or None."""
    given, taken = [], []
    for k in _keys(".jsonl"):   # shortcut: reads every diary for a new egg, keep a list of the gifts when that takes seconds
        records = _load(k)
        for i, r in enumerate(records):
            if r["k"] == "retire" and r["gift"] and k != own: given.append({"key": k, "ts": r["ts"], "gift": r["gift"], "name": _name(records[:i]), "mark": (_last(records[:i], "hatch") or {}).get("mark", "")})
            elif r["k"] == "hatch" and r["heir"]: taken.append((r["heir"].get("key"), r["heir"].get("ts")))
    return min((g for g in given if (g["key"], g["ts"]) not in taken), key=lambda g: g["ts"], default=None)


def _last(records, *kinds): return next((r for r in reversed(records) if r["k"] in kinds), None)


def _retired(records):
    last = _last(records, "retire", "return")
    return last if last and last["k"] == "retire" else None


def _name(records): return (_forms(records) or [{"to": "Egg"}])[-1]["to"]


def _line(records):
    """Its line, from the forms it had when the record of its egg is damaged. None without either."""
    born = _last(records, "hatch")
    return born["line"] if born else next((CAST[r["to"]]["line"] for r in records if r["k"] == "evolve" and CAST.get(r["to"], {}).get("line")), None)


def _forms(records):
    """Its evolutions, as its own line has them: version 1.3 knows only Loam. They end before the first form that is not drawn yet."""
    line, past = _line(records), []
    own = lambda name, picks: name if CAST.get(name, {}).get("line") in (line, "") else form(picks, line)
    for e in records:
        if e["k"] != "evolve": continue
        if e["n"] > max(NEED): break   # a damaged number: _picks would fill the memory
        picks = _picks([*past, e]); to = own(e["to"], picks)
        if not to: break
        past.append({**e, "from": "Egg" if e["n"] == 1 else own(e["from"], picks[:-1]) or "Egg", "to": to})
    return past


def _picks(past):
    n, picks = past[-1]["n"], {e["n"]: e["pick"] for e in past}
    for i in range(n - 1, 1, -1): picks.setdefault(i, picks[i + 1])   # one that was damaged: the stage still counts
    return [picks[i] for i in range(2, n + 1)]


def _work(records, now):
    """The actions and finished tasks that count, oldest first: since the hatching, each once, and none with a date still to come."""
    born, acts, jobs = (_last(records, "hatch") or {"ts": 0})["ts"], {}, {}
    for r in records:
        if not born <= r["ts"] <= now: continue
        if r["k"] == "act": acts.setdefault(r["id"], Action(**{f: r[f] for f in Action._fields}))
        elif r["k"] == "done": jobs.setdefault(r["job"], Done(r["ts"], r["job"], r["note"]))
    return sorted([*acts.values(), *jobs.values()], key=lambda e: e.ts)


def _problems(events, now=0): return score([e for e in events if isinstance(e, Action)], [e for e in events if isinstance(e, Done)], now)


def _reached(n, events):
    problems, (xp, ordeals) = _problems(events), NEED[n]
    return sum(p.xp for p in problems) >= xp and sum(p.ordeal_at is not None for p in problems) >= ordeals


def draw(born, n, hard, long):
    """The family of the nth form: 2 tickets each, and up to 2 more for hard work, for stamina used, and for neither (both 0 to 1).
    The same egg always draws the same, so opening a project again cannot change it."""
    return random.Random(f"{born}:{n}").choices(FAMILIES, [2 + 2 * (1 - max(hard, long)), 2 + 2 * hard, 2 + 2 * long])[0]


def _evolve(n, events, past, chats, born, when, line):
    """The nth evolution, at this time, from all the work until then."""
    since, all_, job, trait, pick = past[-1]["ts"] if past else 0, _problems(events), "", "", ""
    def angles(problems, after):   # all when there are none after it
        found = [(*a, i) for i, p in enumerate(problems) for a in p.angles]
        return [a for a in found if a[0] > after] or found
    if n == 1: job = next((e.job for e in events if isinstance(e, Done)), "")
    else:
        problems = all_ if n == 2 else [p for p in all_ if p.ordeal_at is not None]; counted = angles(problems, 0 if n == 2 else since)
        share = Counter()
        for _, _, points, i in counted: share[i] += points
        biggest = problems[max(share, key=share.get)]
        job, trait = biggest.job, biggest.end is not None and biggest.trait or ""   # an open one can still earn another
    work, full, chats = angles(all_, since), {}, [c for c in chats if c["ts"] <= when]
    hard = sum(points for _, _, points, i in work if all_[i].ordeal_at is not None) / max(1, sum(points for _, _, points, _ in work))
    for c in [c for c in chats if c["ts"] > since] or chats: full[c["id"]] = max(full.get(c["id"], 0), min(100, max(0, c["used"])))
    long = sum(full.values()) / max(1, len(full)) / 100
    if n > 1: pick = draw(born, n, hard, long)
    mix = {"hard": round(100 * hard), "stamina": round(100 * long)}
    return {"k": "evolve", "ts": when, "n": n, "from": past[-1]["to"] if past else "Egg", "to": form(_picks([*past, {"n": n, "pick": pick}]), line), "pick": pick, "mix": mix, "job": job, "trait": trait}
