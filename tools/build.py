"""The build: system/, the badge's /system as this repo wants it.

  uv run assemble           rebuild system/ if anything it's made from changed
  uv run assemble --force   rebuild it anyway

Besides building it, this module answers every question about the build, so
no other tool walks system/ itself (see Build): which files are in it
(belongs() is the one rule), which app a name or path means, and where a
path really lives. Build is also the build's tree for deploy and pull
(tools/badgesync.py).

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
from collections.abc import Iterable
from functools import cache
from pathlib import Path

from tools import ROOT, SYSTEM, settings
from tools.badgesync import Listing, digest, is_junk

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
    ours = sorted(p.relative_to(ROOT).as_posix() for p in APPS.rglob("*")
                  if all(belongs(part) for part in p.relative_to(APPS).parts))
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
        if not belongs(entry.name):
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


def belongs(name: str) -> bool:
    """The one rule for what is part of the build, so the badge, the simulator
    and the agent runner all see the same files: no hidden names (.git,
    .DS_Store...), no __pycache__, and no junk an OS leaves around (Thumbs.db...)."""
    return not name.startswith(".") and name != "__pycache__" and not is_junk(name)


class Build:
    """The build at root (system/), made from the repo at repo. Read-only
    questions work on it as it is; fresh_build() rebuilds it first."""

    algorithms = ("sha256", "crc32")

    def __init__(self, root: Path = SYSTEM, repo: Path = ROOT):
        self.root, self.repo = root, repo

    # ── what is in it ──

    def files(self) -> dict[str, Path]:
        """Every file in the build: its path on the badge's /system -> the
        file, through the links into apps/."""
        found = {}
        for folder, subdirs, names in os.walk(self.root, followlinks=True):
            subdirs[:] = sorted(d for d in subdirs if belongs(d))
            base = Path(folder).relative_to(self.root).as_posix()
            prefix = "" if base == "." else base + "/"
            for name in sorted(names):
                if belongs(name):
                    found[prefix + name] = Path(folder) / name
        return found

    def app_for(self, target: str) -> str | None:
        """The app an app name or a path means: "clock", "apps/clock",
        "system/apps/clock/x.py", an absolute path into either, with / or \\.
        None for anything else (the OS: the menu)."""
        t = target.replace("\\", "/")
        for root in {self.repo.as_posix(), self.repo.resolve().as_posix()}:
            if t.startswith(root + "/"):
                t = t[len(root) + 1:]
        build = self.root.relative_to(self.repo).as_posix() if self.root.is_relative_to(self.repo) else ""
        if build and t.startswith(build + "/"):
            t = t[len(build) + 1:]
        parts = [part for part in t.split("/") if part]
        if len(parts) >= 2 and parts[0] == "apps":
            name = parts[1]
        elif len(parts) == 1:
            name = parts[0]
        else:
            return None
        return name if belongs(name) and (self.root / "apps" / name).is_dir() else None

    def real_path(self, rel: str) -> Path:
        """Where a path in the build really lives, through the links, even
        for a file that doesn't exist yet."""
        path = self.root / rel
        existing = path
        while not existing.exists() and existing != self.root:
            existing = existing.parent
        return existing.resolve() / path.relative_to(existing)

    # ── the build as a tree, for deploy and pull (tools/badgesync.py) ──

    def listing(self, algorithm: str) -> Listing:
        files = {rel: digest(path.read_bytes(), algorithm) for rel, path in self.files().items()}
        dirs = {"/".join(rel.split("/")[:i]) for rel in files for i in range(1, rel.count("/") + 1)}
        return Listing(files, dirs)

    def read(self, rel: str) -> bytes:
        return (self.root / rel).read_bytes()

    def write(self, rel: str, data: bytes) -> None:
        self.real_path(rel).write_bytes(data)   # through the link: a pulled change lands in apps/

    def remove(self, rel: str) -> None:
        real = self.real_path(rel)
        if real.is_dir():
            shutil.rmtree(real)
        else:
            real.unlink()

    def mkdir(self, rel: str) -> None:
        self.real_path(rel).mkdir()

    def protected(self, rels: Iterable[str]) -> set[str]:
        """The paths git couldn't give back: uncommitted, untracked or ignored
        (personal) files. Stock files aren't: the next assemble rebuilds them."""
        # -z: paths unquoted and NUL-separated, so spaces and odd characters survive.
        out = subprocess.run(["git", "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all",
                              "--ignored=matching"], cwd=self.repo, capture_output=True, text=True).stdout
        dirty = [entry[3:] for entry in out.split("\0") if entry]
        build = self.root.resolve()
        found = set()
        for rel in rels:
            real = self.real_path(rel)
            if not real.exists() or real.is_relative_to(build):
                continue
            try:
                in_repo = real.relative_to(self.repo.resolve()).as_posix()
            except ValueError:
                continue
            if any(in_repo == d or (d.endswith("/") and in_repo.startswith(d)) or d.startswith(in_repo + "/")
                   for d in dirty):
                found.add(rel)
        return found


def fresh_build() -> Build:
    """The build, rebuilt first if anything it is made from changed."""
    assemble(quiet=True)
    return Build()


def main() -> None:
    assemble(force="--force" in sys.argv, quiet="--quiet" in sys.argv)


if __name__ == "__main__":
    main()
