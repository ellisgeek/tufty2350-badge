"""The build: a folder whose apps are links into the repo, as uv run assemble
makes it. Checked in a throwaway git repo."""

import os
import subprocess

import pytest
from tools.lib.badgesync import digest
from tools.lib.build import Build, belongs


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


def tree(repo) -> Build:
    return Build(repo / "build", repo)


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


# ── what is in it ──

def test_files_maps_badge_paths_through_the_links(repo):
    (repo / "apps" / "badge" / ".hidden.py").write_text("x\n")
    (repo / "apps" / "badge" / "__pycache__").mkdir()
    (repo / "apps" / "badge" / "__pycache__" / "x.pyc").write_bytes(b"x")
    (repo / "apps" / "badge" / ".DS_Store").write_bytes(b"x")
    files = tree(repo).files()
    assert set(files) == {"main.py", "apps/badge/__init__.py", "apps/badge/identities.py"}
    assert files["apps/badge/__init__.py"].read_text() == "committed\n"


@pytest.mark.parametrize("name", [".git", ".DS_Store", "__pycache__", "._x.py", "Thumbs.db"])
def test_belongs_leaves_out_hidden_and_junk(name):
    assert not belongs(name)


@pytest.mark.parametrize("target", [
    "badge", "apps/badge", "apps/badge/__init__.py", "build/apps/badge/x.py",
    "apps\\badge\\__init__.py", "apps/badge/",
])
def test_app_for_names_and_paths(repo, target):
    assert tree(repo).app_for(target) == "badge"


def test_app_for_absolute_paths(repo):
    t = tree(repo)
    assert t.app_for(str(repo / "apps" / "badge" / "__init__.py")) == "badge"
    assert t.app_for(str(repo / "build" / "apps" / "badge")) == "badge"


@pytest.mark.parametrize("target", ["", "main.py", "apps", "nope", "apps/nope/x.py", "upstream/x.py"])
def test_app_for_anything_else_is_the_os(repo, target):
    assert tree(repo).app_for(target) is None
