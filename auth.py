"""Proof that a phone knows OBS's websocket password, for the server's own actions (Listen, Start OBS, Go live,
Update). Python standard library only.

The page is plain http://, so anything it sends can be seen on the network. Up to 1.14 it sent the same key every
time (base64(sha256("obs-remote-listen:" + password))): seen once, it worked for good. Now each action asks for a
one-time challenge first, the same way obs-websocket's own login works:

    GET /api/challenge                 -> {"nonce": N}       (valid for NONCE_TTL seconds, usable once)
    X-OBS-Remote-Key: N "." P          where P = base64(sha256(N + ":" + base64(sha256("obs-remote-listen:" + password))))

The password never crosses the network, and a captured header is useless: its nonce has been used.
"""
import base64
import hashlib
import hmac
import json
import os
import threading
import time

NONCE_TTL = 60      # seconds a challenge stays valid
MAX_NONCES = 256    # outstanding challenges kept; the oldest go first

_nonces = {}        # nonce -> when it was issued
_lock = threading.Lock()


def _b64sha(text):
    return base64.b64encode(hashlib.sha256(text.encode("utf-8")).digest()).decode()


def secret(password):
    """What the phone and the server both derive from the password; never sent itself."""
    return _b64sha("obs-remote-listen:" + password)


def proof(nonce, password):
    """The header value a phone sends (also used by the tests)."""
    return nonce + "." + _b64sha(nonce + ":" + secret(password))


def challenge():
    nonce = base64.urlsafe_b64encode(os.urandom(18)).decode()
    now = time.time()
    with _lock:
        for n, t in list(_nonces.items()):
            if now - t > NONCE_TTL:
                del _nonces[n]
        while len(_nonces) >= MAX_NONCES:
            del _nonces[min(_nonces, key=_nonces.get)]
        _nonces[nonce] = now
    return nonce


def obs_password():
    """OBS's websocket password, or None when OBS asks for none. Raises OSError if it can't be read."""
    path = os.path.join(os.environ.get("APPDATA", ""), "obs-studio", "plugin_config", "obs-websocket", "config.json")
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    return cfg.get("server_password", "") if cfg.get("auth_required", True) else None


def check(header, password=...):
    """None if the header proves the password, else why not (for the 403 reply). The nonce is used up either way."""
    if password is ...:
        try:
            password = obs_password()
        except (OSError, ValueError):
            return "Can't read OBS's websocket settings on the PC"
    if password is None:  # OBS itself asks for no password
        return None
    nonce, dot, sent = (header or "").partition(".")
    if not dot:
        # A page from before 1.15 (static key). It reloads by itself after an update; this covers one left open.
        return "OBS Remote was updated. Reload the page."
    with _lock:
        issued = _nonces.pop(nonce, None)
    if issued is None or time.time() - issued > NONCE_TTL:
        return "The request expired. Try again."
    if not hmac.compare_digest(sent.encode(), _b64sha(nonce + ":" + secret(password)).encode()):
        return "Wrong OBS websocket password"
    return None
