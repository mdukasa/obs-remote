import unittest
from unittest import mock

import support  # noqa: F401
import obsconn


class FakeClient:
    def __init__(self, answers):
        self.answers, self.closed = answers, False

    def call(self, request, data=None):
        a = self.answers[request]
        if isinstance(a, Exception):
            raise a
        return a

    def close(self):
        self.closed = True


class SharedTests(unittest.TestCase):
    def test_connects_once_and_reuses(self):
        sh = obsconn.Shared()
        c = FakeClient({"GetVersion": {"obsVersion": "32"}})
        with mock.patch.object(sh, "_connect", return_value=c) as conn:
            sh.call("GetVersion")
            sh.call("GetVersion")
        self.assertEqual(conn.call_count, 1)
        self.assertTrue(sh.connected)

    def test_refused_request_keeps_the_connection(self):
        sh = obsconn.Shared()
        c = FakeClient({"Nope": RuntimeError("No request by that name")})
        with mock.patch.object(sh, "_connect", return_value=c):
            with self.assertRaises(RuntimeError):
                sh.call("Nope")
        self.assertTrue(sh.connected)
        self.assertFalse(c.closed)

    def test_broken_connection_is_dropped_and_made_again(self):
        sh = obsconn.Shared()
        broken = FakeClient({"GetVersion": OSError("OBS closed the connection")})
        fine = FakeClient({"GetVersion": {"obsVersion": "32"}})
        with mock.patch.object(sh, "_connect", side_effect=[broken, fine]):
            with self.assertRaises(OSError):
                sh.call("GetVersion")
            self.assertTrue(broken.closed)
            self.assertFalse(sh.connected)
            self.assertEqual(sh.call("GetVersion"), {"obsVersion": "32"})

    def test_websocket_server_off(self):
        import json
        import os
        import tempfile
        cfg = os.path.join(tempfile.mkdtemp(), "config.json")
        with open(cfg, "w") as f:
            json.dump({"server_enabled": False}, f)
        with mock.patch.object(obsconn.autofix, "WS_CONFIG", cfg):
            with self.assertRaisesRegex(OSError, "off"):
                obsconn.Shared().call("GetVersion")


if __name__ == "__main__":
    unittest.main()
