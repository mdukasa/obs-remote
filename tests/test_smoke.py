"""Browser smoke test: the real page from the real server, in Edge (or Chrome), connected to a pretend OBS.

Needs Playwright for Python (pip install playwright); it drives the Edge or Chrome already on the PC, so no
`playwright install` is needed. Skipped when neither is available.

    python -m unittest tests.test_smoke -v       (from the repository folder)
"""
import functools
import os
import threading
import unittest
from unittest import mock

import support
import auth
import server

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    sync_playwright = None

FAKE = os.path.join(support.ROOT, "tests", "smoke", "fake_obs.js")
DOCK = [{"macro": "Slides on screen", "text": "Slides on screen", "group": "Screens", "paused": False},
        {"macro": "Play intro", "text": "Play intro", "group": "", "paused": False}]


@unittest.skipIf(sync_playwright is None, "Playwright isn't installed (pip install playwright)")
class SmokeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw_patch = mock.patch.object(auth, "obs_password", return_value="demo")
        cls.pw_patch.start()
        class Quiet(server.Handler):
            def log_message(self, *a):
                pass

        class Srv(server.Server):
            def handle_error(self, *a):  # a closed page drops connections mid-answer; that's not a failure
                pass
        cls.srv = Srv(("127.0.0.1", 0), functools.partial(Quiet, directory=server.ROOT))
        cls.url = "http://127.0.0.1:%d/" % cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.pw = sync_playwright().start()
        cls.browser = None
        for channel in ("msedge", "chrome", None):
            try:
                cls.browser = cls.pw.chromium.launch(channel=channel) if channel else cls.pw.chromium.launch()
                break
            except Exception:
                continue
        if cls.browser is None:
            cls.tearDownClass()
            raise unittest.SkipTest("No Edge, Chrome or Playwright Chromium to run the page in")

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "browser", None):
            cls.browser.close()
        cls.pw.stop()
        cls.srv.shutdown()
        cls.srv.server_close()
        cls.pw_patch.stop()

    def setUp(self):
        self.ctx = self.browser.new_context(viewport={"width": 400, "height": 860}, has_touch=True)
        self.page = self.ctx.new_page()
        self.console = []
        self.page.on("console", lambda m: m.type == "error" and self.console.append(m.text))
        self.page.on("pageerror", lambda e: self.console.append("pageerror: %s" % e))
        self.page.add_init_script(path=FAKE)
        self.page.route("**/api/dock-buttons*", lambda r: r.fulfill(json={"buttons": DOCK}))
        # no update check against GitHub from a test
        self.page.route("**/api/version*", lambda r: r.fulfill(json={"version": "1.0.0", "latest": "1.0.0", "update": False}))
        self.page.goto(self.url)
        self.page.wait_for_selector("#scenes .key")

    def tearDown(self):
        errors = self.page.evaluate("window.__errors") + [c for c in self.console if "ServiceWorker" not in c and "fetching the script" not in c]  # sw.js registration
        self.ctx.close()
        self.assertEqual(errors, [], "the page reported errors")

    def sent(self, request_type):
        return [m["d"] for m in self.page.evaluate("window.__sent") if m["t"] == request_type]

    def wait_sent(self, request_type, pred=lambda d: True):
        self.page.wait_for_function(
            "([t]) => window.__sent.some(m => m.t === t)", arg=[request_type], timeout=5000)
        hits = [d for d in self.sent(request_type) if pred(d)]
        self.assertTrue(hits, "%s wasn't sent as expected: %s" % (request_type, self.sent(request_type)))
        return hits

    def tab(self, name):
        self.page.click('nav [data-tab="%s"]' % name)
        self.page.wait_for_selector("#%s.sel" % name)

    def test_health_strip_warns_of_dropped_frames(self):
        self.assertTrue(self.page.locator("#health").is_hidden())
        # a blip (5 frames skipped once, at 25 fps: a scene change, a camera reconnecting) is not enough
        self.page.evaluate("() => { let n = 0; window.__stats = () => { n += 50; return { outputTotalFrames: n, outputSkippedFrames: n >= 150 ? 5 : 0 }; }; }")
        self.page.wait_for_timeout(16000)
        self.assertTrue(self.page.locator("#health").is_hidden())
        # the encoder starts skipping 10% of frames: the strip turns up, red, within a few polls
        self.page.evaluate("""() => { let n = 0; window.__stats = () => { n += 200; return { outputTotalFrames: n, outputSkippedFrames: n / 10 }; }; }""")
        self.page.wait_for_selector("#health.bad", timeout=20000)  # a problem must last 3 polls (health.js HCFG)
        self.assertIn("Encoder overloaded", self.page.inner_text("#health"))
        self.page.click("#health")
        self.assertIn("hardware encoder", self.page.inner_text("#healthList"))
        self.page.click("#healthHide")
        self.assertTrue(self.page.locator("#health").is_hidden())

    def test_other_phones_are_listed(self):
        server.PEERS.clear()
        server.peers_hello({"id": "otherphone1", "name": "Ali's phone", "tab": "tabLive"})
        self.page.evaluate("hello()")
        self.page.wait_for_selector("#btnPeers:not([hidden])", timeout=5000)
        self.assertEqual(self.page.inner_text("#peersN"), "1")
        self.page.click("#btnPeers")
        self.assertIn("Ali's phone", self.page.inner_text("#peerList"))
        self.assertIn("On Switcher (same as you)", self.page.inner_text("#peerList"))
        self.assertEqual(len(server.PEERS), 2)  # this page said hello too
        server.PEERS.clear()

    def test_switcher_shows_scenes_with_tally(self):
        keys = self.page.locator("#scenes .key[data-scene]")
        self.assertEqual(keys.count(), 6)
        self.assertIn("pgm", self.page.locator('#scenes [data-scene="Main camera"]').get_attribute("class"))
        self.assertIn("pvw", self.page.locator('#scenes [data-scene="Wide shot"]').get_attribute("class"))

    def test_scene_to_preview_then_take(self):
        self.page.click('#scenes [data-scene="Slides"]')
        self.wait_sent("SetCurrentPreviewScene", lambda d: d.get("sceneName") == "Slides")
        self.page.wait_for_selector("#btnTake:not([hidden])")
        self.page.click("#btnTake")
        self.wait_sent("TriggerStudioModeTransition")

    def test_buttons_tab_runs_a_macro(self):
        self.page.wait_for_selector("#navButtons:not([hidden])")
        self.tab("tabButtons")
        self.page.click('#dock [data-macro="Play intro"]')
        self.wait_sent("CallVendorRequest", lambda d: d.get("requestType") == "AdvancedSceneSwitcherRunMacro"
                       and d.get("requestData", {}).get("name") == "Play intro")

    def test_camera_moves_only_while_held(self):
        self.tab("tabCam")
        self.page.wait_for_selector("#camList .chip")
        btn = self.page.locator("#dpad button").first
        btn.dispatch_event("pointerdown", {"pointerId": 1, "isPrimary": True, "button": 0, "buttons": 1})
        self.wait_sent("CallVendorRequest", lambda d: d.get("requestType") == "ptz_move")
        btn.dispatch_event("pointerup", {"pointerId": 1, "isPrimary": True, "button": 0})
        self.page.wait_for_function("window.__sent.some(m => m.d.requestType === 'ptz_stop')", timeout=5000)

    def test_audio_rows_and_listen_key(self):
        self.tab("tabAudio")
        self.page.wait_for_selector("#audio .arow, #audio > *")
        self.assertIn("Lectern mic", self.page.inner_text("#audio"))
        keys = []

        def listen(route):
            keys.append(route.request.headers.get("x-obs-remote-key"))
            route.fulfill(status=200, body=b"", content_type="application/octet-stream")  # a stream that ends at once
        self.page.route("**/api/listen", listen)
        self.page.wait_for_selector("#btnListen:not([hidden])")
        self.page.click("#btnListen")
        for _ in range(20):
            if keys:
                break
            self.page.wait_for_timeout(100)
        self.assertEqual(len(keys), 1)
        self.assertIsNone(auth.check(keys[0], "demo"), "the page's one-time key should pass the server's check")


if __name__ == "__main__":
    unittest.main()
