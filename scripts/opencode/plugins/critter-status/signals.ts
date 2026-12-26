// From what goes on in a chat to the one state that the critter shows.
import { normalize } from "node:path/posix"
import type { State } from "./critter"

export type Part = { name: string; status: string; exit?: number; input: any }
export type Habits = { tools: Record<string, string>; programs: Record<string, string>; documents: string[]; lead: string; test: string }
type Habit = "Scout" | "Maker" | "Keeper" | null

// The same as in scripts/critters/read.py, which says what each is for; tests/habits-cases.json holds the two together.
const PART = /(\d|&)?>{1,2}\s*(&\d|'[^']*'|"[^"]*"|[^\s;|&<>'"()]+)|(<<?-?\s*(?:'[^']*'|"[^"]*"|[^\s;|&<>'"()]+))|([;|&<>()\n])|('[^']*'|"[^"]*"|[^\s;|&<>'"()]+|['"])/g
const TO_BRAIN = /cd\s+['"]?(?:\.\/)?brain(?![^\s/'";&])/
const LAST = ["sed", "head", "tail", "awk"]

const inBrain = (path: string) => (normalize(path) + "/").startsWith("brain/")
const isIndex = (path: string) => !!path && normalize(path) === "brain/INDEX.md"
const bare = (word: string) => word.replace(/^['"]+|['"]+$/g, "")
const find = (from: Record<string, string>, key: string) => (Object.hasOwn(from, key) ? (from[key] as Habit) : null)
function written(path: string, habits: Habits): Habit {
  if (inBrain(path)) return null
  const at = normalize(path)
  return at.startsWith("output/") && habits.documents.some((end) => at.toLowerCase().endsWith(end)) ? "Keeper" : "Maker"
}

const known = new Map<string, RegExp>()
const regexp = (source: string) => known.get(source) ?? known.set(source, new RegExp(source)).get(source)!

export function habitOf(part: Part, habits: Habits): { habit: Habit; test: boolean } {
  const text = (key: string) => (typeof part.input?.[key] === "string" ? part.input[key].replaceAll(process.cwd() + "/", "") : "")
  if (part.name === "shell") return command(text("command"), habits)
  const name = (part.name === "execute" && text("code").match(/\bbrowser_[a-z_]+/)?.[0]) || part.name
  let habit = find(habits.tools, name.startsWith("browser_") ? "browser_*" : name)
  if (habit === "Maker") habit = written(text("path"), habits)
  if (habit === "Scout" && isIndex(text("path"))) habit = null
  return { habit, test: false }
}

function command(all: string, habits: Habits): { habit: Habit; test: boolean } {
  const rest = all.replace(regexp(habits.lead), ""), words: string[] = []
  let into = ""
  for (const [, stream, file, , end, word] of rest.matchAll(PART)) {
    if (end || words.length === 50) break
    if (file) { if ((stream === undefined || stream === "1" || stream === "&") && !/^(&|\/dev\/)/.test(file)) into = bare(file) }
    else if (word) words.push(word.length > 1 ? bare(word) : word)
  }
  let [program = "", ...args] = words
  if (into && ["cat", "echo", "printf"].includes(program)) return { habit: written(into, habits), test: false }
  let brain = TO_BRAIN.test(all.slice(0, all.length - rest.length)) || (!!into && inBrain(into))
  while (program === "git" && (args[0] === "-C" || args[0] === "-c")) { brain ||= args[0] === "-C" && inBrain(args[1] ?? ""); args = args.slice(2) }
  const plain = args.filter((a) => a && !a.startsWith("-") && !/^[\d,-]+$/.test(a)), target = LAST.includes(program) ? plain.at(-1) : plain[0]
  const habit = find(habits.programs, program) ?? find(habits.programs, program.replace(/[\d.]+$/, "")) ?? (plain.length ? find(habits.programs, `${program} ${plain[0]}`) : null)
  if (brain || (habit === "Scout" ? target === "brain/INDEX.md" : plain.some(inBrain))) return { habit: null, test: false }
  return { habit, test: !!habit && regexp(habits.test).test(rest) }
}

/** What is left before the chat gets summarised, 0 to 100. percent: used so far. fresh: no reply yet. undefined: not known. */
export const stamina = (percent: number | undefined, fresh: boolean) => (percent !== undefined ? Math.max(0, 100 - percent) : fresh ? 100 : undefined)

/** parts: the chat's tool calls, oldest first. hurt: the last test failed. */
export function stateOf(s: { asking: boolean; running: boolean; parts: Part[]; stamina: number | undefined; habits: Habits }): { state: State; hurt: boolean } {
  const ended = s.parts.filter((p) => p.status === "completed" || p.status === "error"), failed = (p?: Part) => !!p && (p.status === "error" || !!p.exit)
  const last = ended.slice(-4), same = (p: Part) => p.name + JSON.stringify(p.input)
  const busy = s.running && s.parts.findLast((p) => !ended.includes(p)), habit = busy && habitOf(busy, s.habits).habit
  return {
    hurt: failed(ended.findLast((p) => habitOf(p, s.habits).test)),
    state: s.asking ? "waiting" : s.running && last.length === 4 && last.every((p) => failed(p) && same(p) === same(last[0])) ? "stuck" : habit || (s.running ? "thinking" : s.stamina !== undefined && s.stamina <= 15 ? "sleep" : "idle"),
  }
}
