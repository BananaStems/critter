# Version history

Newest first. The top version is the one people are offered when they open critter.

## 1.4 - 29/12/2026
- A new project opens with its egg beside an empty chat. Send your first prompt, and the egg hatches while the AI works on it.
- An egg can hatch into eight different starters, and each grows in its own way. There are now 145 critters to find, up from 17. Critters and eggs you already have stay in the line they began in.
- Each project keeps its own Tor and proxy switches, also after you close critter. Before, both were off each time critter opened, and a project left in Tor opened with your own IP address.

## 1.3 - 29/12/2026
- critter now installs on Macs with 16 GB of memory or more. Before, it needed 32 GB.
- The installer looks at your Mac's memory and downloads the AI model that fits: 6 GB for a Mac with 16 or 18 GB, 25 GB for one with 24 GB, and the same 31 GB model as before from 32 GB.
- The two smaller models make more mistakes and sum up long chats sooner. Both passed our tests in critter on a 36 GB Mac, but have not run on a real 16 or 24 GB Mac yet.
- With 32 GB or more nothing changes, and there is no new model to download.

## 1.2 - 29/12/2026
- Performance mode leaves more VPN, password, security and sync apps open, such as Tunnelblick, Windscribe, Cloudflare WARP and TunnelBear. Before, it could quit them.
- You can keep the saved copies of Tor and proxy chats, so that those chats reopen without the wait: put the line KEEP_TOR_CHATS=1 in ~/critter/local.env. Without it they are deleted when the session closes, as before.
- The warning about an untested llama.cpp looks at the one that runs, also when it did not come from Homebrew.
- Fixed: a space before a pasted proxy login no longer gives an error.

## 1.1 - 27/12/2026
- Critters are livelier. Each one has moving parts and a trick of its own, in a taller, dry tank, and the sidebar of a chat shows it in full detail.
- When your critter is ready to change, an Evolve button appears beside its name. Press it and watch. The next change comes at least 6 hours later.
- Luck draws what it grows into. Hard work and long chats shift the odds, and the kind of work no longer counts.
- critter stops the Tor it started when you close its last window, and Tor no longer starts at login. If you used Tor mode in 1.0, run this once in Terminal: brew services stop tor
- Performance mode really stops Homebrew services, such as a database. They come back when you next log in.
- With Tor and the proxy both on, web pages and UDP wait for each other, as some proxies take only one at a time.
- To leave a chat, click PROJECTS on the lower edge of STATUS in the sidebar.
- Fixed: after a switch to Tor or the proxy, the AI can use the port of a test server that has just stopped.
- Old chats open without the sandbox only with a version of OpenCode that critter was tested with.

## 1.0 - 26/12/2026
- First release: an AI coding agent that runs on your own Mac. No account, and your files and chats stay here.
- One project at a time. The sandbox hides your other projects and the rest of your home folder from the AI. Press S, then Enter, to open a project once without it.
- Every project hatches a critter that grows with the work. Press C for its life so far, the field guide and the critters you have retired.
- The AI has its own browser, behind a filter that refuses trackers and advertising.
- Each project has a brain: notes the AI keeps, and a goal that goes to every chat. The AI can search its earlier chats too.
- Methhead mode: the AI works on the project's goal until it is met and asks you nothing.
- Tor mode: press T, and what the AI does online goes through Tor.
- Proxy mode: press X, and it goes through your own SOCKS5 proxy. With Tor on too, it goes through Tor to the proxy. Save the login with K.
- UDP works with the proxy on. It always goes straight to the proxy, also with Tor on, so the proxy company then sees your IP address.
- Long chats are saved to disk and reopen without the wait, with a llama.cpp newer than 1.2.0.
- Press O to see a project's output in Finder.
- critter looks for a new version when it opens, shows what is new and asks before it updates.
