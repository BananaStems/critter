"""scripts/busy-ports: it names each port that a program listens on, on any address of this Mac, and none whose program has stopped.
Usage: python3 tests/busy-ports.test.py. Only this Mac's own addresses, no internet."""
import os, re, socket, subprocess, sys

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
V4, V6 = socket.AF_INET, socket.AF_INET6
failed = 0
ports = iter(range(20000, 49152))  # below 49152 a port counts as in use without being asked for an answer; each is used once


def check(ok, what):
    global failed
    failed += not ok; print(("ok   " if ok else "FAIL ") + what, flush=True)


def listen(family, address, reuse=1, both=False):
    for port in ports:
        s = socket.socket(family); s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, reuse)
        if family == V6: s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, not both)
        try:
            with socket.socket(V4) as a, socket.socket(V6) as b: a.bind(("", port)); b.bind(("::", port))  # free in both families
            s.bind(socket.getaddrinfo(address, port, family, socket.SOCK_STREAM)[0][4]); s.listen(); return s
        except OSError: s.close()
    sys.exit("no free port")


def stopped(family, address):
    """The port of a server that closed a connection and then stopped: macOS holds it for about 30 s more."""
    s = listen(family, address); port = s.getsockname()[1]
    c = socket.create_connection((address, port)); up, _ = s.accept(); up.close(); c.recv(1); c.close(); s.close()
    return port


own = [a for a in re.findall(r"\tinet (\S+)", subprocess.run(["/sbin/ifconfig"], capture_output=True, text=True).stdout) if not a.startswith("127.")]
live = {f"{what}{'' if reuse else ', without the reuse option'}": listen(family, address, reuse, both) for reuse in (1, 0) for what, family, address, both in
        [("every address", V4, "0.0.0.0", False), ("127.0.0.1", V4, "127.0.0.1", False), ("::1", V6, "::1", False), ("every IPv6 address", V6, "::", False), ("both families at once", V6, "::", True)]
        + [("this Mac's network address", V4, a, False) for a in own[:1]]}
gone = {"127.0.0.1": stopped(V4, "127.0.0.1"), "::1": stopped(V6, "::1")}
left_out = listen(V4, "127.0.0.1").getsockname()[1]
r = subprocess.run([ROOT + "/scripts/busy-ports", str(left_out)], capture_output=True, text=True); got = r.stdout.split()
check(r.returncode == 0, f"it ends well: {r.stderr[-300:]}")
for what, s in live.items(): check(str(s.getsockname()[1]) in got, f"a program that listens on {what} is named")
for what, port in gone.items():
    with socket.socket(V4 if what == "127.0.0.1" else V6) as s:
        try: s.bind(("", port)); held = False
        except OSError: held = True
    check(held and str(port) not in got, f"a server on {what} that has stopped is not, while macOS still holds its port: held {held}")
check(str(left_out) not in got, "nor a port given as an argument")
print("FAILED" if failed else "all passed")
sys.exit(1 if failed else 0)
