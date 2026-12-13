"""The setup window's Update (setup/panel.py act_update) and reopening it after the installer (core.REOPEN_NOTE)."""
import os
import time
import unittest
from unittest import mock

import support  # noqa: F401  (paths first: a temporary data folder)
import core
import panel


class ReopenTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(self.clear)
        self.clear()

    @staticmethod
    def clear():
        if os.path.exists(core.REOPEN_NOTE):
            os.remove(core.REOPEN_NOTE)

    def note(self, age=0):
        with open(core.REOPEN_NOTE, "w") as f:
            f.write("1.19.0")
        t = time.time() - age
        os.utime(core.REOPEN_NOTE, (t, t))

    def test_reopens_once(self):
        self.note()
        with mock.patch.object(core.subprocess, "Popen") as popen:
            self.assertTrue(core.reopen_panel_if_asked())
            self.assertFalse(core.reopen_panel_if_asked())  # the note is used up
        self.assertEqual(popen.call_count, 1)
        self.assertEqual(popen.call_args[0][0][-1], "panel")

    def test_no_note_or_an_old_one(self):
        with mock.patch.object(core.subprocess, "Popen") as popen:
            self.assertFalse(core.reopen_panel_if_asked())
            self.note(age=3600)
            self.assertFalse(core.reopen_panel_if_asked())
        popen.assert_not_called()
        self.assertFalse(os.path.exists(core.REOPEN_NOTE))


class ActUpdateTests(unittest.TestCase):
    def setUp(self):
        self.addCleanup(ReopenTests.clear)
        p = mock.patch.object(panel, "say")
        p.start()
        self.addCleanup(p.stop)

    def run_update(self, status, post=(200, {"ok": True, "version": "1.19.0"}), installed=True):
        real = os.path.exists
        with mock.patch.object(panel, "update_status", return_value=status), \
                mock.patch.object(panel, "local_post", return_value=post) as lp, \
                mock.patch.object(panel.os.path, "exists",
                                  side_effect=lambda p: installed if p.endswith("unins000.exe") else real(p)):
            return panel.act_update(), lp

    def test_up_to_date(self):
        text, lp = self.run_update({"version": "1.18.0", "latest": "1.18.0", "update": False, "blocked": None})
        self.assertIn("latest version", text)
        lp.assert_not_called()

    def test_updates_and_leaves_the_reopen_note(self):
        text, lp = self.run_update({"version": "1.18.0", "latest": "1.19.0", "update": True, "blocked": None})
        self.assertEqual(lp.call_args[0][1], "/api/update")
        self.assertIn("opens again by itself", text)
        self.assertTrue(os.path.exists(core.REOPEN_NOTE))

    def test_downloaded_folder_needs_no_note(self):
        text, _ = self.run_update({"version": "1.18.0", "latest": "1.19.0", "update": True, "blocked": None},
                                  installed=False)
        self.assertIn("restarts by itself", text)
        self.assertFalse(os.path.exists(core.REOPEN_NOTE))

    def test_refused_while_live_takes_the_note_back(self):
        with self.assertRaisesRegex(panel.Failed, "streaming"):
            self.run_update({"version": "1.18.0", "latest": "1.19.0", "update": True, "blocked": None},
                            post=(409, {"error": "OBS is streaming. Update when it has stopped."}))
        self.assertFalse(os.path.exists(core.REOPEN_NOTE))

    def test_git_checkout_and_no_server(self):
        with self.assertRaisesRegex(panel.Failed, "git"):
            self.run_update({"version": "1.18.0", "latest": "1.19.0", "update": True,
                             "blocked": "This copy is a git checkout. Update it with git pull."})
        with self.assertRaisesRegex(panel.Failed, "running"):
            self.run_update(None)


if __name__ == "__main__":
    unittest.main()
