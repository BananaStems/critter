// The sidebar's critter and what it shows, checked without OpenCode: node tests/critter.test.ts
import { readFileSync } from "node:fs"
import { evolve, H, INK, lines as height, portrait, tank, W, type Move, type State } from "../scripts/opencode/plugins/critter-status/critter.ts"
import { habitOf, stamina, stateOf, type Part } from "../scripts/opencode/plugins/critter-status/signals.ts"

let bad = 0
const check = (ok: unknown, what: string) => { console.log(ok ? "ok  " : "FAIL", what); if (!ok) bad++ }
const json = (path: string) => JSON.parse(readFileSync(new URL(path, import.meta.url), "utf8"))
const cast = json("../scripts/critters/cast.json"), habits = json("../scripts/critters/habits.json"), names = Object.keys(cast)
const STATES: State[] = ["waiting", "stuck", "Scout", "Maker", "Keeper", "thinking", "sleep", "idle"], MOVES: Move[] = [...STATES, "happy", "eat", "attack", "walk"]
const TIMES = [...Array(48).keys()]
/** Pixels of the outline's colour that this drawing adds to the same picture without a critter. So signs and water do not count. */
const lines = (rows: string[], draw: (rows: string[]) => number[]) => {
  const count = (g: string[]) => draw(g).filter((c) => c === INK.outline).length
  return count(rows) - count(rows.map((r) => ".".repeat(r.length)))
}
const drawn = (rows: string[]) => rows.join("").replace(/[^c]/g, "").length
const wrong = (test: (name: string, move: Move, t: number) => boolean, moves = MOVES) => names.flatMap((n) => moves.flatMap((m) => TIMES.filter((t) => !test(n, m, t)).map((t) => `${n} ${m} ${t}`))).slice(0, 5)

// What is painted outside the picture lands at -1.
const outside = wrong((n, m, t) => [false, true].every((hurt) => [false, true].every((egg) => { const { px } = tank(cast[n].mini, m, t, hurt, egg); return px.length === W * H && !(-1 in px) && px.every(Number.isInteger) })))
check(!outside.length, `nothing_cut ${outside}`)
const broken = wrong((n, m, t) => lines(cast[n].mini, (g) => tank(g, m, t, false).px) === drawn(cast[n].mini), STATES)
check(!broken.length, `mini_whole ${broken}`)
// A mini that is all outline: a tool or sign on top of it would leave fewer. Wide ones too.
const covered = wrong((n, m, t) => { const full = cast[n].mini.map((r: string) => "c".repeat(r.length)); return lines(full, (g) => tank(g, m, t, false).px) === drawn(full) }, STATES)
check(!covered.length, `sign_beside ${covered}`)
const same = names.flatMap((n) => TIMES.filter((t) => new Set(STATES.map((s) => tank(cast[n].mini, s, t, false).px.join())).size < 8).map((t) => `${n} ${t}`))
check(!same.length, `states_differ ${same.slice(0, 5)}`)
const unhurt = wrong((n, m, t) => tank(cast[n].mini, m, t, true).px.join() !== tank(cast[n].mini, m, t, false).px.join(), STATES)
check(!unhurt.length, `the bandage shows in every state ${unhurt}`)
check(names.every((n) => TIMES.every((t) => tank(cast[n].mini, "idle", t, false).px.slice(-W).every((c) => c === INK.screen))), "the last row is the screen's colour")
const ends = names.flatMap((n) => (["happy", "eat", "attack", "walk"] as Move[]).filter((m) => tank(cast[n].mini, m, 0, false).done || !tank(cast[n].mini, m, 80, false).done))
check(!ends.length && STATES.every((s) => !tank(cast.Nib.mini, s, 1e6, false).done), `moves end, states do not ${ends}`)
const spots = (egg: boolean) => new Set([...Array(600).keys()].map((t) => tank(["c"], "idle", t, false, egg).px.indexOf(INK.outline) % W)).size
check(spots(false) > 25 && spots(true) === 3, `a critter drifts through its tank, an egg only wobbles ${spots(false)} ${spots(true)}`)

// The detailed picture. A squeezed body leaves out one row, and shut eyes are drawn anew.
const torn = names.flatMap((n) => (["idle", "happy"] as const).flatMap((m) => TIMES.filter((t) => {
  const c = cast[n], { px } = portrait(c, m, t), found = lines(c.art, (art) => portrait({ ...c, art, eyes: art === c.art ? c.eyes : [] }, m, t).px)
  const eyes = c.eyes.reduce((sum: number, [, , w, h]: number[]) => sum + w * h, 0), row = Math.max(...c.art.map((r: string) => drawn([r])))
  return -1 in px || px.length !== 45 * 2 * height(c.stage) || found > drawn(c.art) + eyes || found < drawn(c.art) - eyes - row || (t % 8 < 3 && t !== 26 && found !== drawn(c.art))
}).map((t) => `${n} ${m} ${t}`)))
check(!torn.length, `portrait_whole ${torn.slice(0, 5)}`)
check(names.every((n) => !cast[n].eyes.length || portrait(cast[n], "idle", 26).px.join() !== portrait({ ...cast[n], eyes: [] }, "idle", 26).px.join()), "they blink")

const STEPS = [["Egg", "Nib"], ...["Periscrawl", "Borer", "Bookworm"].map((n) => ["Nib", n]), ["Bookworm", "Mapmoth"], ["Borer", "Forgehulk"], ["Vaultback", "Tricrown"], ["Tricrown", "Panoptyr"], ["Omenwing", "Eonwyrm"], ["Archivore", "Worldwright"]]
const off2: string[] = []
for (const [a, b] of STEPS) for (const mini of [true, false]) {
  const seen = TIMES.map((t) => evolve(cast[a], cast[b], t, mini)), first = seen.findIndex((p) => p.done), end = (mini ? tank(cast[b].mini, "happy", 0, false) : portrait(cast[b], "happy", 0)).px.join()
  const changes = seen.map((p, t) => t > 0 && p.px.join() !== seen[t - 1].px.join())
  if (seen.some((p) => -1 in p.px || p.px.length !== seen[0].px.length) || first < 8 || seen[first].px.join() !== end) off2.push(`${a} ${b} ${mini}`)
  if (TIMES.some((t) => changes.slice(t, t + 8).filter(Boolean).length > 6)) off2.push(`${a} ${b} ${mini} flashes`) // two changes make a flash: at most 3 a second
}
check(!off2.length, `evolve_whole, with at most 3 flashes a second ${off2}`)

const call = (command: string, exit = 0, status = "completed"): Part => ({ name: "shell", status, exit, input: { command } })
const looks = json("habits-cases.json").filter((c: any) => { const got = habitOf({ name: c.name, status: "completed", input: c.input }, habits); return got.habit !== c.habit || got.test !== c.test })
check(!looks.length, `same_habits ${JSON.stringify(looks.slice(0, 5))}`)
const own = process.cwd() + "/"
check(habitOf({ name: "write", status: "running", input: { path: own + "brain/notes/a.md" } }, habits).habit === null && habitOf({ name: "write", status: "running", input: { path: own + "output/a.md" } }, habits).habit === "Keeper", "same_habits, with the project's full path")
check(habitOf({ name: "shell", status: "streaming", input: undefined }, habits).habit === null, "a call whose input is not there yet")

const BUSY: [string, Part[], string][] = [["nothing", [], "thinking"], ["a tool", [call("ls", undefined, "running")], "Scout"], ["no habit", [{ name: "subagent", status: "running", input: { prompt: "x" } }], "thinking"]]
const fails = [1, 2, 3, 4].map(() => call("make", 2)), off: string[] = []
for (const asking of [true, false]) for (const stuck of [true, false]) for (const running of [true, false]) for (const [what, tools, busy] of BUSY) for (const left of [undefined, 0, 15, 16, 100]) {
  const want = asking ? "waiting" : stuck && running ? "stuck" : running ? busy : left !== undefined && left <= 15 ? "sleep" : "idle"
  const { state } = stateOf({ asking, running, parts: [...(stuck ? fails : []), ...tools], stamina: left, habits })
  if (state !== want) off.push(`${asking} ${stuck} ${running} ${what} ${left}: ${state}, not ${want}`)
}
check(!off.length, `order, no_habit ${off.slice(0, 3)}`)
const state = (...parts: Part[]) => stateOf({ asking: false, running: true, parts, stamina: 50, habits })
check(state(...fails.slice(1)).state === "thinking" && state(...fails.slice(2), call("make"), ...fails.slice(2)).state === "thinking" && state(...fails.slice(1), call("make -j", 2)).state === "thinking", "three_is_not_stuck")
check(state(...fails.map((p) => ({ ...p, status: "error", exit: undefined }))).state === "stuck", "calls that end in an error are failures too")
const test = (exit: number) => call("npm test", exit)
check(state(test(1)).hurt && state(test(0), test(1), call("ls")).hurt && stateOf({ asking: true, running: false, parts: [test(1)], stamina: 0, habits }).hurt && state(test(1), call("npm test", undefined, "running")).hurt, "bandage: the last test failed")
check(!state().hurt && !state(test(1), test(0)).hurt && !state(call("make", 1)).hurt, "bandage: none once it passed, nor for another command")
const cases: [number | undefined, boolean, number | undefined][] = [[undefined, true, 100], [0, false, 100], [26, false, 74], [85, false, 15], [100, false, 0], [130, false, 0], [undefined, false, undefined]]
check(cases.every(([used, fresh, left]) => stamina(used, fresh) === left), "stamina")
console.log(bad ? `${bad} failed` : "all passed"); process.exit(bad ? 1 : 0)
