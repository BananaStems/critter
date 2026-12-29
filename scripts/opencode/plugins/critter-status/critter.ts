// Draws the critter in its tank and moves it. No imports, so it can be tested and drawn outside OpenCode.
/** Every colour of critter's own part of the chat, as in the launcher (scripts/dash/ui.py). track: the empty part of a bar. */
export const INK = { screen: 0x1c1c1c, text: 0xafd7af, frame: 0x5f875f, quiet: 0x87af87, track: 0x444444, warn: 0xd75f5f, body: 0x87af87, shade: 0x5f875f, outline: 0x121212, light: 0xd7d7af }
export const W = 35 // pixels from side to side, two rows make one line. The widest critter has 33
const LEAST = [11, 11, 14, 16, 17, 19], MOST = [14, 14, 17, 22, 24, 25] // lines of the tank for each stage: what the highest critter needs, and what looks best
/** Lines of the tank with this many free. */
export const lines = (stage: number, free: number) => Math.max(LEAST[stage], Math.min(MOST[stage], free))
export const FPS = 12
export type State = "waiting" | "stuck" | "Scout" | "Maker" | "Keeper" | "thinking" | "sleep" | "idle"
/** ready: it can evolve. special: the trick that only this critter has. happy, eat and special are over after a while. */
export type Move = State | "ready" | "hatching" | "special" | "happy" | "eat"
export const HATCH = 4 // seconds until the egg has all its cracks
/** A form as the live file has it. eyes: x, y, width, height and the colour of the lid of each. */
export type Critter = { name: string; art: string[]; eyes: any[][]; stage: number }

type Grid = string[][]
type Box = [number, number, number, number]
/** A part of a drawing that moves by itself. Its box, x and y of two corners; the side of its joint: left, right, top or bottom, none when it floats. */
type Part = [Box, ("l" | "r" | "t" | "b")?]
/** ears: the parts that follow each move a little late. pupil: the box in which the eye's pupil can slide. */
type Rig = { parts: Record<string, Part>; ears?: string[]; wings?: string[]; pupil?: Box; books?: boolean; trick?: string }
/** trick: how many seconds its own trick has gone on. out: it may leave the tank. */
type Pose = { x: number; up: number; sy: number; shut: number; look: number; face: number; power: number; parts: Record<string, [number, number]>; trick?: number; out?: boolean }
type Put = (x: number, y: number, c: number, k?: number) => void
/** A drawing made ready: its middle, left edge, size, lighter and darker edges, the rows that can go when it crouches, and its shape as distances to its outline for each height of the tank. */
type Form = Critter & { rig: Rig; mid: number; left: number; high: number; wide: number; lit: Grid; seams: number[]; shape: Record<number, number[]> }

const SOIL = 4, FRONT = 2 // rows of soil, and of those in front of the critter: its black outline is lost in dark air, so feet on the far edge would seem to float
const TAU = Math.PI * 2, clamp = (n: number, a: number, b: number) => Math.max(a, Math.min(b, n)), sin = (t: number, hz: number, ph = 0) => Math.sin(TAU * (t * hz + ph))
const ease = (k: number) => (k = clamp(k, 0, 1), k * k * (3 - 2 * k)), out = (k: number) => 1 - (1 - clamp(k, 0, 1)) ** 3, into = (k: number) => clamp(k, 0, 1) ** 3
const back = (k: number) => { k = clamp(k, 0, 1) - 1; return 1 + 2.7 * k ** 3 + 1.7 * k * k }
const spring = (t: number, hz = 3, die = 5) => (t < 0 ? 0 : Math.exp(-die * t) * Math.sin(TAU * hz * t))
/** Keyframes [time, value, ease?]: anticipation and overshoot are written out here. */
type Key = [number, number, ((k: number) => number)?]
const key = (t: number, ...ks: Key[]): number => { if (t <= ks[0][0]) return ks[0][1]; for (let i = 1; i < ks.length; i++) if (t < ks[i][0]) { const [a, v] = ks[i - 1], [b, w, e = ease] = ks[i]; return v + (w - v) * e((t - a) / (b - a)) } return ks[ks.length - 1][1] }
const hash = (a: number, b = 0) => { let h = (a * 374761393 + b * 668265263) | 0; h = Math.imul(h ^ (h >>> 13), 1274126177); h = Math.imul(h ^ (h >>> 15), 0x85ebca6b); return ((h ^ (h >>> 16)) >>> 0) / 4294967296 }
const mix = (a: number, b: number, k: number) => { k = clamp(k, 0, 1); const f = (s: number) => Math.round(((a >> s) & 255) + (((b >> s) & 255) - ((a >> s) & 255)) * k); return (f(16) << 16) | (f(8) << 8) | f(0) }

const PAINT: Record<string, number> = { A: 0xaed2a8, a: INK.body, b: INK.shade, B: 0x4a6d4c, c: INK.outline, w: INK.light, W: 0xf3f1d2, v: 0xb3b088, r: INK.text }
const GLOW = 0xd9f5cf

/* ---------- the parts of each critter, in its 44 x 44 drawing in cast.json. A part inside another one stands before it. ---------- */
export const RIGS: Record<string, Rig> = {
  Egg: { parts: {} },
  Nib: { parts: { leafL: [[16, 30, 22, 34], "b"], leafR: [[23, 30, 28, 34], "b"], tail: [[12, 39, 17, 43], "r"] } , ears: ["leafL", "leafR"] },
  Periscrawl: { parts: { scope: [[17, 22, 24, 26], "b"], fin: [[11, 24, 17, 31], "r"], arm: [[22, 36, 29, 38], "l"], head: [[10, 18, 31, 35], "b"] }, ears: ["fin"], pupil: [24, 29, 28, 33] },
  Borer: { parts: { drill: [[24, 25, 35, 37], "l"], head: [[13, 22, 36, 36], "b"], tail: [[11, 37, 15, 41], "r"] }, ears: ["tail"] },
  Bookworm: { parts: { earL: [[12, 22, 18, 28], "b"], earR: [[24, 22, 29, 28], "b"], head: [[11, 18, 29, 35], "b"], tail: [[11, 40, 15, 43], "r"] }, ears: ["earL", "earR"] },
  Farseer: { parts: { finL: [[7, 21, 15, 34], "r"], finR: [[29, 21, 37, 34], "l"], head: [[5, 14, 39, 35], "b"] }, ears: ["finL", "finR"] },
  Pathwright: { parts: { lamp: [[28, 21, 36, 29], "t"], tail: [[7, 35, 13, 43], "r"], head: [[14, 16, 28, 28], "b"] }, ears: ["tail"] },
  Mapmoth: { parts: { feelL: [[16, 18, 20, 24], "b"], feelR: [[24, 18, 28, 24], "b"], wingL: [[6, 17, 18, 34], "r"], wingR: [[26, 17, 38, 34], "l"], hemL: [[8, 35, 18, 43], "r"], hemR: [[26, 35, 36, 43], "l"] }, ears: ["feelL", "feelR"], wings: ["wingL", "wingR", "hemL", "hemR"] },
  Anvilhorn: { parts: { head: [[17, 19, 38, 40], "l"], tail: [[7, 31, 12, 36], "r"] }, ears: ["tail"] },
  Runesmith: { parts: { hammer: [[24, 17, 36, 41], "l"], armL: [[8, 28, 15, 41], "t"], head: [[14, 17, 23, 27], "b"] }, ears: [] },
  Vaultback: { parts: { head: [[25, 23, 36, 38], "l"] }, ears: [] },
  Omenwing: { parts: { earL: [[13, 13, 18, 19], "b"], earR: [[26, 13, 31, 19], "b"], wingL: [[4, 14, 15, 38], "r"], wingR: [[29, 14, 40, 38], "l"] }, ears: ["earL", "earR"], wings: ["wingL", "wingR"] },
  Forgehulk: { parts: { head: [[17, 15, 28, 25], "b"], armL: [[5, 22, 15, 43], "t"], armR: [[29, 22, 39, 43], "t"] }, ears: [] },
  Archivore: { parts: { b1: [[6, 16, 14, 26]], b2: [[30, 16, 38, 26]], b3: [[5, 28, 12, 36]], b4: [[32, 28, 39, 36]], head: [[14, 11, 29, 26], "b"] }, ears: [], books: true },
  Tricrown: { parts: { headL: [[4, 17, 16, 31], "b"], headR: [[28, 18, 40, 31], "b"], headM: [[17, 11, 27, 32], "b"], tail: [[4, 34, 12, 42], "r"] }, ears: ["tail"] },
  Panoptyr: { parts: { wingL: [[4, 10, 14, 31], "r"], wingR: [[30, 10, 40, 31], "l"], tail: [[30, 33, 37, 40], "b"] }, ears: ["tail"], wings: ["wingL", "wingR"], pupil: [18, 20, 26, 24] },
  Worldwright: { parts: { hornL: [[9, 12, 14, 20], "r"], hornR: [[26, 12, 30, 19], "l"], sword: [[31, 9, 40, 34], "b"], armL: [[5, 20, 14, 37], "r"], head: [[15, 12, 25, 23], "b"] }, ears: ["hornL", "hornR"] },
  Eonwyrm: { parts: { mane: [[4, 9, 19, 29], "r"], crest: [[20, 9, 28, 17], "b"], tail: [[5, 31, 12, 38], "r"], head: [[25, 12, 39, 25], "l"] }, ears: ["mane", "tail", "crest"] },
  Crackpot: { parts: { flower: [[17, 27, 22, 30], "b"], footL: [[17, 42, 20, 43], "t"], footR: [[23, 42, 26, 43], "t"] }, ears: ["flower"], trick: "Nib" },
  Crockatoo: { parts: { head: [[13, 22, 31, 30], "b"] }, ears: ["head"], trick: "Bookworm" },
  Troweasel: { parts: { tail: [[13, 22, 20, 38], "r"], head: [[21, 23, 31, 33], "b"] }, ears: ["tail"], trick: "Borer" },
  Slabrador: { parts: { earL: [[12, 27, 15, 35], "r"], earR: [[29, 28, 32, 35], "l"], feet: [[16, 40, 28, 43], "t"] }, ears: ["earL", "earR"], trick: "Nib" },
  Tadpoleon: { parts: { hat: [[15, 27, 29, 32], "b"], tail: [[15, 37, 17, 41], "r"] }, ears: ["hat"], trick: "Nib" },
  Leggend: { parts: { head: [[15, 22, 28, 33], "b"] }, ears: [], trick: "Bookworm" },
  Oarsome: { parts: { tail: [[11, 22, 22, 38], "r"], head: [[23, 26, 32, 34], "b"] }, ears: ["tail"], trick: "Eonwyrm" },
  Chinflate: { parts: { hat: [[17, 22, 26, 24], "b"] }, ears: [], trick: "Farseer" },
  Burrglar: { parts: { hook: [[20, 27, 26, 30], "b"], feet: [[18, 41, 25, 43], "t"] }, ears: ["hook"], trick: "Borer" },
  Curlious: { parts: { curl: [[17, 22, 26, 29], "b"], leafL: [[11, 32, 17, 39], "r"], leafR: [[26, 32, 32, 39], "l"] }, ears: ["curl"], trick: "Nib" },
  Chompost: { parts: { hook: [[20, 22, 26, 25], "b"], head: [[14, 22, 29, 33], "b"] }, ears: ["hook"], trick: "Anvilhorn" },
  Capcorn: { parts: { cap: [[13, 22, 30, 31], "b"] }, ears: ["cap"], trick: "Nib" },
  Lintenna: { parts: { aerial: [[16, 27, 25, 31], "b"] }, ears: ["aerial"], trick: "Farseer" },
  Earwaves: { parts: { aerialL: [[11, 22, 19, 28], "b"], aerialR: [[22, 22, 32, 28], "b"], tail: [[28, 28, 32, 37], "b"], feet: [[11, 40, 30, 43], "t"] }, ears: ["aerialL", "aerialR", "tail"], trick: "Nib" },
  Socketooth: { parts: { head: [[12, 22, 27, 32], "b"], tail: [[28, 27, 32, 41], "b"] }, ears: ["tail"], trick: "Bookworm" },
  Spoolish: { parts: { end: [[25, 22, 32, 26], "b"], feet: [[14, 41, 28, 43], "t"] }, ears: ["end"], trick: "Nib" },
  Snaggicle: { parts: { earL: [[16, 27, 19, 30], "b"], earR: [[22, 27, 25, 30], "b"], tail: [[25, 37, 28, 42], "l"] }, ears: ["earL", "earR", "tail"], trick: "Nib" },
  Huskid: { parts: { skis: [[11, 40, 32, 43], "t"], head: [[18, 22, 29, 34], "b"], tail: [[11, 29, 17, 36], "r"] }, ears: ["tail"], trick: "Borer" },
  Gnawthern: { parts: { head: [[12, 22, 28, 34], "b"], tail: [[11, 35, 14, 40], "r"] }, ears: ["tail"], trick: "Eonwyrm" },
  Furlough: { parts: { end: [[24, 36, 32, 42], "t"], head: [[12, 22, 32, 35], "b"] }, ears: ["end"], trick: "Bookworm" },
  Waxident: { parts: { flame: [[19, 27, 25, 31], "b"], drip: [[24, 38, 26, 40], "t"] }, ears: ["flame"], trick: "Nib" },
  Strikitten: { parts: { tail: [[11, 22, 17, 34], "b"], ear: [[29, 25, 31, 27], "b"], head: [[22, 25, 32, 35], "b"] }, ears: ["tail"], trick: "Eonwyrm" },
  Charcolt: { parts: { flame: [[11, 26, 15, 30], "b"], head: [[16, 22, 32, 31], "b"], tail: [[11, 35, 13, 39], "r"] }, ears: ["flame", "tail"], trick: "Borer" },
  Dimbell: { parts: { tail: [[12, 22, 29, 28], "b"] }, ears: ["tail"], trick: "Nib" },
  Peepsqueak: { parts: { tuftL: [[16, 27, 21, 30], "b"], tuftR: [[23, 27, 28, 30], "b"] }, ears: ["tuftL", "tuftR"], trick: "Farseer" },
  Flapjacket: { parts: { wingL: [[12, 24, 16, 40], "r"], wingR: [[28, 24, 32, 40], "l"], head: [[17, 22, 27, 33], "b"] }, ears: ["wingL", "wingR"], trick: "Farseer" },
  Octoknees: { parts: { legsL: [[11, 22, 15, 43], "r"], legsR: [[28, 22, 32, 43], "l"], head: [[17, 27, 26, 37], "b"] }, ears: ["head"], trick: "Farseer" },
  Mewnlight: { parts: { tail: [[23, 22, 32, 43], "l"], head: [[12, 26, 22, 34], "b"] }, ears: ["tail"], trick: "Bookworm" },
  Shovole: { parts: { head: [[12, 18, 35, 27], "b"], pawL: [[9, 28, 17, 40], "r"], pawR: [[27, 29, 35, 41], "l"] }, ears: ["pawL", "pawR"], trick: "Borer" },
  Archenemu: { parts: { head: [[23, 17, 35, 29], "b"], arch: [[9, 17, 23, 29], "b"], tail: [[9, 31, 12, 37], "r"] }, ears: ["arch", "tail"], trick: "Bookworm" },
  Cairnivore: { parts: { head: [[10, 17, 27, 32], "b"], tail: [[29, 25, 34, 33], "b"] }, ears: ["tail"], trick: "Bookworm" },
  Cowlonnade: { parts: { head: [[19, 18, 35, 35], "l"], tail: [[9, 26, 11, 36], "t"] }, ears: ["tail"], trick: "Nib" },
  Turtile: { parts: { head: [[9, 21, 18, 31], "b"], tail: [[33, 36, 35, 40], "l"] }, ears: ["tail"], trick: "Bookworm" },
  Jaraffe: { parts: { head: [[17, 17, 30, 28], "b"] }, ears: [], trick: "Bookworm" },
  Neckretary: { parts: { tail: [[9, 30, 13, 37], "r"], head: [[15, 17, 35, 27], "b"] }, ears: ["tail"], trick: "Eonwyrm" },
  Speedreed: { parts: { rushL: [[11, 19, 16, 29], "b"], rushR: [[17, 17, 22, 28], "b"], head: [[24, 24, 35, 36], "l"] }, ears: ["rushL", "rushR"], trick: "Borer" },
  Gillarious: { parts: { gillsL: [[9, 18, 15, 34], "r"], gillsR: [[29, 18, 35, 34], "l"], tail: [[29, 32, 35, 40], "l"], head: [[9, 18, 35, 32], "b"] }, ears: ["gillsL", "gillsR", "tail"], trick: "Nib" },
  Scooperior: { parts: { jaw: [[30, 22, 35, 36], "l"], head: [[9, 17, 35, 36], "b"] }, ears: ["jaw"], trick: "Bookworm" },
  Twiglodyte: { parts: { sticks: [[9, 17, 35, 27], "b"] }, ears: ["sticks"], trick: "Nib" },
  Amfilebian: { parts: { head: [[12, 17, 31, 28], "b"] }, ears: [], trick: "Bookworm" },
  Thistledo: { parts: { head: [[9, 18, 31, 35], "b"], earL: [[14, 18, 18, 21], "b"], earR: [[22, 18, 26, 21], "b"], tail: [[27, 34, 34, 42], "b"] }, ears: ["earL", "earR", "tail"], trick: "Nib" },
  Lanceolot: { parts: { head: [[16, 18, 35, 29], "b"], tail: [[9, 26, 16, 32], "b"] }, ears: ["tail"], trick: "Borer" },
  Dandeliar: { parts: { head: [[11, 17, 33, 36], "b"], globe: [[18, 17, 26, 25], "b"], leafL: [[11, 27, 16, 38], "r"], leafR: [[28, 27, 33, 38], "l"] }, ears: ["globe", "leafL", "leafR"], trick: "Nib" },
  Knockwood: { parts: { head: [[9, 18, 35, 37], "b"], tail: [[9, 18, 14, 22], "b"] }, ears: ["tail"], trick: "Borer" },
  Hedgemony: { parts: { towerL: [[9, 22, 18, 28], "b"], towerR: [[25, 18, 34, 28], "b"], flag: [[28, 18, 34, 22], "b"] }, ears: ["towerL", "towerR"], trick: "Nib" },
  Podpourri: { parts: { head: [[23, 17, 35, 27], "b"], podTop: [[10, 17, 22, 27], "b"] }, ears: ["podTop"], trick: "Bookworm" },
  Poochabola: { parts: { dish: [[24, 17, 35, 29], "l"], head: [[9, 17, 35, 34], "b"], tail: [[9, 35, 13, 42], "r"] }, ears: ["dish", "tail"], trick: "Eonwyrm" },
  Boltail: { parts: { tail: [[9, 17, 17, 28], "b"], head: [[21, 17, 34, 30], "l"] }, ears: ["tail"], trick: "Borer" },
  Trunktable: { parts: { horn: [[23, 17, 35, 35], "b"], head: [[9, 17, 35, 35], "b"] }, ears: ["horn"], trick: "Nib" },
  Boingbok: { parts: { earL: [[17, 23, 21, 26], "r"], head: [[22, 17, 35, 33], "l"], tail: [[9, 19, 13, 26], "b"] }, ears: ["tail"], trick: "Mapmoth" },
  Grizzlever: { parts: { lever: [[30, 19, 35, 35], "l"], armL: [[9, 27, 14, 39], "r"], head: [[12, 17, 27, 29], "b"] }, ears: ["lever"], trick: "Nib" },
  Tellywag: { parts: { aerial: [[17, 17, 25, 19], "b"], head: [[9, 17, 34, 31], "b"], tail: [[29, 34, 35, 39], "b"] }, ears: ["aerial", "tail"], trick: "Bookworm" },
  Earmuffin: { parts: { earL: [[12, 17, 21, 28], "b"], earR: [[23, 17, 32, 28], "b"], head: [[12, 17, 32, 37], "b"] }, ears: ["earL", "earR"], trick: "Mapmoth" },
  Elkcavator: { parts: { antlers: [[14, 17, 35, 24], "b"], head: [[14, 17, 35, 43], "l"], tail: [[9, 27, 11, 32], "r"] }, ears: ["antlers", "tail"], trick: "Borer" },
  Curtailor: { parts: { tail: [[10, 17, 20, 41], "r"], head: [[24, 17, 35, 30], "b"] }, ears: ["tail"], trick: "Eonwyrm" },
  Tusktonic: { parts: { head: [[21, 17, 34, 42], "l"], tail: [[9, 29, 11, 36], "r"] }, ears: ["tail"], trick: "Borer" },
  Anoyak: { parts: { head: [[19, 17, 34, 43], "l"], tail: [[9, 24, 11, 33], "r"] }, ears: ["tail"], trick: "Vaultback" },
  Nightcub: { parts: { cap: [[26, 17, 34, 32], "l"], head: [[11, 17, 34, 34], "b"] }, ears: ["cap"], trick: "Nib" },
  Quifflare: { parts: { head: [[13, 17, 31, 32], "b"] }, ears: [], trick: "Mapmoth" },
  Impalava: { parts: { horns: [[10, 17, 24, 27], "r"], head: [[22, 19, 34, 28], "b"], tail: [[10, 27, 14, 34], "b"] }, ears: ["horns", "tail"], trick: "Mapmoth" },
  Finchandle: { parts: { tail: [[9, 17, 24, 34], "b"], head: [[24, 26, 35, 33], "b"] }, ears: ["tail"], trick: "Eonwyrm" },
  Huffalo: { parts: { head: [[23, 17, 35, 36], "b"], tail: [[9, 20, 12, 24], "b"] }, ears: ["tail"], trick: "Bookworm" },
  Chimneigh: { parts: { head: [[21, 18, 35, 29], "b"], chimney: [[12, 17, 21, 28], "b"] }, ears: ["chimney"], trick: "Nib" },
  Brazhen: { parts: { head: [[21, 17, 33, 29], "b"], tail: [[10, 17, 20, 25], "b"] }, ears: ["tail"], trick: "Bookworm" },
  Owltitude: { parts: { head: [[9, 17, 35, 33], "b"], tuftL: [[9, 17, 14, 20], "b"], tuftR: [[21, 17, 26, 20], "b"] }, ears: ["tuftL", "tuftR"], trick: "Bookworm" },
  Snoutdoors: { parts: { head: [[19, 17, 34, 43], "l"], tail: [[9, 28, 12, 41], "r"], snout: [[28, 35, 34, 43], "t"] }, ears: ["tail", "snout"], trick: "Eonwyrm" },
  Supernosa: { parts: { head: [[9, 17, 35, 40], "b"], tuftL: [[11, 17, 15, 20], "b"], tuftR: [[21, 17, 25, 20], "b"] }, ears: ["tuftL", "tuftR"], trick: "Borer" },
  Praycision: { parts: { head: [[13, 17, 31, 29], "b"] }, ears: [], trick: "Borer" },
  Luminossum: { parts: { head: [[9, 27, 24, 40], "r"], lamps: [[13, 21, 31, 27], "t"] }, ears: ["lamps"], trick: "Nib" },
  Conefused: { parts: { head: [[10, 18, 34, 41], "b"] }, ears: [], trick: "Bookworm" },
  Sphinxtinct: { parts: { head: [[7, 14, 30, 29], "b"], tail: [[33, 31, 36, 42], "b"] }, ears: ["tail"], trick: "Bookworm" },
  Triceratopple: { parts: { head: [[8, 14, 38, 36], "b"], tail: [[6, 29, 10, 38], "r"] }, ears: ["tail"], trick: "Eonwyrm" },
  Amphorilla: { parts: { head: [[6, 14, 38, 28], "b"], armL: [[6, 29, 12, 43], "t"], armR: [[32, 29, 38, 43], "t"] }, ears: ["armL", "armR"], trick: "Forgehulk" },
  Totemperament: { parts: { head: [[6, 14, 38, 22], "b"] }, ears: [], trick: "Bookworm" },
  Stiltimate: { parts: { head: [[6, 14, 38, 33], "b"] }, ears: [], trick: "Bookworm" },
  Floodgator: { parts: { head: [[8, 14, 37, 33], "b"] }, ears: [], trick: "Borer" },
  Hippopetal: { parts: { head: [[6, 15, 38, 40], "b"] }, ears: [], trick: "Bookworm" },
  Newtopia: { parts: { tail: [[6, 25, 12, 34], "b"], head: [[26, 23, 38, 34], "b"] }, ears: ["tail"], trick: "Eonwyrm" },
  Cobramble: { parts: { tail: [[34, 32, 38, 38], "b"], head: [[6, 15, 38, 34], "b"] }, ears: ["tail"], trick: "Bookworm" },
  Rootabear: { parts: { head: [[14, 15, 30, 31], "b"], armL: [[6, 24, 13, 36], "t"], armR: [[31, 24, 38, 36], "t"] }, ears: ["armL", "armR"], trick: "Forgehulk" },
  Porcupineapple: { parts: { crown: [[6, 14, 36, 23], "b"], head: [[6, 14, 36, 36], "b"] }, ears: ["crown"], trick: "Nib" },
  Flytrapeze: { parts: { trapLow: [[13, 25, 37, 32], "t"], head: [[13, 14, 37, 34], "b"], tail: [[6, 26, 11, 37], "b"] }, ears: ["trapLow", "tail"], trick: "Borer" },
  Satellama: { parts: { head: [[17, 14, 27, 27], "b"], panelL: [[6, 21, 16, 35], "r"], panelR: [[28, 21, 38, 35], "l"] }, ears: ["panelL", "panelR"], trick: "Farseer" },
  Turbullent: { parts: { blades: [[15, 14, 29, 24], "b"], head: [[6, 14, 38, 40], "b"] }, ears: ["blades"], trick: "Nib" },
  Jukeboxer: { parts: { head: [[10, 14, 34, 28], "b"], earL: [[10, 14, 15, 23], "t"], earR: [[29, 14, 34, 23], "t"] }, ears: ["earL", "earR"], trick: "Nib" },
  Ferrocious: { parts: { magnet: [[27, 14, 38, 24], "b"], tail: [[6, 25, 9, 34], "r"], head: [[22, 14, 38, 36], "l"] }, ears: ["magnet", "tail"], trick: "Borer" },
  Vaneglory: { parts: { head: [[22, 16, 38, 31], "l"], vane: [[6, 14, 21, 23], "b"], tail: [[6, 30, 11, 41], "r"] }, ears: ["vane", "tail"], trick: "Nib" },
  Avalynx: { parts: { fir: [[8, 14, 17, 21], "b"] }, ears: ["fir"], trick: "Nib" },
  Fridgeon: { parts: { tail: [[6, 32, 8, 42], "r"], head: [[17, 14, 34, 21], "b"] }, ears: ["tail"], trick: "Bookworm" },
  Cerbrrrus: { parts: { head: [[16, 14, 28, 24], "b"], headL: [[6, 19, 15, 28], "b"], headR: [[29, 19, 38, 28], "b"] }, ears: ["headL", "headR"], trick: "Tricrown" },
  Flamingone: { parts: { head: [[17, 14, 29, 26], "b"], wingL: [[6, 14, 16, 34], "r"], wingR: [[31, 14, 38, 34], "l"] }, ears: ["wingL", "wingR", "head"], trick: "Omenwing" },
  Smeltdown: { parts: { head: [[26, 21, 38, 36], "l"], tail: [[6, 26, 8, 32], "r"] }, ears: ["tail"], trick: "Vaultback" },
  Badgerbecue: { parts: { head: [[6, 14, 32, 28], "b"], tongs: [[33, 17, 37, 33], "b"] }, ears: ["tongs", "head"], trick: "Nib" },
  Anacandle: { parts: { head: [[22, 14, 38, 22], "b"], tail: [[34, 32, 38, 40], "l"] }, ears: ["tail"], trick: "Eonwyrm" },
  Eclipride: { parts: { head: [[7, 14, 37, 33], "b"], tail: [[32, 34, 37, 42], "b"] }, ears: ["tail"], trick: "Bookworm" },
  Mothership: { parts: { head: [[16, 14, 28, 31], "b"], wingL: [[6, 14, 15, 43], "r"], wingR: [[29, 14, 38, 43], "l"] }, ears: ["wingL", "wingR", "head"], trick: "Omenwing" },
  Beaconine: { parts: { head: [[8, 14, 36, 38], "b"], tail: [[32, 33, 36, 42], "l"] }, ears: ["tail"], trick: "Bookworm" },
  Constellephant: { parts: { head: [[16, 14, 38, 32], "b"], tail: [[6, 26, 8, 35], "t"] }, ears: ["tail"], trick: "Eonwyrm" },
  Pterracotta: { parts: { wingL: [[6, 20, 16, 37], "r"], wingR: [[33, 20, 38, 37], "l"], head: [[6, 11, 36, 20], "b"] }, ears: ["wingL", "wingR"] },
  Minotower: { parts: { armL: [[7, 25, 12, 42], "r"], armR: [[32, 25, 37, 42], "l"], head: [[6, 11, 38, 23], "b"], door: [[19, 32, 25, 38], "l"] }, ears: ["armL", "armR", "head"] },
  Sarcophagoose: { parts: { head: [[11, 11, 37, 19], "b"], end: [[6, 32, 10, 38], "r"] }, ears: ["end"] },
  Nessenger: { parts: { head: [[23, 11, 38, 22], "b"] }, ears: [] },
  Axolotlas: { parts: { globe: [[23, 12, 37, 26], "b"], head: [[6, 11, 38, 30], "b"] }, ears: [] },
  Marshmellow: { parts: { bird: [[32, 19, 38, 25], "b"], head: [[10, 11, 29, 32], "b"] }, ears: ["bird"] },
  Werewillow: { parts: { head: [[13, 11, 31, 27], "b"], l: [[6, 31, 14, 42], "t"], r: [[29, 31, 38, 42], "t"] }, ears: ["l", "r"] },
  Eightcorn: { parts: { hammer: [[6, 11, 12, 27], "r"], acorn: [[32, 11, 38, 28], "l"], curl: [[6, 33, 12, 40], "r"], brush: [[33, 29, 38, 39], "l"], head: [[13, 11, 31, 21], "b"] }, ears: ["hammer", "acorn", "curl", "brush"] },
  Unicornucopia: { parts: { head: [[6, 11, 38, 33], "b"], tail: [[34, 32, 38, 42], "l"] }, ears: ["tail"] },
  Ampparition: { parts: { head: [[6, 11, 38, 26], "b"], plug: [[31, 28, 38, 39], "b"], wave: [[30, 13, 38, 20], "l"] }, ears: ["wave", "plug"] },
  Dynamoose: { parts: { head: [[6, 11, 38, 34], "b"] }, ears: [] },
  Cyclopedia: { parts: { head: [[10, 11, 30, 31], "b"], card: [[31, 13, 38, 29], "b"] }, ears: ["card"] },
  Aurorca: { parts: { head: [[11, 12, 38, 23], "b"], ribbonL: [[6, 20, 13, 32], "b"], ribbonR: [[32, 26, 38, 34], "b"] }, ears: ["ribbonL", "ribbonR"] },
  Abdominable: { parts: { head: [[14, 11, 30, 23], "b"], fistL: [[6, 11, 13, 24], "b"], fistR: [[31, 11, 38, 24], "b"] }, ears: ["fistL", "fistR"] },
  Glacierge: { parts: { head: [[13, 11, 26, 24], "b"], lamp: [[29, 22, 37, 33], "t"] }, ears: ["lamp"] },
  Pegasizzle: { parts: { head: [[20, 11, 37, 25], "b"], wing: [[6, 11, 18, 30], "r"], tail: [[6, 31, 12, 39], "r"] }, ears: ["wing", "tail"] },
  Griffinferno: { parts: { head: [[13, 11, 31, 23], "b"], wingl: [[6, 11, 13, 33], "r"], wingr: [[31, 11, 38, 30], "l"], tail: [[33, 31, 38, 42], "b"] }, ears: ["wingl", "wingr", "tail"] },
  Phoenest: { parts: { head: [[16, 11, 29, 24], "b"], wingl: [[6, 13, 13, 32], "r"], wingr: [[31, 13, 38, 32], "l"] }, ears: ["wingl", "wingr"] },
  Cometaur: { parts: { head: [[18, 11, 34, 22], "b"], tail: [[6, 11, 17, 25], "b"] }, ears: ["tail"] },
  Knightmare: { parts: { head: [[6, 11, 33, 23], "b"], tail: [[35, 26, 38, 41], "l"] }, ears: ["tail"] },
  Gargoyal: { parts: { head: [[14, 11, 30, 27], "b"], earL: [[10, 16, 14, 22], "r"], earR: [[30, 16, 34, 22], "l"] }, ears: ["earL", "earR"] },
  Vigilens: { parts: { head: [[6, 11, 35, 25], "b"], eyepiece: [[6, 13, 19, 21], "r"], cloak: [[7, 31, 36, 41], "t"] }, ears: ["eyepiece"] },
  Mendurance: { parts: { arm: [[6, 15, 14, 33], "b"], flag: [[21, 11, 28, 16], "b"], scaffold: [[27, 17, 38, 43], "b"] }, ears: ["arm", "flag"] },
  Eternitree: { parts: { crown: [[6, 11, 27, 19], "b"], shelfR: [[27, 14, 38, 23], "l"], shelfL: [[29, 24, 38, 33], "l"], stick: [[6, 24, 13, 43], "b"] }, ears: ["crown", "shelfR", "shelfL"] },
  Abdicape: { parts: { head: [[16, 11, 28, 21], "b"], gloveL: [[6, 20, 13, 28], "r"], gloveR: [[30, 15, 38, 24], "l"], hem: [[10, 38, 34, 43], "t"] }, ears: ["gloveL", "gloveR"] },
  Heirloomer: { parts: { earL: [[6, 11, 14, 14], "b"], earR: [[32, 12, 38, 15], "b"], head: [[6, 11, 38, 26], "b"] }, ears: ["earL", "earR"] },
  Armbition: { parts: { armsL: [[6, 12, 14, 39], "r"], armsR: [[28, 12, 38, 39], "l"], armTop: [[17, 12, 26, 24], "b"] }, ears: ["armsL", "armsR", "armTop"] },
  Mixtaken: { parts: { head: [[15, 12, 35, 28], "b"], wing: [[6, 17, 14, 31], "r"], flipper: [[32, 23, 38, 35], "l"] }, ears: ["wing", "flipper"] },
  Ouroboring: { parts: { head: [[6, 11, 37, 23], "b"] }, ears: [] },
  Eggsit: { parts: { door: [[23, 25, 35, 41], "t"], head: [[8, 11, 35, 37], "b"], feet: [[9, 39, 28, 43], "t"] }, ears: ["door"] },
}

const rigOf = (name: string): Rig => RIGS[name] ?? RIGS.Egg // one that is not known moves as a whole

/* ---------- drawing ---------- */
/** The Egg's cracks, x and y in its drawing, in the order in which they come: from its zigzag band up and down. */
const CRACKS = [[21, 37], [22, 36], [23, 35], [21, 39], [23, 34], [22, 40], [24, 33], [22, 41], [24, 32], [21, 36], [21, 42], [22, 34], [21, 33], [22, 39]]
const cracked = (t: number) => clamp(Math.floor((t / HATCH) * CRACKS.length), 0, CRACKS.length)
const PLASTER = [".ccccc.", "cwwcwwc", ".ccccc."]
const PAD = 12, N = 44 + 2 * PAD
/** Light from above: brighter upper edges, deeper lower ones. Travels with the parts, as it is painted on the drawing itself. */
function lit(art: string[]): Grid {
  const at = (x: number, y: number) => art[y]?.[x] ?? "."
  const g = Array.from({ length: N }, () => Array(N).fill("."))
  for (let y = 0; y < 44; y++) for (let x = 0; x < 44; x++) {
    const c = at(x, y); if (c === ".") continue
    const up = at(x, y - 1), up2 = at(x, y - 2), left = at(x - 1, y), down = at(x, y + 1)
    const rim = up === "c" && (up2 === "." || (left === "c" && at(x - 2, y) === "."))
    g[y + PAD][x + PAD] = c === "a" && rim ? "A" : c === "b" && down === "c" && (at(x, y + 2) === "." || y > 40) ? "B" : c === "w" && rim ? "W" : c === "w" && down === "c" && at(x, y + 2) === "." ? "v" : c
  }
  return g
}
/** A part moves as one piece, by whole pixels: bent or scaled, pixel art looks skewed. Where it leaves its joint, the row or column there is repeated. */
function moved(g: Grid, [box, joint]: Part, by: [number, number]): Grid {
  const [dx, dy] = by.map(Math.round), [x0, y0, x1, y1] = box.map((n) => n + PAD), n = g.map((r) => r.slice())
  if (!dx && !dy) return g
  for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) {
    const gap = joint === "b" ? y > y1 + dy : joint === "t" ? y < y0 + dy : joint === "l" ? x < x0 + dx : joint === "r" && x > x1 + dx
    n[y][x] = gap ? g[joint === "b" ? y1 : joint === "t" ? y0 : y][joint === "l" ? x0 : joint === "r" ? x1 : x] : "."
  }
  for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) if (g[y][x] !== "." && n[y + dy]?.[x + dx]) n[y + dy][x + dx] = g[y][x]
  return n
}
function shut(g: Grid, eyes: any[][]): Grid {
  const n = g.map((r) => r.slice())
  for (const [x, y, w, h, lid = "a"] of eyes) for (let j = 0; j < h; j++) for (let i = 0; i < w; i++) n[y + j + PAD][x + i + PAD] = j !== h >> 1 || lid === "." ? lid : lid === "c" ? "b" : "c"
  return n
}
function slide(g: Grid, [x0, y0, x1, y1]: Box, d: number): Grid { // the pupil, inside its eye
  if (!d) return g
  const n = g.map((r) => r.slice())
  for (let y = y0; y <= y1; y++) { const row = g[y + PAD], white = (c: string) => (c === "W" || c === "v" ? "w" : c); for (let x = x0; x <= x1; x++) { const s = x - d, c = s < x0 || s > x1 ? "w" : row[s + PAD]; if (row[x + PAD] !== ".") n[y + PAD][x + PAD] = white(c) } }
  return n
}
/** What only this critter does all the time: a drill that turns, a fire, falling sand, a rune that breathes. */
function alive(name: string, g: Grid, t: number, power: number): Grid {
  const n = g.map((r) => r.slice()), each = ([x0, y0, x1, y1]: Box, f: (x: number, y: number, c: string) => string | 0) => { for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) { const c = n[y + PAD][x + PAD], r = f(x, y, c); if (r) n[y + PAD][x + PAD] = r } }
  const pulse = 0.5 + 0.5 * sin(t, power ? 2 : 0.35)
  if (name === "Borer" && power) each([22, 27, 32, 36], (x, y, c) => { const inside = [[1, 0], [-1, 0], [0, 1], [0, -1]].every(([i, j]) => g[y + j + PAD][x + i + PAD] !== "."); return inside && c !== "." && x + Math.abs(y - 31) / 2 > 22.5 ? ((x + Math.floor(y / 2) - Math.floor(t * 16)) % 4 + 4) % 4 === 0 ? "c" : y > 33 ? "b" : x % 5 ? "w" : "W" : 0 })
  if (name === "Forgehulk") each([19, 26, 26, 35], (x, y, c) => { if (c !== "w" && c !== "c" && c !== "W" && c !== "v") return 0; const top = 31 - (power ? 3 : 1) * (0.6 + sin(t, 1.7 + (x % 3) * 0.6, x * 0.37)) - (x > 20 && x < 25 ? 1 : 0); return y >= top && x > 18 && x < 27 ? (y > top + 2 ? "W" : "w") : "c" })
  if (name === "Runesmith" || name === "Worldwright") each(name === "Runesmith" ? [19, 29, 25, 37] : [17, 26, 24, 32], (x, y, c) => ("wWv".includes(c) ? (pulse > 0.72 ? "W" : pulse < 0.25 ? "r" : "w") : 0))
  if (name === "Farseer") { const open = power ? 1 : (t % 7) > 5.6; if (!open) each([19, 23, 25, 27], (x, y, c) => (c === "w" || c === "W" || c === "v" || (c === "c" && y > 23 && y < 27 && x > 19 && x < 25) ? (y === 25 ? "c" : "a") : 0)) }
  if (name === "Eonwyrm") { each([31, 31, 36, 40], (x, y, c) => { if (c === "." || c === "c") return 0; const level = 31 + ((t / 9) % 1) * 4; return y <= 35 ? (y < level ? "b" : "w") : y < 39 ? (x === 33 + (Math.floor(t * 8 + y) % 2) ? "W" : "b") : y >= 39 - ((t / 9) % 1) ? "w" : "b" }) }
  if (name === "Archivore") each([19, 19, 26, 24], (x, y, c) => ("wWv".includes(c) && pulse > 0.6 ? "W" : 0))
  if (name === "Vaultback") each([9, 16, 32, 28], (x, y, c) => ("wv".includes(c) && Math.abs(((x + y - t * 14) % 60 + 60) % 60 - 3) < 1.6 ? "W" : 0))
  if (name === "Worldwright") each([33, 13, 37, 30], (x, y, c) => (c === "w" && Math.abs((x + y + t * 18) % 80 - 4) < 2 ? "W" : 0))
  return n
}

/* ---------- poses ---------- */
const rest = (): Pose => ({ x: 0, up: 0, sy: 0, shut: 0, look: 0, face: 1, power: 0, parts: {} })
const add = (p: Pose, name: string, dx: number, dy: number) => { const q = (p.parts[name] ??= [0, 0]); q[0] += dx; q[1] += dy }
function blend(a: Pose, b: Pose, k: number): Pose {
  const p: Pose = { ...b, parts: {} }; for (const f of ["x", "up", "sy"] as const) p[f] = a[f] + (b[f] - a[f]) * k
  for (const n of new Set([...Object.keys(a.parts), ...Object.keys(b.parts)])) { const u = a.parts[n] ?? [0, 0], v = b.parts[n] ?? [0, 0]; p.parts[n] = [u[0] + (v[0] - u[0]) * k, u[1] + (v[1] - u[1]) * k] }
  return p
}
const side = (box: Box) => ((box[0] + box[2]) / 2 < 22 ? -1 : 1)
/** Breathing, ears and wings that follow late: under every move. calm: how much of it. */
function living(name: string, t: number, calm = 1, hz = 0.42) {
  const p = rest(), rig = rigOf(name), breath = sin(t, hz)
  if (name === "Egg") return p
  p.sy = -0.9 * calm * (0.5 - 0.5 * breath)
  for (const [i, n] of (rig.ears ?? []).entries()) add(p, n, side(rig.parts[n][0]) * calm * (0.7 * sin(t, hz, -0.15) + 0.5 * sin(t, 0.23, i * 0.3)), 0.6 * calm * sin(t, hz, -0.2 - i * 0.1))
  for (const n of rig.wings ?? []) add(p, n, 0, 1.2 * calm * sin(t, hz, -0.12))
  if (rig.parts.head) add(p, "head", 0, 0.7 * calm * sin(t, hz, -0.12))
  if (rig.books) for (let i = 1; i < 5; i++) add(p, "b" + i, 0.9 * calm * sin(t, 0.21, i * 0.27), 1.6 * calm * sin(t, 0.33, i * 0.25))
  if (name === "Pathwright") add(p, "lamp", 0.8 * calm * sin(t, 0.5), 0)
  if (name === "Tricrown") for (const [i, n] of ["headL", "headM", "headR"].entries()) add(p, n, 1.1 * calm * sin(t, 0.27, i * 0.37), 1.2 * calm * sin(t, 0.36, i * 0.31))
  if (name === "Forgehulk") for (const n of ["armL", "armR"]) add(p, n, side(rig.parts[n][0]) * 0.8 * calm * (0.5 + 0.5 * breath), 0)
  if (name === "Runesmith") { add(p, "hammer", 0, 0.9 * calm * sin(t, hz, -0.1)); add(p, "armL", 0, 0) }
  if (name === "Worldwright") { add(p, "sword", 0.8 * calm * sin(t, 0.2), 0); add(p, "armL", 0, 0.8 * calm * sin(t, hz, -0.1)) }
  return p
}
/** size: whole pixels up and down. The upper and lower wing are one. */
const flap = (p: Pose, name: string, t: number, hz: number, size: number) => { for (const n of rigOf(name).wings ?? []) { const w = sin(t, hz); add(p, n, -side(rigOf(name).parts[n][0]) * Math.min(1, size) * Math.max(0, w), size * w) } }
const swing = (p: Pose, name: string, dx: number, dy: number) => { for (const n of rigOf(name).ears ?? []) add(p, n, side(rigOf(name).parts[n][0]) * dx, dy) }

/** A hop with a crouch before it, a stretch in the air and a squash on landing. d: seconds, h: pixels. */
function hop(p: Pose, t: number, h: number, name: string, d = 0.95) {
  const k = t / d
  p.up += k > 0.28 && k < 0.74 ? h * 4 * ((k - 0.28) / 0.46) * (1 - (k - 0.28) / 0.46) : 0
  const s = key(k, [0, 0], [0.24, -3, out], [0.34, 2, out], [0.5, 0.5], [0.7, 1.2], [0.78, -3.4, out], [0.9, 0.9], [1, 0]); p.sy += s
  swing(p, name, 0, key(k, [0, 0], [0.24, 0.8], [0.4, 2.2], [0.62, -2.4], [0.8, 2], [1, 0])); if (rigOf(name).parts.head) add(p, "head", 0, key(k, [0, 0], [0.24, 1], [0.42, 0], [0.8, 1.6, out], [1, 0]))
  return p
}
/** Each critter's own trick. t: 0 to SPECIAL seconds. */
const SPECIAL = 2.8
function special(name: string, t: number): Pose {
  const as = rigOf(name).trick ?? name, p = living(name, t, 0.4); p.power = t > 0.5 && t < 2.3 ? 1 : 0
  const crouch = key(t, [0, 0], [0.45, -2.6, out], [0.6, 1.4, out], [0.8, 0], [2.3, 0], [2.5, -1.4], [2.8, 0]); p.sy += crouch
  const beat = (at: number, d = 0.45) => { const k = (t - at) / d; return key(k, [0, 0], [0.5, 1], [0.68, -1, into], [0.8, -0.8], [1.1, 0]) } // up, then hard down
  if (as === "Nib") { p.x = key(t, [0, 0], [0.5, -2], [0.7, 3, out], [1, 0], [1.2, -2], [1.4, 3, out], [2, 0]); swing(p, name, 1.5 * sin(t, 3), 0) }
  else if (as === "Periscrawl") { add(p, "scope", 0, key(t, [0.4, 0], [0.9, -4, back], [2.2, -4], [2.6, 0])); p.look = Math.round(key(t, [0.9, 0], [1.1, 1], [1.5, 1], [1.7, -1], [2.1, -1], [2.3, 0])) }
  else if (as === "Borer") { p.x = key(t, [0.3, 0], [0.55, -3], [0.8, 4, out], [2.1, 4], [2.6, 0]); add(p, "drill", p.power ? (Math.floor(t * 15) % 2 ? 1 : 0) : 0, 0) }
  else if (as === "Bookworm") { add(p, "head", key(t, [0.5, 0], [0.8, 1], [1.2, -1], [1.6, 1], [2, 0]), 1); swing(p, name, 0, 1.6 * spring(t - 1, 2.5, 2)) }
  else if (as === "Farseer") { swing(p, name, 1.5 * p.power, -2 * sin(t, 1.4) * p.power); p.up = p.power ? 2 + sin(t, 1) : 0 }
  else if (as === "Pathwright") add(p, "lamp", 1.4 * sin(t - 0.4, 0.9) * key(t, [0.3, 0], [0.8, 1], [2, 1], [2.8, 0]), -1.5 * p.power)
  else if (as === "Mapmoth" || as === "Omenwing" || as === "Panoptyr") { const k = key(t, [0.3, 0], [0.7, 1], [2.1, 1], [2.6, 0]); flap(p, name, t, 2.6, 2.4 * k); p.up = key(t, [0.5, 0], [1, 5], [1.9, 5 + sin(t, 1.3)], [2.35, 0, into]); if (as === "Panoptyr") p.look = Math.round(2.4 * sin(t, 0.8) * k) }
  else if (as === "Anvilhorn") { const b = beat(0.6) + beat(1.2) + beat(1.8); add(p, "head", 0, -3.4 * b); p.sy += Math.min(0, b) * 1.5 }
  else if (as === "Runesmith") { const b = beat(0.6) + beat(1.2) + beat(1.8); add(p, "hammer", 0, -3 * b); p.x = -b }
  else if (as === "Vaultback") { add(p, "head", key(t, [0.4, 0], [0.8, -3], [1.7, -3], [2, 2, back], [2.6, 0]), 0); p.sy += 0.8 * sin(t, 6) * p.power }
  else if (as === "Forgehulk") { const b = beat(0.5, 0.4) + beat(1, 0.4) + beat(1.5, 0.4) + beat(2, 0.4); add(p, "armL", -b, -4 * Math.max(0, b)); add(p, "armR", b, -4 * Math.max(0, b)); p.sy += Math.min(0, b) * 2 }
  else if (as === "Archivore") for (let i = 1; i < 5; i++) add(p, "b" + i, 2.2 * sin(t, 1, i * 0.25) * p.power, 3 * sin(t, 1, i * 0.25 + 0.25) * p.power)
  else if (as === "Tricrown") for (const [i, n] of ["headL", "headM", "headR"].entries()) { const b = beat(0.5 + i * 0.35) + beat(1.5 + i * 0.25); add(p, n, (i - 1) * 2 * b, -3 * b) }
  else if (as === "Worldwright") { add(p, "sword", key(t, [0.3, 0], [0.8, 2], [1, -2, into], [1.3, -2], [1.7, 1, back], [2.2, 0]), key(t, [0.3, 0], [0.8, -3], [1, 2, into], [1.5, 2], [2, 0])); p.x = key(t, [0.3, 0], [0.8, 1], [1, -2, into], [1.6, 0]) }
  else if (as === "Eonwyrm") { add(p, "head", key(t, [0.4, 0], [0.8, -2], [1.05, 1, out], [2.1, 1], [2.6, 0]), key(t, [0.4, 0], [0.8, -1], [1.05, 1, out], [2.1, 1], [2.6, 0])); swing(p, name, 1.5 * p.power, 1.5 * sin(t, 2.2) * p.power) }
  MYTHS[name]?.pose?.(p, t); p.trick = t
  return p
}

/** A brush for the tricks of the Myths: x and y count from the drawing's own upper left corner. It reads the drawing as it was. */
function brush(c: Form, g: Grid) {
  const n = g.map((r) => r.slice()), ox = c.left + PAD, oy = 44 - c.high + PAD, get = (x: number, y: number) => g[y + oy]?.[x + ox] ?? "."
  const set = (x: number, y: number, ch: string) => { x = Math.round(x) + ox; y = Math.round(y) + oy; if (n[y]?.[x]) n[y][x] = ch }
  const each = ([x0, y0, x1, y1]: Box, f: (x: number, y: number, ch: string) => string | 0) => { for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) { const ch = f(x, y, get(x, y)); if (ch) set(x, y, ch) } }
  return {
    n, get, set, each,
    /** Cuts pieces out and puts each down so far from its place. */
    fly: (...pieces: [Box, number, number][]) => { for (const [box] of pieces) each(box, () => "."); for (const [box, dx, dy] of pieces) each(box, (x, y, ch) => (ch !== "." && set(x + Math.round(dx), y + Math.round(dy), ch), 0)) },
    /** Lowers what is in the box, which hides what leaves it below. Below 0 it rises, and its last row is repeated. */
    sink: ([x0, y0, x1, y1]: Box, d: number) => { d = Math.round(d); if (d) each([x0, y0 + Math.min(0, d), x1, y1], (x, y) => (y - d < y0 ? "." : get(x, Math.min(y1, y - d)))) },
    /** Its light parts shine where f says so, and are dark elsewhere. */
    shine: (box: Box, f: (x: number, y: number) => boolean, dark = "b") => each(box, (x, y, ch) => ("wWv".includes(ch) ? (f(x, y) ? "W" : dark) : 0)),
  }
}
type Brush = ReturnType<typeof brush>
const held = (t: number) => key(t, [0.3, 0], [0.7, 1], [2.1, 1], [2.6, 0]), FULL: Box = [0, 0, 32, 32]
/** The own tricks of the Myths. pose: how it moves. show: what changes in its drawing. t: 0 to SPECIAL seconds. */
export const MYTHS: Record<string, { pose?: (p: Pose, t: number) => void; show?: (b: Brush, t: number) => void }> = {
  // a wing breaks off along its crack, falls, and snaps back
  Pterracotta: { pose: (p, t) => add(p, "head", key(t, [0.9, 0], [1.1, 1], [1.8, 1], [2, 0]), key(t, [0.9, 0], [1.1, 1], [1.8, 1], [2, 0])), show: (b, t) => b.fly([[27, 9, 32, 26], key(t, [0.5, 0], [0.7, 1], [1.8, 1], [2, 0, back]), key(t, [0.6, 0], [0.95, 6, into], [1.75, 6], [2, 0, back])]) },
  // the door in its belly opens and two eyes look out
  Minotower: { show: (b, t) => { const k = key(t, [0.4, 0], [0.8, 6, out], [2.2, 6], [2.6, 0]); b.each([13, 21, 19, 26], (x, y, ch) => (ch !== "c" && x - 13 < k ? (y === 23 && (x === 15 || x === 17) && Math.abs(t - 1.5) > 0.08 ? "W" : "c") : 0)) } },
  // ducks behind its bandages, then pops out with a honk
  Sarcophagoose: { pose: (p, t) => { p.sy = key(t, [0.2, 0], [0.5, -2.5], [1.4, -2.5], [1.55, 3, out], [2.1, 1], [2.6, 0]); add(p, "end", -2 * held(t), 0) }, show: (b, t) => b.sink([5, 0, 24, 15], key(t, [0.3, 0], [0.7, 8, into], [1.4, 8], [1.55, 0, out])) },
  // dives until only the humps show, and comes up with the envelope open
  Nessenger: { show: (b, t) => { b.sink([17, 0, 32, 26], key(t, [0.3, 0], [0.9, 27, into], [1.4, 27], [1.8, 0, out])); if (t > 1.8 && t < 2.6) for (let i = 0; i < 7; i++) for (let x = 21 + i; x <= 31 - i; x++) b.set(x, 17 - i, x === 21 + i || x === 31 - i ? "c" : "W") } },
  // the world spins on its finger
  Axolotlas: { show: (b, t) => { const turn = key(t, [0.3, 0], [2.6, 2]); for (let y = 1; y <= 15; y++) { const row = [...Array(15).keys()].map((i) => i + 17).filter((x) => !".c".includes(b.get(x, y))); row.forEach((x, i) => b.set(x, y, b.get(row[(i + Math.floor(turn * row.length)) % row.length], y))) } } },
  // the bird flies a loop round the cattails and lands on the finger again
  Marshmellow: { pose: (p, t) => { add(p, "head", key(t, [0.5, 0], [1, -1], [1.7, -1], [2.2, 0]), 0) }, show: (b, t) => { const q = key(t, [0.4, 0], [2.3, 1]) * TAU; b.fly([[26, 8, 31, 13], 11 * (Math.cos(q) - 1), -8 * Math.sin(q / 2) + 3 * Math.sin(q)]) } },
  // howls at the moon, and its willow twigs lift and drop in a wave
  Werewillow: { pose: (p, t) => { add(p, "head", 0, -2 * held(t)); add(p, "l", 0, 1.6 * sin(t, 1.4) * held(t)); add(p, "r", 0, 1.6 * sin(t, 1.4, -0.3) * held(t)) } },
  // juggles the hammer and the acorn from root to root
  Eightcorn: { pose: (p, t) => { add(p, "curl", 0, sin(t, 2) * held(t)); add(p, "brush", 0, sin(t, 2, 0.5) * held(t)) }, show: (b, t) => { const q = key(t, [0.4, 0], [1.1, 1], [1.5, 1], [2.2, 0]), high = Math.sin(q * Math.PI); b.fly([[0, 1, 6, 5], 25 * q, -3 * high], [[26, 0, 32, 5], -25 * q, 5 * high]) } },
  // nods, and catches the fruit that drops from its horn
  Unicornucopia: { pose: (p, t) => add(p, "head", 0, key(t, [0.3, 0], [0.5, 1.5], [0.7, 0], [1.6, 0], [1.75, 1.5], [1.9, 0], [2.05, 1.5], [2.2, 0])), show: (b, t) => { const q = (t - 0.6) / 1; if (q > 0 && q < 1) for (let i = -2; i < 3; i++) for (let j = -2; j < 3; j++) if (Math.abs(i) + Math.abs(j) < 4) b.set(26 - 22 * q + i, 6 - 20 * q * (1 - q) + 12 * q + j, Math.abs(i) > 1 || Math.abs(j) > 1 ? "c" : "W") } },
  // plugs itself in and lights up
  Ampparition: { pose: (p, t) => { add(p, "plug", 0, key(t, [0.3, 0], [0.5, -2], [0.7, 3, into], [2.2, 3], [2.5, 0])); p.x = t > 0.7 && t < 2.2 ? 0.8 * sin(t, 9) : 0 }, show: (b, t) => { if (t > 0.7 && t < 2.2 && Math.floor(t * 11) % 5) b.each([0, 0, 26, 31], (_, __, ch) => (ch === "a" || ch === "A" ? "W" : ch === "b" ? "a" : 0)) } },
  // a spark runs from coil to coil
  Dynamoose: { show: (b, t) => { if (t < 0.4 || t > 2.4) return; b.shine([0, 0, 32, 12], (x) => Math.abs(16 - x) > 16 - key(t, [0.4, 0], [0.8, 8])); if (t > 0.8) for (let x = 8; x <= 24; x++) b.set(x, 2.5 + 2.5 * (hash(x, Math.floor(t * 14)) - 0.5) * 2, "W") } },
  // holds the card before its eye and looks you up
  Cyclopedia: { show: (b, t) => { b.fly([[25, 2, 32, 7], -14 * held(t), 4 * held(t)]); if (t > 0.8 && t < 2.1) { const y = 7 + Math.floor((t - 0.8) * 4.6); for (let x = 12; x <= 17; x++) if (y < 12) b.set(x, y, "W") } } },
  // the light climbs up both ribbons while it leaps higher and splashes back
  Aurorca: { show: (b, t) => { const d = Math.round(key(t, [0.5, 0], [1.1, 5, out], [1.7, 5], [2, 0, into])), side = (x: number, y: number) => (x < 8 && y > 7) || (x > 25 && y > 13); b.each([0, -6, 32, 21], (x, y) => (side(x, y) ? 0 : side(x, y + d) ? "." : b.get(x, Math.min(21, y + d)))); const top = key(t, [0.3, 28], [1.3, 6]), lit = t > 0.3 && t < 2.3; if (lit) for (const box of [[0, 1, 7, 20], [26, 9, 32, 22]] as Box[]) b.shine(box, (_, y) => y > top, "a") } },
  // pumps its left and right fist in turn, then a glint runs over the six-pack
  Abdominable: { pose: (p, t) => { const f = (at: number) => key(t, [at, 0], [at + 0.2, -4, out], [at + 0.45, 0]); add(p, "fistL", 0, f(0.3) + f(1.1)); add(p, "fistR", 0, f(0.7) + f(1.5)) }, show: (b, t) => b.each([9, 12, 23, 25], (x, y, ch) => ("aAb".includes(ch) && Math.abs(x + y - key(t, [1.8, 18], [2.5, 52])) < 1.6 ? "W" : 0)) },
  // lifts the lamp, and its keys light up one after another
  Glacierge: { pose: (p, t) => add(p, "lamp", 0, -2 * held(t)), show: (b, t) => { if (t > 0.3 && t < 2.5) { b.shine([8, 15, 18, 23], (x) => t > (x < 11 ? 0.8 : x < 15 ? 1.2 : 1.6), "a"); b.shine([23, 11, 31, 22], () => true) } } },
  // the wing flares and it hangs in the air for a moment
  Pegasizzle: { pose: (p, t) => { add(p, "wing", 0, 2.4 * sin(t, 2.6) * held(t)); add(p, "tail", 0, sin(t, 2) * held(t)); p.up = key(t, [0.5, 0], [0.9, 5, out], [1.9, 5 + sin(t, 1.3)], [2.35, 0, into]) }, show: (b, t) => { if (t > 0.5 && t < 2.2) for (const box of [[0, 0, 16, 19], [0, 19, 6, 28]] as Box[]) b.shine(box, (x, y) => (x + y + Math.floor(t * 14)) % 4 !== 0, "w") } },
  // its wings work like bellows and the fire leaps
  Griffinferno: { pose: (p, t) => { const k = held(t) * sin(t, 1.8); add(p, "wingl", 1.5 * k, -1.5 * k); add(p, "wingr", -1.5 * k, -1.5 * k); add(p, "tail", 0, k) }, show: (b, t) => { if (t > 0.5 && t < 2.4) b.each([14, 14, 19, 22], (x, y, ch) => ("cwWv".includes(ch) ? (y >= 16 + 1.2 * Math.abs(x - 16.5) - 2 * sin(t, 1.8 + (x % 3) * 0.7, x * 0.37) ? (y > 18 ? "W" : "w") : "c") : 0)) } },
  // sinks into its nest until only the crest shows, then rises
  Phoenest: { show: (b, t) => { const d = key(t, [0.3, 0], [1, 19], [1.5, 19], [1.8, 0, out]); b.sink([0, 0, 32, 23], d); if (t > 1.6 && t < 2.5) b.shine([0, 0, 32, 32], () => true) } },
  // shoots out of one side of the tank and comes back on the other
  Cometaur: { pose: (p, t) => { p.out = t > 0.5 && t < 1.9; p.sy = 0; p.x = key(t, [0.2, 0], [0.5, -2], [1, 40, into]); if (t >= 1.2) p.x = key(t, [1.2, -40], [1.9, 0, out]) } },
  // the visor drops and its eye glows
  Knightmare: { pose: (p, t) => add(p, "head", 0, key(t, [0.4, 0], [0.7, 1, into], [2.2, 1], [2.5, 0])), show: (b, t) => { const k = key(t, [0.4, 0], [0.7, 5, into], [2.2, 5], [2.5, 0]); b.each([7, 6, 12, 10], (x, y, ch) => (ch === "." || y - 6 >= k ? 0 : y === 8 && x > 7 && x < 12 ? (t > 0.9 && sin(t, 2) > -0.6 ? "W" : "c") : "b")) } },
  // turns to stone, then opens one eye
  Gargoyal: { pose: (p, t) => { if (t > 0.4 && t < 2.3) { p.parts = {}; p.sy = 0 } }, show: (b, t) => { if (t < 0.4 || t > 2.3) return; const y = key(t, [0.4, 0], [0.8, 33], [2, 33], [2.3, 0]); b.each([0, 0, 32, y | 0], (x, y, ch) => { const eye = y > 8 && y < 13 && x > 10 && x < 22; return eye && "wWv".includes(ch) ? (x > 16 && t > 1.4 ? "W" : "b") : "aAwWv".includes(ch) ? "b" : ch === "b" || ch === "B" ? "B" : 0 }) } },
  // slides its legs shut one by one, then shoots up for a better look
  Vigilens: { pose: (p, t) => { p.sy = 0; add(p, "eyepiece", key(t, [1.6, 0], [1.8, -2, out], [2.2, -2], [2.5, 0]), 0) }, show: (b, t) => b.sink([0, 0, 31, 28], key(t, [0.3, 0], [0.45, 3], [0.7, 3], [0.85, 6], [1.1, 6], [1.25, 9], [1.5, 9], [1.7, -2, out], [2.3, -2], [2.6, 0])) },
  // slumps, the scaffold catches it, and it heaves itself up again
  Mendurance: { pose: (p, t) => { p.sy = key(t, [0.4, 0], [0.8, -3, into], [1.5, -3], [1.9, 2, back], [2.4, 0]) }, show: (b, t) => { const k = key(t, [0.4, 0], [0.8, 5, into], [1.5, 5], [1.9, 0, back]); if (Math.round(k)) { b.each([0, 0, 21, 27], () => "."); b.each([0, 0, 21, 27], (x, y, ch) => (ch !== "." && b.set(x + (k * (27 - y)) / 27, y, ch), 0)) } } },
  // a book falls off the shelf, and the stick hooks it back
  Eternitree: { pose: (p, t) => add(p, "stick", 0, key(t, [1.4, 0], [1.6, -3, out], [1.9, -3], [2.2, 0])), show: (b, t) => { const q = key(t, [1.5, 0], [2, 1]); b.fly([[22, 5, 23, 10], 0, t < 1.5 ? key(t, [0.4, 0], [0.8, 21, into], [0.95, 19], [1.1, 21]) : 21 * (1 - q) - 6 * Math.sin(q * Math.PI)]) } },
  // the crown hops off, the gloves catch it and put it back slightly crooked
  Abdicape: { pose: (p, t) => { const k = key(t, [0.8, 0], [1.1, 1], [1.8, 1], [2.1, 0]); add(p, "gloveL", 3 * k, -5 * k); add(p, "gloveR", -4 * k, -2 * k); p.sy = 0 }, show: (b, t) => b.fly([[10, 0, 22, 10], key(t, [1.4, 0], [1.7, 1], [2.5, 1], [2.7, 0]), key(t, [0.3, 0], [0.7, -3, out], [1.4, -3], [1.7, 0])]) },
  // grandmother fades out, the cub hangs in the air and looks down, she comes back
  Heirloomer: { pose: (p) => { p.sy = 0 }, show: (b, t) => { const k = key(t, [0.3, 0], [0.9, 1.01], [1.9, 1.01], [2.5, 0]), cub = (x: number, y: number) => y > 1 && y < 20 && x > (y < 12 ? 18 : y < 15 ? 19 : 22); b.each(FULL, (x, y, ch) => (ch !== "." && !cub(x, y) && hash(x, y) < k ? "." : 0)); if (t > 1.1 && t < 1.8) for (const x of [23, 28]) { b.set(x, 8, "a"); b.set(x, 11, "c") } } },
  // all five tools work at once
  Armbition: { pose: (p, t) => { const k = 2.4 * held(t); add(p, "armsL", 0, k * sin(t, 2.6)); add(p, "armsR", 0, k * sin(t, 2.6, 0.5)); add(p, "armTop", 0, -k * Math.abs(sin(t, 1.8))) } },
  // flipper and wing pop off, swap sides, and get swapped back
  Mixtaken: { show: (b, t) => { const q = key(t, [0.4, 0], [0.9, 1], [1.7, 1], [2.2, 0]), high = Math.sin(q * Math.PI); b.fly([[0, 5, 7, 19], 25 * q, -5 * high + 2 * q], [[26, 11, 32, 22], -26 * q, 5 * high - 2 * q]) } },
  // rolls round once and looks just as bored
  Ouroboring: { pose: (p, t) => { p.sy = 0; p.parts = {}; p.x = 3 * sin(t - 0.4, 0.5) * held(t) }, show: (b, t) => { const a = key(t, [0.4, 0], [2.2, 1]) * TAU, [u, v] = [Math.cos(a), Math.sin(a)]; if (a > 0 && a < TAU) b.each([-3, -2, 34, 32], (x, y) => b.get(Math.round(15.5 + (x - 15.5) * u + (y - 16) * v), Math.round(16 - (x - 15.5) * v + (y - 16) * u))) } },
  // the door slams, its eyes go wide, and the door opens a crack
  Eggsit: { pose: (p, t) => { p.x = 1.5 * spring(t - 0.55, 5, 4); p.sy = 0 }, show: (b, t) => { if (t < 0.5 || t > 2.5) return
    const crack = t > 1.7 ? 2 : 0; b.each([14, 14, 27, 30], (x, y) => (y < 26 ? b.get(22 - x, y).replace(/[wa]/, "b") : x > 19 && y < 29 ? "." : 0)); b.each([5, 15, 17, 24], (x, y) => (x === 5 || x === 17 || y === 15 || y === 24 ? "c" : x < 6 + crack ? "W" : x === 15 && y === 20 ? "w" : "b"))
    for (const x of [6, 13]) b.each([x, 8, x + 2, 10], (i, y) => (i === x + 1 && y === 9 ? "c" : "W")) } },
}

/** Idle is a string of little scenes, 4 seconds each, picked by chance: it looks round, strolls, hops, stretches, shakes itself, shows its trick. */
const SLOT = 4
const pick = (seed: number, n: number) => { const r = hash(seed * 31 + 7, n); return r < 0.2 ? "rest" : r < 0.38 ? "look" : r < 0.66 ? "walk" : r < 0.75 ? "hop" : r < 0.83 ? "stretch" : r < 0.9 ? "shake" : "special" }
const spot = (seed: number, n: number) => { for (let i = n; i > n - 40; i--) if (pick(seed, i) === "walk") return hash(seed * 17 + 3, i) * 2 - 1; return 0 } // -1 to 1: where it went last
const way = (seed: number, n: number) => { for (let i = n; i > n - 40; i--) { const d = spot(seed, i) - spot(seed, i - 1); if (d) return Math.sign(d) } return 1 }
function idle(name: string, t: number, seed: number, room: number): Pose {
  const n = Math.floor(t / SLOT), s = t - n * SLOT, what = pick(seed, n), from = spot(seed, n - 1) * room, to = spot(seed, n) * room
  let p = living(name, t)
  if (name === "Egg") { const r = s - 1.5; p.x = r > 0 && hash(seed, n) < 0.5 ? 2.2 * spring(r, 2.2, 2.5) : 0; p.up = r > 0 && hash(seed, n) < 0.2 ? Math.abs(1.6 * spring(r, 2, 4)) : 0; return p }
  if (what === "special" && s < SPECIAL) { p = special(name, s); p.x *= way(seed, n) } // its trick goes the way it faces
  else if (what === "look") { const l = key(s, [0.3, 0], [0.6, 1], [1.5, 1], [1.8, -1], [2.8, -1], [3.1, 0]); p.look = Math.round(l * 1.4); if (rigOf(name).parts.head) add(p, "head", l * 1.3, 0); else p.x += l; swing(p, name, 0, -0.9 * Math.abs(l)) }
  else if (what === "hop") { hop(p, s - 0.6, 5, name); if (s > 1.6) hop(p, s - 1.7, 3, name) }
  else if (what === "stretch") { const k = key(s, [0.3, 0], [0.9, -1, out], [1.8, 1, back], [2.7, 1], [3.2, 0]); p.sy += 2.4 * k; swing(p, name, 1.4 * k, -1.2 * k); p.shut = s > 1.5 && s < 2.8 ? 1 : 0; for (const w of rigOf(name).wings ?? []) add(p, w, 0, -2 * Math.max(0, k)) }
  else if (what === "shake") { const k = key(s, [0.4, 0], [0.7, 1], [1.4, 1], [1.8, 0]); p.x += 1.4 * k * sin(s, 5); swing(p, name, 1.8 * k * sin(s, 5, -0.2), 0); p.shut = k > 0.4 ? 1 : 0 }
  p.x += what === "walk" ? from + (to - from) * ease((s - 0.3) / 3.2) : to
  if (what === "walk" && Math.abs(to - from) > 1.5) { const k = s > 0.3 && s < 3.5 ? 1 : 0; p.up += k * 1.3 * Math.abs(sin(s, 1.1)); p.sy += k * 0.7 * sin(s, 2.2); } p.face = way(seed, n)
  const b = (t + 1) % 3.7; if (b < 0.13 || (hash(seed, Math.floor((t + 1) / 3.7)) < 0.3 && b > 0.28 && b < 0.4)) p.shut = 1
  return p
}
function poseOf(name: string, move: Move, t: number, seed: number, room: number): Pose {
  if (move === "idle") return idle(name, t, seed, room)
  if (move === "special") return special(name, t)
  const p = living(name, t, move === "sleep" ? 1.5 : 1, move === "sleep" ? 0.17 : 0.5)
  if ((t + 1) % 3.1 < 0.13) p.shut = 1
  if (move === "sleep") { p.shut = 1; p.sy -= 1.6; if (rigOf(name).parts.head) add(p, "head", 0, 1.6); swing(p, name, -0.6, 1.4); for (const w of rigOf(name).wings ?? []) add(p, w, -side(rigOf(name).parts[w][0]) * 1.5, 1.5) }
  else if (move === "happy") { const s = t % 1.1; hop(p, s, 6, name, 1); flap(p, name, t, 3, 1.6); p.shut = s > 0.3 && s < 0.7 ? 1 : 0 }
  else if (move === "eat") { const k = Math.abs(sin(t, 1.3)); if (rigOf(name).parts.head) add(p, "head", 0.6, 1.4 * k); p.sy -= 1.2 * k; p.look = 1; swing(p, name, 0, 0.8 * k) }
  else if (move === "waiting") { const s = t % 2.4; if (s < 1.9) hop(p, s % 0.95, 3.5, name, 0.8); swing(p, name, 0.8 * sin(t, 3), 0); p.look = 1 }
  else if (move === "thinking") { const k = sin(t, 0.13) > 0 ? 1 : -1; if (rigOf(name).parts.head) add(p, "head", k * 1.4, -0.6); p.look = k; swing(p, name, 0, -0.8) }
  else if (move === "stuck") { p.x += 3 * sin(t, 0.45); p.look = Math.round(1.6 * sin(t, 1.4)); if (rigOf(name).parts.head) add(p, "head", 1.6 * sin(t, 0.9), sin(t, 0.9, 0.25)); swing(p, name, 0, 1.6) }
  else if (move === "Maker") { const s = (t % 0.9) / 0.9, b = key(s, [0, 0], [0.45, 1], [0.6, -1, into], [0.8, 0]); p.x -= b; p.sy += 1.4 * b; swing(p, name, 0, -1.5 * b); if (rigOf(name).parts.hammer) add(p, "hammer", 0, -3 * b); else if (rigOf(name).parts.head) add(p, "head", 0, -1.6 * b); p.power = 1 }
  else if (move === "Scout") { const s = sin(t, 0.22); p.x += 1 + s; p.look = 1; if (rigOf(name).parts.head) add(p, "head", 1.5 + s, 0.8); swing(p, name, 0.6 * sin(t, 1.8), -0.8) }
  else if (move === "Keeper") { if (rigOf(name).parts.head) add(p, "head", sin(t, 0.6), 1.2); p.look = 1; swing(p, name, 0.4 * sin(t, 1.2), 0.6) }
  else if (move === "hatching") p.x += key(t % 1.3, [0, 0], [0.5, 1], [1, 1], [1.2, 0]) * (1 + Math.min(1, t / HATCH)) * sin(t, 2.5)
  else if (move === "ready") { const s = t % 2.6, k = key(s, [0, 0], [1.2, 0.4], [1.7, 1], [2.1, 0]); p.x += k * (Math.floor(t * 14) % 2 ? 1 : -1) * 0.8; p.sy += -1.6 * k + 1.2 * spring(s - 2.05, 2, 5); swing(p, name, 1.4 * k * sin(t, 7), -1.5 * k); p.power = k > 0.6 ? 1 : 0 }
  return p
}

/** The posed drawing: rows of letters, with the feet on row N - PAD - 1. A shell does not bend: the whole egg rocks. */
function posed(c: Form, p: Pose, t: number, hurt = false, cracks = 0): Grid {
  let g = alive(c.name, c.lit, t, p.power)
  const { rig } = c, egg = !c.stage, own = p.trick !== undefined && MYTHS[c.name]
  if (own && own.show) { const b = brush(c, g); own.show(b, p.trick!); g = b.n }
  if (egg) for (const [x, y] of CRACKS.slice(0, cracks)) g[y + PAD][x + PAD] = "c"
  if (rig.pupil && !p.shut) g = slide(g, rig.pupil, Math.round(p.look))
  if (p.shut && !(own && own.show)) g = shut(g, c.eyes) // a trick that redraws it may have moved its eyes
  if (hurt) { const m = Math.round(c.mid) + PAD, y = g.findIndex((row) => row[m] !== ".") - 1; g = g.map((row) => row.slice()); PLASTER.forEach((row, j) => [...row].forEach((ch, i) => { if (ch !== "." && y >= 0) g[y + j][m - 3 + i] = ch })) } // on the forehead, unless its trick hides it
  for (const [n, part] of Object.entries(rig.parts)) if (p.parts[n]) g = moved(g, part, rig.ears?.includes(n) && !own ? [clamp(p.parts[n][0], -1, 1), clamp(p.parts[n][1], -1, 1)] : p.parts[n]) // further, an ear comes off
  // It crouches and stretches by whole rows, where they are missed least: the rest of it stays as it was drawn
  const n = egg ? 0 : clamp(Math.round(p.sy * clamp(c.high / 27, 0.55, 1.1)), -c.seams.length, c.seams.length), at = c.seams.slice(0, Math.abs(n)), foot = N - PAD, cx = c.mid + PAD, r: Grid = []
  for (let y = foot - 1; y >= 0 && r.length < foot; y--) { const here = at.includes(y); if (!here || n > 0) r.unshift(g[y]); if (here && n > 0) r.unshift(g[y]) }
  while (r.length < N) r.length < foot ? r.unshift(Array(N).fill(".")) : r.push(Array(N).fill("."))
  return p.face < 0 && !egg ? r.map((row) => row.map((_, x) => row[2 * cx - x] ?? ".")) : r
}
function measure(c: Critter): Form {
  let l = 44, r = -1, top = 43
  c.art.forEach((row, y) => [...row].forEach((ch, x) => { if (ch !== ".") { l = Math.min(l, x); r = Math.max(r, x); top = Math.min(top, y) } }))
  if (r < 0) l = r = 22
  const art = lit(c.art), seams: number[] = [], high = 44 - top
  /** How much is seen of a row that goes: the share of the pixels that differ from the row above it, its outline, and eyes. */
  const cost = (y: number) => art[y].filter((ch, x) => ch === "c" || ch !== art[y - 1][x]).length / Math.max(1, art[y].filter((ch) => ch !== ".").length) + (c.eyes.some(([, ey, , eh]) => y - PAD >= ey - 1 && y - PAD <= ey + eh) ? 99 : 0)
  for (const y of [...Array(N).keys()].filter((y) => y < N - PAD - 2 && y > N - PAD - high * 0.7).sort((a, b) => cost(a) - cost(b))) if (seams.length < 3 && seams.every((s) => Math.abs(s - y) > 1)) seams.push(y)
  return { ...c, rig: rigOf(c.name), mid: (l + r) / 2, left: l, wide: r - l + 1, high, lit: art, seams, shape: {} }
}

/* ---------- the tank ---------- */
const BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5]
function scene(h: number, seed: number): number[] {
  const px: number[] = Array(W * h).fill(0), floor = h - SOIL, set = (x: number, y: number, c: number) => { if (x >= 0 && x < W && y >= 0 && y < h) px[y * W + x] = c }
  const tones = [0x1f231f, 0x222721, 0x252a24, 0x282e27, 0x2b322a]
  for (let y = 0; y < h; y++) for (let x = 0; x < W; x++) { // a soft light from the upper left, dithered
    const v = clamp(3.9 * (y / floor) * 0.75 + 1.3 - Math.hypot(x - 11, (y - floor * 0.55) * 0.8) / 17, 0, 3.99), i = Math.floor(v)
    set(x, y, tones[v - i > (BAYER[(y % 4) * 4 + (x % 4)] + 0.5) / 16 ? i + 1 : i])
  }
  const r = (n: number) => hash(seed + 11, n)
  // far away: ferns, hardly lighter than the air
  for (let f = 0; f < 5; f++) { const x0 = Math.floor(r(f) * W), tall = 7 + Math.floor(r(f + 20) * floor * 0.34), bend = r(f + 40) * 2 - 1; for (let j = 0; j < tall; j++) { const x = Math.round(x0 + bend * 3 * (j / tall) ** 2), y = floor - 1 - j; set(x, y, 0x303a2f); const leaf = Math.round((1 - j / tall) * 3 * (j % 2)); for (let i = 1; i <= leaf; i++) { set(x - i, y - (i >> 1), 0x2d362c); set(x + i, y - (i >> 1), 0x2d362c) } } }
  // vines from above, in the corners
  for (const [v, x0] of [[0, 1], [1, 3], [2, W - 2], [3, W - 5], [4, 6]]) { const len = 3 + Math.floor(r(v + 60) * floor * 0.3); for (let j = 0; j < len; j++) { const x = x0 + (Math.floor((j + v) / 3) % 2); set(x, j, 0x344033); if (j % 3 === 1) set(x + (v % 2 ? 1 : -1), j, 0x3c4b39) } }
  // a rock with moss, and a root
  const rx = r(80) < 0.5 ? 2 : W - 10, rock = ["..mmm...", ".hhhmm..", "hhkkkkm.", "hkkkkkdd", "kkkkdddd"], tone: Record<string, number> = { m: 0x465a41, h: 0x474c46, k: 0x383d38, d: 0x2c302c }
  rock.forEach((row, j) => [...row].forEach((ch, i) => tone[ch] && set(rx + i, floor - rock.length + j, tone[ch])))
  // soil: moss on top, crumbs and pebbles below
  for (let x = 0; x < W; x++) for (let y = floor; y < h; y++) { const d = y - floor, q = hash(seed + x * 7, y * 13); set(x, y, d === 0 ? (q < 0.3 ? 0x50664a : 0x43563e) : d === 1 ? (q < 0.18 ? 0x43563e : 0x35372c) : q < 0.1 ? 0x57584c : q < 0.3 ? 0x2a2a23 : 0x312f27) }
  for (let i = 0; i < 9; i++) { const x = Math.floor(r(i + 100) * W); if (r(i + 120) < 0.6) set(x, floor - 1, 0x43563e) }
  return px
}
/** Grass in front, which bends when something lands. */
function front(put: Put, h: number, t: number, seed: number, wind: number) {
  const floor = h - SOIL
  for (const [i, x0] of [0, 2, 3, W - 5, W - 3, W - 2, W - 1].entries()) { const tall = 2 + Math.floor(hash(seed + 5, i) * 4); for (let j = 0; j < tall; j++) put(Math.round(x0 + (j / tall) ** 2 * (0.9 * sin(t, 0.17, i * 0.13) + wind * 1.6)), floor - j, j === tall - 1 ? 0x5a7353 : 0x4a6045) }
}
/** Dust in the light. */
function motes(put: Put, h: number, t: number, seed: number) {
  const floor = h - SOIL
  for (let i = 0; i < 4; i++) { const q = (t / (9 + i * 2) + hash(seed, i)) % 1, x = 4 + hash(seed + 1, i) * (W - 8) + 2.5 * Math.sin(q * 9 + i), y = floor * (0.95 - 0.8 * q); put(x, y, mix(0x2a312a, 0x6d8066, Math.sin(q * Math.PI) * 0.8)) }
}

/* ---------- signs and sparks ---------- */
const S = { call: ["cc", "cc", "cc", "cc", "", "cc"], ask: [" ccc ", "c   c", "   cc", "  c  ", "     ", "  c  "], z: ["cccc", "  c ", " c  ", "cccc"], zs: ["ccc", " c ", "ccc"], lens: ["  cccc  ", " cwwwwc ", "cwwwwwwc", "cwwwwwwc", " cwwwwc ", "  ccccc ", "      cc", "       c"], page: ["ccccccc ", "cwwwwwcc", "cwwwwwwc", "cwwwwwwc", "cwwwwwwc", "cwwwwwwc", "cccccccc"], anvil: ["ccccccc", " cbbbc ", "  cbc  ", " ccccc "], hammer: ["cccc  ", "ccccbb", "cccc  "] }
const SI: Record<string, number> = { c: INK.text, w: 0x3a463a, b: INK.quiet }
const stamp = (put: Put, rows: string[], x: number, y: number, inks: Record<string, number> = SI) => rows.forEach((row, j) => [...row].forEach((c, i) => inks[c] && put(x + i, y + j, inks[c])))
const spark = (put: Put, x: number, y: number, k: number, size = 1) => { const c = mix(0xf3f1d2, 0x3c4b39, k); put(x, y, c); if (size > 1 && k < 0.5) for (const [i, j] of [[1, 0], [-1, 0], [0, 1], [0, -1]]) put(x + i, y + j, mix(c, 0x2c342b, 0.45)) }
/** Bits that fly from (x, y) at the moment `at`. */
const burst = (put: Put, t: number, at: number, x: number, y: number, n: number, speed: number, seed: number, life = 0.7) => { const a = t - at; if (a < 0 || a > life) return; for (let i = 0; i < n; i++) { const an = hash(seed, i) * Math.PI, v = speed * (0.5 + hash(seed, i + 50) * 0.7); spark(put, x + Math.cos(an) * v * a, y - Math.sin(an) * v * a + 22 * a * a, a / life) } }
function trick(put: Put, t: number, x: number, floor: number, c: Form, behind: boolean) { // around its own trick; x: the critter's middle
  const { name } = c, at = (ax: number, ay: number): [number, number] => [x - c.mid + ax, floor - 44 + ay], on = t > 0.5 && t < 2.3
  if (behind) {
    if (name === "Farseer" && on) for (let i = 0; i < 3; i++) { const q = (t * 0.9 + i / 3) % 1, [ex, ey] = at(22, 25); for (let a = 0; a < 40; a++) { const an = (a / 40) * TAU; put(ex + Math.cos(an) * (4 + q * 15), ey + Math.sin(an) * (4 + q * 13), mix(0x87af87, 0x2c342b, 0.25 + q * 0.75)) } }
    return
  }
  const hits = (list: number[], ax: number, ay: number, n = 7) => list.forEach((h, i) => burst(put, t, h, ...at(ax, ay), n, 17, i + 9))
  if (name === "Borer" && on) for (let i = 0; i < 6; i++) { const q = (t * 2.2 + i / 6) % 1; put(...at(34 + q * 4 * Math.cos(i), 38 - q * 7 * hash(i, 1)), mix(0x6b6a57, 0x2c342b, q)) }
  if (name === "Anvilhorn") hits([0.9, 1.5, 2.1], 27, 22, 8); if (name === "Runesmith") hits([0.9, 1.5, 2.1], 30, 40, 8); if (name === "Forgehulk") { hits([0.78, 1.28, 1.78, 2.28], 10, 43, 5); hits([0.78, 1.28, 1.78, 2.28], 34, 43, 5) }
  if (name === "Worldwright") hits([1], 33, 34, 12)
  if (name === "Eonwyrm" && t > 1 && t < 2.2) for (let i = 0; i < 12; i++) { const q = (t * 2.4 + i / 12) % 1; spark(put, ...at(37 + q * 5, 22 + q * 10 * (hash(i, 3) - 0.1)), q, 1) }
  if ((["Mapmoth", "Omenwing", "Panoptyr", "Archivore", "Vaultback", "Tricrown", "Nib", "Bookworm", "Periscrawl"].includes(name) || c.rig.trick || MYTHS[name]) && on) for (let i = 0; i < 9; i++) { const q = (t * 0.9 + hash(i, 4)) % 1; spark(put, ...at(c.left - 1 + hash(i, 5) * (c.wide + 2), 43 - q * (c.high + 2)), 0.2 + q * 0.8, i % 3 ? 1 : 2) }
}
function signs(put: Put, move: Move, t: number, x: number, floor: number, c: Form) { // beside it when there is room, else in the upper corner
  const free = W - 1 - Math.round(x + c.wide / 2), beside = (w: number) => (free >= w ? [W - w - 1, floor] : null)
  if (move === "waiting") stamp(put, S.call, W - 4, Math.max(1, floor - c.high - 1) + Math.round(1.2 * Math.abs(sin(t, 1.05))))
  else if (move === "stuck") stamp(put, S.ask, W - 7, Math.max(1, floor - c.high - 3) + Math.round(sin(t, 0.6)))
  else if (move === "thinking") for (let i = 0; i < 3; i++) { const k = clamp(sin(t, 0.7, -i * 0.16), 0, 1); stamp(put, ["cc", "cc"], W - 11 + i * 3, Math.max(2, floor - c.high - 1) - Math.round(2 * k), { c: mix(0x3c4b39, INK.text, 0.25 + k * 0.75) }) }
  else if (move === "sleep") for (let i = 0; i < 3; i++) { const q = (t / 4.2 + i / 3) % 1, col = mix(0x2c342b, INK.text, Math.sin(q * Math.PI)); stamp(put, q < 0.45 ? S.zs : S.z, Math.round(W - 12 + q * 6 + 1.4 * Math.sin(q * 8)), Math.round(Math.max(9, floor - c.high * 0.75) - q * 12), { c: col }) }
  else if (move === "Scout") { const b = beside(8), q = 0.5 + 0.5 * sin(t, 0.22); stamp(put, S.lens, Math.round((b ? b[0] - 1 : W - 11) + 2 * q), Math.round((b ? floor - 11 : 1) + 1.5 * sin(t, 0.44)), SI) }
  else if (move === "Maker") { const b = beside(8), s = (t % 0.9) / 0.9, y = b ? floor : 12, dy = key(s, [0, 0], [0.45, -4], [0.6, 0, into], [1, 0]); stamp(put, S.anvil, W - 8, y - 4); stamp(put, S.hammer, W - 8, Math.round(y - 7 + dy)); burst(put, t % 0.9, 0.54, W - 5, y - 5, 6, 15, Math.floor(t / 0.9), 0.36) }
  else if (move === "Keeper") { const b = beside(9), y = (b ? floor : 9) - 7, n = (t * 5) % 18; stamp(put, S.page, W - 9, y); for (let i = 0; i < 3; i++) stamp(put, ["b".repeat(Math.round(clamp(n - i * 5, 0, 5)))], W - 8, y + 2 + i); const l = Math.min(2, Math.floor(n / 5)); if (n < 15) stamp(put, ["  c", " c ", "c  "], Math.round(W - 8 + (n % 5)), y - 1 + l) }
  else if (move === "eat") { const bar = "cbb".repeat(Math.max(0, 3 - Math.floor(t / 1.2))), edge = "c".repeat(bar.length); if (bar) stamp(put, [edge + "c", bar + "c", bar + "c", edge + "c"], W - 11, beside(10) ? floor - 5 : 2) }
  else if (move === "happy") for (let i = 0; i < 7; i++) { const q = (t * 0.55 + hash(i, 8)) % 1; spark(put, x + (hash(i, 9) - 0.5) * (c.wide + 6), floor - 4 - q * (c.high + 4), q, i % 2 ? 1 : 2) }
  else if (move === "hatching") for (let i = 0; i < 3; i++) { const q = (t * 1.2 + i / 3) % 1, from = CRACKS[cracked(t - q / 1.2) - 1]; if (from) spark(put, x - c.mid + from[0] + (i - 1) * 4 * q, floor - 44 + from[1] + 10 * q * q, q) } // from the crack that was the newest when it broke off
  else if (move === "ready") for (let i = 0; i < 10; i++) { const q = (t * 0.45 + hash(i, 12)) % 1, a = hash(i, 13) * TAU + q * 2; spark(put, x + Math.cos(a) * (c.wide / 2 + 2) * (0.75 + 0.25 * q), floor - q * (c.high + 5), 0.15 + q * 0.85, i % 4 ? 1 : 2) }
}

const SIGNED = new Set<Move>(["eat", "Scout", "Maker", "Keeper", "thinking", "stuck", "waiting"])
/* ---------- evolution ---------- */
function field(c: Form, h: number): number[] { // signed distance to the outline of the form, standing in the middle
  const floor = h - FRONT, ox = Math.round((W - 1) / 2 - c.mid), inside: boolean[] = [], edge: number[] = []
  for (let y = 0; y < h; y++) for (let x = 0; x < W; x++) inside.push((c.art[y - floor + 44]?.[x - ox] ?? ".") !== ".")
  // holes inside the shape count as shape
  const open = new Set<number>(), todo: number[] = []; for (let x = 0; x < W; x++) todo.push(x); for (let y = 0; y < h; y++) todo.push(y * W, y * W + W - 1)
  while (todo.length) { const i = todo.pop()!; if (open.has(i) || inside[i] || i < 0 || i >= W * h) continue; open.add(i); if (i % W) todo.push(i - 1); if (i % W < W - 1) todo.push(i + 1); todo.push(i - W, i + W) }
  const full = inside.map((_, i) => !open.has(i)); full.forEach((v, i) => { if (v && [i - 1, i + 1, i - W, i + W].some((j) => !full[j])) edge.push(i) })
  return full.map((v, i) => { let d = 99; for (const e of edge) d = Math.min(d, Math.hypot((i % W) - (e % W), Math.floor(i / W) - Math.floor(e / W))); return v ? -d - 0.5 : d - 0.5 })
}
/** Seconds: the light has climbed it, it melts, the new shape stands, a ball, it falls, it stands there and shows its trick. */
const EVO = { charge: 2.2, melt: 3.2, morph: 6.4, ball: 7.1, fall: 8, show: 9.1, end: 12 }

/** Seconds that a move takes. The others go on for ever. */
const TAKES: Partial<Record<Move, number>> = { happy: 3.3, eat: 3.9, special: SPECIAL }

/** A critter's tank. seed: what grows in it, and what it does when idle. still: the user wants less motion.
 *  The pictures are W * 2 * lines(stage, free) colours 0xRRGGBB, row by row. secs: any clock that counts seconds. */
export function createTank(seed = 1, still = false) {
  const forms = new WeakMap<Critter, Form>(), empty: Record<number, number[]> = {}
  const form = (c: Critter) => { let f = forms.get(c); if (!f) forms.set(c, (f = measure(c))); return f }
  const bare = (h: number) => (empty[h] ??= scene(h, seed))
  let last: Pose | undefined, before: Pose | undefined, now: Move | undefined, since = 0

  /** One move flows into the next. */
  function draw(critter: Critter, move: Move, secs: number, hurt = false, free = 99) {
    if (move !== now) { before = last; since = secs; now = move }
    const c = form(critter), h = 2 * lines(c.stage, free), t = still ? 0 : secs, s = still ? 0 : secs - since
    const floor = h - FRONT, room = Math.max(0, (W - c.wide) / 2 - 1.5), px = bare(h).slice()
    let p = poseOf(c.name, move, move === "idle" ? t : s, seed, room)
    if (before && s < 0.35 && !still) p = blend(before, p, ease(s / 0.35))
    last = p
    const put: Put = (x, y, col, k = 1) => { x = Math.round(x); y = Math.round(y); if (x >= 0 && x < W && y >= 0 && y < h) px[y * W + x] = k < 1 ? mix(px[y * W + x], col, k) : col }
    const cx = (W - 1) / 2 + p.x - (SIGNED.has(move) ? room * 0.8 : 0), art = cx - c.mid
    motes(put, h, t, seed)
    if (c.name === "Pathwright") { // its lamp lights the tank
      const lx = art + 32 + (p.parts.lamp?.[0] ?? 0), ly = floor - 44 + 25 - p.up
      for (let y = 0; y < h; y++) for (let x = 0; x < W; x++) { const d = Math.hypot(x - lx, y - ly); if (d < 12) put(x, y, 0x8d9468, (1 - d / 12) * (0.42 + 0.08 * sin(t, 3.1) + 0.2 * p.power)) }
    }
    if (c.name === "Forgehulk") for (const ax of [15, 29]) for (let i = 0; i < 4; i++) { // smoke
      const q = (t * (p.power ? 0.9 : 0.4) + i / 4 + ax) % 1, sx = art + ax + 2 * Math.sin(q * 5 + i), sy = floor - 44 + 14 - q * 9
      if (q < 0.9) { put(sx, sy, mix(0x59605a, 0x2a302a, q)); if (q > 0.3) put(sx + 1, sy, mix(0x4c534d, 0x2a302a, q)) }
    }
    if (move === "special") trick(put, s, cx, floor, c, true)
    const g = posed(c, p, t, hurt, move === "hatching" ? (still ? CRACKS.length : cracked(s)) : 0), top = g.findIndex((row) => row.some((ch) => ch !== ".")), up = Math.min(Math.round(p.up), top - (N - PAD) + floor), shadow = c.wide * 0.52 * (1 - clamp(p.up / 16, 0, 0.6))
    for (let x = Math.ceil(cx - shadow); x <= cx + shadow; x++) { put(x, floor - 1, 0x111411, 0.62); if (Math.abs(x - cx) < shadow * 0.8) put(x, floor, 0x111411, 0.62) }
    const ox = Math.round(art) - PAD
    let l = W, r = 0
    for (const row of g) for (let x = 0; x < N; x++) if (row[x] !== ".") { l = Math.min(l, x + ox); r = Math.max(r, x + ox) }
    const fix = p.out ? 0 : l < 0 ? -l : r > W - 1 ? W - 1 - r : 0 // never through the glass
    g.forEach((row, y) => row.forEach((ch, x) => { if (ch !== ".") put(x + ox + fix, y - (N - PAD) + floor - up, PAINT[ch]) }))
    front(put, h, t, seed, move === "special" || move === "happy" || move === "waiting" ? 0.8 * sin(t, 1.6) : 0)
    signs(put, move, s, move === "Scout" || move === "Maker" ? cx - p.x : cx, floor, c)
    if (move === "special") trick(put, s, cx, floor, c, false)
    return { px, done: s >= (TAKES[move] ?? Infinity) }
  }

  /** One form turns into the next, at the size of the higher tank by then. t: seconds since it began. shown: the new form stands there. Nothing flashes: light only swells and fades. */
  function evolve(was: Critter, to: Critter, t: number, free = 99): { px: number[]; shown: boolean; done: boolean } {
    const E = EVO, a = form(was), b = form(to), low = lines(a.stage, free), h = 2 * Math.round(low + (lines(b.stage, free) - low) * clamp(t / 1.5, 0, 1)), floor = h - FRONT, mid = (W - 1) / 2
    if (t >= E.show) return { px: draw(to, t < E.show + SPECIAL ? "special" : "happy", t, false, free).px, shown: true, done: t >= E.end }
    now = undefined; last = undefined
    const px = bare(h).slice(), put: Put = (x, y, col, k = 1) => { x = Math.round(x); y = Math.round(y); if (x >= 0 && x < W && y >= 0 && y < h) px[y * W + x] = k < 1 ? mix(px[y * W + x], col, k) : col }
    motes(put, h, t, seed)
    const dark = key(t, [0, 0], [1.4, 0.62], [E.ball, 0.7], [E.ball + 0.12, 0], [E.show, 0]); for (let i = 0; i < px.length; i++) px[i] = mix(px[i], 0x0c0f0c, dark)
    const cy = floor - (a.high + (b.high - a.high) * ease((t - E.melt) / (E.morph - E.melt))) / 2
    // a pillar of light, and rings that climb it
    const beam = key(t, [1.2, 0], [2.8, 0.5], [E.morph, 0.75], [E.ball, 0.15], [E.ball + 0.1, 0.9, out], [E.fall + 0.4, 0]), bw = key(t, [1.2, 2], [E.melt, 9], [E.morph, 14], [E.ball, 3], [E.ball + 0.25, 20, out], [E.show, 20])
    for (let y = 0; y < floor; y++) for (let x = 0; x < W; x++) { const d = Math.abs(x - mid) / bw; if (d < 1) px[y * W + x] = mix(px[y * W + x], 0x9cc894, beam * (1 - d) ** 1.4 * (0.7 + 0.3 * Math.sin(y * 0.9 + t * 14))) }
    if (t < E.ball) for (let i = 0; i < 26; i++) { const sp = 0.35 + 0.12 * t, q = (t * sp + hash(i, 21)) % 1, an = hash(i, 22) * TAU + q * 3.5, d = (1 - into(q)) * 24; if (t > 0.2) put(mid + Math.cos(an) * d, cy + Math.sin(an) * d * 0.9, mix(0x4a6045, 0xf3f1d2, q), clamp(t, 0, 1)) }
    if (t > E.charge && t < E.ball) for (let i = 0; i < 3; i++) { const q = (t * 0.7 + i / 3) % 1, y = floor - q * (floor - 2), rx = 15 - 5 * q; for (let k = 0; k < 44; k++) { const an = (k / 44) * TAU; if (Math.sin(an) > -0.2) put(mid + Math.cos(an) * rx, y + Math.sin(an) * 2, GLOW, 0.75 * Math.sin(q * Math.PI)) } }
    if (t < E.melt) { // it crouches, trembles harder and harder, and light climbs up its body
      const p = blend(living(a.name, t), poseOf(a.name, "ready", 1.5, seed, 0), clamp(t / 1.6, 0, 1)), amp = key(t, [0, 0], [E.melt, 1.6]); p.x = Math.round(amp * sin(t, 5.5)); p.sy = -1.5 * clamp(t, 0, 1); p.up = key(t, [1.4, 0], [E.melt, 2]); p.shut = t > 0.5 ? 1 : 0; p.look = 0; p.face = 1
      const g = posed(a, p, t, false, CRACKS.length), rise = key(t, [1.1, -2], [E.melt, a.high + 3]), ox = Math.round(mid - a.mid + p.x) - PAD
      for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) { const ch = g[y][x]; if (ch === ".") continue; const d = N - PAD - 1 - y, k = clamp((rise - d) / 3, 0, 1); put(x + ox, y - (N - PAD) + floor - Math.round(p.up), mix(PAINT[ch], GLOW, k)) }
    } else if (t < E.ball) { // one body of light flows from the old shape into the new one, then draws itself together
      const k = ease((t - E.melt) / (E.morph - E.melt)), k2 = clamp(k + 0.16 * sin(t, 1.1) * Math.sin(k * Math.PI), 0, 1), ball = into((t - E.morph) / (E.ball - E.morph)), swell = 0.9 * sin(t, 1.4) + 0.5
      const old = (a.shape[h] ??= field(a, h)), next = (b.shape[h] ??= field(b, h))
      for (let y = 0; y < h; y++) for (let x = 0; x < W; x++) { const i = y * W + x, bx = Math.hypot(x - mid, y - cy) - 5.5 - sin(t, 4) * 0.7, m = old[i] + (next[i] - old[i]) * k2 + 0.7 * Math.sin(x * 0.8 + t * 6) * Math.sin(y * 0.7 - t * 5) - swell * Math.sin(k * Math.PI), d = m + (bx - m) * ball; if (d < 0) px[i] = d > -1.4 ? 0x9cc894 : d > -3 ? GLOW : 0xf3f9e6; else if (d < 3.5) px[i] = mix(px[i], 0x9cc894, 0.55 * (1 - d / 3.5)) }
    } else { // it bursts, and the new one drops out of the light
      const s = t - E.ball, ring = out(s / 0.9) * 30, shake = Math.round(1.6 * Math.exp(-5 * Math.max(0, t - E.fall)) * sin(t, 7) * (t > E.fall ? 1 : 0))
      if (s < 0.9) for (let i = 0; i < 120; i++) { const an = (i / 120) * TAU; for (const [o, k] of [[0, 0.95], [-1.5, 0.5], [-3, 0.25]]) put(mid + Math.cos(an) * (ring + o), cy + Math.sin(an) * (ring + o) * 0.85, GLOW, k * (1 - s / 0.9)) }
      for (let i = 0; i < 34; i++) { const life = 0.7 + hash(i, 33) * 1.1; if (s > life) continue; const an = hash(i, 31) * TAU, v = 14 + hash(i, 32) * 26; spark(put, mid + Math.cos(an) * v * s, cy + Math.sin(an) * v * s * 0.8 + 9 * s * s, s / life, i % 3 ? 1 : 2) }
      const p = living(b.name, t, 0.4); p.up = key(t, [E.ball, 9], [E.ball + 0.35, 11, out], [E.fall, 0, into]); const land = t - E.fall; p.sy = land < 0 ? 1.6 : -4.2 * Math.exp(-6 * land) * Math.cos(TAU * 2.2 * land); swing(p, b.name, 0, land < 0 ? -2 : 3 * spring(land, 2.2, 4)); flap(p, b.name, t, 2, land < 0 ? 2 : 0)
      p.up = Math.min(p.up, Math.max(0, floor - b.high - 2))
      const g = posed(b, p, t), wash = key(t, [E.fall - 0.1, b.high + 4], [E.show - 0.1, -3]), ox = Math.round(mid - b.mid) - PAD
      for (let x = Math.ceil(mid - b.wide * 0.42); x <= mid + b.wide * 0.42; x++) put(x, floor - 1, 0x111411, 0.62)
      for (let y = 0; y < N; y++) for (let x = 0; x < N; x++) { const ch = g[y][x]; if (ch === ".") continue; const d = N - PAD - 1 - y, k = clamp((wash - d) / 3, 0, 1); put(x + ox, y - (N - PAD) + floor - Math.round(p.up) + shake, mix(PAINT[ch], ch === "c" ? 0x9cc894 : GLOW, k)) }
      if (land > 0 && land < 0.7) for (let i = 0; i < 14; i++) { const d = i % 2 ? 1 : -1, v = 8 + hash(i, 41) * 20; put(mid + d * (b.wide * 0.3 + v * out(land) * 0.8), floor - 1 - hash(i, 42) * 5 * land * 2, mix(0x7d8471, 0x2c342b, land / 0.7)) }
    }
    front((x, y, col) => put(x, y, mix(col, 0x0c0f0c, dark)), h, t, seed, t > E.ball && t < E.show ? 2 * spring(t - E.ball, 1.5, 2.5) : 0)
    return { px, shown: false, done: false }
  }
  return { draw, evolve }
}
