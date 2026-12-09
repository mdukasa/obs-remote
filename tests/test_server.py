import io
import os
import shutil
import tempfile
import unittest
import zipfile
from unittest import mock

import support  # noqa: F401  (paths first)
import server


class VersionTests(unittest.TestCase):
    def test_vtuple(self):
        self.assertEqual(server.vtuple("v1.14.3"), (1, 14, 3))
        self.assertEqual(server.vtuple("1.2"), (1, 2))
        self.assertEqual(server.vtuple("1.3.0-beta1"), (0,))
        self.assertEqual(server.vtuple(None), (0,))
        self.assertGreater(server.vtuple("1.10.0"), server.vtuple("1.9.9"))


class DockButtonTests(unittest.TestCase):
    def macro(self, name, **kw):
        m = {"name": name, "dockSettings": {"register": True, "hasRunButton": True}}
        m.update(kw)
        return m

    def coll(self, macros):
        return {"modules": {"advanced-scene-switcher": {"macros": macros}}}

    def test_groups_and_shared_docks(self):
        d = self.coll([
            {"name": "Service", "group": True, "groupData": {"size": 2}},
            self.macro("Start", dockSettings={"register": True, "runButtonText": " Begin "}),
            self.macro("End", pause=True),
            self.macro("Loose"),
            self.macro("Shared", dockSettings={"register": True, "standaloneDock": False, "dockWindow": "Lights"}),
            self.macro("Shared default", dockSettings={"register": True, "standaloneDock": False}),
            self.macro("No button", dockSettings={"register": True, "hasRunButton": False}),
            {"name": "Not docked"},
        ])
        self.assertEqual(server._dock_buttons(d), [
            {"macro": "Start", "text": "Begin", "group": "Service", "paused": False},
            {"macro": "End", "text": "End", "group": "Service", "paused": True},
            {"macro": "Loose", "text": "Loose", "group": "", "paused": False},
            {"macro": "Shared", "text": "Shared", "group": "Lights", "paused": False},
            {"macro": "Shared default", "text": "Shared default", "group": "Dock", "paused": False},
        ])

    def test_group_members_count_hidden_macros_too(self):
        d = self.coll([
            {"name": "G", "group": True, "groupData": {"size": 2}},
            {"name": "hidden member"},
            self.macro("member"),
            self.macro("after"),
        ])
        self.assertEqual([(b["macro"], b["group"]) for b in server._dock_buttons(d)], [("member", "G"), ("after", "")])

    def test_no_plugin_data(self):
        self.assertEqual(server._dock_buttons({}), [])
        self.assertEqual(server._dock_buttons({"modules": {"advanced-scene-switcher": None}}), [])


def release_zip(files, top="obs-remote-9.9.9/"):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr(top, "")
        for name, data in files.items():
            z.writestr(top + name, data)
    return buf.getvalue()


class InstallUpdateTests(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)
        p = mock.patch.object(server, "HERE", self.dir)
        p.start()
        self.addCleanup(p.stop)

    def install(self, files, **kw):
        with mock.patch.object(server, "fetch", return_value=release_zip(files, **kw)):
            return server.install_update("v9.9.9")

    def test_copies_release_and_keeps_local_files(self):
        with open(os.path.join(self.dir, "Phone address.txt"), "w") as f:
            f.write("mine")
        v = self.install({"server.py": "new", "www/index.html": "page", "VERSION": "9.9.9\n",
                          "Phone address.txt": "theirs"})
        self.assertEqual(v, "9.9.9")
        with open(os.path.join(self.dir, "www", "index.html")) as f:
            self.assertEqual(f.read(), "page")
        with open(os.path.join(self.dir, "Phone address.txt")) as f:
            self.assertEqual(f.read(), "mine")

    def test_refuses_something_else(self):
        with self.assertRaises(RuntimeError):
            self.install({"README.md": "not OBS Remote"})
        self.assertEqual(os.listdir(self.dir), [])

    def test_never_writes_outside_the_folder(self):
        self.install({"server.py": "x", "www/index.html": "x", "../escape.txt": "bad"})
        self.assertFalse(os.path.exists(os.path.join(os.path.dirname(self.dir), "escape.txt")))

    def test_version_falls_back_to_tag(self):
        self.assertEqual(self.install({"server.py": "x", "www/index.html": "x"}), "9.9.9")


@unittest.skipUnless(os.name == "nt", "OBS process checks are Windows-only")
class ObsStateTests(unittest.TestCase):
    def state(self, pids, ages, windows=(), listening=False):
        with mock.patch.object(server, "_obs_pids", return_value=pids), \
                mock.patch.object(server, "_process_age", side_effect=lambda p: ages[p]), \
                mock.patch.object(server, "_visible_window_pids", return_value=set(windows)), \
                mock.patch.object(server, "_websocket_listening", return_value=listening):
            return server.obs_state()

    def setUp(self):
        server._stuck_since.clear()

    def test_closed(self):
        st = self.state([], {})
        self.assertEqual((st["running"], st["closing"]), (False, False))

    def test_starting(self):
        st = self.state([1], {1: 5})
        self.assertTrue(st["starting"])
        self.assertFalse(st["closing"])

    def test_working_with_window(self):
        self.assertFalse(self.state([1], {1: 600}, windows=[1])["closing"])

    def test_minimised_to_tray_but_answering(self):
        self.assertFalse(self.state([1], {1: 600}, listening=True)["closing"])

    def test_stuck_closing_counts_up(self):
        st = self.state([1], {1: 600})
        self.assertTrue(st["closing"])
        server._stuck_since[1] -= server.FORCE_AFTER + 1
        self.assertGreaterEqual(self.state([1], {1: 600})["stuckFor"], server.FORCE_AFTER)

    def test_one_live_process_means_not_closing(self):
        self.assertFalse(self.state([1, 2], {1: 600, 2: 600}, windows=[2])["closing"])


class ObsStateCacheTests(unittest.TestCase):
    def setUp(self):
        server._state_cache["value"] = None

    def test_phones_within_two_seconds_share_one_check(self):
        with mock.patch.object(server, "obs_state", return_value={"running": False}) as st:
            server.obs_state_cached()
            server.obs_state_cached()
            self.assertEqual(st.call_count, 1)
            server._state_cache["at"] -= server.STATE_CACHE + 1
            server.obs_state_cached()
            self.assertEqual(st.call_count, 2)

    def test_callers_get_their_own_copy(self):
        with mock.patch.object(server, "obs_state", return_value={"running": True, "pids": [1]}):
            server.obs_state_cached().pop("pids")
            self.assertIn("pids", server.obs_state_cached())


class PeersTests(unittest.TestCase):
    def setUp(self):
        server.PEERS.clear()

    def test_others_only_and_they_expire(self):
        server.peers_hello({"id": "phone-aaaa1", "name": "  Ali's\t phone ", "tab": "tabLive"}, now=1000)
        others = server.peers_hello({"id": "phone-bbbb2", "name": "", "tab": "nonsense"}, tailscale=True, now=1010)
        self.assertEqual([(p["name"], p["tab"], p["ago"]) for p in others], [("Ali's phone", "tabLive", 10)])
        self.assertEqual(server.PEERS["phone-bbbb2"]["name"], "A phone")
        self.assertIsNone(server.PEERS["phone-bbbb2"]["tab"])
        self.assertEqual(server.peers_hello({"id": "phone-bbbb2"}, now=1000 + server.PEER_TTL + 1), [])

    def test_away_leaves_at_once(self):
        server.peers_hello({"id": "phone-aaaa1"}, now=1000)
        server.peers_hello({"id": "phone-aaaa1", "away": True}, now=1001)
        self.assertEqual(server.peers_hello({"id": "phone-bbbb2"}, now=1002), [])

    def test_bad_id_refused_and_size_capped(self):
        for bad in ("", "short", "has space in it", "x" * 41):
            with self.assertRaises(ValueError):
                server.peers_hello({"id": bad}, now=1000)
        for i in range(100):
            server.peers_hello({"id": "phone-%05d" % i}, now=1000 + i / 1000)
        self.assertEqual(len(server.PEERS), 64)
        self.assertIn("phone-00099", server.PEERS)


class ObsLiveTests(unittest.TestCase):
    def live(self, stream, record):
        out = {"GetStreamStatus": stream, "GetRecordStatus": record}
        with mock.patch.object(server.obsconn.OBS, "call", side_effect=lambda req, data=None: {"outputActive": out[req]}):
            return server.obs_live()

    def test_idle(self):
        self.assertIsNone(self.live(False, False))

    def test_streaming_and_recording(self):
        self.assertEqual(self.live(True, True), "OBS is streaming and recording. Update when it has stopped.")
        self.assertIn("recording", self.live(False, True))

    def test_obs_closed_counts_as_idle(self):
        with mock.patch.object(server.obsconn.OBS, "call", side_effect=OSError("refused")):
            self.assertIsNone(server.obs_live())


if __name__ == "__main__":
    unittest.main()
