// The sidebar's critter and what it shows, checked without OpenCode: node tests/critter.test.ts
import { readFileSync } from "node:fs"
import { inflateSync } from "node:zlib"
import { createTank, FPS, HATCH, INK, lines, MYTHS, RIGS, W, type Move, type State } from "../scripts/opencode/plugins/critter-status/critter.ts"
import { habitOf, stamina, stateOf, type Part } from "../scripts/opencode/plugins/critter-status/signals.ts"

let bad = 0
const check = (ok: unknown, what: string) => { console.log(ok ? "ok  " : "FAIL", what); if (!ok) bad++ }
const json = (path: string) => JSON.parse(readFileSync(new URL(path, import.meta.url), "utf8"))
const secrets = JSON.parse(inflateSync(Buffer.from(readFileSync(new URL("../scripts/critters/secrets.txt", import.meta.url), "utf8"), "base64")).toString())
const cast = { ...json("../scripts/critters/cast.json"), ...secrets }, habits = json("../scripts/critters/habits.json"), names = Object.keys(cast)
for (const n of names) cast[n].name = n
const STATES: State[] = ["waiting", "stuck", "Scout", "Maker", "Keeper", "thinking", "sleep", "idle"], MOVES: Move[] = [...STATES, "ready", "special", "happy", "eat"]
type Art = { name: string; art: string[]; eyes: any[][]; stage: number }
const TIMES = [...Array(4 * FPS).keys()].map((i) => i / FPS), IDLE = [...Array(60 * FPS).keys()].map((i) => i / FPS)
/** The pictures of one move in a tank of its own. */
const film = (c: Art, move: Move, times = TIMES, hurt = false, free = 0, seed = 7) => { const tank = createTank(seed); return times.map((t) => tank.draw(c, move, t, hurt, free)) }
const nobody = (c: Art): Art => ({ ...c, art: c.art.map((r) => ".".repeat(r.length)), eyes: [] })
/** Its own colours, with the lighter and darker edges. A sign has some of them too, with or without a critter. */
const OWN = new Set([INK.outline, INK.body, INK.shade, INK.light, 0xaed2a8, 0x4a6d4c, 0xf3f1d2, 0xb3b088])
const flesh = (px: number[]) => px.filter((c) => OWN.has(c)).length
const size = (rows: string[]) => rows.join("").replace(/\./g, "").length

check(names.every((n) => { const parts = Object.values(RIGS[n]?.parts ?? {}); return RIGS[n] && (parts.length || cast[n].stage < 1) && parts.every(([[x0, y0, x1, y1]]) => size(cast[n].art.slice(y0, y1 + 1).map((r: string) => r.slice(x0, x1 + 1))) > 5)
  && [...(RIGS[n].ears ?? []), ...(RIGS[n].wings ?? [])].every((e) => RIGS[n].parts[e]) }), "rigs: every critter has parts of its own, where its drawing has something")
check(names.every((n) => !RIGS[n]?.trick || cast[RIGS[n].trick!]?.line === "Loam") && names.every((n) => cast[n].stage < 1 || cast[n].line === "Loam" || (cast[n].stage === 5 ? MYTHS[n] : RIGS[n]?.trick)), "tricks: each is a critter's own, and every new critter has one")
const odd = names.flatMap((n) => MOVES.flatMap((m) => [false, true].flatMap((hurt) => [0, 99].filter((free) => film(cast[n], m, m === "idle" ? IDLE : TIMES, hurt, free).some(({ px }) => px.length !== W * 2 * lines(cast[n].stage, free) || px.some((c) => !Number.isInteger(c) || c < 0 || c > 0xffffff))).map(() => `${n} ${m}`))))
check(!odd.length, `every picture is one of whole colours in the tank's size ${odd.slice(0, 5)}`)
// A crouch and a stretch change the number of its pixels a little, grass and sparks stand before some, and a widest one brushes the glass.
const torn = names.flatMap((n) => MOVES.filter((m) => m !== "special").filter((m) => { // sparks stand before it during its trick
  const all = film(cast[n], m), none = film(nobody(cast[n]), m), full = size(cast[n].art)
  return all.some(({ px }, i) => { const some = flesh(px) - flesh(none[i].px); return some < full * 0.6 || some > full * 1.3 })
}).map((m) => `${n} ${m}`))
check(!torn.length, `whole: every critter is all there, in every move ${torn.slice(0, 8)}`)
check(names.every((n) => new Set(film(cast[n], "idle", IDLE).map((f) => f.px.join())).size > 100), "alive: an idle critter hardly shows the same picture twice in a minute")
const same = names.filter((n) => new Set(STATES.map((s) => film(cast[n], s, TIMES.slice(6, 40)).map((f) => f.px.join()).join())).size < STATES.length)
check(!same.length, `states_differ ${same}`)
const unhurt = names.flatMap((n) => STATES.filter((m) => { const a = film(cast[n], m), b = film(cast[n], m, TIMES, true); return a.some((f, i) => f.px.join() === b[i].px.join()) }).map((m) => `${n} ${m}`))
check(!unhurt.length, `the bandage shows in every state ${unhurt.slice(0, 5)}`)
const long = [0, 1, 2, 3, 4, 5, 1e6]
check((["happy", "eat", "special"] as Move[]).every((m) => { const f = film(cast.Nib, m, long); return !f[0].done && f[5].done }) && [...STATES, "ready" as Move].every((m) => film(cast.Nib, m, long).every((f) => !f.done)), "moves end, states do not")
/** The outline's cells, from its own top left corner. */
const cells = (at: number[][]) => { const x0 = Math.min(...at.map(([x]) => x)), y0 = Math.min(...at.map(([, y]) => y)); return at.map(([x, y]) => [x - x0, y - y0]) }
const shell = cells(cast.Egg.art.flatMap((r: string, y: number) => [...r].flatMap((c, x) => (c === "c" ? [[x, y]] : [])))), known = new Set(shell.map(String))
const outline = (px: number[]) => cells(px.flatMap((c, i) => (c === INK.outline ? [[i % W, Math.floor(i / W)]] : [])))
/** Whether all that shows of the outline, without the cracks, fits the shell; grass or a spark may cover a little. */
const whole = (px: number[], cracks = new Set<string>()) => { const at = outline(px); return [0, 1, 2, 3].some((dx) => [0, 1, 2, 3].some((dy) => { const rest = at.map(([x, y]) => `${x + dx},${y + dy}`).filter((c) => !cracks.has(c)); return rest.length > shell.length - 9 && rest.every((c) => known.has(c)) })) }
const bent = [...STATES, "ready" as Move].filter((m) => !film(cast.Egg, m, m === "idle" ? IDLE : TIMES).every((f) => whole(f.px)))
check(!bent.length && new Set(film(cast.Egg, "ready").map((f) => f.px.indexOf(INK.outline))).size > 1, `an egg's shell keeps its shape, and rocks ${bent}`)
const hatch = film(cast.Egg, "hatching", [0, 1, 2, 3, HATCH, 9]), dark = hatch.map((f) => f.px.filter((c) => c === INK.outline).length)
check(dark[1] > dark[0] && dark[2] > dark[1] && dark[4] > dark[2] && dark[4] - dark[0] >= 10 && Math.abs(dark[5] - dark[4]) < 4, `cracks spread for ${HATCH} seconds, and then stay ${dark}`)
check(hatch.every((f) => !f.done), "and it waits for as long as it takes")
{ const tank = createTank(7, true), all = [0, 1, 9].map((t) => tank.draw(cast.Egg, "hatching", t).px); check(new Set(all.map(String)).size === 1 && all[0].filter((c) => c === INK.outline).length >= dark[4] - 2, "with less motion all cracks are there at once, and nothing moves")
  const cracks = outline(all[0]).filter((c) => !known.has(String(c))), rows: string[] = cast.Egg.art.slice(31).map((r: string) => r.slice(17))
  check(cracks.length >= 14 && cracks.every(([x, y]) => "ab".includes(rows[y][x])), `the cracks are inside the shell, ${cracks.length} cells`)
  const moving = film(cast.Egg, "hatching"), set = new Set(cracks.map(String)); check(moving.every((f) => whole(f.px, set)) && new Set(moving.map((f) => f.px.indexOf(INK.outline))).size > 1, "they rock with the shell, which keeps its shape") }
check(createTank(7).evolve(cast.Egg, cast.Nib, 0.1, 0).px.filter((c) => c === INK.outline).length >= dark[4] - 2, "the cracks are still there when it starts to evolve")
check(names.every((n) => { const open = film({ ...cast[n], eyes: [] }, "thinking"); return !cast[n].eyes.length || film(cast[n], "thinking").some((f, i) => f.px.join() !== open[i].px.join()) }), "they blink")
const calm = names.flatMap((n) => MOVES.filter((m) => { const tank = createTank(7, true); return new Set([0, 0.3, 5, 77].map((t) => tank.draw(cast[n], m, t).px.join())).size > 1 }).map((m) => `${n} ${m}`))
check(!calm.length, `with less motion nothing moves ${calm.slice(0, 5)}`)
{ const tank = createTank(7, true), first = tank.draw(cast.Nib, "idle", 0).px.join(), asleep = tank.draw(cast.Nib, "sleep", 1).px.join(); check(first !== asleep && tank.draw(cast.Nib, "idle", 2).px.join() === first, "but another state shows at once") }
/** A drawing without parts, flush on its right, each row of another width: rows may go or come twice, but none may move against the others. */
const LONG = [...Array(44).keys()].map((y) => (y < 20 ? 0 : 10 + ((y * 7) % 13))), block: Art = { name: "Nobody", stage: 2, eyes: [], art: LONG.map((n) => "c".repeat(n).padStart(33, ".").padEnd(44, ".")) }
/** Where the longest stretch of outline in a row begins and ends: signs beside it have short ones (those of thinking and sleep may cover its corner). */
const run = (row: number[]) => { let best = [0, 0], from = 0; row.forEach((c, x) => { if (c !== INK.outline) from = x + 1; else if (x + 1 - from > best[1] - best[0]) best = [from, x + 1] }); return best }
const skewed = STATES.filter((m) => m !== "thinking" && m !== "sleep").filter((m) => !film(block, m, m === "idle" ? IDLE : TIMES).every(({ px }) => {
  const rows = [...Array(px.length / W - 12).keys()].map((y) => run(px.slice(y * W, y * W + W))).filter(([a, b]) => b - a > 9)
  return rows.length > 5 && [0, 1].some((end) => new Set(rows.map((r) => r[end])).size === 1) && rows.every(([a, b]) => LONG.includes(b - a))
}))
check(!skewed.length, `solid: no row of a drawing moves against the others ${skewed}`)
/** The lowest row of its outline, counted from the bottom of the tank. */
const foot = (px: number[]) => px.length / W - 1 - Math.floor(px.lastIndexOf(INK.outline) / W)
check(names.every((n) => [0, 99].every((free) => foot(createTank(7, true).draw(cast[n], "idle", 0, false, free).px) < 4)), "it stands in the soil, not above it")
check(film(cast.Nib, "idle", [3])[0].px.join() !== film(cast.Nib, "idle", [3], false, 0, 8)[0].px.join(), "another project has another tank")
check(film({ ...cast.Nib, name: "Nobody" }, "special").every((f) => f.px.length), "a critter that is not known yet can be drawn")

/** How bright, as WCAG counts it. */
const bright = (c: number) => { const f = (v: number) => ((v /= 255) <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4); return 0.2126 * f(c >> 16) + 0.7152 * f((c >> 8) & 255) + 0.0722 * f(c & 255) }
/** The largest share of the tank that flashes more than 3 times within a second: there and back again by a tenth of white. */
function flashes(film: number[][]) {
  const last = film[film.length - 1].length, at = Array(last).fill(-1), way = Array(last).fill(0), turns: number[][] = Array.from({ length: last }, () => [])
  let worst = 0
  film.forEach((px, t) => {
    for (let i = 1; i <= px.length; i++) { // from the soil up, as the tank grows
      const l = bright(px[px.length - i]), d = l - at[i - 1]
      if (at[i - 1] < 0) at[i - 1] = l
      else if (Math.abs(d) >= 0.1) { if (Math.sign(d) !== way[i - 1]) { way[i - 1] = Math.sign(d); turns[i - 1].push(t) } at[i - 1] = l }
      else if (d * way[i - 1] > 0) at[i - 1] = l
    }
    worst = Math.max(worst, turns.filter((u) => u.filter((n) => n > t - FPS).length > 6).length / px.length)
  })
  return worst
}
check(flashes([...Array(24).keys()].map((t) => Array(100).fill(t % 2 ? 0xffffff : 0))) === 1 && flashes([...Array(24).keys()].map((t) => Array(100).fill(t % 6 < 3 ? 0xffffff : 0))) === 0, "the count of flashes itself")
/** Which form can follow which: the draws of the first are among those of the second. The Myths of no line and the secrets are tried after one Titan. */
const follows = (a: any, b: any) => b.stage === a.stage + 1 && (b.line === "" ? a === cast.Omenwing : (a.line ?? b.line) === b.line && (b.stage === 3 ? b.draws.includes(a.draws[0]) : b.stage !== 4 || (b.draws.length > 1 ? a.draws[0] !== a.draws[1] : a.draws.includes(b.draws[0]))))
const STEPS = names.flatMap((a) => names.filter((b) => follows(cast[a], cast[b])).map((b) => [a, b])), off2: string[] = []
let worst = 0
for (const [a, b] of STEPS) for (const free of [0, 99]) {
  const tank = createTank(7), seen = [...Array(13 * FPS).keys()].map((i) => tank.evolve(cast[a], cast[b], i / FPS, free)), rows = seen.map((p) => p.px.length / W / 2), shown = seen.findIndex((p) => p.shown), done = seen.findIndex((p) => p.done)
  if (rows[0] !== lines(cast[a].stage, free) || rows[rows.length - 1] !== lines(cast[b].stage, free) || rows.some((n, i) => i && (n < rows[i - 1] || !Number.isInteger(n)))) off2.push(`${a} ${b} size`)
  if (seen.some((p) => p.px.some((c) => !Number.isInteger(c) || c < 0 || c > 0xffffff)) || shown < 8 * FPS || done <= shown || done > 12.5 * FPS || seen.slice(shown).some((p) => !p.shown)) off2.push(`${a} ${b}`)
  worst = Math.max(worst, flashes(seen.map((p) => p.px)))
}
for (const free of [0, 99]) { const tank = createTank(7), film = (secs: number, f: (t: number) => number[]) => [...Array(secs * FPS).keys()].map((i) => f(i / FPS)); worst = Math.max(worst, flashes([...film(6, (t) => tank.draw(cast.Egg, "hatching", t, false, free).px), ...film(13, (t) => tank.evolve(cast.Egg, cast.Nib, t, free).px)])) }
check(!off2.length && STEPS.length === 8 + 24 + 72 + 96 + 96 + 9, `evolve_whole: each step there can be, ${STEPS.length} of them ${off2.slice(0, 5)}`)
check(worst < 0.25, `no evolution, nor the hatching before it, flashes more than 3 times a second over a quarter of the tank ${worst.toFixed(3)}`)

/* ---------- the own tricks of the Myths ---------- */
const own30 = Object.keys(MYTHS), pics = (c: Art, move: Move, times: number[], seed = 7) => film(c, move, times, false, 0, seed).map((f) => f.px.join())
/** The trick in the middle, with its entry and with an empty one: the sparks are there for both. */
const blank = own30.filter((n) => { const real = MYTHS[n], a = pics(cast[n], "special", [0, 1.2])[1]; MYTHS[n] = {}; const b = pics(cast[n], "special", [0, 1.2])[1]; MYTHS[n] = real; return a === b })
check(own30.length === 30 && !blank.length, `tricks: each Myth and secret does something ${blank}`)
const LONGER = [...Array(300 * FPS).keys()].map((i) => i / FPS)
const winks = own30.filter((n) => MYTHS[n].show).flatMap((n) => {
  const show = MYTHS[n].show!, at: number[] = []; let i = 0
  MYTHS[n].show = (b, t) => { at.push(i - 1); show(b, t) }
  const tank = createTank(7), a = LONGER.map((t) => { i++; return tank.draw(cast[n], "idle", t, false, 0).px.join() }); MYTHS[n].show = show
  const b = pics({ ...cast[n], eyes: cast[n].eyes.map(([x, y, , ...more]: any[]) => [x, y, 0, ...more]) }, "idle", LONGER) // eyes of no width: nothing shuts, the rest is the same
  return at.length && at.every((j) => a[j] === b[j]) ? [] : [n]
})
check(!winks.length, `tricks: no blink where the trick has moved the eyes ${winks}`)
/** Wider than it can stroll in, and taller in front: what it faces shows. */
const probe: Art = { name: "Cometaur", stage: 5, eyes: [], art: [...Array(44).keys()].map((y) => ("......" + (y >= 34 ? "a".repeat(17) : ".".repeat(17)) + (y >= 24 ? "a".repeat(16) : ".".repeat(16))).padEnd(44, ".")) }
const flown: string[] = [], faced = new Set<number>()
for (let seed = 1; seed <= 20; seed++) {
  const real = MYTHS.Cometaur.pose!, tank = createTank(seed), empty = createTank(seed), gone = nobody(probe); let s = -1, front = 0
  MYTHS.Cometaur.pose = (p, t) => { s = t; real(p, t) }
  for (const t of LONGER.slice(0, 120 * FPS)) {
    s = -1; const px = tank.draw(probe, "idle", t).px; MYTHS.Cometaur.pose = real
    const none = empty.draw(gone, "idle", t).px; MYTHS.Cometaur.pose = (p, u) => { s = u; real(p, u) }
    const xs = px.flatMap((c, i) => (c === INK.body && none[i] !== c ? [i] : []))
    if (s >= 0 && s < 0.05) { front = xs.length ? (xs[0] % W > (W - 1) / 2 ? 1 : -1) : 0; faced.add(front) }
    if (Math.abs(s - 10 / 12) < 0.01 && front) { const side = Math.sign(xs.reduce((n, i) => n + (i % W) - (W - 1) / 2, 0)); if (side !== front) flown.push(`seed ${seed} at ${t}: faces ${front}, goes ${side}`) }
  }
  MYTHS.Cometaur.pose = real
}
check(faced.size === 2 && !flown.length, `tricks: it flies the way it faces, to the left too ${flown.slice(0, 3)}`)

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
