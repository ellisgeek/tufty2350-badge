# Firmware is pinned to the submodule's tag and flashed through the bootloader

The apps, the stubs and `uv run assemble` are all written against one firmware release: the tag that the `upstream/tufty2350` submodule is checked out at. So `uv run firmware` flashes that release and no other, and only an image whose SHA-256 matches the one pinned in `pyproject.toml` (`235e438`). It doesn't trust whatever GitHub serves, and it doesn't look up the latest release. Firmware can't be flashed over the MicroPython serial port: MicroPython can only write the storage part of the flash, not the firmware's, and the badge runs its code from the flash it would overwrite. So the tool reboots the badge into the RP2350 bootloader over serial, then writes the image with picotool if it finds one (on PATH, or dropped into `tools/`, which git ignores). Without picotool, it copies the image onto the bootloader's RP2350 drive. We chose not to require picotool, because it is a native program that takes a separate install (plus udev rules on Linux, and a driver on some Windows setups), and the drive copy works without it.

## Consequences

- Moving to a new firmware release means pinning its image hashes as well as moving the submodule (README, "Type stubs").
- To recognise the right build, the tool looks for the badge's `sys.version` string inside the image. The image carries no release tag, so that string is the only way to tell builds apart.
- picotool is told the badge's USB serial number, so it never flashes another board in BOOTSEL mode. This assumes the bootloader reports the same chip ID as MicroPython. If it doesn't, the tool falls back to the drive copy.
