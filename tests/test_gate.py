"""The sign-in gate and the listener guard rails, on the real server (docs/AUTH-DESIGN.md §6-§9)."""
import functools
import http.client
import json
import os
import shutil
import tempfile
import threading
import unittest
from unittest import mock

import support  # noqa: F401  (paths first)
import accounts
import server

FAST = (2 ** 4, 8, 1)
PW = "correct horse battery"


def start(tailnet=False):
    srv = server.Server(("127.0.0.1", 0), functools.partial(server.Handler, directory=server.ROOT))
    srv.tailnet = tailnet
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


class GateBase(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.lan, cls.tail = start(), start(tailnet=True)

    @classmethod
    def tearDownClass(cls):
        for srv in (cls.lan, cls.tail):
            srv.shutdown()
            srv.server_close()

    def setUp(self):
        self.cfg = {}
        p = mock.patch.object(server, "settings", side_effect=lambda: self.cfg)
        p.start()
        self.addCleanup(p.stop)
        folder = tempfile.mkdtemp(prefix="obs-remote-gate-")
        self.addCleanup(shutil.rmtree, folder, True)
        self.acc = accounts.Accounts(folder, params=FAST)
        self.acc.fail_floor = 0
        self.acc.add_user("imam", PW)
        old, server._store["accounts"] = server._store["accounts"], self.acc
        self.addCleanup(server._store.__setitem__, "accounts", old)

    def req(self, path, method="GET", headers=None, body=None, tailnet=False, origin=True):
        srv = self.tail if tailnet else self.lan
        port = srv.server_address[1]
        h = {"Accept": "text/html"} if method == "GET" else {}
        if tailnet:
            h.update({"Host": "pc.example.ts.net", "X-Forwarded-For": "100.90.1.2"})
        if origin and method == "POST":
            h["Origin"] = "https://pc.example.ts.net" if tailnet else "http://127.0.0.1:%d" % port
        if method == "POST":
            h["X-OBS-Remote"] = "1"
        h.update(headers or {})
        data = json.dumps(body).encode() if body is not None else (b"" if method == "POST" else None)
        conn = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        try:
            conn.request(method, path, body=data, headers=h)
            r = conn.getresponse()
            return r.status, r.headers, r.read()
        finally:
            conn.close()

    def sign_in(self, remember=False, tailnet=False, **kw):
        code, h, body = self.req("/api/login", "POST", body={"username": "imam", "password": PW, "remember": remember},
                                 tailnet=tailnet, **kw)
        self.assertEqual(code, 200, body)
        cookies = {c.split("=", 1)[0]: c for c in h.get_all("Set-Cookie")}
        return cookies

    @staticmethod
    def value(set_cookie):
        return set_cookie.split(";", 1)[0].split("=", 1)[1]

    def session(self, **kw):
        return "obsr_session=" + self.value(self.sign_in(**kw)["obsr_session"])


class GuardRailTests(GateBase):
    def test_private_client(self):
        for ip in ("192.168.1.50", "10.1.2.3", "172.16.0.9", "127.0.0.1", "100.101.102.103", "::ffff:192.168.1.5",
                   "169.254.1.1"):
            self.assertTrue(server.private_client(ip), ip)
        for ip in ("8.8.8.8", "62.31.87.167", "100.128.0.1", "not an address", ""):
            self.assertFalse(server.private_client(ip), ip)

    def test_lan_refuses_public_addresses(self):
        with mock.patch.object(server, "private_client", return_value=False):
            code, _, body = self.req("/")
            self.assertEqual(code, 403)
            self.assertIn(b"https address", body)
            code, _, body = self.req("/api/autofix")
            self.assertEqual((code, json.loads(body)["error"]), (403, "Reach OBS Remote over its https address."))

    def test_funnel_gets_the_sign_in_page(self):
        code, _, body = self.req("/", headers={"Tailscale-Funnel-Request": "?1"}, tailnet=True)
        self.assertEqual(code, 200)
        self.assertNotIn(b"js/main.js", body)


class AlwaysOnTests(GateBase):
    """Sign-in can't be switched off: an "accounts" left in settings.json by 1.17's switch changes nothing."""

    def test_old_switch_off_still_signs_in(self):
        for cfg in ({}, {"accounts": False}):
            self.cfg = cfg
            code, _, body = self.req("/")
            self.assertEqual(code, 200)
            self.assertNotIn(b"js/main.js", body)
            self.assertEqual(self.req("/api/autofix", headers={"Accept": "*/*"})[0], 401)
            self.assertEqual(self.req("/ws", headers={"Upgrade": "websocket", "Accept": "*/*"})[0], 401)

    def test_old_challenge_is_gone(self):
        self.assertEqual(self.req("/api/challenge", headers={"Cookie": self.session(), "Accept": "*/*"})[0], 404)

    def test_no_users_yet_is_said(self):
        self.acc.remove_user("imam")
        self.assertFalse(json.loads(self.req("/api/session")[2])["users"])


class GateTests(GateBase):
    def test_signed_out_gets_the_sign_in_page_not_the_app(self):
        code, h, body = self.req("/")
        self.assertEqual(code, 200)  # setup's start-up check needs a 200
        self.assertNotIn(b"js/main.js", body)
        self.assertEqual(h["Cache-Control"], "no-store")

    def test_signed_out_app_files_and_api_get_401(self):
        for path in ("/js/main.js", "/api/autofix", "/api/challenge", "/api/obs", "/index.html?x=1"):
            code = self.req(path, headers={"Accept": "*/*", "Sec-Fetch-Dest": "script" if path.endswith(".js")
                                           else "empty"})[0]
            self.assertEqual(code, 401, path)
        self.assertEqual(self.req("/js/main.js", "HEAD", headers={"Sec-Fetch-Dest": "script"})[0], 401)

    def test_only_exact_public_paths_are_open(self):
        self.assertEqual(self.req("/app.css", headers={"Sec-Fetch-Dest": "style"})[0], 200)
        self.assertEqual(self.req("/api/health")[0], 200)
        # (http.server itself turns a leading "//" into "/" before the gate sees the path, so "//js/main.js" is
        # simply /js/main.js, which needs a session like any other path)
        for sneaky in ("/app.css/../js/main.js", "/login.html/../index.html", "//js/main.js", "/APP.css",
                       "/api/health/../version", "/%61pp.css/../js/main.js"):
            self.assertNotEqual(self.req(sneaky, headers={"Sec-Fetch-Dest": "script"})[0], 200, sneaky)

    def test_session_endpoint(self):
        _, _, body = self.req("/api/session")
        self.assertEqual(json.loads(body), {"accounts": True, "user": None, "signIn": True, "users": True})
        _, _, body = self.req("/api/session", headers={"Cookie": self.session()})
        self.assertEqual(json.loads(body)["user"], "imam")

    def test_sign_in_opens_the_app(self):
        cookie = self.session()
        code, _, body = self.req("/", headers={"Cookie": cookie})
        self.assertEqual(code, 200)
        self.assertIn(b"js/main.js", body)
        self.assertEqual(self.req("/js/main.js", headers={"Cookie": cookie, "Sec-Fetch-Dest": "script"})[0], 200)

    def test_cookies_on_the_lan(self):
        c = self.sign_in()
        s, d = c["obsr_session"], c["obsr_device"]
        for part in ("HttpOnly", "SameSite=Strict", "Path=/"):
            self.assertIn(part, s)
            self.assertIn(part, d)
        self.assertNotIn("Secure", s)  # plain http would drop a Secure cookie
        self.assertNotIn("Max-Age", s)  # not remembered: a session cookie
        self.assertIn("Max-Age=%d" % accounts.DEVICE_MAX_AGE, d)

    def test_cookies_on_the_https_address(self):
        c = self.sign_in(remember=True, tailnet=True)
        self.assertIn("Secure", c["obsr_session"])
        self.assertIn("Max-Age=%d" % accounts.LONG_IDLE, c["obsr_session"])

    def test_remember_me_cookie_is_refreshed_on_page_loads_only(self):
        cookie = self.session(remember=True)
        _, h, _ = self.req("/", headers={"Cookie": cookie})
        self.assertIn("Max-Age=%d" % accounts.LONG_IDLE, h["Set-Cookie"])
        _, h, _ = self.req("/api/autofix", headers={"Cookie": cookie, "Accept": "*/*"})
        self.assertIsNone(h["Set-Cookie"])
        _, h, _ = self.req("/", headers={"Cookie": self.session()})  # not remembered: nothing to refresh
        self.assertIsNone(h["Set-Cookie"])

    def test_wrong_password(self):
        code, _, body = self.req("/api/login", "POST", body={"username": "imam", "password": "nope"})
        self.assertEqual((code, json.loads(body)["error"]), (401, accounts.WRONG))

    def test_throttled_answers_say_when(self):
        for _ in range(accounts.RATE_LIMIT):
            self.req("/api/login", "POST", body={"username": "imam", "password": "nope"})
        code, h, _ = self.req("/api/login", "POST", body={"username": "imam", "password": PW})
        self.assertEqual(code, 429)
        self.assertEqual(h["Retry-After"], str(accounts.RATE_WINDOW))

    def test_tailnet_rate_limit_is_per_phone(self):
        for _ in range(accounts.RATE_LIMIT):
            self.req("/api/login", "POST", body={"username": "nobody", "password": "x"}, tailnet=True)
        self.assertEqual(self.req("/api/login", "POST", body={"username": "imam", "password": PW}, tailnet=True)[0], 429)
        other = {"X-Forwarded-For": "100.90.1.3"}
        self.assertEqual(self.req("/api/login", "POST", body={"username": "imam", "password": PW}, tailnet=True,
                                  headers=other)[0], 200)

    def test_bad_login_bodies(self):
        for body in ([1, 2], "text"):
            self.assertEqual(self.req("/api/login", "POST", body=body)[0], 400)
        self.assertEqual(self.req("/api/login", "POST", body={"username": "imam", "password": "x" * 5000})[0], 400)

    def test_logout(self):
        cookie = self.session()
        code, h, _ = self.req("/api/logout", "POST", headers={"Cookie": cookie})
        self.assertEqual(code, 200)
        self.assertIn("Max-Age=0", h["Set-Cookie"])
        self.assertEqual(self.req("/api/autofix", headers={"Cookie": cookie, "Accept": "*/*"})[0], 401)

    def test_disabled_user_is_out_at_once(self):
        cookie = self.session()
        self.acc.set_disabled("imam", True)
        self.assertEqual(self.req("/api/autofix", headers={"Cookie": cookie, "Accept": "*/*"})[0], 401)

    def test_lan_sign_in_can_be_turned_off(self):
        self.cfg = {"lan_http_login": False}
        code, _, body = self.req("/api/login", "POST", body={"username": "imam", "password": PW})
        self.assertEqual(code, 403)
        self.assertIn("https", json.loads(body)["error"])
        self.assertFalse(json.loads(self.req("/api/session")[2])["signIn"])
        self.sign_in(tailnet=True)  # the https address still works

    def test_server_actions_need_a_session(self):
        with mock.patch.object(server, "obs_state", return_value={"running": True}):
            self.assertEqual(self.req("/api/obs/start", "POST")[0], 401)
            code = self.req("/api/obs/start", "POST", headers={"Cookie": self.session()})[0]
        self.assertEqual(code, 409)  # accepted, then refused: OBS is "running"


class OriginTests(GateBase):
    def test_posts_from_another_site_are_refused(self):
        for origin in ("https://evil.example", "null", "http://127.0.0.1:1"):
            code = self.req("/api/login", "POST", body={"username": "imam", "password": PW},
                            headers={"Origin": origin})[0]
            self.assertEqual(code, 403, origin)

    def test_no_origin_only_from_a_program_on_this_pc(self):
        self.assertEqual(self.req("/api/login", "POST", body={"username": "imam", "password": PW}, origin=False)[0], 200)
        self.assertEqual(self.req("/api/login", "POST", body={"username": "imam", "password": PW}, origin=False,
                                  tailnet=True)[0], 403)  # on the tailnet listener nothing is "this PC"

    def test_https_address_origin_matches_its_host(self):
        self.sign_in(tailnet=True)


class WebsocketTests(GateBase):
    def setUp(self):
        super().setUp()
        p = mock.patch.object(server.Handler, "ws_proxy", lambda h: h.send_json(200, {"proxied": True}))
        p.start()
        self.addCleanup(p.stop)

    def ws(self, cookie=None, origin="lan", tailnet=False):
        port = (self.tail if tailnet else self.lan).server_address[1]
        h = {"Upgrade": "websocket", "Connection": "Upgrade", "Sec-Fetch-Dest": "empty"}
        if origin == "lan":
            h["Origin"] = "https://pc.example.ts.net" if tailnet else "http://127.0.0.1:%d" % port
        elif origin:
            h["Origin"] = origin
        if cookie:
            h["Cookie"] = cookie
        return self.req("/ws", headers=h, tailnet=tailnet)[0]

    def test_needs_a_session(self):
        self.assertEqual(self.ws(), 401)
        self.assertEqual(self.ws(tailnet=True), 401)

    def test_needs_this_sites_origin(self):
        cookie = self.session()
        self.assertEqual(self.ws(cookie, origin="https://evil.example"), 403)

    def test_signed_in_reaches_obs_on_both_listeners(self):
        self.assertEqual(self.ws(self.session()), 200)
        self.assertEqual(self.ws(self.session(tailnet=True), tailnet=True), 200)


class LocalOnlyTests(GateBase):
    def test_setup_window_calls_need_no_session(self):
        self.assertEqual(self.req("/api/phones", headers={"Accept": "*/*"})[0], 200)

    def test_not_from_the_tailnet(self):
        self.assertEqual(self.req("/api/phones", headers={"Accept": "*/*"}, tailnet=True)[0], 401)
        cookie = self.session(tailnet=True)
        self.assertEqual(self.req("/api/phones", headers={"Accept": "*/*", "Cookie": cookie}, tailnet=True)[0], 403)

    def test_setup_window_can_update(self):
        # the setup window's Update: a program on this PC, no session and no Origin
        rel = {"version": "9.9.9", "tag": "v9.9.9", "notes": "", "url": None}
        with mock.patch.object(server, "latest_release", return_value=rel),                 mock.patch.object(server, "update_blocker", return_value=None),                 mock.patch.object(server, "obs_live", return_value=None),                 mock.patch.object(server, "install_update", return_value="9.9.9") as inst,                 mock.patch.object(server, "INSTALLED", True):
            code, _, body = self.req("/api/version", headers={"Accept": "*/*"})
            self.assertEqual((code, json.loads(body)["latest"]), (200, "9.9.9"))
            code, _, body = self.req("/api/update", "POST", origin=False)
            self.assertEqual((code, json.loads(body)["version"]), (200, "9.9.9"))
            self.assertEqual(inst.call_count, 1)
            # not from the tailnet without a session, and not from another site's page
            self.assertEqual(self.req("/api/update", "POST", tailnet=True, origin=False)[0], 403)
            self.assertEqual(self.req("/api/update", "POST", tailnet=True)[0], 401)
            self.assertEqual(self.req("/api/update", "POST", headers={"Origin": "https://evil.example"})[0], 403)
            self.assertEqual(inst.call_count, 1)


class SettingsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.mkdtemp(prefix="obs-remote-settings-")
        self.addCleanup(shutil.rmtree, folder, True)
        self.path = os.path.join(folder, "settings.json")
        for p in (mock.patch.object(server, "SETTINGS_FILE", self.path),
                  mock.patch.dict(server._settings, {"sig": None, "value": None})):
            p.start()
            self.addCleanup(p.stop)

    def write(self, text):
        with open(self.path, "w", encoding="utf-8") as f:
            f.write(text)

    def test_missing_file_means_defaults(self):
        self.assertEqual(server.settings(), {})

    def test_damaged_file_never_seen_good_means_defaults(self):
        self.write("{")
        self.assertEqual(server.settings(), {})

    def test_damaged_file_keeps_the_last_good_copy(self):
        self.write('{"port": 8765, "lan_http_login": false}')
        self.assertIs(server.settings()["lan_http_login"], False)
        self.write("{ half writ")  # the setup window rewriting it at this instant
        self.assertIs(server.settings()["lan_http_login"], False)


if __name__ == "__main__":
    unittest.main()
