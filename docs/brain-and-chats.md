# Notes, long chats and methhead mode

What the AI remembers, and how it works on its own.

[Back to the front page](../README.md)

## The project's brain

The AI keeps notes in each project's `brain` folder, and they grow with every task. The Brain line in the sidebar shows how big they are. They have no size limit.

- **Search.** The AI can search the notes and everything said in the project's chats, also what came before a summary. Chats are kept in up to four lists, by whether [Tor](tor-and-proxy.md#tor) and the [proxy](tor-and-proxy.md#proxy) were on. A chat searches its own list only, and all of them can search the notes. A chat you delete leaves the search. Of a very long command output, only part may be kept.
- **Goal.** What stands under `## Goal` in the main note, `INDEX.md`, goes to each chat word for word after its first reply, and stays through summaries. To set it, tell the AI your goal and ask it to save it.
- **A short main note.** The AI reads `INDEX.md` when a chat starts. When it gets too long as the AI saves its notes, the oldest lines move word for word to `done.md`, `decisions.md` and `list.md` in the `notes` folder.

## Long chats

A chat is summed up when it reaches 200,000 tokens, the small pieces of text that the model counts in. On a Mac with less memory, that happens 26,000 tokens below its smaller limit. The full text stays in the project, and the AI can search it.

**Chats on disk.** The model has to read a chat again when it no longer holds it in memory, which takes minutes for a long one. critter can save chats to disk, so that they reopen without that wait. This needs a newer llama.cpp than Homebrew has today (1.2.0), so for now nothing extra is saved.

- The copies are in `~/Library/Caches/critter/chats`, up to 20 GB. The sandboxed AI cannot read them.
- critter saves them only if the disk has 30 GB free, counting what the copies already take.
- The model then uses up to 1 GB more memory, so that the longest chats can be saved too.
- A copy can stay after you delete its project, until newer chats push it out.
- Copies made during a session with Tor or the proxy on, or by a chat that began in one, are deleted when the session closes. For that, critter restarts the model before the session and stops it afterwards, so switching Tor or the proxy takes longer. With another project open, this waits until you leave the last one. If the Mac shuts down first, they are deleted before the model starts again. The chats themselves stay in the project.
- To keep those copies too, so that such a chat reopens without the wait, put the line `KEEP_TOR_CHATS=1` in `~/critter/local.env`. critter then leaves the model running around these sessions. The copies are outside the project and stay when you delete it, until newer chats push them out. To go back, remove the line, press **M** in critter and delete the folder `~/Library/Caches/critter/chats`.

## Methhead mode

Click Methhead in the sidebar, or type `/methhead`. critter shows the project's goal, you can change it, and Enter starts. The goal you confirm is written to the notes, and the run keeps to it even if the AI changes them. The AI works on it until it is met and asks you nothing. When something does not work, it writes that down as a dead end and looks for another way.

- It ends when the goal is met, when you click the switch again, or when you press esc twice.
- It keeps to the project's rules and makes nothing up to meet the goal. What only you can give, such as an approval, stays open: it is noted under Next in the project's notes, and the AI goes on with the rest.
- It takes every decision by itself, so read what it decided when you are back. The decisions are in the project's notes too.
- Your Mac stays awake meanwhile, though its screen may turn off. Leave a laptop open and plugged in.
