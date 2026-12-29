# Tor and proxy

How to hide your IP address from the websites the AI opens, and what each way does not hide.

[Back to the front page](../README.md)

## Tor

Press **T** in critter, or click Tor in the sidebar of a chat. Each project keeps its own Tor and proxy switches, also after you close critter. In a chat, the same chat closes and opens again in the new mode, with anything you had half typed. That takes a few seconds, or up to about a minute if Tor has to start. critter stops Tor again when you close its last window. A Tor that was running already is left alone.

**Tor** hides your IP address from the websites the AI opens. It is for authorised testing only. With the [proxy](#proxy) on too, websites see the proxy's address, and UDP skips Tor.

- Each time a chat opens in Tor mode, it gets its own route through Tor. Two can still get the same exit address by chance.
- With the proxy off, the window's title shows that address within half a minute of the first connection. It shows none while the chat has more than one.
- If Tor does not connect, the chat stays closed and critter tells you why.
- A command-line tool that ignores Tor cannot connect, and cannot look up a website's name either.
- What macOS would fetch or connect for a program is blocked too: web windows, background downloads, network drives. A tool that needs such a service may fail in Tor mode.
- The AI cannot reach programs that were already listening on this Mac when the chat opened, apart from critter's own. One you start later on a new port can be reached, so do not start a proxy or VPN tool while a Tor chat is open.
- critter's own check for updates does not go through Tor, and neither does anything outside the chat.
- The AI still sees what was said in the chat before, and could pass it on to a website. For anything sensitive, start a new chat in Tor mode.
- Chats started in Tor mode are kept apart from other chats. A chat you switched stays in the list it began in, and the project keeps using that list until you press T or X on the front page.

Turning Tor off asks you first, in critter's own window where the AI cannot answer. The Tor switch in a chat needs a window of at least 80 x 24 characters when critter opens.

## Proxy

With the proxy on, the AI's traffic goes through a proxy that you rent from a proxy company, and websites see the proxy's address instead of yours. It has to be a SOCKS5 proxy (a common kind) with a user name and password. It was tried with a rented datacenter proxy: straight, with web pages and UDP, and through Tor with web pages.

1. Press **K** and paste the proxy as `address:port:username:password` (choose SOCKS5 on the company's page). `username:password@address:port` works too. The login is saved on this Mac for every project, and the sandboxed AI cannot read it. Type `remove` in the same box to delete it.
2. Press **X** in critter, or click Proxy in the sidebar of a chat, or type `/proxy`.

With Tor on as well, web traffic goes through Tor first and then to the proxy.

| Tor | Proxy | Websites see | The proxy company sees | Who can read your proxy login and the names of the sites on the way |
|---|---|---|---|---|
| off | on | the proxy | **your IP address** and the sites visited | your home network and internet provider |
| on | on | the proxy | a Tor address and the sites visited. **After UDP is used, your IP address too** | the last computer in Tor's chain. After UDP is used, your home network and internet provider too |

**What the proxy does not protect:**

- Your proxy's user name, password and the names of the sites travel to the proxy unencrypted. What is on an `https` page stays encrypted. With Tor on, whoever runs the last computer in Tor's chain could use your proxy in your name, but does not learn your IP address.
- The proxy company can see which sites are visited, knows who paid, and may keep records.
- The AI still sees what was said in the chat before. For anything sensitive, start a new chat.
- A normal chat that you switched to the proxy is back in the normal list after you press T or X. With both off, it goes on with your own IP address.
- The AI cannot reach programs that were already listening on this Mac when the chat opened, apart from critter's own. One you start later on a new port can be reached, so do not start a proxy or VPN tool while the chat is open.
- An AI [without the sandbox](sandbox.md#opening-without-the-sandbox) could get at the saved login. critter does not open a chat without it while the proxy is on.
- critter's own check for updates does not go through the proxy, and neither does anything outside the chat.

**How it behaves:**

- If the proxy does not answer or refuses the login, the chat stays closed and critter tells you why. If it drops out later, connections fail. They never go another way.
- Websites open on ports 80, 443, 8080 and 8443 only (the number after the address). Other connections are refused, `git` over SSH among them.
- Do not use it for port scanning or security testing: proxy companies may forbid that without written permission. The AI is told not to, and its security testing skills are hidden.
- Switching inside a chat asks for **Y** in critter's window first (turning Tor on does not). The same chat closes and opens again, which needs a window of at least 80 x 24 characters when critter opens.
- There is a list of chats for each of the four combinations of Tor and the proxy. The AI in one cannot read the others. Both switches are off in a project until you turn them on. A new project begins with them as they are on the screen when you make it, and one that you rename begins with both off.

### UDP

UDP sends single small messages without a connection, for things such as asking a game server for its status or a time server for the time. It works only with the proxy on. The AI has a small tool for it, and other programs can use it only if they support UDP through a SOCKS5 proxy (at `127.0.0.1:9224`, to numeric IPv4 addresses). Most programs do not, and stay blocked.

- **UDP always goes straight from your Mac to the proxy, also with Tor on,** as Tor carries none. The first use shows the proxy company your IP address, under the same login as the sites you visit, so it can tie the two together. Nothing goes straight before a program asks for UDP.
- With Tor on too, some proxies take UDP and web pages only in turn, as they arrive from two addresses. critter then waits and tries again: a page right after UDP can take up to half a minute, and UDP right after a page about 10 seconds.
- Each time a chat opens, UDP reaches at most 256 addresses and three ports on each, one task at a time.
- What is in the messages travels unencrypted unless the program encrypts it.
- A message can get lost, so no answer does not prove that nothing is there.
