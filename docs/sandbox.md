# What the AI can reach

The rules that keep the AI in one project, and what changes when you open a project without them.

[Back to the front page](../README.md)

## What the AI can reach

The AI works inside macOS's own sandbox, and the installer tests that sandbox on your Mac. The table holds unless you [open a project without it](#opening-without-the-sandbox).

| The AI can | The AI cannot |
|---|---|
| Read the project you opened | Read your home folder, other drives or other projects |
| Write into the project's `output` and `brain` folders | Change the files you gave it, or critter itself |
| Run commands and test servers | Open apps, change the Mac's settings, VPN or Wi-Fi, press keys, see your screen, use the camera or the microphone, or stop your other programs |
| Use the internet, through its own browser and from the command line | Read your keychain, SSH keys, other Terminal windows, your apps' settings, passwords saved by git, your saved [proxy](tor-and-proxy.md#proxy) login, or Homebrew's databases |

Some things to know:

- **Keep passwords and keys out of a project.** The AI can read everything in it, and it can use the internet. A bad web page could trick it into passing something on.
- **The AI can reach servers that run on your Mac**, such as a test database without a password.
- **The AI can read what you copy, unless Tor or the proxy is on.** Copy something else over a password before you open a project without them.
- **With Tor or the proxy on, selecting text in the chat does not copy it**, even though the chat says "Copied to clipboard". Hold **Fn** while you select, then press **Cmd+C**. Pasting into the chat works as usual.
- **The AI can read the environment variables of other programs you have running**, apart from Apple's own. A token you exported in a shell is within its reach. We found no rule in macOS's sandbox that closes this.
- **The AI does not learn your git name or e-mail.** What it commits is signed "critter".
- **The model is an "uncensored" version of Qwen4.** It rarely refuses, so what you ask of it is your responsibility.
- **It makes mistakes, like every AI.** Read what it wrote before you rely on it.

What leaves your Mac: the web pages the AI opens and what it types there, what its commands send over the internet, the check for updates, and the installer's downloads. critter itself sends nothing about you or your projects.

**The browser** is [Obscura](https://github.com/h4ckf0r0day/obscura). It is separate from yours and forgets everything when you leave the project. It reports nothing to its maker and hides that a program drives it. The filter outside it uses the list of [StevenBlack/hosts](https://github.com/StevenBlack/hosts). No list catches every tracker, and a website can always record visits to its own pages. With Tor or the proxy on, the programs the AI runs go out through the same filter, so it refuses those addresses for them too (UDP, under [Proxy](tor-and-proxy.md#proxy), is the exception).

## Opening without the sandbox

Some jobs need more than one project folder. Choose the project, press **S** to switch the sandbox off, then **Enter**. critter warns you first, and **Y** opens it. The sidebar then says SANDBOX OFF.

The AI can then do anything you can do on this Mac: read, change and delete your files (those in the project too), read saved passwords and keys (your proxy login too), open apps, change settings and change critter itself. The folders with your Claude skills, the saved proxy login and the project's Tor and proxy chats are closed to it. That stops an ordinary read, and an AI without the sandbox could still get round it. Copy your files first.

- It lasts until you leave the project, new chats included. A Tor or proxy switch in that chat opens it again with the sandbox.
- Tor and the proxy are off while it lasts. For the next opening they are back as they were.
- The project's files and its earlier chats count too. Something bad that the AI read there before can then act with your rights.
- Accounts, sign-ins and other outside settings saved in the project's chat store are deleted first, as they could start programs. critter needs none. Chats and goals stay.
- Planned tasks (`/automation`) are paused, so that the AI does nothing before you type. They stay paused in the sandbox too. To start one again, open the project with the sandbox and type `/automation resume` and its name.
- Undo cannot go back to before that opening. Once you have left, it cannot undo what changed in it.
- Methhead mode does not work with it.
- Programs that use a sandbox of their own still fail.
- What the AI starts through `open` or `launchctl` keeps running after you leave.

Afterwards critter compares its own files with how they were before. If some changed, it names them and says how to put them back. The page comes back at each start until the files are right, or you say the changes are yours. Updates wait until then. critter notices nothing that changed elsewhere on the Mac, and an AI without the sandbox could get around this check.
