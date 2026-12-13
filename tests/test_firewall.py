"""Closing OBS's own port to the network (setup/core.py, setup/firewall.ps1; docs/AUTH-DESIGN.md §6a)."""
import json
import os
import unittest
from unittest import mock

import support  # noqa: F401  (paths first: a temporary data folder)
import core
import paths

SETTINGS = paths.data("settings.json")
LAN = "LocalSubnet"
TS = "LocalSubnet,100.64.0.0/255.192.0.0"


def rule(remote, port):
    return {"remote": remote, "port": str(port)}


class SettingsCase(unittest.TestCase):
    def setUp(self):
        self.addCleanup(self.clear)
        self.clear()

    @staticmethod
    def clear():
        if os.path.exists(SETTINGS):
            os.remove(SETTINGS)

    @staticmethod
    def write(value):
        with open(SETTINGS, "w", encoding="utf-8") as f:
            f.write(value if isinstance(value, str) else json.dumps(value))


class ExceptionTests(SettingsCase):
    def test_exceptions(self):
        self.write({"obs_allow": ["192.168.1.138", " 10.0.0.0/24 ", "nonsense", 5]})
        self.assertEqual(core.obs_exceptions(), ["192.168.1.138/32", "10.0.0.0/24"])
        self.write({"obs_allow": "192.168.1.20"})  # one address, not in a list
        self.assertEqual(core.obs_exceptions(), ["192.168.1.20/32"])


class RangeTests(unittest.TestCase):
    def test_nothing_allowed_blocks_everything(self):
        self.assertEqual(core.block_ranges(), ["0.0.0.0-255.255.255.255",
                                               "::-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff"])

    def test_an_exception_is_left_out(self):
        r = core.block_ranges(["192.168.1.138"])
        self.assertEqual(r[:2], ["0.0.0.0-192.168.1.137", "192.168.1.139-255.255.255.255"])
        self.assertFalse(core.is_allowed("192.168.1.137", ["192.168.1.138"]))
        self.assertTrue(core.is_allowed("192.168.1.138", ["192.168.1.138"]))
        self.assertTrue(core.is_allowed("::ffff:192.168.1.138", ["192.168.1.138"]))

    def test_edges_and_overlaps(self):
        self.assertEqual(core.block_ranges(["0.0.0.0/1", "128.0.0.0/2", "10.0.0.0/8"])[0],
                         "192.0.0.0-255.255.255.255")
        self.assertEqual(core.block_ranges(["255.255.255.255"])[0], "0.0.0.0-255.255.255.254")
        self.assertEqual(core.block_ranges(["fd00::/8"])[1:],
                         ["::-fcff:ffff:ffff:ffff:ffff:ffff:ffff:ffff", "fe00::-ffff:ffff:ffff:ffff:ffff:ffff:ffff:ffff"])

    def test_every_address_is_either_blocked_or_allowed(self):
        allow = ["192.168.1.138", "192.168.1.140/31", "100.64.0.0/10"]
        blocked = core._spans(core.block_ranges(allow))
        for ip in ("0.0.0.0", "8.8.8.8", "192.168.1.137", "192.168.1.138", "192.168.1.139", "192.168.1.141",
                   "192.168.1.142", "100.64.0.1", "100.128.0.0", "255.255.255.255"):
            inside = core.is_allowed(ip, allow)
            hit = core.is_allowed(ip, core.block_ranges(allow))
            self.assertNotEqual(inside, hit, ip)
        self.assertEqual(len(blocked), 5)  # 4 IPv4 gaps + all of IPv6

    def test_windows_ways_of_writing_addresses_compare_equal(self):
        # how the firewall's COM interface reads back what New-NetFirewallRule was given
        self.assertEqual(core._spans(["192.168.1.138/255.255.255.255"]), core._spans(["192.168.1.138"]))
        self.assertEqual(core._spans(["100.64.0.0/255.192.0.0"]), core._spans(["100.64.0.0/10"]))
        self.assertEqual(core._spans(["*"]), core._spans(core.block_ranges()))


class FirewallOkTests(unittest.TestCase):
    def rules(self, ws=rule(LAN, 4455), block=None, page=rule(LAN, 8765)):
        return {core.RULE_PAGE: page, core.RULE_WS: ws, core.RULE_BLOCK: block}

    def test_closed(self):
        block = rule(",".join(core.block_ranges()), 4455)
        self.assertTrue(core.firewall_ok(self.rules(ws=None, block=block), 8765, 4455, False, allow=[]))
        self.assertTrue(core.firewall_ok(self.rules(ws=None, block=rule("*", 4455)), 8765, 4455, False, allow=[]))
        # rules from before 1.18 (OBS's port open to the network): need replacing
        self.assertFalse(core.firewall_ok(self.rules(), 8765, 4455, False, allow=[]))
        # the old allow rule left beside the block: harmless (Block wins) but not what apply_firewall makes
        self.assertFalse(core.firewall_ok(self.rules(block=block), 8765, 4455, False, allow=[]))
        # OBS's port changed since
        self.assertFalse(core.firewall_ok(self.rules(ws=None, block=block), 8765, 4456, False, allow=[]))

    def test_closed_with_an_exception(self):
        allow = ["192.168.1.138/32"]
        block = rule(",".join(core.block_ranges(allow)), 4455)
        ok = self.rules(ws=rule("192.168.1.138/255.255.255.255", 4455), block=block)
        self.assertTrue(core.firewall_ok(ok, 8765, 4455, False, allow=allow))
        self.assertFalse(core.firewall_ok(ok, 8765, 4455, False, allow=["192.168.1.139"]))
        self.assertFalse(core.firewall_ok(ok, 8765, 4455, False, allow=[]))

    def test_unreadable_rule_is_not_ok(self):
        self.assertFalse(core.firewall_ok(self.rules(ws=None, block=rule("garbage", 4455)), 8765, 4455, False, allow=[]))


class ApplyTests(SettingsCase):
    def run_apply(self, **kw):
        with mock.patch.object(core, "shell_run", return_value=0) as run:
            core.apply_firewall(8765, 4455, **kw)
        file, args = run.call_args[0]
        self.assertEqual((file, run.call_args[1]), ("powershell", {"admin": True}))
        return args

    def value(self, args, name):
        return args[args.index(name) + 1] if name in args else None

    def test_always_closed(self):
        args = self.run_apply(tailscale=True)
        self.assertEqual(self.value(args, "-ObsPort"), "4455")
        self.assertIn("-Tailscale", args)
        self.assertEqual(self.value(args, "-BlockFrom").split(","), core.block_ranges())
        self.assertNotIn("-ObsFrom", args)

    def test_closed_with_an_exception(self):
        self.write({"obs_allow": ["192.168.1.138"]})
        args = self.run_apply(tailscale=False)
        self.assertEqual(self.value(args, "-BlockFrom").split(","), core.block_ranges(["192.168.1.138"]))
        self.assertEqual(self.value(args, "-ObsFrom"), "192.168.1.138/32")

    def test_remove(self):
        args = self.run_apply(tailscale=False, remove=True)
        self.assertEqual(args[-1], "-Remove")
        self.assertNotIn("-BlockFrom", args)


class QrTests(unittest.TestCase):
    def test_codes_hold_only_the_address(self):
        for c in core.phone_codes([{"ip": "192.168.1.50", "alias": "Wi-Fi"}], "100.64.0.5", 8765,
                                  https="https://pc.ts.net/"):
            self.assertEqual(c["qr"], c["url"])
            self.assertNotIn("#", c["qr"])


class ScriptTests(unittest.TestCase):
    def test_firewall_ps1_handles_all_three_rules_and_is_ascii(self):
        with open(os.path.join(core.SETUP, "firewall.ps1"), "rb") as f:
            text = f.read()
        text.decode("ascii")  # Windows PowerShell 5.1 misreads UTF-8 without a BOM
        for name in (core.RULE_PAGE, core.RULE_WS, core.RULE_BLOCK):
            self.assertIn(name.encode(), text)
        self.assertIn(b"-Action Block", text)


if __name__ == "__main__":
    unittest.main()
