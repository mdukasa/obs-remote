"""One obs-websocket connection for everything the server asks OBS (Python standard library only).

The camera watcher (autofix.py), the YouTube watcher and Go live (youtube.py), Listen's device lookup (listen.py)
and the update's "is OBS live?" check (server.obs_live) used to open a connection each. They now share this one,
so OBS sees a single client from the server, and nothing logs in again for every question.

    import obsconn
    obsconn.OBS.call("GetStreamStatus")      # connects on first use, and again after OBS restarts

Requests are sent one at a time (a lock around each request and its answer); the client subscribes to no events,
so every message it reads is an answer. A request OBS refuses raises RuntimeError and keeps the connection; anything
else (OBS closed, a timeout, a wrong password) drops it, and the next call connects afresh.
"""
import json
import os
import threading

import autofix


class Shared:
    def __init__(self, host=None, timeout=15):
        self.host = host or os.environ.get("OBS_REMOTE_OBS_HOST", "127.0.0.1")
        self.timeout = timeout
        self._obs = None
        self._lock = threading.RLock()

    def _connect(self):
        with open(autofix.WS_CONFIG, encoding="utf-8") as f:
            cfg = json.load(f)
        if not cfg.get("server_enabled"):
            raise OSError("OBS WebSocket server is off")
        pw = cfg.get("server_password", "") if cfg.get("auth_required", True) else ""
        return autofix.OBS(self.host, int(cfg.get("server_port", 4455)), pw, timeout=self.timeout)

    def call(self, request, data=None):
        with self._lock:
            if self._obs is None:
                self._obs = self._connect()
            try:
                return self._obs.call(request, data)
            except RuntimeError:  # OBS answered "no": the connection is fine
                raise
            except Exception:
                self.reset()
                raise

    @property
    def connected(self):
        return self._obs is not None

    def reset(self):
        """Drop the connection; the next call makes a new one."""
        with self._lock:
            if self._obs:
                self._obs.close()
            self._obs = None


OBS = Shared()
