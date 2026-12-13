"""OBS Remote: a tiny web server for the phone control page.

The page talks straight to obs-websocket (normally port 4455) on this PC. This server hands out the
files in www/, installs updates, runs the frozen-camera watcher (autofix.py) and, for phones that turn
on Listen, streams what OBS monitors (listen.py). Python standard library only.

    python server.py            # serves on port 8765
    python server.py 9000       # another port
    python server.py update     # install the latest GitHub release into this folder, then exit
    python server.py update v1.3.0-beta1   # install a specific release or tag (e.g. a pre-release to test)
"""
import base64
import functools
import hashlib
import http.cookies
import http.server
import io
import ipaddress
import json
import os
import queue
import re
import shutil
import socket
import struct
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import zipfile

import accounts
import auth
import autofix
import listen
import obsconn
import paths
import tray
import youtube

UPDATE_ONLY = len(sys.argv) > 1 and sys.argv[1].lower() == "update"
UPDATE_TAG = sys.argv[2] if UPDATE_ONLY and len(sys.argv) > 2 else None
PORT = int(sys.argv[1]) if len(sys.argv) > 1 and sys.argv[1].isdigit() else int(os.environ.get("OBS_REMOTE_PORT", "8765"))
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(HERE, "www")

# Updates come only from this repository's GitHub Releases, over HTTPS. Pushing to main ships nothing:
# installed copies only move when a release is published (pre-releases and drafts are skipped).
REPO = "mdukasa/obs-remote"
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
ZIP_URL = f"https://codeload.github.com/{REPO}/zip/refs/tags/"  # + tag
API_HEADERS = {"Accept": "application/vnd.github+json", "User-Agent": "obs-remote"}
# Local files an update never touches. Logs and state now live in the data folder (paths.py); their old names stay
# here so a copy that has not moved them yet keeps them.
KEEP = {"Phone address.txt", "Phone address.html", "autofix.log", "youtube.log", "youtube_state.json"}
_latest = {"at": 0.0, "release": None}


def fetch(url, timeout, headers=None):
    """GET a URL. Python's own TLS can fail on Windows when a site's certificate chain needs an intermediate that
    Windows would fetch by itself (seen with GitHub's Let's Encrypt chain), so fall back to Windows' curl.exe,
    which uses the Windows certificate store."""
    try:
        with urllib.request.urlopen(urllib.request.Request(url, headers=headers or {}), timeout=timeout) as r:
            return r.read()
    except OSError as e:
        if os.name != "nt" or "CERTIFICATE" not in str(e).upper():
            raise
    curl = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "curl.exe")
    hdrs = [x for k, v in (headers or {}).items() for x in ("-H", f"{k}: {v}")]
    p = subprocess.run([curl, "-fsSL", "--max-time", str(timeout)] + hdrs + [url], capture_output=True,
                       creationflags=0x08000000)  # CREATE_NO_WINDOW: no console flash under pythonw
    if p.returncode:
        raise OSError(p.stderr.decode("utf-8", "replace").strip() or f"curl exit {p.returncode}")
    return p.stdout


def local_version():
    try:
        with open(os.path.join(HERE, "VERSION"), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return "0"


def vtuple(v):
    try:
        return tuple(int(x) for x in v.lstrip("vV").split("."))
    except (AttributeError, ValueError):
        return (0,)


def latest_release(fresh=False):
    """{tag, version, notes, url} of the newest published release, cached for 10 minutes.
    None if GitHub can't be reached or nothing has been released."""
    if fresh or time.time() - _latest["at"] > 600 or _latest["release"] is None:
        try:
            r = json.loads(fetch(LATEST_URL, 10, API_HEADERS))
            setup = next((a for a in r.get("assets") or [] if SETUP_ASSET(a.get("name") or "")), None)
            _latest["release"] = {"tag": r["tag_name"], "version": r["tag_name"].lstrip("vV"),
                                  "notes": (r.get("body") or "").strip()[:2000], "url": r.get("html_url"),
                                  "setup_url": setup and setup["browser_download_url"],
                                  "setup_sha256": setup and setup_digest(setup)}
        except (OSError, ValueError, KeyError, TypeError):
            _latest["release"] = None
        _latest["at"] = time.time()
    return _latest["release"]


# Installed with OBS-Remote-Setup.exe (installer/obs-remote.iss): it brings its own Python in runtime/ and an
# uninstaller. Such a copy updates by running the release's Setup.exe, which also updates Python and the version in
# Windows' Apps list; a downloaded folder updates from the release's source ZIP.
INSTALLED = os.path.exists(os.path.join(HERE, "runtime", "pythonw.exe")) and os.path.exists(os.path.join(HERE, "unins000.exe"))
SETUP_ASSET = lambda name: name.startswith("OBS-Remote-Setup-") and name.endswith(".exe")


def setup_digest(asset):
    """The SHA-256 GitHub publishes for a release asset ("digest": "sha256:<hex>"), lower-case hex, or None."""
    d = str(asset.get("digest") or "")
    return d[7:].lower() if d.lower().startswith("sha256:") and re.fullmatch(r"[0-9a-fA-F]{64}", d[7:]) else None


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def update_with_installer(rel):
    """Download the release's Setup.exe and start it silently, outside this server: it stops this server, replaces
    the files and starts the server again (installer/obs-remote.iss, [Run]). Returns the version it installs.
    The installer isn't code-signed (SignPath declined, 2026-12-09), so before running it the download must match
    the SHA-256 GitHub publishes for the asset. That catches a cut-off or damaged download and anything changed
    between GitHub and this PC; it can't catch a release that was itself replaced on GitHub. The check is made on
    the file as saved, in a folder of its own, right before it starts, so nothing can swap it in between."""
    if not rel.get("setup_url"):
        raise RuntimeError("The installer for %s isn't on GitHub yet. Try again in a few minutes." % rel["tag"])
    want = rel.get("setup_sha256")
    if not want:
        raise RuntimeError("GitHub didn't give a checksum for the %s installer, so it wasn't run. Download it from "
                           "the release page instead." % rel["tag"])
    data = fetch(rel["setup_url"], 300, {"User-Agent": "obs-remote"})
    if data[:2] != b"MZ":
        raise RuntimeError("The download doesn't look like OBS Remote's installer.")
    if hashlib.sha256(data).hexdigest() != want:
        raise RuntimeError("The downloaded installer doesn't match GitHub's checksum, so it wasn't run. Try again.")
    import tempfile
    exe = os.path.join(tempfile.mkdtemp(prefix="obs-remote-update-"), "OBS-Remote-Setup-%s.exe" % rel["version"])
    with open(exe, "wb") as f:
        f.write(data)
    if sha256_file(exe) != want:
        raise RuntimeError("The saved installer changed before it could start, so it wasn't run. Try again.")
    log = os.path.join(os.environ.get("LOCALAPPDATA") or HERE, "OBS Remote", "update.log")
    flags = 0x00000008 | 0x00000200 | 0x01000000  # DETACHED_PROCESS | NEW_PROCESS_GROUP | BREAKAWAY_FROM_JOB
    args = [exe, "/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART", "/LOG=" + log]
    try:
        subprocess.Popen(args, creationflags=flags, close_fds=True)
    except OSError:
        subprocess.Popen(args, creationflags=flags & ~0x01000000, close_fds=True)
    return rel["version"]


def obs_live():
    """Why an update must wait: OBS is streaming or recording (an installed copy's update stops this server, and
    with it Listen and the camera watcher, for about 15 s). None when OBS is idle or can't be asked (closed)."""
    try:
        out = [what for what, req in (("streaming", "GetStreamStatus"), ("recording", "GetRecordStatus"))
               if obsconn.OBS.call(req).get("outputActive")]
    except (OSError, RuntimeError, ValueError):
        return None
    return "OBS is %s. Update when it has stopped." % " and ".join(out) if out else None


def update_blocker():
    """Why this copy can't update itself, or None."""
    if os.path.isdir(os.path.join(HERE, ".git")):
        return "This copy is a git checkout. Update it with git pull."
    return None


def install_update(tag=None):
    """Download a release (default: the latest) and copy it over this folder. Returns the new version."""
    if not tag:
        rel = latest_release(fresh=True)
        if not rel:
            raise RuntimeError("Couldn't find a release on GitHub.")
        if INSTALLED:
            return update_with_installer(rel)
        tag = rel["tag"]
    data = fetch(ZIP_URL + tag, 60)
    z = zipfile.ZipFile(io.BytesIO(data))
    names = z.namelist()
    top = names[0].split("/")[0] + "/"  # GitHub zips have one top folder, e.g. obs-remote-1.2.0/
    if not all(n.startswith(top) for n in names) or top + "server.py" not in names or top + "www/index.html" not in names:
        raise RuntimeError("The download doesn't look like OBS Remote.")
    new_version = z.read(top + "VERSION").decode("utf-8").strip() if top + "VERSION" in names else tag.lstrip("vV")
    for n in names:
        rel = n[len(top):]
        if not rel or rel in KEEP or rel.startswith(".git/"):
            continue
        dest = os.path.normpath(os.path.join(HERE, rel))
        if not dest.startswith(HERE + os.sep):
            continue  # never write outside this folder
        if n.endswith("/"):
            os.makedirs(dest, exist_ok=True)
            continue
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        tmp = dest + ".new"
        with z.open(n) as src, open(tmp, "wb") as out:
            shutil.copyfileobj(src, out)
        os.replace(tmp, dest)
    return new_version


SCENES_DIR = os.path.join(os.environ.get("APPDATA", ""), "obs-studio", "basic", "scenes")
_files = {}  # path -> (mtime, collection name, {"hidden": [...], "buttons": [...]})


def _collection_info(collection):
    """What the app needs from a scene collection file that obs-websocket doesn't expose. OBS rewrites the file
    whenever it saves the collection; each file is parsed again only when it has changed."""
    try:
        files = [os.path.join(SCENES_DIR, f) for f in os.listdir(SCENES_DIR) if f.lower().endswith(".json")]
    except OSError:
        return {}
    for path in files:
        try:
            mtime = os.path.getmtime(path)
            if path not in _files or _files[path][0] != mtime:
                with open(path, encoding="utf-8") as f:
                    d = json.load(f)
                hidden = [s.get("name") for s in d.get("sources", [])
                          if (s.get("private_settings") or {}).get("mixer_hidden")]
                _files[path] = (mtime, d.get("name"), {"hidden": hidden, "buttons": _dock_buttons(d)})
            if _files[path][1] == collection:
                return _files[path][2]
        except (OSError, ValueError, AttributeError, TypeError):
            continue
    return {}


def _dock_buttons(d):
    """Advanced Scene Switcher macros with a dock Run button (macro > Dock options in OBS), in the plugin's own
    order: [{"macro", "text", "group", "paused"}]. "group" is the macro group the macro sits in, or the shared dock
    window it was put in, so the phone can lay them out under the same headings."""
    macros = ((d.get("modules") or {}).get("advanced-scene-switcher") or {}).get("macros") or []
    out, group, left = [], "", 0
    for m in macros:
        if m.get("group"):  # a macro group: its members follow it (the plugin saves groupData {collapsed, size})
            group, left = m.get("name") or "", int((m.get("groupData") or {}).get("size") or 0)
            continue
        g = group if left > 0 else ""
        left -= 1
        ds = m.get("dockSettings") or {}
        if not (ds.get("register") and ds.get("hasRunButton", True)):
            continue
        if not ds.get("standaloneDock", True):  # sharing a dock window with other macros ("Dock" by default)
            g = ds.get("dockWindow") or "Dock"
        text = ds.get("runButtonText")
        text = text.strip() if isinstance(text, str) else ""
        out.append({"macro": m.get("name") or "", "text": text or m.get("name") or "",
                    "group": g, "paused": bool(m.get("pause"))})
    return out


def mixer_hidden(collection):
    """Audio sources hidden in OBS's Audio Mixer (right-click > Hide) in this scene collection.
    OBS keeps that flag in the collection file as the source's private_settings.mixer_hidden."""
    return _collection_info(collection).get("hidden", [])


def dock_buttons(collection):
    return _collection_info(collection).get("buttons", [])


RESTART = threading.Event()


# ---- start OBS from the phone (when it's closed or has crashed) ----------------------------------------
NO_WINDOW = 0x08000000  # CREATE_NO_WINDOW


def obs_running():
    if os.name != "nt":
        return None
    try:
        out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq obs64.exe", "/NH", "/FO", "CSV"], capture_output=True,
                             text=True, timeout=10, creationflags=NO_WINDOW).stdout
        return "obs64.exe" in out.lower()
    except (OSError, subprocess.SubprocessError):
        return None


def obs_exe():
    """obs64.exe, from OBS's installer entry in the registry, else the usual folder."""
    if os.name != "nt":
        return None
    dirs = []
    try:
        import winreg
        for view in (winreg.KEY_WOW64_64KEY, winreg.KEY_WOW64_32KEY):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\OBS Studio", 0, winreg.KEY_READ | view) as k:
                    dirs.append(winreg.QueryValueEx(k, "")[0])
            except OSError:
                pass
    except ImportError:
        pass
    dirs += [os.path.join(os.environ.get(v, ""), "obs-studio") for v in ("ProgramFiles", "ProgramW6432", "ProgramFiles(x86)")]
    for d in dirs:
        exe = os.path.join(d, "bin", "64bit", "obs64.exe")
        if d and os.path.isfile(exe):
            return exe
    return None


# ---- OBS stuck closing ----
# OBS 32 can sit for minutes after its window has gone, still in the process list, while obs-websocket waits for
# clients that never finish closing (seen 2026-11-25: 4½ minutes). A plain "is obs64.exe running?" then says
# running, so the phone couldn't offer Start OBS. obs_state() tells the cases apart:
#   starting: the process is less than a minute old (no window and no websocket yet is normal)
#   closing:  every OBS process is older than that, has no visible window, and nothing listens on the websocket
#             port. The port check keeps an OBS minimised to the tray (no window, but answering) from counting.
STARTUP_GRACE = 60   # seconds
FORCE_AFTER = 15     # seconds stuck before the phone may end it: a normal close is never cut short
_stuck_since = {}    # pid -> when it was first seen stuck


def _obs_pids():
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq obs64.exe", "/NH", "/FO", "CSV"], capture_output=True,
                         text=True, timeout=10, creationflags=NO_WINDOW).stdout
    pids = []
    for line in out.splitlines():
        f = [x.strip('"') for x in line.split('","')]
        if len(f) > 1 and f[0].lower() == "obs64.exe" and f[1].isdigit():
            pids.append(int(f[1]))
    return pids


def _visible_window_pids():
    import ctypes
    from ctypes import wintypes
    user32, pids = ctypes.windll.user32, set()

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _):
        if user32.IsWindowVisible(hwnd):
            pid = wintypes.DWORD()
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            pids.add(pid.value)
        return True
    user32.EnumWindows(each, 0)
    return pids


def _process_age(pid):
    """Seconds since the process started, or None."""
    import ctypes
    from ctypes import wintypes
    k = ctypes.windll.kernel32
    h = k.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return None
    try:
        c, e, kt, ut = (wintypes.FILETIME() for _ in range(4))
        if not k.GetProcessTimes(h, ctypes.byref(c), ctypes.byref(e), ctypes.byref(kt), ctypes.byref(ut)):
            return None
        started = ((c.dwHighDateTime << 32) | c.dwLowDateTime) / 1e7 - 11644473600  # FILETIME -> Unix time
        return time.time() - started
    finally:
        k.CloseHandle(h)


def _websocket_listening():
    try:
        with open(os.path.join(os.environ.get("APPDATA", ""), "obs-studio", "plugin_config", "obs-websocket",
                               "config.json"), encoding="utf-8") as f:
            port = int(json.load(f).get("server_port") or 4455)
    except (OSError, ValueError):
        port = 4455
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.5).close()
        return True
    except OSError:
        return False


def obs_state():
    """{"running": True/False/None, "starting": bool, "closing": bool, "stuckFor": seconds, "pids": [...]}"""
    if os.name != "nt":
        return {"running": None}
    try:
        pids = _obs_pids()
    except (OSError, subprocess.SubprocessError):
        return {"running": None}
    if not pids:
        _stuck_since.clear()
        return {"running": False, "starting": False, "closing": False, "stuckFor": 0, "pids": []}
    try:
        ages = {p: _process_age(p) for p in pids}
        starting = any(a is not None and a < STARTUP_GRACE for a in ages.values())
        stuck = [] if starting or _websocket_listening() else [p for p in pids if p not in _visible_window_pids()]
    except (OSError, AttributeError):  # no ctypes/user32 access: fall back to the old answer
        starting, stuck = False, []
    closing = bool(stuck) and len(stuck) == len(pids)
    now = time.time()
    for p in list(_stuck_since):
        if not closing or p not in stuck:
            del _stuck_since[p]
    for p in stuck if closing else ():
        _stuck_since.setdefault(p, now)
    stuck_for = int(now - min(_stuck_since.values())) if closing else 0
    return {"running": True, "starting": starting, "closing": closing, "stuckFor": stuck_for, "pids": pids}


_state_cache = {"at": 0.0, "value": None}
_state_lock = threading.Lock()
STATE_CACHE = 2  # seconds


def obs_state_cached():
    """obs_state() for GET /api/obs. Every phone that can't reach OBS asks every 3 s, and each answer starts
    tasklist, so phones asking within STATE_CACHE seconds of each other share one answer. Start OBS still uses a
    fresh obs_state(): it must never act on an old one."""
    with _state_lock:
        if _state_cache["value"] is None or time.time() - _state_cache["at"] > STATE_CACHE:
            _state_cache["value"], _state_cache["at"] = obs_state(), time.time()
        return dict(_state_cache["value"])


def end_stuck_obs(st):
    """Force-end OBS processes that obs_state() found stuck closing, and wait until they're gone."""
    for pid in st["pids"]:
        subprocess.run(["taskkill", "/F", "/PID", str(pid)], capture_output=True, timeout=10, creationflags=NO_WINDOW)
    for _ in range(40):
        if not _obs_pids():
            _stuck_since.clear()
            return True
        time.sleep(0.25)
    return False


def clear_crash_markers():
    """OBS 32 writes %APPDATA%/obs-studio/.sentinel/run_<id> while it runs and deletes it on a clean exit. A file
    left there makes the next start ask "OBS Studio Crash Detected - Run in Safe Mode?", and waits for a click
    nobody at the PC may give. Only called while OBS isn't running, so any such file is from a crash."""
    d = os.path.join(os.environ.get("APPDATA", ""), "obs-studio", ".sentinel")
    try:
        for name in os.listdir(d):
            if name.startswith("run_"):
                try:
                    os.remove(os.path.join(d, name))
                except OSError:
                    pass
    except OSError:
        pass


def start_obs():
    exe = obs_exe()
    if not exe:
        raise OSError("OBS isn't installed in the usual place on this PC")
    clear_crash_markers()
    # Run from its own folder, as its shortcut does. --disable-shutdown-check did the same job before OBS 32
    # (which ignores it); kept for older OBS versions.
    subprocess.Popen([exe, "--disable-shutdown-check"], cwd=os.path.dirname(exe), close_fds=True,
                     creationflags=0x00000008 | 0x00000200)  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP


def restart_later(srv):
    """Stop serving; the main program then starts the new server.py (see the bottom of this file).
    The relaunch must not happen in this thread: once serve_forever() returns the program ends, which would kill it."""
    def go():
        time.sleep(0.5)  # let the reply reach the phone
        RESTART.set()
        srv.shutdown()
    threading.Thread(target=go).start()


def relaunch():
    flags = 0x00000008 | 0x00000200 if os.name == "nt" else 0  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([sys.executable, os.path.join(HERE, "server.py")] + sys.argv[1:], cwd=HERE,
                     creationflags=flags, close_fds=True)


PHONES = {}  # ip -> {"seen": time, "tailscale": bool, "name": str}: see Handler.note_phone

# Who else has the app open, so two people don't fight over the switcher. Each open page says hello every 15 s
# (POST /api/hello) with its own random id, the name set in its Settings and the tab it's on, and gets back everyone
# else. A page that stops saying hello (closed, locked, gone) drops off after PEER_TTL.
PEERS = {}  # id -> {"name", "tab", "seen", "since", "tailscale"}
PEER_TTL = 45
PEER_TABS = {"tabLive", "tabCam", "tabAudio", "tabButtons"}
_peers_lock = threading.Lock()


def peers_hello(form, tailscale=False, now=None):
    """Note this page and return the others: [{"id", "name", "tab", "ago", "since", "tailscale"}], newest first.
    form = {"id", "name", "tab", "away"}; "away" (the page was hidden or closed) takes it off the list at once."""
    now = time.time() if now is None else now
    pid = str(form.get("id") or "")
    if not re.fullmatch(r"[A-Za-z0-9_-]{8,40}", pid):
        raise ValueError("bad id")
    name = re.sub(r"\s+", " ", str(form.get("name") or "")).strip()[:40] or "A phone"
    tab = form.get("tab") if form.get("tab") in PEER_TABS else None
    with _peers_lock:
        for k in [k for k, p in PEERS.items() if now - p["seen"] > PEER_TTL]:
            del PEERS[k]
        if form.get("away"):
            PEERS.pop(pid, None)
        else:
            if pid not in PEERS and len(PEERS) >= 64:  # a flood can't grow it without end
                del PEERS[min(PEERS, key=lambda k: PEERS[k]["seen"])]
            p = PEERS.setdefault(pid, {"since": now})
            p.update(name=name, tab=tab, seen=now, tailscale=bool(tailscale))
        return sorted(({"id": k, "name": p["name"], "tab": p["tab"], "ago": int(now - p["seen"]),
                        "since": int(now - p["since"]), "tailscale": p["tailscale"]}
                       for k, p in PEERS.items() if k != pid), key=lambda p: p["since"])

_csp = {"mtime": None, "value": ""}


def csp():
    """Content-Security-Policy for the app. Scripts only from this server (www/js), so a scene or source name that
    slipped past esc() still couldn't run code; an inline <script> in index.html, if one is ever added, is allowed
    by its SHA-256 (worked out again whenever index.html changes).
    Styles stay inline-able (the page sets style="" in its markup); pictures come as data: URLs from OBS; the
    websocket may go to whatever host and port the phone's Connection settings name."""
    path = os.path.join(ROOT, "index.html")
    try:
        mtime = os.path.getmtime(path)
        if mtime != _csp["mtime"]:
            with open(path, "rb") as f:
                html = f.read().replace(b"\r\n", b"\n").replace(b"\r", b"\n")  # as the browser's parser sees it
            hashes = " ".join("'sha256-%s'" % base64.b64encode(hashlib.sha256(m).digest()).decode()
                              for m in re.findall(rb"<script>(.*?)</script>", html, re.S))
            _csp["value"] = ("default-src 'self'; script-src 'self' %s; style-src 'self' 'unsafe-inline'; "
                             "img-src 'self' data: blob:; connect-src 'self' ws: wss:; media-src 'self' blob:; "
                             "object-src 'none'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'" % hashes)
            _csp["mtime"] = mtime
    except OSError:
        pass
    return _csp["value"]


# ---- accounts (docs/AUTH-DESIGN.md) ----
# Every request needs a signed-in session (Handler.gate), apart from the PUBLIC files the sign-in page needs and the
# setup window's own LOCAL_ONLY calls. Users are managed in the setup window, on the PC only; the server re-reads them
# when they change. Phones reach OBS only through /ws, where the server logs in to OBS for them (ws_login).
SETTINGS_FILE = os.path.join(paths.DATA, "settings.json")
_settings = {"sig": None, "value": None}


def settings():
    """settings.json in the data folder (also the setup window's: the port lives there). If it can't be read, the
    last copy that could be is used, else none (every default)."""
    try:
        st = os.stat(SETTINGS_FILE)
    except FileNotFoundError:
        return {}
    except OSError:
        st = None
    sig = st and (st.st_mtime_ns, st.st_size)
    if sig is None or sig != _settings["sig"]:
        try:
            with open(SETTINGS_FILE, encoding="utf-8") as f:
                value = json.load(f)
            if not isinstance(value, dict):
                raise ValueError
            _settings.update(sig=sig, value=value)
        except (OSError, ValueError):  # being rewritten by the setup window this instant, or damaged
            if _settings["value"] is None:
                return {}
    return _settings["value"]


_store = {"accounts": None}
_store_lock = threading.Lock()


def store():
    """The server's one Accounts: one hash slot and one set of throttles for every request."""
    with _store_lock:
        if _store["accounts"] is None:
            _store["accounts"] = accounts.Accounts()
        return _store["accounts"]


# What a signed-out phone may fetch: the sign-in page and what it needs. Exact paths only; anything else is signed-in.
PUBLIC_GET = {"/login.html", "/js/login.js", "/app.css", "/manifest.webmanifest", "/sw.js", "/icon.svg",
              "/icon-192.png", "/icon-512.png", "/icon-maskable-512.png", "/apple-touch-icon.png", "/favicon.ico",
              "/api/health", "/api/session"}
PUBLIC_POST = {"/api/login", "/api/logout"}
# The setup window's calls: a program on this PC (Handler.local) needs no session for them. /api/phones and /api/quit
# are refused to anyone else; /api/version and /api/update also serve signed-in phones (the app's Settings).
LOCAL_ONLY = {"/api/phones", "/api/quit", "/api/version", "/api/update"}
# Shown instead of www/login.html if a copy has none. Always 200: setup's start-up check (core.test_page) asks for /.
LOGIN_MISSING = (b"<!DOCTYPE html><meta charset=utf-8><meta name=viewport content='width=device-width'>"
                 b"<title>OBS Remote</title><p>Sign-in is turned on, but this copy of OBS Remote has no sign-in page. "
                 b"Update OBS Remote on the PC.</p>")
TAILSCALE_V4 = ipaddress.ip_network("100.64.0.0/10")


WS_MAX = 1 << 20  # largest login message ws_login will read


def ws_read(sock, buf):
    """One whole websocket frame: (first byte, unmasked payload, bytes read past it). buf: bytes already read."""
    def need(n):
        nonlocal buf
        while len(buf) < n:
            chunk = sock.recv(65536)
            if not chunk:
                raise OSError("closed")
            buf += chunk
    need(2)
    n, i = buf[1] & 0x7F, 2
    if n == 126:
        need(4)
        n, i = struct.unpack(">H", buf[2:4])[0], 4
    elif n == 127:
        need(10)
        n, i = struct.unpack(">Q", buf[2:10])[0], 10
    if n > WS_MAX:
        raise ValueError("frame too big")
    mask = None
    if buf[1] & 0x80:
        need(i + 4)
        mask, i = buf[i:i + 4], i + 4
    need(i + n)
    payload = buf[i:i + n]
    if mask:
        payload = bytes(b ^ mask[k % 4] for k, b in enumerate(payload))
    return buf[0], payload, buf[i + n:]


def ws_frame(payload, masked):
    """One final text frame. Frames to a server must be masked; frames to a browser must not."""
    n = len(payload)
    head = bytes([0x81])
    flag = 0x80 if masked else 0
    if n < 126:
        head += bytes([flag | n])
    elif n < 65536:
        head += bytes([flag | 126]) + struct.pack(">H", n)
    else:
        head += bytes([flag | 127]) + struct.pack(">Q", n)
    if not masked:
        return head + payload
    mask = os.urandom(4)
    return head + mask + bytes(b ^ mask[k % 4] for k, b in enumerate(payload))


def private_client(ip):
    """Is this address on a private network, the PC itself, or the tailnet? (The LAN listener's guard rail.)"""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    addr = getattr(addr, "ipv4_mapped", None) or addr
    return addr.is_private or addr.is_loopback or addr in TAILSCALE_V4


class Handler(http.server.SimpleHTTPRequestHandler):
    user = None             # the signed-in user, {"username", "remember"}, once gate() has run
    extra_headers = ()      # sent by end_headers(): a refreshed session cookie
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".webmanifest": "application/manifest+json", ".svg": "image/svg+xml"}

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        # No other site may frame the app (a framed TAKE or Start OBS button could be clicked through a disguise).
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        if csp():
            self.send_header("Content-Security-Policy", csp())
        for name, value in self.extra_headers:
            self.send_header(name, value)
        super().end_headers()

    def send_json(self, code, obj, headers=()):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        for name, value in headers:
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)

    def signed_in(self):
        """For the PC's own actions (Listen, Start OBS, Go live, Update): a signed-in person, not a program on this PC
        let through as LOCAL_ONLY. The gate has already asked; this answers 401 if not."""
        if not self.user:
            self.send_json(401, {"error": "Sign in"})
        return bool(self.user)

    @property
    def via_tailnet(self):
        """Did this come through `tailscale serve` (the https address)? It has its own listener on 127.0.0.1
        (TAILNET_PORT), so it can't be told apart from a program on this PC by address."""
        return getattr(self.server, "tailnet", False)

    def local(self):
        """A program on this PC (the setup window, the installer), not a phone."""
        return self.client_address[0].startswith("127.") and not self.via_tailnet

    def over_tailscale(self):
        """Did this phone come over Tailscale? See /api/net."""
        try:
            ip = ipaddress.ip_address(self.client_address[0])
            ip = getattr(ip, "ipv4_mapped", None) or ip
            return self.via_tailnet or (ip in ipaddress.ip_network("100.64.0.0/10") or ip in ipaddress.ip_network("fd7a:115c:a1e0::/48")
                    or (not ip.is_loopback and str(ip) in own_addresses()
                        and not local_client(str(ip), self.client_address[1], self.server.server_address[1])))
        except ValueError:
            return False

    def note_phone(self, tailscale=None, name=None):
        """Remember which phones used the app lately, for the setup window's "phone connected" line."""
        ip = self.client_address[0]
        if self.via_tailnet:  # tailscale serve passes the phone's own address on
            ip = self.client_ip() or "tailnet"
            tailscale = True
        if ip.startswith("::ffff:"):
            ip = ip[7:]
        if ip.startswith("127.") or ip == "::1":
            return
        p = PHONES.setdefault(ip, {"tailscale": False})
        p["seen"] = time.time()
        if tailscale is not None:
            p["tailscale"] = tailscale
        if name:
            p["name"] = name

    # ---- guard rails, sign-in and the gate (docs/AUTH-DESIGN.md §6-§8) ----

    def client_ip(self):
        """The phone's address: the socket's on the LAN listener. On the tailnet listener every connection comes from
        tailscale serve, which puts the phone's address in X-Forwarded-For, replacing any the phone sent."""
        if self.via_tailnet:
            return (self.headers.get("X-Forwarded-For") or "").split(",")[-1].strip()
        ip = self.client_address[0]
        return ip[7:] if ip.startswith("::ffff:") else ip

    def refuse(self, why):
        """403 with a reason: JSON for the app's calls, one line of text for a person in a browser."""
        if self.path.startswith("/api/") or self.path.split("?")[0] == "/ws":
            self.send_json(403, {"error": why})
        else:
            body = ("<!DOCTYPE html><meta charset=utf-8><title>OBS Remote</title><p>%s</p>" % why).encode("utf-8")
            self.send_response(403)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)
        return True

    def refused(self):
        """The listener guard rail, before sign-in is even asked. True once answered.
        LAN listener: only private addresses, the tailnet and this PC (catches a router port-forward of the plain-http
        port). The tailnet listener only hears tailscale serve, and everything there signs in."""
        if not self.via_tailnet and not private_client(self.client_address[0]):
            return self.refuse("Reach OBS Remote over its https address.")
        return False

    def origin_ok(self):
        """Did a page from this server send it? Stops another site using a signed-in browser's cookie, which matters
        most for /ws: a websocket isn't covered by CORS. Browsers always send Origin on POSTs and websockets; a request
        without one is only accepted from a program on this PC (the setup window). tailscale serve passes Host on as
        the browser sent it, so the comparison holds on the https address too."""
        origin = self.headers.get("Origin")
        if not origin:
            return self.local()
        host = urllib.parse.urlsplit(origin).netloc.lower()
        return bool(host) and host == (self.headers.get("Host") or "").lower()

    def cookie(self, name):
        c = http.cookies.SimpleCookie()
        try:
            c.load(self.headers.get("Cookie") or "")
        except http.cookies.CookieError:
            return None
        return c[name].value if name in c else None

    def cookie_header(self, name, value, max_age=None):
        """HttpOnly and SameSite=Strict always; Secure on the https address (a Secure cookie is dropped on plain http).
        No max_age: a session cookie, gone when the browser closes."""
        parts = ["%s=%s" % (name, value), "Path=/", "HttpOnly", "SameSite=Strict"]
        if max_age is not None:
            parts.append("Max-Age=%d" % max_age)
        if self.via_tailnet:
            parts.append("Secure")
        return "; ".join(parts)

    def navigation(self, path):
        """Is a person opening a page (gets the sign-in page), rather than the app fetching something (gets 401)?"""
        if path.startswith("/api/") or path == "/ws":
            return False
        dest = self.headers.get("Sec-Fetch-Dest")
        if dest:
            return dest == "document"
        return path in ("/", "/index.html") or "text/html" in (self.headers.get("Accept") or "")

    def gate(self, method):
        """First thing for every request. True when it has already been answered (refused, or sent to sign in)."""
        self.extra_headers, self.user = [], None
        if self.refused():
            return True
        path = self.path.split("?")[0]
        if (method == "POST" or path == "/ws") and not self.origin_ok():
            self.send_json(403, {"error": "Not allowed"})
            return True
        if path in LOCAL_ONLY and self.local():
            return False
        token = self.cookie(accounts.SESSION_COOKIE)
        self.user = store().session_user(token) if token else None
        if self.user:
            if self.user["remember"] and method == "GET" and self.navigation(path):
                # "Remember me" lasts 30 days from the last visit: give the cookie its 30 days again
                self.extra_headers.append(("Set-Cookie", self.cookie_header(accounts.SESSION_COOKIE, token,
                                                                            accounts.LONG_IDLE)))
            return False
        if path in (PUBLIC_POST if method == "POST" else PUBLIC_GET):
            return False
        if method != "POST" and self.navigation(path):
            self.serve_login()
        else:
            self.send_json(401, {"error": "Sign in"})
        return True

    def serve_login(self):
        """The sign-in page in place of whatever was asked for (200, not a redirect, so an installed app stays one)."""
        try:
            with open(os.path.join(ROOT, "login.html"), "rb") as f:
                body = f.read()
        except OSError:
            body = LOGIN_MISSING
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def sign_in_allowed(self):
        """Over https always; on the plain-http LAN address only while settings.json allows it (lan_http_login, on
        until there's an https address for everyone: docs/AUTH-DESIGN.md §9)."""
        return self.via_tailnet or settings().get("lan_http_login", True) is not False

    def api_login(self):
        if not self.sign_in_allowed():
            return self.send_json(403, {"error": "Sign in over OBS Remote's https address."})
        try:
            n = int(self.headers.get("Content-Length") or 0)
            if n > 4000:
                raise ValueError
            form = json.loads(self.rfile.read(n) or b"{}")
            if not isinstance(form, dict):
                raise ValueError
        except ValueError:
            return self.send_json(400, {"error": "Bad request"})
        r = store().login(form.get("username"), form.get("password"), self.client_ip(),
                          device=self.cookie(accounts.DEVICE_COOKIE), remember=form.get("remember") is True)
        if not r.ok:
            return self.send_json(r.status, {"error": r.error},
                                  [("Retry-After", str(r.retry_after))] if r.retry_after else [])
        self.send_json(200, {"ok": True, "user": r.username}, [
            ("Set-Cookie", self.cookie_header(accounts.SESSION_COOKIE, r.token,
                                              accounts.LONG_IDLE if r.remember else None)),
            ("Set-Cookie", self.cookie_header(accounts.DEVICE_COOKIE, r.device, accounts.DEVICE_MAX_AGE))])

    def api_logout(self):
        """End this browser's session. The device cookie stays: it only spares this phone the wrong-password waits."""
        token = self.cookie(accounts.SESSION_COOKIE)
        if token:
            try:
                store().logout(token)
            except accounts.AccountsError as e:
                return self.send_json(503, {"error": str(e)})
        self.send_json(200, {"ok": True}, [("Set-Cookie", self.cookie_header(accounts.SESSION_COOKIE, "", 0))])

    def do_HEAD(self):
        if self.gate("HEAD"):
            return
        super().do_HEAD()

    def do_GET(self):
        if self.gate("GET"):
            return
        path = self.path.split("?")[0]
        if path == "/ws":
            # every phone reaches OBS this way, signed in, on the LAN too (docs/AUTH-DESIGN.md §6)
            return self.ws_proxy()
        if path == "/api/health":
            return self.send_json(200, {"ok": True})
        if path == "/api/session":
            # for the sign-in page and the app: who is signed in, can this address sign in, and are there any users
            # yet (none: the sign-in page says to add one on the PC, rather than "wrong password")
            try:
                users = store().has_users()
            except accounts.AccountsError:
                users = True
            return self.send_json(200, {"accounts": True, "user": self.user and self.user["username"],
                                        "signIn": self.sign_in_allowed(), "users": users})
        if self.path.startswith("/api/") and not self.path.startswith("/api/phones"):
            self.note_phone()
        if self.path.split("?")[0] == "/api/phones":
            # Only for programs on this PC (the setup window): which phones used the app in the last hour.
            if not self.local():
                return self.send_json(403, {"error": "Not allowed"})
            now = time.time()
            return self.send_json(200, {"phones": sorted(
                ({"ip": ip, "ago": int(now - p["seen"]), "tailscale": p["tailscale"], "name": p.get("name")}
                 for ip, p in list(PHONES.items()) if now - p["seen"] < 3600), key=lambda p: p["ago"])})
        if self.path.split("?")[0] == "/api/version":
            # ?fresh=1 is the app's "Check for updates" button. GitHub allows 60 unauthenticated requests an
            # hour, so a fresh check still reuses an answer that is under 15 seconds old.
            fresh = "fresh=1" in self.path and time.time() - _latest["at"] > 15
            rel, cur = latest_release(fresh), local_version()
            return self.send_json(200, {"version": cur, "latest": rel and rel["version"],
                                        "notes": rel and rel["notes"], "url": rel and rel["url"],
                                        "update": bool(rel) and vtuple(rel["version"]) > vtuple(cur),
                                        "blocked": update_blocker()})
        if self.path.split("?")[0] == "/api/net":
            # How this phone reached the PC. Directly over Tailscale, it comes from a Tailscale address (100.64.0.0/10).
            # Through the installer's /32 route (the PC's LAN address, used from anywhere), Tailscale rewrites the
            # source to this PC's OWN LAN address (seen at SMIC, 2026-11-22). A phone really on the LAN never has
            # that address, so it means Tailscale too. A browser on this PC opening its LAN address looks the same, but
            # then a program here owns the other end of the connection (local_client); routed traffic has none.
            ts = self.over_tailscale()
            self.note_phone(ts)
            return self.send_json(200, {"tailscale": ts})
        if self.path.split("?")[0] == "/api/youtube":
            # Is a YouTube broadcast already set up in OBS (Manage Broadcast on the PC)? Then Start stream just starts.
            return self.send_json(200, {"ready": youtube.broadcast_ready()})
        if self.path.split("?")[0] == "/api/autofix":
            return self.send_json(200, {**autofix.STATE, "events": list(autofix.EVENTS)})
        if self.path.split("?")[0] == "/api/mixer-hidden":
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            return self.send_json(200, {"hidden": mixer_hidden((q.get("collection") or [""])[0])})
        if self.path.split("?")[0] == "/api/dock-buttons":
            q = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query)
            return self.send_json(200, {"buttons": dock_buttons((q.get("collection") or [""])[0])})
        if self.path.split("?")[0] == "/api/obs":
            st = obs_state_cached()
            st.pop("pids", None)
            return self.send_json(200, {**st, "canStart": bool(obs_exe()), "forceAfter": FORCE_AFTER})
        if self.path.split("?")[0] == "/api/listen-state":
            dev = listen.STATE["device"]
            if not dev and os.name == "nt":
                try:
                    dev = listen.STATE["device"] = listen.monitoring_device()[1]
                except Exception:
                    pass
            return self.send_json(200, {"device": dev, "error": listen.STATE["error"],
                                        "listeners": len(listen.LISTENERS), "supported": os.name == "nt"})
        if self.path.split("?")[0] == "/api/listen":
            return self.listen()
        return super().do_GET()

    def ws_proxy(self):
        """Every phone's way to OBS, signed in (the gate has checked): ws://<this server>/ws on the LAN, wss:// on the
        https address (tailscale serve turns it into ws:// to the tailnet listener). OBS's own port is closed to the
        network (setup's firewall rule), so there's no other way in. The server logs in to OBS for the phone
        (ws_login), then passes the bytes on to obs-websocket on this PC both ways, untouched; ws_watch closes the
        connection when the session ends."""
        if (self.headers.get("Upgrade") or "").lower() != "websocket":
            return self.send_json(400, {"error": "Websocket only"})
        try:
            with open(autofix.WS_CONFIG, encoding="utf-8") as f:
                port = int(json.load(f).get("server_port") or 4455)
        except (OSError, ValueError):
            port = 4455
        try:
            up = socket.create_connection(("127.0.0.1", port), timeout=5)
        except OSError:
            return self.send_json(502, {"error": "OBS isn't answering"})
        up.settimeout(None)
        # OBS needs none of these; and no compression, so the login messages (ws_login) can be read and rewritten
        skip = {"host", "x-forwarded-for", "x-forwarded-host", "x-forwarded-proto", "cookie", "sec-websocket-extensions"}
        head = ["GET / HTTP/1.1", "Host: 127.0.0.1:%d" % port]
        head += ["%s: %s" % (k, v) for k, v in self.headers.items() if k.lower() not in skip and not k.lower().startswith("tailscale-")]
        up.sendall(("\r\n".join(head) + "\r\n\r\n").encode("latin-1"))
        self.close_connection = True
        down = self.connection
        down.settimeout(None)
        stop = threading.Event()
        try:
            if not self.ws_login(up, down):
                up.close()
                return
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            up.close()
            return
        token = self.cookie(accounts.SESSION_COOKIE)
        threading.Thread(target=self.ws_watch, args=(token, up, down, stop), daemon=True).start()

        def pipe(src, dst):
            try:
                while True:
                    data = src.recv(65536)
                    if not data:
                        break
                    dst.sendall(data)
            except OSError:
                pass
            for sock in (src, dst):
                try:
                    sock.shutdown(socket.SHUT_RDWR)
                except OSError:
                    pass

        t = threading.Thread(target=pipe, args=(up, down), daemon=True)
        t.start()
        pipe(down, up)
        stop.set()
        t.join(5)
        up.close()

    def ws_login(self, up, down):
        """With accounts on, log in to OBS for the signed-in phone: its session is the proof, so it never needs OBS's
        password (which never leaves the PC). OBS's greeting (op 0 Hello) goes to the phone without its
        authentication challenge, so the phone sends its Identify (op 1) without an answer; the answer is added here.
        After that the connection is passed through untouched. False if it couldn't be set up (closed by then)."""
        buf = b""
        while b"\r\n\r\n" not in buf:  # OBS's answer to the upgrade (101), passed on as it is
            chunk = up.recv(65536)
            if not chunk:
                return False
            buf += chunk
        head, _, buf = buf.partition(b"\r\n\r\n")
        down.sendall(head + b"\r\n\r\n")
        if b" 101 " not in head.split(b"\r\n")[0] + b" ":
            down.sendall(buf)
            return False
        b0, hello, buf = ws_read(up, buf)
        hello = json.loads(hello)
        if b0 != 0x81 or hello.get("op") != 0:
            return False
        challenge = hello["d"].pop("authentication", None)
        down.sendall(ws_frame(json.dumps(hello).encode(), masked=False) + buf)
        b0, ident, rest = ws_read(down, b"")
        ident = json.loads(ident)
        if b0 != 0x81 or ident.get("op") != 1:
            return False
        if challenge:
            password = auth.obs_password() or ""
            secret = base64.b64encode(hashlib.sha256((password + challenge["salt"]).encode()).digest()).decode()
            ident["d"]["authentication"] = base64.b64encode(
                hashlib.sha256((secret + challenge["challenge"]).encode()).digest()).decode()
        up.sendall(ws_frame(json.dumps(ident).encode(), masked=True) + rest)
        return True

    @staticmethod
    def ws_watch(token, up, down, stop, every=30):
        """End an OBS connection once its session has (signed out, disabled, removed, expired): a websocket, once
        open, would otherwise outlive it."""
        while not stop.wait(every):
            try:
                ok = bool(token) and store().session_user(token) is not None
            except accounts.AccountsError:
                ok = False  # can't tell: fail closed (the phone reconnects, and the gate decides afresh)
            if not ok:
                for sock in (up, down):
                    try:
                        sock.shutdown(socket.SHUT_RDWR)
                    except OSError:
                        pass
                return

    def listen(self):
        """Stream what OBS monitors as raw 24 kHz mono s16le until the phone stops (see listen.py)."""
        if os.name != "nt":
            return self.send_json(501, {"error": "Listening needs Windows"})
        if not self.signed_in():
            return
        q = listen.subscribe()
        try:
            self.send_response(200)
            self.send_header("Content-Type", "application/octet-stream")
            self.end_headers()
            self.close_connection = True
            while True:
                try:
                    pcm = q.get(timeout=5)
                except queue.Empty:
                    break
                if pcm is None:  # capture failed; the phone reads why from /api/listen-state
                    break
                self.wfile.write(pcm)
                self.wfile.flush()
        except OSError:  # the phone went away
            pass
        finally:
            listen.unsubscribe(q)

    def do_POST(self):
        if self.gate("POST"):
            return
        # The custom header can't be sent cross-site without a CORS preflight, which this server never allows,
        # so only the app's own page can start an update or OBS.
        if self.headers.get("X-OBS-Remote") != "1":
            return self.send_json(403, {"error": "Not allowed"})
        if self.path == "/api/login":
            return self.api_login()
        if self.path == "/api/logout":
            return self.api_logout()
        if self.path == "/api/obs/start":
            if not self.signed_in():
                return
            try:
                n = int(self.headers.get("Content-Length") or 0)
                force = bool(json.loads(self.rfile.read(n) or b"{}").get("force")) if n else False
            except (ValueError, AttributeError):
                force = False
            st = obs_state()
            if st["running"]:
                # Only a copy that is stuck closing (no window, websocket shut, long enough) may be ended from here.
                # A working OBS is never killed.
                if not (force and st.get("closing") and st.get("stuckFor", 0) >= FORCE_AFTER):
                    return self.send_json(409, {"error": "OBS is already running"})
                if not end_stuck_obs(st):
                    return self.send_json(500, {"error": "The stuck copy of OBS wouldn't close"})
            _state_cache["value"] = None  # the next GET /api/obs looks again
            try:
                start_obs()
            except OSError as e:
                return self.send_json(500, {"error": str(e)})
            return self.send_json(200, {"ok": True})
        if self.path == "/api/hello":
            # Who else has the app open (PEERS). Same key as Listen: only phones that know OBS's password are
            # listed, and only they see the list.
            if not self.signed_in():
                return
            try:
                form = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 2000)) or b"{}")
                if not isinstance(form, dict):
                    raise ValueError
                others = peers_hello(form, tailscale=self.over_tailscale())
            except ValueError:
                return self.send_json(400, {"error": "Bad request"})
            self.note_phone(name=str(form.get("name") or "")[:40] or None)
            return self.send_json(200, {"others": others})
        if self.path == "/api/youtube/golive":
            # Fills in OBS's YouTube Broadcast Setup dialog on this PC (youtube.py). Needs a signed-in phone, as Start OBS does.
            if not self.signed_in():
                return
            try:
                form = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 20000)) or b"{}")
            except ValueError:
                return self.send_json(400, {"error": "Bad request"})
            r = youtube.go_live(form if isinstance(form, dict) else {})
            return self.send_json(200 if r.get("ok") else 409, r)
        if self.path == "/api/quit":
            # Only for programs on this PC (setup, the installer): stop cleanly, so the tray icon goes too.
            if not self.local():
                return self.send_json(403, {"error": "Not allowed"})
            self.send_json(200, {"ok": True})
            threading.Thread(target=self.server.shutdown).start()
            return
        if self.path != "/api/update":
            return self.send_json(403, {"error": "Not allowed"})
        # A signed-in phone, or the setup window on this PC: nothing else may restart the server mid-service.
        if not self.local() and not self.signed_in():
            return
        why = update_blocker() or obs_live()
        if why:
            return self.send_json(409, {"error": why})
        try:
            v = install_update()
        except Exception as e:  # report any failure to the phone; the old files stay unless replaced
            return self.send_json(500, {"error": f"Update failed: {e}"})
        _latest["at"] = 0
        self.send_json(200, {"ok": True, "version": v})
        if not INSTALLED:  # an installed copy is restarted by the installer
            restart_later(self.server)

    def log_message(self, fmt, *args):  # quiet: one line per page load only
        if self.path in ("/", "/index.html") and sys.stderr:
            sys.stderr.write("%s  %s\n" % (self.address_string(), fmt % args))


def lan_ips():
    """This PC's LAN addresses, best guess first."""
    ips = []
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))  # UDP connect sends nothing; it only picks the outgoing interface
        ips.append(s.getsockname()[0])
    except OSError:
        pass
    finally:
        s.close()
    try:
        for ip in socket.gethostbyname_ex(socket.gethostname())[2]:
            if ip not in ips and not ip.startswith(("127.", "169.254.")):
                ips.append(ip)
    except OSError:
        pass
    return ips or ["127.0.0.1"]


def local_client(ip, port, server_port):
    """Did a program on this PC (other than Tailscale) open the connection from ip:port to our server_port?
    Looks it up in Windows' TCP table (GetExtendedTcpTable, with owning process). False when there's no such
    socket (traffic routed in by Tailscale arrives with no local socket behind it), when Tailscale owns it, or off
    Windows / on any error, which keeps the old answer ("via Tailscale")."""
    if os.name != "nt":
        return False
    try:
        import ctypes
        from ctypes import wintypes
        iphlp, k32 = ctypes.WinDLL("iphlpapi"), ctypes.WinDLL("kernel32")
        size = wintypes.DWORD(0)
        iphlp.GetExtendedTcpTable(None, ctypes.byref(size), False, 2, 5, 0)  # AF_INET, TCP_TABLE_OWNER_PID_ALL
        buf = ctypes.create_string_buffer(size.value + 4096)
        size.value = len(buf)
        if iphlp.GetExtendedTcpTable(buf, ctypes.byref(size), False, 2, 5, 0) != 0:
            return False
        n = ctypes.cast(buf, ctypes.POINTER(wintypes.DWORD))[0]
        rows = ctypes.cast(ctypes.byref(buf, 4), ctypes.POINTER(wintypes.DWORD * 6))  # state, laddr, lport, raddr, rport, pid
        want = (socket.inet_aton(ip), socket.htons(port), socket.htons(server_port))
        for i in range(n):
            _state, laddr, lport, _raddr, rport, pid = rows[i]
            if (struct.pack("<I", laddr), lport & 0xFFFF, rport & 0xFFFF) != want:
                continue
            h = k32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
            name = ""
            if h:
                path, plen = ctypes.create_unicode_buffer(520), wintypes.DWORD(520)
                if k32.QueryFullProcessImageNameW(h, 0, path, ctypes.byref(plen)):
                    name = os.path.basename(path.value).lower()
                k32.CloseHandle(h)
            return not name.startswith("tailscale")
        return False
    except Exception:
        return False


_own = {"at": 0.0, "ips": set()}
def own_addresses():
    """lan_ips() as a set, re-read at most once a minute (the address can change, e.g. a new DHCP lease)."""
    if time.time() - _own["at"] > 60:
        _own["ips"], _own["at"] = set(lan_ips()), time.time()
    return _own["ips"]


if __name__ == "__main__" and UPDATE_ONLY:
    why = update_blocker()
    if why:
        sys.exit(why)
    print(f"Updating OBS Remote {local_version()} from GitHub {UPDATE_TAG or 'latest release'}...")
    print(f"Now at version {install_update(UPDATE_TAG)}. Run Install.bat to restart it.")
    sys.exit(0)

class Server(http.server.ThreadingHTTPServer):
    # http.server turns on SO_REUSEADDR. On Windows that lets this server share a port another program already
    # listens on, and that program then gets the requests (seen: a stray Python script answering 501 on 8765).
    # Without it, Windows refuses a taken port, and the error below says so.
    allow_reuse_address = os.name != "nt"
    allow_reuse_port = False
    # Connections waiting to be accepted. The default, 5, is too few for the https address: browsers ask for the
    # app's files all at once over HTTP/2, tailscale serve opens a connection to this server for each, and the ones
    # past the queue are refused (Tailscale answers 502; seen 2026-12-09 with 13 files).
    request_queue_size = 64


# The https address: `tailscale serve` (set up from the setup window) forwards https://<PC>.<tailnet>.ts.net/ to this
# second listener, which only this PC can reach. Everything arriving on it is a phone on the tailnet, even though it
# comes from 127.0.0.1, so local-only requests (/api/quit, /api/phones) are refused there (Handler.local).
TAILNET_PORT = int(os.environ.get("OBS_REMOTE_TAILNET_PORT") or (PORT + 10000 if PORT + 10000 < 65536 else PORT - 10000))


def start_tailnet(seconds=30):
    """Serve the tailnet listener from a thread, retrying while a copy that's restarting still holds the port.
    Returns the thread (the server, once bound, is its .srv)."""
    def run():
        for _ in range(seconds * 2):
            try:
                t.srv = Server(("127.0.0.1", TAILNET_PORT), functools.partial(Handler, directory=ROOT))
                break
            except OSError:
                time.sleep(0.5)
        else:
            return  # the https address won't work; the LAN address is unaffected
        t.srv.tailnet = True
        t.srv.serve_forever()
    t = threading.Thread(target=run, name="tailnet", daemon=True)
    t.srv = None
    t.start()
    return t


def port_taken():
    """Is something already answering on this port? (Catches a program bound to 127.0.0.1 only.)"""
    try:
        socket.create_connection(("127.0.0.1", PORT), timeout=0.5).close()
        return True
    except OSError:
        return False


if __name__ == "__main__":
    srv, err = None, None
    for attempt in range(20):  # after an update the old copy may still be letting go of the port
        try:
            if port_taken():
                raise OSError("another program is answering on it")
            srv = Server(("0.0.0.0", PORT), functools.partial(Handler, directory=ROOT))
            break
        except OSError as e:
            err = e
            time.sleep(0.5)
    if srv is None:
        sys.exit(f"Can't use port {PORT}: {err}. Close the program using it, or run Install.bat -Port 8766.")
    autofix.start()
    youtube.start()
    tailnet = start_tailnet()

    def tray_state():
        rel, cur = _latest["release"], local_version()  # only what a phone's update check already fetched
        now = time.time()
        return {"version": cur, "obs": bool(autofix.STATE.get("running")), "events": list(autofix.EVENTS),
                "phones": sum(1 for p in list(PHONES.values()) if now - p.get("seen", 0) < 120),
                "update": rel["version"] if rel and vtuple(rel["version"]) > vtuple(cur) else None}

    def tray_restart():
        RESTART.set()
        threading.Thread(target=srv.shutdown).start()

    def tray_start_obs():
        try:
            start_obs()
        except OSError:
            pass

    icon = tray.start({
        "state": tray_state, "obs_running": obs_running, "start_obs": tray_start_obs, "restart": tray_restart,
        "stop": lambda: threading.Thread(target=srv.shutdown).start(),
        "open_panel": lambda: subprocess.Popen([sys.executable, os.path.join(HERE, "setup", "core.py"), "panel"],
                                               cwd=HERE, close_fds=True, creationflags=0x00000008 | 0x00000200),
    })
    if sys.stdout:
        print("OBS Remote is running. On your phone (same Wi-Fi), open:")
        for ip in lan_ips():
            print(f"    http://{ip}:{PORT}/")
        print("Press Ctrl+C to stop.")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    srv.server_close()
    if tailnet.srv:  # let a restarted copy have the port at once
        tailnet.srv.shutdown()
        tailnet.srv.server_close()
    if icon:
        icon.close()
    if RESTART.is_set():
        relaunch()
