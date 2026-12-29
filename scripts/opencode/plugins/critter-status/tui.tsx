/** @jsxImportSource @opentui/solid */
// critter's part of the OpenCode screen: the way back to the launcher, the Tor and proxy switches, and the sidebar's critter, goal and status.
// Runs inside the agent's sandbox. Run tests/opencode-panels.test.py after an OpenCode update.
import { Plugin } from "@opencode/plugin/tui"
import { RGBA, TextAttributes } from "@opentui/core"
import { useTerminalDimensions } from "@opentui/solid"
import { ftruncateSync, readFileSync, readSync, writeFileSync, writeSync } from "node:fs"
import { totalmem } from "node:os"
import { createEffect, createMemo, createRoot, createSignal, For, on as when, onCleanup, onMount, Show } from "solid-js"
import { createBrain } from "./brain"
import { createTank, FPS, HATCH, INK, lines, W, type Move } from "./critter"
import { goalOf, instruction } from "./goal"
import { createMethhead, UNSANDBOXED } from "./methhead"
import { stamina, stateOf } from "./signals"

// Set by agent.sh. Not by ALL_PROXY, which a user's own shell can set, nor by port 9050, where Tor answers in open mode too.
const net = process.env.CRITTER_NET, on = { Tor: net === "tor" || net === "tor-proxy", Proxy: net === "proxy" || net === "tor-proxy" }, perf = process.env.AGENT_PERF === "1"
const still = process.env.CRITTER_STILL === "1" // the user wants less motion
// Where a switch is asked for; the launcher reads it once OpenCode has closed. Unset in a window too small for the launcher: no switches.
const REQUEST = process.env.CRITTER_SWITCH, to = (name) => (on[name] ? "off" : "on")
const MODEL = "http://127.0.0.1:8080"
/** 0xRRGGBB as the drawing engine wants it. */
const ink = (n) => RGBA.fromInts(n >> 16, (n >> 8) & 255, n & 255)
// The panels paint their own background, so a light theme reads the same.
const G = Object.fromEntries(Object.entries(INK).map(([name, n]) => [name, ink(n)]))
const STAGES = ["Egg", "Baby", "Teen", "Adult", "Titan", "Myth"], WORDS = { waiting: "NEEDS YOU", stuck: "GOING IN CIRCLES", sleep: "WORN OUT", hatching: "HATCHING" }
const NO_GOAL = "None yet. Tell the AI your goal and ask it to save it."
/** The row of an MCP connector by its state: words and colour. A disabled one has none. */
const CONNECTOR = { connected: ["● connected", G.text], pending: ["○ connecting", G.text], failed: ["○ error", G.warn], needs_auth: ["○ sign in", G.warn] }

const sh = (...cmd) => new Response(Bun.spawn(cmd, { stderr: "ignore" }).stdout).text()
const get = (path) => fetch(MODEL + path, { signal: AbortSignal.timeout(2500) }).then((r) => r.text())

/** Memory as scripts/dash/status.py counts it. */
async function memory() {
  const vm = await sh("vm_stat")
  const n = (k) => Number(vm.match(new RegExp(k + ":?\\s+(\\d+)"))?.[1] ?? 0)
  const used = (n("Pages active") + n("Pages wired down") + n("Pages occupied by compressor")) * n("page size of")
  return [used, totalmem()].map((b) => Math.round(b / 2 ** 30))
}

/** The first sentence, at most 100 characters: the sidebar's goal. The pop-up shows all of it. After a short word a dot ends none: "1.", "Dr.". */
function short(text) {
  const line = text.split("\n")[0], s = line.match(/^.*?\p{L}{4}[.!?](?=\s|$)/u)?.[0] ?? line
  return s.length > 100 ? s.slice(0, 99).replace(/\s+\S*$/, "") + "…" : s
}

/** The rows that a text takes in a panel, which has 34 columns for it. */
const wrapped = (text) => text.split(" ").reduce(([rows, at], w) => (at && at + 1 + w.length > 34 ? [rows + 1, w.length] : [rows, at + (at && 1) + w.length]), [1, 0])[0]

/** Whether something has been true for so many seconds on end. */
const lasts = (is, secs) => {
  const [long, setLong] = createSignal(false), now = createMemo(is)
  createEffect(() => { setLong(false); if (now()) { const end = setTimeout(() => setLong(true), secs * 1000); onCleanup(() => clearTimeout(end)) } })
  return long
}

export default Plugin.define({
  id: "critter.status",
  // OpenCode runs this outside of Solid, so only a root of its own gets cleaned up: by what this returns, when the plugin is turned off or loaded again.
  setup: (ctx) => createRoot((dispose) => {
    const [mem, setMem] = createSignal(), [up, setUp] = createSignal(), [tps, setTps] = createSignal(0), [noted, setNoted] = createSignal() // noted: the goal in the notes, undefined until they were read
    const brain = createBrain(), methhead = createMethhead(ctx, { goal: noted, up })
    /** The goal that counts: in methhead mode the one that the user confirmed. */
    const goal = () => methhead.goal() ?? noted() ?? ""
    const poll = () => {
      brain.poll().catch(() => {})
      memory().then(setMem).catch(() => {})
      // Later on, a file that is empty or gone is one that is being written. give() again: OpenCode may not have answered the last time.
      Bun.file("brain/INDEX.md").text().catch(() => "").then((md) => { if (md || noted() === undefined) setNoted(goalOf(md)); give() }).catch(() => {})
      // /health answers at once even while the model reads a long chat; /metrics may not, so it only gives the speed.
      get("/health").then((t) => setUp(t.includes('"ok"')), () => setUp(false))
      get("/metrics").then((t) => setTps(Math.round(Number(t.match(/^llamacpp:predicted_tokens_seconds\s+(\S+)/m)?.[1] ?? 0)))).catch(() => {})
    }
    poll()
    const timer = setInterval(poll, 3000)
    onCleanup(() => clearInterval(timer))

    // The critter, from a file that agent.sh leaves open for OpenCode alone (9). Without one there is no critter, and the context box is
    // there. A second one (8) has the number of the last evolution that was watched.
    const [pet, setPet] = createSignal(), [seen, setSeen] = createSignal(0), page = Buffer.alloc(1 << 18)
    const [told, setTold] = createSignal() // the last evolution that was watched
    const drawn = (c) => c?.mini?.length && c.art?.length
    const due = () => (pet()?.moves ?? []).filter((m) => m.n > seen())
    /** The critter as the user knows it: the old form until the change was watched. */
    const form = () => due()[0]?.from ?? pet()
    /** Only the egg hatches by itself, every later evolution has a button. */
    const hatches = () => due()[0]?.n === 1
    /** A tank of this project's own: what grows in it stays the same. */
    const tank = () => createTank(parseInt(pet().key, 16) % 1e6 || 1, still)
    /** Seconds for the drawings. Not from 0, so that the critter does something else each time. */
    const from = 1000 * Math.random(), clock = () => from + performance.now() / 1000
    const read = (from) => page.toString("utf8", 0, readSync(from, page, 0, page.length, 0))
    let text = ""
    const look = () => {
      try {
        const now = read(9)
        if (now !== text) {
          text = now // half of it, when it is just being written: the last good one stays
          const found = JSON.parse(now)
          if (drawn(found) && found.habits) setPet({ ...found, moves: (found.moves ?? []).filter((m) => drawn(m?.old) && drawn(m.new))
            .map((m) => ({ ...m, from: { ...m.old, name: m.from, stage: m.n - 1 }, to: { ...m.new, name: m.to, stage: m.n } })) })
        }
        const newest = pet()?.moves?.at(-1)?.n ?? 0
        if (newest) try { const n = read(8).trim(); if (/^\d+$/.test(n) && n <= newest) setSeen((was) => Math.max(was, n)) } catch {} // another window may have shown it
      } catch {}
    }
    look()
    const looking = setInterval(look, 1000)
    onCleanup(() => clearInterval(looking))
    /** Notes that an evolution was watched, so that its button goes. */
    const watched = (move) => {
      setTold(move)
      if (move.n <= seen()) return
      setSeen(move.n)
      try { writeSync(8, String(move.n), 0); ftruncateSync(8, String(move.n).length) } catch {} // its button may come back after the next start
    }

    const stash = () => { try { return readFileSync(`${process.env.XDG_STATE_HOME}/opencode/prompt-stash.jsonl`, "utf8") } catch { return "" } }
    /** A half-typed message, which leave() put into OpenCode's own stash, goes back into the message box. */
    const unstash = () => {
      try {
        const last = JSON.parse(stash().trim().split("\n").at(-1))
        // shortcut: fresh means ours, an older one was stashed by hand; if that goes wrong, pass the launcher a mark. The wait: the box must be drawn.
        if (Date.now() - last.timestamp < 600_000) setTimeout(() => ctx.renderer.currentFocusedEditor?.plainText || ctx.keymap.dispatch("prompt.stash.pop"), 500) // not over what is typed by now
      } catch {} // nothing stashed
    }
    // From the launcher: go on with the last chat, or after a switch with the one that was open ("new": the start screen). The sidebar is in
    // a chat only, so a critter's project without one gets an empty chat. OpenCode's own --continue shows an error in a project with none.
    const chat = process.env.CRITTER_CHAT, home = () => ctx.ui.router.current().type === "home"
    // Text in the start page's box does not come along to a chat, so with any there the start page stays. A message that is just being sent
    // from it is still in the box.
    const untouched = () => home() && !ctx.renderer.currentFocusedEditor?.plainText
    const open = async () => {
      const at = { location: { directory: process.cwd() } }, asked = chat && (await ctx.client.session.get({ sessionID: chat }).catch(() => {}))
      let s = asked || (await ctx.client.session.list({ limit: 1, order: "desc", parentID: null, archived: false, directory: process.cwd() })).data[0]
      if (!s && pet() && untouched()) { // with its agent and model named, no "Switched" lines appear above the first message
        const { providerID, id } = (await ctx.client.model.default(at)).data
        s = await ctx.client.session.create({ ...at, agent: "build", model: { providerID, id } })
        // Typed while it was being made: it goes again, or it would be the newest one and open next time.
        if (!untouched()) return ctx.client.session.remove({ sessionID: s.id })
      }
      if (s && untouched()) ctx.ui.router.navigate({ type: "session", sessionID: s.id })
    }
    if (home()) { // else the plugin was loaded again, in an open chat
      if (process.env.CRITTER_UI === "1" && chat !== "new") open().catch(() => {}).then(unstash)
      else unstash()
    }

    // The buttons themselves carry the warning: OpenCode's pop-up message would cover the sidebar's.
    const [asked, setAsked] = createSignal("")
    let forget, closing
    /** what: "projects", or the switch to turn ("Tor", "Proxy"). A warning counts for what was pressed only. */
    const leave = (what) => {
      if (closing) return
      if (ctx.data.session.active().length && asked() !== what) {
        clearTimeout(forget)
        forget = setTimeout(() => setAsked(""), 5000)
        return setAsked(what)
      }
      if (what !== "projects") {
        try { writeFileSync(REQUEST, `${what.toLowerCase()} ${to(what)} ${here() ?? "new"}`) }
        catch (e) { return ctx.ui.toast.show({ variant: "error", title: `${what} was not switched`, message: String(e?.message ?? e) }) }
      }
      closing = true
      const before = stash(), end = Date.now() + 500
      ctx.keymap.dispatch("prompt.stash") // a half-typed message; does nothing when the box is empty
      // OpenCode may write the stash a moment later: close a tick after the file has changed (its lock is let go by then), or at the limit.
      const wait = (saved) => setTimeout(() => {
        if (!saved && Date.now() < end) return wait(stash() !== before)
        ctx.renderer.setTerminalTitle("") // this and the next line are OpenCode's app.exit, which a question of the AI or a permission prompt would catch
        ctx.renderer.destroy()
      }, 50)
      wait()
    }

    /** The chat on the screen; none on the start screen. */
    const here = () => { const at = ctx.ui.router.current(); return at.type === "session" ? at.sessionID : undefined }

    const given = new Map() // per chat: the goal that it last got in this run
    /** Gives the goal to the chat on the screen, as an instruction that OpenCode repeats after a summary. Not before its first reply: every
     *  project shares the saved start (scripts/session-start). Only a new text, as each one is more for the model to read. */
    const give = () => {
      const id = here() && ctx.data.session.root(here()), text = goal(), entry = ctx.client.session.instructions.entry
      if (!id || noted() === undefined || given.get(id) === text || !ctx.data.session.message.list(id)?.some((m) => m.type === "assistant")) return
      given.set(id, text)
      const at = { sessionID: id, key: "critter.goal" }
      ;(text ? entry.put({ ...at, value: instruction(text) }) : entry.remove(at)).catch(() => given.delete(id))
    }
    createEffect(give)
    createEffect(when(noted, (now, was) => { // in methhead mode the chat says it
      if (was !== undefined && methhead.goal() === undefined) ctx.ui.toast.show({ title: "The project's goal has changed", message: short(now) || NO_GOAL, variant: "info" })
    }))

    const mode = (id) => {
      if (ctx.data.session.status(id) !== "running") return "idle"
      const part = ctx.data.session.message.list(id).findLast((m) => m.type === "assistant" && !m.time.completed)?.content.at(-1)
      return part && part.type !== "reasoning" ? "doing" : "thinking" // a tool or the answer; else reading and reasoning
    }

    /** Letting go of a text selection here is no click. The buttons' own text is not selectable, as a quick second press would select a word. */
    const click = (run) => () => { if (!ctx.renderer.getSelection()?.getSelectedText()) run?.() }
    /** Two pixel rows as one line of underlined lower half blocks, as pixels() in ui.py. */
    const paint = (at, to, px, wide) => px.forEach((c, i) => {
      const x = i % wide, y = Math.floor(i / wide)
      if (y % 2 === 0) to.setCell(at.screenX + x, at.screenY + y / 2, "▄", ink(px[i + wide]), ink(c), TextAttributes.UNDERLINE)
    })
    /** onEdge: a click on its lower edge only. ink: another colour for its edge and titles. */
    const Panel = (p) => <box border borderStyle="double" borderColor={p.ink ?? G.frame} title={` ${p.title} `} titleColor={p.ink ?? G.text} paddingLeft={p.pad ?? 1} flexShrink={0}
      bottomTitle={p.more} bottomTitleAlignment="right" onMouseUp={p.onEdge ? function (e) { if (e.y === this.screenY + this.height - 1) click(p.onEdge)() } : click(p.onClick)}>{p.children}</box>
    const Row = (p) => <box flexDirection="row" onMouseUp={click(p.onClick)}><text width={13} fg={G.quiet}>{p.name}</text><text wrapMode="none" fg={p.fg ?? G.text}>{p.value}</text></box>
    const Switch = (p) => <Row name={p.name} value={p.on ? "ON" : "OFF"} fg={p.on ? G.text : G.quiet} />
    /** A switch with its button. Its name, ON or OFF, the button or the warning: 13 + 4 + 17 columns. */
    const Turn = (p) => <box flexDirection="row"><box width={17}><Switch name={p.name} on={on[p.name]} /></box>
      <Show when={REQUEST}><text wrapMode="none" selectable={false} fg={asked() === p.name ? G.warn : G.text} onMouseUp={click(() => leave(p.name))}>{asked() === p.name ? "[stop the reply?]" : `[turn ${to(p.name)}]`}</text></Show></box>

    /** What the chat's size comes from: its last reply, or a summary after that, which leaves the size open. None that was undone. */
    const sized = (id) => {
      const chat = ctx.data.session.get(id), all = ctx.data.session.message.list(id) ?? [], undone = chat?.revert ? all.findIndex((m) => m.id === chat.revert.messageID) : -1
      return (undone < 0 ? all : all.slice(0, undone)).findLast((m) => (m.type === "assistant" && m.tokens) || (m.type === "compaction" && m.status === "completed"))
    }
    /** The chat's size, counted as OpenCode does. max: where it is summarised, the context less the buffer of opencode.jsonc, or of
     *  scripts/agent.sh for a smaller context. */
    const used = (id) => {
      const chat = ctx.data.session.get(id), m = sized(id)
      const size = ctx.data.location.model.list(chat?.location)?.find((x) => x.providerID === m?.model?.providerID && x.id === m.model.id)?.limit.context
      if (m?.type !== "assistant" || !size) return
      // shortcut: a CTX of 26,000 or less, set by hand, shows a max below zero; the installer saves 65,536 or more.
      const max = size - (size < 262144 ? 26000 : 62144)
      const t = m.tokens, n = t.input + t.output + t.reasoning + t.cache.read + t.cache.write
      if (n > 0) return { n, max, percent: Math.round((n / max) * 100) }
    }
    const Context = (p) => {
      const now = createMemo(() => used(p.id))
      return <Panel title="CONTEXT">
        <box height={1} marginRight={1} backgroundColor={G.track}><box height={1} width={`${Math.min(100, now()?.percent ?? 0)}%`} backgroundColor={G.text} /></box>
        <text wrapMode="none" fg={now() ? G.text : G.quiet}>{now() ? `${now().n.toLocaleString("en")} of ${now().max.toLocaleString("en")} tokens (${now().percent}%)` : "Counted after the next reply"}</text>
      </Panel>
    }

    const calls = (id) => (ctx.data.session.message.list(id) ?? []).flatMap((m) => (m.type === "assistant" ? m.content : [])).filter((c) => c.type === "tool")
      .map((c) => ({ name: c.name, status: c.state.status, exit: c.state.metadata?.exit, input: c.state.input }))
    /** Stands beside its name when it can evolve. The click is not one on the box around it, which opens its page. */
    const Evolve = (p) => <text wrapMode="none" selectable={false} flexShrink={0} fg={G.screen} bg={G.text} onMouseUp={(e) => { e.stopPropagation(); click(p.run)() }}>{" Evolve "}</text>
    /** Its name and stage. */
    const called = () => (form().stage ? `${form().name}, ${STAGES[form().stage]}` : form().name)
    const changing = (move) => `${move.from.name} is ${move.n === 1 ? "hatching" : "evolving"}`
    /** What plays in a tank: the evolution that was asked for, or else a move. free: the lines there are for it. idle: the state and whether it is hurt. */
    const createPlay = (free, idle) => {
      const drawing = tank(), [now, setNow] = createSignal(), [shown, setShown] = createSignal(false), [tall, setTall] = createSignal(lines(form().stage, free())) // now: the evolution that plays. shown: its new form is there
      let box, next, pic, was = "", began = 0, once: Move | "" = ""
      const play = (move) => { if (still) { watched(move); return setShown(true) } began = clock(); setShown(false); setNow(move) }
      const step = () => {
        const { state, hurt } = idle(), change = now()
        let calm = false
        if (change) {
          pic = drawing.evolve(change.from, change.to, clock() - began, free())
          if (pic.shown && !shown()) { setShown(true); watched(change) }
          if (pic.done) setNow()
        } else {
          if (still || state === "waiting" || state === "hatching") once = ""
          const move = once || (state === "idle" && due().length ? "ready" : state)
          calm = move === "idle"
          pic = drawing.draw(form(), move, clock(), hurt, free())
          if (pic.done) once = ""
        }
        const all = pic.px.join()
        if (all !== was) { was = all; setTall(pic.px.length / W / 2); box?.requestRender() }
        next = setTimeout(step, (calm ? 2000 : 1000) / FPS) // half as often with nothing to do, to spare the battery
      }
      step()
      onCleanup(() => clearTimeout(next)) // so it costs nothing while it is hidden
      const Tank = () => <box ref={box} width={W} height={tall()} flexShrink={0} renderAfter={function (to) { paint(this, to, pic.px, W) }} />
      return { Tank, play, now, shown, happy: () => { once = "happy" }, eat: () => { once = "eat" } }
    }
    /** The critter in its tank, its name, and its stamina: how much room the chat has left. It shows what the AI is doing. */
    const Critter = (p) => {
      const left = createMemo(() => stamina(used(p.id)?.percent, !sized(p.id))), low = () => left() <= 15
      /** When the newest prompt was sent; none before the first. The egg stirs from the first one that it was there for. */
      const sent = createMemo(() => ctx.data.session.message.list(p.id)?.findLast((m) => m.type === "user")?.time.created)
      const stirs = () => hatches() || (!form().stage && sent() >= pet().laid * 1000), late = lasts(stirs, 30)
      const doing = createMemo(() => stateOf({ asking: ctx.data.session.family(p.id).some((s) => ctx.data.session.form.list(s)?.length || ctx.data.session.permission.list(s)?.length),
        running: ctx.data.session.status(p.id) === "running", parts: calls(p.id), stamina: left(), habits: pet().habits }))
      const is = createMemo(() => (stirs() && (hatches() || !late()) && doing().state !== "waiting" ? { ...doing(), state: "hatching" } : doing()))
      const size = useTerminalDimensions()
      /** What the goal and the status leave: 3 rows are around the panels, 15 are their edges and the rows that are always there. */
      const free = () => size().height - 18 - wrapped(short(goal()) || NO_GOAL) - connectors(p.id).length - !!UNSANDBOXED - !form().stage // an egg has a text of two rows in place of its stamina
      const { Tank, play, now, shown, happy, eat } = createPlay(free, is)
      const cracked = lasts(() => is().state === "hatching", HATCH + 0.2) // the tank may draw the first crack that much later
      createEffect(() => { if (cracked() && is().state === "hatching" && hatches() && !now()) play(due()[0]) })
      const title = () => `${methhead.on(p.id) ? "METHHEAD, " : ""}${now()?.n > 1 ? "EVOLVING" : now() && is().state !== "waiting" ? "HATCHING" : WORDS[is().state] ?? mode(p.id).toUpperCase()}`
      createEffect(when(() => pet().done, (now, before) => { if (now > before) happy() }))
      createEffect(when(() => { const m = ctx.data.session.message.list(p.id)?.findLast((m) => m.type === "compaction"); return [m?.id, m?.status] }, ([id, now], before) => { if (id === before?.[0] && now === "completed" && before[1] !== now) eat() }))
      return <Panel title={title()} more=" ► LIFE " pad={0} onClick={() => openCompanion(p.id)}>
        <Tank />
        <box paddingLeft={1}>
          <box flexDirection="row" justifyContent="space-between" paddingRight={1}><text wrapMode="none" fg={G.text}><b>{!now() ? called() : shown() ? `It became ${now().to.name}!` : changing(now())}</b></text>
            <Show when={due().length && !hatches() && !now()}><Evolve run={() => play(due()[0])} /></Show></box>
          <Show when={form().stage} fallback={<text height={2} wrapMode="word" fg={G.quiet}>{stirs() ? "Something is moving in there." : `Send ${sent() ? "a" : "your first"} prompt to hatch your critter`}</text>}><box flexDirection="row" height={1}><text width={8} fg={G.quiet}>Stamina</text>
            <Show when={left() !== undefined} fallback={<text wrapMode="none" fg={G.quiet}>after the next reply</text>}>
              <box width={20} height={1} backgroundColor={G.track}><box width={Math.round(left() / 5)} height={1} backgroundColor={low() ? G.warn : G.text} /></box>
              <text wrapMode="none" fg={low() ? G.warn : G.text}>{`${left()}%`.padStart(5)}</text>
            </Show></box></Show>
        </box>
      </Panel>
    }

    /** Behind a click on the critter: all of it, large, and what is known about it. An evolution can play here too. */
    const Companion = (p) => {
      const size = useTerminalDimensions(), high = () => Math.max(8, Math.floor(size().height * 0.6)), { Tank, play, now, shown } = createPlay(() => high(), () => ({ state: hatches() ? "hatching" : "idle", hurt: false }))
      const left = createMemo(() => stamina(used(p.id)?.percent, !sized(p.id)))
      const Fact = (f) => <box flexDirection="row"><text width={11} flexShrink={0} fg={G.quiet}>{f.name}</text><text flexGrow={1} flexShrink={1} flexBasis={0} wrapMode="word" fg={f.fg ?? G.text}>{f.value}</text></box>
      const Press = (b) => <text wrapMode="none" selectable={false} fg={G.text} onMouseUp={click(b.run)}>{b.children}</text>
      const hint = () => (pet().stage > 4 ? "It is content." : "Something in there is listening.")
      return <box backgroundColor={G.screen} marginTop={-1} paddingLeft={2} paddingRight={2} paddingTop={1} paddingBottom={1} gap={1}>
        <box flexDirection="row" justifyContent="space-between"><text fg={G.text}><b>{called()}</b></text><text fg={G.quiet}>{"↑↓ scroll   esc close"}</text></box>
        <scrollbox focused maxHeight={high()} contentOptions={{ minHeight: 0 }} scrollbarOptions={{ visible: false }}>
          <box flexDirection="row" gap={2}>
            <Tank />
            <box flexGrow={1} flexShrink={1} flexBasis={0}>
              <Fact name="Stamina" value={left() === undefined ? "after the next reply" : `${left()}%`} fg={left() <= 15 ? G.warn : G.text} />
              <Show when={used(p.id)}><Fact name="" value={`${used(p.id).n.toLocaleString("en")} of ${used(p.id).max.toLocaleString("en")} tokens`} /></Show>
              <Fact name="Stage" value={STAGES[form().stage]} />
              <Fact name="Age" value={pet().age_days === 1 ? "1 day" : `${pet().age_days} days`} />
              <Fact name="Traits" value={due().length ? "?" : pet().traits?.join(", ") || "none yet"} />
              <Show when={pet().mark}><Fact name="Marking" value={pet().mark} /></Show>
              <Show when={pet().ancestor}><Fact name="Ancestor" value={pet().ancestor + (pet().gift ? `, who passed on ${pet().gift}` : "")} /></Show>
              <Fact name="Ordeals" value={`${pet().ordeals} survived`} />
              <box height={1} />
              <text wrapMode="word" fg={G.quiet}>{now() && !shown() ? changing(now()) : hatches() ? changing(due()[0]) : due().length ? "It is ready to change." : told() ? `${told().from.name} became ${told().to.name}. ${told().why}` : hint()}</text>
              <Show when={!now()}><Show when={due().length && !hatches()} fallback={<Show when={told()}><Press run={() => play(told())}>[Replay]</Press></Show>}><box flexDirection="row"><Evolve run={() => play(due()[0])} /></box></Show></Show>
            </box>
          </box>
        </scrollbox>
      </box>
    }
    const openCompanion = (id) => { ctx.ui.dialog.show(() => <Companion id={id} />); ctx.ui.dialog.set({ size: "large", centered: true }) }

    /** Behind a click on the goal: all of it, and the chat's latest summary. In OpenCode's own colours, as it is there to be read. */
    const Summary = (p) => {
      const size = useTerminalDimensions(), c = ctx.theme.text
      const when = p.last ? `, ${new Date(p.last.time.created).toLocaleString("en-AU", { dateStyle: "short", timeStyle: "short" })}` : ""
      const lines = () => `${goal() || NO_GOAL}\n\n# Latest summary of this chat${when}\n\n${p.last?.summary.trim() ?? "None yet. One is written when the chat reaches its limit, or with /compact."}`.split("\n")
      return <box paddingLeft={3} paddingRight={3} paddingBottom={1} gap={1}>
        <box flexDirection="row" justifyContent="space-between"><text fg={c.base}><b>Goal and summary</b></text><text fg={c.muted}>{"↑↓ scroll   esc close"}</text></box>
        <scrollbox focused maxHeight={Math.max(8, Math.floor(size().height * 0.6))} contentOptions={{ minHeight: 0 }} scrollbarOptions={{ visible: false }}>
          <For each={lines()}>{(l) => <text wrapMode="word" fg={c.base}>{/^#+ /.test(l) ? <b>{l.replace(/^#+ /, "")}</b> : l || " "}</text>}</For>
        </scrollbox>
      </box>
    }
    // Asked of the server: the screen holds only the newest messages of a long chat.
    const openSummary = (sessionID) => ctx.client.message.list({ sessionID, type: "compaction", order: "desc", limit: 20 }).then((r) => {
      const last = r.data.find((m) => m.status === "completed" && m.summary.trim())
      ctx.ui.dialog.show(() => <Summary last={last} />)
      ctx.ui.dialog.set({ size: "large", centered: true })
    }).catch((e) => ctx.ui.toast.show({ variant: "error", title: "The summary did not load", message: String(e?.message ?? e) }))

    /** The chat's connectors, as OpenCode's own block found them; none until the list is loaded. */
    const connectors = (id) => (ctx.data.location.mcp.server.list(ctx.data.session.get(id)?.location) ?? []).filter((c) => CONNECTOR[c.status.status])

    /** OpenCode has no setting for these, so its own boxes are changed from here, before the first drawing: the chat's name above the
     *  panels is hidden, the whole sidebar has the panels' background, and the panels reach down to its foot. The name is known by its
     *  only part, a text that can be renamed; an OpenCode that is built differently stays as it is. */
    const fit = (panels) => onMount(() => {
      try {
        let scroll = panels
        while (!("scrollTop" in scroll)) scroll = scroll.parent
        const bar = scroll.parent, [name, , foot] = bar.getChildren(), [text, more] = name.getChildren()
        if (!("rename" in text) || more) return
        name.visible = false
        bar.paddingTop = 1
        foot.paddingTop = 0
        bar.backgroundColor = G.screen
        for (let at = panels; at !== scroll; at = at.parent) at.flexGrow = 1
        scroll.content.minHeight = "100%"
      } catch {}
    })

    ctx.ui.slot({ prepend: "sidebar.content", render: (at) => <box ref={fit} backgroundColor={G.screen}>
      <Show when={pet()}><Critter id={at.sessionID} /></Show>
      <box flexGrow={1} />
      <Panel title="GOAL" more=" ► SUMMARY " onClick={() => openSummary(at.sessionID)}><text wrapMode="word" fg={goal() ? G.text : G.quiet}>{short(goal()) || NO_GOAL}</text></Panel>
      <Panel title="STATUS" more={asked() === "projects" ? " ◄ Stop the reply? Press again " : " ◄ PROJECTS "} ink={asked() === "projects" ? G.warn : undefined} onEdge={() => leave("projects")}>
        <Show when={UNSANDBOXED}><Row name="Sandbox" value="SANDBOX OFF" fg={G.warn} /></Show>
        <Turn name="Tor" />
        <Turn name="Proxy" />
        <box flexDirection="row"><box width={17}><Switch name="Methhead" on={methhead.on(at.sessionID)} /></box>
          <text wrapMode="none" selectable={false} fg={G.text} onMouseUp={click(() => methhead.toggle(at.sessionID))}>{methhead.on(at.sessionID) ? "[turn off]" : "[turn on]"}</text></box>
        <Switch name="Performance" on={perf} />
        <Row name="Memory" value={mem() ? `${mem()[0]} of ${mem()[1]} GB` : "-"} />
        <Row name="AI model" value={up() === undefined ? "○ checking" : !up() ? "○ not answering" : tps() ? `● ${tps()} tok/s` : "● ready"} fg={up() === false ? G.warn : G.text} />
        <For each={connectors(at.sessionID)}>{(c) => <Row name={c.name.length > 12 ? c.name.slice(0, 11) + "…" : c.name}
          value={CONNECTOR[c.status.status][0]} fg={CONNECTOR[c.status.status][1]} onClick={() => ctx.keymap.dispatch("mcp.list")} />}</For>
        <Row name="Brain" value={brain.label()} />
      </Panel>
    </box> })
    // OpenCode's footer does not scroll, so this stays at the bottom. The margin: as wide as the panels above.
    ctx.ui.slot({ append: "sidebar.footer", render: (at) => <box marginRight={1} backgroundColor={G.screen}><Show when={!pet()}><Context id={at.sessionID} /></Show></box> })

    // Without the sandbox: whether the bottom line has 23 columns, for the button and SANDBOX OFF. A running reply leaves fewer at 80.
    const [room, setRoom] = createSignal(true)
    // Under the message box, at every window size, in OpenCode's own colours. While a reply runs, what does not fit beside "esc interrupt" wraps out of sight, the last first.
    ctx.ui.slot({ append: "prompt.footer.status", render: () => <box flexDirection="row" flexWrap="wrap" height={1} overflow="hidden" columnGap={2} minWidth={10} onSizeChange={UNSANDBOXED ? function () { setRoom(this.width >= 23) } : undefined} flexShrink={!asked() && here() && ctx.data.session.status(here()) === "running" ? 999 : 0}>
      <text wrapMode="none" selectable={false} fg={asked() ? ctx.theme.text.feedback.warning.base : ctx.theme.text.base} onMouseUp={click(() => leave("projects"))}>{!asked() ? (room() ? "◄ projects" : "◄") : `◄ stop the reply? again ${asked() === "projects" ? "to leave" : `for ${asked()}`}`}</text>
      <Show when={UNSANDBOXED}><text wrapMode="none" selectable={false} fg={ctx.theme.text.feedback.warning.base}>SANDBOX OFF</text></Show>{/* also in the reduced line: a window without the sidebar has no other sign */}
      <For each={mem() && !asked() ? [here() && methhead.on(here()) && "Methhead", Object.keys(on).filter((n) => on[n]).join("+"), perf && "Perf", `${mem()[0]}/${mem()[1]} GB`].filter(Boolean) : []}>{(t) => <text wrapMode="none" fg={ctx.theme.text.muted}>{t}</text>}</For>
    </box> })

    ctx.ui.slot({ append: "app", render: () => {
      ctx.keymap.layer(() => ({ mode: "global", commands: [{ id: "critter.projects", title: "Switch project", description: "Close this project and pick another",
        group: "critter", palette: true, bind: "<leader>p", slash: { name: "projects" }, run: () => leave("projects") },
        { id: "critter.methhead", title: `Turn methhead mode ${methhead.on(here()) ? "off" : "on"}`, description: "Work on the goal until it is met, with no questions",
          group: "critter", palette: true, slash: { name: "methhead" }, run: () => methhead.toggle(here()) },
        // For windows without the sidebar.
        ...(REQUEST ? Object.keys(on) : []).map((name) => ({ id: `critter.${name.toLowerCase()}`, title: `Turn ${name} ${to(name)}`, description: `Reopen the chat with ${name} ${to(name)}`,
          group: "critter", palette: true, slash: { name: name.toLowerCase() }, run: () => leave(name) }))] }))
      return null
    } })
    return dispose
  }),
})
