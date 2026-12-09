"""Publish a release of OBS Remote: the steps in docs/FIELD-NOTES.md (Updates), checked and done in order.

    python release.py 1.15.0                 # or: patch / minor / major
    python release.py minor --prerelease     # try it on one PC first: py server.py update v1.15.0
    python release.py --promote 1.15.0       # then make that pre-release the one every copy updates to
    python release.py minor --dry-run        # show what would happen, change nothing

It checks: on main, nothing uncommitted, not behind GitHub, the tests pass, CHANGELOG.md's "## Unreleased" section
has notes, gh is signed in as the repository's owner. Then it bumps VERSION, dates the CHANGELOG section, commits
"<version>: <title>", pushes, and creates the GitHub release with that section as its notes. Publishing the release
starts the installer build (.github/workflows/installer.yml). Installed copies only move once it isn't a pre-release.
"""
import argparse
import datetime
import os
import re
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = "mdukasa/obs-remote"  # the same as server.REPO
CHANGELOG = os.path.join(HERE, "CHANGELOG.md")
# Added under every release's notes: the installer is unsigned (SignPath Foundation turned the application down, 2026-12-09).
FOOTER = "The installer is still unsigned, so Windows may say *Windows protected your PC*: click **More info** → **Run anyway**."


def run(*cmd, capture=True, check=True):
    p = subprocess.run(cmd, cwd=HERE, capture_output=capture, text=True, encoding="utf-8")
    if check and p.returncode:
        sys.exit("%s failed:\n%s" % (" ".join(cmd), (p.stderr or p.stdout or "").strip()))
    return (p.stdout or "").strip()


def current_version():
    with open(os.path.join(HERE, "VERSION"), encoding="utf-8") as f:
        return f.read().strip()


def next_version(cur, want):
    major, minor, patch = (int(x) for x in cur.split("."))
    bumps = {"major": (major + 1, 0, 0), "minor": (major, minor + 1, 0), "patch": (major, minor, patch + 1)}
    if want in bumps:
        return "%d.%d.%d" % bumps[want]
    if not re.fullmatch(r"\d+\.\d+\.\d+", want):
        sys.exit("Version must look like 1.15.0, or be patch / minor / major.")
    if tuple(map(int, want.split("."))) <= (major, minor, patch):
        sys.exit("%s isn't newer than %s." % (want, cur))
    return want


def unreleased(text):
    """(start, end, notes) of the "## Unreleased" section."""
    m = re.search(r"^## Unreleased[^\n]*\n(.*?)(?=^## |\Z)", text, re.S | re.M)
    if not m:
        sys.exit('CHANGELOG.md has no "## Unreleased" section.')
    return m.start(), m.end(), m.group(1).strip()


def title_from(notes):
    """The first line of the notes, without markdown, for the commit message."""
    line = notes.splitlines()[0]
    return re.sub(r"\*\*|__|`|^[-*]\s+", "", line).strip().rstrip(".")


def checks(version, dry):
    problems = []
    if run("git", "branch", "--show-current") != "main":
        problems.append("Not on main (git switch main, then merge your branch).")
    if run("git", "status", "--porcelain"):
        problems.append("There are uncommitted changes (git status).")
    run("git", "fetch", "--quiet", "origin", "main")
    behind = run("git", "rev-list", "--count", "HEAD..origin/main")
    if behind != "0":
        problems.append("main is %s commit(s) behind GitHub (git pull)." % behind)
    if run("git", "tag", "-l", "v" + version):
        problems.append("Tag v%s already exists." % version)
    login = run("gh", "api", "user", "--jq", ".login", check=False)
    owner = REPO.split("/")[0]
    if login != owner:
        problems.append("gh is signed in as %r, not %s (gh auth switch -u %s)." % (login, owner, owner))
    print("Running the tests...")
    t = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=HERE,
                       capture_output=True, text=True)
    if t.returncode:
        problems.append("The tests fail:\n" + (t.stderr or t.stdout)[-3000:])
    if problems:
        print("\n".join("- " + p for p in problems))
        if not dry:
            sys.exit("Nothing was changed.")


def release(want, prerelease, title, dry):
    cur = current_version()
    version = next_version(cur, want)
    with open(CHANGELOG, encoding="utf-8") as f:
        text = f.read()
    start, end, notes = unreleased(text)
    if not notes:
        sys.exit('Write what changed under "## Unreleased" in CHANGELOG.md first.')
    title = title or title_from(notes)
    checks(version, dry)
    dated = "## Unreleased\n\n## %s (%s)\n\n%s\n\n" % (version, datetime.date.today().isoformat(), notes)
    message = "%s: %s" % (version, title)
    print("\n%s -> %s%s\nCommit: %s\nNotes:\n%s\n" % (cur, version, " (pre-release)" if prerelease else "", message, notes))
    if dry:
        print("Dry run: nothing changed.")
        return
    with open(os.path.join(HERE, "VERSION"), "w", encoding="utf-8", newline="") as f:
        f.write(version)
    with open(CHANGELOG, "w", encoding="utf-8", newline="\n") as f:
        f.write(text[:start] + dated + text[end:].lstrip("\n"))
    run("git", "add", "VERSION", "CHANGELOG.md")
    run("git", "commit", "-q", "-m", message)
    run("git", "push", "--quiet", "origin", "main", capture=False)
    cmd = ["gh", "release", "create", "v" + version, "-R", REPO, "--target", "main",
           "--title", "OBS Remote " + version, "--notes", notes + ("\n\n" + FOOTER if FOOTER else "")]
    if prerelease:
        cmd.append("--prerelease")
    print(run(*cmd))
    print("The installer is being built: https://github.com/%s/actions" % REPO)
    if prerelease:
        print("Try it on one PC: py server.py update v%s. Then: python release.py --promote %s" % (version, version))


def promote(version):
    version = version.lstrip("vV")
    run("gh", "release", "edit", "v" + version, "-R", REPO, "--prerelease=false", "--latest")
    print("v%s is now the latest release: installed copies offer it within 10 minutes." % version)


def main():
    for stream in (sys.stdout, sys.stderr):  # notes have characters a Windows console's code page may lack
        try:
            stream.reconfigure(errors="replace")
        except AttributeError:
            pass
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("version", nargs="?", help="1.15.0, or patch / minor / major")
    ap.add_argument("--prerelease", action="store_true", help="publish as a pre-release (copies don't update to it)")
    ap.add_argument("--title", help="commit message after the version (default: the notes' first line)")
    ap.add_argument("--promote", metavar="VERSION", help="turn an earlier pre-release into the latest release")
    ap.add_argument("--dry-run", action="store_true", help="check and show, change nothing")
    a = ap.parse_args()
    if a.promote:
        return promote(a.promote)
    if not a.version:
        ap.error("give a version, or --promote VERSION")
    release(a.version, a.prerelease, a.title, a.dry_run)


if __name__ == "__main__":
    main()
