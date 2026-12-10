"""Rules about the repository itself that have bitten before."""
import glob
import os
import unittest

import support
import qr

ROOT = support.ROOT


class RepoTests(unittest.TestCase):
    def test_ps1_files_are_ascii(self):
        # Windows PowerShell 5.1 reads BOM-less scripts in the ANSI code page.
        for path in glob.glob(os.path.join(ROOT, "**", "*.ps1"), recursive=True):
            with open(path, "rb") as f:
                data = f.read()
            bad = [i for i, b in enumerate(data) if b > 127]
            self.assertFalse(bad, "%s has non-ASCII bytes at %s" % (os.path.relpath(path, ROOT), bad[:5]))

    def test_version_file(self):
        with open(os.path.join(ROOT, "VERSION"), encoding="utf-8") as f:
            self.assertRegex(f.read().strip(), r"^\d+\.\d+\.\d+$")


    def test_phone_bar_colours_match_the_app(self):
        # Phones colour their own status and navigation bars from theme-color (browser) or the manifest (installed
        # app); both must be the app bars' colour, or a strip of another shade shows above and below the app.
        import json
        import re
        www = os.path.join(support.ROOT, "www")
        css = open(os.path.join(www, "app.css"), encoding="utf-8").read()
        bg = re.search(r"--surface:(#[0-9a-f]{6})", css).group(1)
        meta = re.search(r'name="theme-color" content="(#[0-9a-f]{6})"', open(os.path.join(www, "index.html"), encoding="utf-8").read()).group(1)
        man = json.load(open(os.path.join(www, "manifest.webmanifest"), encoding="utf-8"))
        self.assertEqual({meta, man["theme_color"], man["background_color"]}, {bg})
        # the header is a full-width bar; the tab bar floats as a pill, so what shows round it is the page itself
        for bar in ("header", "html,body"):
            self.assertRegex(css, r"\n%s\{[^}]*background:var\(--surface\)" % bar)


class QrTests(unittest.TestCase):
    URLS = ["http://192.168.1.50:8765/", "http://192.168.1.50:8765/#pw=abc%20def&port=4456",
            "http://100.101.102.103:8765/#pw=" + "x" * 120]

    def test_shape(self):
        for url in self.URLS:
            m = qr.make(url)
            n = len(m)
            self.assertEqual((n - 17) % 4, 0)
            self.assertTrue(all(len(r) == n for r in m))
            for x, y in ((0, 0), (n - 7, 0), (0, n - 7)):  # finder patterns: dark ring, light ring, dark 3x3 core
                self.assertTrue(all(m[y][x + i] and m[y + 6][x + i] and m[y + i][x] and m[y + i][x + 6] for i in range(7)))
                self.assertTrue(all(m[y + 2 + i][x + 2 + j] for i in range(3) for j in range(3)))

    def test_decodes(self):
        try:
            import cv2
            import numpy as np
        except ImportError:
            self.skipTest("opencv-python not installed")
        det = cv2.QRCodeDetector()
        for url in self.URLS:
            rows = qr.rows(url, quiet=4)
            img = np.array([[0 if c == "1" else 255 for c in r] for r in rows], dtype=np.uint8)
            img = cv2.resize(img, None, fx=8, fy=8, interpolation=cv2.INTER_NEAREST)
            text, _, _ = det.detectAndDecode(img)
            self.assertEqual(text, url)


if __name__ == "__main__":
    unittest.main()
