// OpenCode plugin. The start of every chat (rules, tools, skills) takes the model 12 to 30 s to read, and a long chat pushes it out of
// the server's memory. So a new chat first loads it from disk: one file per mode, named by agent.sh, in the folder set by serve.sh.
// Chats that are carried on and helper agents are left alone. If anything here fails, the chat goes on as without it, only slower.
import { shared } from "./shared.js"

const file = { filename: process.env.CRITTER_START }
const model = (path, body) =>
  fetch("http://127.0.0.1:8080/" + path, { method: "POST", body: JSON.stringify(body) }).then((r) => r.json()).catch(() => {})
// Whether a saved file holds another number of tokens than the start: another chat's words are in it. False when the server does not say.
const other = (held, r, by) => Math.abs(held - r?.usage?.total_tokens) > by
const ready = {} // per chat: settles once its start is loaded

async function load(chat) {
  await model("completion", { prompt: "hi", n_predict: 1 }) // moves the open chat to the server's memory cache; loading would overwrite it
  const had = await model("slots/0?action=restore", file)
  // The same start with a neutral message: what gets saved holds none of the user's text and fits every project.
  const messages = [...shared(chat.messages), { role: "user", content: "hi" }]
  const start = () => model("v1/chat/completions", { ...chat, messages, stream: false, stream_options: undefined, max_tokens: 1, max_completion_tokens: 1 })
  let r = await start()
  // Saved when there is no file yet, or the rules changed since. The start's length differs a little per project, with the folder's name: hence 500.
  if (!(r?.timings?.prompt_n > 2000 || other(had?.n_restored, r, 500))) return
  // The server has one place for all: the request of a chat in another window can come in between, and its words would be saved. The file has some tokens more of its own: hence 8.
  // shortcut: three tries. If all are mixed up, the next new chat replaces the file by the check above, unless it is off by less than 500.
  for (let tries = 3; tries--; r = await start()) if (!other((await model("slots/0?action=save", file))?.n_saved, r, 8)) return
}

export default {
  id: "critter.session-start",
  setup: ({ session }) =>
    session.hook("http.request", async ({ kind, sessionID, request }) => {
      // The request for a name comes at the same moment. Let the chat go first, or the name takes the place of the loaded start.
      if (kind === "title") {
        await Bun.sleep(500)
        await ready[sessionID]
        return Bun.sleep(500)
      }
      if (kind !== "primary" || request.headers.has("x-opencode-parent-session-id")) return
      const chat = await request.clone().json()
      if (!chat.messages.some((m) => m.role === "assistant")) await (ready[sessionID] = load(chat).catch(() => {}))
    }, { providerID: "llamacpp" }),
}
