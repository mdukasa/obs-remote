"""Imported first by every test: run against this checkout, and keep logs and state out of the real data folder.

    python -m unittest discover -s tests -v
"""
import os
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ.setdefault("OBS_REMOTE_DATA", tempfile.mkdtemp(prefix="obs-remote-test-"))
os.environ["OBS_REMOTE_NO_TRAY"] = "1"
for p in (ROOT, os.path.join(ROOT, "setup")):
    if p not in sys.path:
        sys.path.insert(0, p)
