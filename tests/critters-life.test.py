"""The critters' diary, growth and legacy. Usage: python3 tests/critters-life.test.py [test names]
Works in a temporary folder, never in the real one."""
import fcntl, glob, json, os, random, shutil, subprocess, sys, tempfile, time

os.environ["TZ"] = "Pacific/Auckland"; time.tzset()
sys.dont_write_bytecode = True   # no cache files in the kit
T = os.path.realpath(tempfile.mkdtemp(prefix="critter-life-")); os.environ["CRITTER_CRITTERS"] = T + "/critters"
ROOT = os.path.join(os.path.dirname(os.path.realpath(__file__)), ".."); sys.path.insert(0, ROOT + "/scripts/critters")
import life, score
from cast import CAST, MARKS
from collections import Counter
from score import Action

results = []
DAY0 = int(time.mktime((2025, 6, 2, 0, 0, 0, 0, 0, -1)))
RNG = random.Random(1)
DRAW = life.draw; life.draw = lambda *_: "Scout"   # most tests are about when a critter changes: no luck there, and no wait
GAP, life.GAP = life.GAP, (0, 0)
NOW = DAY0 + 100 * 86400
git = lambda folder, *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "core.hooksPath=/dev/null", "-C", folder, *a], check=True, capture_output=True, env={**os.environ, "GIT_CONFIG_GLOBAL": "/dev/null"})


def check(ok, what): results.append(bool(ok)); print(("ok   " if ok else "FAIL ") + what, flush=True)


def same(got, want, what): check(got == want, what + ("" if got == want else f": {got!r}, wanted {want!r}"))


def home(name): life.HOME = f"{T}/{name}"; return life.HOME


def project(name, commit=True):
    folder = f"{T}/projects/{name}"; os.makedirs(folder + "/brain")
    if commit: git(folder + "/brain", "init", "-q"); git(folder + "/brain", "commit", "-q", "--allow-empty", "-m", name)
    return folder


def watched(*evolutions): return [{"k": "seen", "ts": e["ts"], "n": e["n"]} for e in evolutions]


def all_(records, now):
    """Every evolution that is due when the user watches each at once."""
    due = []
    while new := life.grow(records + due + watched(*due), now): due += new
    return due


class Work:
    """Records with exact numbers: each task has a day of its own, 3 angles an hour."""
    def __init__(self, heir=None): self.day = 0; self.records = [{"k": "hatch", "ts": DAY0, "line": "Loam", "mark": "", "heir": heir}]

    def act(self, hour, target, habit="Scout", **more):
        a = Action(DAY0 + (self.day * 24 + hour) * 3600, 1, f"{self.day}:{hour}:{target}", habit, "grep", target, False, False, False)._replace(**more)
        self.records.append({"k": "act", **a._asdict()}); return self

    def done(self, hour, job): self.records.append({"k": "done", "ts": DAY0 + (self.day * 24 + hour) * 3600, "job": job, "note": ""}); return self

    def task(self, angles, habit="Scout", solved=True):
        self.day += 1
        for i in range(angles): self.act(1 + i // 3 + i % 3 / 10, f"{self.day}-{i}", habit)
        return self.done(20, f"job {self.day}") if solved else self

    def grow(self, now=NOW): due = all_(self.records, now); self.records += due + watched(*due); return due

    def name(self): return life.view(self.records)["name"]


def egg_first():
    home("egg_first"); p = project("egg"); k = life.key(p); life.begin(k, p, DAY0, RNG)
    v = life.view(life.load(k)); same((v["name"], v["stage"], v["events"], v["retired"]), ("Egg", 0, [], None), "egg_first: an Egg after begin")
    same({x: life.live(k)[x] for x in ("key", "project", "name")}, {"key": k, "project": "egg", "name": "Egg"}, "egg_first: the live file")
    life.add(k, {"k": "done", "ts": DAY0 + 60, "job": "first", "note": ""}); records = life.load(k); due = life.grow(records, NOW)
    same([(e["k"], e["ts"], e["n"], e["from"], e["to"], e["pick"], e["job"], e["trait"]) for e in due], [("evolve", DAY0 + 60, 1, "Egg", "Nib", "", "first", "")], "egg_first: Nib after a first Done")
    same(life.load(k), records, "egg_first: grow writes nothing"); life.add(k, due[0]); records = life.load(k)
    same((life.view(records)["name"], life.view(records)["done"], life.grow(records, NOW)), ("Nib", 1, []), "egg_first: recorded, and due only once")


def easy_stays_teen():
    w = Work()
    for _ in range(70): w.task(2)
    same([e["to"] for e in w.grow()], ["Nib", "Periscrawl"], "easy_stays_teen"); v = life.view(w.records); same((v["stage"], v["ordeals"], v["done"], v["traits"]), (2, 0, 70, []), "easy_stays_teen: what the screens show")


def adult_needs_both():
    w = Work().task(16).task(13).task(13).task(15); w.grow(); same((w.name(), life.view(w.records)["ordeals"]), ("Periscrawl", 1), "adult_needs_both: 999 XP and 1 Ordeal")
    w = Work().task(3).task(14).task(14).task(15).task(17, solved=False); due = w.grow(); same(w.name(), "Farseer", "adult_needs_both: 1,000 XP and 1 Ordeal")
    same((due[-1]["job"], due[-1]["trait"], due[-1]["ts"]), ("", "", DAY0 + 5 * 86400 + int(6.1 * 3600)), "adult_needs_both: reached in the middle of an Ordeal that has no name and no trait yet")
    w.day += 1; w.act(1, "x"); w.day += 1; w.act(1, "y").done(5, "the hard one"); same((life.view(w.records)["ordeals"], life.view(w.records)["traits"]), (1, ["Enduring"]), "adult_needs_both: one Ordeal, one trait")
    w = Work()
    for _ in range(9): w.task(15)
    w.grow(); same(w.name(), "Periscrawl", "adult_needs_both: 2,430 XP without an Ordeal")


def one_step_at_a_time():
    w = Work().task(3)
    w.grow(DAY0 + 2 * 86400); same(w.name(), "Nib", "one_step_at_a_time: a Baby first")
    for h in ("Scout", "Maker", "Maker", "Keeper"): w.task(17, h)
    for _ in range(5): w.task(14, "Maker")
    life.draw, was = lambda born, n, hard, long: {2: "Scout", 3: "Maker", 4: "Keeper"}[n], life.draw
    due = w.grow(); same([(e["n"], e["from"], e["to"], e["pick"]) for e in due], [(2, "Nib", "Periscrawl", "Scout"), (3, "Periscrawl", "Pathwright", "Maker"), (4, "Pathwright", "Tricrown", "Keeper")], "one_step_at_a_time")
    check(due[0]["ts"] < due[1]["ts"] < due[2]["ts"], "one_step_at_a_time: each at the time it was reached")
    one, steps = Work().records + w.records[1:4 + 1], []   # the same work, read piece by piece
    for r in [r for r in w.records if r["k"] in ("act", "done")]:
        if r not in one: one.append(r)
        one += (new := all_(one, r["ts"])) + watched(*new); steps += new
    same([e for e in steps if e["n"] > 1], due, "one_step_at_a_time: the same life, however often it is read"); life.draw = was


def left_alone():
    w = Work(); w.records[0]["ts"] = DAY0; w.task(17, solved=False); same((life.view(w.records)["ordeals"], life.view(w.records)["traits"]), (1, ["Roaming"]), "left_alone: an Ordeal given up long ago has earned its trait")
    late = time.time() - DAY0 - 2 * 86400; [r.update(ts=r["ts"] + late) for r in w.records]; same((life.view(w.records)["ordeals"], life.view(w.records)["traits"]), (1, []), "left_alone: one still going on has none yet")


def hard_is_ordeal_effort():
    w = Work().task(14).task(10).task(16, "Maker")
    for _ in range(6): w.task(6)
    due = w.grow(); same((due[1]["mix"], due[2]["job"], due[2]["mix"]["stamina"], 0 < due[2]["mix"]["hard"] < 100), ({"hard": 0, "stamina": 0}, "job 3", 0, True), "hard_is_ordeal_effort: the share of the work since the last change")
    w = Work().task(3)
    for _ in range(9): w.task(17)
    same([e["mix"]["hard"] for e in w.grow()], [0, 100, 100, 83], "hard_is_ordeal_effort: nothing but Ordeals. The one still going on at the last change is none yet")


def without_new_ordeal():
    w = Work().task(16, "Keeper")
    for _ in range(9): w.task(10)
    due = w.grow(); same([(e["to"], e["job"]) for e in due[1:]], [("Periscrawl", "job 1"), ("Farseer", "job 1")], "without_new_ordeal")


def stamina_since_the_change():
    def life_(*chats):
        w = Work().task(3).task(17).task(17).task(17); w.records += [{"k": "chat", "ts": DAY0 + day * 86400, "id": id, "used": used} for day, id, used in chats]; return [e["mix"]["stamina"] for e in w.grow()]
    same(life_(), [0, 0, 0], "stamina_since_the_change: a diary from before it was recorded")
    same(life_((1.05, "a", 20), (1.06, "a", 80), (2.05, "a", 90), (2.1, "b", 10), (3.05, "c", 40), (99, "d", 100)), [80, 50, 40], "stamina_since_the_change: the fullest of each chat, on average, and none that came later")
    same(life_((1.05, "a", 60)), [60, 60, 60], "stamina_since_the_change: without news, the last known"); same(life_((1.05, "a", 10 ** 9), (-5, "b", 0)), [100, 100, 100], "stamina_since_the_change: a made-up number, and a chat from before the egg")


def draw_odds():
    for hard, long, want in ((0, 0, (50, 25, 25)), (1, 0, (25, 50, 25)), (0, 1, (25, 25, 50)), (1, 1, (20, 40, 40)), (.5, .5, (33, 33, 33))):
        got = Counter(DRAW(DAY0 + i, 2, hard, long) for i in range(20000)); share = [100 * got[f] / 20000 for f in life.FAMILIES]
        check(all(abs(a - b) < 2 for a, b in zip(share, want)), f"draw_odds: hard work {hard}, stamina used {long}: {[round(x, 1) for x in share]}, wanted {want}")
    same(len({DRAW(DAY0 + .123, 3, .4, .6) for _ in range(99)}), 1, "draw_odds: one egg cannot draw again")


def lives_differ():
    life.draw, was = DRAW, life.draw
    try:
        lives, work = [], Work()
        for _ in range(16): work.task(17)
        for i in range(300):   # the same hard work each time, from another egg
            w = Work(); w.records = [{**work.records[0], "ts": DAY0 + i}] + work.records[1:]; lives.append(tuple(e["to"] for e in w.grow()))
        myths = Counter(l[-1] for l in lives); check(set(myths) == {"Panoptyr", "Worldwright", "Eonwyrm"} and myths.most_common(1)[0][0] == "Worldwright" and len(set(lives)) > 30, f"lives_differ: {len(set(lives))} lives from the same work, {dict(myths)}")
        one, steps = [work.records[0]], []
        for r in work.records[1:]: one.append(r); one += (new := all_(one, r["ts"])) + watched(*new); steps += new
        same([e["to"] for e in steps], [e["to"] for e in all_(work.records, NOW)], "lives_differ: the same life, however often it is read")
    finally: life.draw = was


def from_before_luck():
    w = Work().task(16).task(16); old = all_(w.records, NOW)[:2]; old[1].update(pick="Maker", to="Borer", mix={"Scout": 71, "Maker": 29, "Keeper": 0}); h = home("before"); [life.add("0" * 12, r) for r in w.records + old + watched(*old)]
    w.records = life.load("0" * 12); same((len(w.records), w.name()), (3 + 32 + 4, "Borer"), "from_before_luck: every record is kept, and the form"); w.task(17).task(17)
    same([(e["from"], e["to"]) for e in w.grow()][:1], [("Borer", "Pathwright")], "from_before_luck: its next change builds on it")


def never_two_in_a_row():
    life.GAP, H = GAP, 3600
    try:
        w, steps = Work(), []
        for _ in range(18): w.task(17)
        for h in range(24 * 40):   # the machine runs day and night, and the user looks once a day, at nine
            now = DAY0 + h * H; new = life.grow(w.records, now); w.records += new; steps += new; seen = {r["n"]: r["ts"] for r in w.records if r["k"] == "seen"}
            if h % 24 == 9: w.records += watched(*({**e, "ts": now} for e in steps if e["n"] not in seen))
        waits = [(e["ts"] - seen[e["n"] - 1]) / H for e in steps[1:]]; check([e["n"] for e in steps] == [1, 2, 3, 4, 5] and min(waits) >= 6, f"never_two_in_a_row: hours from watching one to the next {[round(x, 1) for x in waits]}")
        w = Work()
        for _ in range(12): w.task(17)
        one = life.grow(w.records, NOW); same([e["n"] for e in one], [1], "never_two_in_a_row: work for all five gives one"); w.records += one
        same(life.grow(w.records, NOW + 99 * 86400), [], "never_two_in_a_row: the next waits until it was watched, however long")
        w.records += watched({**one[0], "ts": NOW}); at = life.free(DAY0, 2, NOW); when = lambda now: [(e["n"], e["ts"]) for e in life.grow(w.records, now)]
        same((when(at - 1), when(at), when(at + 10 ** 6)), ([], [(2, at)], [(2, at)]), "never_two_in_a_row: to the second, and the same however late it is read")
        w.records.append({"k": "chat", "ts": at - 5, "id": "x", "used": 90}); same(life.grow(w.records, at)[0]["mix"]["stamina"], 90, "never_two_in_a_row: what is done while it waits counts")
        next(r for r in w.records if r["k"] == "seen")["ts"] = NOW + 10 ** 7; same(len(life.grow(w.records, NOW)), 1, "never_two_in_a_row: a clock that was ahead does not hold it up")
        gaps = [life.free(DAY0 + i, n, 0) / H for i in range(2000) for n in (2, 3)]; check(6 <= min(gaps) < 6.1 and 23.9 < max(gaps) <= 24 and abs(sum(gaps) / len(gaps) - 15) < .3, f"never_two_in_a_row: 6 to 24 hours, by luck {min(gaps):.1f} {max(gaps):.1f}")
    finally: life.GAP = 0, 0


def myth_and_no_further():
    w = Work()
    for _ in range(30): w.task(17)
    same([e["to"] for e in w.grow()], ["Nib", "Periscrawl", "Farseer", "Omenwing", "Panoptyr"], "a Myth is the last form"); same(w.grow(), [], "nothing after a Myth")


def never_rewritten():
    w = Work().task(16).task(16).task(16).task(16); w.grow(); before = json.dumps([r for r in w.records if r["k"] == "evolve"]); name = w.name(); old = score.ORDEAL, score.PER_HOUR
    try:
        for score.ORDEAL, score.PER_HOUR in ((10 ** 6, 1), (5, 50)):
            w.grow(); same((json.dumps([r for r in w.records if r["k"] == "evolve"][:3]), CAST[name]["stage"]), (before, 3), "never_rewritten: the records")
            if score.ORDEAL > 5: same(w.name(), name, "never_rewritten: the form")
    finally: score.ORDEAL, score.PER_HOUR = old


def no_old_credit():
    w = Work()
    for _ in range(40): w.task(16)
    w.records[0]["ts"] = NOW - 1; same((w.grow(), w.name(), life.view(w.records)["done"], life.view(w.records)["ordeals"]), ([], "Egg", 0, 0), "no_old_credit")
    w = Work().task(3); w.records[-1]["ts"] = time.time() + 10 ** 6; same(w.grow(time.time()), [], "a task with a made-up date in the future waits for it")


def no_double():
    a, b = Work().task(14), Work().task(14); b.records += b.records[1:]
    same((life.grow(b.records, NOW), life.view(b.records)["done"]), (life.grow(a.records, NOW), 1), "no_double"); same(len(life.grow(a.records, NOW)), 1, "no_double: 241.5 XP are no Teen")


def renamed():
    home("renamed"); p = project("before"); k = life.key(p); life.begin(k, p, DAY0, RNG); was = life.load(k); check(len(k) == 12, "renamed: a key")
    git(p + "/brain", "commit", "-q", "--allow-empty", "-m", "more"); os.rename(p, p + "2"); same(life.key(p + "2"), k, "renamed: the same key"); life.begin(k, p + "2", DAY0 + 9, RNG)
    same((life.load(k), life.live(k)["project"]), (was, "before2"), "renamed: the same critter under the new name")


def restored():
    old = home("restored"); p = project("saved"); k = life.key(p); life.begin(k, p, DAY0, RNG); life.add(k, {"k": "done", "ts": DAY0 + 60, "job": "first", "note": ""}); life.add(k, life.grow(life.load(k), NOW)[0]); was = life.load(k)
    os.makedirs(T + "/backup"); subprocess.run(["rsync", "-rt", p, T + "/backup/"], check=True)
    shutil.rmtree(p); subprocess.run(["rsync", "-rt", T + "/backup/saved", T + "/projects/"], check=True)
    same(life.key(p), k, "restored: the same key"); life.begin(k, p, DAY0 + 99, RNG); same(life.load(k), was, "restored: the same critter")
    new = home("new-mac"); os.makedirs(new); [shutil.copy(f, new) for f in glob.glob(old + "/*.json*")]
    life.begin(life.key(p), p, DAY0 + 99, RNG); same((life.load(k), life.live(k)["name"]), (was, "Nib"), "restored: the same critter on a new Mac")


def same_name_new_project():
    home("same_name"); kit = T + "/kit"; os.makedirs(kit + "/projects")
    shutil.copytree(ROOT + "/scripts", kit + "/scripts", ignore=shutil.ignore_patterns("node_modules")); p = kit + "/projects/twin"; make = lambda: subprocess.run([kit + "/scripts/new-project.sh", p], check=True, capture_output=True)
    make(); k = life.key(p); life.begin(k, p, DAY0, RNG); life.add(k, {"k": "done", "ts": DAY0 + 60, "job": "first", "note": ""}); life.add(k, life.grow(life.load(k), NOW)[0]); life.begin(k, p, DAY0 + 70, RNG)
    shutil.rmtree(p); time.sleep(1.1); make(); n = life.key(p); check(n and n != k, "same_name_new_project: another key"); life.begin(n, p, NOW, RNG)
    same(sorted((c["key"], c["project"], c["name"]) for c in life.everyone()), sorted([(k, "twin", "Nib"), (n, "twin", "Egg")]), "same_name_new_project: a new egg, and the old life is still there")


def no_first_commit():
    h = home("none"); p = project("empty", commit=False); git(p + "/brain", "init", "-q"); same(life.key(p), "", "no_first_commit: a brain without a commit")
    outer = project("outer"); git(outer, "init", "-q"); git(outer, "commit", "-q", "--allow-empty", "-m", "x"); os.makedirs(outer + "/in/brain"); same(life.key(outer + "/in"), "", "no_first_commit: a brain without a .git, in another repository")
    p = project("link", commit=False); os.symlink(outer + "/brain/.git", p + "/brain/.git"); same(life.key(p), "", "no_first_commit: a link in place of the .git"); same(life.key(T + "/nowhere"), "", "no_first_commit: no such project")
    life.begin("", p, NOW, RNG); life.retire("", "", NOW); same((life.load(""), life.live(""), life.everyone(), os.path.exists(h)), ([], {}, [], False), "no_first_commit: nothing is written")


def torn_line():
    h = home("torn"); p = project("torn"); k = life.key(p); life.begin(k, p, DAY0, RNG); life.add(k, {"k": "done", "ts": DAY0 + 60, "job": "first", "note": ""}); was = life.load(k)
    with open(f"{h}/{k}.jsonl", "ab") as f: f.write(b'{"k": "act", "ts": 17')
    raw = open(f"{h}/{k}.jsonl", "rb").read(); same(life.load(k), was, "torn_line: the earlier records")
    kept = glob.glob(f"{h}/{k}.damaged-*"); same([open(f, "rb").read() for f in kept], [raw], "torn_line: the original is kept")
    life.add(k, {"k": "retire", "ts": NOW, "gift": ""}); same((len(life.load(k)), len(glob.glob(f"{h}/{k}.damaged-*"))), (3, 1), "torn_line: the next record is whole, and nothing more is set aside")
    lines = open(f"{h}/{k}.jsonl").read().split("\n")
    for bad in ("[1]", "7", '{"k": "act", "ts": 5}', '{"k": "hatch", "ts": NaN}', '{"k": "evolve", "ts": "x"}', "[" * 99999, "\0" * 99):
        with open(f"{h}/{k}.jsonl", "w") as f: f.write("\n".join([lines[0], bad] + lines[1:]))
        same(len(life.load(k)), 3, "torn_line: a bad line in the middle: " + ascii(bad[:30]))


def lost_records():
    w = Work().task(17).task(17).task(17).task(17); w.grow(); w.records = [r for r in w.records if (r["k"], r.get("n")) not in (("evolve", 2), ("hatch", None))]
    h = home("lost"); [life.add("0" * 12, r) for r in w.records]; life.begin("0" * 12, "x", NOW, RNG); w.records = life.load("0" * 12); same(w.name(), "Farseer", "lost_records: the form stays"); w.task(17).task(17).task(17).task(17)
    same([e["to"] for e in w.grow()], ["Omenwing"], "lost_records: a lost hatching or evolution costs no work and no stage")


def all_damaged():
    h = home("damaged"); p = project("damaged"); k = life.key(p); os.makedirs(h); noise = bytes(random.Random(2).randrange(256) for _ in range(5000))
    for name in (".jsonl", ".live.json"):
        with open(f"{h}/{k}{name}", "wb") as f: f.write(noise)
    same((life.live(k), life.everyone()), ({}, []), "all_damaged: an unreadable live file"); life.begin(k, p, DAY0, RNG)
    same((life.view(life.load(k))["name"], life.live(k)["name"]), ("Egg", "Egg"), "all_damaged: a new egg"); same([open(f, "rb").read() for f in glob.glob(f"{h}/{k}.damaged-*")], [noise], "all_damaged: the original is kept")


def marking_odds():
    rng = random.Random(3); marks = [life.hatch(NOW, None, rng)["mark"] for _ in range(20000)]; share = sum(map(bool, marks)) / 20000
    check(.017 <= share <= .023, f"marking_odds: {share:.2%} marked"); same(set(marks), {"", *MARKS}, "marking_odds: all four")
    share = sum(life.hatch(NOW, {"mark": "Pale"}, rng)["mark"] == "Pale" for _ in range(20000)) / 20000; check(.24 <= share <= .28, f"marking_odds: {share:.2%} inherited")


def legacy_queue():
    home("legacy"); a, b, c, d, e, f = [project(n) for n in "abcdef"]; keys = [life.key(p) for p in (a, b, c, d, e, f)]
    for k, p in zip(keys[:3], (a, b, c)): life.begin(k, p, DAY0, RNG)
    life.add(keys[1], {"k": "done", "ts": DAY0 + 60, "job": "first", "note": ""}); life.add(keys[1], life.grow(life.load(keys[1]), NOW)[0])
    life.retire(keys[2], "", NOW); life.retire(keys[1], "Enduring", NOW + 1); life.retire(keys[0], "Stubborn", NOW + 2); life.retire(keys[0], "Roaming", NOW + 3)
    same((life.live(keys[1])["retired"]["gift"], life.live(keys[1])["project"]), ("Enduring", "b"), "legacy_queue: the live file says that it is retired")
    for k, p in zip(keys[3:], (d, e, f)): life.begin(k, p, NOW + 4, RNG)
    got = [life.view(life.load(k)) for k in keys[3:]]; same([(v["ancestor"], v["gift"], v["traits"]) for v in got], [("Nib", "Enduring", ["Enduring"]), ("Egg", "Stubborn", ["Stubborn"]), ("", "", [])], "legacy_queue: the older first, each once, and none without a gift")


def gift_changes_nothing():
    lives = []
    for heir in (None, {"key": "0" * 12, "ts": 1, "name": "Farseer", "mark": "Pale", "gift": "Enduring"}):
        w = Work(heir)
        for i in range(24): w.task(17, ("Scout", "Maker", "Keeper", "Maker")[i % 4])
        lives.append(w.grow())
    same((lives[0], len(lives[0])), (lives[1], 5), "gift_changes_nothing")


def return_keeps_gift():
    home("return"); p, q = project("back"), project("heir"); k, h = life.key(p), life.key(q); life.begin(k, p, DAY0, RNG); life.retire(k, "Stubborn", NOW); life.begin(h, q, NOW + 1, RNG)
    life.begin(k, p, NOW + 2, RNG); check(life.view(life.load(k))["retired"] is None and life.live(k)["retired"] is None, "return_keeps_gift: active again"); same(life.view(life.load(h))["gift"], "Stubborn", "return_keeps_gift: the gift stays")
    life.begin(k, p, NOW + 3, RNG); same([r["k"] for r in life.load(k)], ["hatch", "retire", "return"], "return_keeps_gift: one return record")
    life.retire(k, "Roaming", NOW + 3); same([life._legacy("")[f] for f in ("key", "ts", "gift")], [k, NOW + 3, "Roaming"], "return_keeps_gift: retired again, it can give again"); life.begin(k, p, NOW + 3, RNG); y = project("third"); life.begin(life.key(y), y, NOW + 4, RNG)
    x = project("later"); life.begin(life.key(x), x, NOW + 4, RNG); same(life.view(life.load(life.key(x)))["gift"], "", "return_keeps_gift: given once")


def half_retired():
    home("half"); p = project("half"); k = life.key(p); life.begin(k, p, DAY0, RNG); save = life.save
    def full(*_): raise OSError(28, "No space left on device")
    life.save = full
    try: life.retire(k, "Roaming", NOW); check(False, "half_retired: the page hears of it")
    except OSError: check(True, "half_retired: the page hears of it")
    finally: life.save = save
    life.retire(k, "Stubborn", NOW + 1); same((life.live(k)["retired"], [r["k"] for r in life.load(k)]), ({"k": "retire", "ts": NOW, "gift": "Roaming"}, ["hatch", "retire"]), "half_retired: the next try brings the screens up to date")


def clock_was_ahead():
    home("ahead"); p, q = project("ahead"), project("giver"); g, k = life.key(q), life.key(p); life.begin(g, q, DAY0, RNG); life.retire(g, "Stubborn", DAY0 + 1); life.begin(k, p, NOW + 365 * 86400, RNG); life.begin(k, p, NOW, RNG); life.begin(k, p, NOW + 5, RNG)
    life.add(k, {"k": "done", "ts": NOW + 60, "job": "first", "note": ""}); records = life.load(k); same(([r["ts"] for r in records], [e["to"] for e in life.grow(records, NOW + 61)], life.view(records)["gift"]), ([NOW + 365 * 86400, NOW, NOW + 60], ["Nib"], "Stubborn"), "clock_was_ahead: hatched again once, with its gift, and the work counts")


def waits_for_the_lock():
    h = home("lock"); os.makedirs(h); p = project("lock"); k = life.key(p)
    code = f"import random, sys; sys.dont_write_bytecode = True; sys.path.insert(0, {ROOT + '/scripts/critters'!r}); import life; life.begin({k!r}, {p!r}, {NOW}, random.Random(1))"
    with open(h + "/.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX); r = subprocess.Popen([sys.executable, "-c", code], env={**os.environ, "CRITTER_CRITTERS": h}); time.sleep(1); check(r.poll() is None and not os.path.exists(f"{h}/{k}.jsonl"), "begin waits while another window writes")
    same((r.wait(20), len(life.load(k))), (0, 1), "begin goes on after it")


def full_disk():
    h = home("full"); k = "0" * 12; life.add(k, {"k": "return", "ts": 1}); was = life.load(k); fsync = os.fsync
    def full(_): raise OSError(28, "No space left on device")
    os.fsync = full
    try: life.add(k, {"k": "return", "ts": 2}); check(False, "full_disk: the writer hears of it")
    except OSError: check(True, "full_disk: the writer hears of it")
    finally: os.fsync = fsync
    same((life.load(k), glob.glob(h + "/*.damaged-*")), (was, []), "full_disk: no half record stays")


tests = [egg_first, easy_stays_teen, adult_needs_both, one_step_at_a_time, left_alone, hard_is_ordeal_effort, without_new_ordeal, stamina_since_the_change, draw_odds, lives_differ, from_before_luck, never_two_in_a_row, myth_and_no_further, never_rewritten, no_old_credit, no_double, renamed, restored, same_name_new_project,
         no_first_commit, torn_line, lost_records, all_damaged, marking_odds, legacy_queue, gift_changes_nothing, return_keeps_gift, half_retired, clock_was_ahead, waits_for_the_lock, full_disk]
try:
    for t in tests:
        if sys.argv[1:] and t.__name__ not in sys.argv[1:]: continue
        try: t()
        except Exception as e: check(False, f"{t.__name__}: {type(e).__name__} {e}")
finally: shutil.rmtree(T, ignore_errors=True)
print("all passed" if results and all(results) else "FAILED"); sys.exit(not (results and all(results)))
