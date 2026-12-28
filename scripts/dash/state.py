"""Dashboard state and hand-off. Stdlib only, no curses, so it is unit-testable."""
import hashlib, ipaddress, os, re, shutil, stat

KIT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
DATA = os.path.expanduser("~/Library/Application Support/critter")
PROXY_LOGIN = os.path.join(DATA, "proxy-login")  # the sandbox hides it from the agent
OWN = {"brain", "output", ".sessions"}  # the project's own folders: a source never merges into them
BEFORE = os.path.join(DATA, "before-no-sandbox.json")  # critter's files as they were before a session without the sandbox
UNCHECKED = {"projects", "brain", "work", "models", ".sessions", ".superpowers", ".impeccable"}  # what sandboxed sessions and dev tools write, and the model


SMALL = 120  # columns; a narrower window has smaller tanks and a narrower pre-flight


def valid_project_name(name, existing):
    """Error text, or None when the name is fine."""
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name) or len(name) > 40:
        return "Use lower-case letters, digits and single hyphens (max 40), like client-site"
    if name == "kit" or name in [e.lower() for e in existing]:  # APFS ignores case
        return f"{name} is already taken"
    return None


def _same(a, b):
    try:
        return os.path.samefile(a, b)
    except OSError:
        return False


def _chain(path):
    """path and every ancestor of it."""
    while True:
        yield path
        parent = os.path.dirname(path)
        if parent == path:
            return
        path = parent


def check_source(src, kit=KIT):
    """Resolved source path, or ValueError saying why it cannot be copied in."""
    s = os.path.realpath(src)
    if not os.path.isdir(s):
        raise ValueError(f"{src} is not a folder")
    # samefile, not string compare: APFS ignores case, so .../KIT is the kit too
    if any(_same(x, kit) for x in _chain(s)) or any(_same(x, s) for x in _chain(os.path.realpath(kit))):
        raise ValueError("That folder is, or holds, the critter kit. Pick another folder")
    return s


def copy_into(src, dst, kit=KIT):
    """Copy files from src into dst: (how many files, what was left out, what failed and why). Leaves out symlinks, .git (any case) and
    top-level brain/output/.sessions. ValueError: refused source."""
    s, n, left, failed = check_source(src, kit), [0], [], []
    root = os.path.realpath(os.path.join(kit, "projects"))
    if os.path.islink(dst) or not os.path.realpath(dst).startswith(root + os.sep):
        raise ValueError("The project folder is not inside the kit's projects folder")

    def ignore(d, names):
        out = [x for x in names if os.path.islink(os.path.join(d, x)) or x.lower() == ".git"
               or (d == s and x.lower() in OWN)]
        left.extend(os.path.relpath(os.path.join(d, x), s) for x in out)
        return out

    def cp(a, b):
        shutil.copy2(a, b); n[0] += 1

    try:
        shutil.copytree(s, dst, ignore=ignore, copy_function=cp, dirs_exist_ok=True)
    except shutil.Error as e:  # the other files are copied
        failed = [f"{os.path.relpath(a, s)}: " + re.sub(r"^\[Errno \d+\] |: ['\"].*$", "", str(why), flags=re.S) for a, _, why in e.args[0]]
    except OSError as e:
        failed = [e.strerror or str(e)]
    return n[0], sorted(left, key=str.lower), failed


def list_projects(kit):
    """Project folder names only (sorted, no dot-folders). Never looks inside them."""
    try:
        return sorted(e.name for e in os.scandir(os.path.join(kit, "projects"))
                      if e.is_dir(follow_symlinks=False) and not e.name.startswith("."))
    except OSError:
        return []


def fingerprint(kit):
    """critter's own files as {path in the kit: permission bits and SHA-256, link target or "unreadable"}.
    A node_modules folder is one entry: that it is there."""
    found = {}

    def lost(e):
        found[os.path.relpath(e.filename, kit)] = "unreadable"

    for folder, dirs, files in os.walk(kit, onerror=lost):
        at = os.path.relpath(folder, kit)
        if at == ".":
            dirs[:] = [d for d in dirs if d not in UNCHECKED]
        elif at == ".git":
            dirs[:], files = [d for d in dirs if d == "hooks"], [f for f in files if f in ("config", "commondir", "config.worktree")]
        if "node_modules" in dirs:
            dirs.remove("node_modules")
            path = os.path.join(folder, "node_modules")
            found[os.path.normpath(os.path.join(at, "node_modules"))] = "link to " + os.readlink(path) if os.path.islink(path) else "folder"
        for name in files + [d for d in dirs if os.path.islink(os.path.join(folder, d))]:  # walk does not follow those
            if name == ".DS_Store":  # the Finder writes it
                continue
            path, key = os.path.join(folder, name), os.path.normpath(os.path.join(at, name))
            try:
                mode = os.lstat(path).st_mode
                if stat.S_ISLNK(mode):
                    found[key] = "link to " + os.readlink(path)
                elif stat.S_ISREG(mode):
                    digest = hashlib.sha256()
                    with open(path, "rb") as f:
                        for block in iter(lambda: f.read(1 << 20), b""):
                            digest.update(block)
                    found[key] = f"{stat.S_IMODE(mode):o} {digest.hexdigest()}"
                else:  # opening a pipe would wait for ever
                    found[key] = "not a file"
            except OSError:
                found[key] = "unreadable"
    return found


def changed(before, after):
    """The paths that differ between two fingerprints, sorted."""
    return [p + (" (new)" if p not in before else " (gone)" if p not in after else "")
            for p in sorted(before.keys() | after.keys()) if before.get(p) != after.get(p)]


def versions(text):
    """CHANGELOG.md as [(number, title, notes)], in file order: newest first. The number is a tuple, so 1.10 is newer than 1.9."""
    found = []
    for line in text.splitlines():
        m = re.match(r"## ((\d+(?:\.\d+)*).*)", line)
        if m:
            found.append((tuple(int(n) for n in m[2].split(".")), m[1].strip(), []))
        elif found and line.strip():
            found[-1][2].append(line.strip())
    return found


def history(kit):
    """This copy's versions; the first one is the version it is."""
    try:
        with open(os.path.join(kit, "CHANGELOG.md"), encoding="utf-8") as f:
            return versions(f.read())
    except OSError:
        return []


def _numeric(parts):
    try:
        return bool(parts and ipaddress.IPv4Address(parts[0]))
    except ValueError:
        return False


def parse_proxy_login(text):
    """(address, port, user name, password) from what was pasted. The errors never repeat any of it."""
    scheme, line = re.fullmatch(r"(socks5h?://)?(.*)", text.lstrip(" \t").rstrip("\r\n"), re.S).groups()  # at the end only the line break: a password may end with a space
    first = line.split(":", 3) if re.fullmatch(r"[^:@]+:[0-9]+:[^:]+:.+", line) else None
    login, at, place = line.rpartition("@")
    (user, a, password), (host, b, port) = login.partition(":"), place.rpartition(":")
    second = [host, port, user, password] if at and a and b else None
    # A line can read both ways. The wrong one could send the user name to a name server as the address.
    if second and (not first or scheme and re.fullmatch(r"[0-9]+", port) or _numeric(second) and not _numeric(first)):
        first = second
    if not first:
        raise ValueError("That is not address:port:username:password")
    host, port, user, password = first
    wrong = "The address is not an IPv4 address or a host name"
    if not (re.fullmatch(r"[A-Za-z0-9_-]{1,63}(\.[A-Za-z0-9_-]{1,63})*\.?", host) and len(host) <= 253):
        raise ValueError(wrong)
    name = host.rstrip(".").lower()
    if re.fullmatch(r"[0-9]+|0x[0-9a-f]*", name.rsplit(".", 1)[-1]):  # a number, in one of the forms that mean an address
        try:
            ip = ipaddress.IPv4Address(name)
        except ValueError:
            raise ValueError(wrong) from None
        home = not ip.is_global or ip.is_multicast
    else:  # what a name resolves to is checked by the filter, as saving contacts nobody
        home = "." not in name or name.endswith((".localhost", ".local"))
    if home:
        raise ValueError("That address is this Mac or a home network: it would not hide your IP")
    if not (re.fullmatch(r"[0-9]{1,5}", port) and 0 < int(port) < 65536):
        raise ValueError("The port is not a number from 1 to 65535")
    for what, value in (("user name", user), ("password", password)):
        if not re.fullmatch(r"[ -~]{1,255}", value):
            raise ValueError(f"The {what} is empty, too long or has unusual characters")
    return host, int(port), user, password


def has_proxy_login():
    return os.path.isfile(PROXY_LOGIN)


def save_proxy_login(text):
    """Save the login as the filter reads it, four lines, or delete it for "remove". ValueError: see parse_proxy_login."""
    new = PROXY_LOGIN + ".new"
    login = None if text.strip() == "remove" else parse_proxy_login(text)
    if os.path.lexists(new):
        os.unlink(new)  # left by a crash; an existing file would keep its own mode
    if login is None:
        if os.path.lexists(PROXY_LOGIN):
            os.unlink(PROXY_LOGIN)
        return
    os.makedirs(os.path.dirname(PROXY_LOGIN), exist_ok=True)
    try:
        with open(os.open(new, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            os.fchmod(f.fileno(), 0o600)  # whatever the umask took
            f.write("".join(f"{part}\n" for part in login))
        os.replace(new, PROXY_LOGIN)
    except OSError:
        if os.path.lexists(new):
            os.unlink(new)
        raise


def take_request(kit, name):
    """The switch the sidebar asked for, as ("tor" or "proxy", on, chat), or None. Always deletes the file.
    The AI can write it too, so anything but the one exact form is dropped, and no link is followed or pipe waited for."""
    try:
        folder = os.open(os.path.join(kit, "projects", name, ".sessions"), os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError:
        return None
    text = ""
    try:
        try:
            f = os.open("switch", os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=folder)
            try:
                if stat.S_ISREG(os.fstat(f).st_mode):
                    text = os.read(f, 100).decode("ascii")  # the longest request has 94
            finally:
                os.close(f)
        finally:
            os.unlink("switch", dir_fd=folder)
    except (OSError, UnicodeDecodeError):
        return None
    finally:
        os.close(folder)
    m = re.fullmatch(r"(tor|proxy) (on|off) (new|ses_[A-Za-z0-9]{1,80})", text)
    return (m[1], m[2] == "on", m[3]) if m else None


def net_name(tor, proxy):
    """The route the two switches make, which also names its chat list."""
    return ("tor-proxy" if tor else "proxy") if proxy else "tor" if tor else "open"


def grid(cols, rows):
    """(tanks in a row, rows of tanks) that fit beside the pre-flight, under the logo and above the keys."""
    small = cols < SMALL
    return min(4, (cols - 25) // 18 if small else (cols - 42) // 24), (rows - 4) // 10 if small else (rows - 6) // 11


class State:
    def __init__(self, projects):
        self.projects, self.tor, self.proxy, self.perf, self.selected = list(projects), False, False, False, 0  # selected: the "New project" tank comes after the last one
        self.sandbox = True  # off: for the next opening only. Tor, the proxy and the chat lists then do not count, but stay as they are for after it
        self.across, self.top, self.chosen = 1, 0, (0, -99)  # as last drawn: tanks in a row, the first row on screen, and the chosen tank with the picture it was chosen at
        self.info, self.still = {}, False  # what the screen shows of each project (ui.learn); Reduce Motion is on
        # For the whole run of critter: performance mode is set up; Low Power Mode as it was before that ("<AC> <battery>");
        # Tor has been explained.
        self.kept, self.lpm, self.explained = False, None, False
        self.shown = set()  # the proxy routes whose page has been read
        self.history, self.offered = [], False  # the versions up to this one; the update has been offered
        self.proxy_left = []  # proxies on this Mac that the user chose to keep on in this run
        self.lists = {}  # also for the whole run: the chat list (a net name) a project keeps after a switch in a chat, until one in another project

    @property
    def net(self):
        return net_name(self.tor, self.proxy) if self.sandbox else "open"

    @property
    def name(self):
        """The chosen project, "" on the "New project" tank."""
        return self.projects[self.selected] if self.selected < len(self.projects) else ""

    def pick(self, i):
        """A click on tank i: chooses it, or opens the one that was chosen already."""
        if i == self.selected:
            return self.handle_key("\n")
        self.selected = i

    def handle_key(self, key):
        last = len(self.projects)
        if len(key) == 1:
            key = key.lower()  # Shift or Caps Lock must not disable a letter key
        if key == "KEY_RIGHT":
            self.selected = min(self.selected + 1, last)
        elif key == "KEY_LEFT":
            self.selected = max(self.selected - 1, 0)
        elif key == "KEY_DOWN":
            if self.selected // self.across < last // self.across:  # a shorter last row: its last tank
                self.selected = min(self.selected + self.across, last)
        elif key == "KEY_UP":
            if self.selected >= self.across:
                self.selected -= self.across
        elif key == "s":
            self.sandbox = not self.sandbox
        elif key == "t":
            self.tor = not (self.sandbox and self.tor)
            self.sandbox = True
            self.lists.clear()  # back to the list of the mode chosen
        elif key == "x":
            return "proxy"  # the launcher's to do: it may have to ask for the login first
        elif key == "k":
            return "login"
        elif key == "p":
            self.perf = not self.perf
        elif key in ("\n", "\r", "KEY_ENTER"):
            return "new" if not self.name else "start" if self.sandbox else "no-sandbox"
        elif key == "q":
            return "quit"
        elif key == "n":
            return "new"
        elif key == "m":
            return "stop-model"
        elif key == "u":
            return "update"
        elif key == "v":
            return "history"
        elif key == "c":
            return "critters"
        elif key == "o" and self.name:
            return "output"
        return None


def start_command(s, kit, chat=""):
    """argv and env overrides for scripts/start.sh. chat: "" for the last one, "new" for the start screen, or a chat's id."""
    name = s.name
    if not name:
        raise ValueError("no project to start")
    argv = [os.path.join(kit, "scripts", "start.sh"), "projects/" + name]
    perf = ("kept" if s.kept else "y") if s.perf else "n"
    return argv, {"START_TOR": "y" if s.sandbox and s.tor else "n", "START_PROXY": "y" if s.sandbox and s.proxy else "n", "START_PERF": perf, "CRITTER_UI": "1",
                  "CRITTER_SWITCH": os.path.join(kit, "projects", name, ".sessions", "switch"), "CRITTER_CHAT": chat,
                  "CRITTER_LIST": s.lists.get(name, "") if s.sandbox else "", "CRITTER_SANDBOX": "on" if s.sandbox else "off"}  # always set, over one in the shell


def fits(cols, rows):
    return cols >= 80 and rows >= 24
