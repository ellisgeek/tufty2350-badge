"""The repo's dev tools, one module per command (uv run <command>; see
[project.scripts] in pyproject.toml), plus the modules they share:
badgelink (the serial connection) and badgesync (deploy, pull, clean)."""

import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SYSTEM = ROOT / "system"   # the build: tools/build.py makes it; mirrors the badge's /system


def settings() -> dict:
    """[tool.badgeware] in pyproject.toml."""
    return tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["badgeware"]
