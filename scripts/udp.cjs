#!/usr/bin/env node
// Sends one UDP packet through the owner's proxy and prints each answer: udp [--hex] [--wait <seconds>] <host> <port>   (data on stdin)
// Only in a session with the proxy on, through the session's filter (scripts/browser-filter.py). A name is looked up by a query to 1.1.1.1
// that goes the same way: never node:dns, which would ask at home. The answers come from strangers: whatever does not parse is skipped.
// Called as scripts/udp, a link: for a name without .cjs Node reads every package.json above, and stops at one the sandbox hides.
const net = require("node:net"), dgram = require("node:dgram")

const FILTER = 9224, NAMES = ["1.1.1.1", 53]
const NO_ANSWER = "no answer (UDP packets can get lost, so this does not mean closed)", SILENT = "The proxy did not answer."
const REASONS = { 1: "Another UDP task is running.", 5: "The proxy offers no usable UDP.", 6: "The proxy takes no UDP yet, as it does while it serves web pages. Try again in a minute.", 7: "UDP works only with the proxy on." } // by the filter's code
const end = (text, code = 1) => (console.error(text), process.exit(code))
const usage = () => end("usage: udp [--hex] [--wait <seconds>] <host> <port>   (data on stdin, with --hex as hex digits)", 2)

const args = process.argv.slice(2)
let hex = false, wait = 5
while (args[0]?.startsWith("--")) {
  const option = args.shift()
  if (option === "--hex") hex = true
  else if (option === "--wait" && /^\d{1,3}(\.\d+)?$/.test(args[0])) wait = Number(args.shift())
  else usage()
}
const [host, port] = args
if (args.length !== 2 || !/^\d{1,5}$/.test(port) || port < 1 || port > 65535) usage()

/** The packet as SOCKS5 sends it: to a numeric address only, as the filter drops all others. */
const wrap = (ip, port, data) => Buffer.concat([Buffer.from([0, 0, 0, 1, ...ip.split("."), port >> 8, port & 255]), data])

/** What is in a SOCKS5 packet, with the sender's address and port as the proxy wrote them; or undefined. */
function unwrap(p) {
  const size = { 1: 4, 3: 1 + p[4], 4: 16 }[p[3]]
  if (!size || p[2] !== 0 || p.length < 6 + size) return
  const a = p.subarray(4, 4 + size)
  const from = p[3] === 1 ? a.join(".") : p[3] === 3 ? a.toString("latin1", 1).replace(/[^\w.-]/g, "?")
    : `[${[0, 2, 4, 6, 8, 10, 12, 14].map((i) => a.readUInt16BE(i).toString(16)).join(":")}]`
  return { data: p.subarray(6 + size), from, port: p.readUInt16BE(4 + size) }
}

/** The name at this place in a DNS packet and the place behind it. Throws if it is malformed. */
function readName(b, at) {
  const parts = []
  let behind
  for (let steps = 0; steps < 128; steps++) { // a name can point back to itself
    const n = b.readUInt8(at++)
    if (n === 0) return [parts.join(".").toLowerCase(), behind ?? at]
    if (n >= 192) {
      behind ??= at + 1
      at = (n & 63) << 8 | b.readUInt8(at)
    } else {
      if (n > 63 || at + n > b.length) throw RangeError()
      parts.push(b.toString("latin1", at, at += n))
    }
  }
  throw RangeError()
}

/** The IPv4 address in a DNS answer, through its aliases; undefined if it holds none. Throws if it is malformed. */
function address(b, name) {
  const alias = {}, found = {}
  let at = 12
  for (let n = b.readUInt16BE(4); n > 0; n--) at = readName(b, at)[1] + 4
  for (let n = b.readUInt16BE(6); n > 0; n--) {
    const [owner, next] = readName(b, at)
    const kind = b.readUInt16BE(next), size = b.readUInt16BE(next + 8)
    at = next + 10 + size
    if (at > b.length || kind === 1 && size !== 4) throw RangeError()
    if (kind === 1) found["." + owner] ??= b.subarray(at - 4, at).join(".")
    if (kind === 5) alias["." + owner] = readName(b, next + 10)[0]
  }
  for (let steps = 0; steps < 16 && name !== undefined; steps++) {
    if (found["." + name]) return found["." + name]
    name = alias["." + name]
  }
}

async function main() {
  if (!["proxy", "tor-proxy"].includes(process.env.CRITTER_NET)) end(REASONS[7])
  const chunks = []
  for await (const c of process.stdin) chunks.push(c)
  let data = Buffer.concat(chunks)
  if (hex) {
    const digits = data.toString("latin1").replace(/\s/g, "")
    if (!/^([\da-f]{2})*$/i.test(digits)) usage()
    data = Buffer.from(digits, "hex")
  }

  // The filter passes UDP on for as long as this connection stands.
  let said = Buffer.alloc(0), answered = false
  const to = await new Promise((ready) => {
    const c = net.connect(FILTER, "127.0.0.1", () => c.write(Buffer.from([5, 1, 0])))
    c.on("data", (d) => {
      const greeted = said.length >= 2
      said = Buffer.concat([said, d])
      if (!greeted && said.length >= 2) c.write(Buffer.from([5, 3, 0, 1, 0, 0, 0, 0, 0, 0]))
      if (said.length < 4) return
      if (said[3]) end(REASONS[said[3]] ?? SILENT)
      if (said.length >= 12) ready(said.readUInt16BE(10))
    })
    c.on("error", () => {}) // "close" follows
    c.on("close", () => answered ? process.exit(0) : end(SILENT))
  })

  // One socket for the lookup and the packet: the filter serves only the port that sends first.
  let take = () => {}
  const u = dgram.createSocket("udp4", (p) => { const d = unwrap(p); if (d) take(d.data, d) })
  const failed = (e) => e && end(`the packet could not be sent (${e.code})`)
  u.on("error", failed)
  await new Promise((ready) => u.bind(0, "127.0.0.1", () => u.connect(to, "127.0.0.1", ready)))
  const sleep = (seconds) => new Promise((done) => setTimeout(done, seconds * 1000))

  let ip = host, id = -1, query
  if (!net.isIPv4(host)) {
    const name = host.toLowerCase().replace(/\.$/, "")
    if (name.length > 253 || !/^[\w-]{1,63}(\.[\w-]{1,63})*$/.test(name)) end("only IPv4 addresses and plain ASCII names work")
    id = crypto.getRandomValues(new Uint16Array(1))[0]
    query = Buffer.concat([Buffer.from([id >> 8, id & 255, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0]),
      ...name.split(".").map((p) => Buffer.concat([Buffer.from([p.length]), Buffer.from(p)])), Buffer.from([0, 0, 1, 0, 1])])
    const answer = new Promise((found) => {
      take = (d) => {
        if (d.length < 12 || d.readUInt16BE(0) !== id || !(d[2] & 128)) return
        if (d[2] & 2 || ![0, 3].includes(d[3] & 15)) return // cut off, or the server's own trouble: ask again
        try { found([address(d, name)]) } catch {} // malformed: a good one may still come
      }
    })
    let got
    for (let tries = 0; tries < 3 && !got; tries++) {
      u.send(wrap(...NAMES, query), failed)
      got = await Promise.race([answer, sleep(2)])
    }
    if (!got) end(NO_ANSWER)
    if (!got[0]) end("the name was not found")
    ip = got[0]
  }

  take = (d, { from, port }) => {
    if (query && d.length >= 12 && d.readUInt16BE(0) === id && d.includes(query.subarray(12))) return // a late answer to the lookup
    answered = true
    // Shown and not dropped, as it is not known what each proxy writes there. On each line, or its second one would pass for the host's.
    const label = from === ip || from === "0.0.0.0" ? "" : `from ${from}:${port}: `
    const text = d.toString(hex ? "hex" : "utf8")
    console.log(label ? text.trim().split(/\r\n|[\r\n\u2028\u2029]/).map((line) => label + line).join("\n") : text)
  }
  u.send(wrap(ip, port, data), failed)
  await sleep(wait)
  if (!answered) end(NO_ANSWER)
  process.exit(0)
}
main()
