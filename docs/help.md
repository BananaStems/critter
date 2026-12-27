# Updates, problems and removal

What to do when something does not work, and how to update or remove critter.

[Back to the front page](../README.md)

## Updates

When critter opens it asks GitHub whether there is a new version. If there is, it shows what is new and asks before it updates. This check does not go through Tor or the proxy. Press **V** for the version history, or read [CHANGELOG.md](../CHANGELOG.md).

`brew upgrade` updates the tools and the `critter` command. critter itself updates from its own window.

## Good to know

- **Performance mode** (**P**) shows which apps it will quit and which background programs it will stop, and asks first. Terminal, Finder, and VPN, password, security and sync apps stay open. The background programs come back when you next log in. To start a Homebrew one sooner, such as a database: `brew services start <name>`. macOS may ask for your Mac password.
- **A test server** or anything else the AI started stops when you leave the project or close its window.
- **A half-typed message** is kept for 10 minutes when you leave a project.
- **The security skills** load only in projects with `pentest` in the name, such as `client-pentest`, and never with the proxy on.

## When something goes wrong

| What you see | What helps |
|---|---|
| critter does not open, or something is missing | Run the `curl` line under [Install](../README.md#install) again. It repairs what is missing and leaves your projects alone |
| "The update did not finish" | The same line |
| "A proxy on this Mac is on" | critter looks for this when it opens, when you leave a project and when you press **Q**. Press **Y** to turn the proxy off, unless you run it yourself |
| "No proxy login is saved" | Press **K** and paste your proxy |
| "The proxy refused the login" or "The saved proxy login is damaged" | Press **K** and paste it again, as your proxy company shows it |
| "The proxy did not answer" | Check your internet connection, and on the proxy company's page that your proxy is still active |
| "The proxy could not be reached through Tor" | Try again. Some proxies do not accept connections from Tor: or turn Tor off, if you accept that the proxy company sees your IP address |
| "The proxy's address is on this Mac or a home network" | critter refuses such a proxy, as it would not hide your IP address. Press **K** and enter the address your proxy company gave you |
| A page does not open with the proxy on | Only ports 80, 443, 8080 and 8443 pass. The proxy company may also block some sites |
| "Make the window bigger" | critter needs 80 x 24 characters |
| The model does not start | Quit other big apps, or turn on performance mode. The model's own messages are in `~/Library/Logs/critter/model.log` |
| "port 8080 is held by" another program | Quit that program. The model needs this port |
| "another session's browser is running" | One chat without Tor or the proxy, and one with either, can be open at a time: close the other window. Starting a second one with Tor or the proxy closes the first |
| The installer cannot reach the Desktop | System Settings > Privacy & Security > Files and Folders: allow Terminal, then run the same line again |

Anything else: [open an issue](https://github.com/BananaStems/critter/issues). Leave out passwords, tokens and names from your projects.

## Uninstall

1. Copy what you want to keep out of `~/critter/projects`.
2. Press **M** in critter to stop the model, then **Q**. critter used to make Tor start each time you log in: `brew services stop tor` ends that.
3. With Homebrew: `brew uninstall critter`. This removes the `critter` command, and the tools that came with it and that nothing else needs.
4. Move the folder `critter` in your home folder to the Trash. It holds your projects, chats and the model.
5. Move these to the Trash too: `critter` on your Desktop, and the `critter` folders in `~/Library/Application Support`, `~/Library/Caches` and `~/Library/Logs`.

If you keep Tor for something else, you can also remove the lines `ControlPort 9051`, `CookieAuthentication 1` and `MaxCircuitDirtiness 3600` that the installer added to `/opt/homebrew/etc/tor/torrc`.
