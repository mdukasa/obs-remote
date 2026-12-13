"""The https address's listener (server.TAILNET_PORT): what it refuses. /ws itself: tests/test_ws_login.py."""
import functools
import json
import os
import shutil
import socket
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

import support
import accounts
import autofix
import server


class TailnetTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        class Quiet(server.Handler):
            def log_message(self, *a):
                pass
        cls.lan = server.Server(("127.0.0.1", 0), functools.partial(Quiet, directory=server.ROOT))
        cls.ts = server.Server(("127.0.0.1", 0), functools.partial(Quiet, directory=server.ROOT))
        cls.ts.tailnet = True
        for s in (cls.lan, cls.ts):
            threading.Thread(target=s.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        for s in (cls.lan, cls.ts):
            s.shutdown()
            s.server_close()

    def setUp(self):
        folder = tempfile.mkdtemp(prefix="obs-remote-tailnet-")
        self.addCleanup(shutil.rmtree, folder, True)
        acc = accounts.Accounts(folder, params=(2 ** 4, 8, 1))
        acc.add_user("imam", "a test password")
        old, server._store["accounts"] = server._store["accounts"], acc
        self.addCleanup(server._store.__setitem__, "accounts", old)
        self.cookie = "%s=%s" % (accounts.SESSION_COOKIE, acc.login("imam", "a test password", "127.0.0.1").token)

    def url(self, srv, path):
        return "http://127.0.0.1:%d%s" % (srv.server_address[1], path)

    def req(self, srv, path, method="GET", headers=None, signed_in=True):
        headers = dict(headers or {})
        if signed_in:
            headers["Cookie"] = self.cookie
        r = urllib.request.Request(self.url(srv, path), method=method, headers=headers,
                                   data=b"" if method == "POST" else None)
        try:
            with urllib.request.urlopen(r, timeout=10) as res:
                return res.status, res.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_local_only_requests_refused_through_tailscale(self):
        self.assertEqual(self.req(self.lan, "/api/phones")[0], 200)
        self.assertEqual(self.req(self.ts, "/api/phones")[0], 403)  # even signed in
        self.assertEqual(self.req(self.ts, "/api/phones", signed_in=False)[0], 401)
        with mock.patch.object(server.http.server.ThreadingHTTPServer, "shutdown") as stop:
            self.assertEqual(self.req(self.ts, "/api/quit", "POST", {"X-OBS-Remote": "1"})[0], 403)
            stop.assert_not_called()

    def test_tailnet_counts_as_tailscale_and_notes_the_phone(self):
        server.PHONES.clear()
        code, body = self.req(self.ts, "/api/net", headers={"X-Forwarded-For": "100.101.102.103"})
        self.assertTrue(json.loads(body)["tailscale"])
        self.assertTrue(server.PHONES["100.101.102.103"]["tailscale"])
        self.assertFalse(json.loads(self.req(self.lan, "/api/net")[1])["tailscale"])

    def test_ws_on_both_listeners_signed_in_only(self):
        for srv in (self.lan, self.ts):
            origin = {"Origin": "http://127.0.0.1:%d" % srv.server_address[1]}  # this site's own page
            self.assertEqual(self.req(srv, "/ws", headers=origin)[0], 400)  # signed in, but not a websocket request
            self.assertEqual(self.req(srv, "/ws", headers=dict(origin, Upgrade="websocket"), signed_in=False)[0], 401)
        # no Origin: refused from the tailnet (a program on this PC, on the LAN listener, needs none)
        self.assertEqual(self.req(self.ts, "/ws", headers={"Upgrade": "websocket"})[0], 403)

    def test_ws_says_when_obs_is_closed(self):
        cfg = os.path.join(tempfile.mkdtemp(), "config.json")
        free = socket.socket()
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
        free.close()
        with open(cfg, "w") as f:
            json.dump({"server_port": port}, f)
        with mock.patch.object(autofix, "WS_CONFIG", cfg):
            code, _ = self.req(self.ts, "/ws", headers={"Upgrade": "websocket", "Connection": "Upgrade",
                                                        "Origin": "http://127.0.0.1:%d" % self.ts.server_address[1]})
        self.assertEqual(code, 502)

    def test_connection_queue_fits_the_whole_page(self):
        # Over https the browser fetches every file at once and tailscale serve opens a connection per file;
        # connections past the queue are refused and the page comes up half-loaded (502s).
        files = 2 + len([f for f in os.listdir(os.path.join(server.ROOT, "js")) if f.endswith(".js")])  # + index, css
        self.assertGreaterEqual(server.Server.request_queue_size, 2 * files)

    def test_tailnet_port_matches_setup(self):
        import core
        self.assertEqual(core.tailnet_port(8765), 18765)
        self.assertEqual(core.tailnet_port(60000), 50000)


if __name__ == "__main__":
    unittest.main()
