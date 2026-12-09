"""The installer update (server.update_with_installer): the download must match GitHub's SHA-256 before it runs."""
import hashlib
import os
import unittest
from unittest import mock

import support  # noqa: F401
import server

EXE = b"MZ" + b"\x90" * 2000  # looks like a Windows program
GOOD = hashlib.sha256(EXE).hexdigest()


def rel(sha=GOOD):
    return {"tag": "v9.9.9", "version": "9.9.9", "setup_url": "https://example.invalid/OBS-Remote-Setup-9.9.9.exe",
            "setup_sha256": sha}


class DigestTests(unittest.TestCase):
    def test_reads_githubs_digest(self):
        self.assertEqual(server.setup_digest({"digest": "sha256:" + GOOD.upper()}), GOOD)
        for bad in (None, "", "md5:abc", "sha256:xyz", "sha256:" + GOOD[:-1]):
            self.assertIsNone(server.setup_digest({"digest": bad}))

    def test_latest_release_keeps_the_digest(self):
        api = ('{"tag_name": "v9.9.9", "body": "", "html_url": "u", "assets": [{"name": "OBS-Remote-Setup-9.9.9.exe", '
               '"browser_download_url": "https://x/OBS-Remote-Setup-9.9.9.exe", "digest": "sha256:%s"}]}' % GOOD).encode()
        with mock.patch.object(server, "fetch", return_value=api):
            r = server.latest_release(fresh=True)
        server._latest.update(at=0.0, release=None)
        self.assertEqual(r["setup_sha256"], GOOD)


class InstallerUpdateTests(unittest.TestCase):
    def run_update(self, release, download=EXE):
        with mock.patch.object(server, "fetch", return_value=download), \
                mock.patch.object(server.subprocess, "Popen") as popen:
            try:
                return server.update_with_installer(release), popen
            except RuntimeError as e:
                popen.assert_not_called()  # nothing runs when the check fails
                return e, popen

    def test_matching_download_runs(self):
        out, popen = self.run_update(rel())
        self.assertEqual(out, "9.9.9")
        exe = popen.call_args[0][0][0]
        self.assertTrue(os.path.basename(os.path.dirname(exe)).startswith("obs-remote-update-"))  # its own folder
        self.assertEqual(server.sha256_file(exe), GOOD)

    def test_changed_download_refused(self):
        out, _ = self.run_update(rel(), download=EXE + b"x")
        self.assertIn("doesn't match GitHub's checksum", str(out))

    def test_no_checksum_refused(self):
        out, _ = self.run_update(rel(sha=None))
        self.assertIn("didn't give a checksum", str(out))

    def test_not_a_program_refused(self):
        out, _ = self.run_update(rel(sha=hashlib.sha256(b"<html>").hexdigest()), download=b"<html>")
        self.assertIn("doesn't look like", str(out))


if __name__ == "__main__":
    unittest.main()
