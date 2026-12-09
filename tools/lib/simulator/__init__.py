"""The simulated badge: Pimoroni's Badgeware web simulator (the one at
try.badgewa.re) running this repo's build in place of its demo apps.

    sim = Simulator.fresh()       # fetch the simulator if needed, rebuild system/
    sim.image()                   # every file on the simulated badge: path -> file on disk
    sim.program("clock")          # the code that runs an app (None: the menu)

Two front-ends run it, both driven by `uv run sim`:

  page.py      the simulator's web page, for people: a flat badge over the
               console, reloading on save (page.html, badge.js)
  headless.py  the same MicroPython core under Node with no browser, for
               agents: screenshots, button presses, console (agent-runner.mjs)

The simulator is fetched once into .sim/ at the commit pinned below. It tracks
the v3.1 firmware, matching typings/.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

from tools import ROOT
from tools.lib.build import Build, belongs, fresh_build

SIM_DIR = ROOT / ".sim"
SIM_REPO = "https://github.com/pimoroni/badgeware-web-simulator"
SIM_COMMIT = "eb3b3fbf27e6e61635aef5de11ab17e6303e8c20"
HERE = Path(__file__).resolve().parent


def ensure_site() -> Path:
    """The simulator's static site, fetched at the pinned commit if it isn't."""
    site = SIM_DIR / "web-simulator"
    head = subprocess.run(["git", "-C", str(site), "rev-parse", "HEAD"],
                          capture_output=True, text=True).stdout.strip()
    if head == SIM_COMMIT:
        return site
    print(f"fetching the simulator ({SIM_REPO} @ {SIM_COMMIT[:12]})...", flush=True)
    SIM_DIR.mkdir(exist_ok=True)
    (SIM_DIR / ".gitignore").write_text("*\n")
    if not (site / ".git").is_dir():
        subprocess.run(["git", "init", "--quiet", str(site)], check=True)
    subprocess.run(["git", "-C", str(site), "fetch", "--quiet", "--depth", "1", SIM_REPO, SIM_COMMIT], check=True)
    subprocess.run(["git", "-C", str(site), "-c", "advice.detachedHead=false", "checkout", "--quiet", "--force",
                    "FETCH_HEAD"], check=True)
    return site


class Simulator:
    """The simulator's site with a build on it. Read-only: Simulator.fresh()
    makes sure both are current."""

    def __init__(self, site: Path, build: Build):
        self.site, self.build = site, build
        self._firmware: dict[str, Path] | None = None

    @classmethod
    def fresh(cls) -> Simulator:
        return cls(ensure_site(), fresh_build())

    @property
    def engine(self) -> Path:
        """The simulator's MicroPython build and Python shims."""
        return self.site / "simulator"

    def firmware(self) -> dict[str, Path]:
        """The simulator's own firmware files (frozen modules, ROM fonts...):
        badge path -> file, without its demo /system. They never change."""
        if self._firmware is None:
            fs = self.engine / "filesystem"
            found = {}
            for folder, subdirs, names in os.walk(fs):
                base = Path(folder).relative_to(fs)
                subdirs[:] = sorted(d for d in subdirs if belongs(d) and not (base == Path(".") and d == "system"))
                for name in sorted(names):
                    if belongs(name):
                        found["/" + (base / name).as_posix()] = Path(folder) / name
            self._firmware = found
        return self._firmware

    def image(self) -> dict[str, Path]:
        """Every file on the simulated badge: badge path -> file on disk. The
        simulator's firmware files, then the build as /system."""
        return self.firmware() | {f"/system/{rel}": path for rel, path in self.build.files().items()}

    def app_for(self, target: str) -> str | None:
        return self.build.app_for(target)

    @staticmethod
    def program(app: str | None) -> str:
        """The code that runs an app as the badge's menu would, or the menu."""
        start = f"launch({f'/system/apps/{app}'!r})" if app else 'exec(open("/system/main.py").read())'
        return f'import sys\nif "/" not in sys.path:\n    sys.path.insert(0, "/")\n{start}\n'
