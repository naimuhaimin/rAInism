"""Publish the current `main` to the public GitHub repository WITHOUT the local history.

    python tools/publish_github.py            # add one commit on top of the public branch (normal use)
    python tools/publish_github.py --replace  # first time: replace everything on GitHub with one fresh commit

Why: older local commits contain the thesis drafts (report/) and the raw JPS workbook, which must not be public
(student decision 2026-12-22). Only main's CURRENT file tree is sent, never its history. Vercel redeploys on each
publish. Refuses if the tree contains report/, a raw .xlsx, .env, instance/ or a database file.
"""
from __future__ import annotations

import argparse
import subprocess
import sys

REMOTE, BRANCH = "origin", "master"          # GitHub's default branch for this repository (Vercel deploys it)
FORBIDDEN = ("report/", "data/raw/", "instance/")
ALLOWED = {"data/raw/README.md", "data/raw/SHA256SUMS", ".env.example"}


def git(*args: str, check: bool = True) -> str:
    r = subprocess.run(["git", *args], capture_output=True, text=True, encoding="utf-8")
    if check and r.returncode != 0:
        sys.exit(f"git {' '.join(args)} failed:\n{r.stderr.strip()}")
    return r.stdout.strip()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--replace", action="store_true", help="replace the GitHub branch with one fresh commit")
    a = ap.parse_args()
    if git("status", "--porcelain", "--untracked-files=no"):
        sys.exit("Commit or discard your changes first (the published files are main's last commit).")
    files = git("ls-tree", "-r", "--name-only", "main").splitlines()
    bad = [f for f in files if f not in ALLOWED and (f.startswith(FORBIDDEN) or f.endswith((".db", ".bundle", ".xlsx"))
                                                     or f.split("/")[-1].startswith(".env"))]
    if bad:
        sys.exit("Refusing to publish private files:\n  " + "\n  ".join(bad[:20]))
    tree = git("rev-parse", "main^{tree}")
    src = git("log", "-1", "--format=%h %s", "main")
    msg = f"Publish {src}"
    if a.replace:
        commit = git("commit-tree", tree, "-m", msg)
        git("push", "--force", REMOTE, f"{commit}:refs/heads/{BRANCH}")
    else:
        git("fetch", "-q", REMOTE, BRANCH)
        parent = git("rev-parse", "FETCH_HEAD")
        if git("rev-parse", f"{parent}^{{tree}}") == tree:
            print("GitHub already has these files; nothing to publish.")
            return 0
        commit = git("commit-tree", tree, "-p", parent, "-m", msg)
        git("push", REMOTE, f"{commit}:refs/heads/{BRANCH}")
    print(f"Published {len(files)} files as {commit[:7]} to {REMOTE}/{BRANCH} ({msg}).")
    return 0


if __name__ == "__main__":
    sys.exit(main())
