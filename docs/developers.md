# For developers

Where things are, and how to run the tests.

[Back to the front page](../README.md)

## For developers

| Where | What |
|---|---|
| `install.sh` | The installer |
| `scripts/launch`, `scripts/dash/` | critter's window |
| `scripts/start.sh`, `scripts/serve.sh` | Start a project, start the model |
| `scripts/agent.sh`, `scripts/agent.sb`, `scripts/agent-tor.sb` | Start OpenCode in its sandbox, and the sandbox's rules |
| `scripts/opencode/plugins/critter-status/` | The sidebar: the critter, the goal, the status list, methhead mode |
| `scripts/critters/` | The critters: their drawings and texts (`cast.json`, and `secrets.txt`, packed so that nobody reads it by accident), how work is scored, and their diary. The AI cannot read this folder |
| `scripts/brain-search/` | The AI's search of notes and chats |
| `scripts/brain-check.sh`, `scripts/brain-fit.sh`, `scripts/hooks/` | Keep `INDEX.md` short when the AI saves its notes |
| `scripts/tor-browser`, `scripts/browser-filter.py`, `scripts/browser-proxy.sb`, `scripts/trackers/` | The AI's browser and its filter |
| `scripts/udp` | The AI's tool for UDP through the proxy |
| `scripts/project/AGENTS.md` | The rules the AI works by in a project (`project-tor` and `project-proxy` hold those for Tor and the proxy) |
| `skills/` | The AI's skills, see [skills/README.md](../skills/README.md) |
| `tests/` | The tests |

`projects/`, `models/`, `brain/` and `work/` are yours: git ignores them.

critter 1.0 is tested with OpenCode 2.5.1 and 2.6.7, and with llama.cpp 1.2.0 and b13710.

`tests/sandbox.test.sh` can stop an AI model that is running on this Mac, so press **M** in critter first.

The tests use stand-ins for the model and the internet, and need the tools the installer brings:

```
bad=0
for t in tests/*.test.*; do
  case $t in *.sh) bash "$t" ;; *.py) python3 "$t" ;; *.ts) node "$t" ;; esac || { echo "FAILED: $t"; bad=1; }
done; [ "$bad" = 0 ]
```
