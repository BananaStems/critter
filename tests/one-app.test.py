"""The launcher comes back when a project is left, and performance mode is set up once. Usage: python3 tests/one-app.test.py [test names]
Works on a copy of the scripts with stand-ins for the session, the model, sudo and pmset: it stops no real process and changes no setting."""
import fcntl, importlib.util, json, os, plistlib, re, shutil, struct, subprocess, sys, termios, threading, time

from launcher_screen import ROOT, T, Critter, check, guard, results, script


LARGE = 40, 140  # room for the line above ENTER in one piece


def switching():
    w = Critter("switching"); w.home()
    check(w.open() and w.read("sessions")[-1].startswith("projects/alpha "), "Enter opens the first project")
    check("ui=1" in w.read("sessions")[-1], "it asks for the last chat")
    w.leave(); check(w.home() and b"\x1b[?1h" in w.out, "leaving a project brings the launcher back, arrow keys included")
    w.open("\x1bOC\n"); check(w.read("sessions")[-1].startswith("projects/beta "), "another project opens")
    w.leave(); w.home(); w.open(); check(w.read("sessions")[-1].startswith("projects/beta "), "the project just left is still selected")
    w.leave("fail"); check(w.until("WHY-IT-FAILED") and w.until("Press Enter") and not w.until("PROJECTS", 1), "a failure stays on screen")
    w.type("\n"); check(w.home(), "until Enter")
    w.open(); w.leave("kill"); check(w.until("\x1b[?1003l") and w.until("Press Enter"), "after a killed session the mouse reports stop")
    w.type("\n"); check(w.home() and w.open(), "and the launcher works on"); w.leave(); w.home()
    w.type("q"); check(w.until(None) and w.code == 0, "Q quits")


def widening():
    w = Critter("widening"); check(w.until("\x1b[8;40;140t") and w.home(), "a small window is asked to grow when critter opens")
    w.type("\n"); w.until("SESSION-OPEN"); w.leave(); w.home(); w.type("\n"); w.until("SESSION-OPEN", 5)
    w.leave(); check(w.home() and w.all.count(b"\x1b[8;40;140t") == 1, "but only once"); w.type("q"); w.until(None)


def loading():
    w = Critter("loading"); w.home(); open(w.d + "/loading", "w").close(); w.type("\n")
    w.until("starting the model"); time.sleep(.5); w.type("\x03")
    check(w.home(), "Ctrl-C while the model loads goes back to the launcher"); w.type("q"); w.until(None)


def tor():
    w = Critter("tor", size=LARGE); w.home(); w.type("t"); time.sleep(.3); w.type("\n")
    check(w.until("Go back"), "Tor is explained first"); check(w.open() and w.read("sessions")[-1].startswith("--tor "), "then the session opens through Tor")
    w.leave(); check(w.shows("Websites see a Tor address. Slower.", "PRE-FLIGHT") and b"1.2.3.4" not in w.all, "with Tor on the launcher names no address: the next session's is not known yet")
    check(w.open() and w.read("sessions")[-1].startswith("--tor "), "the switch stays on, and it is explained once"); w.leave(); w.home(); w.type("q"); w.until(None)


def keep_list():
    """Performance mode must not quit the kinds of app it promises to keep. The ids are the real ones."""
    kept = """net.tunnelblick.tunnelblick com.windscribe.gui.macos com.cloudflare.1dot1dot1dot1.macos com.cloudflare.warp.updater com.tunnelbear.mac.TunnelBear ch.protonvpn.mac net.mullvad.vpn
        com.electron.outline-manager com.cyberghostsrl.cyberghostmac com.algoritmico.mac.Passepartout com.qiuyuzhou.ShadowsocksX-NG2 net.yanue.V2rayU io.github.clash-verge-rev.clash-verge-rev com.zerotier.ZeroTier-One
        com.twingate.macos com.1password.1password me.proton.pass.electron com.markmcguill.strongbox.mac com.hicknhacksoftware.MacPass com.SiberSystems.RoboForm pw.buttercup.desktop com.radiosilenceapp.client
        com.nextcloud.desktopclient com.box.desktop com.shirtpocket.SuperDuper4 mega.mac com.apple.Safari""".split()
    quits = ["com.example.app", "com.spotify.client", "com.google.Chrome", "ch.protonmail.desktop"]
    start = open(ROOT + "/scripts/start.sh").read(); f = start[start.index("agents_filter() {"):]; f = f[:f.index("\n}\n") + 3]
    got = subprocess.run(["bash", "-c", f + "agents_filter"], input="\n".join(kept + quits) + "\n", capture_output=True, text=True).stdout.split()
    check(got == quits, f"VPN, password, security and sync apps stay open, others are quit: {got}")


def performance():
    services = lambda w: script(w.d + "/bin/brew", f"#!/bin/bash\necho \"$*\" >> '{w.d}/brew'\necho 'Name Status'; echo 'tor started'; echo 'exampledb started'; echo 'other none'\n")
    w = Critter("performance", lpm=(0, 1), before=services); w.home(); w.type("p"); time.sleep(.3); w.type("\n")
    check(w.until("quits these apps") and w.until("Example App") and w.until("Go back") and not w.read("quit"), "performance mode first names the apps it quits"); w.type("q")
    check(w.home() and not w.read("quit") and not w.read("sudo") and not w.read("sessions"), "Q there changes nothing"); w.type("\n"); w.until("Go back")
    check(w.open() and "perf=1 ui=1 restore= " in w.read("sessions")[-1] + " " and open(w.lpm).read().split() == ["0", "0"], "performance mode turns Low Power Mode off")
    asked = [l for l in w.read("brew") if "list" not in l]; check(asked == ["services stop exampledb --keep"], f"it stops the services that run, but not Tor, and they come back at the next login: {asked}")  # Homebrew refuses kill for most
    w.ask("tor off ses_p1"); check(w.opened(False, "chat=ses_p1 list=") and "perf=1" in w.read("sessions")[-1] and len(w.read("quit")) == 1 and len(w.read("sudo")) == 1 and open(w.lpm).read().split() == ["0", "0"], "nor does a switch in a chat set it up again")
    w.leave(); w.home(); w.open()
    check("perf=1" in w.read("sessions")[-1] and len(w.read("quit")) == 1 and len(w.read("sudo")) == 1, "a switch neither quits apps nor asks for the password again")
    w.leave(); w.home(); w.type("p"); time.sleep(.3); w.open()
    check("perf= " in w.read("sessions")[-1] and open(w.lpm).read().split() == ["0", "1"], "turning it off puts Low Power Mode back, on battery only")
    w.leave(); w.home(); w.type("p"); time.sleep(.3); w.type("\n"); w.until("Go back"); w.open(); w.leave(); w.home(); n = len(w.read("sudo")); w.type("q")
    check(w.until(None) and w.code == 0 and open(w.lpm).read().split() == ["0", "1"] and len(w.read("sudo")) == n + 1, "so does quitting")


# A killed launcher ends only once somebody reads its last picture, or its terminal is closed.
def closed_window():
    """The window is closed in performance mode: the next start puts Low Power Mode back."""
    w = Critter("closed", lpm=(0, 1)); w.home(); w.type("p"); time.sleep(.3); w.type("\n"); w.until("Go back"); w.open(); first = w.pid, w.fd
    lpm = lambda: open(w.lpm).read().split()
    w.start(); w.home(); w.type("q"); w.until(None); check(lpm() == ["0", "0"], "a second window leaves the performance mode of the first alone")
    os.kill(first[0], 9); os.close(first[1]); os.waitpid(first[0], 0); w.start(); w.home(); w.type("q")
    check(w.until(None) and lpm() == ["0", "1"], "after a closed window the next start puts Low Power Mode back"); n = len(w.read("sudo"))
    w.start(); w.home(); w.type("q"); check(w.until(None) and len(w.read("sudo")) == n, "and asks for the password only once")


def tor_ends():
    """The Tor that critter started stops with its window: with Q, and with the window's red button."""
    def ours(w): d = w.d + "/home/Library/Caches/critter"; os.makedirs(d, exist_ok=True); open(d + "/tor-started", "w").write(subprocess.check_output([w.d + "/bin/sysctl", "-n", "kern.bootsessionuuid"], text=True))
    def stopped(w):
        done = lambda: "services stop tor --keep" in w.read("brew") and not os.path.exists(w.d + "/home/Library/Caches/critter/tor-started"); end = time.time() + 8
        while time.time() < end and not done(): time.sleep(.1)
        return done()
    w = Critter("tor-quit", before=ours); w.home(); w.type("q"); check(w.until(None) and w.code == 0 and stopped(w), "Q stops the Tor that critter started")
    w = Critter("tor-closed", before=ours); w.home(); os.close(w.fd); os.waitpid(w.pid, 0); check(stopped(w), "so does closing the window")
    w = Critter("tor-other"); w.home(); w.type("q"); w.until(None); time.sleep(1); check("services stop tor --keep" not in w.read("brew"), "a Tor that critter did not start stays")


def making():
    """A new project, on a Mac whose shell names a language macOS lacks, in a window that is made tiny."""
    w = Critter("making", before=lambda w: w.env.update(LC_ALL="en_US.utf8")); check(w.home(), "a language setting that macOS lacks does not stop critter")
    w.type("n"); w.until("New project name"); w.until("Cancel"); new = w.kit + "/projects/gamma"; os.makedirs(new); open(new + "/plan.txt", "w").write("the newer plan")
    size = lambda rows: (fcntl.ioctl(w.fd, termios.TIOCSWINSZ, struct.pack("HHHH", rows, 80, 0, 0)), time.sleep(.5), w.until("\0", .2))
    size(5); size(24); check(w.code is None, "nor does a window made tiny while it asks")
    w.type("gamma\n"); check(w.until("already") and open(new + "/plan.txt").read() == "the newer plan", "a project made in the meantime is not overwritten"); w.type("\x1b"); w.home(); w.type("q"); w.until(None)


def other_model():
    sys.path.insert(0, ROOT + "/scripts"); from dash import status
    status.fetch = lambda url: '{"status":"ok"}'; status._out = lambda *a: (1, ""); check(status.model()["state"] == "off", "another program on the model's port is not taken for the model")
    status.fetch = lambda url: None; status._out = lambda *a: (0, "1"); check(status.model()["state"] == "loading", "the AI model that hangs can still be stopped")
    versions()  # after the above and not beside it: both replace status._out


def folders():
    w = Critter("folders"); w.home(); out = w.kit + "/projects/alpha/output"; os.symlink("/System/Applications/Chess.app", out)
    w.type("o"); any(w.read("finder") or time.sleep(.1) for _ in range(50)); check(w.read("finder") == ["-R " + out], "O shows the output folder and never opens what is there")
    w.type("q"); w.until(None)


def updating():
    """A made-up public repo with two newer versions, its installer a stand-in that can be told to fail."""
    who = {"GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    def git(d, *a): return subprocess.run(["git", "-C", d, *a], env={**os.environ, **who}, capture_output=True, text=True, check=True).stdout.strip()
    def installer(name): return f"#!/bin/bash\n[ \"${{INSTALL_ANSWERS+set}}\" = set ] && echo \"{name} $INSTALL_DIR\" >> \"$HOME/installed\"\n[ ! -e \"$HOME/slow\" ] || {{ echo HALF-WAY; sleep 20; }}\n[ ! -e \"$HOME/fail\" ]\n"
    old = "# History\n\n## 1.9 - 01/02/2026\n- Ancient note\n"
    new = "# History\n\n## 1.11 - 03/02/2026\n- Zebra note\n\n## 1.10 - 02/02/2026\n- Quokka note\n\n" + old.split("\n\n", 1)[1]
    def repo(w):
        k, pub = w.kit, w.d + "/pub"
        open(k + "/CHANGELOG.md", "w").write(old.replace("## 1.9", "## Unreleased\n- Numbat note\n\n## 1.9")); script(k + "/install.sh", installer("old")); open(k + "/.gitignore", "w").write("projects/\n__pycache__/\n")
        git(k, "init", "-q", "-b", "stable"); git(k, "add", "-A"); git(k, "commit", "-qm", "1.9")
        git(w.d, "clone", "-q", k, pub); git(k, "remote", "add", "origin", pub); git(k, "fetch", "-q"); git(k, "branch", "-q", "-u", "origin/stable")
        open(pub + "/CHANGELOG.md", "w").write(new); script(pub + "/install.sh", installer("new")); git(pub, "commit", "-qam", "1.11")
    w = Critter("updating", before=repo, size=LARGE); was = git(w.kit, "rev-parse", "HEAD"); now = git(w.d + "/pub", "rev-parse", "HEAD")
    def at(): return git(w.kit, "rev-parse", "HEAD") if not git(w.kit, "status", "--short", "-uno") else "changed files"
    mark = w.kit + "/.git/critter-update"
    def again(): w.start(); return w.until("Later")
    w.home(); end = time.time() + 15
    while not w.read("asked") and time.time() < end: time.sleep(.1)
    check(len(w.read("asked")) == 1 and not w.until("Later", 1), "with GitHub out of reach nothing is said")
    w.type("u"); time.sleep(.5); w.type("v"); check(w.until("Ancient note"), "V shows the version history, and U does nothing yet"); w.type("\n"); w.home(); w.type("q"); w.until(None)

    open(w.d + "/public", "w").write(new); w.start()
    check(w.until("1.11 is ready") and w.until("Zebra note") and w.until("Quokka note") and w.until("Later") and b"Ancient" not in w.out, "a newer version is offered with the notes of every version in between")
    w.type("\n"); time.sleep(.5); check(not w.read("sessions") and at() == was, "Enter there starts nothing"); w.type("\x1b")
    check(w.shows("An update is ready: press U"), "Esc is later, with a reminder on the main screen"); check(w.open(), "and projects open as before"); w.leave(); w.home()

    w.type("q"); w.until(None); os.makedirs(os.path.dirname(note(w)), exist_ok=True)
    open(note(w), "w").write(json.dumps({"kit": w.kit, "pid": 0, "files": {"x": "1"}, "tracked": []})); w.all = b""; w.start(); w.shows(CHANGED); w.type("x")
    check(w.shows("Update waits") and not w.until("Later", 2), "while changed files wait for an answer, no update is offered")
    w.type("u"); check(w.shows(CHANGED), "U shows them"); w.type("x"); check(w.shows("The update waits") and at() == was, "and does not update"); w.type("\n"); w.home()
    w.type("u"); w.shows(CHANGED); w.type("y"); check(w.shows("1.11 is ready"), "once they are answered the update is offered"); w.type("\x1b"); w.home()

    open(w.d + "/home/fail", "w").close(); w.type("u"); w.until("Later"); w.type("u")
    check(w.until("still on version 1.9") and w.until(None) and w.code != 0 and at() == was and w.read("home/installed") == ["new " + w.kit], "an installer that fails leaves the old version")
    os.rename(w.d + "/home/fail", w.d + "/home/slow"); os.unlink(w.d + "/home/installed"); again(); w.type("u"); half = w.until("HALF-WAY") and at() == now
    for _ in range(4):
        if w.code is None: w.type("\x03"); w.until("\0", .02)  # keep reading: Ctrl-C drops what was printed and not read yet
    check(half and w.until("still on version 1.9") and w.until(None) and at() == was and not os.path.exists(mark), "so does Ctrl-C half way, pressed more than once")
    again(); w.type("u"); half = w.until("HALF-WAY") and at() == now; pid = int(open(mark).read().split()[1])
    r = subprocess.run([w.kit + "/scripts/launch"], env=w.env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    check(half and r.returncode != 0 and "another window" in r.stdout and at() == now, "a second window waits for the update")
    os.kill(pid, 9); w.until(None); half = at() == now; w.start(w.kit + "/scripts/launch")
    check(half and w.until("1.11 is ready") and w.until("Later") and at() == was and not os.path.exists(mark), "after a crash the next launch goes back, and offers it again"); w.type("\x1b"); w.home(); w.type("q"); w.until(None); os.rename(w.d + "/home/slow", w.d + "/home/fail")
    open(w.kit + "/install.sh", "a").write("# mine\n"); again(); w.type("u")
    check(w.until("still on version 1.9") and w.until(None) and git(w.kit, "rev-parse", "HEAD") == was and len(w.read("home/installed")) == 2 and "# mine" in open(w.kit + "/install.sh").read(), "a file changed by hand stops the update and is kept")
    git(w.kit, "checkout", "-q", "install.sh"); os.unlink(w.d + "/home/fail"); again(); w.type("u")
    check(w.until("Press Enter") and at() == now and len(w.read("home/installed")) == 3 and sorted(f for f in os.listdir(w.kit + "/.git") if "critter" in f) == [], "the update runs the new installer, with no questions")
    w.type("\n"); check(w.home() and not w.until("Later", 2), "then critter opens again and offers nothing"); w.type("q"); check(w.until(None) and w.code == 0, "and quits")


def tor_list():
    """S always opens the ordinary list: a chat from there stays in it, whatever list was open before."""
    w = Critter("tor-list"); w.home(); w.type("t"); time.sleep(.3); w.type("\n"); w.until("Go back"); w.type("\n"); w.opened(True, "chat= list=")
    w.ask("tor off ses_t1"); w.until("Keep Tor on"); w.type("y"); w.opened(False, "chat=ses_t1 list=tor"); w.leave(); w.home()
    unsandboxed(w); w.ask("tor on ses_o1")
    check(w.opened(True, "chat=ses_o1 list=open"), "after S a Tor switch opens the chat from the ordinary list")
    w.leave(); w.home(); w.type("q"); w.until(None)


def two_projects():
    """Each project has its own two switches: one in b must not leave a's private chat to open on another route than it had."""
    sys.path.insert(0, ROOT + "/scripts"); from dash import state, ui
    ui.page = lambda *a, **k: True; ui.explainer = ui.proxy_page = ui.proxy_login = lambda *a: True  # yes to every page
    def opens(st, project):
        st.selected = st.projects.index(project); env = state.start_command(st, "/k")[1]
        return env["START_TOR"], env["START_PROXY"], env["CRITTER_LIST"]
    for proxy, inside, last, in_a, in_b in ((False, [("proxy", True)], "tor", ("y", "y", "tor"), ("n", "n", "tor")), (True, [("tor", False)], "proxy", ("n", "y", "tor-proxy"), ("y", "n", "tor-proxy")),
                                            (False, [("proxy", True), ("proxy", False)], "tor", ("y", "n", "tor"), ("n", "n", "tor"))):
        st = state.State(["a", "b"]); st.nets = dict.fromkeys("ab", state.net_name(True, proxy))
        for what, on in inside: ui.apply_request(None, st, what, on)
        was = opens(st, "a"); check(was == in_a, f"{inside} in a: its chat stays in its list: {was}")
        opens(st, "b"); ui.apply_request(None, st, last, False); a, b = opens(st, "a"), opens(st, "b")
        check(a == in_a and b == in_b, f"then {last} off in b: a opens as it was {a}, and b's chat stays in its own list {b}")


def tor_switch():
    """Tor on and off from the sidebar of an open chat."""
    w = Critter("tor-switch"); w.home(); w.open()
    check(w.read("opened") == [f"chat= list= switch={w.kit}/projects/alpha/.sessions/switch"], "a project opens on its last chat, with the place for the sidebar's request")
    w.ask("tor on ses_Ab1"); check(w.until("Go back"), "the first Tor switch shows the Tor page"); w.type("q"); check(w.opened(False, "chat=ses_Ab1 list="), "going back opens the chat again without Tor")
    w.ask("tor on ses_Ab1"); w.until("Go back"); w.type("\n"); check(w.opened(True, "chat=ses_Ab1 list=open"), "Tor on opens the same chat through Tor, from the list it began in")
    w.leave(); w.home(); w.type("\n"); check(w.opened(True, "chat= list=open"), "leaving keeps Tor on and that list")
    w.wish("tor off ses_Ab1"); w.type("\nyyy"); check(w.until("Keep Tor on"), "Tor off asks first"); w.type("\n"); check(not w.until("SESSION-OPEN", 1), "neither a key from before the question nor Enter answers it")
    w.type("\x1b"); check(w.opened(True, "chat=ses_Ab1 list=open"), "Esc opens the chat again, still through Tor")
    w.ask("tor off new"); w.until("Keep Tor on"); w.type("y"); check(w.opened(False, "chat=new list=open"), "Y turns Tor off, and the start screen comes back as the start screen")
    w.ask("tor on ses_Ab1"); check(w.opened(True, "chat=ses_Ab1 list=open"), "with its page read, Tor on asks nothing")
    w.leave(); w.home(); w.type("t"); time.sleep(.3); w.type("t"); time.sleep(.3); w.type("\n"); check(w.opened(True, "chat= list="), "T goes back to the list of the mode chosen"); w.leave(); w.home(); w.type("q"); w.until(None)


def tor_down():
    """The real start.sh, with a Tor that never connects and a sleep that does not wait."""
    w = Critter("tor-down", before=lambda w: script(w.d + "/bin/sleep", "#!/bin/bash\n")); w.home(); w.open(); open(w.d + "/tor-down", "w").close()
    w.ask("tor on ses_a1"); w.until("Go back"); w.type("\n"); check(w.until("Tor did not connect", 20) and w.until("Press Enter"), "when Tor does not connect the reason stays on screen"); w.type("\n")
    check(w.home() and len(w.read("sessions")) == 1, "then the launcher comes back, and the chat did not open without Tor")
    os.unlink(w.d + "/tor-down"); w.type("\n"); check(w.opened(True, "chat= list=open"), "Tor is still on there")
    w.wish("tor off ses_a1"); w.leave("fail"); w.until("Press Enter"); w.type("\n"); check(w.home() and len(w.read("sessions")) == 2, "a session that fails switches nothing"); w.type("q"); w.until(None)


def old_tor():
    """An earlier Tor session: its agent.sh still tidies up, and stops this project's browser, when its OpenCode has gone."""
    w = Critter("old-tor"); w.home(); w.type("t"); time.sleep(.3); w.type("\n"); w.until("Go back")
    old = subprocess.Popen(["/bin/bash", "-c", f"trap \"/bin/sleep 2; touch '{w.d}/tidied'\" EXIT; /bin/sleep 60 & echo $! > '{w.d}/old-tor'; wait"])
    threading.Thread(target=old.wait).start()  # as its Terminal window would: a dead program that nobody waits for still counts as running
    while not os.path.exists(w.d + "/old-tor"): time.sleep(.1)
    check(w.open() and os.path.exists(w.d + "/tidied"), "a new Tor session waits until the earlier one has tidied up")
    w.leave(); w.home(); w.type("q"); w.until(None)


def requests():
    """The AI can write the request file too."""
    sys.path.insert(0, ROOT + "/scripts"); from dash import state
    kit = T + "/requests-kit"; folder = kit + "/projects/a/.sessions"; f = folder + "/switch"; os.makedirs(folder)
    def take(data): open(f, "wb").write(data); return state.take_request(kit, "a")
    check([take(b"tor on new"), take(b"proxy off ses_" + b"aZ09" * 20), take(b"proxy on ses_x"), take(b"tor off new")] == [("tor", True, "new"), ("proxy", False, "ses_" + "aZ09" * 20), ("proxy", True, "ses_x"), ("tor", False, "new")] and not os.path.exists(f), "a request for either switch is read once")
    bad = (b"", b"tor on", b"tor on ses_", b"tor on new\n", b" tor on new", b"tor  on new", b"TOR on new", b"tor on new ses_a", b"wifi on new", b"vpn on new", b"proxy  on new", b"proxy maybe new", b"Proxy on new", b"tor proxy on new", b"sandbox off new", b"sandbox off ses_a1", b"ngrok on new", b"ngrok off ses_a1", b"tor on ../a", b"tor on ses_a-b", b"tor on ses_\xc3\xa9", b"\xff", b"tor on ses_" + b"a" * 81, b"tor on new" + b" " * 9999)
    check([b for b in bad if take(b) or os.path.exists(f)] == [], "anything else is dropped")
    open(kit + "/real", "w").write("tor on new"); os.symlink(kit + "/real", f); check(state.take_request(kit, "a") is None and not os.path.lexists(f) and os.path.exists(kit + "/real"), "so is a link, and what it points to stays")
    os.rename(folder, kit + "/elsewhere"); os.symlink(kit + "/elsewhere", folder); check(take(b"tor on new") is None and os.path.exists(kit + "/elsewhere/switch"), "a linked folder is not looked into"); os.unlink(folder); os.rename(kit + "/elsewhere", folder)
    os.chmod(folder, 0o555); got = state.take_request(kit, "a"); os.chmod(folder, 0o755); check(got is None and os.path.exists(f), "one that cannot be deleted does not count")
    def left(w): os.makedirs(w.kit + "/projects/alpha/.sessions"); open(w.kit + "/projects/alpha/.sessions/switch", "w").write("tor off ses_old")
    w = Critter("requests", before=left); w.home(); w.open(); f = w.kit + "/projects/alpha/.sessions/switch"; gone = not os.path.exists(f); w.leave()
    check(gone and w.home() and len(w.read("sessions")) == 1, "one left from before is dropped when a project opens")
    w.open(); w.ask("tor off ses_a1\n"); check(w.home() and len(w.read("sessions")) == 2, "a malformed one leaves the project as usual")
    w.open(); os.mkfifo(f); w.leave(); check(w.home() and len(w.read("sessions")) == 3 and not os.path.lexists(f), "a named pipe does not hold critter up"); w.type("q"); w.until(None)


def changelog():
    sys.path.insert(0, ROOT + "/scripts"); from dash import state
    text = open(ROOT + "/CHANGELOG.md", encoding="utf-8").read(); found = state.versions(text)
    check(found and text.isascii() and all(notes and re.fullmatch(r"[\d.]+ - \d\d/\d\d/\d{4}", title) for _, title, notes in found), "every version in CHANGELOG.md has a number, a date and notes")
    lines = open(ROOT + "/scripts/dash/tor_explainer.txt", encoding="utf-8").read().splitlines()
    check(len(lines) == 15 and max(map(len, lines)) <= 78 and lines[0] == "Tor mode" and lines[5] == "Limits", "the Tor page fits on one screen")
    check("or the proxy's if that is on too, never yours." in " ".join(lines), "and names the address that websites see with the proxy on too")
    check(any("cannot reach" in l and "local network" in l and "already running" in l for l in lines) and "can reach services" not in " ".join(lines), "and says what is closed on this Mac")
    lines = open(ROOT + "/scripts/dash/proxy_explainer.txt", encoding="utf-8").read().splitlines()
    check(len(lines) <= 17 - 5 and max(map(len, lines)) <= 76 and all(l.isascii() for l in lines), "the proxy page fits on one screen, its first part included")
    check([v[0] for v in found] == sorted({v[0] for v in found}, reverse=True), "newest first, no number twice")


def by_hand():
    """start.sh without the launcher: agent.sh is told to put Low Power Mode back."""
    w = Critter("by-hand", lpm=(0, 1)); w.home(); w.type("q"); w.until(None)
    subprocess.run([w.kit + "/scripts/start.sh", "projects/alpha"], env={**w.env, "START_TOR": "n", "START_PERF": "y"}, input=b"\n", capture_output=True)
    check(w.read("sessions")[-1:] == ["projects/alpha perf=1 ui= restore=0 1"], "started by hand, the session puts Low Power Mode back itself")


def plist(path, services, other={}):
    """The network settings as macOS writes them: the services of the location in use, and of one that is not."""
    every = {**services, **other}
    of = lambda names: {"Network": {"Service": {n: {"__LINK__": "/NetworkServices/" + n} for n in names}}}
    with open(path, "wb") as f:
        plistlib.dump({"CurrentSet": "/Sets/here", "Sets": {"here": of(services), "away": of(other)},
                       "NetworkServices": {n: {"UserDefinedName": n, "Proxies": p} for n, p in every.items()}}, f)


def proxy():
    """A proxy on this Mac that was left on, in made-up network settings with a stand-in for networksetup."""
    on = lambda host, port=9050: {"SOCKSEnable": 1, "SOCKSProxy": host, "SOCKSPort": port}
    web = lambda host: {"HTTPEnable": 1, "HTTPProxy": host, "HTTPPort": 8080}
    pac = lambda url: {"ProxyAutoConfigEnable": 1, "ProxyAutoConfigURLString": url}
    left = lambda w: plist(w.d + "/proxy.plist", {"Wi-Fi": on("127.0.0.1")})
    named = lambda w: w.until("A proxy on this Mac is on") and w.until("Wi-Fi: 127.0.0.1:9050")
    w = Critter("proxy", before=left)
    check(named(w), "a leftover proxy is named when critter opens")
    w.type("\n"); check(not w.until("PROJECTS", 1) and w.read("proxy-set") == [], "Enter does nothing")
    w.type("\x1b"); check(w.home() and w.read("proxy-set") == [], "Esc leaves it on")
    w.open(); w.leave(); check(w.home() and not w.until("A proxy on this Mac", 1), "the one that was kept is not asked about again in this run")
    w.type("q"); check(w.until(None) and w.code == 0, "nor when critter quits")
    w = Critter("proxy-off", before=left); named(w); w.type("y")
    check(w.home() and w.read("proxy-set") == ["-setsocksfirewallproxystate Wi-Fi off"], "Y turns off that one and nothing else"); w.type("q"); w.until(None)
    w = Critter("proxy-later"); w.home(); w.open(); left(w); w.leave()
    check(named(w), "one that appears during a session is named when the project closes"); w.type("\x1b"); w.home()
    plist(w.d + "/proxy.plist", {"Wi-Fi": on("127.0.0.1", 9999)}); w.type("q")
    check(w.until("127.0.0.1:9999"), "and a new one before critter quits"); w.type("\x1b"); check(w.until(None) and w.code == 0, "which it then does")

    def no_admin(w):
        open(w.d + "/no-admin", "w").close()
        plist(w.d + "/proxy.plist", {"Dock\nLAN": {**web("localhost"), "HTTPSEnable": 1, "HTTPSProxy": "::1", "HTTPSPort": 8443, **on("127.0.0.2"), **pac("http://127.0.0.1:8000/p.pac")}})
    w = Critter("proxy-no-admin", before=no_admin)
    check(w.until("Dock?LAN: localhost:8080"), "a control character in a service's name is not passed to the Terminal"); w.type("y")
    check(w.until("The proxy is still on") and w.until("System Settings") and w.until("Dock?LAN"), "when it cannot be turned off, critter says where to do it")
    check(w.read("proxy-set") == [x for k in ("web", "secureweb", "socksfirewall", "auto") for x in (f"-set{k}proxystate Dock", "LAN off")], "each kind has its own networksetup option")
    w.type("\n"); check(w.home(), "and critter goes on"); w.type("q")
    check(w.until("A proxy on this Mac"), "one that could not be turned off is asked about again"); w.type("\x1b"); w.until(None)

    sys.path.insert(0, ROOT + "/scripts"); from dash import status
    status.PROXY_SETTINGS = f = T + "/direct.plist"
    for what, p, want in (("localhost", web("localhost"), [("web", "localhost:8080")]), ("::1", on("::1"), [("socksfirewall", "::1:9050")]),
                          ("127.0.0.2", on("127.0.0.2"), [("socksfirewall", "127.0.0.2:9050")]), ("a script on this Mac", pac("http://127.0.0.1:8000/p.pac"), [("auto", "http://127.0.0.1:8000/p.pac")]),
                          ("another computer", {**web("10.0.0.5"), **on("proxy.example.com")}, []), ("a script elsewhere", pac("http://proxy.example.com/p.pac"), []),
                          ("a script in a file", pac("file://localhost/etc/p.pac"), []),
                          ("switched off", {**on("127.0.0.1"), "SOCKSEnable": 0}, [])):
        plist(f, {"Wi-Fi": p}); got = status.local_proxies()
        check(got == [("Wi-Fi", *x) for x in want], f"local_proxies, {what}: {got}")
    plist(f, {"Bad": pac("http://[oops/p.pac"), "Off": {"ProxyAutoConfigURLString": "http://[oops/p.pac"}, "Wi-Fi": on("127.0.0.1")})
    check(status.local_proxies() == [("Wi-Fi", "socksfirewall", "127.0.0.1:9050")], "a malformed script address does not hide the proxy of another service")
    plist(f, {}, other={"Wi-Fi": on("127.0.0.1")}); check(status.local_proxies() == [], "a service of another location is left out")
    open(f, "w").write("not a plist"); broken = status.local_proxies(); os.unlink(f)
    check(broken == [] and status.local_proxies() == [], "a broken or missing file gives nothing")


HOST, USER, PASSWORD = "8.8.8.8", "u-Secret1", " p:w@d%\\x "
LOGIN, SECRETS = f"{HOST}:1080:{USER}:{PASSWORD}", ("Secret1", "p:w@d")
SAID = ("Websites see your own IP address.", "Websites see a Tor address. Slower.", "Sites see the proxy, it sees your IP.", "Sites see the proxy. UDP skips Tor.")


def login_file(w): return w.d + "/home/Library/Application Support/critter/proxy-login"


def with_login(w):
    os.makedirs(os.path.dirname(login_file(w)))
    open(login_file(w), "w").write(f"{HOST}\n1080\n{USER}\n{PASSWORD}\n")


def switches(w, tor, proxy):
    """The last session was started with these two."""
    env = w.read("env")
    return f"START_TOR={tor}" in env and f"START_PROXY={proxy}" in env


def proxy_login():
    sys.path.insert(0, ROOT + "/scripts"); from dash import state
    assert state.PROXY_LOGIN.startswith(T), "never the real login"
    def parsed(t):
        try: return state.parse_proxy_login(t)
        except ValueError as e: return str(e)
    want = ("proxy.example.com", 12321, "ab_c-1", "p:w@d%\\x")
    for t in ("proxy.example.com:12321:ab_c-1:p:w@d%\\x", "ab_c-1:p:w@d%\\x@proxy.example.com:12321", "socks5://ab_c-1:p:w@d%\\x@proxy.example.com:12321",
              "socks5h://ab_c-1:p:w@d%\\x@proxy.example.com:12321", "socks5://proxy.example.com:12321:ab_c-1:p:w@d%\\x", "proxy.example.com:12321:ab_c-1:p:w@d%\\x\r\n",
              " \tproxy.example.com:12321:ab_c-1:p:w@d%\\x", " ab_c-1:p:w@d%\\x@proxy.example.com:12321", " socks5://ab_c-1:p:w@d%\\x@proxy.example.com:12321"):
        check(parsed(t) == want, f"accepted: {t!r}")
    check(parsed("8.8.8.8:1:u: p ") == ("8.8.8.8", 1, "u", " p ") and parsed("u: p @8.8.8.8:65535") == ("8.8.8.8", 65535, "u", " p "), "a password keeps a space at either end")
    for t in ("socks5://john.doe:123:x@8.8.4.4:80", "socks5h://john.doe:123:x@8.8.4.4:80", "john.doe:123:x@8.8.4.4:80"):
        check(parsed(t) == ("8.8.4.4", 80, "john.doe", "123:x"), f"the address is the one behind the @: {t}")
    check(parsed("8.8.8.8:1080:u:p@8.8.4.4:80") == ("8.8.8.8", 1080, "u", "p@8.8.4.4:80") and parsed("a.example.com:1:u:p@b.example.com:2") == ("a.example.com", 1, "u", "p@b.example.com:2")
          and parsed("socks5://a.example.com:1:u:p@b.example.com:2") == ("b.example.com", 2, "a.example.com", "1:u:p"), "without socks5:// the first form keeps its place, with it the @ form does")
    bad = [f"{h}:1080:Zuser:Zpass" for h in ("127.0.0.1", "10.0.0.1", "192.168.1.5", "169.254.1.1", "localhost", "LocalHost.", "a.localhost", "mymac.local", "router", "127.1", "2130706433",
                                                   "0x7f000001", "0.0.0.0", "100.64.0.1", "224.0.0.1", "999.1.1.1", "[::1]", "a b.com", "8.8.8.8 ", "a..com", "x" * 64 + ".com")]
    bad += ["", "Zjunk", "Zhost.com:Zport:Zuser:Zpass", "Zhost.com:0:Zuser:Zpass", "Zhost.com:65536:Zuser:Zpass", "Zhost.com:\u00b2:Zuser:Zpass", "Zuser:Zpass@Zhost.com", "Zuser@Zhost.com:80",
            "Zhost.com:80:Zuser:", "Zhost.com:80::Zpass", "Zhost.com:80:Zuser:Zp\u00e9ss", "Zhost.com:80:Zuser:Zpass\t", "Zhost.com:80:Z" + "u" * 255 + ":Zpass", "Zhost.com:80:Zuser:Z" + "p" * 255, ":80:Zuser:Zpass"]
    got = [(t, parsed(t)) for t in bad]
    check([t for t, e in got if not isinstance(e, str)] == [], f"refused: {[t[:40] for t, e in got if not isinstance(e, str)]}")
    typed = lambda t: [x for x in re.split(r"[:@]", t) if len(x) > 3 and x not in ("localhost",)]
    check([e for t, e in got if isinstance(e, str) and (len(e) > 76 or any(x in e for x in typed(t)))] == [], "an error fits its line and holds no part of what was typed")

    f = state.PROXY_LOGIN; state.save_proxy_login(LOGIN + "\n")
    check(open(f, "rb").read() == f"{HOST}\n1080\n{USER}\n{PASSWORD}\n".encode() and os.stat(f).st_mode & 0o7777 == 0o600 and state.has_proxy_login(), "four lines, mode 600")
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("browser_filter", ROOT + "/scripts/browser-filter.py"); filt = importlib.util.module_from_spec(spec); spec.loader.exec_module(filt)
    with open(f, "rb") as r: check(filt.read_login(r) == (HOST, 1080, USER.encode(), PASSWORD.encode()), "the filter reads it byte for byte")
    held = open(f); theirs = T + "/theirs"; open(theirs, "w").write("mine"); os.chmod(theirs, 0o644)
    state.save_proxy_login("u2:p2@8.8.8.8:2")
    check(held.read().startswith(f"{HOST}\n1080\n") and open(f).read() == "8.8.8.8\n2\nu2\np2\n", "a new login is a new file: what holds the old one keeps it"); held.close()
    os.unlink(f); os.symlink(theirs, f); open(f + ".new", "w").write("left by a crash"); os.chmod(f + ".new", 0o644); state.save_proxy_login(LOGIN)
    check(not os.path.islink(f) and open(theirs).read() == "mine" and os.stat(f).st_mode & 0o7777 == 0o600 and sorted(os.listdir(os.path.dirname(f))) == ["proxy-login"], "a link is replaced and not followed, and nothing else is left")
    try: state.save_proxy_login("8.8.8.8:0:u:p")
    except ValueError: pass
    check(USER in open(f).read(), "a refused one leaves the saved one")
    state.save_proxy_login("remove"); state.save_proxy_login("remove")
    check(not os.path.lexists(f) and not state.has_proxy_login(), "remove deletes it")
    st = state.State(["a"]); argv, env = state.start_command(st, "/k")
    check((st.tor, st.proxy, st.net, env["START_PROXY"], env["START_TOR"]) == (False, False, "open", "n", "n"), "both switches are off in a new project")
    check([st.handle_key(k) for k in "xXkK"] == ["proxy", "proxy", "login", "login"] and not st.proxy, "X and K are for the launcher to do")
    nets = []
    for st.tor, st.proxy in ((True, False), (False, True), (True, True)): nets.append((st.net, state.start_command(st, "/k")[1]["START_PROXY"]))
    check(nets == [("tor", "n"), ("proxy", "y"), ("tor-proxy", "y")], "each combination has its name")


def proxy_screen():
    w = Critter("proxy-screen", before=with_login, size=LARGE); w.home()
    def drawn(want):
        ok = w.shows(want, "[K] Login"); lines = w.screen().split("\n")
        return ok and lines[34][98:].strip("║ ") == want and all(l.endswith("║") and len(l) == 140 for l in lines[1:39]) and "[X] Proxy" in lines[31] and "[P] Performance" in lines[32]
    check(drawn(SAID[0]), "neither: websites see your own address"); w.type("t"); check(drawn(SAID[1]), "Tor")
    w.type("x"); check(drawn(SAID[3]), "both"); w.type("t"); check(drawn(SAID[2]), "proxy"); w.type("p"); check(w.shows("quits apps"), "performance beside its switch")
    w.type("ps"); check(drawn("Next opening: AI can reach your files.") and re.search(r"Proxy .*OFF", w.screen()), "S turns the proxy off")
    w.type("q"); w.until(None); w.all = b""; w.start(); check(w.home() and drawn(SAID[2]), "the proxy is still on when critter opens again, and S is on"); w.type("q"); w.until(None)
    check(not any(x.encode() in w.all for x in SECRETS), "the saved login is never drawn")


def kept_switches():
    """Tor and the proxy stay as they were, project by project, also after critter is closed: a Tor chat must not go on from this Mac's own address."""
    w = Critter("kept-switches", before=with_login, size=LARGE); saved = os.path.dirname(login_file(w)) + "/switches"
    def row(name): w.until("\0", .4); return re.search(name + r" .*?(ON|OFF)", w.screen())[1]
    def again(): w.until(None); w.all = b""; w.start(); w.home()
    w.home(); w.open(); w.ask("tor on ses_o1"); w.until("Go back"); w.type("\n"); w.opened(True, "chat=ses_o1 list=open"); w.leave(); w.home(); w.type("q"); again()
    check((row("Tor"), row("Proxy")) == ("ON", "OFF"), "critter opens again: the project still has Tor on"); w.type("\n"); w.until("Go back"); w.type("\n")
    check(w.opened(True, "chat= list=open"), "and resumes through Tor, in the list its last chat is in"); w.leave(); w.home()
    w.type("\x1bOC"); check((row("Tor"), row("Proxy")) == ("OFF", "OFF"), "the next project has switches of its own"); w.type("x"); check((row("Tor"), row("Proxy")) == ("OFF", "ON"), "X there")
    w.type("\x1bOD"); check((row("Tor"), row("Proxy")) == ("ON", "OFF"), "changes nothing in the first"); w.type("q"); again()
    w.type("\x1bOC"); check(row("Proxy") == "ON", "a switch pressed on the front page is kept too, without opening the project"); w.type("\x1bOD"); row("Tor")
    w.open(); w.until("Go back"); w.type("\n"); w.opened(True, "chat= list=open"); w.ask("tor off ses_o1"); w.until("Keep Tor on"); w.type("y"); w.opened(False, "chat=ses_o1 list=open")
    os.close(w.fd); os.waitpid(w.pid, 0); w.all = b""; w.start(); w.home(); check(row("Tor") == "OFF", "a switch in a chat is kept when the window is closed on it")
    check(sorted(os.listdir(saved)) == ["alpha", "beta"], "one small file for each project"); w.type("q"); w.until(None)
    for bad in ("tor nonsense", "TOR", "", "\xff" * 9):
        with open(saved + "/alpha", "w", encoding="latin-1") as f: f.write(bad)
    w.all = b""; w.start(); w.home(); check((row("Tor"), row("Proxy")) == ("OFF", "OFF"), "a damaged one counts as off, and the screen says so"); w.type("t"); row("Tor")
    w.type("n"); w.until("New project name"); w.type("gamma\n"); w.until("Folder with"); w.type("\n"); w.home(); check(row("Tor") == "ON", "a new project begins with the switches as they were on the screen"); w.type("q"); w.until(None)


def two_windows():
    """What another window saved shows here within a moment, but a project opens as the screen said when Enter was pressed."""
    w = Critter("two-windows", size=LARGE); saved = os.path.dirname(login_file(w)) + "/switches"
    def other(text): os.makedirs(saved, exist_ok=True); open(saved + "/.new", "w").write(text); os.replace(saved + "/.new", saved + "/alpha")   # as the other window does it
    def row(name): w.until("\0", .8); return re.search(name + r" .*?(ON|OFF)", w.screen())[1]
    w.home(); check(row("Tor") == "OFF", "two windows: off in both"); other("tor "); check(row("Tor") == "ON", "Tor turned on in the other window shows here")
    w.type("t"); check(row("Tor") == "OFF" and open(saved + "/alpha").read() == "open ", "T here goes on from there, and is saved"); other("tor "); row("Tor")
    w.open(); w.until("Go back"); other("open "); time.sleep(.4); w.type("\n"); check(w.opened(True, "chat= list="), "it opens through Tor, as the screen said, though the other window turned it off meanwhile")
    w.leave(); w.home(); check(row("Tor") == "OFF", "and then shows what the other one saved"); w.type("q"); w.until(None)
    sys.path.insert(0, ROOT + "/scripts"); from dash import state
    st, kept = state.State(["two-windows-a"]), state.save_switches; st.recall(st.projects)
    def full(*a): raise OSError(28, "No space left on device")
    state.save_switches = full; st.handle_key("t")
    try: st.save(); told = False
    except OSError: told = True
    finally: state.save_switches = kept
    st.recall(st.projects); st.save(); check(told and st.tor, "a switch that could not be saved stays as it is on the screen, and is said once")


def proxy_box():
    w = Critter("proxy-box", size=LARGE); w.home(); check(w.shows("no login yet"), "without a login the Proxy row says so")
    box = ("Proxy login", "Paste it as address:port:username:password (choose SOCKS5 on their page).", "It is saved on this Mac, for every project. The AI cannot read it.", "[ENTER] Save", "[ESC] Cancel")
    saved = "A login is saved. Type remove to delete it."
    w.type("x"); check(w.shows(*box) and saved not in w.screen(), "X without a login opens the box"); w.type("\x1b"); check(w.shows(SAID[0], "PRE-FLIGHT") and not os.path.exists(login_file(w)), "Esc leaves the proxy off")
    w.type("x"); w.shows(*box); w.type(f"127.0.0.1:1080:{USER}:{PASSWORD}"); check(w.shows("> ****"), "what is typed shows as stars"); w.type("\n")
    check(w.shows("home network", *box) and not os.path.exists(login_file(w)), "a refused one is said, and the box stays")
    w.type(LOGIN + "\n"); check(w.shows(SAID[2], "PRE-FLIGHT") and "no login yet" not in w.screen() and open(login_file(w)).read() == f"{HOST}\n1080\n{USER}\n{PASSWORD}\n", "a good one turns the proxy on")
    w.type("\n"); w.shows("Go back"); w.type("\n"); check(w.until("SESSION-OPEN") and switches(w, "n", "y"), "the session is told")
    check(not any(x in "\n".join(w.read("env") + w.read("sessions") + w.read("opened")) for x in SECRETS), "and gets the login in no argument and no variable"); w.leave(); w.home()
    w.type("k"); check(w.shows(*box, saved), "with a login saved the box says how to delete it"); w.type("u2:p2@8.8.8.8:2\n"); check(w.shows(SAID[2], "PRE-FLIGHT") and "u2" in open(login_file(w)).read(), "K replaces it, and the proxy stays on")
    w.type("k"); w.shows(*box); w.type("\x1b"); w.shows(SAID[2], "PRE-FLIGHT"); w.type("k"); w.shows(*box); w.type("remove\n")
    check(w.shows(SAID[0], "no login yet") and not os.path.exists(login_file(w)), "remove deletes it and turns the proxy off")
    w.type("k"); w.shows(*box); w.type(LOGIN + "\n"); check(w.shows(SAID[0], "PRE-FLIGHT") and "no login yet" not in w.screen(), "K saves without turning the proxy on"); w.type("q"); w.until(None)
    check(not any(x.encode() in w.all for x in SECRETS), "the login never reaches the screen")


def pasting():
    """A paste of more than one line: the first is the answer, and the rest is dropped."""
    w = Critter("pasting", size=LARGE); w.home(); second = "8.8.4.4:2:u-Secret1:nxq-second-Secret1"
    def paste(*pieces):
        for piece in pieces: w.type(piece); time.sleep(.03)
        time.sleep(1.5); w.until("\0", .3)
    def box(key): w.all = b""; w.type(key); return w.shows("Proxy login", "[ENTER] Save")
    def quiet(): return not w.read("sessions") and "New project name" not in w.screen() and "second" not in w.all.decode("utf-8", "replace")
    def saved(): return open(login_file(w)).read() if os.path.exists(login_file(w)) else ""
    first = f"{HOST}\n1080\n{USER}\n{PASSWORD}\n"
    box("x"); paste(LOGIN + "\nx\n"); check(saved() == first and w.shows(SAID[2], "PRE-FLIGHT") and quiet(), "X: a second line with x and a line break turns nothing off and starts nothing")
    box("k"); paste(LOGIN + "\nn" + second + "\n"); check(saved() == first and w.shows(SAID[2], "PRE-FLIGHT") and quiet(), "K: an n in the second line opens no box")
    box("k"); paste(LOGIN + "\n", second + "\n", "xn" + second + "\n"); check(saved() == first and w.shows(SAID[2], "PRE-FLIGHT") and quiet(), "three lines, in pieces: the first is saved and nothing starts")
    box("k"); paste("127.0.0.1:1:u:p\n" + second + "\n"); check(saved() == first and w.shows("home network") and quiet(), "after a refused line the next is not taken as a new answer")
    w.type("\x1b"); w.shows(SAID[2], "PRE-FLIGHT")
    box("k"); paste("\x1b\nxn\n" + second + "\n"); check(saved() == first and w.shows(SAID[2], "PRE-FLIGHT") and quiet(), "nor does what follows Esc do anything")
    box("k"); w.type("\x1b")
    for _ in range(80): w.type("z"); time.sleep(.05)
    check(w.shows(SAID[2], "PRE-FLIGHT", secs=2), "a held key does not hang the box"); time.sleep(.5); w.type("q"); w.until(None)


STRAIGHT = ("Websites see the proxy's address. The proxy company sees yours.",)
TOR_FIRST = ("Websites see the proxy's address. The proxy company sees a Tor address.", "UDP skips Tor: once the AI uses it, the company sees your home address too.")


def proxy_pages():
    w = Critter("proxy-pages", before=with_login, size=LARGE); w.home(); w.type("x"); w.shows(SAID[2]); w.type("\n")
    check(w.shows(*STRAIGHT, "Many proxy companies", "[ENTER] Continue", "[Q] Go back") and "read more" not in w.screen(), "the first start on the straight route says who sees what, on one screen")
    w.type("q"); check(w.home() and not w.read("sessions"), "Q goes back"); w.type("\n"); w.shows(*STRAIGHT); w.type("\n"); check(w.until("SESSION-OPEN"), "Enter goes on"); w.leave(); w.home()
    check(w.open() and switches(w, "n", "y"), "not shown again on that route"); w.leave(); w.home()
    w.type("t"); w.shows(SAID[3]); w.type("\n"); w.shows("Go back"); w.type("\n"); check(w.shows(*TOR_FIRST, "[Q] Go back") and "read more" not in w.screen(), "Tor first has its own page, after the Tor one")
    w.type("\n"); check(w.until("SESSION-OPEN") and switches(w, "y", "y"), "then it opens"); w.leave(); w.home()
    check(w.open() and switches(w, "y", "y"), "once"); w.leave(); w.home(); w.type("t"); w.shows(SAID[2]); check(w.open() and switches(w, "n", "y"), "nor again on the straight one"); w.leave(); w.home(); w.type("q"); w.until(None)


def proxy_switch():
    """The proxy on and off from the sidebar of an open chat."""
    w = Critter("proxy-switch", size=LARGE); w.home(); w.open()
    def wish(text): w.all = b""; w.wish(text)  # so that screen() shows only what is drawn from here on
    def ask(text): wish(text); w.leave()
    ask("proxy on ses_x"); check(w.shows("Proxy login"), "without a login the box opens first"); w.type("\x1b"); check(w.opened(False, "chat=ses_x list=") and switches(w, "n", "n"), "Esc brings the chat back as it was")
    wish("proxy on ses_x"); w.leave(); w.shows("Proxy login"); w.type(LOGIN + "\n")
    check(w.shows("Turn the proxy on?", "The proxy company will see the sites, and this Mac's own IP address.", "[ESC] Keep the proxy off"), "then it asks")
    w.type("\n"); check(not w.until("SESSION-OPEN", 1), "Enter does not answer"); w.type("\x1b"); check(w.opened(False, "chat=ses_x list=") and switches(w, "n", "n"), "Esc keeps it off")
    wish("proxy on ses_x"); w.type("\nyyy"); check(w.shows("Turn the proxy on?") and not w.until("SESSION-OPEN", 1), "keys typed ahead do not answer")
    w.type("y"); check(w.shows(*STRAIGHT), "Y, then the page of the route"); w.type("q"); check(w.opened(False, "chat=ses_x list=") and switches(w, "n", "n"), "Q there keeps it off")
    ask("proxy on ses_x"); w.shows("Turn the proxy on?"); w.type("y"); w.shows(*STRAIGHT); w.type("\n"); check(w.opened(False, "chat=ses_x list=open") and switches(w, "n", "y"), "the same chat opens with the proxy, from its list")
    ask("tor on ses_x"); check(w.shows("Tor mode", "Go back"), "Tor on does not ask"); w.type("\n"); check(w.shows(*TOR_FIRST), "but the new route has its page"); w.type("\n"); check(w.opened(True, "chat=ses_x list=open") and switches(w, "y", "y"), "both")
    wish("proxy off new"); w.type("\nyyy"); check(w.shows("Turn the proxy off?", "Websites will see a Tor address in place of the proxy's.", "[ESC] Keep the proxy on") and not w.until("SESSION-OPEN", 1), "proxy off asks")
    w.type("\n"); check(not w.until("SESSION-OPEN", 1), "not Enter"); w.type("y"); check(w.opened(True, "chat=new list=open") and switches(w, "y", "n"), "Y turns it off")
    ask("proxy on ses_x"); check(w.shows("Turn the proxy on?", "The proxy company will see the sites, and this Mac's own IP address once UDP", "is used."), "with Tor on it says what UDP gives away"); w.type("y")
    check(w.opened(True, "chat=ses_x list=open") and switches(w, "y", "y"), "a page already read in this run is not shown again")
    wish("tor off ses_x"); w.type("\nyyy"); check(w.shows("Turn Tor off?", "The proxy company will see this Mac's own IP address.", "[ESC] Keep Tor on") and not w.until("SESSION-OPEN", 1), "Tor off with the proxy on names the company")
    w.type("y"); check(w.opened(False, "chat=ses_x list=open") and switches(w, "n", "y"), "the proxy stays")
    ask("proxy off ses_x"); check(w.shows("Turn the proxy off?", "Websites will see this Mac's own IP address."), "proxy off alone shows your own address"); w.type("y"); check(w.opened(False, "chat=ses_x list=open") and switches(w, "n", "n"), "off")
    ask("proxy on ses_x"); w.shows("Turn the proxy on?"); w.type("y")
    check(w.opened(False, "chat=ses_x list=open") and switches(w, "n", "y"), "and Y alone turns it on again")
    w.leave(); w.home(); w.type("x"); w.shows(SAID[0]); w.type("x"); w.shows(SAID[2]); check(w.open() and w.read("opened")[-1].startswith("chat= list= "), "X goes back to the list of the mode chosen"); w.leave(); w.home(); w.type("q"); w.until(None)


ASKS, CHANGED = "Open alpha without the sandbox?", "Files of critter changed while the sandbox was off"
NAMES = (".git/hooks/x (new)", "scripts/agent.sb", "scripts/new.sh (new)")


def tamper(w):
    """What an AI without the sandbox could leave behind."""
    os.makedirs(w.kit + "/.git/hooks", exist_ok=True)
    for f in (".git/hooks/x", "scripts/new.sh"): open(f"{w.kit}/{f}", "w").write("#!/bin/sh\n")
    open(w.kit + "/scripts/agent.sb", "a").write("(allow default)\n")


def untamper_new(w):
    for f in (".git/hooks/x", "scripts/new.sh"): os.unlink(f"{w.kit}/{f}")


def untamper(w):
    untamper_new(w)
    shutil.copy(ROOT + "/scripts/agent.sb", w.kit + "/scripts/agent.sb")


def note(w): return w.d + "/home/Library/Application Support/critter/before-no-sandbox.json"


def no_box(w):
    """Enter with the sandbox off: S turns it off, unless it still is."""
    w.until("\0", .3); w.type("\n" if re.search(r"Sandbox .*OFF", w.screen()) else "s\n")


def unsandboxed(w):
    no_box(w)
    if not w.shows(ASKS): return False
    w.type("y")
    return w.until("SESSION-OPEN") and w.read("sandbox")[-1] == "off"


def no_sandbox():
    w = Critter("no-sandbox", before=lambda w: w.env.update(CRITTER_SANDBOX="off")); w.home()
    check(re.search(r"\[S\] Sandbox +ON", w.screen()), "the sandbox is on when critter opens")
    w.open(); w.leave(); w.home(); check(w.read("sandbox") == ["on"], "Enter opens in the sandbox, whatever the shell says")
    w.type("s\nyyy"); check(w.shows(ASKS) and not w.until("SESSION-OPEN", 1), "with S off Enter asks, and keys typed ahead do not answer")
    check("\n  [Y] Open without the sandbox     [ESC] Go back\n" in w.screen(), "both buttons stand there whole")
    check(w.shows("saved proxy login", "Tor and proxy chats", "ordinary read"), "it says what stays closed, and how far that goes")
    w.type("\n"); check(not w.until("SESSION-OPEN", 1), "nor does Enter")
    w.size(20); w.type("y"); check(not w.until("SESSION-OPEN", 1), "nor Y in a window too small for the warning"); w.size(24)
    w.type("\x1b"); check(w.home(), "Esc goes back")
    check(unsandboxed(w), "Y opens without it")
    w.ask("tor on ses_a1"); check(w.shows("Go back") and CHANGED not in w.screen(), "with nothing changed, no page about files"); w.type("q")
    check(w.until("SESSION-OPEN") and w.read("sandbox")[-1] == "on" and not os.path.exists(note(w)), "after a switch the chat is back in the sandbox")
    w.leave(); w.home(); w.open(); check(w.read("sandbox")[-1] == "on", "and so is the next opening"); w.leave(); w.home()
    w.type("ts\n"); check(w.shows(ASKS, "Tor and the proxy are off"), "with Tor on, S turns it off, and the page says so"); w.type("\x1b"); w.home(); w.type("tt"); w.until("\0", .4)
    check(unsandboxed(w) and os.path.exists(note(w)), "the files are noted outside the kit before the session")
    tamper(w); w.leave("fail"); w.until("Press Enter"); w.type("\n")
    check(w.shows(CHANGED, *NAMES, "as git itself runs it", "Delete those marked (new)", "git does not track", "[Y] These changes are mine     [ESC] Go on"), "changed files are named after a failed session, with what puts them right")
    w.type("x"); check(w.home() and os.path.exists(note(w)), "any other key goes on, and the note stays")
    no_box(w); check(w.shows(CHANGED, *NAMES), "the next such opening names them again"); w.type("x"); w.shows(ASKS); w.type("y"); w.until("SESSION-OPEN"); w.leave()
    check(w.shows(CHANGED, *NAMES), "another such session does not forget them"); w.type("x"); w.home(); untamper(w)
    check(unsandboxed(w) and CHANGED not in w.screen(), "with the files put back the note goes silently"); tamper(w); w.leave("kill"); w.until("Press Enter"); w.type("\n")
    check(w.shows(CHANGED, *NAMES), "changes are named after a crash"); w.size(20); w.type("y")
    check(w.shows("Make the window bigger") and os.path.exists(note(w)), "a window too small for the page says so, and Y does nothing"); w.size(24); w.shows(CHANGED); w.type("y")
    check(w.home() and not os.path.exists(note(w)), "Y says they are yours, and the note goes"); untamper(w)
    check(unsandboxed(w), "again"); tamper(w); w.ask("tor off ses_a1"); n = len(w.read("sandbox"))
    check(w.shows(CHANGED, "[Y] These changes are mine     [ESC] Back to critter", "Any other key goes back to critter") and len(w.read("sandbox")) == n, "a switched chat waits for the page"); w.type("y")
    check(w.until("SESSION-OPEN") and w.read("sandbox")[-1] == "on", "Y there opens the chat, in the sandbox"); w.leave(); w.home(); untamper(w)
    check(unsandboxed(w), "again"); tamper(w); w.ask("tor off ses_a1"); n = len(w.read("sandbox")); w.shows(CHANGED); w.type("\x1b")
    check(w.home() and len(w.read("sandbox")) == n and os.path.exists(note(w)), "Esc there goes back to critter, without the chat"); untamper(w)
    check(unsandboxed(w), "again")
    for i in range(30): open(f"{w.kit}/CHANGE{i:02}\x1b[2J", "w").close()
    open(w.kit + "/scripts/zzz", "w").close()
    w.leave(); check(w.shows(CHANGED, "scripts/zzz (new)", "CHANGE00?[2J (new)", "and 20 more.", "(new)", "[ESC] Go on"), "a long list fits the page, names made safe, those in scripts first"); w.type("y"); w.home(); w.type("q"); w.until(None)


def no_sandbox_left():
    """The window closes during a session without the sandbox: the next launch compares."""
    w = Critter("no-sandbox-left"); w.home(); unsandboxed(w); first = w.pid, w.fd; tamper(w)
    w.start(); check(w.home() and CHANGED not in w.screen() and os.path.exists(note(w)), "a second window leaves the note of the first alone")
    no_box(w); check(w.shows("Another window") and not w.until("SESSION-OPEN", 1), "and opens nothing without the sandbox meanwhile"); w.type("\n"); w.home(); w.type("q"); w.until(None)
    os.kill(first[0], 9); os.close(first[1]); os.waitpid(first[0], 0); w.all = b""; w.start()
    check(w.shows(CHANGED, *NAMES), "after a closed window the next launch names the files"); w.type("\n"); check(w.home() and os.path.exists(note(w)), "Enter goes on, and the note stays")
    left = w.pid, w.fd; w.all = b""; w.start(); check(w.shows(CHANGED, *NAMES), "a window that went on does not hold the note: the next one names them too"); w.type("x"); w.home(); w.type("q"); w.until(None)
    os.kill(left[0], 9); os.close(left[1]); os.waitpid(left[0], 0); untamper(w)
    w.all = b""; w.start(); check(w.home() and CHANGED not in w.screen() and not os.path.exists(note(w)), "with the files put back the note goes silently")
    no_box(w); w.shows(ASKS); first = w.pid, w.fd, w.all
    w.all = b""; w.start(); w.home(); check(unsandboxed(w), "a second window opens one while the first still shows the warning"); second = w.pid, w.fd, w.all
    (w.pid, w.fd, w.all), n = first, len(w.read("sandbox")); w.type("y")
    check(w.shows("Another window") and len(w.read("sandbox")) == n, "Y on that old warning opens nothing"); w.type("\n"); w.home(); w.type("q"); w.until(None)
    (w.pid, w.fd, w.all), w.code = second, None; w.leave(); w.home(); w.type("q"); w.until(None)
    for what, text in (("damaged", "{\"kit\": "), ("foreign", "[1, 2]"), ("other kit's", f'{{"kit": "{w.d}/bin", "pid": 0, "files": {{"gone": "1"}}}}')):
        open(note(w), "w").write(text); w.all = b""; w.start(); title = CHANGED if what == "other kit's" else "critter cannot check its files"
        check(w.shows(title, "[Y]"), f"a {what} note is not taken for no change"); w.type("x"); w.home(); n = len(w.read("sandbox"))
        no_box(w); w.shows(title); w.type("x"); w.shows(ASKS); w.type("y")
        check(w.shows("Not opened") and len(w.read("sandbox")) == n and open(note(w)).read().startswith(text[:5]), "and is not written over"); w.type("\n"); w.home(); w.type("q"); w.until(None)
        w.all = b""; w.start(); w.shows(title); w.type("y"); check(w.home() and not os.path.exists(note(w)), "until Y"); w.type("q"); w.until(None)
    w.all = b""; w.start(); w.home(); unsandboxed(w); tamper(w); w.leave(); w.shows(CHANGED); w.type("x"); w.home(); w.type("q"); w.until(None)
    w.all = b""; w.start(); w.shows(CHANGED); first = w.pid, w.fd, w.all
    w.all = b""; w.start(); w.shows(CHANGED); w.type("x"); w.home(); no_box(w); w.shows(CHANGED); w.type("x"); w.shows(ASKS); w.type("y")
    check(w.until("SESSION-OPEN") and w.read("sandbox")[-1] == "off", "a second window opens one while the first still shows the page"); second = w.pid, w.fd, w.all; theirs = open(note(w)).read()
    (w.pid, w.fd, w.all) = first; w.type("y"); check(w.home() and os.path.exists(note(w)) and open(note(w)).read() == theirs, "Y on that old page leaves the other window's note alone"); w.type("q"); w.until(None)
    (w.pid, w.fd, w.all), w.code = second, None; w.leave(); w.shows(CHANGED); w.type("y"); w.home(); w.type("q"); w.until(None)


def by_launch():
    """scripts/launch with a project: a value in the shell never turns the sandbox off, and a waiting note is said."""
    w = Critter("by-launch", before=lambda w: w.env.update(CRITTER_SANDBOX="off", START_TOR="n", START_PERF="n")); w.home(); w.type("q"); w.until(None)
    def launch(): w.start(w.kit + "/scripts/launch", "projects/alpha"); ok = w.until("SESSION-OPEN"); said = "Open critter in a window of at least 80×24, without a project name.".encode() in w.all; w.leave(); w.until(None); w.all = b""; return ok, said
    w.all = b""; check(launch() == (True, False) and w.read("sandbox")[-1] != "off", "launch projects/x keeps the sandbox on")
    os.makedirs(os.path.dirname(note(w)), exist_ok=True); open(note(w), "w").write("{}")
    check(launch() == (True, True) and os.path.exists(note(w)), "and says that a check waits, then goes on")


def advice():
    sys.path.insert(0, ROOT + "/scripts"); from dash import ui
    kit, tracked = "/Users/me/my kit", ["scripts/a", "scripts/b", "README.md"] + [f"scripts/long-name-{i:02}" for i in range(40)]
    some = ui.change_lines(["scripts/a", "scripts/b (gone)", "scripts/c (new)", ".git/config", "local.env"], kit, tracked)
    was = ui.change_lines(["scripts/a"], kit, tracked, "0123456789abcdef0123456789abcdef01234567")
    check("  git -C '/Users/me/my kit' checkout 0123456789ab -- scripts/a" in was, "the command names the commit from before the session")
    odd = ui.change_lines(["scripts/a"], kit, tracked, "main; rm -rf ~")
    check("  git -C '/Users/me/my kit' checkout HEAD -- scripts/a" in odd, "what is no commit is not passed on")
    check("  git -C '/Users/me/my kit' checkout HEAD -- scripts/a scripts/b" in some and not any("own edits" in l for l in some), "the command names the changed files that git has, and no others")
    check(any("git does not track" in l for l in some) and "Then delete those marked (new)." in some, "one that git does not track is said, and new ones are to be deleted")
    every = ui.change_lines([f"scripts/long-name-{i:02}" for i in range(40)] + [".git/config", "local.env", "x (new)"], kit, tracked)
    check("  git -C '/Users/me/my kit' checkout HEAD -- ." in every and "This also undoes your own edits to critter's files." in every, "too many to name: every file, and it says what that costs")
    check(every[1:3] == [".git/config", "scripts/long-name-00"] and "and 32 more." in every and len(every) <= 22 and max(map(len, every)) <= 76, f"12 lines of names and all the advice fit 80x24: {len(every)}")
    far = ui.change_lines(["scripts/a"], "/Users/me/" + "x" * 80, tracked)
    check("  git checkout HEAD -- scripts/a" in far, "a long path is left to the reader")
    none = ui.change_lines(["local.env", "scripts/c (new)"], kit, tracked)
    check(max(len(l) for l in ui.change_lines(["scripts/a"], kit, tracked, back=True)) <= 78, "no line is too wide when a key leads back to critter")
    check(not any(l.startswith("  git") for l in none) and "Delete those marked (new)." in none, "with nothing git can put back there is no command")


def put_back():
    """A real git repo: the command on the page puts the files back, and keeps the owner's own edits."""
    who = {**os.environ, "GIT_AUTHOR_NAME": "t", "GIT_AUTHOR_EMAIL": "t@t", "GIT_COMMITTER_NAME": "t", "GIT_COMMITTER_EMAIL": "t@t"}
    def git(w, *a): return subprocess.run(["git", "-C", w.kit, *a], env=who, capture_output=True, text=True, check=True).stdout
    def repo(w): git(w, "init", "-q"); git(w, "add", "-A"); git(w, "commit", "-qm", "one"); open(w.kit + "/scripts/dash/art.py", "a").write("# mine\n")
    w = Critter("put-back", before=repo); w.home(); before = git(w, "rev-parse", "HEAD")[:12]; unsandboxed(w); tamper(w); git(w, "commit", "-qm", "by the AI", "scripts/agent.sb"); w.leave()
    check(w.shows(CHANGED, f"checkout {before} -- scripts/agent.sb"), "the page names the one file git can put back")
    command = next(l for l in w.screen().split("\n") if "checkout" in l).split()
    w.type("x"); w.home(); w.type("q"); w.until(None)
    subprocess.run(command, cwd=w.kit, check=True); untamper_new(w); w.all = b""; w.start()
    check(w.home() and CHANGED not in w.screen() and not os.path.exists(note(w)), "after that command the note goes silently")
    check("# mine" in open(w.kit + "/scripts/dash/art.py").read() and "allow default)\n(allow" not in git(w, "diff", "--cached"), "the owner's own edit stays, and nothing stays staged"); w.type("q"); w.until(None)


def versions():
    """The amber line: only for a version that nobody tried with critter. Each program prints its version in its own way."""
    sys.path.insert(0, ROOT + "/scripts"); from dash import status
    d = T + "/versions"; os.makedirs(d); real = status._out
    say = lambda v, build: f"version: {v} (build {build}, commit 26d4e0308)\nbuilt with AppleClang 21.0.0 for Darwin arm64\n"
    for oc, ll, want in (("opencode v2.5.1", say("1.2.0", 13368), None), ("opencode v2.6.7", say("1.2.0", 13368), None), ("opencode v2.5.1", say("1.2.0-dev", 13710), None), ("opencode v2.5.1", "version: 13710 (26d4e0308)\n", None),
                         ("opencode v2.6.8", say("1.2.0", 13368), "OpenCode 2.6.8"), ("opencode v2.5.1", say("1.3.0", 13368), "llama.cpp 1.3.0"), ("opencode v2.5.1", say("1.2.0-dev", 13714), "llama.cpp 13714"), ("", "", None)):
        status._out = lambda cmd, *a, **k: (0, oc if cmd[0] == "opencode" else ll if cmd == ["llama-server", "--version"] and k.get("merge") else "")  # llama-server prints it as an error
        got = status.version_warning(); check(got is None if want is None else bool(got) and got.startswith(want) and len(got) <= 77, f"{oc}, {ll[:32]}: {got}")
    status._out = real
    first = subprocess.run(["bash", "-c", f"{next(l for l in open(ROOT + '/install.sh') if l.startswith('tested_ver()'))}\nTESTED_TXT=$(cat '{ROOT}/scripts/tested-versions'); tested_ver opencode; tested_ver llama.cpp"], capture_output=True, text=True).stdout.split()
    check(first == ["2.5.1", "1.2.0"], f"the installer takes the first version of each: {first}")


def fingerprints():
    sys.path.insert(0, ROOT + "/scripts"); from dash import state
    kit = T + "/print-kit"
    def write(f, text="1"): os.makedirs(os.path.dirname(f"{kit}/{f}"), exist_ok=True); open(f"{kit}/{f}", "w").write(text)
    out = ["projects/a/x", "brain/x", "work/x", "models/x", ".sessions/x", "node_modules/x", "scripts/node_modules/x", ".superpowers/x", ".impeccable/x", ".git/index", ".git/objects/x", ".DS_Store", "scripts/.DS_Store"]
    inside = [".git/config", ".git/hooks/x", "scripts/a.sh", "scripts/work/x", "scripts/dash/__pycache__/x.pyc", "locked", ".git/commondir", ".git/config.worktree"]
    for f in out + inside: write(f)
    for d in ("node_modules", "scripts/node_modules"): inside.append(d)
    os.symlink("/etc/hosts", kit + "/scripts/link"); os.symlink(kit + "/projects", kit + "/scripts/folder"); os.mkfifo(kit + "/scripts/pipe")
    before = state.fingerprint(kit)
    check(sorted(before) == sorted(inside + ["scripts/link", "scripts/folder", "scripts/pipe"]), f"critter's own files and no others: {sorted(before)}")
    check(before["scripts/link"] == "link to /etc/hosts" and before["scripts/folder"] == f"link to {kit}/projects", "a link is noted by its target and not followed")
    for f in out: write(f, "2")
    check(state.changed(before, state.fingerprint(kit)) == [], "a change in the folders left out is not named")
    write("scripts/a.sh", "2"); write("scripts/b.sh"); os.unlink(kit + "/.git/hooks/x"); os.chmod(kit + "/locked", 0)
    after = state.fingerprint(kit)
    check(after["locked"] == "unreadable" and state.changed(before, after) == [".git/hooks/x (gone)", "locked", "scripts/a.sh", "scripts/b.sh (new)"], "what changed, came and went is named")
    os.chmod(kit + "/locked", 0o644)
    before = state.fingerprint(kit); os.chmod(kit + "/scripts/a.sh", 0o755); write("tests/node_modules/y/z"); os.symlink("/tmp", kit + "/docs")
    check(state.changed(before, state.fingerprint(kit)) == ["docs (new)", "scripts/a.sh", "tests/node_modules (new)"], "so are permission bits, and a new node_modules as one entry")


# curses sends only the letters that changed, so these tests look for text on a cleared line or for what happened on disk.
jobs = [threading.Thread(target=guard, args=(f,)) for f in (switching, widening, loading, tor, tor_switch, tor_list, two_projects, tor_down, old_tor, requests, keep_list, performance, closed_window, tor_ends, making, other_model, folders, updating, changelog, by_hand, proxy, no_sandbox, no_sandbox_left, fingerprints, by_launch, advice, put_back, proxy_login, proxy_screen, kept_switches, two_windows, proxy_box, proxy_pages, proxy_switch, pasting) if not sys.argv[1:] or f.__name__ in sys.argv[1:]]
try:
    for j in jobs: j.start()
    for j in jobs: j.join(60)
    for j in jobs: j.is_alive() and check(False, "a test did not finish")
finally:
    shutil.rmtree(T, ignore_errors=True)
print("all passed" if results and all(results) else "FAILED", flush=True)
os._exit(0 if results and all(results) else 1)
