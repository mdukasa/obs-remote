import os
import unittest

import support
import release


class ReleaseTests(unittest.TestCase):
    def test_next_version(self):
        self.assertEqual(release.next_version("1.14.3", "patch"), "1.14.4")
        self.assertEqual(release.next_version("1.14.3", "minor"), "1.15.0")
        self.assertEqual(release.next_version("1.14.3", "major"), "2.0.0")
        self.assertEqual(release.next_version("1.14.3", "1.20.0"), "1.20.0")
        for bad in ("1.14.3", "1.2.0", "v1.15", "soon"):
            with self.assertRaises(SystemExit):
                release.next_version("1.14.3", bad)

    def test_unreleased_section(self):
        text = "# Changelog\n\nintro\n\n## Unreleased\n\n**New thing**\n- detail\n\n## 1.0.0 (2026-01-01)\n\nold\n"
        start, end, notes = release.unreleased(text)
        self.assertEqual(notes, "**New thing**\n- detail")
        self.assertTrue(text[end:].startswith("## 1.0.0"))
        self.assertEqual(release.unreleased("## Unreleased\n\n## 1.0.0\n")[2], "")

    def test_title(self):
        self.assertEqual(release.title_from("**Safer on the network**\n- detail"), "Safer on the network")
        self.assertEqual(release.title_from("- Fixed the `thing`.\n- more"), "Fixed the thing")

    def test_changelog_has_unreleased_section(self):
        with open(os.path.join(support.ROOT, "CHANGELOG.md"), encoding="utf-8") as f:
            release.unreleased(f.read())


if __name__ == "__main__":
    unittest.main()
