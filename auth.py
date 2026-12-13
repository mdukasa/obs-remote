"""OBS's websocket password, read on the PC. The server uses it to log in to OBS for signed-in phones (server.py
ws_login); it never leaves the PC. People sign in with their own accounts (accounts.py).

Up to 1.17 phones held this password themselves (in the QR code) and proved it to the server with a one-time
challenge for the PC's own actions; sign-in replaced both.
"""
import json
import os


def obs_password():
    """OBS's websocket password, or None when OBS asks for none. Raises OSError if it can't be read."""
    path = os.path.join(os.environ.get("APPDATA", ""), "obs-studio", "plugin_config", "obs-websocket", "config.json")
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    return cfg.get("server_password", "") if cfg.get("auth_required", True) else None
