"""The model server runs hidden: it outlives the launcher window and stops only on request. Usage: python3 tests/model-hidden.test.py
Works on a copy of the scripts with another port and alias and a stand-in llama-server, so a real model is never touched."""
import fcntl, glob, os, pty, re, select, shutil, signal, socket, struct, subprocess, sys, tempfile, termios, threading, time, urllib.request

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
T = os.path.realpath(tempfile.mkdtemp(prefix="critter-model-"))
KIT, BIN = T + "/my kit", T + "/bin"  # a space in the path, as a user may have
START = KIT + "/scripts/start.sh"
ENV = {**os.environ, "HOME": T + "/home", "PATH": BIN + ":" + os.environ["PATH"], "TERM": "xterm-256color",
       "START_TOR": "n", "START_PERF": "n", "CRITTER_BREW": "/nonexistent"}
with socket.socket() as s: s.bind(("127.0.0.1", 0)); PORT = str(s.getsockname()[1])
ALIAS = f"critter-hidden-{os.getpid()}-"  # its own, so that two runs at the same time leave each other's model alone
OC = ALIAS + "oc"
failed = 0


def check(ok, what):
    global failed
    failed += not ok
    print(("ok   " if ok else "FAIL ") + what)


def script(path, text):
    with open(path, "w") as f:
        f.write(text)
    os.chmod(path, 0o755)


def until(fn, secs):
    end = time.time() + secs
    while time.time() < end:
        if fn():
            return True
        time.sleep(0.2)
    return False


def healthy():
    try:
        return b'"ok"' in urllib.request.urlopen(f"http://127.0.0.1:{PORT}/health", timeout=1).read()
    except OSError:
        return False


class Window:
    """Runs argv as a Terminal window does: its own pseudo-terminal, 80x24."""
    def __init__(self, *argv):
        self.out, self.open = b"", True
        self.pid, self.fd = pty.fork()
        if self.pid == 0:
            os.execve(argv[0], argv, ENV)
        fcntl.ioctl(self.fd, termios.TIOCSWINSZ, struct.pack("HHHH", 24, 80, 0, 0))
        self.reader = threading.Thread(target=self.read, daemon=True)
        self.reader.start()

    def read(self):
        try:
            while self.open:
                if select.select([self.fd], [], [], 0.2)[0]:
                    self.out += os.read(self.fd, 4096)
        except OSError:
            pass

    def type(self, keys):
        os.write(self.fd, keys)
        time.sleep(1)

    def close(self):
        """What closing the window does: the kernel hangs up everything on that terminal."""
        self.open = False
        self.reader.join()  # macOS blocks a close while another thread is still reading
        os.close(self.fd)
        return os.waitpid(self.pid, 0)[1]


SWIFT = "Swift-Qwen4-35B-A3B-Uncensored-Heretic-"
MODELS = {"big": [f"qwen4-swift-heretic/{SWIFT}UD-IQ4_XS-0000{n}-of-00002.gguf" for n in (1, 2)], "small": [f"qwen4-swift-small/{SWIFT}GSQ-RCO-IQ2_S-0000{n}-of-00002.gguf" for n in (1, 2)],
          "nine": ["ornith-9b/Ornith-1.5-9B-Heretic-Q4_K_M.gguf"]}


def put_model(which="big"):
    """Stand-ins for the files of a model."""
    for f in MODELS[which]:
        f = f"{KIT}/models/{f}"; os.makedirs(os.path.dirname(f), exist_ok=True); open(f, "w").write("x")


def put(name, text):
    open(f"{T}/{name}", "w").write(text)


# How the stand-in ends. With --cache-disk it notes what is in the folder at its start, and at its stop saves the chats that T/chats names, after T/slow seconds.
STOP = f"""import glob, http.server as h, os, signal, sys, time
D = sys.argv[sys.argv.index('--cache-disk') + 1] if '--cache-disk' in sys.argv else None
if D: open('{T}/at-start', 'w').write(' '.join(sorted(os.listdir(D))))
def read(name): return open('{T}/' + name).read() if os.path.exists('{T}/' + name) else ''
def stop(*a):
    time.sleep(float(read('slow') or 0))
    for name in read('chats').split() if D else (): open(D + '/' + name, 'w').write('x')
    os._exit(0)
signal.signal(signal.SIGTERM, stop)
"""
CACHES = T + "/home/Library/Caches/critter"; CHATS, NOTE = CACHES + "/chats", CACHES + "/tor-session"


def saved():
    """The chats on disk, whatever folder they are in."""
    return sorted(os.path.basename(f) for f in glob.glob(CHATS + "/*/*"))


def model_args():
    return next((l for l in subprocess.run(["ps", "-axwwo", "command="], capture_output=True, text=True).stdout.splitlines() if l.startswith("llama-server ") and "--alias " + ALIAS in l), "")


class Session:
    """A session of the real start.sh and agent.sh, up to an OpenCode that only waits."""
    def __init__(self, name, tor=False, by="start.sh", **env):
        self.seen = f"{T}/open.{name}"
        if os.path.exists(self.seen): os.remove(self.seen)
        argv = [f"{KIT}/scripts/{by}", *(["--tor"] if tor and by == "agent.sh" else []), "projects/" + name]
        self.p = subprocess.Popen(argv, env={**ENV, "START_TOR": "y" if tor else "n", "TOR_BROWSER": "/usr/bin/true", **env},
                                  stdin=subprocess.DEVNULL, stdout=(out := open(f"{T}/out.{name}", "w")), stderr=out, start_new_session=True)
        self.ok = until(lambda: os.path.exists(self.seen) and open(self.seen).read().strip(), 40)
        if not self.ok: print(open(f"{T}/out.{name}").read())

    def leave(self):
        """OpenCode ends, and agent.sh tidies up."""
        os.kill(int(open(self.seen).read()), signal.SIGTERM)
        return self.p.wait(60)

    def crash(self):
        """What a power cut leaves: nobody has tidied up."""
        self.p.kill(); self.p.wait(); os.kill(int(open(self.seen).read()), signal.SIGKILL)


def end(pid):
    os.kill(pid, signal.SIGKILL); until(lambda: not subprocess.run(["ps", "-o", "pid=", "-p", str(pid)], capture_output=True).stdout, 5)


def shutdown():
    """The Mac ends the model, and nobody tidies up."""
    os.kill(int(model_ps("pid")), signal.SIGTERM); until(lambda: not model_ps("pid"), 15)


def stop_model(): subprocess.run([START, "--stop-model"], env=ENV)
def forget(): return subprocess.run([KIT + "/scripts/serve.sh", "--forget-tor-chats"], env=ENV, capture_output=True, text=True)
def serve(**env):
    """serve.sh by itself, until its server answers."""
    subprocess.Popen([KIT + "/scripts/serve.sh"], env={**ENV, **env}, stdin=subprocess.DEVNULL, stdout=(log := open(T + "/serve.log", "w")), stderr=log, start_new_session=True)
    return until(healthy, 15)


def old_llama():
    a = Session("p1"); args, before = model_args(), model_ps("pid"); a.leave()
    b = Session("demo", tor=True); same = model_ps("pid") == before; note = os.path.lexists(NOTE); b.leave()
    check(a.ok and args and "--cache-disk" not in args, "a llama.cpp without --cache-disk gets no new option"); check("--cache-ram 4096 " in args, "and keeps 4 GB of chats in memory")
    check(b.ok and same and not note and model_ps("pid") == before, "a Tor session then writes no note and restarts nothing")
    stop_model()


def on_disk():
    serve(); args = model_args(); keys = os.listdir(CHATS)
    check(len(keys) == 1 and f"--cache-disk {CHATS}/{keys[0]} --cache-disk-max-size 20480 " in args + " ", "one that has it keeps chats on disk, 20 GB at most")
    check("--cache-ram 5120 " in args, "and holds 5 GB in memory: a chat of 200,000 tokens is saved only if it fits in there")
    check(os.path.isdir(args.split("--slot-save-path ")[1].split(" --")[0]), "and the saved starts keep their own folder")
    check(bool(re.fullmatch(r"\d+-\d+-[0-9a-f]{12}", keys[0])) and [os.stat(p).st_mode & 0o777 for p in (CHATS, f"{CHATS}/{keys[0]}")] == [0o700] * 2, "in a folder for this model and version that only you can open")
    put("slow", "12"); put("chats", "long"); t = time.time(); stop_model(); took = time.time() - t; put("slow", "0")
    check(took > 11 and saved() == ["long"], "a stop that takes 12 seconds is waited for")
    serve(); check(os.listdir(CHATS) == keys and open(T + "/at-start").read() == "long", "the chats are still there at the next start"); put("chats", ""); stop_model()
    put("version", "version: 1.1 (build 2)"); serve(); new = os.listdir(CHATS); stop_model()
    check(len(new) == 1 and new != keys and saved() == [], "another version of llama.cpp starts with an empty folder, and the old one is gone")
    os.utime(glob.glob(KIT + "/models/*/*00001-of*")[0], (1, 1)); serve(); newer = os.listdir(CHATS); stop_model()
    check(len(newer) == 1 and newer != new, "so does another model")
    full = "#!/bin/bash\necho 'Filesystem 1024-blocks Used Available Capacity Mounted'\necho '/dev/x 1 1 %d 1%% /'\n"
    script(BIN + "/df", full % (29 << 20)); up = serve(); args = model_args(); stop_model()
    check(up and "--cache-disk" not in args and "less than 30 GB is free, counting what the saved chats already take" in open(T + "/serve.log").read(), "with less than 30 GB free the model starts without it, and its log says why"); check("--cache-ram 4096 " in args, "and without the extra memory")
    script(BIN + "/df", full % (31 << 20)); serve(); args = model_args(); stop_model(); os.remove(BIN + "/df")
    check("--cache-disk" in args, "with more it is on")
    serve(CTX="196608"); args = model_args(); stop_model(); check("--cache-disk" in args and "--cache-ram 4096 " in args, "a Mac with a smaller context has shorter chats, and needs no extra memory")


def sizes():
    """The largest model that is there and that this Mac's memory allows, each with its own flags."""
    shutil.move(KIT + "/models", T + "/kept")
    def ask(gb, flag="--check"): put("memory", str(gb)); return subprocess.run([KIT + "/scripts/serve.sh", flag], env=ENV, capture_output=True, text=True)
    def runs(gb): put("memory", str(gb)); up = serve(); a = model_args() + " "; stop_model(); return a if up else ""
    has = lambda a, *flags: all(f" {f} " in a for f in flags)
    table = ("--lazy-mode on", "-ot per_layer_token_embd=CPU")
    check(ask(16).returncode == 1 and "not on this Mac" in ask(16).stderr, "no model at all")
    put_model("nine"); open(KIT + "/models/ornith-9b/mmproj-ornith-1.5-9b-f16.gguf", "w").write("x"); a = runs(16)
    check(has(a, f"-m {KIT}/models/{MODELS['nine'][0]}", "-c 98304", "--cache-ram 2048", "--ctx-checkpoints 8", "--temp 0.6", f"--mmproj {KIT}/models/ornith-9b/mmproj-ornith-1.5-9b-f16.gguf"), f"16 GB: the 9B with its own flags {a[-900:]}")
    check(a and not any(f in a for f in table) and a.count("--temp ") == 1, "and none of those for the n-gram table it does not have")
    check(ask(16, "--name").stdout == "Ornith 1.5 9B Heretic\n", "it tells its name")
    put_model("small"); a = runs(24)
    check(has(a, f"-m {KIT}/models/{MODELS['small'][0]}", "-c 98304", "--cache-ram 2048", "--ctx-checkpoints 8", "--temp 1.0", *table), f"24 GB: the small Swift {a[-900:]}")
    check(ask(24, "--name").stdout == "", "which has the name that opencode.jsonc gives"); check(MODELS["nine"][0] in runs(23), "a model that needs more memory than this Mac has is passed over")
    put_model("big"); a = runs(32)
    check(has(a, f"-m {KIT}/models/{MODELS['big'][0]}", "-c 262144", "--cache-ram 5120", "--temp 1.0", *table) and "--ctx-checkpoints" not in a, f"32 GB: all as before {a[-900:]}")
    check(ask(36, "--name").stdout == "" and MODELS["small"][0] in runs(31), "and 31 GB still gets the small one")
    os.remove(f"{KIT}/models/{MODELS['big'][1]}"); check(MODELS["small"][0] in runs(36), "half a model is none: a bigger Mac goes on with what is whole")
    os.remove(f"{KIT}/models/{MODELS['small'][1]}"); os.remove(f"{KIT}/models/{MODELS['nine'][0]}"); check(ask(36).returncode == 1, "and with only halves it says that the model is missing")
    shutil.rmtree(KIT + "/models"); shutil.move(T + "/kept", KIT + "/models"); put("memory", "36")


def tor_session():
    put("chats", "normal"); a = Session("p1"); a.leave(); before = model_ps("pid")
    t = Session("demo", tor=True); holder = open(NOTE).read().strip() if os.path.exists(NOTE) else ""
    check(before and t.ok and saved() == ["normal"] and healthy() and model_ps("pid") != before, "before a Tor session the model stops, which saves the open chats, and starts again")
    check(holder == str(t.p.pid), "the note holds the session's process number")
    put("chats", "tor"); code = t.leave()
    check(code != 1 and saved() == ["normal"] and not os.path.lexists(NOTE), "after it the Tor chat is gone from the disk, the normal one is there, and so the note is gone")
    check(not model_ps("pid"), "the model stays stopped")
    put("chats", ""); a = Session("p1"); check(a.ok and healthy() and open(T + "/at-start").read() == "normal", "the next project starts it again"); a.leave(); stop_model()
    # The user closes the Terminal window, and the server needs a moment to save.
    put("chats", "tor"); put("slow", "3"); ENV.update(START_TOR="y", TOR_BROWSER="/usr/bin/true"); os.remove(T + "/open.demo")
    w = Window(START, "projects/demo"); up = until(lambda: os.path.exists(T + "/open.demo"), 30); noted = os.path.exists(NOTE); w.close()
    check(up and noted and until(lambda: not os.path.lexists(NOTE), 20) and saved() == ["normal"], "closing the window deletes the Tor chat too"); put("slow", "0"); ENV["START_TOR"] = "n"
    # agent.sh by hand, and a Tor chat that goes on after Tor was turned off in the sidebar.
    for what, how in (("agent.sh --tor by hand", dict(tor=True, by="agent.sh")), ("a Tor chat that goes on without Tor", dict(CRITTER_LIST="tor"))):
        put("chats", "tor"); serve(); s = Session("demo", **how); noted = os.path.exists(NOTE); s.leave()
        check(noted and saved() == ["normal"] and not os.path.lexists(NOTE), what + " leaves nothing on disk either")


def two_sessions():
    put("chats", ""); a = Session("p1"); before = model_ps("pid"); t = Session("demo", tor=True); put("chats", "tor")
    check(before and t.ok and model_ps("pid") == before and os.path.exists(NOTE), "with another project open a Tor session does not stop the model")
    t.leave(); check(model_ps("pid") == before and os.path.exists(NOTE), "nor does its end")
    key = os.listdir(CHATS)[0]; open(f"{CHATS}/{key}/tor-1", "w").close()  # the server saves a chat too when its memory is full
    t = Session("demo", tor=True); t.leave(); a.leave()
    check(saved() == ["normal"] and not os.path.lexists(NOTE) and not model_ps("pid"), "when that project closes, the chats of both Tor sessions go")
    put("chats", ""); a = Session("p1"); before = model_ps("pid"); t = Session("demo", tor=True); put("chats", "tor"); a.leave()
    check(before and model_ps("pid") == before and os.path.exists(NOTE), "a project that closes first leaves the Tor session its model and its note")
    t.leave(); check(saved() == ["normal"] and not os.path.lexists(NOTE), "and the Tor chat goes when that one closes")
    # A project opened while a Tor session is closing: the model must not be stopped under it.
    put("chats", "tor"); put("slow", "4"); t = Session("demo", tor=True); os.kill(int(open(t.seen).read()), signal.SIGTERM); time.sleep(.5)
    a = Session("p1"); t.p.wait(60); time.sleep(1)
    check(a.ok and healthy() and saved() == ["normal"] and not os.path.lexists(NOTE), "a project opened while a Tor session closes gets a running model"); put("slow", "0"); put("chats", ""); a.leave(); stop_model()


def broken_off():
    for what, pid in (("a dead process number", None), ("the number of another program", os.getpid())):
        t = Session("demo", tor=True); t.crash(); put("chats", "tor"); shutdown(); was = saved()
        if pid: at = os.stat(NOTE); open(NOTE, "w").write(str(pid)); os.utime(NOTE, ns=(at.st_atime_ns, at.st_mtime_ns))
        put("chats", ""); serve(); check(was == ["normal", "tor"] and open(T + "/at-start").read() == "normal" and not os.path.lexists(NOTE), f"after a shutdown, with {what} in the note, serve.sh deletes the Tor chat before the server starts"); stop_model()
    t = Session("demo", tor=True); t.crash(); put("chats", "tor"); shutdown(); put("chats", ""); n = Session("demo", tor=True); at = saved(); n.leave()
    check(was == ["normal", "tor"] and n.ok and at == ["normal"], "so does the next Tor session")
    t = Session("demo", tor=True); note = os.stat(NOTE).st_mtime_ns; put("chats", "tor"); stop_model(); put("chats", ""); serve()
    check(open(T + "/at-start").read() == "normal tor" and os.stat(NOTE).st_mtime_ns == note, "with a live session serve.sh leaves the note alone")
    check(until(lambda: "tor" in saved(), 1), "its chat stays there meanwhile")
    r = forget(); check(r.returncode == 1 and os.path.exists(NOTE) and "tor" in saved(), "nothing is forgotten while a server could still write")
    t.leave(); check(saved() == ["normal"] and not os.path.lexists(NOTE), "and the session's end deletes the chat")


def abnormal():
    """Orders of events in which a Tor chat could stay."""
    # agent.sh is killed, and its OpenCode lives on.
    put("chats", ""); t = Session("demo", tor=True); note = os.stat(NOTE).st_mtime_ns; orphan = int(open(t.seen).read()); t.p.kill(); t.p.wait()
    put("chats", "tor"); a = Session("p1"); check(a.ok and os.path.exists(NOTE) and os.stat(NOTE).st_mtime_ns == note, "an OpenCode that outlives its agent.sh counts as a session: the note stays")
    a.leave(); check(os.path.exists(NOTE) and bool(model_ps("pid")), "also when another project closes")
    stop_model(); put("chats", ""); serve(); check(os.path.exists(NOTE), "also when the model is started again")
    put("chats", "tor-late"); end(orphan); a = Session("p1"); check(a.ok and saved() == ["normal"] and not os.path.lexists(NOTE), "once it has ended, the next start deletes its chats"); a.leave()
    # Two sessions close close together: the Tor one is still tidying up when the other one is done with OpenCode.
    put("chats", ""); a = Session("p1"); t = Session("demo", tor=True); put("chats", "tor")
    real = KIT + "/scripts/start.sh"; src = open(real).read(); assert src.count("lpm_restore; exit 0;") == 1
    script(real, src.replace("lpm_restore; exit 0;", f"[ ! -e '{T}/hold' ] || {{ touch '{T}/held'; sleep 4; }}; exit 0;"))  # as when it asks for the password
    note = os.stat(NOTE).st_mtime_ns; put("hold", ""); os.kill(int(open(t.seen).read()), signal.SIGTERM); held = until(lambda: os.path.exists(T + "/held"), 20); os.remove(T + "/hold")
    kept = os.path.exists(NOTE) and os.stat(NOTE).st_mtime_ns == note and not open(NOTE).read().strip(); alive = t.p.poll() is None; a.leave(); alive = alive and t.p.poll() is None; t.p.wait(60); script(real, src)
    check(held and kept, "a Tor session that closes beside an open one leaves its note without its number, with its time")
    check(alive and saved() == ["normal"] and not os.path.lexists(NOTE), "so the other one deletes the Tor chat, even if the first is still ending")
    # M after a crash.
    put("chats", ""); t = Session("demo", tor=True); t.crash(); put("chats", "tor"); stop_model()
    check(saved() == ["normal"] and not os.path.lexists(NOTE), "M after a crash deletes the Tor chat that the stop has saved")
    put("chats", ""); t = Session("demo", tor=True); put("chats", "tor"); stop_model(); check("tor" in saved() and os.path.exists(NOTE), "M during a Tor session leaves that to its end"); t.leave(); check(saved() == ["normal"], "which does it")
    # A Tor chat carried on without Tor: as at the start of a Tor session, what was open before is saved first.
    put("chats", "before"); serve(); was = model_ps("pid"); s = Session("demo", CRITTER_LIST="tor"); out = open(T + "/out.demo").read(); again = model_ps("pid") != was; put("chats", "tor"); s.leave()
    check(again and saved() == ["before", "normal"] and "It stops when" in out, "a Tor chat that goes on without Tor keeps the chats of before, and the window says that the model stops")
    os.remove(glob.glob(CHATS + "/*/before")[0]); put("chats", ""); serve(); was = model_ps("pid"); s = Session("demo", CRITTER_LIST="tor", CRITTER_SANDBOX="off"); check(s.ok and model_ps("pid") == was and not os.path.exists(NOTE), "without the sandbox no Tor chat is opened, so nothing restarts"); s.leave(); stop_model()
    # The launcher's project was deleted while start.sh waited.
    r = subprocess.run([KIT + "/scripts/agent.sh", "projects/gone"], env={**ENV, "CRITTER_UI": "1"}, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=30)
    check(r.returncode == 1 and "is not there any more" in r.stderr and not os.path.exists(KIT + "/projects/gone"), f"from the launcher a deleted project is not made anew: {r.returncode} {r.stderr[:200]}")
    # A dry run of agent.sh.
    serve(); open(NOTE, "w").write("1"); was = model_ps("pid"); subprocess.run([KIT + "/scripts/agent.sh", "projects/demo"], env={**ENV, "AGENT_DRYRUN": "1"}, stdin=subprocess.DEVNULL, capture_output=True)
    check(was and model_ps("pid") == was and os.path.exists(NOTE), "a dry run stops nothing and deletes nothing"); stop_model()
    # Another window is opening a Tor session: this one says that it waits.
    put("loading", ""); w = subprocess.Popen([START, "projects/demo"], env={**ENV, "START_TOR": "y", "TOR_BROWSER": "/usr/bin/true"}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    os.path.exists(T + "/open.demo") and os.remove(T + "/open.demo"); noted = until(lambda: os.path.exists(NOTE), 15)
    n = subprocess.Popen([START, "projects/p1"], env={**ENV, "TOR_BROWSER": "/usr/bin/true"}, stdin=subprocess.DEVNULL, stdout=(out := open(T + "/out.wait", "w")), stderr=out, start_new_session=True)
    says = until(lambda: "waiting" in open(T + "/out.wait").read(), 5); os.path.exists(T + "/open.p1") and os.remove(T + "/open.p1"); os.remove(T + "/loading")
    both = until(lambda: all(os.path.exists(f"{T}/open.{p}") for p in ("demo", "p1")), 40); check(noted and says and both, "a window that waits for another one says so, and both open")
    for p, name in ((w, "demo"), (n, "p1")): os.kill(int(open(f"{T}/open.{name}").read()), signal.SIGTERM); p.wait(60)


def proxy_starts():
    """START_TOR and START_PROXY, with a stand-in for agent.sh. Its own section: nothing here needs the real one."""
    login = T + "/home/Library/Application Support/critter/proxy-login"; ran = T + "/ran"; asked = T + "/tor-asked"
    help_was = open(T + "/help").read(); keep = {f: open(f"{KIT}/scripts/{f}").read() for f in ("start.sh", "agent.sh", "tor-check", "browser-filter.py")}; brew = open(BIN + "/brew").read()
    try:
        script(KIT + "/scripts/agent.sh", f"#!/bin/bash\necho \"$$ note=$(cat '{NOTE}' 2>/dev/null) $*\" >> '{ran}'\n")
        script(KIT + "/scripts/tor-check", f"#!/bin/bash\necho tor-check >> '{asked}'\n[ ! -e '{T}/tor-down' ]\n")
        script(BIN + "/brew", f"#!/bin/bash\necho \"brew $*\" >> '{asked}'\n")  # says that Tor is not started
        script(KIT + "/scripts/browser-filter.py", "import time; time.sleep(600)\n")
        os.makedirs(T + "/nowait"); script(T + "/nowait/sleep", "#!/bin/bash\n")
        def read(f): return open(f).read() if os.path.exists(f) else ""
        def start(tor, proxy, **env):
            for f in (ran, asked):
                if os.path.exists(f): os.remove(f)
            return subprocess.run([START, "projects/demo"], env={**ENV, "START_TOR": tor, "START_PROXY": proxy, **env}, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=120)
        def args(): return [l.split(" ", 2)[2] for l in read(ran).splitlines()]
        routes = (("n", "n", ""), ("y", "n", " --tor"), ("n", "y", " --proxy"), ("y", "y", " --tor --proxy"))
        none = start("n", "y")
        check(none.returncode == 1 and "No proxy login is saved. Press K in critter." in none.stderr and not os.path.exists(ran) and not read(asked), "with no login saved a proxy chat does not open, and critter says why")
        for name in ("START_TOR", "START_PROXY"):
            for value in ("1", "on", "true"):
                r = start("n", "n", **{name: value})
                check(r.returncode == 1 and f"{name} must be y or n" in r.stderr and not os.path.exists(ran) and not read(asked) and not model_ps("pid"), f"{name}={value} opens nothing and says why: {r.returncode} {r.stderr.strip()[-120:]!r}")
        for tor, proxy, flags in (("", "", ""), ("Yes", "No", "--tor ")):
            r = start(tor, proxy); check(r.returncode == 0 and args() == [flags + "projects/demo"], f"START_TOR={tor!r} START_PROXY={proxy!r} is taken as before: {args()}")
        os.remove(ran); w = Window(START, "projects/demo"); done = until(lambda: os.path.exists(ran), 40); w.close()
        check(done and b"Use the proxy?" not in w.out and args() == ["projects/demo"], "with no login saved nobody is asked about the proxy")
        os.makedirs(os.path.dirname(login), exist_ok=True); open(login, "w").close(); os.chmod(login, 0)  # never read: only whether it is there
        for tor, proxy, flags in routes:
            r = start(tor, proxy, START_DRYRUN="1")
            check(r.stdout == f"would run: scripts/agent.sh{flags} projects/demo\n" and not os.path.exists(ran), f"dry run, Tor {tor}, proxy {proxy}: {r.stdout.strip()}")
        for tor, proxy, flags in routes:
            r = start(tor, proxy); via = read(asked)
            check(r.returncode == 0 and args() == [(flags + " projects/demo").strip()], f"agent.sh gets{flags or ' no switch'}: {args()}")
            check(("brew services run tor" in via and "services start" not in via and "tor-check" in via) if tor == "y" else not via, f"Tor {tor}, proxy {proxy}: Tor is started and asked only for a Tor route: {via!r}")
        for answer, want in ((b"y\n", "--proxy projects/demo"), (b"\n", "projects/demo")):
            os.remove(ran); del ENV["START_TOR"]; w = Window(START, "projects/demo"); q = until(lambda: b"Tor mode?" in w.out, 10); w.type(b"n\n")
            q = q and until(lambda: b"Use the proxy? [y/N]" in w.out, 10); w.type(answer); done = until(lambda: os.path.exists(ran), 40); w.close(); ENV["START_TOR"] = "n"
            check(q and done and args() == [want], f"with a login saved it asks, and {answer!r} gives {want}")
        open(T + "/tor-down", "w").close(); r = start("y", "y", PATH=f"{T}/nowait:{ENV['PATH']}"); os.remove(T + "/tor-down")
        check(r.returncode == 1 and "Tor did not connect" in r.stderr and not os.path.exists(ran), "when Tor does not connect, a chat through Tor and the proxy does not open")
        check(read(asked).count("brew services run tor") == 2 and "brew services stop tor --keep" in read(asked) and "restart" not in read(asked), "its one restart does not make Tor start at login either")

        # What an earlier session leaves, as real processes with the command lines of the real ones.
        started = []
        def run(*argv):
            started.append(subprocess.Popen(argv, start_new_session=True, stderr=subprocess.DEVNULL)); threading.Thread(target=started[-1].wait, daemon=True).start(); return started[-1]
        def filt(port, route): return run("/usr/bin/python3", "-I", KIT + "/scripts/browser-filter.py", port, route, f"{T}/{route}/.")
        os.makedirs(T + "/old"); script(T + "/old/agent.sh", f"#!/bin/bash\n/bin/bash -c \"exec -a '{OC} --standalone' /bin/sleep 600\" &\nwait\n")
        def oc_of(p): return subprocess.run(["pgrep", "-P", str(p.pid)], capture_output=True, text=True).stdout.strip()
        try:
            for flags in (["--proxy"], ["--tor", "--proxy"]):  # open in another window: the clean-up of saved chats must see it
                old = run("/bin/bash", T + "/old/agent.sh", *flags, "projects/p"); up = until(lambda: oc_of(old), 5); os.makedirs(CACHES, exist_ok=True); open(NOTE, "w").write("1")
                r = subprocess.run([START, "--end-tor-chats"], env=ENV, capture_output=True, text=True, timeout=60)
                check(up and r.returncode == 0 and os.path.exists(NOTE), f"while an agent.sh {' '.join(flags)} session is open its saved chats are not cleaned up"); os.killpg(old.pid, signal.SIGKILL); old.wait(); os.path.exists(NOTE) and os.remove(NOTE)
            normal_filter, normal = filt("9225", "open"), run("/bin/bash", T + "/old/agent.sh", "projects/p")
            for flags, route, new in ((["--tor"], "tor", ("n", "y")), (["--proxy"], "proxy", ("y", "n")), (["--tor", "--proxy"], "tor-proxy", ("y", "y"))):
                old, f = run("/bin/bash", T + "/old/agent.sh", *flags, "projects/p"), filt("9224", route)
                up = until(lambda: oc_of(old) and oc_of(normal), 5); oc = oc_of(old); time.sleep(.5)
                r = start(*new)
                gone = until(lambda: f.poll() is not None and old.poll() is not None and subprocess.run(["ps", "-p", oc], capture_output=True).returncode != 0, 5)
                check(up and r.returncode == 0 and "closing the earlier session" in r.stdout and gone, f"a new routed session ends the earlier {route} one and its filter {r.stderr}")
            check(normal_filter.poll() is None and normal.poll() is None and bool(oc_of(normal)), "a normal session and its filter stay")
            old = filt("9224", "proxy"); time.sleep(.5)
            r = start("n", "n"); check(r.returncode == 0 and old.poll() is None, "a normal start ends no routed filter")
        finally:
            for p in started:
                try: os.killpg(p.pid, signal.SIGKILL)
                except OSError: pass

        # Chats of the private lists that the model saved to disk.
        put("help", "-cdisk, --cache-disk PATH")
        for tor, proxy, extra in (("n", "y", {}), ("y", "y", {}), ("n", "n", {"CRITTER_LIST": "proxy"}), ("n", "n", {"CRITTER_LIST": "tor-proxy"})):
            r = start(tor, proxy, **extra); line = read(ran).split()
            check(r.returncode == 0 and line[1:2] == [f"note={line[0]}"], f"Tor {tor}, proxy {proxy}, {extra}: the note says that chats saved from now on go: {line[1:2]}"); os.path.exists(NOTE) and os.remove(NOTE)
        for extra in ({"CRITTER_LIST": "open"}, {"CRITTER_LIST": "proxy", "CRITTER_SANDBOX": "off"}):
            r = start("n", "n", **extra); check(r.returncode == 0 and not os.path.lexists(NOTE), f"{extra}: no note")
    finally:
        stop_model(); put("help", help_was); os.path.exists(login) and os.remove(login); os.path.lexists(NOTE) and os.remove(NOTE)
        script(BIN + "/brew", brew)
        for f, text in keep.items(): script(f"{KIT}/scripts/{f}", text)


def tor_ends():
    """Tor goes with the last window of critter, if critter started it. With the real agent.sh and a stand-in for Homebrew that keeps Tor's state."""
    asked, up, ours = T + "/brew-asked", T + "/tor-up", CACHES + "/tor-started"; brew = open(BIN + "/brew").read()
    script(BIN + "/brew", f"""#!/bin/bash
echo "$*" >> '{asked}'
case "$2" in list) [ -e '{up}' ] && echo 'tor started' || echo 'tor none' ;; run) touch '{up}'; sleep "${{SLOW:-0}}" ;; kill) echo "Service \`tor\` is set to automatically restart and can't be killed." ;; stop) [ "$4" = --keep ] && rm -f '{up}' ;; esac
""")
    def session(**env):
        os.path.exists(T + "/open.demo") and os.remove(T + "/open.demo")
        w = subprocess.Popen([START, "projects/demo"], env={**ENV, "START_TOR": "y", "TOR_BROWSER": "/usr/bin/true", **env}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        return w if until(lambda: os.path.exists(T + "/open.demo"), 40) else check(False, "the session opens")
    def begin(*argv, **env): return subprocess.Popen(argv, cwd=KIT, env={**ENV, "START_TOR": "y", "TOR_BROWSER": "/usr/bin/true", **env}, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
    def end(): subprocess.run([START, "--end-tor", "1"], env=ENV)
    def leave(w): os.kill(int(open(T + "/open.demo").read()), signal.SIGTERM); w.wait(60)
    def other(line): return subprocess.Popen(["/bin/bash", "-c", 'exec -a "$0" /bin/sleep 600', line])
    try:
        w = session(); check(os.path.exists(up) and os.path.exists(ours), "critter starts Tor, and notes that it did"); leave(w)
        check(not os.path.exists(up) and not os.path.exists(ours), "Tor stops when the last window closes")
        for line in (f"/x/Python {KIT}/scripts/dash/ui.py {KIT}", f"bash {KIT}/scripts/start.sh projects/p1", f"bash {KIT}/scripts/agent.sh projects/p1"):
            w = session(); o = other(line); time.sleep(.3); leave(w); stays = os.path.exists(up) and os.path.exists(ours); o.kill(); o.wait()
            check(stays, f"but not while another one is open: {line.split('/scripts/')[1]}")
            subprocess.run([START, "--end-tor", "1"], env=ENV); check(not os.path.exists(up), "that one's end stops it")
        open(up, "w").close(); w = session(); noted = os.path.exists(ours); leave(w); check(not noted and os.path.exists(up), "a Tor that ran already is left running")
        os.remove(up); w = begin(START, "projects/demo", SLOW="3"); on = until(lambda: os.path.exists(up), 20); os.killpg(w.pid, signal.SIGHUP); w.wait(20); end()
        check(on and not os.path.exists(up), "Tor also stops if the window was closed while Tor was starting")
        for old in ("", "another start of this Mac\n"):
            open(up, "w").close(); open(ours, "w").write(old); end()
            check(os.path.exists(up) and not os.path.exists(ours), f"a note from before the Mac was started again stops nobody's Tor: {old!r}")
        os.remove(up)
        for argv in (("bash", "scripts/start.sh", "projects/demo"), ("bash", "scripts/agent.sh", "--tor", "projects/demo")):   # the second goes on with the Tor of the first
            os.path.exists(T + "/open.demo") and os.remove(T + "/open.demo"); by_hand = "agent" in argv[1]
            if by_hand: open(up, "w").close(); open(ours, "w").write(noted_as)
            w = begin(*argv, SLOW="3"); on = until(lambda: os.path.exists(T + "/open.demo" if by_hand else up), 40); noted_as = open(ours).read(); end()
            check(on and os.path.exists(up), f"one started by hand counts as open too: {' '.join(argv)}"); until(lambda: os.path.exists(T + "/open.demo"), 40); leave(w)
            check(not os.path.exists(up), "and Tor stops at its end")
        said = open(asked).read(); check("services start" not in said and "restart" not in said and said.count("services stop tor") == said.count("services stop tor --keep"), "and nothing changes whether Tor starts at login")
    finally:
        script(BIN + "/brew", brew); [os.remove(f) for f in (up, ours) if os.path.exists(f)]


def proxy_chats():
    """With the real agent.sh: a session with the proxy on, and a chat of a proxy list that goes on after the proxy was turned off."""
    login = T + "/home/Library/Application Support/critter/proxy-login"; os.makedirs(os.path.dirname(login), exist_ok=True); open(login, "w").close()  # only whether it is there counts
    for tor in (False, True):
        put("chats", ""); a = Session("p1"); a.leave(); stop_model(); was = saved()
        s = Session("demo", tor=tor, START_PROXY="y"); noted = os.path.exists(NOTE) and open(NOTE).read().strip() == str(s.p.pid); put("chats", "private"); s.leave()
        check(s.ok and noted and saved() == was and not os.path.lexists(NOTE) and not model_ps("pid"), f"a session with the proxy{' and Tor' * tor} on leaves no copies of its chats and no note: {saved()}"); put("chats", "")
    os.remove(login)
    for lst in ("proxy", "tor-proxy"):
        put("chats", ""); a = Session("p1"); a.leave(); stop_model(); was = saved()
        serve(); s = Session("demo", CRITTER_LIST=lst); noted = os.path.exists(NOTE); put("chats", "private-" + lst); s.leave()
        check(s.ok and noted and saved() == was and not os.path.lexists(NOTE), f"the copies of a {lst} chat are deleted at its end"); put("chats", "")


def kept_on_purpose():
    """KEEP_TOR_CHATS=1 in local.env: the owner wants the copies of Tor and proxy chats kept, as for any other chat."""
    env = KIT + "/local.env"; had = open(env).read() if os.path.exists(env) else None
    try:
        for line, keeps in (("KEEP_TOR_CHATS=1", True), ("KEEP_TOR_CHATS=0", False), ("#KEEP_TOR_CHATS=1", False)):
            open(env, "w").write((had or "") + line + "\n")
            put("chats", ""); a = Session("p1"); a.leave(); was, before = model_ps("pid"), saved()
            t = Session("demo", tor=True); same = model_ps("pid") == was; noted = os.path.lexists(NOTE); put("chats", "tor"); t.leave(); up = bool(model_ps("pid"))
            stop_model(); put("chats", "")
            if keeps:
                check(was and t.ok and same and up and not noted, f"with {line} a Tor session neither restarts the model nor stops it")
                check(saved() == sorted(before + ["tor"]), f"and its chat stays on disk: {saved()}")
                serve(); s = Session("demo", CRITTER_LIST="proxy"); check(s.ok and not os.path.lexists(NOTE), "nor does a proxy chat that goes on without the proxy leave a note"); s.leave(); stop_model()
                [os.remove(f) for f in glob.glob(CHATS + "/*/tor")]
            else: check(noted and not up and saved() == before, f"with {line} the copies are deleted as before: {saved()}")
    finally: os.remove(env) if had is None else open(env, "w").write(had)


def linked():
    """~/Library/Caches/critter itself is a link: nothing could be deleted there, so nothing is saved there."""
    os.rename(CACHES, T + "/moved"); os.symlink(T + "/moved", CACHES)
    up = serve(); args = model_args(); stop_model(); check(up and "--cache-disk" not in args and "is a link" in open(T + "/serve.log").read(), "with a linked folder above it no chat is saved to disk, and the log says why")
    t = Session("demo", tor=True); check(t.ok and "--cache-disk" not in model_args() and t.leave() != 1 and not os.path.lexists(NOTE), "a Tor session still opens and closes")
    stop_model(); os.remove(CACHES); os.rename(T + "/moved", CACHES)


def only_those():
    """What --forget-tor-chats deletes, and what it refuses."""
    folder = glob.glob(CHATS + "/*")[0]; keep = T + "/keep"; os.mkdir(keep); open(keep + "/file", "w").close()
    def note(): time.sleep(.02); open(NOTE, "w").write("1"); time.sleep(.02)
    note(); os.symlink(keep + "/file", folder + "/link"); os.mkdir(folder + "/sub"); open(folder + "/sub/deep", "w").close(); os.symlink(keep, CHATS + "/linked"); open(CHATS + "/beside", "w").close(); open(CACHES + "/other", "w").close(); open(folder + "/tor", "w").close()
    r = forget(); check(r.returncode == 0 and saved() == ["file", "link", "normal", "sub"] and all(map(os.path.exists, (folder + "/sub/deep", CHATS + "/beside", CACHES + "/other", keep + "/file"))), "only files directly in the folder go, and no link is followed")
    os.remove(folder + "/link"); shutil.rmtree(folder + "/sub"); os.remove(CHATS + "/linked"); os.remove(CHATS + "/beside")
    note(); open(folder + "/tor", "w").close(); os.chflags(folder + "/tor", 2); r = forget(); os.chflags(folder + "/tor", 0)  # 2: locked, as in Finder
    check(r.returncode == 1 and r.stderr and os.path.exists(NOTE), "when one cannot be deleted the note stays, and it ends with 1")
    os.rename(NOTE, T + "/real-note"); os.symlink(T + "/real-note", NOTE); r = forget(); check(r.returncode == 1 and "tor" in saved(), "a note that is a link is refused"); os.remove(NOTE); os.rename(T + "/real-note", NOTE)
    os.rename(CHATS, T + "/elsewhere"); os.symlink(T + "/elsewhere", CHATS); r = forget(); check(r.returncode == 1 and os.path.exists(NOTE) and "tor" in saved(), "so is a folder that is a link")
    up = serve(); check(up and "--cache-disk" not in model_args(), "and the model does not use that folder"); stop_model(); os.remove(CHATS); os.rename(T + "/elsewhere", CHATS)
    check(forget().returncode == 0 and saved() == ["normal"] and forget().returncode == 0, "then it works, also a second time with no note")
    os.mkdir(NOTE); t = subprocess.run([START, "projects/demo"], env={**ENV, "START_TOR": "y"}, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    check(t.returncode == 1 and "Tor" in t.stderr, "a Tor session whose note cannot be written does not open"); os.rmdir(NOTE)


def model_ps(field):
    """One ps field of the stand-in model, or ''."""
    for line in subprocess.run(["ps", "-axo", f"{field}=,command="], capture_output=True, text=True).stdout.splitlines():
        if "--alias " + ALIAS in line and "llama-server" in line.split(None, 1)[1][:13]:
            return line.split()[0]
    return ""


try:
    os.makedirs(BIN); os.makedirs(KIT + "/projects/demo"); os.makedirs(T + "/home")
    shutil.copytree(ROOT + "/scripts", KIT + "/scripts", ignore=shutil.ignore_patterns("__pycache__"))
    for f in ("start.sh", "serve.sh", "dash/status.py"):
        p = f"{KIT}/scripts/{f}"
        script(p, open(p).read().replace("8080", PORT).replace("alias qwen4-heretic", "alias " + ALIAS))
    real = 'PROXY_SETTINGS = "/Library/Preferences/SystemConfiguration/preferences.plist"'
    s = open(KIT + "/scripts/dash/status.py").read(); assert s.count(real) == 1
    script(KIT + "/scripts/dash/status.py", s.replace(real, f'PROXY_SETTINGS = "{T}/proxy.plist"'))  # this Mac's own proxy must not come up
    script(BIN + "/networksetup", "#!/bin/bash\nexit 1\n")
    put_model(); put("memory", "36"); script(BIN + "/sysctl", f"#!/bin/bash\n[ \"$*\" = '-n hw.memsize' ] || exec /usr/sbin/sysctl \"$@\"\necho $(($(cat '{T}/memory') << 30))\n")
    script(KIT + "/scripts/agent.sh", f"#!/bin/bash\ntouch '{T}/session'\nexec sleep 600\n")  # stands in for the open session
    script(BIN + "/osascript", f"#!/bin/bash\necho \"$@\" >> '{T}/osascript'\n")
    script(T + "/server.py", STOP + "class H(h.BaseHTTPRequestHandler):\n"
           f"    def do_GET(s): wait = os.path.exists('{T}/loading'); s.send_response(503 if wait else 200); s.end_headers(); s.wfile.write(b'Loading model' if wait else b'{{\"status\":\"ok\"}}')\n"
           "    def do_POST(s):\n        import socket\n        try: socket.create_connection(('127.0.0.1', s.server.server_port), 2); said = b'connected'\n        except OSError as e: said = str(e.errno).encode()\n"
           "        s.send_response(200); s.end_headers(); s.wfile.write(said)\n"
           "    def log_message(*a): pass\nh.ThreadingHTTPServer(('127.0.0.1', int(sys.argv[sys.argv.index('--port') + 1])), H).serve_forever()\n")
    put("version", "version: 1.0 (build 1)"); put("help", "--cache-ram N   set the maximum cache size")
    script(BIN + "/llama-server", f"#!/bin/bash\ncase \"$1\" in --help | --version) cat '{T}/'${{1#--}}; exit ;; esac\nexec -a llama-server python3 '{T}/server.py' \"$@\"\n")

    w = Window(START, "projects/demo")
    check(until(lambda: os.path.exists(T + "/session"), 25) and healthy(), "the model starts and the session opens")
    check(not os.path.exists(T + "/osascript"), "no second Terminal window is opened")
    check(model_ps("tty") == "??", "the model has no terminal")
    said = urllib.request.urlopen(f"http://127.0.0.1:{PORT}/out", b"", timeout=5).read()
    check(said == b"1", f"and cannot connect to anything, so no client can have it fetch an address: {said}")
    w.type(b"\x03")
    check(healthy(), "Ctrl-C in the launcher window leaves the model running")
    w.close()
    check(healthy(), "closing the launcher window leaves the model running")

    before = model_ps("pid")
    os.remove(T + "/session"); open(T + "/loading", "w").close()
    w = Window(START, "projects/demo")
    waits = until(lambda: b"still loading" in w.out, 10); time.sleep(2)
    check(waits and model_ps("pid") == before and not os.path.exists(T + "/session"), "the next start waits while the model is still loading")
    os.remove(T + "/loading")
    check(until(lambda: os.path.exists(T + "/session"), 25) and before != "" and model_ps("pid") == before, "then it uses that one")
    w.close()
    check(healthy(), "closing the window with a session open leaves the model running")

    for name in ("p1", "p2", "p3", "p4", "p5", "p6", "p7", "zebra"):  # curses sends only changed letters, so the last name shares none
        os.makedirs(f"{KIT}/projects/{name}")
    w = Window(sys.executable, KIT + "/scripts/dash/ui.py", KIT)
    check(until(lambda: b"ready" in w.out, 10), "the launcher shows the model as ready")
    hidden = b"zebra" not in w.out
    w.type(b"\x1bOB" * 5)  # Down
    check(hidden and b"zebra" in w.out, "the project list scrolls to the last project")
    w.type(b"m"); w.type(b"\x1b"); time.sleep(1.5)
    check(healthy(), "M then Esc keeps the model")
    w.type(b"m"); w.type(b"\n")
    check(until(lambda: not healthy() and not model_ps("pid"), 15), "M then Enter stops the model")
    w.type(b"q")
    check(w.close() == 0, "the launcher still quits cleanly")

    shutil.move(KIT + "/models", T + "/models"); os.remove(T + "/session")
    script(KIT + "/install.sh", f"#!/bin/bash\necho \"$INSTALL_DIR\" > '{T}/installer'\nmv '{T}/models' \"$INSTALL_DIR/\"\n")
    w = Window(START, "projects/demo")
    asked = until(lambda: b"Download it now?" in w.out, 10)
    w.type(b"n\n")
    check(asked and w.close() != 0 and not os.path.exists(T + "/installer") and not healthy(), "with no model it asks first; no downloads nothing")
    r = subprocess.run([START, "projects/demo"], env=ENV, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    check(r.returncode != 0 and not os.path.exists(T + "/installer"), "nor does a start with nobody to answer")
    w = Window(START, "projects/demo")
    until(lambda: b"Download it now?" in w.out, 10); w.type(b"\n")
    check(until(lambda: os.path.exists(T + "/session"), 25) and healthy() and open(T + "/installer").read().strip() == KIT, "yes runs the installer, then starts the model")
    w.close(); subprocess.run([START, "--stop-model"], env=ENV)

    server = open(BIN + "/llama-server").read(); script(BIN + "/llama-server", "#!/bin/bash\necho 'error: stand-in could not load the model' >&2\nexit 1\n")
    t = time.time()
    r = subprocess.run([START, "projects/demo"], env=ENV, stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    check(r.returncode != 0 and "stand-in could not load the model" in r.stderr, "a failed start shows the reason from the log")
    check(time.time() - t < 8, "and does so quickly")
    subprocess.run([START, "projects/demo"], env=ENV, stdin=subprocess.DEVNULL, capture_output=True, timeout=60)
    check("could not load" in open(T + "/home/Library/Logs/critter/model.previous.log").read(), "the log before it is kept")

    # Chats on disk: the real agent.sh, with stand-ins for Tor, its browser, sandbox-exec and OpenCode. start.sh must see none of the real ones.
    script(BIN + "/llama-server", server); shutil.copy(ROOT + "/scripts/agent.sh", KIT + "/scripts/agent.sh")
    src = open(START).read()
    for a, b in (("opencode --standalone", OC + " --standalone"), ("9222 9224", "19222 19224")):
        assert a in src, "start.sh changed: this test must not see real processes"; src = src.replace(a, b)
    script(START, src); src = open(KIT + "/scripts/serve.sh").read(); script(KIT + "/scripts/serve.sh", src.replace("opencode --standalone", OC + " --standalone"))
    script(KIT + "/scripts/tor-check", "#!/bin/bash\n"); script(BIN + "/brew", "#!/bin/bash\necho 'tor started'\n"); script(BIN + "/opencode", "#!/bin/bash\n")
    # As the real one: OpenCode runs with the session's mark, so stop-leftovers finds it.
    script(BIN + "/sandbox-exec", f"#!/bin/bash\nfor a in \"$@\"; do case \"$a\" in MARK=*) M=$a ;; esac; done\necho $$ > '{T}/open.'${{PWD##*/}}\n"
           f"exec /usr/bin/sandbox-exec -D \"$M\" -p '(version 1)(allow default)(deny mach-lookup (global-name (param \"MARK\")))' /bin/bash -c \"exec -a '{OC} --standalone' /bin/sleep 600\"\n")
    try: proxy_starts()
    except Exception as e: check(False, f"proxy_starts: {type(e).__name__} {e}")
    old_llama()
    put("help", "-cdisk, --cache-disk PATH   directory of the disk prompt cache\n--cache-disk-max-size N")
    for part in (tor_ends, on_disk, sizes, tor_session, proxy_chats, kept_on_purpose, two_sessions, broken_off, abnormal, linked, only_those):
        try: part()
        except Exception as e: check(False, f"{part.__name__}: {type(e).__name__} {e}")
finally:
    if (p := model_ps("pid")):
        os.kill(int(p), signal.SIGKILL)
    for f in glob.glob(T + "/open.*"):
        if subprocess.run(["ps", "-o", "command=", "-p", pid := open(f).read().strip()], capture_output=True, text=True).stdout.startswith(OC): os.kill(int(pid), signal.SIGKILL)
    shutil.rmtree(T, ignore_errors=True)
print("FAILED" if failed else "all passed")
sys.exit(1 if failed else 0)
