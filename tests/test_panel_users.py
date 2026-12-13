"""The setup window's Sign-in section (setup/panel.py): the users, managed only on the PC."""
import http.client
import json
import os
import shutil
import tempfile
import threading
import unittest
from unittest import mock

import support  # noqa: F401  (paths first: a temporary data folder)
import accounts
import core
import panel
import paths

FAST = (2 ** 4, 8, 1)
SETTINGS = paths.data("settings.json")


class PanelCase(unittest.TestCase):
    def setUp(self):
        folder = tempfile.mkdtemp(prefix="obs-remote-panel-")
        self.addCleanup(shutil.rmtree, folder, True)
        self.acc = accounts.Accounts(folder, params=FAST)
        p = mock.patch.dict(panel._acc, {"a": self.acc})
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(self.clear)
        self.clear()

    @staticmethod
    def clear():
        if os.path.exists(SETTINGS):
            os.remove(SETTINGS)

    def op(self, op, username="imam", **kw):
        return panel.user_op(dict(op=op, username=username, **kw))


class UserOpTests(PanelCase):
    def test_add_and_manage(self):
        self.assertIn("Added imam", self.op("add", "Imam", password="pw one"))  # names are stored lower-case
        self.assertTrue(self.acc.login("imam", "pw one", "192.168.1.5").ok)
        self.op("password", password="pw two")
        self.assertFalse(self.acc.login("imam", "pw one", "192.168.1.6").ok)
        r = self.acc.login("imam", "pw two", "192.168.1.7")
        self.op("signout")
        self.assertIsNone(self.acc.session_user(r.token))
        self.op("add", "second", password="pw three")  # someone else who can still sign in
        self.op("disable")
        self.assertTrue(self.acc.list_users()[0]["disabled"])
        self.op("enable")
        self.op("remove")
        self.assertEqual([u["username"] for u in self.acc.list_users()], ["second"])

    def test_mistakes_come_back_as_messages(self):
        self.op("add", password="x")
        for bad in (dict(op="add", username="imam", password="y"), dict(op="add", username="bad name", password="y"),
                    dict(op="add", username="new", password=""), dict(op="remove", username="nobody"),
                    dict(op="explode", username="imam")):
            with self.assertRaises(ValueError, msg=bad):
                panel.user_op(bad)

    def test_the_last_user_who_can_sign_in_is_kept(self):
        self.op("add", password="x")
        for op in ("disable", "remove"):
            with self.assertRaisesRegex(ValueError, "only user"):
                self.op(op)
        self.op("add", "second", password="y")
        self.op("disable")  # fine now: 'second' can still sign in
        with self.assertRaisesRegex(ValueError, "only user"):
            self.op("remove", "second")
        self.op("enable")
        self.op("remove", "second")

    def test_no_switch_left(self):
        self.assertNotIn("accounts_on", panel.ACTIONS)
        self.assertFalse(hasattr(panel, "act_accounts"))


class SettingsTests(PanelCase):
    def test_settings_write_is_whole(self):
        core.save_settings(port=8765)
        core.save_settings(lan_http_login=False)
        with open(SETTINGS, encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"port": 8765, "lan_http_login": False})
        self.assertEqual([n for n in os.listdir(os.path.dirname(SETTINGS)) if n.endswith(".tmp")], [])


class EndpointTests(PanelCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = panel.http.server.ThreadingHTTPServer(("127.0.0.1", 0), panel.Handler)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def post(self, body, token=None, raw=None):
        port = self.srv.server_address[1]
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        c.request("POST", "/api/users", body=raw if raw is not None else json.dumps(body),
                  headers={"X-Token": panel.TOKEN if token is None else token, "Host": "127.0.0.1:%d" % port})
        r = c.getresponse()
        out = r.status, json.loads(r.read() or b"{}")
        c.close()
        return out

    def test_add_over_the_window_api(self):
        code, j = self.post({"op": "add", "username": "imam", "password": "pw"})
        self.assertEqual(code, 200, j)
        self.assertIn("Added imam", j["done"])
        code, j = self.post({"op": "add", "username": "imam", "password": "pw"})
        self.assertEqual((code, j["error"]), (400, "There is already a user called imam."))

    def test_needs_the_token(self):
        self.assertEqual(self.post({"op": "add", "username": "x", "password": "y"}, token="wrong")[0], 403)
        self.assertEqual(self.acc.list_users(), [])

    def test_bad_bodies(self):
        self.assertEqual(self.post(None, raw="[1]")[0], 400)
        self.assertEqual(self.post(None, raw="x" * 5000)[0], 400)

    def test_status_carries_the_users(self):
        self.op("add", password="x")
        s = panel.accounts_status()
        self.assertEqual(([u["username"] for u in s["users"]], s["error"]), (["imam"], None))
        self.assertNotIn("hash", json.dumps(s))


if __name__ == "__main__":
    unittest.main()
