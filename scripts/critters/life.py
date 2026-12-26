"""A critter's life: its diary (<key>.jsonl, only added to), how it grows, and what it leaves to the next egg.
Each record has k and ts, and by its k:
  hatch   line, mark, heir: the retirement it inherits from ({key, ts, gift, name, mark}), or None
  act     the fields of Action, only with a habit
  done    job, note
  evolve  n (1 is the Baby), from, to, pick (a habit, "" for the Baby), mix {habit: percent of the work since the last change}, job, trait
  retire  gift: the trait it passes on, or ""
  return
Beside it lies <key>.live.json, with what the screens show. It is written in place: the chat holds it open."""
import fcntl, json, os, re, time
from collections import Counter
from contextlib import contextmanager

from cast import MARKS, form
from read import Refused, brain_git
from score import Action, Done, day, score

HOME = os.environ.get("CRITTER_CRITTERS") or os.path.expanduser("~/Library/Application Support/critter/critters")
NEED = {2: (300, 0), 3: (1000, 1), 4: (2500, 3), 5: (5000, 6)}   # XP and Ordeals for each stage. The Baby (1) needs a finished task
MARKED, INHERITED = 1 / 50, 1 / 4
FIELDS = {"hatch": {"line": str, "mark": str, "heir": (dict, type(None))}, "done": {"job": str, "note": str}, "retire": {"gift": str},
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
        elif not born: new = hatch(min([now] + [r["ts"] for r in records]), _legacy(key), rng)   # its hatching was damaged: the work it still has counts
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


def hatch(now, heir, rng):
    mark = heir["mark"] if heir and heir["mark"] and rng.random() < INHERITED else rng.choice(MARKS) if rng.random() < MARKED else ""
    return {"k": "hatch", "ts": now, "line": "Loam", "mark": mark, "heir": heir}


def grow(records, now):
    """The evolutions that are due, oldest first, each at the time it was reached. Writes nothing."""
    events, past, due = _work(records, now), [r for r in records if r["k"] == "evolve"], []
    while True:
        n = past[-1]["n"] + 1 if past else 1
        if n > max(NEED) or not _reached(n, events): return due
        few, enough = 0, len(events)
        while enough - few > 1:
            half = (few + enough) // 2
            if _reached(n, events[:half]): enough = half
            else: few = half
        due.append(_evolve(n, events[:enough], past)); past.append(due[-1])


def view(records):
    """What the screens show. traits: all it has, with the inherited one first. gift: the inherited one. retired: its retire record, or None."""
    now, born, events = time.time(), _last(records, "hatch") or {}, [r for r in records if r["k"] == "evolve"]
    work, heir, retired = _work(records, now), born.get("heir") or {}, _retired(records)
    ordeals = [p for p in _problems(work, now) if p.ordeal_at is not None]
    picks = [e["pick"] for e in events if e["pick"]]
    traits = [heir.get("gift")] + [e["trait"] for e in events] + [p.trait for p in ordeals if p.end is not None]   # an open one can still earn another
    return {"name": _name(records), "stage": events[-1]["n"] if events else 0, "mark": born.get("mark", ""),
            "age_days": max(0, (day(retired["ts"] if retired else now) - day(born.get("ts", now))).days),
            "shaped": ", then ".join(sorted(set(picks), key=lambda h: (-picks.count(h), picks[::-1].index(h)))), "traits": list(dict.fromkeys(t for t in traits if t)),
            "ancestor": heir.get("name", ""), "gift": heir.get("gift", ""), "ordeals": len(ordeals), "done": sum(isinstance(e, Done) for e in work), "retired": retired, "events": events}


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


def _name(records): return (_last(records, "evolve") or {"to": "Egg"})["to"]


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
    if n == 1: return any(isinstance(e, Done) for e in events)
    problems, (xp, ordeals) = _problems(events), NEED[n]
    return sum(p.xp for p in problems) >= xp and sum(p.ordeal_at is not None for p in problems) >= ordeals


def _evolve(n, events, past):
    """The nth evolution, reached with the last of these events."""
    since, all_, job, trait, pick = past[-1]["ts"] if past else 0, _problems(events), "", "", ""
    def angles(problems, after):   # all when there are none after it
        found = [(*a, i) for i, p in enumerate(problems) for a in p.angles]
        return [a for a in found if a[0] > after] or found
    if n == 1: job = next(e.job for e in events if isinstance(e, Done))
    else:
        problems = all_ if n == 2 else [p for p in all_ if p.ordeal_at is not None]; counted = angles(problems, 0 if n == 2 else since)
        effort, share, latest = Counter(), Counter(), {}
        for ts, habit, points, i in counted: effort[habit] += points; share[i] += points; latest[habit] = max(ts, latest.get(habit, 0))
        pick = max(effort, key=lambda h: (effort[h], latest[h])); biggest = problems[max(share, key=share.get)]
        job, trait = biggest.job, biggest.end is not None and biggest.trait or ""   # an open one can still earn another
    work, mix, sofar = Counter(), {}, 0
    for _, habit, points, _ in angles(all_, since): work[habit] += points
    for h in ("Scout", "Maker", "Keeper"):   # whole percents that make 100 together
        mix[h] = round(100 * (sofar + work[h]) / max(1, sum(work.values()))) - round(100 * sofar / max(1, sum(work.values()))); sofar += work[h]
    picks = {e["n"]: e["pick"] for e in past}; picks[n] = pick
    for i in range(n - 1, 1, -1): picks.setdefault(i, picks[i + 1])   # one that was damaged: the stage still counts
    return {"k": "evolve", "ts": max(events[-1].ts, since), "n": n, "from": _name(past), "to": form([picks[i] for i in range(2, n + 1)]), "pick": pick, "mix": mix, "job": job, "trait": trait}
