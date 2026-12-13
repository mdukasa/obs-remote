"""Browser smoke test: the real page from the real server, in Edge (or Chrome), connected to a pretend OBS.

Needs Playwright for Python (pip install playwright); it drives the Edge or Chrome already on the PC, so no
`playwright install` is needed. Skipped when neither is available.

    python -m unittest tests.test_smoke -v       (from the repository folder)
"""
import functools
import os
import shutil
import tempfile
import threading
import unittest
from unittest import mock

import support
import accounts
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
        # signed in, as everyone is: a user in a folder of its own, and a session for each page (setUp)
        cls.folder = tempfile.mkdtemp(prefix="obs-remote-smoke-")
        cls.acc = accounts.Accounts(cls.folder, params=(2 ** 4, 8, 1))
        cls.acc.fail_floor = 0
        cls.acc.add_user("tester", "smoke test password")
        cls.old_store, server._store["accounts"] = server._store["accounts"], cls.acc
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
        server._store["accounts"] = cls.old_store
        shutil.rmtree(cls.folder, True)

    VIEWPORT = {"width": 400, "height": 860}  # a phone
    TOUCH = True
    BUTTONS_TAB = "#navButtons:not([hidden])"  # shows once Advanced Scene Switcher answers

    def setUp(self):
        self.ctx = self.browser.new_context(viewport=self.VIEWPORT, has_touch=self.TOUCH)
        # a made-up address per page: sign-ins from one address are rate-limited, and this signs in for every test
        SmokeTests.n = getattr(SmokeTests, "n", 0) + 1
        r = self.acc.login("tester", "smoke test password", "10.99.%d.%d" % divmod(SmokeTests.n, 250))
        self.assertTrue(r.ok, r.error)
        token = r.token
        self.ctx.add_cookies([{"name": accounts.SESSION_COOKIE, "value": token, "url": self.url}])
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

    def wait_js(self, fn, arg=None, timeout=5000):
        """Wait until the page function returns true (instead of wait_for_function: see wait_sent)."""
        for _ in range(timeout // 50):
            if self.page.evaluate(fn, arg):
                return
            self.page.wait_for_timeout(50)
        self.fail("timed out waiting for " + fn)

    def wait_sent(self, request_type, pred=lambda d: True):
        # polled from Python, not wait_for_function: older Playwright (the Python 3.8 CI job) polls that by
        # evaluating a string, which the app's Content-Security-Policy (no 'unsafe-eval') blocks
        self.wait_js("([t]) => window.__sent.some(m => m.t === t)", [request_type])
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
        self.page.wait_for_selector(self.BUTTONS_TAB)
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
        self.wait_js("() => window.__sent.some(m => m.d.requestType === 'ptz_stop')")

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
        self.assertEqual(keys, [None])  # the session is the proof now: no OBS-password key


class TabletTests(SmokeTests):
    """Tablet sideways: the Switcher stays on screen and the other tabs share a rail with its own tabs."""
    VIEWPORT = {"width": 1180, "height": 820}
    BUTTONS_TAB = "#railButtons:not([hidden])"

    def tab(self, name):  # the bottom bar is gone: the rail's tabs pick (the Switcher is always there)
        if name != "tabLive":
            self.page.click('#railNav [data-rail="%s"]' % name)
        self.page.wait_for_selector("#%s.sel" % name)

    def test_rail_replaces_bottom_bar(self):
        self.assertTrue(self.page.locator("nav").is_hidden())
        self.assertTrue(self.page.locator("#tabLive").is_visible())
        self.assertTrue(self.page.locator("#tabCam").is_visible())  # Camera is the rail's first tab
        self.tab("tabAudio")
        self.assertTrue(self.page.locator("#tabLive").is_visible())
        self.assertTrue(self.page.locator("#tabCam").is_hidden())
        self.assertEqual(self.page.evaluate("localStorage.getItem('obsr.rail')"), '"tabAudio"')

    def test_rail_tab_is_remembered(self):
        self.tab("tabAudio")
        self.page.reload()
        self.page.wait_for_selector("#tabAudio.sel")
        self.assertTrue(self.page.locator("#tabCam").is_hidden())


class DesktopTests(TabletTests):
    """A computer: the Audio mixer leaves the rail for a strip under the scenes; keyboard and mouse shortcuts."""
    VIEWPORT = {"width": 1440, "height": 900}
    TOUCH = False

    def tab(self, name):
        if name not in ("tabLive", "tabAudio"):
            self.page.click('#railNav [data-rail="%s"]' % name)
        self.page.wait_for_selector("#%s.sel" % name)

    def test_rail_replaces_bottom_bar(self):
        self.assertTrue(self.page.locator("nav").is_hidden())
        for t in ("tabLive", "tabCam", "tabAudio"):
            self.assertTrue(self.page.locator("#" + t).is_visible(), t)
        self.assertTrue(self.page.locator("#railAudio").is_hidden())
        self.assertEqual(self.page.evaluate("document.getElementById('tabAudio').parentNode.id"), "mixSlot")
        self.page.wait_for_selector("#hstats:not([hidden])", timeout=5000)
        self.assertIn("CPU", self.page.inner_text("#hstats"))

    def test_rail_tab_is_remembered(self):
        self.page.wait_for_selector("#railButtons:not([hidden])")
        self.tab("tabButtons")
        self.page.reload()
        self.page.wait_for_selector("#tabButtons.sel")
        self.assertTrue(self.page.locator("#tabAudio").is_visible())

    def test_keyboard_take_scene_and_camera(self):
        self.page.wait_for_selector("#camList .chip")
        self.page.keyboard.press("3")  # third scene key
        self.wait_sent("SetCurrentPreviewScene", lambda d: d.get("sceneName") == "Slides")
        self.page.keyboard.press("Space")
        self.wait_sent("TriggerStudioModeTransition")
        self.page.keyboard.down("ArrowLeft")
        self.wait_sent("CallVendorRequest", lambda d: d.get("requestType") == "ptz_move" and d["requestData"]["pan"] < 0)
        self.page.keyboard.up("ArrowLeft")
        self.wait_js("() => window.__sent.some(m => m.d.requestType === 'ptz_stop')")

    def test_keyboard_shortcuts_can_be_turned_off(self):
        self.page.evaluate("S.keys = false")
        self.page.keyboard.press("Space")
        self.page.wait_for_timeout(300)
        self.assertEqual(self.sent("TriggerStudioModeTransition"), [])

    def test_settings_is_a_window_that_closes_beside_it(self):
        self.page.click("#btnMore")
        self.page.click("#mSettings")
        self.page.wait_for_selector("#pg1.show .cols")
        self.assertIn("this computer", self.page.inner_text("#pg1").lower())
        self.page.mouse.click(10, 450)  # on the dimmed app, beside the window: closes it, presses nothing under it
        self.page.wait_for_selector("#pg1:not(.show)")
        self.assertEqual(self.sent("SetCurrentPreviewScene"), [])

    def test_presets_beside_controls_and_right_click_saves(self):
        self.page.wait_for_selector("#presets [data-preset]")
        self.assertTrue(self.page.locator("#dpad").is_visible())  # no Move | Presets switch: both show
        self.assertTrue(self.page.locator(".pseg").is_hidden())
        self.page.click('#presets [data-preset="local:1"]', button="right")
        self.page.wait_for_selector("#sheetOk")
        self.assertIn("Lectern", self.page.inner_text("#sheet"))
        self.page.click("#sheetOk")
        self.wait_sent("CallVendorRequest", lambda d: d.get("requestType") == "ptz_preset_save"
                       and d["requestData"].get("id") == "local:1")
        self.assertFalse([d for d in self.sent("CallVendorRequest") if d.get("requestType") == "ptz_preset_recall"],
                         "a right-click mustn't also recall the preset")

    def test_double_click_takes_the_scene(self):
        self.page.dblclick('#scenes [data-scene="Break"]')
        self.wait_sent("TriggerStudioModeTransition")
        self.assertTrue(self.sent("SetCurrentPreviewScene")[-1]["sceneName"] == "Break")


if __name__ == "__main__":
    unittest.main()
