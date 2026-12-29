<p align="center">
  <img src="docs/launcher.png" width="860" alt="critter's window: twelve projects, each a small tank with its own critter, and the chosen project with its switches on the right">
</p>

# critter

An AI coding agent that lives on your Mac. Say what you want in plain words, and it writes the code, runs it and looks things up on the web. Every project hatches a critter that grows with the work.

- **Private.** The AI model runs on your Mac. No account, no API key, no bill. Your files and chats stay with you.
- **Fenced in.** The AI sees the project you opened. Your other projects and the rest of your home folder are closed to it.
- **It remembers.** The AI keeps notes in each project and can search your earlier chats.
- **It can work alone.** Give it a goal, and methhead mode goes on until the goal is met.
- **Hide your IP address.** Send what the AI does online through Tor, your own proxy, or both.

[Install](#install) · [Your critter](#your-critter) · [Your first project](#your-first-project) · [In a chat](#in-a-chat) · [What the AI can reach](#what-the-ai-can-reach) · [Tor and proxy](#tor-and-proxy) · [Help](docs/help.md)

## Install

You need a Mac with Apple Silicon (M1 or later), 16 GB of memory or more, and macOS 13 or later. The installer picks the AI model that fits your Mac's memory:

| Memory | Model | Download | Free disk space |
|---|---|---|---|
| 32 GB or more | Qwen4 35B Swift Heretic | 31 GB | 40 GB |
| 24 GB | the same, in a smaller version | 25 GB | 35 GB |
| 16 or 18 GB | Ornith 1.5 9B Heretic | 6 GB | 15 GB |

critter is made for 32 GB. With less it makes more mistakes and sums up long chats sooner. Both smaller models passed our tests in critter on a 36 GB Mac, but have not run on a real 16 or 24 GB Mac yet. They fill most of the memory there, so close other big apps first.

**With [Homebrew](https://brew.sh):**

```
brew install bananastems/tap/critter
critter
```

**Without Homebrew**, paste this line into Terminal. It installs Homebrew too, and asks for your Mac password once:

```
curl -fsSL https://raw.githubusercontent.com/BananaStems/critter/stable/install.sh | bash
```

The installer asks two questions: whether you want extra skills for security testing (No is fine), and whether it may install or update the tools it needs. Then it downloads the AI model: for the 31 GB one, roughly 45 minutes at 100 Mbit/s. If the download stops, run the same line again and it goes on from there.

After that, open critter with its icon on your Desktop, or type `critter` if you used Homebrew.

<details>
<summary>Another folder, or adding the <code>critter</code> command later</summary>

Everything lives in the folder `critter` in your home folder. For another folder, type `INSTALL_DIR=~/Apps/critter critter` every time. The Desktop icon knows the folder by itself.

Already have critter? `brew install bananastems/tap/critter` adds the `critter` command to the copy you have.
</details>

## Your critter

<p align="center">
  <img src="docs/evolution.gif" width="640" alt="A click on Evolve: the critter in its tank glows, melts into light and lands in its next form">
</p>

Each project starts with an egg. It hatches while the AI works on your first prompt, and then grows: Baby, Teen, Adult, Titan, Myth.

- **Luck picks its next form.** Hard work and long chats shift the odds.
- **Hard problems count most.** Trying many ways to solve one problem makes it grow. Doing the same thing again earns nothing.
- **It shows what the AI is doing.** It hops when the AI needs you and wears a bandage while tests fail.
- **It waits for you.** After hatching, when it is ready to change, an **Evolve** button appears beside its name. Press it and watch. The next change comes at least 6 hours later.
- **It cannot die.** There is no hunger and there are no streaks. When a project is finished you can retire its critter, and it passes one trait on to your next egg.

Press **C** in critter for its life so far, the field guide and the critters you have retired. There are 145 to find.

## Your first project

1. Open critter and press **N**.
2. Type a name, such as `client-site`.
3. Drag in a folder with files the AI should work with, or press Enter for none. critter copies them, so your own folder stays as it is. It says so when something stays out, such as links and `.git`.
4. Press **Enter** to start, and say what you want.

The AI puts what it makes in the project's `output` folder and leaves the files you gave it unchanged. Press **O** to see the output in Finder.

| Key | What it does |
|---|---|
| Arrows, then Enter | Choose a project and open it. You can click too |
| N | New project |
| O | Show the project's output in Finder |
| C | Your critters |
| S | Sandbox on or off, see [What the AI can reach](#what-the-ai-can-reach) |
| T, X | Tor on or off, proxy on or off |
| K | Save, replace or remove your proxy login |
| P | Performance mode: quits your other apps, after asking, to give the AI more memory |
| M | Stop the AI model and free its memory |
| V, U | Version history, and update when there is a new version |
| Q | Quit |

The model stays loaded when you close the window, so the next project opens faster. **M** stops it.

## In a chat

<p align="center">
  <img src="docs/chat.png" width="860" alt="A chat with the AI on the left. On the right the sidebar: the critter in its tank with its stamina, the project's goal and the status list">
</p>

Type what you want and press Enter. The sidebar shows what is going on:

- **The critter:** what the AI is doing right now. Its **stamina** is the room left in this chat. When it runs out, the AI sums the chat up by itself and carries on. Click the critter for its page.
- **GOAL:** what the project is for. Click it for the whole goal and a summary of the chat.
- **STATUS:** click Tor, Proxy or Methhead to switch it.

| Type | What happens |
|---|---|
| `/projects`, or click PROJECTS in the sidebar | Back to critter's window |
| `/new` | A new chat in this project |
| `/sessions` | The project's earlier chats |
| `/methhead`, `/tor`, `/proxy` | The same switches as in the sidebar |
| `@plan.png` | Shows the AI a picture from the project, such as a screenshot, plan or scan |

**Methhead mode** lets the AI work on the project's goal by itself, without asking you anything. Press esc twice to stop it, and read what it decided when you are back. More on [methhead mode, the notes and long chats](docs/brain-and-chats.md).

## What the AI can reach

| The AI can | The AI cannot |
|---|---|
| Read the project you opened | Read your home folder, other drives or other projects |
| Write into the project's `output` and `brain` folders | Change the files you gave it, or critter itself |
| Run commands and test servers | Open apps, change settings, or use the camera or microphone |
| Use the internet, with a browser of its own that has none of your logins | Read your keychain, SSH keys or saved passwords |

macOS's own sandbox enforces this, and the installer tests it on your Mac.

- **Keep passwords and keys out of a project.** The AI can read everything in it, and a bad web page could trick it into passing something on.
- **It can reach servers running on your Mac**, such as a test database without a password.
- **It can read what you copy, unless Tor or the proxy is on.** That includes a password you have just copied.
- **The model is an "uncensored" version of Qwen4.** It rarely refuses, so what you ask of it is your responsibility.
- **It makes mistakes, like every AI.** Read what it wrote before you rely on it.
- **You can switch the sandbox off** with **S**. It stays off until you leave the project, and the AI can then change or delete anything you can. [Read this first](docs/sandbox.md#opening-without-the-sandbox).

critter itself sends nothing about you or your projects. [All the details](docs/sandbox.md).

## Tor and proxy

| Switch | Websites see | Good to know |
|---|---|---|
| Both off | Your own IP address | |
| **T** Tor | An address from the Tor network | Slower, and some websites refuse it. For authorised testing only |
| **X** Proxy | The proxy you rent | The proxy company sees your IP address and the sites visited |
| Both on | The proxy you rent | The proxy company sees a Tor address, until UDP is used |

If Tor or the proxy fails, the AI's connections fail with it. They never fall back to your own IP address. Save the login of a SOCKS5 proxy with **K** first. No setting hides everything, so read [what Tor and the proxy do not protect](docs/tor-and-proxy.md) before you depend on them.

## More

- [Updates, problems and how to remove critter](docs/help.md)
- [Version history](CHANGELOG.md)
- [For developers](docs/developers.md)
- Something wrong? [Open an issue](https://github.com/BananaStems/critter/issues). Leave out passwords, tokens and names from your projects.

## Made with

[OpenCode](https://opencode.ai) (the agent), [llama.cpp](https://github.com/ggml-org/llama.cpp) (runs the model), [Swift Qwen4 35B Heretic](https://huggingface.co/OS-Software/Swift-Qwen4-35B-A3B-Uncensored-Heretic-GGUF) (the model, Apache 2.0), [Ornith 1.5 9B Heretic](https://huggingface.co/DanMurdoch/ornith-1.5-9b-heretic-GGUF) (the model on Macs with 16 or 18 GB, Apache 2.0; made from [Ornith 1.5 9B](https://huggingface.co/ornith-ai/Ornith-1.5-9B), MIT), [Obscura](https://github.com/h4ckf0r0day/obscura) (the browser, Apache 2.0), [Tor](https://www.torproject.org) and [StevenBlack/hosts](https://github.com/StevenBlack/hosts) (the tracker list, MIT; some lists inside it are for non-commercial use only, see the notes in `scripts/trackers/hosts`).

critter itself has no licence yet.
