"""setup/core.py: the secure (https) address from tailscale serve."""
import unittest
from unittest import mock

import support  # noqa: F401
import core

STATUS = {"BackendState": "Running", "CertDomains": ["venue-pc.example-tailnet.ts.net"]}


def serve(proxy):
    return {"TCP": {"443": {"HTTPS": True}},
            "Web": {"venue-pc.example-tailnet.ts.net:443": {"Handlers": {"/": {"Proxy": proxy}}}}}


class HttpsTests(unittest.TestCase):
    def status(self, ts, serve_cfg):
        with mock.patch.object(core, "ts_json", side_effect=lambda *a: serve_cfg if a[0] == "serve" else ts):
            return core.https_status(8765)

    def test_not_available_without_certificates(self):
        st = self.status({"BackendState": "Running", "CertDomains": []}, None)
        self.assertFalse(st["available"])
        self.assertFalse(self.status({"BackendState": "Stopped"}, None)["available"])

    def test_available_but_off(self):
        st = self.status(STATUS, {})
        self.assertEqual((st["available"], st["on"], st["other"]), (True, False, None))
        self.assertEqual(st["url"], "https://venue-pc.example-tailnet.ts.net/")

    def test_on_when_it_points_at_this_server(self):
        self.assertTrue(self.status(STATUS, serve("http://127.0.0.1:18765"))["on"])

    def test_something_else_on_443(self):
        st = self.status(STATUS, serve("http://127.0.0.1:3000"))
        self.assertFalse(st["on"])
        self.assertEqual(st["other"], "http://127.0.0.1:3000")

    def test_phone_codes_order(self):
        lan = [{"alias": "Ethernet", "ip": "192.168.1.50"}]
        codes = core.phone_codes(lan, "100.64.0.5", 8765, https="https://pc.ts.net/")
        # one Tailscale code: the secure address covers other tailnets too, so no bare 100.x code beside it
        self.assertEqual([c["url"] for c in codes], ["http://192.168.1.50:8765/", "https://pc.ts.net/"])
        self.assertEqual([c["folded"] for c in codes], [False, True])
        self.assertEqual([c["qr"] for c in codes], [c["url"] for c in codes])  # only the address
        # secure address off: the PC's Tailscale address is the fallback
        codes = core.phone_codes(lan, "100.64.0.5", 8765)
        self.assertEqual([c["url"] for c in codes], ["http://192.168.1.50:8765/", "http://100.64.0.5:8765/"])

    def test_set_https_commands(self):
        ran = []
        fake = mock.Mock(returncode=0, stdout=b"", stderr=b"")
        with mock.patch.object(core.os.path, "exists", return_value=True), \
                mock.patch.object(core.subprocess, "run", side_effect=lambda args, **k: ran.append(args[1:]) or fake):
            self.assertIsNone(core.set_https(True, 8765))
            self.assertIsNone(core.set_https(False, 8765))
        self.assertEqual(ran, [["serve", "--bg", "--https=443", "http://127.0.0.1:18765"], ["serve", "--https=443", "off"]])


if __name__ == "__main__":
    unittest.main()
