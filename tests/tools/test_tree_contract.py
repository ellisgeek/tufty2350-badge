"""What every badge tree must do, checked on the in-memory tree every run and
on the real badge with `pytest -m badge` (inside /system/.badgesync-test only,
removed afterwards).

The in-memory tree stands in for the badge in test_badgesync.py, so these
checks are what make that stand-in trustworthy.
"""

import pytest
from tools.lib.badgesync import digest
from memory_tree import MemoryTree

SCRATCH = ".badgesync-test"


@pytest.fixture
def memory_badge():
    return MemoryTree()


@pytest.fixture
def real_badge():
    from tools.lib.badgesync import BadgeTree
    with BadgeTree.open() as system:
        listing = system.listing(system.algorithms[0])
        if SCRATCH in listing.dirs:
            system.remove(SCRATCH)   # left over from an aborted run
        system.mkdir(SCRATCH)
        try:
            yield system.subtree(SCRATCH)
        finally:
            system.remove(SCRATCH)


@pytest.fixture(params=["memory", pytest.param("real", marks=pytest.mark.badge)])
def tree(request):
    return request.getfixturevalue(f"{request.param}_badge")


def test_a_written_file_reads_back_and_is_listed_with_its_hash(tree):
    data = bytes(range(256)) * 20   # binary, and more than one write chunk
    tree.write("a.bin", data)
    assert tree.read("a.bin") == data
    for algo in tree.algorithms:
        assert tree.listing(algo).files["a.bin"] == digest(data, algo)


def test_folders_are_listed_and_hold_files(tree):
    tree.mkdir("sub")
    tree.mkdir("sub/deeper")
    tree.write("sub/deeper/x.py", b"x = 1\n")
    listing = tree.listing(tree.algorithms[0])
    assert {"sub", "sub/deeper"} <= listing.dirs
    assert "sub/deeper/x.py" in listing.files


def test_overwriting_replaces_the_whole_file(tree):
    tree.write("f.txt", b"a long first version")
    tree.write("f.txt", b"short")
    assert tree.read("f.txt") == b"short"


def test_removing_a_folder_removes_everything_in_it(tree):
    tree.mkdir("gone")
    tree.mkdir("gone/inner")
    tree.write("gone/inner/f", b"f")
    tree.write("keep", b"k")
    tree.remove("gone")
    listing = tree.listing(tree.algorithms[0])
    assert "gone" not in listing.dirs and "gone/inner/f" not in listing.files
    assert "keep" in listing.files


def test_writing_into_a_missing_folder_fails(tree):
    with pytest.raises(Exception):  # noqa: B017 - any error will do, as long as nothing is written
        tree.write("missing/f", b"f")
    assert "missing/f" not in tree.listing(tree.algorithms[0]).files


def test_the_badge_protects_nothing(tree):
    tree.write("f", b"f")
    assert tree.protected(["f"]) == set()
