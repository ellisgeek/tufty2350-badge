"""The build tree: a folder whose apps are links into the repo, as tools/assemble
makes it. Checked in a throwaway git repo."""

import os
import subprocess

import pytest
from tools.badgesync import BuildTree, digest


def git(repo, *args):
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path):
    """apps/badge in git, a gitignored identities.py, and a build with the
    stock main.py plus a link to apps/badge."""
    (tmp_path / "apps" / "badge").mkdir(parents=True)
    (tmp_path / "apps" / "badge" / "__init__.py").write_text("committed\n")
    (tmp_path / "apps" / "badge" / "identities.py").write_text("mine\n")
    (tmp_path / ".gitignore").write_text("/build/\n/apps/badge/identities.py\n")
    git(tmp_path, "init", "-q")
    git(tmp_path, "add", ".")
    git(tmp_path, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
    build = tmp_path / "build"
    (build / "apps").mkdir(parents=True)
    (build / "main.py").write_text("stock\n")
    os.symlink(os.path.relpath(tmp_path / "apps" / "badge", build / "apps"), build / "apps" / "badge")
    return tmp_path


def tree(repo) -> BuildTree:
    return BuildTree(repo / "build", repo)


def test_lists_files_through_links(repo):
    listing = tree(repo).listing("sha256")
    assert listing.files["apps/badge/__init__.py"] == digest(b"committed\n", "sha256")
    assert {"apps", "apps/badge"} <= listing.dirs


def test_writes_land_in_the_apps_folder_the_link_points_at(repo):
    t = tree(repo)
    t.write("apps/badge/__init__.py", b"pulled\n")
    t.mkdir("apps/badge/looks")
    t.write("apps/badge/looks/new.py", b"new\n")
    assert (repo / "apps" / "badge" / "__init__.py").read_bytes() == b"pulled\n"
    assert (repo / "apps" / "badge" / "looks" / "new.py").read_bytes() == b"new\n"
    assert (repo / "build" / "apps" / "badge").is_symlink()


def test_removing_through_a_link_removes_the_real_file(repo):
    tree(repo).remove("apps/badge/__init__.py")
    assert not (repo / "apps" / "badge" / "__init__.py").exists()


def test_protects_files_git_cannot_give_back(repo):
    (repo / "apps" / "badge" / "__init__.py").write_text("uncommitted\n")
    (repo / "apps" / "badge" / "odd name é.py").write_text("untracked\n")
    t = tree(repo)
    asked = ["apps/badge/__init__.py", "apps/badge/odd name é.py", "apps/badge/identities.py",
             "main.py", "apps/badge/not_there_yet.py"]
    assert t.protected(asked) == {"apps/badge/__init__.py", "apps/badge/odd name é.py",
                                  "apps/badge/identities.py"}


def test_committed_files_are_not_protected(repo):
    assert tree(repo).protected(["apps/badge/__init__.py"]) == set()
