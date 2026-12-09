"""The simulated badge: which files it has, and how it starts an app."""

import pytest
from tools.lib.build import Build
from tools.lib.simulator import Simulator


@pytest.fixture
def sim(tmp_path):
    """A simulator site with firmware files and a demo /system, and a build
    with one app."""
    fs = tmp_path / "site" / "simulator" / "filesystem"
    for rel in ("lib/badgeware.py", "rom/font.ppf", "system/main.py", "system/apps/demo/__init__.py",
                ".hidden", "lib/.DS_Store", "lib/__pycache__/x.pyc"):
        (fs / rel).parent.mkdir(parents=True, exist_ok=True)
        (fs / rel).write_text(rel)
    build = tmp_path / "repo" / "system"
    (build / "apps" / "clock").mkdir(parents=True)
    (build / "apps" / "clock" / "__init__.py").write_text("ours")
    (build / "main.py").write_text("our menu")
    return Simulator(tmp_path / "site", Build(build, tmp_path / "repo"))


def test_firmware_is_the_sites_files_without_its_demo_system(sim):
    assert set(sim.firmware()) == {"/lib/badgeware.py", "/rom/font.ppf"}


def test_image_puts_the_build_in_place_of_the_demo_system(sim):
    image = sim.image()
    assert set(image) == {"/lib/badgeware.py", "/rom/font.ppf", "/system/main.py", "/system/apps/clock/__init__.py"}
    assert image["/system/main.py"].read_text() == "our menu"


def run(code: str) -> list[str]:
    """Run a program with launch() and open() stubbed, and say what it did."""
    did: list[str] = []
    fake_open = lambda path: type("F", (), {"read": lambda _self: f"did.append('ran {path}')"})()  # noqa: E731
    exec(code, {"launch": lambda path: did.append(f"launched {path}"), "open": fake_open, "did": did})  # noqa: S102
    return did


def test_program_launches_an_app_or_runs_the_menu():
    assert run(Simulator.program("clock")) == ["launched /system/apps/clock"]
    assert run(Simulator.program(None)) == ["ran /system/main.py"]


def test_program_puts_the_root_on_the_path_once():
    import sys
    before = list(sys.path)
    try:
        run(Simulator.program("clock"))
        run(Simulator.program("clock"))
        assert sys.path.count("/") == before.count("/") + (0 if "/" in before else 1)
    finally:
        sys.path[:] = before
