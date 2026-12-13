"""Per-user accounts for OBS Remote: who may use the app, their hashed passwords, their sessions, and the throttling
that stops password guessing. Python standard library only. The design, and why: docs/AUTH-DESIGN.md.

Files, in the data folder (paths.py):

    users.json      {"users": {name: {username, hash, disabled, created, last_login, fails, next_try, devices}}}
    sessions.json   {"sessions": {sha256(token): {username, created, last_seen, remember}}}
    accounts.lock   held while either file is changed (the server and the setup window both change them)

Only hashes are stored (scrypt for passwords, sha256 for session and device tokens), so neither file holds anything
that signs a person in. A file is replaced in one step (os.replace): a reader sees the old version or the new one,
never half of one, and needs no lock. A file that can't be read refuses everyone rather than letting anyone in.

Nothing here knows about HTTP. server.py turns the results into responses and cookies; the setup window calls the
user-management methods directly, and they are deliberately not reachable over the network.
"""
import base64
import collections
import contextlib
import dataclasses
import hashlib
import hmac
import json
import math
import os
import re
import secrets
import threading
import time

import paths

if os.name == "nt":
    import msvcrt
else:
    import fcntl

# scrypt cost: one of the equivalent minimum settings in OWASP's Password Storage Cheat Sheet. n=2**14 keeps each hash
# to 16 MiB on a PC that is also encoding a stream; p=5 brings the work up to what n=2**17 would cost. About 350 ms of
# one core per hash (measured 2026-12-10); only one runs at a time (HASH_WAIT).
SCRYPT = (2 ** 14, 8, 5)  # n, r, p
SALT_BYTES = 16
KEY_BYTES = 32
MAX_MEMORY = 64 * 1024 * 1024   # refuse a stored cost that would need more (a damaged or tampered users.json)
MAX_PASSWORD = 1024             # bytes, UTF-8
USERNAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,31}")

SESSION_COOKIE = "obsr_session"
DEVICE_COOKIE = "obsr_device"
SHORT_IDLE = 12 * 3600          # "Remember me" unticked: ends after this long unused
LONG_IDLE = 30 * 86400          # ticked; also the persistent cookie's Max-Age
ABSOLUTE = 90 * 86400           # no session lives longer than this, used or not
DEVICE_MAX_AGE = 365 * 86400    # the device cookie's Max-Age
TOUCH_EVERY = 60                # seconds between saves of one session's last_seen
MAX_DEVICES = 20                # device tokens kept per user, newest first out last

RATE_LIMIT = 5                  # sign-in attempts from one IP ...
RATE_WINDOW = 60                # ... per this many seconds
FREE_FAILS = 5                  # wrong passwords before an account has to wait
MAX_WAIT = 15 * 60              # the wait doubles from 1 s up to this
HASH_WAIT = 2.0                 # seconds a sign-in waits for the hash slot before giving up
LOCK_WAIT = 5.0                 # seconds to wait for accounts.lock
MEMORY_CAP = 1024               # IPs and unknown usernames remembered in memory
FAIL_FLOOR = 1.0                # seconds a failed sign-in takes at least, so failures for real and unknown users,
                                # which do different amounts of file work, can't be told apart by timing. Above the
                                # hash time with room to spare for a slower PC.

WRONG = "Wrong username or password."
TOO_MANY = "Too many attempts for this username. Try again in %d s."
TOO_FAST = "Too many sign-in attempts from this address. Try again in %d s."
BUSY = "OBS Remote is busy. Try again in a moment."
UNAVAILABLE = "Sign-in isn't available: OBS Remote can't read its accounts on the PC."


class AccountsError(Exception):
    """users.json or sessions.json can't be read or saved. Every check treats it as "no"."""


@dataclasses.dataclass
class LoginResult:
    status: int             # 200 signed in, 401 wrong, 429 wait (retry_after), 503 busy or unavailable
    error: str = ""
    retry_after: int = 0    # seconds, for the Retry-After header
    token: str = ""         # the session cookie's value, when signed in
    device: str = ""        # the device cookie's value, when signed in
    remember: bool = False
    username: str = ""      # as stored (lower-case), when signed in

    @property
    def ok(self):
        return self.status == 200


# ---- passwords ----

def _b64(raw):
    return base64.b64encode(raw).decode("ascii")


def _scrypt(password, salt, n, r, p):
    return hashlib.scrypt(password.encode("utf-8"), salt=salt, n=n, r=r, p=p, maxmem=MAX_MEMORY, dklen=KEY_BYTES)


def hash_password(password, params=SCRYPT):
    """A self-describing hash, "scrypt$n$r$p$salt$key", so the cost can be raised later."""
    n, r, p = params
    salt = os.urandom(SALT_BYTES)
    return "scrypt$%d$%d$%d$%s$%s" % (n, r, p, _b64(salt), _b64(_scrypt(password, salt, n, r, p)))


def verify_password(password, stored, params=SCRYPT):
    """(matches, needs_rehash). A stored hash this can't read, or one too costly to check, never matches."""
    try:
        scheme, n, r, p, salt, key = stored.split("$")
        if scheme != "scrypt":
            return False, False
        n, r, p = int(n), int(r), int(p)
        ok = hmac.compare_digest(_scrypt(password, base64.b64decode(salt, validate=True), n, r, p),
                                 base64.b64decode(key, validate=True))
    except (AttributeError, ValueError, TypeError):  # bad format, bad base64, or a cost over MAX_MEMORY
        return False, False
    return ok, ok and (n, r, p) != tuple(params)


def check_password(password):
    """Raise ValueError with a message for the setup window if this can't be a password."""
    if not isinstance(password, str) or not password:
        raise ValueError("The password can't be empty.")
    if len(password.encode("utf-8")) > MAX_PASSWORD:
        raise ValueError("The password is too long.")


def _norm(username):
    return str(username or "").strip().lower()


def _sha(token):
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def _delay(fails):
    """Seconds an account waits after this many wrong passwords in a row."""
    return 0 if fails < FREE_FAILS else min(2 ** (fails - FREE_FAILS), MAX_WAIT)


class Accounts:
    """The accounts in one data folder. The server keeps one; the setup window makes its own on the same folder."""

    def __init__(self, folder=None, clock=time.time, params=SCRYPT):
        folder = folder or paths.DATA
        os.makedirs(folder, exist_ok=True)
        self.users_path = os.path.join(folder, "users.json")
        self.sessions_path = os.path.join(folder, "sessions.json")
        self.lock_path = os.path.join(folder, "accounts.lock")
        self.clock = clock
        self.params = tuple(params)
        self.fail_floor = FAIL_FLOOR
        self._tlock = threading.Lock()              # one writer at a time in this process
        self._slot = threading.BoundedSemaphore(1)  # one password hash at a time
        self._mem = threading.Lock()                # guards the two in-memory throttles below
        self._ips = collections.OrderedDict()       # ip -> deque of recent attempt times
        self._ghosts = collections.OrderedDict()    # unknown username -> {"fails", "next_try"}
        self._cache = {}                            # path -> ((mtime_ns, size), data)
        self._dummy = None                          # a hash to check unknown usernames against (made on first use)

    # ---- files ----

    @contextlib.contextmanager
    def _locked(self):
        """Hold accounts.lock: the one writer across this process and the setup window. Not re-entrant."""
        with self._tlock:
            fd = os.open(self.lock_path, os.O_RDWR | os.O_CREAT, 0o600)
            try:
                deadline = time.monotonic() + LOCK_WAIT
                while True:
                    try:
                        if os.name == "nt":
                            os.lseek(fd, 0, os.SEEK_SET)
                            msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                        else:
                            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                        break
                    except OSError:
                        if time.monotonic() > deadline:
                            raise AccountsError("The accounts are busy in another program. Try again.")
                        time.sleep(0.05)
                try:
                    yield
                finally:
                    if os.name == "nt":
                        os.lseek(fd, 0, os.SEEK_SET)
                        msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                    else:
                        fcntl.flock(fd, fcntl.LOCK_UN)
            finally:
                os.close(fd)

    def _load(self, path):
        """(data, signature) as the file is now. A missing file is empty; one that can't be read raises."""
        for _ in range(40):
            try:
                with open(path, "rb") as f:
                    st = os.fstat(f.fileno())
                    raw = f.read()
                break
            except FileNotFoundError:
                return {}, None
            except PermissionError:  # Windows: being replaced by the other program at this instant
                time.sleep(0.05)
        else:
            raise AccountsError("Can't read %s" % os.path.basename(path))
        try:
            data = json.loads(raw.decode("utf-8"))
        except ValueError:
            raise AccountsError("%s is damaged" % os.path.basename(path))
        if not isinstance(data, dict):
            raise AccountsError("%s is damaged" % os.path.basename(path))
        return data, (st.st_mtime_ns, st.st_size)

    def _read(self, path):
        """The file's data for checking, re-read only when it has changed (every request checks its session).
        Treat it as read-only: changes go through _load and _write under the lock."""
        try:
            st = os.stat(path)
        except FileNotFoundError:
            return {}
        except OSError:
            raise AccountsError("Can't read %s" % os.path.basename(path))
        hit = self._cache.get(path)
        if hit and hit[0] == (st.st_mtime_ns, st.st_size):
            return hit[1]
        data, sig = self._load(path)
        self._cache[path] = (sig, data)
        return data

    def _write(self, path, data):
        """Replace the file in one step. Call with the lock held."""
        tmp = "%s.%d.tmp" % (path, os.getpid())
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1, sort_keys=True)
            f.flush()
            os.fsync(f.fileno())
        for _ in range(40):
            try:
                os.replace(tmp, path)
                break
            except PermissionError:  # Windows: a reader has it open at this instant
                time.sleep(0.05)
        else:
            try:
                os.remove(tmp)
            except OSError:
                pass
            raise AccountsError("Can't save %s" % os.path.basename(path))
        self._cache.pop(path, None)

    def _drop_sessions(self, name):
        """End every session of one user. Call with the lock held."""
        data, _ = self._load(self.sessions_path)
        sessions = data.get("sessions", {})
        keep = {k: s for k, s in sessions.items() if s.get("username") != name}
        if len(keep) != len(sessions):
            data["sessions"] = keep
            self._write(self.sessions_path, data)

    def _change_user(self, username, change, end_sessions=False):
        name = _norm(username)
        with self._locked():
            data, _ = self._load(self.users_path)
            users = data.get("users", {})
            if name not in users:
                raise ValueError("There is no user called %s." % name)
            change(users, name)
            self._write(self.users_path, data)
            if end_sessions:
                self._drop_sessions(name)

    # ---- users: for the setup window on the PC, never reachable over the network ----

    def has_users(self):
        return bool(self._read(self.users_path).get("users"))

    def list_users(self):
        """[{username, disabled, created, last_login, sessions, devices, wait}], without hashes."""
        now = self.clock()
        users = self._read(self.users_path).get("users", {})
        live = collections.Counter(s.get("username") for s in self._read(self.sessions_path).get("sessions", {}).values()
                                   if not self._expired(s, now))
        return [{"username": u.get("username", name), "disabled": bool(u.get("disabled")), "created": u.get("created"),
                 "last_login": u.get("last_login"), "sessions": live[name], "devices": len(u.get("devices", [])),
                 "wait": max(0, math.ceil(u.get("next_try", 0) - now))} for name, u in sorted(users.items())]

    def add_user(self, username, password):
        name = _norm(username)
        if not USERNAME.fullmatch(name):
            raise ValueError("A username is 1 to 32 letters, digits, dots, dashes or underscores, "
                             "starting with a letter or digit.")
        check_password(password)
        stored = hash_password(password, self.params)  # before taking the lock: it's the slow part
        now = self.clock()
        with self._locked():
            data, _ = self._load(self.users_path)
            users = data.setdefault("users", {})
            if name in users:
                raise ValueError("There is already a user called %s." % name)
            users[name] = {"username": name, "hash": stored, "disabled": False, "created": int(now),
                           "last_login": 0, "fails": 0, "next_try": 0, "devices": []}
            self._write(self.users_path, data)

    def set_password(self, username, password):
        """New password; signs the user out everywhere and clears any wait."""
        check_password(password)
        stored = hash_password(password, self.params)
        self._change_user(username, lambda users, n: users[n].update(hash=stored, fails=0, next_try=0),
                          end_sessions=True)

    def set_disabled(self, username, disabled):
        """Disabling signs the user out everywhere at once."""
        self._change_user(username, lambda users, n: users[n].update(disabled=bool(disabled)),
                          end_sessions=bool(disabled))

    def remove_user(self, username):
        self._change_user(username, lambda users, n: users.pop(n), end_sessions=True)

    def sign_out(self, username):
        """End every session of this user (they can sign in again)."""
        with self._locked():
            self._drop_sessions(_norm(username))

    # ---- signing in ----

    def _rate_limited(self, ip, now):
        """Seconds this IP must wait, or 0 (and the attempt is counted)."""
        with self._mem:
            q = self._ips.pop(ip, None) or collections.deque()
            while q and now - q[0] >= RATE_WINDOW:
                q.popleft()
            wait = max(1, math.ceil(RATE_WINDOW - (now - q[0]))) if len(q) >= RATE_LIMIT else 0
            if not wait:
                q.append(now)
            self._ips[ip] = q
            while len(self._ips) > MEMORY_CAP:
                self._ips.popitem(last=False)
            return wait

    def _wait(self, name, user, now):
        """Seconds this username must wait before its next attempt is checked, or 0."""
        if user is None:
            with self._mem:
                user = self._ghosts.get(name) or {}
        return max(0, math.ceil(user.get("next_try", 0) - now))

    def _failed(self, name, real, now):
        """Count a wrong password. Unknown usernames are counted in memory, the same way."""
        if not real:
            with self._mem:
                g = self._ghosts.pop(name, None) or {"fails": 0, "next_try": 0}
                g["fails"] += 1
                if g["fails"] >= FREE_FAILS:
                    g["next_try"] = now + _delay(g["fails"])
                self._ghosts[name] = g
                while len(self._ghosts) > MEMORY_CAP:
                    self._ghosts.popitem(last=False)
            return

        def count(users, n):
            users[n]["fails"] = users[n].get("fails", 0) + 1
            if users[n]["fails"] >= FREE_FAILS:
                users[n]["next_try"] = now + _delay(users[n]["fails"])
        try:
            self._change_user(name, count)
        except ValueError:  # removed while this attempt was being checked
            pass

    def _signed_in(self, name, device, known_device, remember, new_hash, now):
        token = secrets.token_urlsafe(32)
        device = device if known_device else secrets.token_urlsafe(32)
        with self._locked():
            data, _ = self._load(self.users_path)
            user = data.get("users", {}).get(name)
            if not user or user.get("disabled"):  # changed in the setup window while this was being checked
                return LoginResult(401, WRONG)
            user.update(fails=0, next_try=0, last_login=int(now))
            if new_hash:
                user["hash"] = new_hash
            mine = _sha(device)
            user["devices"] = ([d for d in user.get("devices", []) if d != mine] + [mine])[-MAX_DEVICES:]
            self._write(self.users_path, data)
            sdata, _ = self._load(self.sessions_path)
            sessions = {k: s for k, s in sdata.get("sessions", {}).items() if not self._expired(s, now)}
            sessions[_sha(token)] = {"username": name, "created": int(now), "last_seen": int(now),
                                     "remember": bool(remember)}
            sdata["sessions"] = sessions
            self._write(self.sessions_path, sdata)
        return LoginResult(200, token=token, device=device, remember=bool(remember), username=name)

    def login(self, username, password, ip, device=None, remember=False):
        """Check a sign-in, cheapest checks first so a flood never gets the PC to hash for free:
        the IP's rate, the username's wait (skipped for a device this user signed in on before), the hash slot, scrypt.
        Never raises; see LoginResult."""
        now, started = self.clock(), time.monotonic()
        name = _norm(username)
        wait = self._rate_limited(ip or "?", now)
        if wait:
            return LoginResult(429, TOO_FAST % wait, wait)
        if not name or not isinstance(password, str) or not password or len(password.encode("utf-8")) > MAX_PASSWORD:
            return LoginResult(401, "Enter your username and password.")
        try:
            user = self._read(self.users_path).get("users", {}).get(name)
            known_device = bool(user and isinstance(device, str) and device
                                and _sha(device) in user.get("devices", []))
            if not known_device:
                wait = self._wait(name, user, now)
                if wait:
                    return LoginResult(429, TOO_MANY % wait, wait)
            if not self._slot.acquire(timeout=HASH_WAIT):
                return LoginResult(503, BUSY, 2)
            try:
                user = self._read(self.users_path).get("users", {}).get(name)  # it may have changed meanwhile
                if not known_device:
                    wait = self._wait(name, user, now)
                    if wait:
                        return LoginResult(429, TOO_MANY % wait, wait)
                if user is None:
                    if self._dummy is None:
                        self._dummy = hash_password("not anybody's password", self.params)
                    verify_password(password, self._dummy, self.params)  # same work as a real check
                    ok = rehash = False
                else:
                    ok, rehash = verify_password(password, user.get("hash"), self.params)
                new_hash = hash_password(password, self.params) if ok and rehash else None
            finally:
                self._slot.release()
            if ok and not user.get("disabled"):
                return self._signed_in(name, device, known_device, remember, new_hash, now)
            self._failed(name, user is not None, now)
        except AccountsError:
            return LoginResult(503, UNAVAILABLE, 5)
        left = self.fail_floor - (time.monotonic() - started)
        if left > 0:
            time.sleep(left)
        return LoginResult(401, WRONG)

    # ---- sessions ----

    @staticmethod
    def _expired(s, now):
        idle = LONG_IDLE if s.get("remember") else SHORT_IDLE
        return now - s.get("last_seen", 0) > idle or now - s.get("created", 0) > ABSOLUTE

    def session_user(self, token):
        """The signed-in user for a session cookie, {"username", "remember"}, or None. Anything doubtful is None."""
        if not isinstance(token, str) or not token or len(token) > 256:
            return None
        now = self.clock()
        key = _sha(token)
        try:
            s = self._read(self.sessions_path).get("sessions", {}).get(key)
            if not s or self._expired(s, now):
                return None
            user = self._read(self.users_path).get("users", {}).get(s.get("username"))
        except AccountsError:
            return None
        if not user or user.get("disabled"):
            return None
        if now - s.get("last_seen", 0) >= TOUCH_EVERY:
            self._touch(key, now)
        return {"username": user.get("username", s.get("username")), "remember": bool(s.get("remember"))}

    def _touch(self, key, now):
        """Save that a session was just used. Best effort: if it can't be saved, the session ages from the last save."""
        try:
            with self._locked():
                data, _ = self._load(self.sessions_path)
                s = data.get("sessions", {}).get(key)
                if s:
                    s["last_seen"] = int(now)
                    self._write(self.sessions_path, data)
        except AccountsError:
            pass

    def logout(self, token):
        """End this one session."""
        if not isinstance(token, str) or not token:
            return
        with self._locked():
            data, _ = self._load(self.sessions_path)
            if data.get("sessions", {}).pop(_sha(token), None) is not None:
                self._write(self.sessions_path, data)
