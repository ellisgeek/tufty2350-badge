"""Badge sync: deploy, pull and clean between the build and the badge's /system.

Both sides are trees with one small interface (see Tree). plan() works out a
sync plan from one tree to the other: a deploy plans from the build to the
badge, a pull from the badge to the build. apply() carries a plan out. The
junk and ignore rules live here, so all three commands share them.

    with BadgeTree.open() as badge:
        p = plan(BuildTree(SYSTEM, ROOT), badge, remove_junk=True)
        apply(p, build, badge, progress=...)

See docs/adr/0006-badge-sync-plans-between-two-trees.md. Not a command:
tools/badge uses it.
"""

import fnmatch
import hashlib
import os
import shutil
import subprocess
import zlib
from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

# ── the rules ────────────────────────────────────────────────────────────────

# Junk: what operating systems leave on a FAT drive (the badge in disk mode).
JUNK = (".DS_Store", "._*", ".Spotlight-V100", ".Trashes", ".TemporaryItems", ".DocumentRevisions-V100",
        ".apdisk", ".VolumeIcon.icns", "Thumbs.db", "desktop.ini", "System Volume Information",
        "$RECYCLE.BIN", ".Trash-*")
# Never copied, compared or deleted. .fseventsd/no_log and .metadata_never_index
# stay on the badge: they stop macOS writing far bigger junk in disk mode.
# .assembled is tools/assemble's stamp, and only means something in the build.
IGNORED_ANYWHERE = ("__pycache__",)
IGNORED_AT_ROOT = (".fseventsd", ".metadata_never_index", ".badge_probe", ".assembled")


def is_junk(name: str) -> bool:
    return any(fnmatch.fnmatchcase(name, pattern) for pattern in JUNK)


def _ignored_outright(parts: list[str]) -> bool:
    return parts[0] in IGNORED_AT_ROOT or any(p in IGNORED_ANYWHERE for p in parts)


def ignored(rel: str) -> bool:
    """Never synced: ignored names, and junk (which only clean removes)."""
    parts = rel.split("/")
    return _ignored_outright(parts) or any(is_junk(p) for p in parts)


def digest(data: bytes, algorithm: str) -> str:
    if algorithm == "sha256":
        return hashlib.sha256(data).hexdigest()
    if algorithm == "crc32":
        return f"{zlib.crc32(data) & 0xFFFFFFFF:08x}"
    raise ValueError(f"unknown hash: {algorithm}")


def _outermost(paths: Iterable[str]) -> list[str]:
    kept: list[str] = []
    for rel in sorted(set(paths)):
        if not any(rel.startswith(k + "/") for k in kept):
            kept.append(rel)
    return kept


def _parents(rel: str) -> list[str]:
    parts = rel.split("/")
    return ["/".join(parts[:i]) for i in range(1, len(parts))]


# ── the tree interface ───────────────────────────────────────────────────────

@dataclass
class Listing:
    files: dict[str, str]   # path -> hash
    dirs: set[str]


class Tree(Protocol):
    """A folder of files, addressed by "/"-separated paths relative to it.

    algorithms: the hashes listing() can make, preferred first.
    write() and mkdir() need the parent folder to exist; remove() takes a file
    or a whole folder; all three raise if the path isn't there or is in the way.
    protected() names the paths whose current contents couldn't be got back.
    """

    algorithms: tuple[str, ...]

    def listing(self, algorithm: str) -> Listing: ...
    def read(self, rel: str) -> bytes: ...
    def write(self, rel: str, data: bytes) -> None: ...
    def remove(self, rel: str) -> None: ...
    def mkdir(self, rel: str) -> None: ...
    def protected(self, rels: Iterable[str]) -> set[str]: ...


# ── planning ─────────────────────────────────────────────────────────────────

@dataclass
class SyncPlan:
    """What a deploy, pull or clean would do to its target: deletions first,
    then folders (parents first), then copies from the source."""
    algorithm: str
    copy: list[str] = field(default_factory=list)
    delete: list[str] = field(default_factory=list)
    mkdir: list[str] = field(default_factory=list)
    conflicts: list[str] = field(default_factory=list)   # target paths git couldn't give back

    @property
    def empty(self) -> bool:
        return not (self.copy or self.delete or self.mkdir)

    def steps(self) -> list[tuple[str, str]]:
        return ([("delete", r) for r in self.delete] + [("mkdir", r) for r in self.mkdir]
                + [("copy", r) for r in self.copy])

    def describe(self) -> list[str]:
        return [f"{action} {rel}" for action, rel in self.steps()] + [f"conflict {r}" for r in self.conflicts]


def _algorithm(source: Tree, target: Tree) -> str:
    for algorithm in source.algorithms:
        if algorithm in target.algorithms:
            return algorithm
    raise ValueError(f"no hash both trees can make: {source.algorithms} vs {target.algorithms}")


def _junk(listing: Listing) -> list[str]:
    """The outermost junk among a listing's files and folders."""
    found = []
    for rel in set(listing.files) | listing.dirs:
        parts = rel.split("/")
        if not _ignored_outright(parts) and is_junk(parts[-1]):
            found.append(rel)
    return _outermost(found)


def plan(source: Tree, target: Tree, *, delete_extra: bool = False, remove_junk: bool = False) -> SyncPlan:
    """Make target match source: copy what is missing or differs.
    delete_extra: also delete what source doesn't have.
    remove_junk: also delete junk in target (a deploy does; a pull doesn't)."""
    algorithm = _algorithm(source, target)
    src, dst = source.listing(algorithm), target.listing(algorithm)
    copy = sorted(rel for rel, h in src.files.items() if not ignored(rel) and dst.files.get(rel) != h)
    needed = {parent for rel in copy for parent in _parents(rel)}

    delete = _junk(dst) if remove_junk else []
    if delete_extra:
        delete += [rel for rel in dst.files if rel not in src.files and not ignored(rel)]
        delete += [rel for rel in dst.dirs if rel not in src.dirs and not ignored(rel)]
    # Something of the wrong kind in the way: a folder where a file goes, or a file where a folder goes.
    delete += [rel for rel in copy if rel in dst.dirs]
    delete += [rel for rel in needed if rel in dst.files]
    delete = _outermost(delete)

    gone = set(delete)
    def survives(rel: str) -> bool:
        return rel not in gone and not any(p in gone for p in _parents(rel))
    mkdir = sorted((d for d in needed if not (d in dst.dirs and survives(d))), key=lambda d: (d.count("/"), d))
    conflicts = sorted(target.protected(copy + delete))
    return SyncPlan(algorithm, copy, delete, mkdir, conflicts)


def clean_plan(target: Tree) -> SyncPlan:
    algorithm = target.algorithms[0]
    return SyncPlan(algorithm, delete=_junk(target.listing(algorithm)))


# ── applying ─────────────────────────────────────────────────────────────────

class ConflictError(Exception):
    def __init__(self, paths: list[str]):
        self.paths = paths
        super().__init__("would overwrite or delete files git can't give back: " + ", ".join(paths))


class SyncError(Exception):
    """A step failed. done and left are the plan's steps ("copy x") on each
    side of the failure, the failed one first in left."""
    def __init__(self, done: list[str], left: list[str], cause: BaseException):
        self.done, self.left, self.cause = done, left, cause
        super().__init__(f"{left[0]} failed: {cause}")


Progress = Callable[[str, str, int, int], None]   # action, path, step number, step count


def apply(p: SyncPlan, source: Tree, target: Tree, *, force: bool = False,
          progress: Progress | None = None) -> None:
    """Carry out a plan. Refuses one with conflicts unless force. Nothing is
    rolled back on failure: planning again shows what is left (ADR 0006)."""
    if p.conflicts and not force:
        raise ConflictError(p.conflicts)
    steps = p.steps()
    done: list[str] = []
    for n, (action, rel) in enumerate(steps, 1):
        if progress:
            progress(action, rel, n, len(steps))
        try:
            if action == "delete":
                target.remove(rel)
            elif action == "mkdir":
                target.mkdir(rel)
            else:
                target.write(rel, source.read(rel))
        except Exception as e:
            raise SyncError(done, [f"{a} {r}" for a, r in steps[n - 1:]], e) from e
        done.append(f"{action} {rel}")


# ── the build ────────────────────────────────────────────────────────────────

class BuildTree:
    """The build (system/): stock files, with links into our apps. Writes go
    through the links, so a pulled change lands in apps/. Protects files git
    couldn't give back: uncommitted, untracked or ignored (personal) files."""

    algorithms = ("sha256", "crc32")

    def __init__(self, root: Path, repo: Path):
        self.root, self.repo = root, repo

    def listing(self, algorithm: str) -> Listing:
        files, dirs = {}, set()
        for folder, subdirs, names in os.walk(self.root, followlinks=True):
            base = Path(folder).relative_to(self.root).as_posix()
            prefix = "" if base == "." else base + "/"
            dirs.update(prefix + d for d in subdirs)
            for name in names:
                files[prefix + name] = digest((Path(folder) / name).read_bytes(), algorithm)
        return Listing(files, dirs)

    def real(self, rel: str) -> Path:
        """Where a path really lives, through the links, even if it doesn't
        exist yet."""
        path = self.root / rel
        existing = path
        while not existing.exists() and existing != self.root:
            existing = existing.parent
        return existing.resolve() / path.relative_to(existing)

    def read(self, rel: str) -> bytes:
        return (self.root / rel).read_bytes()

    def write(self, rel: str, data: bytes) -> None:
        self.real(rel).write_bytes(data)

    def remove(self, rel: str) -> None:
        real = self.real(rel)
        if real.is_dir():
            shutil.rmtree(real)
        else:
            real.unlink()

    def mkdir(self, rel: str) -> None:
        self.real(rel).mkdir()

    def protected(self, rels: Iterable[str]) -> set[str]:
        # -z: paths unquoted and NUL-separated, so spaces and odd characters survive.
        out = subprocess.run(["git", "status", "--porcelain", "-z", "--no-renames", "--untracked-files=all",
                              "--ignored=matching"], cwd=self.repo, capture_output=True, text=True).stdout
        dirty = [entry[3:] for entry in out.split("\0") if entry]
        build = self.root.resolve()
        found = set()
        for rel in rels:
            real = self.real(rel)
            if not real.exists() or real.is_relative_to(build):
                continue   # nothing to lose yet, or a stock file the next assemble rebuilds
            try:
                in_repo = real.relative_to(self.repo.resolve()).as_posix()
            except ValueError:
                continue
            if any(in_repo == d or (d.endswith("/") and in_repo.startswith(d)) or d.startswith(in_repo + "/")
                   for d in dirty):
                found.add(rel)
        return found


# ── the badge ────────────────────────────────────────────────────────────────

MANIFEST = Path(__file__).resolve().parent / "on-badge" / "manifest.py"
CHUNK = 2048   # bytes per write; mpremote's own fs cp uses 256, which is slower

# /system is a FAT volume that boot mounts read-only, so that MicroPython and
# a computer in USB disk mode never write it at once. Over serial no computer
# is writing it, so a session remounts it read-write (ADR 0003). The block
# device is the one the firmware's _boot_fat.py mounts: all of the user flash
# but the 1 MB LittleFS at the end. That arithmetic is copied, so it is
# checked: the new mount must be the same size as the old, or nothing is
# written. The session's closing reset puts /system back read-only.
RW_SYSTEM = """\
import os, rp2, vfs
try:
    _was = os.statvfs('/system')[:3]
except OSError:
    raise OSError('/system is not mounted: is this the v3 firmware?')
_f = rp2.Flash()
_n = _f.ioctl(4, 0) * _f.ioctl(5, 0) - 1024 * 1024
vfs.umount('/system')
vfs.mount(vfs.VfsFat(rp2.Flash(start=0, len=_n)), '/system')
if os.statvfs('/system')[:3] != _was:
    vfs.umount('/system')
    raise OSError('remounting /system read-write gave a different filesystem; not writing to it')
del _f, _n, _was
def _rm(p):
    if os.stat(p)[0] & 0x4000:
        for n in os.listdir(p):
            _rm(p + '/' + n)
        os.rmdir(p)
    else:
        os.remove(p)
"""

PROBE = """\
try:
    from hashlib import sha256
    print('sha256')
except ImportError:
    print('crc32')
"""


@dataclass
class _Session:
    badge: object
    writable: bool = False


class BadgeTree:
    """The badge's /system (or a folder in it), over one serial session."""

    def __init__(self, session: _Session, root: str, algorithms: tuple[str, ...]):
        self._session, self.root, self.algorithms = session, root, algorithms

    @classmethod
    @contextmanager
    def open(cls) -> Iterator["BadgeTree"]:
        """Connect (which interrupts what the badge runs) and always reset the
        badge at the end, even on failure (ADR 0006)."""
        from badgelink import Badge   # needs the venv's mpremote; planning and tests don't
        badge = Badge()
        session = _Session(badge)
        try:
            crc_only = badge.exec(PROBE).strip() == "crc32"
            yield cls(session, "/system", ("crc32",) if crc_only else ("sha256", "crc32"))
        finally:
            if session.writable:
                try:
                    badge.exec("import os\nos.sync()")
                except Exception:  # noqa: BLE001, S110 - resetting is what matters now
                    pass
            badge.reset()

    def subtree(self, rel: str) -> "BadgeTree":
        """The same session, rooted at a folder inside this tree."""
        return BadgeTree(self._session, self._path(rel), self.algorithms)

    def _path(self, rel: str) -> str:
        return f"{self.root}/{rel}"

    def _exec(self, code: str, timeout: float | None = 10) -> str:
        return self._session.badge.exec(code, timeout=timeout)

    def _writable(self) -> None:
        if not self._session.writable:
            self._exec(RW_SYSTEM)
            self._session.writable = True

    def listing(self, algorithm: str) -> Listing:
        out = self._exec(f"ALGO = {algorithm!r}\nROOT = {self.root!r}\n" + MANIFEST.read_text(), timeout=None)
        files, dirs = {}, set()
        for line in out.splitlines():
            kind, _, rest = line.partition(" ")
            if kind == "D":
                dirs.add(rest)
            elif kind == "F":
                h, _, rel = rest.partition(" ")
                files[rel] = h
        return Listing(files, dirs)

    def read(self, rel: str) -> bytes:
        return bytes(self._session.badge.transport.fs_readfile(self._path(rel), chunk_size=CHUNK))

    def write(self, rel: str, data: bytes) -> None:
        self._writable()
        self._exec(f"f=open({self._path(rel)!r},'wb')\nw=f.write")
        for i in range(0, len(data), CHUNK):
            self._exec(f"w({data[i:i + CHUNK]!r})")
        self._exec("f.close()\ndel f, w")

    def remove(self, rel: str) -> None:
        self._writable()
        self._exec(f"_rm({self._path(rel)!r})")

    def mkdir(self, rel: str) -> None:
        self._writable()
        self._exec(f"import os\nos.mkdir({self._path(rel)!r})")

    def protected(self, rels: Iterable[str]) -> set[str]:  # noqa: ARG002 - the Tree interface
        return set()   # nothing on the badge is precious: the build has it all
