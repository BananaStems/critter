"""The tracker filter: what it refuses, what it lets through, and that Tor mode never looks a name up itself. No internet."""
import atexit
import importlib.util
import os
import re
import select
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
PATH = next(p for p in (f"{HERE}/../scripts/browser-filter.py", f"{HERE}/browser-filter.py") if os.path.exists(p))
spec = importlib.util.spec_from_file_location("browser_filter", PATH)
f = importlib.util.module_from_spec(spec)
sys.dont_write_bytecode = True
spec.loader.exec_module(f)
bad = 0


def check(ok, what):
    global bad
    bad += not ok
    print("ok  " if ok else "FAIL", what)


LIST = "# comment\n127.0.0.1 localhost\n0.0.0.0 0.0.0.0\n0.0.0.0 tracker.test # note\n0.0.0.0 ads.shop.test\n"
names = f.read_list(LIST.splitlines())
check(names == {"tracker.test", "ads.shop.test"}, "the list gives names only")
for host, want in (("tracker.test", 1), ("a.b.TRACKER.test.", 1), ("nottracker.test", 0), ("shop.test", 0), ("ads.shop.test", 1), ("test", 0), ("127.0.0.1", 0)):
    check(f.blocked(host, names) == bool(want), f"{host} is {'refused' if want else 'let through'}")


def listener(reply):
    s, seen = socket.create_server(("127.0.0.1", 0)), []

    def run():
        while True:
            c = s.accept()[0]
            seen.append(reply(c))
            c.close()
    threading.Thread(target=run, daemon=True).start()
    return s.getsockname()[1], seen


def ask(port, host, to, send=b"hello", wait=5):
    """What the browser would do: connect through the filter and send something."""
    s = socket.create_connection(("127.0.0.1", port), 5)
    s.settimeout(wait)
    s.sendall(b"\5\1\0")
    s.recv(2)
    s.sendall(b"\5\1\0\3" + bytes([len(host)]) + host.encode() + to.to_bytes(2, "big"))
    code = f.exactly(s, 10)[1]
    if code:
        return code, b""
    s.sendall(send)
    s.shutdown(socket.SHUT_WR)
    data = b""
    while more := s.recv(4096):
        data += more
    return code, data


def echo(c):
    data = b""
    while more := c.recv(4096):
        data += more
    c.sendall(b"got " + data)
    return data


def start(net, login=None):
    s = socket.create_server(("127.0.0.1", 0))
    threading.Thread(target=lambda: [threading.Thread(target=f.serve, args=(s.accept()[0], net, names, *([login] if login else [])), daemon=True).start() for _ in range(20)], daemon=True).start()
    return s.getsockname()[1]


site, got = listener(echo)
port = start("open")
check(ask(port, "localhost", site) == (0, b"got hello"), "an ordinary address works both ways")
big = os.urandom(900_000)
check(ask(port, "localhost", site, big)[1] == b"got " + big, "a large page arrives whole")
check(ask(port, "x.tracker.test", site)[0] == 2 and len(got) == 2, "a tracker is refused and never contacted")
check(ask(port, "localhost", 1)[0] == 4, "a site that is down gives an error")
check([ask(port, n, site)[0] for n in ("a..b", "a" * 70 + ".test")] == [4, 4], "and so does a name that cannot be one")


def fake_tor(c):
    f.exactly(c, 3)
    c.sendall(b"\5\0")
    n = f.exactly(c, 5)[4]
    host = f.exactly(c, n + 2)[:n].decode()
    c.sendall(b"\5\0\0\1" + bytes(6))
    echo(c)
    return host


tor_port, asked = listener(fake_tor)
f.TOR = ("127.0.0.1", tor_port)
real, looked = socket.getaddrinfo, []
socket.getaddrinfo = lambda h, *a, **k: (looked.append(h), real(h, *a, **k))[1]
port = start("tor")
check(ask(port, "news.invalid", 443) == (0, b"got hello") and asked == ["news.invalid"], "Tor mode hands Tor the name")
check(ask(port, "tracker.test", 443)[0] == 2 and len(asked) == 1, "Tor mode refuses trackers too")
check(set(looked) <= {"127.0.0.1"}, "Tor mode looks nothing up itself")

# A session's route: the filter signs in with CRITTER_ROUTE first, and without that it gets no connection.
said = []


def route_tor(method, verdict):
    def reply(c):
        said.append(f.exactly(c, 3))
        c.sendall(b"\5" + method)
        if method == b"\2":
            said.append(f.exactly(c, 2 + len("critter-t1") + 2))
            c.sendall(b"\1" + verdict)
        if method == b"\2" and verdict == b"\0":
            said.append(f.exactly(c, 5 + len("news.invalid") + 2))
            c.sendall(b"\5\0\0\1" + bytes(6))
            echo(c)
        else:  # whatever the filter still sends, to Tor that has refused it
            c.settimeout(2)
            try:
                while more := c.recv(4096):
                    said.append(more)
            except OSError:
                pass
    return reply


def browse(port):
    try:
        return ask(port, "news.invalid", 443)
    except OSError:
        return None


REQUEST = b"\5\1\0\3\x0cnews.invalid\x01\xbb"
os.environ["CRITTER_ROUTE"] = "critter-t1"
port = start("tor")
for method, verdict, want, what in ((b"\2", b"\0", [b"\5\1\2", b"\1\x0acritter-t1\1x", REQUEST], "the filter signs in with the session's route, and only then asks"),
                                    (b"\2", b"\1", [b"\5\1\2", b"\1\x0acritter-t1\1x"], "a refused sign-in gives no connection, and nothing is tried without it"),
                                    (b"\xff", b"", [b"\5\1\2"], "nor does a Tor that takes no sign-in"),
                                    (b"\0", b"", [b"\5\1\2"], "nor one that would go on without it")):
    said.clear()
    tor_port, asked = listener(route_tor(method, verdict))
    f.TOR = ("127.0.0.1", tor_port)
    got = browse(port)
    time.sleep(0.2)
    check(said == want and len(asked) <= 1 and (got == (0, b"got hello") if len(want) == 3 else not got or got[0]), what)
del os.environ["CRITTER_ROUTE"]
said.clear()


def plain_tor(c):
    said.append(f.exactly(c, 3))
    c.sendall(b"\5\0")
    said.append(f.exactly(c, len(REQUEST)))
    c.sendall(b"\5\0\0\1" + bytes(6))
    echo(c)


f.TOR = ("127.0.0.1", listener(plain_tor)[0])
check(browse(start("tor")) == (0, b"got hello") and said == [b"\5\1\0", REQUEST], "without a route the filter says what it always said")


def slow_tor(c):
    f.exactly(c, 3)
    c.sendall(b"\5\0")
    f.exactly(c, len(REQUEST))
    c.sendall(b"\5\0\0\1" + bytes(6))
    time.sleep(1)
    c.sendall(b"late")


# A command-line tool sends one request and then only listens, for as long as the download takes.
f.IDLE, f.TOR = 0.3, ("127.0.0.1", listener(slow_tor)[0])
s = socket.create_connection(("127.0.0.1", start("tor")), 5)
s.settimeout(5)
s.sendall(b"\5\1\0")
s.recv(2)
s.sendall(REQUEST)
check(f.exactly(s, 10)[1] == 0 and s.recv(4) == b"late", "in Tor mode a connection is not cut while the client only listens")
os.environ["CRITTER_ROUTE"] = "critter-t1"
said.clear()
check(ask(start("open"), "localhost", site) == (0, b"got hello") and said == [], "in open mode a route changes nothing")
del os.environ["CRITTER_ROUTE"]
# More connections than it may have open: it waits for some to end, and is still there.
with socket.create_server(("127.0.0.1", 0)) as s:
    free = s.getsockname()[1]
p = subprocess.Popen(["/bin/bash", "-c", 'ulimit -n 32; exec "$0" "$@"', sys.executable, PATH, str(free), "open", "--short-list"], stdin=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True)
p.stdin.write(LIST); p.stdin.close()
for _ in range(50):
    try:
        held = [socket.create_connection(("127.0.0.1", free), 5)]
        break
    except OSError:
        time.sleep(.1)
held += [socket.create_connection(("127.0.0.1", free), 5) for _ in range(60)]
time.sleep(.5)
for s in held:
    s.close()
time.sleep(.5)
try:
    ok = ask(free, "localhost", site) == (0, b"got hello")
except OSError:
    ok = False
check(ok and p.poll() is None, "running out of open files does not end the filter")
p.kill(); p.wait()
r = subprocess.run([sys.executable, PATH, "0", "open"], input=LIST, capture_output=True, text=True, timeout=10)
check(r.returncode == 1 and "tracker list" in r.stderr, "a missing list stops it, so nothing goes out unfiltered")

# The proxy routes: a stand-in proxy with a login, a stand-in Tor that leads to it, and the real program with the login on descriptor 4.
USER, PASSWORD = b"owner-u7", b" p:a@s%s\\ "


class Proxy:
    """SOCKS5 with a login. Notes what it gets, and can be stopped and started again on its port."""
    def __init__(self):
        self.port, self.logins, self.requests, self.taken = 0, [], [], 0
        self.peers = []  # the port each connection came from, to tell a straight one from one through Tor
        # UDP: the relay's address as named to the client (None: no UDP offered), the sign-in connections, and what arrived.
        self.relay, self.open, self.packets = "127.0.0.1", [], []
        self.one, self.held, self.banned, self.refused = 0, ("", 0), set(), 0  # one: seconds that the login stays with the address that used it last (0: any address, any time)
        self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.udp.bind(("127.0.0.1", 0))
        threading.Thread(target=self.answer, daemon=True).start()
        self.start()

    def answer(self):
        while True:
            data, who = self.udp.recvfrom(65536)
            self.packets.append((data, who))
            self.udp.sendto(data + b"-answer", who)

    def start(self):
        s = socket.create_server(("127.0.0.1", self.port))
        s.settimeout(.05)
        self.port, self.stopping = s.getsockname()[1], False

        def run():
            with s:
                while not self.stopping:
                    try:
                        c = s.accept()[0]
                    except OSError:
                        continue
                    self.taken += 1
                    self.peers.append(c.getpeername()[1])
                    threading.Thread(target=self.talk, args=(c,), daemon=True).start()
        self.thread = threading.Thread(target=run, daemon=True)
        self.thread.start()

    def stop(self):
        self.stopping = True
        self.thread.join()

    def talk(self, c):
        with c:
            try:
                c.settimeout(5)
                f.exactly(c, f.exactly(c, 2)[1])
                c.sendall(b"\5\2")
                user = f.exactly(c, f.exactly(c, 2)[1])
                password = f.exactly(c, f.exactly(c, 1)[0])
                self.logins.append((user, password))
                if (user, password) != (USER, PASSWORD):
                    return c.sendall(b"\1\1")
                c.sendall(b"\1\0")
                _, command, _, kind = f.exactly(c, 4)
                host = f.exactly(c, f.exactly(c, 1)[0]).decode() if kind == 3 else socket.inet_ntoa(f.exactly(c, 4))
                mine = "Tor" if c.getpeername()[1] in via_tor else "straight"
                if host in self.banned or self.one and self.held[0] != mine and time.time() - self.held[1] < self.one:
                    self.refused += 1
                    return c.sendall(b"\5\2\0\1" + bytes(6))
                self.held = mine, float("inf") if command == 3 else time.time()
                if command == 3:
                    f.exactly(c, 2)
                    if self.relay is None:
                        return c.sendall(b"\5\7\0\1" + bytes(6))
                    self.open.append(c)
                    c.sendall(b"\5\0\0\1" + socket.inet_aton(self.relay) + self.udp.getsockname()[1].to_bytes(2, "big"))
                    c.settimeout(None)
                    while c.recv(100):
                        pass
                    self.held = mine, time.time()
                    return
                self.requests.append((kind, host, int.from_bytes(f.exactly(c, 2), "big")))
                c.sendall(b"\5\0\0\1" + bytes(6))
                echo(c)
            except OSError:
                pass


proxy = Proxy()
tors, refuse = [], [0]  # (sign-in name, address type, host, port) at the stand-in Tor; how many requests it still refuses
slow_first = [0]  # seconds the stand-in Tor waits before its next answer
via_tor = set()  # the ports the stand-in Tor reached the proxy from


def proxy_tor(c):
    try:
        c.settimeout(5)
        methods, name = f.exactly(c, f.exactly(c, 2)[1]), None
        c.sendall(b"\5" + methods[:1])
        if methods == b"\2":
            name = f.exactly(c, f.exactly(c, 2)[1]).decode()
            f.exactly(c, f.exactly(c, 1)[0])
            c.sendall(b"\1\0")
        kind = f.exactly(c, 4)[3]
        host = f.exactly(c, f.exactly(c, 1)[0]).decode() if kind == 3 else socket.inet_ntoa(f.exactly(c, 4))
        to = int.from_bytes(f.exactly(c, 2), "big")
        tors.append((name, kind, host, to))
        wait, slow_first[0] = slow_first[0], 0
        time.sleep(wait)
        if refuse[0]:
            refuse[0] -= 1
            return c.sendall(b"\5\1\0\1" + bytes(6))
        try:
            up = socket.create_connection(("127.0.0.1", to), 5)
        except OSError:
            return c.sendall(b"\5\5\0\1" + bytes(6))
        with up:
            via_tor.add(up.getsockname()[1])
            c.sendall(b"\5\0\0\1" + bytes(6))
            back = threading.Thread(target=f.pipe, args=(up, c), daemon=True)
            back.start()
            f.pipe(c, up)
            back.join()
    except OSError:
        pass


class Tor(Proxy):
    """The stand-in Tor, which can be stopped like the proxy."""
    def talk(self, c):
        with c:
            proxy_tor(c)


def free_port():
    with socket.create_server(("127.0.0.1", 0)) as s:
        return s.getsockname()[1]


T = tempfile.mkdtemp(prefix="critter-proxy-")
tor = Tor()
tor_port = tor.port
source = open(PATH).read()
COPY = T + "/browser-filter.py"
open(COPY, "w").write(source.replace("9050", str(tor_port)))
HURRIED = T + "/hurried.py"  # the same with a start check that gives up after a second
open(HURRIED, "w").write(source.replace("9050", str(tor_port)).replace('WAIT = {"proxy": 10, "tor-proxy": 25}', 'WAIT = {"proxy": 1, "tor-proxy": 1}'))
check('WAIT = {"proxy": 10, "tor-proxy": 25}' in source, "the start check ends before its caller stops waiting")
told = []  # everything the program said or showed to other programs
started = []
atexit.register(lambda: [p.kill() for p in started])  # also when the test itself breaks


def login_file(host="127.0.0.1", port=proxy.port, user=USER, password=PASSWORD, text=None):
    path = T + "/login"
    open(path, "wb").write(b"\n".join([host.encode(), str(port).encode(), user, password, b""]) if text is None else text)
    return path


def run(net, login, *flags, program=COPY):
    """Starts the program; returns it, its port and whether the port opened."""
    port = free_port()
    p = subprocess.Popen(["/bin/bash", "-c", 'exec 4<"$0"; exec "$@"', login, sys.executable, program, str(port), net, T + "/.", "--short-list", *flags],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env={**os.environ, "CRITTER_ROUTE": "critter-t2"})
    started.append(p)
    p.stdin.write(LIST.encode())
    p.stdin.close()
    p.stdin = None
    for _ in range(300):
        told.append(subprocess.run(["ps", "-Eww", "-o", "command=", "-p", str(p.pid)], capture_output=True).stdout)
        if p.poll() is not None:
            return p, port, False
        try:
            socket.create_connection(("127.0.0.1", port), 1).close()
            return p, port, True
        except OSError:
            time.sleep(.05)
    return p, port, False


def end(p):
    p.kill()
    out, err = p.communicate(timeout=10)
    told.extend((out, err))
    return err.decode()


def fails(net, login, *flags, message, what, program=COPY):
    p, _, opened = run(net, login, *flags, program=program)
    try:
        out, err = p.communicate(timeout=20)
    except subprocess.TimeoutExpired:
        end(p)
        return check(False, what + ": still running")
    told.extend((out, err))
    check(not opened and p.returncode == 1 and err.decode() == message + "\n", f"{what}: {p.returncode} {err.decode()[-300:]!r}")


def through(port, host="site.test", to=443, wait=5):
    try:
        return ask(port, host, to, wait=wait)
    except OSError:
        return None


p, port, opened = run("proxy", login_file(), "--local-proxy")
check(opened and proxy.logins == [(USER, PASSWORD)] and proxy.requests == [], "straight: it signs in once before its port opens, and asks for no website")
check(through(port) == (0, b"got hello") and proxy.requests == [(3, "site.test", 443)] and tors == [], f"straight: the page arrives, the proxy gets the name, Tor gets nothing: {proxy.requests} {tors}")
check(proxy.logins[-1] == (USER, b" p:a@s%s\\ "), "the proxy gets the password byte for byte")
check([through(port, to=n) for n in (80, 8080, 8443)] == [(0, b"got hello")] * 3, "all the web's ports pass")
count = proxy.taken
for host, to in (("site.test", 22), ("site.test", 25), ("TRACKER.test.", 443), ("Tracker.Test", 443)):
    check(through(port, host, to) == (2, b"") and proxy.taken == count, f"{host} port {to} is refused and nothing is sent on")
# Anything that went past the proxy would reach this listener on a web port.
direct = []
for web in (8443, 8080):
    try:
        watched = socket.create_server(("127.0.0.1", web))
    except OSError:
        continue
    watched.settimeout(.3)
    break
else:
    watched, web = None, 8443
    print("SKIP watching for a direct connection (ports 8443 and 8080 are taken)")
proxy.stop()
got = through(port, "127.0.0.1", web)
if watched:
    try:
        direct.append(watched.accept())
    except OSError:
        pass
    watched.close()
check(got and got[0] != 0 and tors == [] and direct == [], f"proxy gone in mid-session: an error, and nothing goes another way: {got} {tors} {direct}")
proxy.start()
check(through(port) == (0, b"got hello"), "proxy back: the next request works")
end(p)

for host, kind in (("proxy.test", 3), ("127.0.0.1", 1)):
    tors.clear(), proxy.requests.clear()
    p, port, opened = run("tor-proxy", login_file(host), "--local-proxy")
    got = through(port)
    check(opened and got == (0, b"got hello") and tors == [("critter-t2", kind, host, proxy.port)] * 2 and proxy.requests == [(3, "site.test", 443)],
          f"through Tor to {host}: Tor gets only the proxy, under the session's name, the proxy gets the site's name: {got} {tors} {proxy.requests}")
    check(through(port, to=22) == (2, b"") and through(port, "tracker.test") == (2, b"") and len(tors) == 2, "through Tor the same refusals, and Tor hears nothing")
    if host == "proxy.test":
        proxy.stop()
        got = through(port)
        check(got and got[0] != 0 and {t[2:] for t in tors} == {(host, proxy.port)}, f"proxy gone behind Tor: an error, and Tor is asked for nothing else: {got}")
        proxy.start()
        check(through(port) == (0, b"got hello"), "and it works again when the proxy is back")
    end(p)

tors.clear()
refuse[0] = 2
p, port, opened = run("tor-proxy", login_file("proxy.test"))
got = through(port)
check(opened and got == (0, b"got hello") and [t[0] for t in tors] == ["critter-t2", "critter-t2.1", "critter-t2.2", "critter-t2.2"], f"Tor refusing twice: the route that worked is kept: {got} {tors}")
end(p)

REFUSED, SILENT = "The proxy refused the login. Press K in critter to enter it again.", "The proxy did not answer."
NO_TOR = "The proxy could not be reached through Tor. It may not accept connections from Tor."
DAMAGED, HOME_NET = "The saved proxy login is damaged. Press K in critter to enter it again.", "The proxy's address is on this Mac or a home network."
fails("proxy", login_file(password=b"wrong-pw"), "--local-proxy", message=REFUSED, what="a wrong login")
tors.clear()
fails("tor-proxy", login_file(password=b"wrong-pw"), "--local-proxy", message=REFUSED, what="a wrong login through Tor")
check(len(tors) == 1, "a refused login is not tried again")
gone = free_port()
fails("proxy", login_file(port=gone), "--local-proxy", message=SILENT, what="no proxy")
fails("tor-proxy", login_file(port=gone), "--local-proxy", message=NO_TOR, what="no proxy behind Tor")
tors.clear()
refuse[0] = 3
fails("tor-proxy", login_file("proxy.test"), message=NO_TOR, what="Tor refusing three times")
check([t[0] for t in tors] == ["critter-t2", "critter-t2.1", "critter-t2.2"], f"each try under a name of its own: {tors}")
mute = socket.create_server(("127.0.0.1", 0))  # takes connections and never says a word
fails("proxy", login_file(port=mute.getsockname()[1]), "--local-proxy", message=SILENT, what="a proxy that says nothing", program=HURRIED)
fails("tor-proxy", login_file(port=mute.getsockname()[1]), "--local-proxy", message=NO_TOR, what="and one behind Tor", program=HURRIED)
mute.close()
for text, what in ((b"", "an empty file"), (b"proxy.test\n1080\n", "a file of two lines"), (b"proxy.test\n99999\nu\np\n", "a port out of range"),
                   (b"proxy.test\n1080\nu\np\r\n", "a line ending from Windows"), (b"proxy.test\n1080\nu\n\n", "no password")):
    for net in ("proxy", "tor-proxy"):
        fails(net, login_file(text=text), message=DAMAGED, what=f"{what} ({net})")
tors.clear()
count = proxy.taken
for host in ("192.168.1.5", "127.0.0.1"):
    fails("proxy", login_file(host), message=HOME_NET, what=f"{host} without --local-proxy")
    fails("tor-proxy", login_file(host), message=HOME_NET, what=f"{host} through Tor without --local-proxy")
fails("proxy", login_file("localhost"), message=HOME_NET, what="a name that turns out to be this Mac")
check(tors == [] and proxy.taken == count, f"and nothing was contacted: {tors}")
for net in ("tor2", "Proxy", ""):
    fails(net, login_file(), message=f"unknown route: {net}", what=f"route {net!r}")
other = listener(echo)
check(through(start("tor2"), "localhost", other[0]) != (0, b"got hello") and other[1] == [], "a route that serve does not know never connects")


# UDP: SOCKS5 command 3, on the proxy routes only.
def associate(port, wait=5):
    """Asks the filter for UDP; returns the connection that holds it, the reply code, and the address it names."""
    s = socket.create_connection(("127.0.0.1", port), 5)
    s.settimeout(wait)
    s.sendall(b"\5\1\0")
    f.exactly(s, 2)
    s.sendall(b"\5\3\0\1" + bytes(6))
    r = f.exactly(s, 10)
    return s, r[1], (socket.inet_ntoa(r[4:8]), int.from_bytes(r[8:], "big"))


def packet(host, to, data=b"query", kind=1, frag=0):
    address = bytes([len(host)]) + host.encode() if kind == 3 else socket.inet_pton(socket.AF_INET6 if kind == 4 else socket.AF_INET, host)
    return bytes([0, 0, frag, kind]) + address + to.to_bytes(2, "big") + data


def client():
    u = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    u.settimeout(2)
    return u


def arrived(u, port, p):
    """Sends a packet to the filter; true if its answer comes back, and is the next thing that does."""
    u.sendto(p, ("127.0.0.1", port))
    try:
        return u.recv(65536) == p + b"-answer"
    except OSError:
        return False


def dropped(u, port, p, through_u=None):
    """True if the packet never reaches the relay: a good one sent after it does."""
    u.sendto(p, ("127.0.0.1", port))
    return arrived(through_u or u, port, packet("9.9.9.9", 53)) and all(got != p for got, _ in proxy.packets)


def again(port):
    """A new association, once the filter has noticed that the last one ended."""
    for _ in range(40):
        s, code, _ = associate(port)
        if code != 1:
            break
        s.close()
        time.sleep(.05)
    return s, code


def silence(u, port, p):
    before = len(proxy.packets)
    u.sendto(p, ("127.0.0.1", port))
    time.sleep(.3)
    return len(proxy.packets) == before


def straight():
    return [n for n in proxy.peers if n not in via_tor]


SPY, LOOKED = T + "/spy.py", T + "/looked"  # the program, noting every name it looks up
spied = source.replace("9050", str(tor_port)).replace("def main():", f"""real = socket.getaddrinfo
socket.getaddrinfo = lambda h, *a, **k: (open({LOOKED!r}, "a").write(str(h) + "\\n"), real(h, *a, **k))[1]


def main():""")
open(SPY, "w").write(spied)

for net in ("proxy", "tor-proxy"):
    proxy.packets.clear(), proxy.peers.clear(), via_tor.clear(), tors.clear()
    p, port, opened = run(net, login_file(), "--local-proxy")
    check(opened and through(port) == (0, b"got hello"), f"{net}: started")
    if net == "tor-proxy":
        check(straight() == [] and len(proxy.peers) == 2, f"{net}: nothing straight from the start of the filter until UDP is asked for: {straight()}")
    u, second = client(), client()
    second.sendto(packet("9.9.9.9", 53, b"early"), ("127.0.0.1", port))
    proxy.peers.clear(), tors.clear()
    one, code, where = associate(port)
    check(code == 0 and where == ("127.0.0.1", port), f"{net}: UDP is offered on the filter's own port: {code} {where}")
    check(len(straight()) == 1 and len(proxy.peers) == 1 and tors == [], f"{net}: the UDP sign-in goes straight, Tor gets nothing: {proxy.peers} {tors}")
    check(arrived(u, port, packet("9.9.9.9", 53)) and [g for g, _ in proxy.packets] == [packet("9.9.9.9", 53)],
          f"{net}: a packet arrives, its answer comes back, and one sent before is gone: {proxy.packets}")
    if net == "tor-proxy":
        check(through(port) == (0, b"got hello") and len(tors) == 1 and len(straight()) == 1, f"{net}: while UDP is open a page still comes through Tor: {tors}")
    check(all(arrived(u, port, packet("8.8.8.8", n)) for n in (1, 2, 3, 1)), f"{net}: three ports on a host pass")
    check(dropped(u, port, packet("8.8.8.8", 4)), f"{net}: a fourth port is dropped")
    check(arrived(u, port, packet("1.1.1.1", 4)), f"{net}: other hosts still pass")
    # Whatever a name or another way of writing could lead to, none of it leaves.
    others = ([packet(h, 100 + n, kind=3) for n, h in enumerate(("9.9.9.9", "9.9.9.009", "09.9.9.9", "0x9.9.9.9", "151587081", "site.test", "1.2.3.4.nip.io"))]
              + [packet(f"{n}.1.2.3.4.nip.io", 200 + n, kind=3) for n in range(20)] + [packet(h, 300, kind=4) for h in ("::1", "::ffff:9.9.9.9", "2606:4700::1111")])
    for x in others:
        u.sendto(x, ("127.0.0.1", port))
    check(arrived(u, port, packet("9.9.9.9", 53)) and not any(got in others for got, _ in proxy.packets), f"{net}: no packet to a name or an IPv6 address leaves")
    whole = packet("9.9.9.9", 53)
    for bad_one, what in ((packet("9.9.9.9", 53, frag=1), "a fragment"), (b"\0\1" + whole[2:], "a reserved byte that is not 0"), (whole[:7], "half an address"),
                          (whole[:9], "half a port"), (b"\0\0\0", "three bytes"), (b"", "an empty packet"), (b"\0\0\0\7" + bytes(8), "an unknown address type")):
        check(dropped(u, port, bad_one), f"{net}: {what} is dropped")
    check(silence(second, port, packet("9.9.9.9", 53, b"second")) and arrived(u, port, packet("9.9.9.9", 53)), f"{net}: a second local port is dropped")
    client().sendto(b"stranger", proxy.packets[-1][1])
    time.sleep(.2)
    check(arrived(u, port, packet("9.9.9.9", 53, b"next")), f"{net}: an answer that does not come from the relay is dropped")
    two, code, _ = associate(port)
    check(code == 1 and arrived(u, port, packet("9.9.9.9", 53)), f"{net}: a second request while one is open: {code}, and the first goes on")
    two.close(), one.close()
    one, code = again(port)
    u = client()
    check(code == 0 and arrived(u, port, packet("9.9.9.9", 53)), f"{net}: after the first closes it works")
    check(dropped(u, port, packet("8.8.8.8", 4)), f"{net}: the three ports are counted for the life of the filter")
    if net == "tor-proxy":
        tor.stop()
        count, got = proxy.taken, through(port)
        check(got and got[0] != 0 and proxy.taken == count and arrived(u, port, packet("9.9.9.9", 53)), f"{net}: Tor gone: the page fails, nothing new reaches the proxy, UDP goes on: {got}")
        tor.start()
    proxy.open[-1].shutdown(socket.SHUT_RDWR)
    time.sleep(.3)
    check(silence(u, port, packet("9.9.9.9", 53)) and one.recv(1) == b"", f"{net}: the proxy closes the sign-in connection: no packet leaves any more")

    u = client()
    for proxy.relay, want, what in (("192.0.2.9", 5, "a relay at another address"), (None, 5, "a proxy that offers no UDP")):
        one, code = again(port)
        check(code == want and silence(u, port, packet("9.9.9.9", 53)), f"{net}: {what}: {code}, and no packet is sent")
        proxy.relay = "0.0.0.0"
        one, code, _ = associate(port)  # at once: a refusal leaves the filter ready
        u = client()
        check(code == 0 and arrived(u, port, packet("9.9.9.9", 53)), f"{net}: the next request works, with the relay 0.0.0.0 as the proxy's address: {code}")
        one.close()
    proxy.relay = "127.0.0.1"
    proxy.stop()
    one, code = again(port)
    proxy.start()
    check(code == 4, f"{net}: proxy gone: {code}")
    one, code, _ = associate(port)
    check(code == 0, f"{net}: and the next request works: {code}")
    end(p)

    p, port, opened = run(net, login_file(), "--local-proxy")
    one, code, _ = associate(port)
    u = client()
    hosts = ["9.9.9.9"] + [f"10.0.{n // 250}.{n % 250 + 1}" for n in range(256)]
    check(all(arrived(u, port, packet(h, 53)) for h in hosts[:256]), f"{net}: 256 hosts pass")
    check(dropped(u, port, packet(hosts[256], 53)) and arrived(u, port, packet(hosts[1], 54)), f"{net}: a 257th is dropped, and those counted go on")
    one.close()
    one, code = again(port)
    u = client()
    check(code == 0 and dropped(u, port, packet(hosts[256], 53)) and arrived(u, port, packet(hosts[255], 53)), f"{net}: also in a new association: no host is ever forgotten")
    one.close()
    end(p)

    # Local programs that send without a pause: the request is still answered, and its place is free once its program has left.
    p, port, opened = run(net, login_file(), "--local-proxy")
    flood = "import socket,sys\ns = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)\nwhile True:\n    s.sendto(b'x', ('127.0.0.1', int(sys.argv[1])))"
    senders, codes = [], []
    try:
        senders += [subprocess.Popen([sys.executable, "-c", flood, str(port)], stderr=subprocess.DEVNULL) for _ in range(4)]
        started.extend(senders)
        time.sleep(.5)
        for _ in range(2):
            try:
                one, code = again(port)
                codes.append(code)
                one.close()
            except OSError:
                codes.append(None)
    finally:
        for x in senders:
            x.kill(), x.wait()
    check(codes == [0, 0], f"{net}: answered in a flood, and again after its program left: {codes}")
    end(p)

    if os.path.exists(LOOKED):
        os.remove(LOOKED)
    p, port, opened = run(net, login_file("localhost"), "--local-proxy", program=SPY)
    one, code, _ = associate(port)
    u = client()
    ok = through(port, "news.invalid") == (0, b"got hello") and code == 0 and dropped(u, port, packet("site.invalid", 53, kind=3))
    end(p)
    names_seen = set(open(LOOKED).read().split())
    check(ok and names_seen - {"127.0.0.1"} == {"localhost"}, f"{net}: the only name ever looked up is the proxy's own: {names_seen}")

    with client() as held:
        held.bind(("127.0.0.1", 0))
        taken = held.getsockname()[1]
        p = subprocess.run(["/bin/bash", "-c", 'exec 4<"$0"; exec "$@"', login_file(), sys.executable, COPY, str(taken), net, T + "/.", "--short-list", "--local-proxy"],
                           input=LIST.encode(), capture_output=True, timeout=10)
    told.extend((p.stdout, p.stderr))
    check(p.returncode == 1 and b"in use" in p.stderr, f"{net}: the UDP port is taken: the filter ends with an error")

tors.clear()
for net, want in (("tor", 7), ("open", 2), ("tor2", 2)):
    f.TOR = ("127.0.0.1", tor_port)
    count = proxy.taken
    one, code, _ = associate(start(net))
    time.sleep(.2)
    check(code == want and tors == [] and proxy.taken == count, f"{net}: UDP is refused with {code}, and nothing is contacted: {tors}")

said_all = b"".join(told)
check(not any(x in said_all for x in (USER, PASSWORD, b"wrong-pw", b"proxy.test")), "the login is in no output and not in what ps shows")

# A dead connection has the same limit on the proxy routes as on the open one.
f.IDLE, f.LOCAL = 0.3, True
slow = listener(lambda c: (f.exactly(c, 3), c.sendall(b"\5\2"), f.exactly(c, 3 + len(USER) + len(PASSWORD)), c.sendall(b"\1\0"),
                           f.exactly(c, len(REQUEST)), c.sendall(b"\5\0\0\1" + bytes(6)), time.sleep(1), c.sendall(b"late")))[0]
s = socket.create_connection(("127.0.0.1", start("proxy", ("127.0.0.1", slow, USER, PASSWORD))), 5)
s.settimeout(5)
s.sendall(b"\5\1\0")
s.recv(2)
s.sendall(b"\5\1\0\3\x0cnews.invalid\x01\xbb")
check(f.exactly(s, 10)[1] == 0 and s.recv(4) == b"", "a proxy connection that hangs is cut")


# Dead means silent both ways: traffic in one direction keeps the other open. Each peer closes as soon as it sees a half-close.
PIECE = b"x" * 1000


# The owner's proxy takes one address at a time. With Tor on UDP comes from another one than the web, so each has to wait for the other.
proxy.one = 3
p, port, opened = run("tor-proxy", login_file(), "--local-proxy")
one, code = again(port)
one.close()
time.sleep(.2)
count, began, got = proxy.refused, time.time(), through(port, wait=40)
check(code == 0 and got == (0, b"got hello") and proxy.refused > count and time.time() - began < 9, f"after UDP a page waits until the proxy takes Tor's address again: {got} {time.time() - began:.1f} s")
count, began = proxy.refused, time.time()
one, code, _ = associate(port, 20)
check(code == 0 and proxy.refused > count and time.time() - began < 9, f"after a page UDP waits in the same way: {code} {time.time() - began:.1f} s")
one.close()
time.sleep(.2)
# UDP task after task, each before the proxy lets go: the page must get its turn.
page, busy = [], threading.Event()
def tasks():
    while not busy.is_set():
        try:
            s, _, _ = associate(port, 40)
        except OSError:  # the filter has ended
            return
        time.sleep(.3)
        s.close()
worker = threading.Thread(target=tasks, daemon=True)
worker.start()
time.sleep(.5)
began, got = time.time(), through(port, wait=40)
busy.set()
check(got == (0, b"got hello") and time.time() - began < 15, f"a page gets its turn between UDP tasks: {got} {time.time() - began:.1f} s")
# A program that is gone does not hold up the next one.
worker.join(30)
proxy.one = 5
through(port, wait=40)
gone = socket.create_connection(("127.0.0.1", port), 5)
gone.sendall(b"\5\1\0")
f.exactly(gone, 2)
gone.sendall(b"\5\3\0\1" + bytes(6))
time.sleep(.5)
gone.close()
time.sleep(1.5)
one, code, _ = associate(port, 20)
check(code == 0, f"a UDP request whose program has ended gives up its place: {code}")
one.close()
end(p)
# Pages that never let go of the login.
SHORT = T + "/short-patience.py"
open(SHORT, "w").write(open(COPY).read().replace("PATIENCE = 30, 45", "PATIENCE = 30, 3"))
proxy.one = 60
p, port, opened = run("tor-proxy", login_file(), "--local-proxy", program=SHORT)
proxy.held = "Tor", time.time()
one, code, _ = associate(port, 20)
check(code == 6, f"a proxy that is still busy with pages has a code of its own: {code}")
one.close()
end(p)
proxy.one, proxy.banned = 0, {"banned.test"}
p, port, opened = run("tor-proxy", login_file(), "--local-proxy")
count, began, got = proxy.refused, time.time(), through(port, "banned.test")
check(got and got[0] == 2 and proxy.refused == count + 1 and time.time() - began < 2, f"a site that the proxy never opens is refused at once: {got}")
end(p)
proxy.banned = set()


def half_closed(c, wait):
    """Waits; true if the filter has half-closed in that time."""
    end = time.monotonic() + wait
    while (left := end - time.monotonic()) > 0:
        if select.select([c], [], [], left)[0] and not c.recv(4096, socket.MSG_PEEK):
            return True
    return False


def download(c):  # the client only listens
    f.exactly(c, 3)
    for _ in range(20):
        if half_closed(c, .1):
            return
        c.sendall(PIECE)


def upload(c):  # silent until it has everything
    got = 0
    while got < 20 * len(PIECE):
        more = c.recv(4096)
        if not more:
            return
        got += len(more)
    c.sendall(b"done")


def silent(c):
    f.exactly(c, 3)
    c.sendall(b"hi")
    c.settimeout(5)
    while c.recv(4096):
        pass


def beyond(net, peer):
    """A connection on that route to the peer, ready for data."""
    def reply(c):
        try:
            if net == "tor-proxy":
                f.exactly(c, 3), c.sendall(b"\5\0"), f.exactly(c, 10), c.sendall(b"\5\0\0\1" + bytes(6))
            if net != "open":
                f.exactly(c, 3), c.sendall(b"\5\2"), f.exactly(c, 3 + len(USER) + len(PASSWORD)), c.sendall(b"\1\0")
                f.exactly(c, len(REQUEST)), c.sendall(b"\5\0\0\1" + bytes(6))
            peer(c)
        except OSError:
            pass
    there = listener(reply)[0]
    f.TOR = ("127.0.0.1", there)
    s = socket.create_connection(("127.0.0.1", start(net, ("127.0.0.1", there, USER, PASSWORD) if net != "open" else None)), 5)
    s.settimeout(5)
    s.sendall(b"\5\1\0")
    s.recv(2)
    s.sendall(b"\5\1\0\3\x09localhost" + there.to_bytes(2, "big") if net == "open" else REQUEST)
    assert f.exactly(s, 10)[1] == 0
    return s


def all_of(s):
    data = b""
    try:
        while more := s.recv(65536):
            data += more
    except OSError:
        pass
    return data


f.IDLE = 0.5
for net in ("proxy", "tor-proxy", "open"):
    s = beyond(net, download)
    s.sendall(b"get")
    got = all_of(s)
    check(got == 20 * PIECE, f"{net}: a download longer than the limit arrives whole while the client only listens: {len(got)}")
    s = beyond(net, upload)
    try:
        for _ in range(20):
            s.sendall(PIECE)
            time.sleep(.1)
    except OSError:
        pass
    got = all_of(s)
    check(got == b"done", f"{net}: the answer to an upload longer than the limit arrives: {got!r}")
    s, since = beyond(net, silent), time.monotonic()
    s.sendall(b"get")
    got = all_of(s)
    check(got == b"hi" and time.monotonic() - since < 2, f"{net}: silent both ways, it still ends: {got!r}")
shutil.rmtree(T)

# scripts/tor-browser itself, on other ports, with a stand-in browser that needs a second to start and answers with its limit of open files.
STAND_IN = r"""
#include <arpa/inet.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/resource.h>
#include <unistd.h>
int main(int c, char **v) { fputs("browser: a\nbrowser: b\nbrowser: c\nbrowser: d\n", stderr); sleep(1); int s = socket(AF_INET, SOCK_STREAM, 0); struct sockaddr_in a = {0}; struct rlimit r; char b[32];
  int y = 1; setsockopt(s, SOL_SOCKET, SO_REUSEADDR, &y, sizeof y); a.sin_family = AF_INET; a.sin_port = htons(atoi(v[4])); a.sin_addr.s_addr = htonl(INADDR_LOOPBACK); getrlimit(RLIMIT_NOFILE, &r); snprintf(b, 32, "%llu", r.rlim_cur);
  if (bind(s, (void *)&a, sizeof a) || listen(s, 5)) return 1; for (;;) { int k = accept(s, 0, 0); write(k, b, strlen(b)); close(k); } }"""
KIT = os.path.realpath(f"{HERE}/..")
signal.signal(signal.SIGINT, signal.default_int_handler)  # ignored when this test runs in the background, and the scripts would inherit that
if not os.path.exists(KIT + "/scripts/tor-browser") or not shutil.which("cc"):
    print("SKIP the start of the browser")
else:
    T = os.path.realpath(tempfile.mkdtemp(prefix="critter-browser-"))
    try:
        os.makedirs(T + "/kit/scripts"); os.makedirs(T + "/home/Library/Application Support/critter/browser"); tb = T + "/kit/scripts/tor-browser"
        for n in ["browser-filter.py", *(n for n in os.listdir(KIT + "/scripts") if n.startswith("browser") and n.endswith(".sb"))]:
            shutil.copy(f"{KIT}/scripts/{n}", T + "/kit/scripts")
        shutil.copytree(KIT + "/scripts/trackers", T + "/kit/scripts/trackers")
        text = open(KIT + "/scripts/tor-browser").read()
        open(tb, "w").write(text.replace("PORT=9223; FPORT=9225", "PORT=19223; FPORT=19225")); os.chmod(tb, 0o755)
        version = re.search(r"^VERSION=(.*)", text, re.M)[1]
        subprocess.run(["cc", "-w", "-x", "c", "-o", f"{T}/home/Library/Application Support/critter/browser/obscura-{version}", "-"], input=STAND_IN, text=True, check=True)
        env = {**os.environ, "HOME": T + "/home"}

        def busy():
            return [p for p in (19223, 19225) if subprocess.run(["lsof", "-nP", f"-iTCP:{p}", "-sTCP:LISTEN"], capture_output=True).stdout]

        def left():
            return subprocess.run(["pgrep", "-f", T], capture_output=True).stdout or busy()

        def run(*a, **k):
            return subprocess.Popen(["/bin/bash", "-c", 'ulimit -Sn 256; "$@"; echo went on', "x", tb, *a, T + "/s", "--open"], env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
        for wait in (0.15, 0.6):  # before the filter answers, and after
            p = run("start"); time.sleep(wait); os.killpg(p.pid, signal.SIGINT); out = p.communicate(timeout=20)[0]; time.sleep(1.2)
            check(not left() and "went on" not in out, f"Ctrl-C {wait} s after the start of the browser leaves nothing running, and ends its caller")
        # The worst moments: as a command ends well before the first program starts; then while one is still starting, so ps does not show its name, and its number is not noted yet.
        for line, press in (('mkdir -p "$SCRATCH" && mkdir "$D" || exit 1', '/bin/sh -c "kill -INT $$"'), ("filter=$!", "kill -INT $$"), ("browser=$!", "kill -INT $$")):
            good = open(tb).read(); assert good.count(f"    {line}\n") == good.count("\nours() {\n") == 1
            open(tb, "w").write(good.replace(f"    {line}\n", f"    {press}; {line}\n").replace("\nours() {\n", "\nours() {\n  return\n")); run("start").communicate(timeout=20); time.sleep(1.2)
            check(not left(), f"nor does Ctrl-C right before {line}"); open(tb, "w").write(good)
        out, err = run("start").communicate(timeout=20)
        check("http://127.0.0.1:19223/mcp" in out and busy() == [19223, 19225], "the next start works" + err)
        s = socket.create_connection(("127.0.0.1", 19223), 5)
        check(int(s.recv(32)) >= 4096, "with room for many connections"); s.close()
        run("stop").communicate(timeout=20)
        check(not busy() and not os.path.exists(T + "/s/browser-open"), "and stop ends both")

        # The proxy routes: the real filter in scripts/browser-proxy.sb, against the stand-ins above. Ports of its own, and a stand-in for 9050.
        PORT, FPORT = free_port(), free_port()
        assert "PORT=9222; FPORT=9224" in text and "9050" in text
        open(tb, "w").write(text.replace("PORT=9222; FPORT=9224", f"PORT={PORT}; FPORT={FPORT}").replace("9050", str(tor_port)))
        fp = T + "/kit/scripts/browser-filter.py"
        source = open(fp).read()
        open(fp, "w").write(source.replace("9050", str(tor_port)))
        login, D = T + "/home/Library/Application Support/critter/proxy-login", T + "/s/browser"
        env = {k: v for k, v in env.items() if k not in ("CRITTER_ROUTE", "CRITTER_TEST_LOCAL_PROXY")}
        local = {**env, "CRITTER_ROUTE": "critter-t3", "CRITTER_TEST_LOCAL_PROXY": "1"}
        proxy.relay = "127.0.0.1"
        said = []

        def save(host="127.0.0.1", port=None, password=PASSWORD, text=None):
            open(login, "wb").write(b"\n".join([host.encode(), str(port or proxy.port).encode(), USER, password, b""]) if text is None else text)

        def tool(*a, env=local, timeout=130):
            r = subprocess.run([tb, *a[:1], T + "/s", *a[1:]], env=env, capture_output=True, text=True, timeout=timeout)
            said.append(r.stdout + r.stderr)
            return r

        def gone():
            udp_held = subprocess.run(["lsof", "-nP", f"-iUDP:{FPORT}"], capture_output=True).stdout
            return not (subprocess.run(["pgrep", "-f", T], capture_output=True).stdout or udp_held
                        or any(subprocess.run(["lsof", "-nP", f"-iTCP:{p}", "-sTCP:LISTEN"], capture_output=True).stdout for p in (PORT, FPORT)))

        def pid(mark):
            return subprocess.run(["pgrep", "-f", mark], capture_output=True, text=True).stdout.split()

        for net, host in (("proxy", "127.0.0.1"), ("proxy", "localhost"), ("tor-proxy", "127.0.0.1"), ("tor-proxy", "localhost")):
            what = f"{net} to {host}"
            save(host)
            tors.clear(), proxy.requests.clear(), proxy.packets.clear()
            r = tool("start", "--" + net)
            check(r.returncode == 0 and r.stdout == f"http://127.0.0.1:{PORT}/mcp\n", f"{what}: starts: {r.returncode} {r.stderr[-400:]!r}")
            got = through(FPORT)
            check(got == (0, b"got hello") and proxy.requests == [(3, "site.test", 443)] and bool(tors) == (net == "tor-proxy"), f"{what}: a page arrives by that route: {got} {tors}")
            try:
                one, code, _ = associate(FPORT)
                u = client()
                check(code == 0 and arrived(u, FPORT, packet("9.9.9.9", 53)), f"{what}: a UDP packet and its answer pass, inside the sandbox: {code}")
                one.close()
            except OSError as e:
                check(False, f"{what}: a UDP packet and its answer pass, inside the sandbox: {e}")
            browser, filt = pid(f"{T}/home/.*/obscura-"), pid(f"{T}/kit/scripts/browser-filter.py {FPORT} {net} ")
            held = [subprocess.run(["lsof", "-p", p], capture_output=True, text=True).stdout for p in browser]
            seen = [subprocess.run(["ps", "-Eww", "-o", "command=", "-p", p], capture_output=True, text=True).stdout for p in browser]
            check(len(browser) == len(filt) == 1 and "obscura" in held[0] and "proxy-login" not in held[0] and "CRITTER_TEST_LOCAL_PROXY" not in seen[0],
                  f"{what}: the browser holds neither the login nor the test switch")
            said.extend(subprocess.run(["ps", "-ww", "-o", "command=", "-p", p], capture_output=True, text=True).stdout for p in browser + filt)
            said.append(open(D + ".log").read() if os.path.exists(D + ".log") else "")
            tool("stop")
            check(gone() and not os.path.exists(D) and not os.path.exists(D + ".log"), f"{what}: stop ends both and leaves nothing")

        def refused(net, message, what, env=local):
            tors.clear()
            since = time.monotonic()
            r = tool("start", "--" + net, env=env)
            check(r.returncode == 1 and r.stdout == "" and message in r.stderr and gone(), f"{net}, {what}: {r.returncode} {r.stderr[-400:]!r}")
            return time.monotonic() - since

        NONE = "No proxy login is saved. Press K in critter."
        for net, silent in (("proxy", SILENT), ("tor-proxy", NO_TOR)):
            os.remove(login) if os.path.exists(login) else None
            refused(net, NONE + "\n", "no login")
            for text_, what in ((b"", "an empty file"), (b"127.0.0.1\n", "one line"), (b"127.0.0.1\nsecret-word\nu\np\n", "a port that is no number"),
                                (b"127.0.0.1\n99999\nu\np\n", "a port out of range"), (b"127.0.0.1\n1080\nu\n", "no password line")):
                save(text=text_)
                refused(net, DAMAGED + "\n", what)
            save(password=b"wrong-pw")
            took = refused(net, REFUSED, "a wrong password")
            check(took < 10, f"{net}: it ends as soon as the filter has: {took:.1f} s")
            save(port=free_port())
            refused(net, silent, "no proxy")
            save()
            refused(net, HOME_NET, "without the test switch a proxy on this Mac", env={**local, "CRITTER_TEST_LOCAL_PROXY": ""})
        # This Mac's own name leads to its network address: the filter must look it up inside its sandbox to refuse it. Nothing is contacted.
        try:
            socket.getaddrinfo(socket.gethostname(), 80, socket.AF_INET)
            save(socket.gethostname())
            refused("proxy", HOME_NET, "a host name is looked up in the sandbox", env={**local, "CRITTER_TEST_LOCAL_PROXY": ""})
        except socket.gaierror:
            print("SKIP a host name in the sandbox (this Mac's own name does not resolve)")
        check(not any("secret-word" in x for x in said), "a damaged login is not repeated")
        count = proxy.taken
        refused("tor-proxy", "CRITTER_ROUTE", "no route name for Tor", env={k: v for k, v in local.items() if k != "CRITTER_ROUTE"})
        check(tors == [] and proxy.taken == count, "and nothing is contacted")

        # Just inside the 25 s that each try of the start check gets: the first answer through Tor takes 23 s, and no second try is needed.
        save()
        tors.clear()
        slow_first[0] = 23
        r = tool("start", "--tor-proxy")
        check(r.returncode == 0 and len(tors) == 1, f"tor-proxy: a slow Tor is waited for: {r.returncode} {len(tors)} {r.stderr[-400:]!r}")
        tool("stop")

        # A filter that hangs, as in a look-up that never ends, has not said why.
        good, runs = open(tb).read(), open(fp).read()
        assert "TRIES=120;" in good and "TRIES=360;" in good
        open(tb, "w").write(good.replace("TRIES=120;", "TRIES=8;").replace("TRIES=360;", "TRIES=8;"))
        open(fp, "w").write("import time\ntime.sleep(600)\n")
        for net, silent in (("proxy", "The proxy did not answer."), ("tor-proxy", "The proxy could not be reached through Tor.")):
            refused(net, "The browser did not start: " + silent + "\n", "a filter that hangs")
        open(tb, "w").write(good), open(fp, "w").write(runs)

        mute = socket.create_server(("127.0.0.1", 0))  # the filter is still in its start check when Ctrl-C comes
        for net in ("proxy", "tor-proxy"):
            save(port=mute.getsockname()[1])
            p = subprocess.Popen(["/bin/bash", "-c", '"$@"; echo went on', "x", tb, "start", T + "/s", "--" + net], env=local, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, start_new_session=True)
            time.sleep(1.5); running = pid(f"{T}/kit/scripts/browser-filter.py {FPORT} {net} ")
            if p.poll() is None:
                os.killpg(p.pid, signal.SIGINT)
            out = p.communicate(timeout=20)[0]; time.sleep(1.2)
            check(running and gone() and "went on" not in out, f"{net}: Ctrl-C during the start check leaves nothing running")
        mute.close()
        said_all = "".join(said)
        check(not any(x in said_all for x in (USER.decode(), PASSWORD.decode(), "wrong-pw")), "the login is in no output, log or argument")
    finally:
        for pid in subprocess.run(["pgrep", "-f", T], capture_output=True, text=True).stdout.split():
            os.kill(int(pid), signal.SIGKILL)
        shutil.rmtree(T, ignore_errors=True)
print("FAILED" if bad else "all passed")
sys.exit(bool(bad))
