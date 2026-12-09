#!/usr/bin/env python3
"""Push main plus your personal files to the private repo.

  uv run push-private [--dry-run]

The personal files (`personal` under [tool.badgeware] in pyproject.toml:
your identities and photos) are gitignored, so the public repo never sees
them. This builds one commit holding the committed main plus those files as
they are on disk, on top of the private repo's main, and pushes it there.
Your working tree, index and branches are left alone.

The private repo is the git remote named `private`. To get everything back
on another machine, clone the private repo and copy the personal files out of
it into a clone of the public one.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from tools import ROOT, settings

REMOTE = "private"
BRANCH = "main"


def git(*args: str, env: dict | None = None, check: bool = True) -> str:
    result = subprocess.run(["git", *args], cwd=ROOT, env=env, text=True, capture_output=True)
    if check and result.returncode != 0:
        sys.exit(f"push-private: git {' '.join(args)} failed:\n{result.stderr.strip()}")
    return result.stdout.strip()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--dry-run", action="store_true", help="build the commit and show it, don't push")
    args = parser.parse_args()

    personal = settings()["personal"]
    if REMOTE not in git("remote").split():
        sys.exit(f"push-private: no git remote named {REMOTE!r}")

    git("fetch", "--quiet", REMOTE)
    remote_head = git("rev-parse", "--verify", "--quiet", f"{REMOTE}/{BRANCH}", check=False) or None

    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index")}
        git("read-tree", BRANCH, env=env)
        git("add", "--force", "--", *personal, env=env)
        tree = git("write-tree", env=env)
        added = git("diff", "--cached", "--name-status", BRANCH, env=env)

    if remote_head and git("rev-parse", f"{remote_head}^{{tree}}") == tree:
        print("push-private: the private repo is already up to date")
        return

    parents = ["-p", BRANCH] + (["-p", remote_head] if remote_head else [])
    message = f"personal: identities and photos, on {git('rev-parse', '--short', BRANCH)}"
    commit = git("commit-tree", tree, *parents, "-m", message)

    print(f"personal files on top of {BRANCH}:\n{added}")
    if args.dry_run:
        print(f"push-private: built {commit[:7]}; not pushed (--dry-run)")
        return
    subprocess.run(["git", "push", REMOTE, f"{commit}:refs/heads/{BRANCH}"], cwd=ROOT, check=True)


if __name__ == "__main__":
    main()
