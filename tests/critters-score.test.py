"""Effort scoring of the critters. Usage: python3 tests/critters-score.test.py"""
import datetime, os, sys, time

os.environ["TZ"] = "Pacific/Auckland"; time.tzset()
sys.dont_write_bytecode = True   # no cache files in the kit
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "scripts", "critters"))
from score import Action, Done, day, points, score

fails = 0
DAY0 = datetime.datetime(2026, 12, 1).timestamp()
NOW = DAY0 + 60 * 86400


def check(name, got, want):
    global fails
    if got == want: print("ok   " + name)
    else: fails += 1; print(f"FAIL {name}: {got!r}, wanted {want!r}")


def at(hour): return DAY0 + hour * 3600


def act(hour, kind, target, **k):
    a = dict(ts=at(hour), updated=0, id=f"{hour}:{kind}:{target}", habit="Scout", kind=kind, target=target, failed=False, test=False, recall=False)
    a.update(k); return Action(**a)


def fresh(hour, n, tag="", **k):
    """n new angles from that hour on, 3 an hour."""
    return [act(hour + i // 3 + i % 3 / 10, "grep", f"{tag}{hour}-{i}", **k) for i in range(n)]


def ordeals(ps): return sum(p.ordeal_at is not None for p in ps)


check("points_table", [points(n) for n in (0, 1, 2, 15, 16, 17)], [0, 5, 11, 180, 200, 220])

p, = score([act(9 + i * 8 / 300, "grep", "a") for i in range(300)], [Done(at(18), "t", "")], NOW)
check("repeats_earn_nothing", (p.effort, p.xp, p.ordeal_at), (5, 7.5, None))

p, = score([act(9 + h + i / 20, "read", i) for h in range(6) for i in range(16)], [], NOW)
check("repeats_after_the_cap", (len(p.angles), p.effort), (3, 18))
ps = score(fresh(9, 2) + fresh(9.5, 3), [Done(at(9.4), "t", "")], NOW)
check("cap_across_problems", [len(p.angles) for p in ps], [2, 1])

p, = score([act(9 + i / 41, "grep", i) for i in range(40)], [Done(at(18), "t", "")], NOW)
check("burst_is_capped", (len(p.angles), p.effort, p.xp), (3, 18, 27))

day16 = fresh(9, 16)
p, = score(day16, [], NOW)
check("hard_day_unsolved", (p.effort, p.xp, p.ordeal_at, p.solved), (200, 200, day16[15].ts, False))
p, = score(day16, [Done(at(20), "t", "")], NOW)
check("hard_day_solved", (p.xp, p.solved, p.job, p.start, p.end), (300, True, "t", at(9), at(20)))
check("angles", (p.angles[0], p.angles[15]), ((at(9), "Scout", 5), (day16[15].ts, "Scout", 20)))

ps = score([a for i in range(8) for a in fresh(9 + i, 2)], [Done(at(9.9 + i), "t", "") for i in range(8)], NOW)
check("small_tasks", (len(ps), sum(p.xp for p in ps), ordeals(ps)), (8, 132, 0))

p, = score([act(9, "grep", "a"), act(10, "read", "a"), act(11, "grep", "b"), act(12, "read", "b")], [], NOW)
check("new_kind_or_new_target", len(p.angles), 3)

p, = score([act(9, "grep", "a"), act(10, "question", "b", habit=None)], [], NOW)
check("no_habit_no_angle", len(p.angles), 1)
check("no_habit_no_problem", score([act(9, "question", "b", habit=None)], [Done(at(10), "t", "")], NOW), [])

two = lambda later: score(fresh(9, 8) + fresh(14 + later, 8), [Done(at(13), "first", "notes/x.md"), Done(at(20 + later), "second", "notes/x.md")], NOW)
ps = two(0)
check("same_note_is_one_problem", (len(ps), len(ps[0].angles), ordeals(ps), ps[0].end), (1, 16, 1, at(20)))
ps = two(96)
check("old_note_is_a_new_problem", (len(ps), ordeals(ps)), (2, 0))
ps = score(fresh(9, 3) + [act(15, "grep", "9-0"), act(16, "grep", "new")], [Done(at(13), "a", "notes/x.md"), Done(at(20), "b", "notes/x.md")], NOW)
check("joined_repeat_earns_nothing", (len(ps), len(ps[0].angles)), (1, 4))
ps = score([act(9 + i / 20, "grep", i) for i in range(16)] + [act(14, "grep", 9), act(14.1, "grep", "new")], [Done(at(13), "a", "notes/x.md"), Done(at(20), "b", "notes/x.md")], NOW)
check("joined_repeat_after_the_cap", len(ps[0].angles), 4)
ps = score([a for i in range(20) for a in fresh(9 + i * 168, 2)], [Done(at(12 + i * 168), "t", "notes/x.md") for i in range(20)], DAY0 + 200 * 86400)
check("weekly_easy_work", (len(ps), ordeals(ps)), (20, 0))
hours = [15] + [7 + 24 * i for i in range(1, 20)]
check("daily_easy_work", ordeals(score([a for h in hours for a in fresh(h, 5)], [Done(at(h + 3), "t", "notes/x.md") for h in hours], NOW)), 0)

ps = score(fresh(9, 2), [Done(at(12), "first", ""), Done(at(12), "second", "")], NOW)
check("two_dones_at_once", [p.job for p in ps], ["first"])

ps = score([act(9, "grep", "a"), act(9 + 744, "grep", "b")], [], at(754))
check("idle_month_closes", [(p.solved, p.end) for p in ps], [(False, at(9)), (False, None)])
p, = score(fresh(9, 12) + fresh(9 + 21 * 24, 4), [Done(at(20 + 21 * 24), "t", "")], NOW)
check("a_holiday_costs_nothing", (p.xp, p.solved, p.ordeal_at is not None), (300, True, True))
ps = score([act(9, "grep", "a")], [Done(at(9 + 744), "t", "")], NOW)
check("late_done_closes_nothing", [p.solved for p in ps], [False])

RECALL = [act(8, "brain_search", "q", recall=True)]
LONG = fresh(9 + 24, 1, "x") + fresh(9 + 48, 1, "x")
ROUNDS = [act(16 + i / 100, "pytest" if i % 2 == 0 else "edit", "t", habit="Maker", test=i % 2 == 0, failed=i % 2 == 0) for i in range(10)] + [act(17, "pytest", "t", habit="Maker", test=True)]
BAD = fresh(9, 5, "bad", failed=True)
END = [Done(at(80), "t", "")]
trait = lambda acts, dones=END: score(acts, dones, NOW)[0].trait
check("trait_recalling", trait(RECALL + day16), "Recalling")
check("trait_recalling_needs_solved", trait(RECALL + day16, []), "Roaming")
check("trait_enduring", trait(day16 + LONG), "Enduring")
check("trait_exacting", trait(day16 + ROUNDS), "Exacting")
check("trait_exacting_needs_a_pass", trait(day16 + ROUNDS[:-1]), "Roaming")
check("trait_stubborn", trait(BAD + fresh(12, 11)), "Stubborn")
check("trait_roaming", trait(day16), "Roaming")
check("trait_priority", trait(RECALL + BAD + fresh(12, 11) + ROUNDS + LONG), "Recalling")
check("trait_needs_an_ordeal", trait(RECALL + fresh(9, 5)), None)

check("late_night", str(day(at(23 + 59 / 60))), "2026-12-01")
check("late_night_is_one_day", trait(day16 + fresh(23.99, 1) + fresh(24.5, 1)), "Roaming")
check("nothing", score([], [], NOW), [])

print("all passed" if not fails else f"{fails} failed"); sys.exit(bool(fails))
