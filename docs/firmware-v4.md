# Moving to firmware v4

Status: **not planned yet.** The badge stays on v3.1.1 for now. These notes were written on 2026-12-05 against the v4 preview `v4.0.0-ide.4` (released 2026-11-26), to plan the move when v4.0.0 final comes out. Check them against the final release before starting.

## Why move

v3.1.1 can't do step debugging: `sys.settrace` is not built in. Checked on the badge with `hasattr(sys, 'settrace')`, which returned `False`. Every MicroPython debugger depends on it, including Pimoroni's [badgeware-debug](https://github.com/pimoroni/badgeware-debug), [mp_debugpy](https://github.com/josverl/mp_debugpy) and micropython-lib PR #1022.

v4 turns on settrace and adds a second USB serial port for debugging. The [Badgeware IDE](https://pimoroni.github.io/badgeware-ide/) in the browser uses it for breakpoints, stepping, locals, function signatures and a memory viewer. There is no VS Code extension yet. The badgeware-debug README says only "A VS Code extension may live here later."

## What changes on the badge

Sources: [tufty2350 v3.1.1...v4.0.0-ide.4](https://github.com/pimoroni/tufty2350/compare/v3.1.1...v4.0.0-ide.4) and [picovector-micropython v3.1.0...feature/picovector-v4.0.0](https://github.com/pimoroni/picovector-micropython/compare/v3.1.0...feature/picovector-v4.0.0).

- **Flash layout.** 3 MB firmware, 1 MB ROMFS, 12 MB LittleFS mounted at `/`. The 12 MB FAT `/system` partition and the separate 1 MB LittleFS are gone.
- **Installing over v3 erases the badge.** Later v4 previews keep files.
- **No `/system`.** Apps live in `/apps/<name>`. The launcher is `/apps/menu`, and the firmware shows an error if it's missing.
- **No USB disk mode.** `MICROPY_HW_USB_MSC` is off and `_msc.py` and `_boot_fat.py` are removed. Double-tapping RESET now starts `ide.safe_mode()`.
- **Two USB serial ports.** "Tufty REPL" is the normal REPL. "Tufty Debug" is the `cdcaux` port that the IDE uses for files and debugging.
- **`main.py` is frozen.** It runs `ide.serve()` and then launches `/apps/menu`. There is no `/system/main.py` to edit any more.
- **`launch()` sets the app up.** It sets the app's folder on `sys.path` (and the working directory), so apps no longer do this themselves. The stock apps deleted their `APP_DIR` / `sys.path.insert` / `os.chdir` lines.
- **Secrets.** The frozen `secrets` module has defaults (`REGION = "eu"`, `TIMEZONE = 0`) and overlays `/secrets.py`. There's no `/system/secrets.py` fallback any more. The IDE's Config page writes the file.
- **New global `ide_mode`.** While it is set, the HOME button and `fatal_error` return to the IDE.
- **`fatal_error(title, exception)`** now prints the full traceback to the REPL.
- **Display.** The framebuffer is RGB565 (`display.FORMAT`), wrapped with `image(..., image.RGB565)`. Adds `display.set_async()` and `display.deferred_clear(r, g, b)`. Drawing code is unaffected. Code that reads `memoryview(display)` directly would break, because the buffer is now 2 bytes per pixel.
- **`badge.disk_free()`** defaults to `/`.
- **PicoVector v4** adds the `pico3d` module, `shape.grow()` / `shape.shrink()`, a `format` argument on `image()`, and a `Position` type for `text()` / `measure_text()`'s `at`. Nothing was removed.
- **ROM fonts.** All the pixel fonts stay. These vector fonts are new: lexend, material_symbols, phosphor, badge_symbols, cherry_bomb, dseg7, permanent_marker and tilt_neon. dynapuff, indie_flower and mona_sans moved into ROM.
- **Builds from feature branches.** MicroPython `pimoroni/feature/v4.0.0` and PicoVector `feature/picovector-v4.0.0`, not tags. The MicroPython version wasn't checked.

## What changes in this repo

| Area | Work |
| --- | --- |
| `apps/badge` | Delete the `APP_DIR` / `sys.path.insert` / `os.chdir` bootstrap. Nothing else. |
| `upstream/tufty2350`, `uv run assemble` | Move the submodule to the v4 tag. The badge root becomes `apps/`, `assets/`, `secrets.py` with no `main.py`, so check what `firmware/` holds there and point `assemble` at it. Consider renaming `system/`. |
| `uv run badge deploy`, `pull`, `clean` | They already work over serial. Root the badge tree (`BadgeTree` in `tools/lib/badgesync.py`) at `/` instead of `/system`, and drop its `RW_SYSTEM` remount: v4's `/` is writable. Remove `disk`. |
| `uv run firmware`, `uv run setup` | Pin the v4 images' SHA-256. Installing v4 over v3 erases the badge, so `flash` should say so before it asks. The "no `/system`" check that picks the `-with-filesystem` image needs to change. |
| `uv run badge run` | The mounted paths are `/remote/apps/...` instead of `/remote/system/...`. Update the problem matcher in `.vscode/tasks.json` to match. |
| `uv run badge clean` | Check what it removes. `/` now holds everything. |
| `tools/lib/on-badge/info.py` | Storage section: one 12 MB LittleFS. Drop the "root extras" shadowing warning, which assumes a separate `/system`. Show `ide_mode`. |
| `tools/stubs.py` | Bump `TUFTY_TAG`. Read the PicoVector ref from `ci/micropython.sh`, which is now a branch. Teach the generator `Position` and the `pico3d` package. Drop `_msc` from the frozen list and add `ide`, `ide_display` and the badgeware-debug runtime if apps should see them. |
| Hand-written stubs | Add `ide_mode` to `typings/__builtins__.pyi`. Add `FORMAT`, `set_async` and `deferred_clear` to `typings/st7789.pyi`. Change `disk_free`'s default in `typings/badgeware/__init__.pyi`. Update the `secrets.pyi` docstring. |
| `pyproject.toml` | Match the MicroPython stubs pin to v4's MicroPython version. Update `leave_out` if the stock apps change. |
| `uv run sim` | **Biggest unknown.** The pinned web simulator is for v3.1. v4 releases ship a `-simulator.zip` built by badgeware-debug's `tools/bundle.py`. Find out whether it can replace `.sim/web-simulator` and how it lays out files. |
| README, `.vscode/` | Update paths, the commands table and the debugging note. |

Estimate: about half a day, mostly `tools/` and the stubs.

## Migration steps

1. Back up the badge: `/state/*.json` and `/secrets.py` (`uv run badge pull`, or `mpremote cp`).
2. Flash `tufty-<version>-micropython-with-filesystem.uf2` from the [releases](https://github.com/pimoroni/tufty2350/releases). This wipes the badge.
3. Make the repo changes above, then run `uv run check`.
4. Deploy, then restore `/state` and `/secrets.py`.
5. Check with `uv run badge info` and `mpremote exec "import sys; print(hasattr(sys, 'settrace'))"`.

To go back to v3, flash the v3.1.1 `-with-filesystem` image, which also wipes the badge, and redeploy from a v3 commit of this repo.

## Before starting

- Is v4.0.0 final out? The preview was still changing every few days in November 2026.
- Is there a VS Code extension in badgeware-debug now?
- Does the v4 simulator bundle run under `uv run sim`?
