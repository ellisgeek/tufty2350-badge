#!/usr/bin/env python3
"""Build system/: the badge's /system folder as this repo wants it.

  tools/assemble           rebuild system/ if anything it's made from changed
  tools/assemble --force   rebuild it anyway

system/ isn't in git. It's Pimoroni's stock firmware files (the submodule at
upstream/tufty2350, its firmware/ folder) with this repo's own files over the
top:

  apps/<app>/    an app. With an __init__.py it's a whole app and replaces any
                 stock app of the same name; without one, its files are added
                 into the stock app (apps/gallery/images/ adds pictures).
  secrets.py     Wi-Fi, region and timezone. Not in git; the stock template is
                 used until it exists.

and anything listed in [tool.badgeware] leave_out (pyproject.toml) taken away.

Your files are symlinked in, not copied, so an edit shows up in system/ (and
the simulators) straight away. Only adding or removing a file needs a rebuild,
and the tools that use system/ (sim, agent-sim, badge) run this first.

Windows only allows symlinks with Developer Mode on (Settings > System > For
developers). Without it your files are copied, and any edit triggers a rebuild
the next time a tool runs this.
"""

import hashlib
import os
import shutil
import subprocess
import sys
import tempfile
from functools import cache
from pathlib import Path

from tools import ROOT, SYSTEM, settings

APPS = ROOT / "apps"
SECRETS = ROOT / "secrets.py"
STAMP = SYSTEM / ".assembled"     # what it was built from; also marks system/ as ours to replace


@cache
def can_symlink() -> bool:
    """False on Windows without Developer Mode (or admin rights)."""
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        try:
            (Path(tmp) / "link").symlink_to("target")
        except OSError:
            return False
    return True


def fingerprint(upstream: Path, leave_out: list[str]) -> str:
    """Everything a rebuild depends on: the upstream commit, the settings,
    and which of our files exist (their contents come through the links;
    without links, their sizes and times too)."""
    head = subprocess.run(["git", "-C", str(upstream), "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    ours = sorted(p.relative_to(ROOT).as_posix() for p in APPS.rglob("*") if not p.name.startswith("."))
    if not can_symlink():
        ours = [f"{rel} {(ROOT / rel).stat().st_size} {(ROOT / rel).stat().st_mtime_ns}" for rel in ours]
        if SECRETS.exists():
            ours.append(str(SECRETS.stat().st_mtime_ns))
    parts = [head, *leave_out, *ours, str(SECRETS.exists())]
    return hashlib.sha256("\n".join(parts).encode()).hexdigest()


def link(source: Path, target: Path) -> None:
    """target becomes a relative symlink to source, replacing what was there."""
    if target.is_symlink() or target.is_file():
        target.unlink()
    elif target.is_dir():
        shutil.rmtree(target)
    target.parent.mkdir(parents=True, exist_ok=True)
    if not can_symlink():
        if source.is_dir():
            shutil.copytree(source, target, ignore=shutil.ignore_patterns(".*", "__pycache__"))
        else:
            shutil.copyfile(source, target)
        return
    target.symlink_to(os.path.relpath(source, target.parent))


def overlay(ours: Path, target: Path) -> None:
    """Put one of our folders over the stock tree: a whole app replaces, a
    partial folder adds its files."""
    if (ours / "__init__.py").exists() or not target.exists():
        link(ours, target)
        return
    for entry in sorted(ours.iterdir()):
        if entry.name.startswith("."):
            continue
        if entry.is_dir():
            overlay(entry, target / entry.name)
        else:
            link(entry, target / entry.name)


def assemble(force: bool = False, quiet: bool = False) -> None:
    config = settings()
    upstream = ROOT / config["upstream"]
    firmware = upstream / "firmware"
    if not firmware.is_dir():
        sys.exit(f"assemble: {firmware.relative_to(ROOT)} is missing; run: git submodule update --init")

    leave_out = config.get("leave_out", [])
    stamp = fingerprint(upstream, leave_out)
    if not force and STAMP.exists() and STAMP.read_text() == stamp:
        return
    if SYSTEM.exists() and not STAMP.exists():
        sys.exit("assemble: system/ exists but wasn't built by this script; move it aside first")

    if SYSTEM.exists():
        shutil.rmtree(SYSTEM)       # unlinks our symlinks; never follows them
    shutil.copytree(firmware, SYSTEM, ignore=shutil.ignore_patterns(".*"))
    for rel in leave_out:
        gone = SYSTEM / rel
        if gone.is_dir():
            shutil.rmtree(gone)
        elif gone.exists():
            gone.unlink()

    for app in sorted(APPS.iterdir()) if APPS.is_dir() else []:
        if app.is_dir() and not app.name.startswith("."):
            overlay(app, SYSTEM / "apps" / app.name)

    if SECRETS.exists():
        link(SECRETS, SYSTEM / "secrets.py")
    elif not quiet:
        print("assemble: no secrets.py, so system/ has the stock one (no Wi-Fi). To set yours:\n"
              f"  cp {(firmware / 'secrets.py').relative_to(ROOT)} secrets.py   # then edit it")

    STAMP.write_text(stamp)
    if not quiet:
        print(f"assemble: built system/ from {config['upstream']} "
              f"({len(leave_out)} left out) and apps/")


def main() -> None:
    assemble(force="--force" in sys.argv, quiet="--quiet" in sys.argv)


if __name__ == "__main__":
    main()
