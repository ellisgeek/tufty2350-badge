# Set up a new badge

This puts a Tufty 2350 on the firmware this repo is built for (the tag `upstream/tufty2350` is checked out at, now **v3.1.1**) and copies this repo's apps onto it. It works on macOS, Linux and Windows. Everything goes over the badge's USB serial port, except one file copy while flashing firmware.

## What you need

- A Tufty 2350 and a USB-C **data** cable. A charge-only cable powers the badge, but your computer won't see it.
- [git](https://git-scm.com/downloads) and [uv](https://docs.astral.sh/uv/getting-started/installation/). uv installs the right Python by itself.
- Optional: [picotool](https://github.com/raspberrypi/pico-sdk-tools/releases) 2 or later, to flash firmware without the RP2350 drive (see below). Install it (`brew install picotool`, or your Linux distribution's package), or unpack Raspberry Pi's prebuilt archive into `tools/`. The archive makes a `tools/picotool/` folder, which git ignores.
- This repo, cloned with its submodule:

  ```sh
  git clone --recurse-submodules <this repo>
  ```

## Run the setup script

Plug the badge in, then from the repo folder:

| System | Command |
| --- | --- |
| macOS, Linux | `uv run tools/setup` |
| Windows | `uv run python tools/setup` |

The script does these steps. It skips any step that is already done, so you can run it again at any time.

1. Gets Pimoroni's firmware files (`git submodule update --init`).
2. Installs the dev tools into `.venv/` (`uv sync`), mpremote included, and builds the MicroPython stubs.
3. Asks for your Wi-Fi name, password, region and time zone, and writes them to `secrets.py`. That file is gitignored. Leave the name empty to skip; you can edit the file later.
4. Builds `system/`, the copy of the badge's `/system` folder that gets deployed.
5. Finds the badge and compares its firmware with the pinned release. If they differ, it asks, then flashes the badge (see below).
6. Asks, then runs `tools/badge deploy --delete`, which makes the badge's `/system` match `system/`.
7. Runs `tools/badge info` so you can see the result.

Options:

- `--no-badge`: set up this computer only.
- `--badge`: do the badge steps only (5 to 7), for a second badge.
- `--wipe`: flash the image that also resets `/system` to Pimoroni's stock apps (see "If something goes wrong").
- `--yes`: don't ask; take the defaults.

## How the firmware step works

`tools/firmware flash` does this. You can also run it yourself.

1. It reads `sys.version` from the badge. The MicroPython build string carries the build's tag and date. If it appears in the pinned image, the badge already runs that build, and the step stops here.
2. It downloads the image from the [tufty2350 releases](https://github.com/pimoroni/tufty2350/releases) into `.firmware/`. It checks the image against the SHA-256 pinned in `pyproject.toml` and throws away an image that doesn't match.
3. It reboots the badge into the RP2350 bootloader over serial.
4. It writes the image:
   - **With picotool** (found in `tools/picotool/`, as `tools/picotool` or on PATH), it writes the image through the bootloader's USB interface. No drive is involved. picotool skips sectors that already hold the same data, checks what it wrote, and restarts the badge.
   - **Without picotool**, or if picotool can't reach the badge, it copies the image onto the **RP2350** drive that the bootloader shows. The badge flashes itself and restarts.
5. It reads `sys.version` again to confirm the new build.

The firmware can't be flashed over the MicroPython serial port itself: MicroPython can only write the storage area of the flash, not the firmware's, and the badge runs its code from the flash it would overwrite.

There are two images:

| Image | What it replaces | Used when |
| --- | --- | --- |
| `tufty-v3.1.1-micropython.uf2` | The firmware only | The default. The deploy step replaces `/system` afterwards anyway. |
| `tufty-v3.1.1-micropython-with-filesystem.uf2` | The firmware and `/system` (stock apps) | With `--wipe`, or when the badge has no `/system` (for example, it runs v4). |

Neither image touches the badge's internal `/` filesystem. App settings in `/state` stay.

## Check the result

- The badge shows the menu, with the badge app in it.
- `tools/firmware` reports `the badge runs v3.1.1`.
- `tools/badge info` shows the apps, and "root extras: none".

## Day to day after setup

Deploy changes with `tools/badge deploy`. It copies only the files that differ: the badge hashes its own files and the script compares the hashes. Add `--delete` to also remove files the repo doesn't have. The [README](../README.md) lists the other commands.

On Windows, start each tool with `uv run python`, for example `uv run python tools/badge deploy`. The VS Code tasks already do this on every system.

## If something goes wrong

**"no badge found on USB".** Use a data cable, and plug it straight into the computer, not into a hub. On Linux, your user needs access to serial ports. On most distributions that means the `dialout` group (`sudo usermod -aG dialout $USER`, then log out and back in). If the badge is connected but not found, set `BADGE_PORT` to its port, for example `COM5` or `/dev/ttyACM0`.

**"picotool can't reach the badge's bootloader".** The script uses the RP2350 drive instead, so flashing still works. To make picotool work: on Linux, install the udev rules from [picotool's repo](https://github.com/raspberrypi/picotool) (`udev/60-picotool.rules`), then unplug and replug the badge. On Windows, see "Zadig" in picotool's README. On macOS, if the system blocks a picotool you downloaded, use `brew install picotool` instead.

**No RP2350 drive appears while flashing.** The script finds the drive wherever it is mounted (on Linux it reads `/proc/self/mountinfo`). If the drive is plugged in but not mounted, it asks udisks to mount it with `udisksctl`. If that doesn't work either, the script waits 3 minutes and prints the path of the image: mount the drive yourself and copy the file onto it. If the badge doesn't reach the bootloader at all, put it there by hand: on the back, hold **BOOT**, tap **RESET**, then let go of BOOT.

**The badge shows "System Error!" or doesn't start.** `/system` is damaged. Run `tools/setup --badge --wipe`. This flashes the image that rewrites `/system`, then deploys again.

**Windows: tools copy files into `system/` instead of linking them.** Windows only allows symlinks with Developer Mode on (Settings > System > For developers). Without it, `tools/assemble` copies your files and rebuilds `system/` after each edit. This works, but it is slower.

## Things not yet checked on real hardware

- **The badge's USB ID** (`2e8a:1101`) comes from the firmware source. If no device has it, the tools accept a single Raspberry Pi device (vendor ID `2e8a`). With several candidates they stop and ask you to set `BADGE_PORT`, so they never pick a board at random.
- **picotool picks the badge by serial number.** Before the reboot, `tools/firmware` reads the badge's USB serial number and passes it to picotool (`--ser`), so a second board in BOOTSEL mode is never flashed. This relies on the boot ROM reporting the same serial number as MicroPython (both use the chip's unique ID). If it doesn't, picotool won't find the badge, and the script copies the image onto the RP2350 drive instead.
- **The badge tree's contract.** `uv run pytest -m badge` writes, reads, lists and removes files on the real badge, inside `/system/.badgesync-test/` only, and removes that folder at the end. It is the first thing to run when a badge is plugged in: it tests the remount and every file operation deploy and pull use.
- **The read-write remount of `/system`** copies the flash layout from the firmware's `_boot_fat.py`. Before writing, it checks that the new mount has the same size as the old one, and stops if it doesn't.
