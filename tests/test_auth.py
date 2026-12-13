import json
import os
import tempfile
import unittest
from unittest import mock

import support  # noqa: F401  (paths first)
import auth


class ObsPasswordTests(unittest.TestCase):
    """auth.obs_password: what the server logs in to OBS with (server.py ws_login)."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        folder = os.path.join(self.tmp.name, "obs-studio", "plugin_config", "obs-websocket")
        os.makedirs(folder)
        self.path = os.path.join(folder, "config.json")
        env = mock.patch.dict(os.environ, {"APPDATA": self.tmp.name})
        env.start()
        self.addCleanup(env.stop)

    def write(self, cfg):
        with open(self.path, "w", encoding="utf-8") as f:
            json.dump(cfg, f)

    def test_password(self):
        self.write({"auth_required": True, "server_password": "p w"})
        self.assertEqual(auth.obs_password(), "p w")

    def test_no_password_asked(self):
        self.write({"auth_required": False, "server_password": "ignored"})
        self.assertIsNone(auth.obs_password())

    def test_missing_file_raises(self):
        with self.assertRaises(OSError):
            auth.obs_password()

    def test_no_challenge_left(self):
        # the one-time challenge (X-OBS-Remote-Key) went with the QR code's OBS password
        self.assertFalse(hasattr(auth, "challenge") or hasattr(auth, "check"))


if __name__ == "__main__":
    unittest.main()
