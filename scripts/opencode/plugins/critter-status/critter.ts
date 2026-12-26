// Draws the critter and moves it. No imports, so it can be tested and drawn outside OpenCode.
/** Every colour of critter's own part of the chat, as in the launcher (scripts/dash/ui.py). track: the empty part of a bar. weed: plants, gravel and the water's surface. */
export const INK = { screen: 0x1c1c1c, text: 0xafd7af, frame: 0x5f875f, quiet: 0x87af87, track: 0x444444, warn: 0xd75f5f, water: 0x303030, weed: 0x5f875f, body: 0x87af87, shade: 0x5f875f, outline: 0x121212, light: 0xd7d7af }
export const W = 35, H = 22 // pixels, two rows make one line; the tank has 21 rows, the last one is the screen's colour
const DEEP = H - 1
export type State = "waiting" | "stuck" | "Scout" | "Maker" | "Keeper" | "thinking" | "sleep" | "idle"
export type Move = State | "happy" | "eat" | "attack" | "walk"

const BODY = { a: INK.body, b: INK.shade, c: INK.outline, w: INK.light }
// Beside the critter: the outline's colour can hardly be seen on the water.
const SIGN = { c: INK.text, b: INK.quiet, w: INK.screen }
const CALL = ["cc", "cc", "cc", "cc", "cc", "", "cc", "cc"], ASK = [" cccc ", "cc  cc", "    cc", "  ccc ", "  cc  ", "      ", "  cc  "], ZED = ["cccc", "  c ", " c  ", "cccc"], DOT = ["cc", "cc"]
const LENS = ["  cccc   ", " cwwwwc  ", "cwwbbwwc ", "cwbwwwwc ", " cwwwwc  ", "  ccccc  ", "      cc ", "       cc"], PAGE = ["ccccccccc", ...Array(9).fill("cwwwwwwwc"), "ccccccccc"], PEN = ["  cc", " cc ", "cc  "]
const ANVIL = ["cccccccc", "cbbbbbbc", " ccbbcc ", "  cbbc  ", " cccccc "], HAMMER = ["ccccc     ", "cccccbbbbb", "cccccbbbbb", "ccccc     "], STAR = ["  c  ", " ccc ", "ccccc", " ccc ", "  c  "]
const PLASTER = [".ccccc.", "cwwcwwc", ".ccccc."]
/** Columns that a move needs beside the critter. */
const ROOM: Partial<Record<Move, number>> = { waiting: 2, stuck: 6, thinking: 8, sleep: 9, Scout: 11, Maker: 11, Keeper: 11, eat: 10 }

type Inks = Record<string, number>
function canvas(w: number, h: number, t: number, plants: number[][]) {
  const slow = t >> 1, px: number[] = Array.from({ length: w * h }, (_, i) => {
    const x = i % w, y = Math.floor(i / w), life = slow % 40
    if (y === h - 1 || (y === 0 && (x + (slow >> 1)) % 6 < 3)) return INK.weed
    if (plants.some(([at, tall]) => y > h - 2 - tall && x === at + ((y + (slow >> 2)) % 4 < 2 ? 0 : at < w / 2 ? 1 : -1))) return INK.weed
    return life < h - 3 && y === h - 3 - life && x === 8 + ((life >> 2) % 2) ? INK.weed : INK.water // a bubble
  })
  /** What lands outside goes to -1: nobody draws it, and the tests find it. lean: how far the top row is pushed to the right. */
  const draw = (rows: string[], left: number, top: number, inks: Inks, lean = 0) => rows.forEach((row, j) => [...row].forEach((c, i) => {
    if (!inks[c]) return
    const x = left + i + Math.round((lean * (rows.length - 1 - j)) / rows.length), y = top + j
    px[x >= 0 && x < w && y >= 0 && y < h ? y * w + x : -1] = inks[c]
  }))
  return { px, draw }
}

const flip = (rows: string[]) => rows.map((r) => [...r].reverse().join(""))
const REEDS = [[3, 5], [29, 4], [31, 7]]
/** One row less, at the belly. */
const squat = (rows: string[]) => { const k = Math.round(rows.length * 0.7); return [...rows.slice(0, k), ...rows.slice(k + 1)] }

/** The mini in its tank: W * H colours 0xRRGGBB, row by row. t counts from 0 at 8 a second. A state goes on for ever, a move is over when done. */
export function tank(mini: string[], move: Move, t: number, hurt: boolean, egg = false): { px: number[]; done: boolean } {
  const { px, draw } = canvas(W, DEEP, t, REEDS), wide = mini[0].length, high = mini.length, floor = DEEP - 1
  const room = ROOM[move] ?? 0, side = room ? (W - wide - 3 - room) >> 1 : (W - wide) >> 1, by = side + wide + 3 // by: where a sign begins, clear of a critter that leans
  let g = mini, x = side, up = 0, lean = 0, done = false
  /** There and back between the walls, from the middle on. */
  const stroll = (step: number, wall: number) => {
    const far = W - 2 * wall - wide, k = (step + (far >> 1)) % (2 * far)
    x = wall + (k < far ? k : 2 * far - k); if (k >= far) g = flip(g)
    return step >= 2 * far
  }
  const hop = [0, 2, 4, 5, 4, 2, 0, 0][t % 8]
  if (move === "idle" && egg) x += t % 48 < 24 || t % 48 > 27 ? 0 : t % 48 < 26 ? -1 : 1
  else if (move === "idle") { stroll(Math.floor(t / 6), 1); up = Math.max(0, Math.round(1 + Math.sin(t / 14) * 1.4)) }
  else if (move === "walk") { done = stroll(t, 0); if (t % 4 < 2) g = squat(g) }
  else if (move === "happy") { up = hop; done = t >= 24; if (t % 8 > 5) g = squat(g) }
  else if (move === "eat") { done = t >= 30; if (t % 6 > 2) g = squat(g) }
  else if (move === "attack") {
    x = (W - wide - 11) >> 1; done = t >= 20
    if (t % 20 < 5) { lean = -2; x--; g = squat(g) } else if (t % 20 < 9) { lean = 2; x += 4 }
  } else if (move === "waiting") up = [1, 2, 2, 1][t % 12] ?? 0
  else if (move === "stuck") lean = t % 8 < 4 ? -2 : 2
  else if (move === "thinking") lean = t % 32 < 16 ? -1 : 1
  else if (move === "Scout") lean = t % 16 < 8 ? 1 : 2
  else if (move === "Maker") lean = t % 8 < 4 ? -2 : 1
  else if (move === "Keeper") up = t % 8 < 4 ? 0 : 1
  up = Math.min(up, floor - high) // a tall one hops lower
  const top = floor - up - g.length
  draw(g, x, top, BODY, lean)
  if (hurt) draw(PLASTER, x + ((wide - 7) >> 1), top + Math.max(0, g.findIndex((r) => r[wide >> 1] !== ".") - 1), BODY) // on the forehead

  const head = Math.max(2, floor - high - 2), sign = (rows: string[], i: number, y: number) => draw(rows, by + i, y, SIGN)
  if (move === "waiting") sign(CALL, 0, head + (t % 12 < 4 ? 0 : 1))
  else if (move === "stuck") sign(ASK, 0, head + (t % 16 < 8 ? 0 : 1))
  else if (move === "thinking") for (let i = 0; i < 3 - (Math.floor(t / 4) % 3); i++) sign(DOT, i * 3, head + 2)
  else if (move === "sleep") for (const late of [0, 10]) { const rise = (t % 24) - late; if (rise >= 0 && rise < 14) sign(ZED, late / 2, 14 - rise) }
  else if (move === "Scout") sign(LENS, t % 16 < 8 ? (t % 16) >> 2 : 2 - ((t % 16) >> 3), floor - 10)
  else if (move === "Maker") {
    const down = t % 8 > 3
    sign(ANVIL, 0, floor - 5); sign(HAMMER, 1, floor - (down ? 10 : 14))
    if (down && t % 8 < 7) { sign(["c"], 0, floor - 7 - (t % 4)); sign(["c"], 10, floor - 6 - (t % 4)) }
  } else if (move === "Keeper") {
    const now = t % 24, line = Math.min(3, Math.floor(now / 5))
    sign(PAGE, 0, floor - 11)
    for (let i = 0; i < 4; i++) sign(["b".repeat(Math.max(0, Math.min(5, now - i * 5)))], 2, floor - 9 + i * 2)
    sign(PEN, 2 + (now % 5), floor - 13 + line * 2)
  } else if (move === "eat") {
    const bar = "cbb".repeat(Math.max(0, 3 - Math.floor(t / 8))), edge = "c".repeat(bar.length)
    if (bar) sign([edge + "c", bar + "c", bar + "c", edge + "c"], 0, floor - 4)
  } else if (move === "attack" && t % 20 > 5) {
    const at = x + wide + 2 + 2 * ((t % 20) - 6) + (t % 20 < 9 ? 0 : 4)
    if (at + 5 <= W) draw(STAR, at, floor - 8, SIGN)
  }
  return { px: [...px, ...Array(W).fill(INK.screen)], done }
}

/** A form as the live file has it. eyes: x, y, width, height and the colour of the lid of each. */
export type Critter = { art: string[]; mini: string[]; eyes: any[][]; stage: number }
const SIDE = 44 // of the art's frame
export const BROAD = SIDE + 1 // pixels of the detailed picture, from side to side
/** Lines of the detailed picture. */
export const lines = (stage: number) => [13, 13, 17, 20, 22, 23][stage]
const pool = (stage: number, t: number) => canvas(BROAD, 2 * lines(stage), t, [[2, 11], [4, 7], [41, 9]])

function shut(art: string[], eyes: any[][]) {
  const g = art.map((r) => [...r])
  for (const [x, y, w, h, lid = "a"] of eyes) for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) g[y + j][x + i] = j !== h >> 1 ? lid : lid === "c" ? "b" : "c"
  return g.map((r) => r.join(""))
}

/** The critter in full detail: BROAD * 2 * lines(stage) colours. */
export function portrait(c: Critter, move: "idle" | "happy", t: number): { px: number[]; done: boolean } {
  const { px, draw } = pool(c.stage, t), happy = move === "happy"
  let g = c.art, up = happy ? [0, 2, 4, 5, 4, 2, 0, 0][t % 8] : 0
  if (!happy && t % 30 === 26) g = shut(g, c.eyes)
  if (happy ? t % 8 > 5 : t % 8 > 3) { // squeezed
    const top = g.findIndex((r) => /[^.]/.test(r)), cut = top + Math.round((SIDE - top) * 0.62)
    g = [".".repeat(SIDE), ...g.slice(0, cut), ...g.slice(cut + 1)]
  }
  draw(g, 0, 2 * lines(c.stage) - 1 - SIDE - up, BODY)
  return { px, done: happy && t >= 24 }
}

const GLOW = Object.fromEntries(Object.keys(BODY).map((c) => [c, INK.text]))
/** One form turns into the next: both take turns as a glowing shape, twice a second, which is slow enough for people whom flashes can hurt.
 *  mini: in the tank; else in full detail, at the new form's height. The last picture, when done, is the first of "happy". */
export function evolve(from: Critter, to: Critter, t: number, mini: boolean): { px: number[]; done: boolean } {
  if (t >= 34) return { px: (mini ? tank(to.mini, "happy", 0, false) : portrait(to, "happy", 0)).px, done: true }
  const { px, draw } = mini ? canvas(W, DEEP, 0, REEDS) : pool(to.stage, 0)
  const c = t >= 6 && ((t - 6) >> 1) % 2 ? to : from, inks = t < 6 ? BODY : GLOW
  if (!mini) draw(c.art, 0, 2 * lines(to.stage) - 1 - SIDE, inks)
  else draw(c.mini, (W - c.mini[0].length) >> 1, DEEP - 1 - c.mini.length, inks)
  return { px: mini ? [...px, ...Array(W).fill(INK.screen)] : px, done: false }
}
