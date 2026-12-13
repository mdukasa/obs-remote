import json
import os
import shutil
import tempfile
import threading
import time
import unittest
from unittest import mock

import support  # noqa: F401  (paths first)
import accounts

FAST = (2 ** 4, 8, 1)  # a cheap scrypt cost, so the tests don't spend 350 ms on every hash
PW = "correct horse battery"


class Base(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp(prefix="obs-remote-accounts-")
        self.addCleanup(shutil.rmtree, self.dir, True)
        self.t = 1_800_000_000.0
        self.acc = self.make()
        self.acc.add_user("imam", PW)

    def make(self):
        a = accounts.Accounts(self.dir, clock=lambda: self.t, params=FAST)
        a.fail_floor = 0
        return a

    def login(self, user="imam", pw=PW, ip="192.168.1.50", **kw):
        return self.acc.login(user, pw, ip, **kw)

    def wrong(self, times, user="imam"):
        # each from its own address, so the per-IP rate limit stays out of the way
        for i in range(times):
            self.assertEqual(self.acc.login(user, "wrong", "10.0.0.%d" % i).status, 401)

    def file(self, name):
        with open(os.path.join(self.dir, name), encoding="utf-8") as f:
            return f.read()


class PasswordTests(unittest.TestCase):
    def test_real_cost_and_format(self):
        h = accounts.hash_password(PW)
        self.assertTrue(h.startswith("scrypt$16384$8$5$"))
        self.assertEqual(accounts.verify_password(PW, h), (True, False))
        self.assertEqual(accounts.verify_password("nope", h), (False, False))

    def test_salted(self):
        self.assertNotEqual(accounts.hash_password(PW, FAST), accounts.hash_password(PW, FAST))

    def test_old_cost_needs_rehash(self):
        self.assertEqual(accounts.verify_password(PW, accounts.hash_password(PW, (2 ** 3, 8, 1)), FAST), (True, True))

    def test_unreadable_hashes_never_match(self):
        for bad in (None, "", "plain", "pbkdf2$1$2$3$aa$bb", "scrypt$16$8$1$!!$!!", "scrypt$x$8$1$aaaa$bbbb",
                    "scrypt$1073741824$8$1$AAAAAAAAAAAAAAAAAAAAAA==$AAAA"):  # last: a cost far over MAX_MEMORY
            self.assertEqual(accounts.verify_password(PW, bad, FAST), (False, False), bad)


class UserTests(Base):
    def test_usernames(self):
        for bad in ("", " ", "has space", "-dash", "x" * 33, "naïve"):
            with self.assertRaises(ValueError):
                self.acc.add_user(bad, PW)
        self.acc.add_user("  Abu.Bakr_2 ", PW)  # stored trimmed and lower-case
        self.assertIn("abu.bakr_2", [u["username"] for u in self.acc.list_users()])

    def test_duplicate_ignores_case(self):
        with self.assertRaises(ValueError):
            self.acc.add_user("IMAM", "other")

    def test_bad_passwords(self):
        for bad in ("", None, "x" * (accounts.MAX_PASSWORD + 1)):
            with self.assertRaises(ValueError):
                self.acc.add_user("new", bad)

    def test_unknown_user(self):
        for change in (lambda: self.acc.set_password("ghost", PW), lambda: self.acc.set_disabled("ghost", True),
                       lambda: self.acc.remove_user("ghost")):
            with self.assertRaises(ValueError):
                change()

    def test_list_has_no_secrets(self):
        self.assertTrue(self.acc.has_users())
        u = self.acc.list_users()[0]
        self.assertEqual(u["username"], "imam")
        self.assertNotIn("hash", u)
        self.assertNotIn("scrypt", json.dumps(u))
        self.assertEqual(u["devices"], 0)  # a count, never the tokens' hashes

    def test_no_users_means_nobody_signs_in(self):
        empty = accounts.Accounts(tempfile.mkdtemp(dir=self.dir), clock=lambda: self.t, params=FAST)
        empty.fail_floor = 0
        self.assertFalse(empty.has_users())
        self.assertEqual(empty.login("imam", PW, "192.168.1.50").status, 401)

    def test_nothing_secret_is_stored(self):
        r = self.login()
        stored = self.file("users.json") + self.file("sessions.json")
        for secret in (PW, r.token, r.device):
            self.assertNotIn(secret, stored)

    def test_files_are_replaced_whole(self):
        self.login()
        self.assertFalse([f for f in os.listdir(self.dir) if f.endswith(".tmp")])


class LoginTests(Base):
    def test_sign_in_and_out(self):
        r = self.login()
        self.assertTrue(r.ok)
        self.assertEqual(self.acc.session_user(r.token), {"username": "imam", "remember": False})
        self.acc.logout(r.token)
        self.assertIsNone(self.acc.session_user(r.token))

    def test_username_case_and_spaces(self):
        self.assertTrue(self.login(" IMAM ").ok)

    def test_wrong_password_and_unknown_user_look_the_same(self):
        a, b = self.login(pw="wrong"), self.login("nobody")
        self.assertEqual((a.status, a.error), (b.status, b.error))
        self.assertEqual(a.error, accounts.WRONG)

    def test_unknown_user_does_the_same_hashing(self):
        with mock.patch.object(accounts, "_scrypt", wraps=accounts._scrypt) as h:
            self.login(pw="wrong")
            real = h.call_count
            h.reset_mock()
            self.login("nobody")
            self.acc.login("nobody2", "x", "192.168.1.51")  # the dummy hash is made once, then reused
            h.reset_mock()
            self.acc.login("nobody3", "x", "192.168.1.52")
            self.assertEqual(h.call_count, real)

    def test_failures_take_at_least_the_floor(self):
        self.acc.fail_floor = 0.2
        start = time.monotonic()
        self.login("nobody")
        self.assertGreaterEqual(time.monotonic() - start, 0.18)  # Windows' clock ticks every ~15 ms

    def test_empty_fields(self):
        for user, pw in (("", PW), ("imam", ""), ("imam", None)):
            self.assertEqual(self.acc.login(user, pw, "192.168.1.50").status, 401)

    def test_disabled_user_gets_the_generic_answer(self):
        self.acc.set_disabled("imam", True)
        r = self.login()
        self.assertEqual((r.status, r.error), (401, accounts.WRONG))
        self.acc.set_disabled("imam", False)
        self.assertTrue(self.login(ip="192.168.1.51").ok)

    def test_rehashes_at_the_new_cost(self):
        stronger = accounts.Accounts(self.dir, clock=lambda: self.t, params=(2 ** 5, 8, 1))
        self.assertTrue(stronger.login("imam", PW, "192.168.1.50").ok)
        self.assertIn('"scrypt$32$8$1$', self.file("users.json"))
        self.assertTrue(stronger.login("imam", PW, "192.168.1.51").ok)

    def test_unreadable_users_file_refuses_everyone(self):
        r = self.login()
        with open(os.path.join(self.dir, "users.json"), "w") as f:
            f.write("{")
        self.assertEqual(self.login(ip="192.168.1.51").status, 503)
        self.assertIsNone(self.acc.session_user(r.token))


class ThrottleTests(Base):
    def test_rate_limit_per_ip(self):
        for _ in range(accounts.RATE_LIMIT):
            self.assertNotEqual(self.login("nobody", ip="1.2.3.4").status, 429)
        with mock.patch.object(accounts, "_scrypt") as h:
            r = self.login(ip="1.2.3.4")
            h.assert_not_called()  # turned away before any hashing
        self.assertEqual((r.status, r.retry_after), (429, accounts.RATE_WINDOW))
        self.assertTrue(self.login(ip="5.6.7.8").ok)  # other addresses unaffected
        self.t += accounts.RATE_WINDOW
        self.assertTrue(self.login(ip="1.2.3.4").ok)

    def test_account_waits_after_five_failures(self):
        self.wrong(accounts.FREE_FAILS - 1)
        self.wrong(1)  # the fifth: from now on each failure makes the next attempt wait, doubling
        with mock.patch.object(accounts, "_scrypt") as h:
            r = self.login(ip="192.168.1.60")
            h.assert_not_called()
        self.assertEqual((r.status, r.retry_after), (429, 1))
        self.t += 1
        self.wrong(1)
        self.assertEqual(self.login(ip="192.168.1.61").retry_after, 2)
        self.t += 2
        self.assertTrue(self.login(ip="192.168.1.62").ok)  # the right password, after waiting, works...
        self.assertEqual(self.acc.list_users()[0]["wait"], 0)
        self.wrong(accounts.FREE_FAILS - 1)  # ...and clears the count
        self.assertTrue(self.login(ip="192.168.1.63").ok)

    def test_wait_is_capped(self):
        self.assertEqual(accounts._delay(4), 0)
        self.assertEqual(accounts._delay(5), 1)
        self.assertEqual(accounts._delay(7), 4)
        self.assertEqual(accounts._delay(40), accounts.MAX_WAIT)

    def test_unknown_usernames_wait_the_same_way(self):
        self.wrong(accounts.FREE_FAILS, user="nobody")
        self.wrong(accounts.FREE_FAILS, user="imam")
        a, b = self.login("nobody", ip="192.168.1.70"), self.login(ip="192.168.1.71")
        self.assertEqual((a.status, a.error, a.retry_after), (b.status, b.error, b.retry_after))

    def test_known_device_skips_the_wait(self):
        device = self.login().device
        self.wrong(accounts.FREE_FAILS)
        self.assertEqual(self.login(ip="192.168.1.80").status, 429)
        r = self.login(ip="192.168.1.81", device=device)
        self.assertTrue(r.ok)
        self.assertEqual(r.device, device)  # the same device keeps its token

    def test_device_of_another_user_does_not(self):
        self.acc.add_user("muadhin", PW)
        theirs = self.login("muadhin").device
        self.wrong(accounts.FREE_FAILS)
        self.assertEqual(self.login(ip="192.168.1.82", device=theirs).status, 429)
        self.assertEqual(self.login(ip="192.168.1.83", device="made-up").status, 429)

    def test_devices_are_capped(self):
        for i in range(accounts.MAX_DEVICES + 5):
            self.assertTrue(self.login(ip="10.1.0.%d" % i).ok)
        self.assertEqual(self.acc.list_users()[0]["devices"], accounts.MAX_DEVICES)

    def test_one_hash_at_a_time(self):
        self.acc._slot.acquire()
        try:
            with mock.patch.object(accounts, "HASH_WAIT", 0.05):
                r = self.login()
        finally:
            self.acc._slot.release()
        self.assertEqual(r.status, 503)
        self.assertTrue(self.login(ip="192.168.1.51").ok)

    def test_concurrent_logins_never_hash_together(self):
        busy, most = [0], [0]
        lock = threading.Lock()
        real = accounts._scrypt

        def counting(*a):
            with lock:
                busy[0] += 1
                most[0] = max(most[0], busy[0])
            time.sleep(0.02)
            try:
                return real(*a)
            finally:
                with lock:
                    busy[0] -= 1
        with mock.patch.object(accounts, "_scrypt", side_effect=counting):
            threads = [threading.Thread(target=self.login, kwargs={"ip": "10.2.0.%d" % i}) for i in range(6)]
            for t in threads:
                t.start()
            for t in threads:
                t.join()
        self.assertEqual(most[0], 1)


class SessionTests(Base):
    def test_unticked_ends_after_12_hours_unused(self):
        tok = self.login().token
        self.t += accounts.SHORT_IDLE - 10
        self.assertIsNotNone(self.acc.session_user(tok))  # used: the 12 hours start again
        self.t += accounts.SHORT_IDLE - 10
        self.assertIsNotNone(self.acc.session_user(tok))
        self.t += accounts.SHORT_IDLE + 1
        self.assertIsNone(self.acc.session_user(tok))

    def test_remember_me_lasts_30_days_unused(self):
        r = self.login(remember=True)
        self.assertTrue(r.remember)
        self.t += accounts.SHORT_IDLE + 1
        self.assertEqual(self.acc.session_user(r.token)["remember"], True)
        self.t += accounts.LONG_IDLE + 1
        self.assertIsNone(self.acc.session_user(r.token))

    def test_nothing_outlives_90_days(self):
        tok = self.login(remember=True).token
        for _ in range(4):  # used every 25 days
            self.t += 25 * 86400
            last = self.acc.session_user(tok)
        self.assertIsNone(last)

    def test_survives_a_restart(self):
        tok = self.login().token
        self.assertIsNotNone(self.make().session_user(tok))

    def test_password_change_signs_out_everywhere(self):
        a, b = self.login().token, self.login(ip="192.168.1.51").token
        self.acc.set_password("imam", "new password")
        self.assertIsNone(self.acc.session_user(a))
        self.assertIsNone(self.acc.session_user(b))
        self.assertEqual(self.login(ip="192.168.1.52").status, 401)
        self.assertTrue(self.login(pw="new password", ip="192.168.1.53").ok)

    def test_disable_sign_out_and_remove(self):
        self.acc.add_user("muadhin", PW)
        mine, theirs = self.login().token, self.login("muadhin", ip="192.168.1.51").token
        self.acc.sign_out("imam")
        self.assertIsNone(self.acc.session_user(mine))
        self.assertIsNotNone(self.acc.session_user(theirs))  # only that user
        self.acc.set_disabled("muadhin", True)
        self.assertIsNone(self.acc.session_user(theirs))
        tok = self.login(ip="192.168.1.52").token
        self.acc.remove_user("imam")
        self.assertIsNone(self.acc.session_user(tok))
        self.assertEqual(self.login(ip="192.168.1.53").status, 401)

    def test_changes_from_the_setup_window_are_seen_at_once(self):
        tok = self.login().token
        self.make().set_disabled("imam", True)  # another Accounts on the same folder, as the setup window has
        self.assertIsNone(self.acc.session_user(tok))
        self.make().add_user("newcomer", PW)
        self.assertTrue(self.login("newcomer", ip="192.168.1.51").ok)

    def test_bad_tokens(self):
        for bad in (None, "", 42, "x" * 300, "made-up"):
            self.assertIsNone(self.acc.session_user(bad))
        self.acc.logout(None)
        self.acc.logout("made-up")

    def test_last_seen_is_saved_at_most_once_a_minute(self):
        tok = self.login().token
        before = self.file("sessions.json")
        self.t += accounts.TOUCH_EVERY - 1
        self.acc.session_user(tok)
        self.assertEqual(self.file("sessions.json"), before)
        self.t += 1
        self.acc.session_user(tok)
        self.assertNotEqual(self.file("sessions.json"), before)

    def test_unreadable_sessions_file_refuses(self):
        tok = self.login().token
        with open(os.path.join(self.dir, "sessions.json"), "w") as f:
            f.write("[]")
        self.assertIsNone(self.acc.session_user(tok))


class LockTests(Base):
    def test_writers_wait_for_each_other(self):
        other = self.make()
        with mock.patch.object(accounts, "LOCK_WAIT", 0.2):
            with self.acc._locked():
                with self.assertRaises(accounts.AccountsError):
                    other.add_user("blocked", PW)
            other.add_user("after", PW)  # free again once released
        self.assertIn("after", [u["username"] for u in self.acc.list_users()])


if __name__ == "__main__":
    unittest.main()
