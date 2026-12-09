"""The https address's listener (server.TAILNET_PORT): what it refuses, and the /ws pass-through to OBS."""
import functools
import json
import os
import socket
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from unittest import mock

import support
import autofix
import server


class FakeOBS:
    """Answers one websocket handshake with 101, then echoes every byte back, like a stand-in obs-websocket."""

    def __init__(self):
        self.sock = socket.socket()
        self.sock.bind(("127.0.0.1", 0))
        self.sock.listen(1)
        self.port = self.sock.getsockname()[1]
        self.request = b""
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        conn, _ = self.sock.accept()
        while b"\r\n\r\n" not in self.request:
            self.request += conn.recv(4096)
        conn.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n\r\n")
        while True:
            data = conn.recv(4096)
            if not data:
                break
            conn.sendall(data)
        conn.close()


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

    def url(self, srv, path):
        return "http://127.0.0.1:%d%s" % (srv.server_address[1], path)

    def req(self, srv, path, method="GET", headers=None):
        r = urllib.request.Request(self.url(srv, path), method=method, headers=headers or {},
                                   data=b"" if method == "POST" else None)
        try:
            with urllib.request.urlopen(r, timeout=10) as res:
                return res.status, res.read()
        except urllib.error.HTTPError as e:
            return e.code, e.read()

    def test_local_only_requests_refused_through_tailscale(self):
        self.assertEqual(self.req(self.lan, "/api/phones")[0], 200)
        self.assertEqual(self.req(self.ts, "/api/phones")[0], 403)
        with mock.patch.object(server.http.server.ThreadingHTTPServer, "shutdown") as stop:
            self.assertEqual(self.req(self.ts, "/api/quit", "POST", {"X-OBS-Remote": "1"})[0], 403)
            stop.assert_not_called()

    def test_tailnet_counts_as_tailscale_and_notes_the_phone(self):
        server.PHONES.clear()
        code, body = self.req(self.ts, "/api/net", headers={"X-Forwarded-For": "100.101.102.103"})
        self.assertTrue(json.loads(body)["tailscale"])
        self.assertTrue(server.PHONES["100.101.102.103"]["tailscale"])
        self.assertFalse(json.loads(self.req(self.lan, "/api/net")[1])["tailscale"])

    def test_ws_only_on_the_tailnet_listener(self):
        self.assertEqual(self.req(self.lan, "/ws", headers={"Upgrade": "websocket", "Connection": "Upgrade"})[0], 404)
        self.assertEqual(self.req(self.ts, "/ws")[0], 400)  # not a websocket request

    def test_ws_passes_bytes_both_ways(self):
        obs = FakeOBS()
        cfg = os.path.join(tempfile.mkdtemp(), "config.json")
        with open(cfg, "w") as f:
            json.dump({"server_port": obs.port}, f)
        with mock.patch.object(autofix, "WS_CONFIG", cfg):
            s = socket.create_connection(("127.0.0.1", self.ts.server_address[1]), timeout=10)
            s.sendall(b"GET /ws HTTP/1.1\r\nHost: pc.tailnet.ts.net\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                      b"Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==\r\nSec-WebSocket-Version: 13\r\n"
                      b"Sec-WebSocket-Protocol: obswebsocket.json\r\nX-Forwarded-For: 100.1.2.3\r\n"
                      b"Tailscale-User-Login: someone@example.com\r\n\r\n")
            head = b""
            while b"\r\n\r\n" not in head:
                head += s.recv(4096)
            self.assertIn(b" 101 ", head.split(b"\r\n")[0] + b" ")
            s.sendall(b"\x81\x05hello")
            echoed = b""
            while len(echoed) < 7:
                echoed += s.recv(4096)
            self.assertEqual(echoed, b"\x81\x05hello")
            s.close()
        req = obs.request.decode("latin-1")
        self.assertIn("Host: 127.0.0.1:%d" % obs.port, req)
        self.assertIn("Sec-WebSocket-Protocol: obswebsocket.json", req)
        self.assertNotIn("X-Forwarded-For", req)
        self.assertNotIn("Tailscale-User", req)

    def test_ws_says_when_obs_is_closed(self):
        cfg = os.path.join(tempfile.mkdtemp(), "config.json")
        free = socket.socket()
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
        free.close()
        with open(cfg, "w") as f:
            json.dump({"server_port": port}, f)
        with mock.patch.object(autofix, "WS_CONFIG", cfg):
            code, _ = self.req(self.ts, "/ws", headers={"Upgrade": "websocket", "Connection": "Upgrade"})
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
