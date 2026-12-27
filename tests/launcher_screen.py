"""The launcher in a pseudo-terminal, on a copy of the scripts with stand-ins for the session, the model, sudo and pmset, for one-app.test.py and launcher.test.py.
It stops no real process and changes no setting."""
import codecs, fcntl, os, pty, re, select, shutil, signal, struct, sys, tempfile, termios, threading, time, unicodedata

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
T = os.path.realpath(tempfile.mkdtemp(prefix="critter-launcher-"))
os.environ["HOME"] = T + "/own-home"  # before dash.state is imported: its paths, the proxy login too, come from HOME
results, lock = [], threading.Lock()


def check(ok, what):
    with lock:
        results.append(bool(ok)); print(("ok   " if ok else "FAIL ") + what, flush=True)


def script(path, text):
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, 0o755)


class Critter:
    """The launcher in its own copy of the kit and its own pseudo-terminal."""
    def __init__(self, name, lpm=(0, 0), before=None, size=(24, 80), projects=("alpha", "beta"), python=sys.executable):
        self.d = d = f"{T}/{name}"; self.kit = kit = d + "/my kit"; self.rows, self.cols, self.python, self.out, self.code, self.all = *size, python, b"", None, b""
        os.makedirs(d + "/bin"); os.makedirs(d + "/home")
        for p in projects: os.makedirs(f"{kit}/projects/{p}")
        shutil.copytree(ROOT + "/scripts", kit + "/scripts", symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
        src = open(kit + "/scripts/start.sh").read()
        for line, new in (("pids() {", f"pids() {{ [ \"$1\" != tor-agent ] || ! p=$(cat '{d}/old-tor' 2>/dev/null) || ! kill -0 \"$p\" 2>/dev/null || echo \"$p\"; }}"), ("holder() {", "holder() { :; }"), ("healthy() {", f"healthy() {{ [ ! -e '{d}/loading' ]; }}")):
            src, n = re.subn(r"^" + re.escape(line) + r".*$", lambda m: new, src, flags=re.M)
            assert n == 1, "start.sh changed: this test must not see real processes"
        script(kit + "/scripts/start.sh", src)
        script(kit + "/scripts/serve.sh", "#!/bin/bash\ncase \"$1\" in --check) exit ;; --has-disk-cache) exit 1 ;; esac\nsleep 8\n")
        script(kit + "/scripts/tor-check", f"#!/bin/bash\n[ ! -e '{d}/tor-down' ] || exit 1\n[ \"$1\" = exit ] && echo 1.2.3.4\nexit 0\n")
        s = open(kit + "/scripts/dash/status.py").read(); real = 'PROXY_SETTINGS = "/Library/Preferences/SystemConfiguration/preferences.plist"'; assert s.count(real) == 1
        open(kit + "/scripts/dash/status.py", "w").write(s.replace(real, f'PROXY_SETTINGS = "{d}/proxy.plist"'))  # never this Mac's own
        s = open(kit + "/scripts/dash/status.py").read(); assert s.count("T_FETCH = 0.9,") == 1
        open(kit + "/scripts/dash/status.py", "w").write(s.replace("T_FETCH = 0.9,", "T_FETCH = 9,"))  # with all these launchers at once Tor's answer can take over 0.9 s, and then counts as off for 30 s
        script(d + "/bin/networksetup", f"""#!{sys.executable}
import os, plistlib, sys
open('{d}/proxy-set', 'a').write(' '.join(sys.argv[1:]) + '\\n')
if os.path.exists('{d}/no-admin'): sys.exit(14)
p = plistlib.load(open('{d}/proxy.plist', 'rb'))
for s in p['NetworkServices'].values(): s['Proxies'].update({{k: 0 for k in s['Proxies'] if k.endswith('Enable')}})
plistlib.dump(p, open('{d}/proxy.plist', 'wb'))
""")
        script(d + "/bin/pgrep", "#!/bin/bash\nexit 1\n")  # never this Mac's own model
            # The session: notes how it was opened, then ends as told.
        script(kit + "/scripts/agent.sh", f"""#!/bin/bash
echo "$* perf=$AGENT_PERF ui=$CRITTER_UI restore=$PERF_RESTORE_LPM_AC $PERF_RESTORE_LPM_BATT" >> '{d}/sessions'
echo "chat=$CRITTER_CHAT list=$CRITTER_LIST switch=$CRITTER_SWITCH" >> '{d}/opened'
echo "$CRITTER_SANDBOX" >> '{d}/sandbox'
env > '{d}/env'
echo SESSION-OPEN; read -r how
case "$how" in kill) printf '\\033[?1003h'; stty -echo raw; kill -9 $$ ;; fail) echo WHY-IT-FAILED; exit 3 ;; esac
""")
        self.lpm = d + "/lpm"; open(self.lpm, "w").write("%d %d" % lpm)
        script(d + "/bin/pmset", f"""#!/bin/bash
read -r ac batt < '{self.lpm}'
case "$1" in -g) printf 'Battery Power:\\n lowpowermode %s\\nAC Power:\\n lowpowermode %s\\n' $batt $ac ;;
-a) echo "$3 $3" > '{self.lpm}' ;; -c) echo "$3 $batt" > '{self.lpm}' ;; -b) echo "$ac $3" > '{self.lpm}' ;; esac
""")
        script(d + "/bin/sudo", f"#!/bin/bash\n[ \"$1\" = -p ] && shift 2\necho \"$*\" >> '{d}/sudo'\nexec \"$@\"\n")
        script(d + "/bin/osascript", f"#!/bin/bash\ncase \"$*\" in *'bundle identifier'*) echo com.example.app ;; *'name of application id'*) echo Example App ;; *) echo \"$*\" >> '{d}/quit' ;; esac\n")
        script(d + "/bin/brew", f"#!/bin/bash\necho \"$*\" >> '{d}/brew'\necho 'Name Status'; echo 'tor started'\n")
        script(d + "/bin/sysctl", "#!/bin/bash\ncase \"$2\" in hw.memsize) echo 38654705664 ;; *) echo 30720 ;; esac\n")
        script(d + "/bin/launchctl", "#!/bin/bash\n")
        script(d + "/bin/defaults", f"#!/bin/bash\n[ -e '{d}/still' ] && echo 1\n")
        script(d + "/bin/open", f"#!/bin/bash\necho \"$*\" >> '{d}/finder'\n")
        self.env = {**os.environ, "HOME": d + "/home", "PATH": f"{d}/bin:{os.environ['PATH']}", "TERM": "xterm-256color", "CRITTER_BREW": "/nonexistent"}
        for k in ("AGENT_PERF", "CRITTER_UI", "CRITTER_CRITTERS", "PERF_RESTORE_LPM_AC", "PERF_RESTORE_LPM_BATT"): self.env.pop(k, None)
        script(d + "/bin/curl", f"#!/bin/bash\necho \"$*\" >> '{d}/asked'\n[ -f '{d}/public' ] || exit 22\ncat '{d}/public'\n")
        if before: before(self)
        self.start()

    def start(self, *argv):
        d, kit = self.d, self.kit; self.out, self.code = b"", None
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            signal.signal(signal.SIGINT, signal.SIG_DFL)  # ignored when this test runs in the background
            time.sleep(.2); argv = argv or (self.python, kit + "/scripts/dash/ui.py", kit); os.execve(argv[0], argv, self.env)
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", self.rows, self.cols, 0, 0))

    def until(self, want, secs=8):
        """True once `want` arrives in what is printed after the last hit. want=None: once critter has ended."""
        end = time.time() + secs
        while time.time() < end:
            if want is not None and (i := self.out.find(want.encode())) >= 0:
                self.out = self.out[i + len(want):]
                return True
            if self.code is None and select.select([self.fd], [], [], .05)[0]:
                try: data = os.read(self.fd, 65536)
                except OSError: data = b""
                if data: self.out += data; self._all += data
                else: self.code = os.waitstatus_to_exitcode(os.waitpid(self.pid, 0)[1])
            if self.code is not None: return want is None
        return False

    @property
    def all(self): return self._all
    @all.setter
    def all(self, data):
        """All that was printed. Given anew, the screen starts anew too."""
        self._all, self.played, self.rest, self.decoder = data, 0, "", codecs.getincrementaldecoder("utf-8")("replace")
        self.cells, self.y, self.x, self.last, self.region = None, 0, 0, " ", (0, self.rows - 1)

    def screen(self):
        """What the window shows now: curses sends only what changed, so its output is played onto the lines, each time from where it was."""
        cells, y, x, last, (top, low) = self.cells or [[" "] * self.cols for _ in range(self.rows)], self.y, self.x, self.last, self.region
        def scroll(a, z, n):
            for _ in range(abs(n)): del cells[a if n > 0 else z]; cells.insert(z if n > 0 else a, [" "] * self.cols)
        text = self.rest + self.decoder.decode(self._all[self.played:]); self.played = len(self._all)
        half = re.search(r"\x1b(\[[?<>=]?[0-9;]*[ $]*|\][^\x07\x1b]*|[()])?$", text); self.rest = half[0] if half else ""
        for m in re.finditer(r"\x1b\][^\x07]*\x07|\x1b\[([?<>=]?)([0-9;]*)[ $]*([@-~])|\x1b[()].|(\x1bM|[\r\n\b])|\x1b.|([^\x1b\x00-\x1f])", text[:len(text) - len(self.rest)]):
            mark, args, end, move, ch = m.groups()
            n = 0 if mark or not args else int(args.split(";")[0] or 0)
            if ch or end == "b":
                for c in ch or last * n:
                    if y < self.rows and x < self.cols: cells[y][x], last = c, c
                    x += 1
                    if unicodedata.east_asian_width(c) in "WF":  # takes two columns
                        if y < self.rows and x < self.cols: cells[y][x] = ""
                        x += 1
            elif move == "\n" and y == low: scroll(top, low, 1)
            elif move == "\x1bM": y = y - 1 if y != top else scroll(top, low, -1) or y
            elif move: y, x = (y + 1, x) if move == "\n" else (y, 0 if move == "\r" else x - 1)
            elif end == "H": y, x = (int(a or 1) - 1 for a in (args + ";").split(";")[:2])
            elif end == "r" and not mark: (top, low), y, x = ((int(a) - 1 for a in args.split(";")) if ";" in args else (0, self.rows - 1)), 0, 0
            elif end == "d": y = (n or 1) - 1
            elif end == "G": x = (n or 1) - 1
            elif end and end in "ABCD": y, x = y + {"A": -1, "B": 1}.get(end, 0) * (n or 1), x + {"C": 1, "D": -1}.get(end, 0) * (n or 1)
            elif y >= self.rows: pass  # left over from a larger window
            elif end == "X": cells[y][x:x + (n or 1)] = " " * len(cells[y][x:x + (n or 1)])
            elif end in ("S", "T"): scroll(top, low, (n or 1) * (1 if end == "S" else -1))
            elif end in ("L", "M"): scroll(y, low, (n or 1) * (1 if end == "M" else -1))
            elif end == "P": cells[y][x:] = cells[y][x + (n or 1):] + [" "] * len(cells[y][x:x + (n or 1)])
            elif end == "@": cells[y][x:] = ([" "] * (n or 1) + cells[y][x:])[:len(cells[y][x:])]
            elif end == "K" and n == 1: cells[y][:x + 1] = " " * len(cells[y][:x + 1])
            elif end == "K": cells[y][x:] = " " * len(cells[y][x:])
            elif end == "J":
                if n == 2: cells = [[" "] * self.cols for _ in range(self.rows)]
                else: cells[y][x:] = " " * len(cells[y][x:]); cells[y + 1:] = [[" "] * self.cols for _ in cells[y + 1:]]
        self.cells, self.y, self.x, self.last, self.region = cells, y, x, last, (top, low)
        return "\n".join("".join(r).rstrip() for r in cells)

    def shows(self, *want, secs=8):
        """True once all of `want` is on the screen. What until() would find is then behind it."""
        end = time.time() + secs
        while not all(t in self.screen() for t in want):
            if time.time() > end or self.code is not None: return False
            self.until("\0", .1)
        self.out = b""
        return True

    def size(self, rows):
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, self.cols, 0, 0)); self.until("\0", .5)

    def home(self, secs=8): return self.until("PROJECTS", secs) and self.until("PRE-FLIGHT", 3) and not self.until("\0", .3)
    def type(self, keys): os.write(self.fd, keys.encode())
    def open(self, keys="\n"): self.type(keys); return self.until("SESSION-OPEN")
    def leave(self, how=""): self.type(how + "\n")
    def wish(self, text):
        """Write the sidebar's request file."""
        f = self.read("opened")[-1].split(" switch=")[1]; os.makedirs(os.path.dirname(f), exist_ok=True); open(f, "w").write(text)
    def ask(self, text): self.wish(text); self.leave()
    def opened(self, tor, want):
        """A session opens now, in this mode and with these CRITTER_ values."""
        return self.until("SESSION-OPEN") and self.read("sessions")[-1].startswith("--tor ") == tor and self.read("opened")[-1].startswith(want + " ")
    def read(self, f): return open(f"{self.d}/{f}").read().splitlines() if os.path.exists(f"{self.d}/{f}") else []


def guard(fn):
    try: fn()
    except Exception as e: check(False, f"{fn.__name__}: {type(e).__name__} {e}")
