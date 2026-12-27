"""The browser's only way out, and in a routed session the tools' too (scripts/agent.sh): a SOCKS5 relay that refuses trackers. scripts/tor-browser starts it, sandboxed.
    browser-filter.py <port> open|tor|proxy|tor-proxy <folder>/. [--short-list] [--local-proxy] < <hosts file> 4< <login file>
The list comes in on stdin, as the sandbox keeps this program out of the home folder. In Tor mode every name goes to Tor unresolved,
and with CRITTER_ROUTE set (scripts/agent.sh) it signs in to Tor under that name, which gives the session a route of its own.
The proxy routes lead through the owner's SOCKS5 proxy, straight or through Tor first. Its login is read from descriptor 4 (address,
port, user name and password, one a line), and names go to it unresolved.
On the proxy routes it also passes UDP (SOCKS5 command 3) on 127.0.0.1:<port>, always straight to the proxy, as Tor carries none."""
import ipaddress
import os
import re
import selectors
import signal
import socket
import sys
import threading
import time

TOR = ("127.0.0.1", 9050)
IDLE = 600  # seconds, open mode and the proxy routes: a site that hangs must not hold its threads for good
ROUTES = ("open", "tor", "proxy", "tor-proxy")
WEB_PORTS = {80, 443, 8080, 8443}  # all a proxy route passes, so that no port sweep goes out in the owner's name
WAIT = {"proxy": 10, "tor-proxy": 25}  # seconds for each try of the start check: it must say why before scripts/tor-browser gives up
LOCAL = False  # --local-proxy, for tests
UDP = None  # the filter's own UDP port, opened at the start on the proxy routes so that no other program can take it
ONE = threading.Lock()  # held by the one UDP association
PORTS = {}  # the UDP ports used on each address, for the life of the filter
# On tor-proxy the web reaches the proxy from Tor's address and UDP from this Mac's. The owner's proxy takes a login from one address at a
# time, and refuses the other (code 2) until about 7 to 23 s after the last use (measured 26/12/2026): so each waits for the other.
LETS_GO, PATIENCE = 30, 45  # seconds
UDP_USED = [float("-inf")]  # when UDP was last open; inf while it is
WEB_WAITS = set()  # the threads whose page waits for UDP to end
# Trackers that the list does not hold.
EXTRA = {"brandmetrics.com", "clarity.ms", "connect.facebook.net", "eu-1-id5-sync.com", "eu-2-id5-sync.com", "eu-3-id5-sync.com", "eu-4-id5-sync.com", "evgnet.com",
         "id5-tech.io", "inside-graph.com", "intentiq.com", "ophan.co.uk", "permutive.app", "permutive.com", "prmutv.co", "riskified.com", "rtbhouse.com", "snap.licdn.com"}


def read_list(lines):
    """Names from a hosts file ("0.0.0.0 name")."""
    names = (line.split("#")[0].split() for line in lines)
    return {n[1].lower() for n in names if len(n) == 2 and "." in n[1]} - {"0.0.0.0", "localhost.localdomain"}


def blocked(host, names):
    """A listed name, or any name under it."""
    parts = host.lower().rstrip(".").split(".")
    return any(".".join(parts[i:]) in names for i in range(len(parts) - 1))


def exactly(s, n):
    data = b""
    while len(data) < n:
        more = s.recv(n - len(data))
        if not more:
            raise OSError("closed")
        data += more
    return data


class LoginRefused(OSError):
    pass


class HomeAddress(OSError):
    pass


def read_login(f):
    """(host, port, user, password) from the login file. The errors never repeat what is in it."""
    lines = f.read(2000).split(b"\n")
    if lines[-1] == b"":
        del lines[-1]
    if len(lines) != 4:
        raise ValueError("not four lines")
    host, port, user, password = lines
    if not (re.fullmatch(rb"[A-Za-z0-9_-]{1,63}(\.[A-Za-z0-9_-]{1,63})*\.?", host) and len(host) <= 253
            and port.isdigit() and 0 < int(port) < 65536 and all(re.fullmatch(rb"[ -~]{1,255}", x) for x in (user, password))):
        raise ValueError("a part is wrong")
    return host.decode(), int(port), user, password


def sign_in(s, user, password, refused=OSError):
    s.sendall(b"\5\1\2")
    method = exactly(s, 2)
    if method != b"\5\2":  # never on without it: for Tor that would be the route other sessions and programs share
        raise (refused if method[:1] == b"\5" else OSError)("no sign-in taken")
    s.sendall(b"\1" + bytes([len(user)]) + user + bytes([len(password)]) + password)
    if exactly(s, 2)[1]:
        raise refused("sign-in refused")


def sign_in_to_tor(s, route):
    if route:
        sign_in(s, route.encode(), b"x")
    else:
        s.sendall(b"\5\1\0")
        exactly(s, 2)


def to_proxy(login, net, route):
    """A connection to the proxy, signed in. route: the name for Tor."""
    if net not in WAIT:
        raise OSError("not a proxy route")
    host, port, user, password = login
    try:
        literal = ipaddress.ip_address(host)
    except ValueError:
        literal = None
    if net == "proxy":  # the one name that is looked up here, at each connection
        address = socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM)[0][4][0]
        if not (LOCAL or ipaddress.ip_address(address).is_global):
            raise HomeAddress()
        s = socket.create_connection((address, port), 30)
    else:
        if literal and not (LOCAL or literal.is_global):
            raise HomeAddress()
        s = socket.create_connection(TOR, 30)
    try:
        if net == "tor-proxy":
            sign_in_to_tor(s, route)
            to = b"\1" + literal.packed if literal and literal.version == 4 else b"\3" + bytes([len(host)]) + host.encode()
            s.sendall(b"\5\1\0" + to + port.to_bytes(2, "big"))
            head = exactly(s, 4)
            if head[1]:
                raise OSError("Tor did not reach the proxy")
            exactly(s, {1: 4, 4: 16}[head[3]] + 2 if head[3] != 3 else exactly(s, 1)[0] + 2)
        sign_in(s, user, password, LoginRefused)
    except BaseException:
        s.close()
        raise
    return s


def ask_proxy(login, net, route, request):
    """A connection to the proxy that the request went out on, and the first two bytes of its answer."""
    end = time.monotonic() + PATIENCE
    try:
        while True:
            up = to_proxy(login, net, route)
            try:
                up.settimeout(IDLE)
                up.sendall(request)
                said = exactly(up, 2)
            except BaseException:
                up.close()
                raise
            # Without UDP just before, it is the site that the proxy refuses.
            if net != "tor-proxy" or said[1] != 2 or time.monotonic() > min(end, UDP_USED[0] + LETS_GO):
                return up, said
            up.close()
            WEB_WAITS.add(threading.get_ident())
            time.sleep(1)
    finally:
        WEB_WAITS.discard(threading.get_ident())


def check_proxy(login, net):
    """Signs in once before the port opens, and ends the program with the reason if that fails. No website is contacted."""
    def late(*_):
        raise TimeoutError()
    signal.signal(signal.SIGALRM, late)  # one limit for connect, sign-ins and answers together
    first = os.environ.get("CRITTER_ROUTE", "")
    for n in range(3 if net == "tor-proxy" else 1):  # only some of Tor's exits accept unusual ports
        route = f"{first}.{n}" if first and n else first
        try:
            signal.alarm(WAIT[net])
            to_proxy(login, net, route).close()
            os.environ["CRITTER_ROUTE"] = route  # the one that worked is the session's from here on
            return
        except LoginRefused:
            sys.exit("The proxy refused the login. Press K in critter to enter it again.")
        except HomeAddress:
            sys.exit("The proxy's address is on this Mac or a home network.")
        except (OSError, KeyError, UnicodeError):
            pass
        finally:
            signal.alarm(0)
    sys.exit("The proxy could not be reached through Tor. It may not accept connections from Tor." if net == "tor-proxy" else "The proxy did not answer.")


def pipe(a, b, last=None):
    last = last or [time.monotonic()]  # when either direction last moved, shared by the two
    try:
        while True:
            try:
                data = a.recv(65536)
            except socket.timeout:  # dead only if the other direction is silent too
                if time.monotonic() - last[0] < IDLE:  # shortcut: ends after IDLE to 2 x IDLE of silence, a finer check if that matters
                    continue
                break
            if not data:
                break
            last[0] = time.monotonic()
            b.sendall(data)
    except OSError:
        pass
    for s, how in ((b, socket.SHUT_WR), (a, socket.SHUT_RD)):
        try:
            s.shutdown(how)
        except OSError:
            pass


def passes(packet, hosts):
    """True for a whole SOCKS5 UDP packet (no fragment) to a numeric IPv4 address, on one of the first three ports used on it.
    Never to a name: many names and spellings lead to one machine, which would get more than its three ports."""
    if len(packet) < 10 or packet[:4] != b"\0\0\0\1":
        return False
    host, port = packet[4:8], packet[8:10]
    if host not in hosts and len(hosts) >= 256:  # none is ever removed: that would give it three new ports
        return False
    used = hosts.setdefault(host, set())
    if port not in used and len(used) >= 3:
        return False
    used.add(port)
    return True


def relay(c, up, out, ports):
    """Passes packets both ways until the program or the proxy ends its sign-in connection."""
    owner = None  # the local port that sent first: the association's from then on
    with selectors.DefaultSelector() as ready:
        for s in (c, up, UDP, out):
            ready.register(s, selectors.EVENT_READ)
        while True:
            got = [key.fileobj for key, _ in ready.select()]
            if any(s in got and not s.recv(4096) for s in (c, up)):  # first, so that nothing goes out after the end
                return
            try:  # a packet that cannot be passed on is lost, as UDP's may be
                if UDP in got:
                    data, sender = UDP.recvfrom(65536)
                    owner = owner or sender
                    if sender == owner and passes(data, ports):
                        out.send(data)
                if out in got:
                    data = out.recv(65536)
                    if owner:  # a relay that speaks first has nobody to speak to
                        UDP.sendto(data, owner)
            except OSError:
                pass


def hung_up(c, wait):
    """Waits, and says whether the program at the other end has gone."""
    time.sleep(wait)
    before = c.gettimeout()
    c.settimeout(0)
    try:
        return not c.recv(1, socket.MSG_PEEK)
    except BlockingIOError:
        return False
    finally:
        c.settimeout(before)


def udp(c, login, net, ports: dict):
    """SOCKS5 command 3. The proxy is reached straight, also on tor-proxy: Tor carries no UDP."""
    def answer(code, port=0):
        c.sendall(b"\5" + bytes([code]) + b"\0\1" + socket.inet_aton("127.0.0.1" if port else "0.0.0.0") + port.to_bytes(2, "big"))
    if not ONE.acquire(blocking=False):  # shortcut: one UDP task at a time, per-client sockets when two are needed
        return answer(1)
    code, end = 4, time.monotonic() + PATIENCE
    try:
        while WEB_WAITS and time.monotonic() < end:  # task after task would never let a page through
            if hung_up(c, .2):
                return
        while True:
            up = to_proxy(login, "proxy", "")
            try:
                up.sendall(b"\5\3\0\1" + bytes(6))
                head = exactly(up, 4)
            except BaseException:
                up.close()
                raise
            if net != "tor-proxy" or head[1] != 2 or time.monotonic() > end:
                break
            up.close()
            if hung_up(c, 1):
                return
        with up, socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as out:
            code = 6 if net == "tor-proxy" and head[1] == 2 else 5  # 6: still busy with the web
            there = exactly(up, 6) if head[1] == 0 and head[3] == 1 else None
            proxy = up.getpeername()[0]
            if there and socket.inet_ntoa(there[:4]) in ("0.0.0.0", proxy):  # any other address would see the home IP
                out.connect((proxy, int.from_bytes(there[4:], "big")))  # connected, so that macOS drops strangers' answers
                out.setblocking(False)
                try:
                    for _ in range(8192):  # packets left from before belong to nobody; bounded, as a sender may never stop
                        UDP.recv(65536)
                except BlockingIOError:
                    pass
                code, UDP_USED[0] = 0, float("inf")
                answer(0, c.getsockname()[1])
                relay(c, up, out, ports)
    except OSError:
        pass
    finally:
        if UDP_USED[0] == float("inf"):
            UDP_USED[0] = time.monotonic()
        ONE.release()
    if code:  # after the release: the next request may come at once
        answer(code)


def serve(c, net, names, login=None):
    up = None
    try:
        c.settimeout(30)
        exactly(c, exactly(c, 2)[1])
        c.sendall(b"\5\0")
        head = exactly(c, 4)
        size = exactly(c, 1) if head[3] == 3 else b""
        raw = exactly(c, size[0] if size else {1: 4, 4: 16}[head[3]])
        port = exactly(c, 2)
        host = raw.decode("ascii") if size else socket.inet_ntop(socket.AF_INET if head[3] == 1 else socket.AF_INET6, raw)
        if head[1] == 3 and net == "tor":
            return c.sendall(b"\5\7\0\1" + bytes(6))
        if head[1] == 3 and net in WAIT:
            return udp(c, login, net, PORTS)
        if head[1] != 1 or blocked(host, names) or net in ("proxy", "tor-proxy") and int.from_bytes(port, "big") not in WEB_PORTS:
            return c.sendall(b"\5\2\0\1" + bytes(6))
        route, said = os.environ.get("CRITTER_ROUTE", ""), b""
        try:
            if net == "open":
                up = socket.create_connection((host, int.from_bytes(port, "big")), 30)
            elif net == "tor":
                up = socket.create_connection(TOR, 30)
            else:
                up, said = ask_proxy(login, net, route, head + size + raw + port)
        except (OSError, UnicodeError):   # the second: a name that cannot be one, as a..b
            return c.sendall(b"\5\4\0\1" + bytes(6))
        if net == "open":
            c.sendall(b"\5\0\0\1" + bytes(6))
        elif net == "tor":  # Tor and the proxy speak the same protocol: pass the request on as it came, the answer goes back the same way
            sign_in_to_tor(up, route)
            up.sendall(head + size + raw + port)
        else:
            c.sendall(said)
        for s in (c, up):
            s.settimeout(None if net == "tor" else IDLE)   # Tor ends its own streams, and a long download sends nothing our way
        last = [time.monotonic()]
        back = threading.Thread(target=pipe, args=(up, c, last), daemon=True)
        back.start()
        pipe(c, up, last)
        back.join()
    except (OSError, KeyError, UnicodeDecodeError):
        pass
    finally:
        for s in (c, up):
            if s:
                s.close()


def main():
    global LOCAL, UDP
    net = sys.argv[2]
    if net not in ROUTES:
        sys.exit(f"unknown route: {net}")
    names = read_list(sys.stdin) | EXTRA
    if len(names) < 1000 and "--short-list" not in sys.argv:
        sys.exit("the tracker list is missing or broken off")
    login = None
    if net in WAIT:
        LOCAL = "--local-proxy" in sys.argv
        try:
            with open(4, "rb") as f:
                login = read_login(f)
        except (OSError, ValueError):
            sys.exit("The saved proxy login is damaged. Press K in critter to enter it again.")
        check_proxy(login, net)
        UDP = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        UDP.bind(("127.0.0.1", int(sys.argv[1])))
        UDP.setblocking(False)
    s = socket.create_server(("127.0.0.1", int(sys.argv[1])), backlog=200)
    while True:
        try:
            c = s.accept()[0]
        except OSError:  # out of open files: the filter must outlast it, as nothing else gets the tools or the browser out
            time.sleep(0.1)
            continue
        threading.Thread(target=serve, args=(c, net, names, login), daemon=True).start()


if __name__ == "__main__":
    main()
