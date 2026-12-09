"""Deploy, pull and clean, planned and applied between in-memory trees."""

import pytest
from tools.lib.badgesync import ConflictError, SyncError, apply, clean_plan, plan
from memory_tree import MemoryTree

BUILD = {
    "main.py": b"menu",
    "apps/badge/__init__.py": b"badge v2",
    "apps/badge/looks/tunnel.py": b"tunnel",
    "apps/clock/__init__.py": b"clock",
}


def deployed(build: MemoryTree, badge: MemoryTree, **options) -> MemoryTree:
    apply(plan(build, badge, remove_junk=True, **options), build, badge)
    return badge


# ── deploy ───────────────────────────────────────────────────────────────────

def test_deploy_to_an_empty_badge_copies_everything_and_makes_folders_first():
    build, badge = MemoryTree(BUILD), MemoryTree()
    deployed(build, badge)
    assert badge.files == BUILD
    mkdirs = [i for i, entry in enumerate(badge.log) if entry.startswith("mkdir")]
    writes = [i for i, entry in enumerate(badge.log) if entry.startswith("write")]
    assert max(mkdirs) < min(writes)


def test_deploy_copies_only_what_differs():
    badge = MemoryTree({**BUILD, "apps/badge/__init__.py": b"badge v1"})
    p = plan(MemoryTree(BUILD), badge)
    assert p.copy == ["apps/badge/__init__.py"]
    assert p.delete == [] and p.mkdir == []


def test_deploying_twice_has_nothing_left_to_do():
    build, badge = MemoryTree(BUILD), MemoryTree()
    deployed(build, badge)
    assert plan(build, badge, remove_junk=True, delete_extra=True).empty


def test_deploy_keeps_files_the_build_lacks_unless_asked_to_delete():
    badge = MemoryTree({**BUILD, "apps/stale/__init__.py": b"old", "apps/stale/data/x.bin": b"x"})
    assert plan(MemoryTree(BUILD), badge).delete == []
    p = plan(MemoryTree(BUILD), badge, delete_extra=True)
    assert p.delete == ["apps/stale"]   # the folder, not each file in it


def test_deploy_removes_junk_but_keeps_what_stops_macos_making_more():
    badge = MemoryTree({**BUILD, "._main.py": b"j", "apps/.DS_Store": b"j", ".Trashes/501/x": b"j",
                        ".fseventsd/no_log": b"", ".metadata_never_index": b""})
    deployed(MemoryTree(BUILD), badge)
    assert sorted(badge.files) == sorted([*BUILD, ".fseventsd/no_log", ".metadata_never_index"])


def test_pycache_is_never_copied_compared_or_deleted():
    build = MemoryTree({**BUILD, "apps/badge/__pycache__/x.pyc": b"host"})
    badge = MemoryTree({**BUILD, "apps/clock/__pycache__/y.mpy": b"badge"})
    p = plan(build, badge, delete_extra=True, remove_junk=True)
    assert p.empty


def test_a_badge_without_sha256_is_compared_by_crc32():
    badge = MemoryTree({**BUILD, "main.py": b"old menu"}, algorithms=("crc32",))
    p = plan(MemoryTree(BUILD), badge)
    assert p.algorithm == "crc32"
    assert p.copy == ["main.py"]


# ── pull ─────────────────────────────────────────────────────────────────────

def test_pull_brings_badge_changes_into_the_build():
    build = MemoryTree(BUILD)
    badge = MemoryTree({**BUILD, "apps/badge/__init__.py": b"edited on the badge", "apps/badge/new.py": b"n"})
    p = plan(badge, build)
    assert p.copy == ["apps/badge/__init__.py", "apps/badge/new.py"]
    apply(p, badge, build)
    assert build.files["apps/badge/__init__.py"] == b"edited on the badge"


def test_pull_ignores_junk_on_the_badge_and_leaves_the_builds_alone():
    build = MemoryTree({**BUILD, "apps/.DS_Store": b"mine"})
    badge = MemoryTree({**BUILD, "._main.py": b"j", ".Trashes/x": b"j"})
    assert plan(badge, build, delete_extra=True).empty


def test_pull_reports_conflicts_and_refuses_them_without_force():
    build = MemoryTree(BUILD, protected={"apps/badge/__init__.py"})
    badge = MemoryTree({**BUILD, "apps/badge/__init__.py": b"edited on the badge"})
    p = plan(badge, build)
    assert p.conflicts == ["apps/badge/__init__.py"]
    with pytest.raises(ConflictError) as raised:
        apply(p, badge, build)
    assert raised.value.paths == ["apps/badge/__init__.py"]
    assert build.files["apps/badge/__init__.py"] == b"badge v2"
    apply(p, badge, build, force=True)
    assert build.files["apps/badge/__init__.py"] == b"edited on the badge"


def test_a_conflict_on_delete_counts_too():
    build = MemoryTree({**BUILD, "apps/badge/mine.py": b"m"}, protected={"apps/badge/mine.py"})
    p = plan(MemoryTree(BUILD), build, delete_extra=True)
    assert p.delete == ["apps/badge/mine.py"] and p.conflicts == ["apps/badge/mine.py"]


# ── clean ────────────────────────────────────────────────────────────────────

def test_clean_plans_only_junk():
    badge = MemoryTree({**BUILD, "apps/stale.py": b"s", "._main.py": b"j", "System Volume Information/x": b"j",
                        ".fseventsd/no_log": b""})
    p = clean_plan(badge)
    assert p.delete == ["._main.py", "System Volume Information"]
    assert p.copy == [] and p.mkdir == []


# ── applying ─────────────────────────────────────────────────────────────────

def test_progress_reports_every_step_in_order():
    seen = []
    build = MemoryTree(BUILD)
    badge = MemoryTree({"main.py": b"old", "._junk": b"j"})
    apply(plan(build, badge, remove_junk=True), build, badge,
          progress=lambda action, rel, n, total: seen.append((action, rel, n, total)))
    assert seen[0] == ("delete", "._junk", 1, len(seen))
    assert [s[2] for s in seen] == list(range(1, len(seen) + 1))
    assert {s[0] for s in seen} == {"delete", "mkdir", "copy"}


def test_a_failure_reports_what_was_done_and_what_was_left():
    build = MemoryTree(BUILD)
    badge = MemoryTree(fail=lambda action, rel: action == "write" and rel == "apps/badge/looks/tunnel.py")
    p = plan(build, badge)
    with pytest.raises(SyncError) as raised:
        apply(p, build, badge)
    failure = raised.value
    assert "copy apps/badge/looks/tunnel.py" not in failure.done
    assert failure.left[0] == "copy apps/badge/looks/tunnel.py"
    assert len(failure.done) + len(failure.left) == len(p.steps())
    # and the next deploy finishes the job
    deployed(build, MemoryTree(badge.files, badge.dirs))


def test_describe_lists_the_plan_for_a_dry_run():
    badge = MemoryTree({"main.py": b"old", "._junk": b"j"})
    lines = plan(MemoryTree(BUILD), badge, remove_junk=True).describe()
    assert "delete ._junk" in lines and "copy main.py" in lines and "mkdir apps" in lines
