#!/usr/bin/env python3
"""Lint and type-check our apps the way the badge sees them.

  uv run check           ruff + ty over every app in apps/
  uv run check <app>...  only these apps (folder names under apps/)

Only whole apps (with an __init__.py) are code to check; a folder that just
adds files to a stock app (apps/gallery) is skipped. The stock apps are
Pimoroni's and aren't checked.

ty runs once per app with that app's folder as an import root, which is what
the badge does (launch() puts it on sys.path). One run over every app can't
do that: two apps with their own ui.py would both see the same one. The
settings come from [tool.ty] in pyproject.toml; only `root` changes per run.
"""

import json
import subprocess
import sys
import tempfile
import tomllib
from pathlib import Path

from tools import ROOT



def toml_value(value):
    # ty's settings are strings, numbers, bools and lists of strings; JSON
    # spells all of those the way TOML does.
    return json.dumps(value)


def ty_config(ty: dict, root: list[str]) -> str:
    """[tool.ty] as a standalone ty.toml with absolute paths and a new root."""
    lines = []
    for table, settings in ty.items():
        lines.append(f"[{table}]")
        for key, value in settings.items():
            if key == "root":
                value = root
            if key in ("root", "extra-paths", "include", "exclude"):
                value = [str(ROOT / v) for v in value]
            elif key == "typeshed":
                value = str(ROOT / value)
            lines.append(f"{key} = {toml_value(value)}")
    return "\n".join(lines) + "\n"


def run(*cmd: str) -> bool:
    return subprocess.run(["uv", "run", "--quiet", *cmd], cwd=ROOT).returncode == 0


def main() -> int:
    if not (ROOT / ".typeshed").is_dir():
        run("stubs", "typeshed")

    ty = tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["ty"]
    apps = sys.argv[1:] or sorted(p.name for p in (ROOT / "apps").iterdir() if (p / "__init__.py").is_file())
    ok = True
    for app in apps:
        if not (ROOT / "apps" / app / "__init__.py").is_file():
            print(f"no app at apps/{app}", file=sys.stderr)
            ok = False
    apps = [app for app in apps if (ROOT / "apps" / app / "__init__.py").is_file()]
    if not apps:
        return 0 if ok else 1

    ok &= run("ruff", "check", "--output-format", "concise", *(f"apps/{a}" for a in apps))
    with tempfile.TemporaryDirectory() as tmp:
        config = Path(tmp) / "ty.toml"
        for app in apps:
            path = f"apps/{app}"
            config.write_text(ty_config(ty, [path]))
            ok &= run("ty", "check", "--output-format", "concise", "--config-file", str(config), path)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
