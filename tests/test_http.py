"""The real server on a spare port: headers, the challenge, and who may update."""
import base64
import functools
import hashlib
import json
import os
import re
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

import support  # noqa: F401  (paths first)
import auth
import server

PW = "test-pass"


class HttpTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = server.Server(("127.0.0.1", 0), functools.partial(server.Handler, directory=server.ROOT))
        cls.base = "http://127.0.0.1:%d" % cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()
        cls.srv.server_close()

    def setUp(self):
        p = mock.patch.object(auth, "obs_password", return_value=PW)
        p.start()
        self.addCleanup(p.stop)

    def req(self, path, method="GET", headers=None):
        r = urllib.request.Request(self.base + path, method=method, headers=headers or {}, data=b"" if method == "POST" else None)
        try:
            with urllib.request.urlopen(r, timeout=10) as res:
                return res.status, res.headers, res.read()
        except urllib.error.HTTPError as e:
            return e.code, e.headers, e.read()

    def key(self):
        _, _, body = self.req("/api/challenge")
        return auth.proof(json.loads(body)["nonce"], PW)

    def test_page_headers_and_scripts(self):
        code, h, body = self.req("/")
        self.assertEqual(code, 200)
        self.assertEqual(h["X-Frame-Options"], "DENY")
        csp = h["Content-Security-Policy"]
        self.assertIn("frame-ancestors 'none'", csp)
        script_src = re.search(r"script-src ([^;]*)", csp).group(1)
        self.assertNotIn("unsafe", script_src)
        page = body.decode("utf-8")
        # The app's code is in www/js/*.js, all from this server: no inline scripts or on...= handlers to allow.
        inline = re.findall(r"<script>(.*?)</script>", page.replace("\r\n", "\n"), re.S)
        for code_ in inline:  # if one is ever added, the CSP must carry its hash
            want = base64.b64encode(hashlib.sha256(code_.encode()).digest()).decode()
            self.assertIn("'sha256-%s'" % want, script_src)
        self.assertNotRegex(page, r"<[^>]+\son[a-z]+\s*=", "inline event handlers don't run under the CSP")
        srcs = re.findall(r'<script src="([^"]+)"', page)
        self.assertTrue(srcs and srcs[-1] == "js/main.js", "main.js starts the app, so it must load last")
        for src in srcs + re.findall(r'<link rel="stylesheet" href="([^"]+)"', page):
            self.assertEqual(self.req("/" + src)[0], 200, src)
        self.assertEqual(sorted(os.path.basename(s_) for s_ in srcs),
                         sorted(f for f in os.listdir(os.path.join(server.ROOT, "js")) if f.endswith(".js")),
                         "every file in www/js is loaded by index.html")

    def test_update_needs_header_and_key(self):
        self.assertEqual(self.req("/api/update", "POST")[0], 403)
        code, _, body = self.req("/api/update", "POST", {"X-OBS-Remote": "1"})
        self.assertEqual(code, 403)
        self.assertIn("Reload", json.loads(body)["error"])
        code, _, body = self.req("/api/update", "POST", {"X-OBS-Remote": "1", "X-OBS-Remote-Key": auth.proof("x", "guess")})
        self.assertEqual(code, 403)

    def test_update_waits_while_live(self):
        with mock.patch.object(server, "update_blocker", return_value=None), \
                mock.patch.object(server, "obs_live", return_value="OBS is streaming. Update when it has stopped."), \
                mock.patch.object(server, "install_update") as inst:
            code, _, body = self.req("/api/update", "POST", {"X-OBS-Remote": "1", "X-OBS-Remote-Key": self.key()})
        self.assertEqual(code, 409)
        self.assertIn("streaming", json.loads(body)["error"])
        inst.assert_not_called()

    def test_start_obs_rejects_replayed_key(self):
        key = self.key()
        with mock.patch.object(server, "obs_state", return_value={"running": True}):
            first = self.req("/api/obs/start", "POST", {"X-OBS-Remote": "1", "X-OBS-Remote-Key": key})[0]
            again = self.req("/api/obs/start", "POST", {"X-OBS-Remote": "1", "X-OBS-Remote-Key": key})[0]
        self.assertEqual(first, 409)  # accepted, then refused because OBS is "running"
        self.assertEqual(again, 403)


if __name__ == "__main__":
    unittest.main()
