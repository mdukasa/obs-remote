"""With sign-in on, /ws logs in to OBS for the signed-in phone (server.Handler.ws_login), and an OBS connection ends
with its session (ws_watch). A fake obs-websocket stands in for OBS and insists on its password."""
import base64
import hashlib
import json
import os
import socket
import tempfile
import threading
import time
import unittest
from unittest import mock

import support  # noqa: F401
import server
from test_gate import GateBase

OBS_PW = "obs secret"


def answer(password, salt, challenge):
    s = base64.b64encode(hashlib.sha256((password + salt).encode()).digest()).decode()
    return base64.b64encode(hashlib.sha256((s + challenge).encode()).digest()).decode()


class FakeOBS:
    """Accepts one websocket at a time; says Hello with a challenge; Identified only for the right answer."""

    def __init__(self, auth=True):
        self.sock = socket.create_server(("127.0.0.1", 0))
        self.port = self.sock.getsockname()[1]
        self.auth, self.got, self.headers = auth, [], []
        threading.Thread(target=self.run, daemon=True).start()

    def run(self):
        while True:
            try:
                c, _ = self.sock.accept()
            except OSError:
                return
            threading.Thread(target=self.one, args=(c,), daemon=True).start()

    def one(self, c):
        try:
            buf = b""
            while b"\r\n\r\n" not in buf:
                buf += c.recv(4096)
            head, _, buf = buf.partition(b"\r\n\r\n")
            self.headers.append(head.decode("latin-1").lower())
            c.sendall(b"HTTP/1.1 101 Switching Protocols\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                      b"Sec-WebSocket-Accept: x\r\nSec-WebSocket-Protocol: obswebsocket.json\r\n\r\n")
            d = {"obsWebSocketVersion": "5.7.4", "rpcVersion": 1}
            if self.auth:
                d["authentication"] = {"salt": "s@lt", "challenge": "ch4llenge"}
            c.sendall(server.ws_frame(json.dumps({"op": 0, "d": d}).encode(), masked=False))
            _, ident, buf = server.ws_read(c, buf)
            ident = json.loads(ident)
            self.got.append(ident)
            if self.auth and ident["d"].get("authentication") != answer(OBS_PW, "s@lt", "ch4llenge"):
                c.sendall(bytes([0x88, 2]) + (4009).to_bytes(2, "big"))
                return
            c.sendall(server.ws_frame(json.dumps({"op": 2, "d": {"negotiatedRpcVersion": 1}}).encode(), masked=False))
            while True:  # echo, so the test can see the pipe works after login
                b0, msg, buf = server.ws_read(c, buf)
                c.sendall(server.ws_frame(msg, masked=False))
        except (OSError, ValueError):
            pass
        finally:
            c.close()

    def close(self):
        self.sock.close()


class WsLoginTests(GateBase):
    def setUp(self):
        super().setUp()
        self.obs = FakeOBS()
        self.addCleanup(self.obs.close)
        folder = tempfile.mkdtemp(prefix="obs-remote-wscfg-")
        cfgfile = os.path.join(folder, "config.json")
        with open(cfgfile, "w") as f:
            json.dump({"server_port": self.obs.port}, f)
        for p in (mock.patch.object(server.autofix, "WS_CONFIG", cfgfile),
                  mock.patch.object(server.auth, "obs_password", return_value=OBS_PW)):
            p.start()
            self.addCleanup(p.stop)

    def open_ws(self, cookie, extra=""):
        port = self.lan.server_address[1]
        s = socket.create_connection(("127.0.0.1", port), timeout=5)
        s.sendall(("GET /ws HTTP/1.1\r\nHost: 127.0.0.1:%d\r\nOrigin: http://127.0.0.1:%d\r\nUpgrade: websocket\r\n"
                   "Connection: Upgrade\r\nSec-WebSocket-Key: dGVzdA==\r\nSec-WebSocket-Version: 13\r\n"
                   "Sec-WebSocket-Protocol: obswebsocket.json\r\nCookie: %s\r\n%s\r\n" % (port, port, cookie, extra))
                  .encode())
        buf = b""
        while b"\r\n\r\n" not in buf:
            buf += s.recv(4096)
        head, _, buf = buf.partition(b"\r\n\r\n")
        self.assertIn(b" 101 ", head)
        return s, buf

    def test_signed_in_phone_needs_no_obs_password(self):
        s, buf = self.open_ws(self.session(), "Sec-WebSocket-Extensions: permessage-deflate\r\n")
        _, hello, buf = server.ws_read(s, buf)
        self.assertNotIn("authentication", json.loads(hello)["d"])  # the phone is never challenged
        s.sendall(server.ws_frame(json.dumps({"op": 1, "d": {"rpcVersion": 1, "eventSubscriptions": 0}}).encode(),
                                  masked=True))
        _, ident, buf = server.ws_read(s, buf)
        self.assertEqual(json.loads(ident)["op"], 2)  # OBS accepted the server's answer
        s.sendall(server.ws_frame(b'{"op":6}', masked=True))
        self.assertEqual(server.ws_read(s, buf)[1], b'{"op":6}')  # passed through untouched afterwards
        s.close()
        self.assertNotIn("permessage-deflate", self.obs.headers[-1])  # compression is never negotiated
        self.assertNotIn("cookie", self.obs.headers[-1])

    def test_a_phone_cant_send_its_own_answer(self):
        s, buf = self.open_ws(self.session())
        _, hello, buf = server.ws_read(s, buf)
        s.sendall(server.ws_frame(json.dumps({"op": 1, "d": {"rpcVersion": 1, "authentication": "guess"}}).encode(),
                                  masked=True))
        server.ws_read(s, buf)
        s.close()
        self.assertEqual(self.obs.got[-1]["d"]["authentication"], answer(OBS_PW, "s@lt", "ch4llenge"))

    def test_obs_without_a_password(self):
        self.obs.auth = False
        s, buf = self.open_ws(self.session())
        _, _, buf = server.ws_read(s, buf)  # keep what's left, or a Hello that came with the 101 is read twice
        s.sendall(server.ws_frame(json.dumps({"op": 1, "d": {"rpcVersion": 1}}).encode(), masked=True))
        self.assertEqual(json.loads(server.ws_read(s, buf)[1])["op"], 2)
        s.close()

    def test_signed_out_cant_open_it(self):
        self.assertEqual(self.req("/ws", headers={"Upgrade": "websocket", "Origin": "http://127.0.0.1:%d"
                                                  % self.lan.server_address[1]})[0], 401)
        self.assertEqual(self.obs.headers, [])


class WsWatchTests(unittest.TestCase):
    def test_connection_ends_with_its_session(self):
        a, b = socket.socketpair()
        c, d = socket.socketpair()
        live = {"ok": True}
        fake = mock.Mock()
        fake.session_user.side_effect = lambda t: {"username": "imam"} if live["ok"] else None
        stop = threading.Event()
        with mock.patch.object(server, "store", return_value=fake):
            t = threading.Thread(target=server.Handler.ws_watch, args=("tok", a, c, stop, 0.05))
            t.start()
            time.sleep(0.2)
            self.assertTrue(t.is_alive())
            live["ok"] = False  # signed out, disabled or removed on the PC
            t.join(2)
        self.assertFalse(t.is_alive())
        self.assertEqual(b.recv(10), b"")  # the phone's side was shut
        for s in (a, b, c, d):
            s.close()

    def test_stops_quietly_when_the_connection_ends(self):
        stop = threading.Event()
        stop.set()
        with mock.patch.object(server, "store") as st:
            server.Handler.ws_watch("tok", None, None, stop, 0.05)
        st.assert_not_called()


if __name__ == "__main__":
    unittest.main()
