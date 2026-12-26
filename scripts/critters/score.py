"""How hard was the work? Actions and finished tasks in, problems with their effort out. Reads and writes nothing.
A problem is all the work between two finished tasks. Only new angles count (a kind of action or a target that the problem did not have yet),
so repeating a command earns nothing, also when the hour's limit kept its first run from counting."""
from collections import namedtuple
from datetime import datetime
from types import SimpleNamespace

ORDEAL = 200           # points that make a problem an Ordeal: 16 angles
PER_HOUR = 3           # new angles that count in one clock hour
IDLE = 30 * 86400      # a problem without an action for so long is closed, unsolved. A holiday must cost nothing
SAME_NOTE = 2 * 86400  # finished tasks with the same note are one problem this long after its first action; at 3 days easy daily work became an Ordeal

# ts: seconds, when it began. updated: the store's time_updated in ms. habit: "Scout", "Maker", "Keeper" or None.
# test: a test command. recall: reading an old note.
Action = namedtuple("Action", "ts updated id habit kind target failed test recall")
# note: "notes/x.md" or "".
Done = namedtuple("Done", "ts job note")


def points(n):
    """The total for n angles: 5, then 6, 7, up to 20 each."""
    return sum(min(5 + i, 20) for i in range(n))


def day(ts):
    return datetime.fromtimestamp(ts).date()


def score(actions, dones, now):
    """The problems, oldest first: job, note, start (its first action), end (None while it is open), angles [(ts, habit, points)],
    effort, xp, solved, ordeal_at and trait (both None below an Ordeal)."""
    problems, open_, hours, last = [], None, {}, 0
    for e in sorted([a for a in actions if a.habit] + list(dones), key=lambda e: (e.ts, isinstance(e, Done))):
        if open_ and e.ts - last > IDLE:
            open_.end, open_ = last, None
        if isinstance(e, Action):
            last = e.ts
            if not open_:
                open_ = SimpleNamespace(job="", note="", start=e.ts, end=None, solved=False, acts=[], new=[], kinds=set(), targets=set())
                problems.append(open_)
            open_.acts.append(e)
            hour = int(e.ts // 3600)
            if _is_new(open_, e) and hours.get(hour, 0) < PER_HOUR:
                hours[hour] = hours.get(hour, 0) + 1
                open_.new.append(e)
        elif open_:
            old = next((p for p in reversed(problems[:-1]) if e.note and p.note == e.note and e.ts - p.start <= SAME_NOTE), None)
            if old:
                old.new += [a for a in open_.new if _is_new(old, a)]
                old.acts += open_.acts; old.kinds |= open_.kinds; old.targets |= open_.targets
                problems.pop()
            else:
                old = open_; old.job, old.note = e.job, e.note
            old.end, old.solved, open_ = e.ts, True, None
    if open_ and now - last > IDLE: open_.end = last
    for p in problems: _finish(p)
    return problems


def _is_new(p, a):
    """True for the first action of its kind or on its target. Remembers both."""
    new = a.kind not in p.kinds or a.target not in p.targets
    p.kinds.add(a.kind); p.targets.add(a.target)
    return new


def _finish(p):
    p.angles = [(a.ts, a.habit, points(i + 1) - points(i)) for i, a in enumerate(p.new)]
    p.effort = points(len(p.new))
    p.xp = p.effort * 1.5 if p.solved else p.effort
    p.ordeal_at = next((a.ts for i, a in enumerate(p.new) if points(i + 1) >= ORDEAL), None)
    p.trait = _trait(p) if p.ordeal_at is not None else None


def _trait(p):
    if p.solved and any(a.recall for a in p.acts): return "Recalling"
    if len({day(a.ts) for a in p.acts}) >= 3: return "Enduring"
    rounds, broken = 0, False   # a round: a failed test, then work on it
    for a in p.acts:
        if a.test and a.failed: broken = True
        elif a.test and rounds >= 5: return "Exacting"
        elif a.habit == "Maker" and not a.test and broken: rounds, broken = rounds + 1, False
    if sum(a.failed for a in p.new) >= 5: return "Stubborn"
    return "Roaming"
