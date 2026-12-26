---
name: web
description: "How to open and read web pages with the browser_* tools (the rules call this scripts/tor/BROWSER.md): load it when a page does not open or read as expected."
---
# The browser

A browser is already running, in every mode. Use its tools (browser_navigate and the others, from the server `obscura`).
Nothing needs starting or connecting, and no script, curl or port number is needed. The page stays open between calls.
In `execute` they are called as `await tools.obscura.browser_navigate({url: "https://example.com"})`.

- Open a page: `browser_navigate` with the full address.
- Read it: `browser_snapshot` gives the text, and a ref for each link, button and field. `browser_markdown` gives the text alone.
- Long page: `browser_search` with `query` finds words on it. Both reading tools cut off at 4,000 characters unless you raise `max_chars`.
- Follow a link or press a button: `browser_click` with its ref. Take a new snapshot afterwards, as refs change.
- Page says Loading or looks empty: take another snapshot a moment later.

Rules:
- Trackers and advertisers are blocked, so their addresses open as an empty page or an error. That is on purpose: do not work around it.
- In Tor mode everything goes through Tor. Pages must be publicly reachable (no localhost) and ones you own or are
  authorised to test. The exit IP varies and may be blocklisted; a block is about the exit, not the app.
- With the proxy on, everything goes through the user's proxy, and only ports 80, 443, 8080 and 8443 open.
  The proxy company may block some sites: report it and do not work around it.
- In open mode a project's own test server opens at http://127.0.0.1:<port>.
- If a CAPTCHA or bot check appears, report it. Never attempt to solve it.
