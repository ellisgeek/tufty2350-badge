"""An in-memory tree: the test adapter for badgesync's tree interface.

It is strict on purpose, like the badge: writing into a missing folder,
making a folder twice or removing something that isn't there all raise, so a
sync plan that gets its order wrong fails here too.
"""

from collections.abc import Callable, Iterable

from tools.lib.badgesync import Listing, digest


class MemoryTree:
    def __init__(self, files: dict[str, bytes] | None = None, dirs: Iterable[str] = (),
                 protected: Iterable[str] = (), algorithms: tuple[str, ...] = ("sha256", "crc32"),
                 fail: Callable[[str, str], bool] | None = None):
        self.files = dict(files or {})
        self.dirs = set(dirs)
        for rel in self.files:   # a file's folders exist
            parts = rel.split("/")
            self.dirs.update("/".join(parts[:i]) for i in range(1, len(parts)))
        self.algorithms = algorithms
        self._protected = set(protected)
        self._fail = fail or (lambda _action, _rel: False)
        self.log: list[str] = []

    def _check(self, action: str, rel: str) -> None:
        if self._fail(action, rel):
            raise OSError(f"{action} {rel} failed")
        self.log.append(f"{action} {rel}")

    def _parent_exists(self, rel: str) -> bool:
        parent = rel.rpartition("/")[0]
        return not parent or parent in self.dirs

    def listing(self, algo: str) -> Listing:
        return Listing({rel: digest(data, algo) for rel, data in self.files.items()}, set(self.dirs))

    def read(self, rel: str) -> bytes:
        self._check("read", rel)
        if rel not in self.files:
            raise FileNotFoundError(rel)
        return self.files[rel]

    def write(self, rel: str, data: bytes) -> None:
        self._check("write", rel)
        if not self._parent_exists(rel):
            raise FileNotFoundError(f"no folder for {rel}")
        if rel in self.dirs:
            raise IsADirectoryError(rel)
        self.files[rel] = bytes(data)

    def remove(self, rel: str) -> None:
        self._check("remove", rel)
        if rel in self.files:
            del self.files[rel]
        elif rel in self.dirs:
            self.files = {k: v for k, v in self.files.items() if not k.startswith(rel + "/")}
            self.dirs = {d for d in self.dirs if d != rel and not d.startswith(rel + "/")}
        else:
            raise FileNotFoundError(rel)

    def mkdir(self, rel: str) -> None:
        self._check("mkdir", rel)
        if rel in self.dirs or rel in self.files:
            raise FileExistsError(rel)
        if not self._parent_exists(rel):
            raise FileNotFoundError(f"no folder for {rel}")
        self.dirs.add(rel)

    def protected(self, rels: Iterable[str]) -> set[str]:
        return set(rels) & self._protected
