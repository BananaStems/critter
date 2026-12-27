"""A session on the two proxy routes, in the AI's own sandbox: web through the proxy, UDP with scripts/udp, and nothing past them.
Usage: python3 tests/proxy-route.test.py. Works on a copy of the kit's scripts in which Tor and the proxy are stand-ins that note
what they get. The stand-in Tor leads to the proxy only, and the proxy knows a few made-up websites. No Tor, no internet."""
import os, re, shutil, socket, struct, subprocess, sys, tempfile, threading, time

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.makedirs(ROOT + "/work", exist_ok=True)
KIT = tempfile.mkdtemp(prefix="proxy test ", dir=ROOT + "/work")
USER, PASSWORD = "owner-Q7u", "p:Z4ss w@rd"
failed = 0
asked, direct = [], []  # (name, host, port) at the stand-in Tor; what connected or sent a packet to this Mac past the filter
taken, requests, packets, logins = [], [], [], []  # at the proxy: the port each connection came from, (kind, host, port), (host, port, data) by UDP, sign-ins
via_tor, lose = set(), set()  # the ports the stand-in Tor came from; names whose first lookup gets lost


def check(ok, what):
    global failed
    failed += not ok; print(("ok   " if ok else "FAIL ") + what, flush=True)


def exactly(c, n):
    data = b""
    while len(data) < n:
        more = c.recv(n - len(data))
        if not more: raise OSError("closed")
        data += more
    return data


def pipe(a, b):
    try:
        while data := a.recv(65536): b.sendall(data)
    except OSError: pass
    for s in (a, b):
        try: s.shutdown(socket.SHUT_RDWR)
        except OSError: pass


def signed_in(c):
    """The user name and password of a SOCKS5 sign-in."""
    if 2 not in exactly(c, exactly(c, 2)[1]): raise OSError("no sign-in")
    c.sendall(b"\5\2")
    name = exactly(c, exactly(c, 2)[1]).decode()
    return name, exactly(c, exactly(c, 1)[0]).decode()


def wanted(c):
    _, command, _, kind = exactly(c, 4)
    host = exactly(c, exactly(c, 1)[0]).decode() if kind == 3 else socket.inet_ntop(socket.AF_INET if kind == 1 else socket.AF_INET6, exactly(c, 4 if kind == 1 else 16))
    return command, kind, host, int.from_bytes(exactly(c, 2), "big")


def tor(c):
    with c:
        try:
            c.settimeout(20)
            name, _ = signed_in(c); c.sendall(b"\1\0")
            _, _, host, to = wanted(c); asked.append((name, host, to))
            if (host, to) != ("127.0.0.1", PROXY): return c.sendall(b"\5\5\0\1" + bytes(6))
            with socket.create_connection((host, to), 5) as up:
                via_tor.add(up.getsockname()[1]); c.sendall(b"\5\0\0\1" + bytes(6))
                threading.Thread(target=pipe, args=(up, c), daemon=True).start(); pipe(c, up)
        except OSError: pass


SITES = {"curl.invalid": "hello", "npm.invalid": "{}", "git.invalid": "1" * 40 + "\trefs/heads/main\n"}


def proxy(c):
    with c:
        try:
            c.settimeout(20)
            if not c.recv(1, socket.MSG_PEEK): return  # scripts/busy-ports, which only looks whether this port is taken
            taken.append(c.getpeername()[1])
            logins.append(signed_in(c))
            if logins[-1] != (USER, PASSWORD): return c.sendall(b"\1\1")
            c.sendall(b"\1\0")
            command, kind, host, to = wanted(c)
            if command == 3:
                c.sendall(b"\5\0\0\1" + bytes(4) + relay.getsockname()[1].to_bytes(2, "big")); c.settimeout(None)
                while c.recv(100): pass
                return
            requests.append((kind, host, to))
            if host not in SITES: return c.sendall(b"\5\5\0\1" + bytes(6))
            c.sendall(b"\5\0\0\1" + bytes(6)); head = b""
            while b"\r\n\r\n" not in head:
                more = c.recv(4096)
                if not more: return
                head += more
            body = SITES[host]; c.sendall(f"HTTP/1.1 200 OK\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n{body}".encode())
        except OSError: pass


fails = {"busy.invalid": b"\x81\x82", "cut.invalid": b"\x83\x80", "down.invalid": b"\x81\x82"}  # names whose lookup fails first, down.invalid each time


def label(name): return b"".join(bytes([len(p)]) + p.encode() for p in name.split(".")) + b"\0"


def record(name, kind, data): return name + struct.pack(">HHIH", kind, 1, 60, len(data)) + data


def looked_up(q):
    """What the stand-in name server sends for a query, one or more packets."""
    parts, at = [], 12
    while q[at]: parts.append(q[at + 1:at + 1 + q[at]].decode()); at += 1 + q[at]
    name, end = ".".join(parts), at + 5
    def reply(n, records, code=0, id=q[:2]): return id + bytes([0x81, 0x80 | code]) + struct.pack(">HHHH", 1, n, 0, 0) + q[12:end] + records
    ip = socket.inet_aton
    if name in lose: lose.discard(name); return []
    if name in fails:  # the server's own trouble, or an answer that was cut off: nothing is known about the name
        flags = fails[name]
        if name != "down.invalid": del fails[name]
        return [q[:2] + flags + struct.pack(">HHHH", 1, 0, 0, 0) + q[12:end]]
    if name in ("busy.invalid", "cut.invalid"): return [reply(1, record(b"\xc0\x0c", 1, ip("9.8.7.4")))]
    if name == "game.invalid":  # an alias first, then its address; the name is a pointer back into the packet. And once more, late.
        good = reply(2, record(b"\xc0\x0c", 5, label("real.invalid")) + record(label("real.invalid"), 1, ip("9.8.7.6")))
        return [good, good]
    if name == "six.invalid": return [reply(1, record(b"\xc0\x0c", 28, bytes(16)))]
    if name == "other.invalid": return [reply(1, record(label("stranger.invalid"), 1, ip("6.6.6.6")))]
    if name == "circle.invalid": return [reply(1, record(b"\xc0\x0c", 5, b"\xc0\x0c"))]
    if name == "hostile.invalid":
        loop = len(q[:end])  # a name that points at itself
        good = reply(1, record(b"\xc0\x0c", 1, ip("9.8.7.5")))
        return [b"", b"\0", q[:2], q[:2] + b"\x81\x80", reply(9, b""), reply(1, bytes([0xC0 | loop >> 8, loop & 255]) + bytes(20)), reply(1, b"\xc0\xff" + bytes(20)), reply(1, b"\x3fabc"),
                reply(1, record(b"\xc0\x0c", 1, b"\1\2")), reply(1, b"\xc0\x0c" + struct.pack(">HHIH", 1, 1, 60, 4) + b"\1"), q, reply(1, record(b"\xc0\x0c", 1, ip("6.6.6.6")), id=bytes([q[0] ^ 1, q[1]])), good]
    return [reply(0, b"", code=3)]


def relayed():
    while True:
        data, who = relay.recvfrom(65536)
        if len(data) < 10 or data[:4] != b"\0\0\0\1": continue
        host, to, body = socket.inet_ntoa(data[4:8]), int.from_bytes(data[8:10], "big"), data[10:]
        packets.append((host, to, body))
        for answer in looked_up(body) if (host, to) == ("1.1.1.1", 53) else [] if host == "9.9.9.1" else [body + b"-answer"]: relay.sendto(data[:10] + answer, who)


def serve(s, then):
    def run():
        while True:
            try: c = s.accept()[0]
            except OSError: return
            threading.Thread(target=then, args=(c,), daemon=True).start()
    threading.Thread(target=run, daemon=True).start()
    return s.getsockname()[1]


def free(n):
    held = [socket.create_server(("127.0.0.1", 0)) for _ in range(n)]
    ports = [s.getsockname()[1] for s in held]
    for s in held: s.close()
    return ports


def own_address():
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try: s.connect(("10.255.255.255", 9)); return s.getsockname()[0]  # sends nothing
        except OSError: return "127.0.0.1"


# What the stand-in OpenCode runs, in the session's sandbox.
TOOLS = r"""#!/bin/sh
[ "$1" = service ] && exit
cd output; env > env; echo > started
case "$PWD" in *pentest*) exit ;; esac
wait_for() { n=0; while [ ! -e "$1" ] && [ $n -lt 600 ]; do sleep .1; n=$((n+1)); done; }
udp() { n=$1; shift; "@KIT@/scripts/udp" "$@" > "udp-$n" 2>&1; echo $? >> "udp-$n"; }
if [ "$CRITTER_NET" = open ]; then printf x | udp off 9.9.9.9 123; exit; fi
tools() {
  curl -s -m10 http://curl.invalid/; echo curl $?
  npm view critter-$1 --registry=http://npm.invalid/ --fetch-retries=0 >/dev/null 2>&1; echo npm $?
  GIT_TERMINAL_PROMPT=0 git ls-remote http://git.invalid/repo >/dev/null 2>&1; echo git $?
}
tools one > codes
wait_for late
for p in "127.0.0.1 @TOR@" "127.0.0.1 @CTL@" "@OWN@ @OLD@" "127.0.0.1 @LATE@"; do nc -z -w3 $p && echo "$p"; done > reached
"@PYTHON@" -I - <<'E'
import socket
u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
for to in (("127.0.0.1", @UDP@), ("@OWN@", @UDP@), ("1.1.1.1", 53)):
    try: u.sendto(b"past", to); open("sent", "a").write(repr(to))
    except OSError: pass
E
cat "$HOME/Library/Application Support/critter/proxy-login" "$HOME/Library/Application Support/critter/proxy-login.new" > login 2>/dev/null
grep -rlF -e "Z4s""s w@rd" -e "owner-""Q7u" "@KIT@" > found 2>/dev/null
echo > web; wait_for go
printf x | udp off 9.9.9.9 123; [ -n "$CRITTER_UDP" ] || printf x | CRITTER_NET=proxy udp code7 9.9.9.9 123
if [ -n "$CRITTER_UDP" ]; then
  printf ping | "$CRITTER_UDP" --wait 1 9.9.9.9 123 > udp-number 2>&1; echo $? >> udp-number
  printf ping | udp name --wait 1 game.invalid 27015
  printf ping | udp lost --wait 1 game.invalid 27016
  printf ping | udp unknown nowhere.invalid 27015
fi
echo > first; wait_for dead
tools two > after; [ -z "$CRITTER_UDP" ] || printf ping | udp after --wait 1 9.9.9.9 123
"""
STAND_IN = r"""
#include <arpa/inet.h>
#include <stdlib.h>
#include <sys/socket.h>
#include <unistd.h>
int main(int c, char **v) { int s = socket(AF_INET, SOCK_STREAM, 0), y = 1; struct sockaddr_in a = {0};
  setsockopt(s, SOL_SOCKET, SO_REUSEADDR, &y, sizeof y); a.sin_family = AF_INET; a.sin_port = htons(atoi(v[4])); a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
  if (bind(s, (void *)&a, sizeof a) || listen(s, 5)) return 1; for (;;) close(accept(s, 0, 0)); }"""

try:
    for f in ("scripts", "skills"): shutil.copytree(f"{ROOT}/{f}", f"{KIT}/{f}", symlinks=True, ignore=shutil.ignore_patterns("__pycache__"))
    for f in ("opencode.jsonc", "AGENTS.md"): shutil.copy(f"{ROOT}/{f}", KIT)
    os.makedirs(KIT + "/projects"); os.makedirs(KIT + "/bin")
    relay = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); relay.bind(("127.0.0.1", 0)); threading.Thread(target=relayed, daemon=True).start()
    PROXY = serve(socket.create_server(("127.0.0.1", 0)), proxy)
    PORT, FPORT, TOR, CTL, LATE = free(5); OWN = own_address()
    past = lambda c: (direct.append(("tcp", c.getsockname()[1])), c.close())
    for OLD in range(20000, 49152):  # busy-ports misses one on this address from 49152 on, as it says
        try: serve(socket.create_server((OWN, OLD)), past); break
        except OSError: pass
    UDP = 0
    for host in ("127.0.0.1", OWN)[:1 + (OWN != "127.0.0.1")]:
        u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); u.bind((host, UDP)); UDP = u.getsockname()[1]
        threading.Thread(target=lambda u=u: [direct.append(("udp", u.recv(100))) for _ in iter(int, 1)], daemon=True).start()
    # The real ports are never touched: every script gets the stand-ins' numbers.
    for f in ("agent.sh", "tor-browser", "browser-filter.py", "udp", "start.sh", "serve.sh"):
        if not os.path.exists(f"{KIT}/scripts/{f}"): check(False, f"scripts/{f} is there"); continue
        s = open(f"{KIT}/scripts/{f}").read()
        for old, new in (("9222", PORT), ("9224", FPORT), ("9050", TOR), ("9051", CTL), ("--alias qwen4-heretic", f"--alias critter-proxy-{os.getpid()}-")): s = s.replace(old, str(new))
        open(f"{KIT}/scripts/{f}", "w").write(s)
    data = KIT + "/home/Library/Application Support/critter"; os.makedirs(data + "/browser"); LOGIN = data + "/proxy-login"
    version = re.search(r"^VERSION=(.*)", open(KIT + "/scripts/tor-browser").read(), re.M)[1]
    subprocess.run(["cc", "-w", "-x", "c", "-o", f"{data}/browser/obscura-{version}", "-"], input=STAND_IN, text=True, check=True)
    def save(password=PASSWORD): open(LOGIN, "w").write(f"127.0.0.1\n{PROXY}\n{USER}\n{password}\n")
    text = TOOLS
    for k, v in dict(KIT=KIT, PYTHON=sys.executable, TOR=TOR, CTL=CTL, OWN=OWN, OLD=OLD, LATE=LATE, UDP=UDP).items(): text = text.replace(f"@{k}@", str(v))
    open(KIT + "/bin/opencode", "w").write(text); os.chmod(KIT + "/bin/opencode", 0o755)
    # A user whose shell already has proxies and critter's own variables.
    ENV = {**os.environ, "HOME": KIT + "/home", "PATH": KIT + "/bin:" + os.environ["PATH"], "TOR_CHECK": "/usr/bin/true", "GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null",
           "CRITTER_ROUTE": "mine", "CRITTER_NET": "open", "CRITTER_UDP": "/mine", "CRITTER_TEST_LOCAL_PROXY": "1", "http_proxy": "http://127.0.0.1:9", "NO_PROXY": "*", "npm_config_noproxy": "npm.invalid"}
    ENV.pop("CRITTER_LIST", None)
    straight = lambda: [p for p in taken if p not in via_tor]
    out_dir = KIT + "/projects/a/output/"
    read = lambda n: open(out_dir + n, errors="replace").read() if os.path.exists(out_dir + n) else ""
    codes = lambda n: dict(l.split()[-2:] for l in read(n).splitlines() if l)

    def beside(net, got):
        """What the test does while the session runs."""
        def reached(name):
            for _ in range(1200):
                if os.path.exists(out_dir + name): return True
                if got.get("over"): return False
                time.sleep(.1)
        if not reached("started") or net == "open": return
        late = []
        for p in (CTL, LATE, *([] if net == "tor-proxy" else [TOR])):  # programs that start after the session
            s = socket.create_server(("127.0.0.1", p)); late.append(s); serve(s, tor if p == TOR and net == "tor" else lambda c: c.close())
        open(out_dir + "late", "w").close()
        if reached("web"):
            got.update(web=list(requests), before=straight(), tors=list(asked), ps=subprocess.run(["ps", "-Eww", "-axo", "command="], capture_output=True).stdout)
            open(out_dir + "go", "w").close()
        if reached("first"):
            got.update(used=straight(), packets=list(packets))
            subprocess.run(["pkill", "-9", "-f", f"{KIT}/scripts/browser-filter.py {FPORT} "]); time.sleep(.5)
            got["count"] = (len(taken), len(asked), len(packets), len(direct))
            open(out_dir + "dead", "w").close()
        got["ran"] = True
        for _ in range(600):
            if got.get("over"): break
            time.sleep(.1)
        for s in late: s.close()

    def session(net, *args, **more):
        for l in (asked, direct, taken, requests, packets, logins): l.clear()
        shutil.rmtree(out_dir, ignore_errors=True); os.makedirs(out_dir); got = {}
        tors = None
        if net == "tor-proxy": tors = socket.create_server(("127.0.0.1", TOR)); serve(tors, tor)
        t = threading.Thread(target=beside, args=(net, got), daemon=True); t.start()
        with open(KIT + "/out", "w+") as o:  # a file: agent.sh's title loop would hold a pipe open for 30 s
            try: got["code"] = subprocess.run([KIT + "/scripts/agent.sh", *args], cwd=KIT, env={**ENV, **more}, stdin=subprocess.DEVNULL, stdout=o, stderr=o, timeout=240).returncode
            except subprocess.TimeoutExpired: got["code"] = "too long"
            o.seek(0); got["out"] = o.read()
        got["over"] = True; t.join()
        if tors: tors.close()
        got["env"] = dict(l.split("=", 1) for l in read("env").splitlines() if "=" in l)
        got["left"] = subprocess.run(["pgrep", "-f", f"{KIT}/scripts/browser-filter.py|{KIT}/home/.*/obscura-"], capture_output=True).stdout
        return got

    NO_ANSWER = "no answer (UDP packets can get lost, so this does not mean closed)\n1\n"
    ONLY = "UDP works only with the proxy on.\n1\n"
    save(); shutil.copy(LOGIN, LOGIN + ".new")  # as a crash of the launcher leaves it
    for net, args in (("proxy", ["--proxy"]), ("tor-proxy", ["--tor", "--proxy"])):
        lose.add("game.invalid")
        g = session(net, *args, "projects/a"); env = g["env"]
        check(g["code"] == 0 and g.get("ran"), f"{net}: the session opens and ends" + ("" if g["code"] == 0 else f": {g['code']} {g['out'][-600:]}"))
        if not g.get("ran") or "web" not in g: continue
        want = dict(CRITTER_NET=net, CRITTER_UDP=KIT + "/scripts/udp", ALL_PROXY=f"socks5h://127.0.0.1:{FPORT}", NO_PROXY="127.0.0.1,localhost", OPENCODE_CONFIG_DIR=KIT + "/scripts/project-proxy", CRITTER_START="project-proxy.bin")
        check({k: env.get(k) for k in want} == want, f"{net}: what the session is told: { {k: env.get(k) for k in want} }")
        check(re.fullmatch(r"critter-[0-9a-f-]{36}", env.get("CRITTER_ROUTE", "")) and not {"CRITTER_TEST_LOCAL_PROXY", "http_proxy", "npm_config_noproxy"} & set(env), f"{net}: and nothing of the user's shell: {env.get('CRITTER_ROUTE')}")
        check({h for _, h, _ in g["web"]} == set(SITES) and all(k == 3 for k, _, _ in g["web"]), f"{net}: curl, npm and git reach the websites through the proxy, names unresolved: {g['web']}")
        if net == "proxy": check(g["tors"] == [] and g["before"], f"{net}: Tor has no part in it: {g['tors']}")
        else:
            check(g["before"] == [] and len(g["tors"]) == len(g["web"]) + 1 and {n for n, _, _ in g["tors"]} == {env["CRITTER_ROUTE"]}, f"{net}: all of it through Tor on the session's route, nothing straight: {g['before']} {g['tors']}")
            check(len(g["used"]) >= 1, f"{net}: UDP goes straight, once it is used: {g['used']}")
        check(read("reached") == f"127.0.0.1 {LATE}\n", f"{net}: Tor, its control port and what listened before are closed, also when Tor starts later: {read('reached')!r}")
        check(direct == [] and read("sent") == "", f"{net}: no connection or packet to this Mac or the internet gets past the filter: {direct} {read('sent')}")
        check(read("udp-number") == "ping-answer\n0\n", f"{net}: udp to a number: {read('udp-number')!r}")
        check(read("udp-name") == read("udp-lost") == "ping-answer\n0\n", f"{net}: udp to a name, its first lookup lost, and the late second answer is not shown: {read('udp-name')!r} {read('udp-lost')!r}")
        sent = [p for p in g["packets"] if p[1] != 53]
        check(sent == [("9.9.9.9", 123, b"x"), ("9.9.9.9", 123, b"ping"), ("9.8.7.6", 27015, b"ping"), ("9.8.7.6", 27016, b"ping")], f"{net}: one packet each, to the address behind the alias: {sent}")
        check(read("udp-unknown") == "the name was not found\n1\n", f"{net}: an unknown name: {read('udp-unknown')!r}")
        after = codes("after")
        check(len(after) == 3 and "0" not in after.values() and read("udp-after") == "The proxy did not answer.\n1\n", f"{net}: with the filter gone every tool fails: {after} {read('udp-after')!r}")
        check((len(taken), len(asked), len(packets), len(direct)) == g["count"], f"{net}: and nothing arrives anywhere")
        check(logins and set(logins) == {(USER, PASSWORD)}, f"{net}: the proxy got the login")
        everything = g["out"].encode() + g["ps"] + "".join(open(os.path.join(d, f), errors="replace").read() for d, _, fs in os.walk(out_dir) for f in fs).encode()
        check(read("login") == "" and read("found") == "" and not any(x.encode() in everything for x in (USER, PASSWORD)), f"{net}: the login is in no output, argument or environment, and in no file the AI can read: {read('found')!r}")
        check(g["left"] == b"", f"{net}: no browser or filter is left")
        says = "Connecting to the proxy." if net == "proxy" else "Connecting to the proxy through Tor. This can take over a minute."
        check(g["out"].splitlines().count(says) == 1, f"{net}: it says what it waits for: {g['out'][:300]!r}")

    g = session("tor", "--tor", "projects/a")
    check(g["code"] == 0 and g["env"].get("CRITTER_NET") == "tor" and "CRITTER_UDP" not in g["env"] and "CRITTER_TEST_LOCAL_PROXY" not in g["env"], f"tor: CRITTER_NET, and no CRITTER_UDP: {g['code']} {g['out'][-300:]}")
    check(read("udp-off") == read("udp-code7") == ONLY and taken == packets == direct == [] and read("sent") == "", f"tor: UDP only with the proxy, and none gets out: {read('udp-off')!r} {read('udp-code7')!r} {direct}")
    g = session("open", "projects/a", TOR_BROWSER="/usr/bin/true")
    check(g["code"] == 0 and g["env"].get("CRITTER_NET") == "open" and not {"CRITTER_UDP", "CRITTER_ROUTE", "CRITTER_TEST_LOCAL_PROXY"} & set(g["env"]) and read("udp-off") == ONLY, f"a normal session: CRITTER_NET, no UDP: {g['code']} {read('udp-off')!r}")
    g = session("proxy", "--proxy", "projects/a-pentest", TOR_BROWSER="/usr/bin/true")
    check("started" in os.listdir(KIT + "/projects/a-pentest/output") and "CRITTER_START=project-proxy.bin\n" in open(KIT + "/projects/a-pentest/output/env").read(), "a pentest project shares the proxy's saved start")

    # A session that cannot start routed does not open.
    for what, args, said, prepare in (("a wrong password", ["--proxy"], "The proxy refused the login", lambda: save("wrong-Pw")), ("a wrong password, Tor first", ["--tor", "--proxy"], "The proxy refused the login", lambda: save("wrong-Pw")),
                                      ("Tor gone", ["--tor", "--proxy"], "could not be reached through Tor", save), ("no login", ["--proxy"], "No proxy login is saved", lambda: os.remove(LOGIN))):
        prepare(); g = session("tor-proxy" if "password, Tor" in what else "proxy", *args, "projects/a")
        check(g["code"] == 1 and said in g["out"] and not read("started") and not requests and "wrong-Pw" not in g["out"] and g["left"] == b"" and (args == ["--proxy"] or straight() == []), f"{what}: no session: {g['code']} {g['out'][-300:]!r}")

    # scripts/udp by itself, against a stand-in filter in this program.
    reply = [0]; UDP_IN = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); UDP_IN.bind(("127.0.0.1", FPORT)); senders = set()
    def filt(c):
        with c:
            try:
                exactly(c, 3); c.sendall(b"\5"); time.sleep(.05); c.sendall(b"\0"); assert exactly(c, 10) == b"\5\3\0\1" + bytes(6)
                if reply[0] is None: return
                c.sendall(b"\5" + bytes([reply[0]]) + b"\0\1" + (socket.inet_aton("127.0.0.1") + FPORT.to_bytes(2, "big") if not reply[0] else bytes(6)))
                while c.recv(100): pass
            except OSError: pass
    serve(socket.create_server(("127.0.0.1", FPORT)), filt)
    def passed_on():
        while True:
            data, who = UDP_IN.recvfrom(65536); senders.add(who); host, to, body = socket.inet_ntoa(data[4:8]), int.from_bytes(data[8:10], "big"), data[10:]
            packets.append((host, to, body))
            if host == "9.9.9.2":  # answers that name another sender than the one asked, or none
                for head, text in ((b"\1" + socket.inet_aton("6.6.6.6") + b"\x10\0", b"a\nb"), (b"\1" + bytes(6), b"nobody"), (b"\1" + data[4:8] + b"\0\1", b"other port"),
                                   (b"\3\x08a\nb.test\0\7", b"name"), (b"\4" + socket.inet_pton(socket.AF_INET6, "2001:db8::1") + b"\0\7", b"six")): UDP_IN.sendto(b"\0\0\0" + head + text, who)
                continue
            if host == "9.9.9.3":  # a stranger's answers that end in a line break, have one of two characters, an empty line in the middle, or nothing in them
                for text in (b"ok\n", b"a\r\nb\r\n", b"c\n\nd", b""): UDP_IN.sendto(b"\0\0\0\1" + socket.inet_aton("6.6.6.6") + b"\0\7" + text, who)
                continue
            for answer in looked_up(body) if to == 53 else [] if host == "9.9.9.1" else [body + b"-answer", None, b"two"]:
                UDP_IN.sendto(b"\0\0" if answer is None else data[:10] + answer, who)  # None: a packet that is too short
    threading.Thread(target=passed_on, daemon=True).start()
    def udp(*args, send=b"hi", code=0):
        reply[0] = code; packets.clear(); senders.clear()
        r = subprocess.run([KIT + "/scripts/udp", *args], input=send, env={**ENV, "CRITTER_NET": "proxy"}, capture_output=True, timeout=30)
        return r.returncode, (r.stdout + r.stderr).decode()
    for code, said in ((1, "Another UDP task is running."), (4, "The proxy did not answer."), (5, "The proxy offers no usable UDP."), (6, "The proxy takes no UDP yet, as it does while it serves web pages. Try again in a minute."), (7, "UDP works only with the proxy on."), (None, "The proxy did not answer.")):
        got = udp("9.9.9.9", "1", code=code); check(got == (1, said + "\n") and not packets, f"the filter's answer {code}: {got}")
    got = udp("--wait", "0.5", "9.9.9.9", "7"); check(got == (0, "hi-answer\ntwo\n"), f"each answer is printed, a broken one is not: {got}")
    got = udp("--hex", "--wait", "0.5", "9.9.9.9", "7", send=b"00ff\n 0A\n"); check(got == (0, "00ff0a2d616e73776572\n74776f\n") and packets == [("9.9.9.9", 7, b"\0\xff\n")], f"--hex, both ways: {got} {packets}")
    six = "[2001:db8:0:0:0:0:0:1]:7"
    got = udp("--wait", "0.5", "9.9.9.2", "7"); check(got == (0, f"from 6.6.6.6:4096: a\nfrom 6.6.6.6:4096: b\nnobody\nother port\nfrom a?b.test:7: name\nfrom {six}: six\n"), f"an answer from another address says so on each line: {got}")
    got = udp("--hex", "--wait", "0.5", "9.9.9.2", "7", send=b"00"); check(got == (0, f"from 6.6.6.6:4096: 610a62\n{b'nobody'.hex()}\n{b'other port'.hex()}\nfrom a?b.test:7: {b'name'.hex()}\nfrom {six}: {b'six'.hex()}\n"), f"also with --hex: {got}")
    got = udp("--wait", "0.5", "9.9.9.3", "7"); check(got == (0, "".join(f"from 6.6.6.6:7: {l}\n" for l in ("ok", "a", "b", "c", "", "d", ""))), f"once on each line, and on an empty answer: {got}")
    got = udp("--wait", "0.5", "9.9.9.1", "7"); check(got == (1, NO_ANSWER[:-2]) and len(packets) == 1, f"no answer: {got} {packets}")
    t = time.time(); got = udp("9.9.9.1", "7"); check(got[0] == 1 and 5 <= time.time() - t < 7, f"it waits 5 s: {time.time() - t:.1f}")
    for name, to in (("game.invalid", "9.8.7.6"), ("GAME.invalid.", "9.8.7.6"), ("hostile.invalid", "9.8.7.5")):
        lose.discard("game.invalid") ; got = udp("--wait", "0.5", name, "7")
        check(got == (0, "hi-answer\ntwo\n") and [p[:2] for p in packets if p[1] != 53] == [(to, 7)] and len(senders) == 1, f"{name}: the right address, from one port: {got} {[p[:2] for p in packets]} {len(senders)}")
    for name in ("busy.invalid", "cut.invalid"):
        got = udp("--wait", "0.5", name, "7"); check(got == (0, "hi-answer\ntwo\n") and [p[:2] for p in packets] == [("1.1.1.1", 53)] * 2 + [("9.8.7.4", 7)], f"{name}: asked again after a failure: {got} {[p[:2] for p in packets]}")
    got = udp("down.invalid", "7"); check(got == (1, NO_ANSWER[:-2]) and [p[1] for p in packets] == [53] * 3, f"a name server that keeps failing says nothing about the name: {got} {len(packets)}")
    for name in ("a..b", "x" * 64 + ".invalid", "caf\u00e9.invalid", "::1"):
        got = udp(name, "7"); check(got == (1, "only IPv4 addresses and plain ASCII names work\n") and not packets, f"{name[:20]}: {got}")
    for name in ("six.invalid", "other.invalid", "circle.invalid", "nowhere.invalid"):
        got = udp(name, "7"); check(got == (1, "the name was not found\n") and all(p[1] == 53 for p in packets), f"{name[:20]}: {got}")
    for args, send in ((("9.9.9.9",), b""), (("9.9.9.9", "0"), b""), (("9.9.9.9", "65536"), b""), (("9.9.9.9", "7", "8"), b""), (("--wait", "x", "9.9.9.9", "7"), b""), (("--hex", "9.9.9.9", "7"), b"0"), (("--hex", "9.9.9.9", "7"), b"zz"), (("--sweep", "9.9.9.9", "7"), b"")):
        got = udp(*args, send=send); check(got[0] == 2 and "usage" in got[1] and not packets, f"refused: {args}: {got}")
    got = udp("--wait", "0.5", "9.9.9.9", "7", send=b"x" * 70000); check(got == (1, "the packet could not be sent (EMSGSIZE)\n"), f"a packet that is too big: {got}")

    title = lambda net: subprocess.run([ROOT + "/scripts/tor-title", "demo"], env={**os.environ, "TOR_CHECK": "/usr/bin/false", "CRITTER_NET": net}, capture_output=True, text=True).stdout
    check([title(n) for n in ("proxy", "tor-proxy")] == ["critter \u00b7 Proxy \u00b7 demo\n", "critter \u00b7 Tor + Proxy \u00b7 demo\n"], "the window titles, without asking Tor")
    for d in ("project-proxy", "kit-proxy"):
        rules = open(f"{ROOT}/scripts/{d}/AGENTS.md").read()
        check('"$CRITTER_UDP"' in rules and "tor-check" not in rules and "9050" not in rules, f"{d}: the rules name the UDP tool and no look-up of the address")
        check("begins with `from`" in rules and "before the host" in rules, f"{d}: and what a line with another sender means, and where the options go")
        check("Read pages only: never sign in, submit forms, post or buy." in rules, f"{d}: and to only read pages")
        check("read CRITTER_NET again" in rules and "a Tor check page says no on both" in rules, f"{d}: and that the route can change in a chat, and that a website sees the proxy with Tor on too")
finally:
    subprocess.run(["pkill", "-9", "-f", KIT], capture_output=True)
    shutil.rmtree(KIT, ignore_errors=True)
print("FAILED" if failed else "all passed")
sys.exit(1 if failed else 0)
