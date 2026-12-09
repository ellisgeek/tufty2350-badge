# Badgeware Tufty

Apps and system files for a Pimoroni [Badgeware Tufty 2350](https://shop.pimoroni.com/products/tufty-2350), running firmware **v3.1.1** (MicroPython 1.29).

Only our own work is in git:

- **`apps/`**: our apps. `apps/badge` replaces the stock badge app. Any other folder in `apps/` without an `__init__.py` adds files to the stock app of the same name (`apps/gallery/images/`, for example).
- **`upstream/tufty2350`**: Pimoroni's [tufty2350](https://github.com/pimoroni/tufty2350) repo as a git submodule, checked out at the firmware's tag. Its `firmware/` folder is the stock `/system`: the launcher menu, the stock apps, `main.py`.
- **`secrets.py`** at the top of the repo holds your Wi-Fi details. It is gitignored.
- **Personal files** are gitignored too: who the badge says you are (`apps/badge/identities.py`), your photos and your gallery images. They're listed under `personal` in `pyproject.toml`. Without `identities.py` the badge shows the made-up people in `identities_example.py`; copy it to `identities.py` to make it yours. `uv run push-private` keeps a copy of this repo plus your personal files in a separate private repo (the `private` remote).

`uv run assemble` builds `system/` from these: a copy of the stock `firmware/`, without the apps listed under `leave_out` in `pyproject.toml`, with symlinks to `apps/` and `secrets.py`. `system/` mirrors `/system` on the badge and is gitignored. The other tools run `assemble` for you, and it only rebuilds when something changed. Everything else (tools, stubs, editor config) stays on this machine.

## Setup

Needs [uv](https://docs.astral.sh/uv/) and `git`. Works on macOS, Linux and Windows.

```sh
git clone --recurse-submodules <this repo>
uv run setup
```

`uv run setup` sets up this machine and then the badge, if one is plugged in: it flashes the pinned firmware if the badge needs it, then deploys. [docs/new-badge.md](docs/new-badge.md) walks through it. By hand, the machine part is:

```sh
git submodule update --init
uv sync                          # ruff, ty, mpremote and the MicroPython stubs into .venv/
uv run stubs typeshed   # build .typeshed/ (repeat after every uv sync)
cp upstream/tufty2350/firmware/secrets.py .  # then fill in your Wi-Fi details
```

In VS Code, install the recommended extensions (ty, Ruff, Python) and reload the window. Pylance stays off: it would check against CPython's standard library, not MicroPython's.

## Day to day

Every command below is also a VS Code task (Cmd+Shift+P → Tasks: Run Task). "Current app" means the app folder of the open file. Tracebacks from the badge or the simulator appear in the Problems panel. Running the current app in the simulator or on the badge, and deploying, are also in Run and Debug (F5).

| Command | What it does |
| --- | --- |
| `uv run sim serve` | Run the badge in Pimoroni's simulator (the one at [try.badgewa.re](https://try.badgewa.re)) at <http://127.0.0.1:8350/current>. Saving a file reloads it. |
| `uv run sim select <file>` | Switch the simulator to that file's app, or to the menu for anything outside `apps/`. |
| `uv run badge run <app>` | Run an app on the badge straight from this machine, without copying, with its output in the terminal. |
| `uv run badge run --debug <app>` | The same, but a crash opens a REPL with the app's module loaded as `app`. |
| `uv run badge deploy` | Copy what changed in `system/` (stock files plus `apps/`) onto the badge over USB serial, then reset it. `--delete` also removes files the repo doesn't have; `--dry-run` prints the sync plan and changes nothing. |
| `uv run firmware` | Compare the badge's firmware with the release the submodule is pinned to. `uv run firmware flash` downloads, checks and flashes it, with picotool if it finds one (on PATH, or dropped into `tools/`, which git ignores). |
| `uv run setup` | Set up a new machine and badge; see [docs/new-badge.md](docs/new-badge.md). |
| `uv run badge info` | Firmware, storage, memory, battery, clock, settings and Wi-Fi state. |
| `uv run badge clock` | Set the badge's clock from this computer, without Wi-Fi: local time for `TIMEZONE` and `REGION` in `secrets.py`, as the clock app's sync sets it. |
| `uv run check [app...]` | Lint `apps/` with ruff, then type-check it with ty. |
| `uv run push-private` | Push `main` plus your personal files to the private repo. |
| `uv run assemble [--force]` | Rebuild `system/`. Run it yourself after `git submodule update` if nothing else does. |
| `uv run sim agent` | A headless badge for coding agents: the same simulator core under Node, no browser, driven by commands (`start`, `screenshot`, `press`, `log`). Separate from the page; both can run at once. Agent instructions in `.claude/skills/agent-sim/`. |

`uv run badge` with no arguments lists the rest: `pull`, `disk` (USB disk mode, for copying files by hand), `repl`, `reset`, `shutdown`, `clean`.

Every tool is a uv command, the same on every OS. Run them from inside the repo. The tools are one Python package: a module per command in `tools/`, and what they share in `tools/lib/`. So they import each other, and their tests import them (`tests/tools/`). The tools talk to the badge with mpremote's own Python code (`tools/lib/badgelink.py`), so nothing depends on how the OS mounts drives.

The tools have tests too: `tests/tools/` checks deploy, pull and clean (`tools/lib/badgesync.py`) against an in-memory badge. `uv run pytest -m badge` runs the same checks against a real badge on USB, inside `/system/.badgesync-test/` only.

Parts of an app that don't touch the badge can be tested under plain Python. Tests are in `tests/<app>/`, with a `conftest.py` that puts the app's folder on the path; run them all with `uv run pytest`, or one app's with `uv run pytest tests/<app>`.

There is no step debugger: the v3 firmware has no `sys.settrace`, so nothing can set breakpoints. Pimoroni's debugger needs firmware v4; see [docs/firmware-v4.md](docs/firmware-v4.md) for what moving would involve.

## Type stubs

ty checks `apps/` as MicroPython 1.29 code, using three sets of stubs:

- **`.typeshed/`**: MicroPython's standard library (`time.ticks_ms`, `const()`...), built from the `micropython-rp2-rpi_pico2_w-stubs` package. Generated; not in git.
- **`typings/__builtins__.pyi`, `typings/badgeware/`, `st7789.pyi`, `powman.pyi`, `secrets.pyi`**: the globals and modules the firmware provides (`badge`, `screen`, `run`, `State`...). Hand-written against the v3.1.1 source.
- **`typings/firmware/`**: `picovector.pyi`, generated from the typed declarations PicoVector's C bindings are built from, plus the firmware's frozen Python modules (`wifi`, `fetch`...) and a `datetime` stub. Generated by `uv run stubs firmware`; don't edit by hand.

To move to a new firmware release:

1. Change `TUFTY_TAG` in `tools/stubs.py` and run `uv run stubs firmware`.
2. Pin the matching MicroPython stubs version in `pyproject.toml`, then run `uv run stubs typeshed`.
3. Check the hand-written stubs against the new `modules/common/badgeware/`.
4. Move the submodule: `git -C upstream/tufty2350 fetch --tags && git -C upstream/tufty2350 checkout <tag>`, then commit `upstream/tufty2350`.
5. Pin the new images' SHA-256 under `[tool.badgeware.firmware.sha256]` in `pyproject.toml` (the comment there has the command), then run `uv run firmware flash`.

On the badge, an app's folder is on `sys.path` while it runs, so `import ui` finds that app's own `ui.py`. `pyproject.toml` lists our app folders as import roots for the editor, and `uv run check` checks each app separately.

## Badge notes

- **`/system` is read-only to MicroPython.** Boot mounts it that way so the badge and a computer in USB disk mode never write it at the same time. `uv run badge deploy`, `pull` and `clean` remount it read-write for their serial session (`RW_SYSTEM` in `tools/lib/badgesync.py`, ADR 0003); the reset afterwards puts it back.
- **`/` is a separate 1 MB internal filesystem.** It holds `/state` (app settings), and reflashing doesn't erase it. Keep everything else off it: the menu puts `/` first on `sys.path`, so a stray file there shadows the firmware's own module of the same name. A leftover `/secrets.py` once crashed the clock that way. `uv run badge info` flags anything unexpected under "root extras".
- **`secrets.py`** holds the Wi-Fi details, region and timezone that the clock and ISS tracker need.
- **The simulator** is downloaded once into `.sim/` at a pinned commit, matching the v3.1 firmware. `uv run sim serve` serves its own page, `tools/lib/simulator/page.html`, in place of the simulator's: a flat badge (`tools/lib/simulator/badge.js`: screen, buttons, case lights) over its console. No editor, Files panel or 3D view.
