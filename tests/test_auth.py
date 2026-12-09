import time
import unittest
from unittest import mock

import support  # noqa: F401  (paths first)
import auth

PW = "s3cret-pass"


class ChallengeTests(unittest.TestCase):
    def test_right_password_passes_once(self):
        n = auth.challenge()
        key = auth.proof(n, PW)
        self.assertIsNone(auth.check(key, PW))
        self.assertEqual(auth.check(key, PW), "The request expired. Try again.")  # replayed

    def test_wrong_password(self):
        n = auth.challenge()
        self.assertEqual(auth.check(auth.proof(n, "guess"), PW), "Wrong OBS websocket password")

    def test_wrong_password_still_uses_up_the_nonce(self):
        n = auth.challenge()
        auth.check(auth.proof(n, "guess"), PW)
        self.assertIsNotNone(auth.check(auth.proof(n, PW), PW))

    def test_unknown_nonce(self):
        self.assertEqual(auth.check(auth.proof("made-up", PW), PW), "The request expired. Try again.")

    def test_expired_nonce(self):
        n = auth.challenge()
        with mock.patch.object(auth.time, "time", return_value=time.time() + auth.NONCE_TTL + 1):
            self.assertEqual(auth.check(auth.proof(n, PW), PW), "The request expired. Try again.")

    def test_old_static_key_asks_for_reload(self):
        self.assertIn("Reload", auth.check(auth.secret(PW), PW))

    def test_missing_header(self):
        self.assertIsNotNone(auth.check(None, PW))
        self.assertIsNotNone(auth.check("", PW))

    def test_no_password_in_obs_means_no_key_needed(self):
        self.assertIsNone(auth.check(None, None))

    def test_empty_password_is_still_checked(self):
        n = auth.challenge()
        self.assertIsNone(auth.check(auth.proof(n, ""), ""))
        self.assertIsNotNone(auth.check(None, ""))

    def test_outstanding_nonces_are_capped(self):
        first = auth.challenge()
        for _ in range(auth.MAX_NONCES):
            auth.challenge()
        self.assertLessEqual(len(auth._nonces), auth.MAX_NONCES)
        self.assertIsNotNone(auth.check(auth.proof(first, PW), PW))  # the oldest went first

    def test_matches_the_page(self):
        # www/index.html authKey(): nonce + "." + sha64(nonce + ":" + sha64("obs-remote-listen:" + pw))
        import base64
        import hashlib
        sha64 = lambda s: base64.b64encode(hashlib.sha256(s.encode()).digest()).decode()
        n = auth.challenge()
        self.assertIsNone(auth.check(n + "." + sha64(n + ":" + sha64("obs-remote-listen:" + PW)), PW))


if __name__ == "__main__":
    unittest.main()
