#!/usr/bin/env python3
"""Put the badge on the firmware this repo is built for.

  tools/firmware                  compare the badge's firmware with the pinned release
  tools/firmware flash [--wipe] [--force] [--yes]
                                  download, check and flash the pinned release. Does
                                  nothing if the badge already runs it (--force: flash
                                  anyway). --wipe: the -with-filesystem image, which
                                  also resets /system to the stock apps
  tools/firmware download [--wipe]
                                  just download and check the image (into .firmware/)

The pinned release is the tag the upstream/tufty2350 submodule is checked out
at. Each image's SHA-256 is pinned in pyproject.toml ([tool.badgeware.firmware]),
and a download that doesn't match is thrown away.

Neither image touches the badge's internal / filesystem, so /state (app
settings) survives. After --wipe, run `tools/badge deploy --delete`.

Run it as `uv run firmware <command>` (on macOS and Linux, tools/firmware works too).
"""

import hashlib
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

from tools import ROOT, badgelink, settings
from tools.badgelink import Badge, TransportError, ask, wait_for

CACHE = ROOT / ".firmware"
TOOLS = ROOT / "tools"
BOOT_LABEL = "RP2350"   # the drive the RP2350's boot ROM shows in BOOTSEL mode


def pinned_tag() -> str:
    upstream = ROOT / settings()["upstream"]
    result = subprocess.run(["git", "-C", str(upstream), "describe", "--tags", "--exact-match", "HEAD"],
                            capture_output=True, text=True)
    if result.returncode:
        sys.exit(f"{upstream.relative_to(ROOT)} isn't checked out at a release tag "
                 "(run: git submodule update --init)")
    return result.stdout.strip()


def image_name(tag: str, wipe: bool) -> str:
    return f"tufty-{tag}-micropython{'-with-filesystem' if wipe else ''}.uf2"


def uf2_payload(data: bytes) -> bytes:
    """The bytes a .uf2 writes to flash, in file order (512-byte blocks,
    each carrying up to 476 bytes; the length is at offset 16)."""
    out = bytearray()
    for i in range(0, len(data), 512):
        size = int.from_bytes(data[i + 16:i + 20], "little")
        out += data[i + 32:i + 32 + size]
    return bytes(out)


def download(tag: str, wipe: bool) -> Path:
    config = settings()["firmware"]
    name = image_name(tag, wipe)
    expected = config.get("sha256", {}).get(name)
    if not expected:
        sys.exit(f"no SHA-256 pinned for {name}: add it under [tool.badgeware.firmware.sha256] in "
                 "pyproject.toml (the comment there says how to get it)")
    path = CACHE / name
    if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest() == expected:
        return path

    url = f"https://github.com/{config['repo']}/releases/download/{tag}/{name}"
    print(f"==> downloading {name}")
    CACHE.mkdir(exist_ok=True)
    partial = path.with_suffix(".part")
    try:
        with urllib.request.urlopen(url, timeout=60) as response, open(partial, "wb") as f:
            shutil.copyfileobj(response, f)
    except urllib.error.URLError as e:
        # Some Pythons can't find the system's CA certificates; curl can.
        if not shutil.which("curl"):
            sys.exit(f"download failed: {e}")
        if subprocess.run(["curl", "-fL", "--progress-bar", "-o", str(partial), url]).returncode:
            sys.exit("download failed")
    actual = hashlib.sha256(partial.read_bytes()).hexdigest()
    if actual != expected:
        partial.unlink()
        sys.exit(f"{name} doesn't match its pinned SHA-256 (got {actual}); not using it")
    partial.replace(path)
    return path


class BadgeFirmware:
    def __init__(self, version: str, has_system: bool):
        self.version = version          # sys.version, e.g. "3.4.0; MicroPython bw-1.29.0-gc on 2026-09-23"
        self.has_system = has_system    # v3's FAT /system is mounted


def read_badge() -> BadgeFirmware | None:
    """What the badge runs, or None if no badge is on USB."""
    if not badgelink.find_port():
        return None
    try:
        with Badge() as badge:
            out = badge.exec("import sys, vfs\nprint(sys.version)\n"
                             "print(any(m == '/system' for _, m in vfs.mount()))")
            badge.reset()
    except TransportError as e:
        sys.exit(f"couldn't read the badge's firmware: {e}")
    lines = out.strip().splitlines()
    return BadgeFirmware(lines[0].strip(), lines[-1].strip() == "True")


def matches(badge: BadgeFirmware, image: Path) -> bool:
    """The MicroPython version string is compiled into the image, with the
    build's git tag and date, so an exact match means the same build."""
    return badge.version.encode() in uf2_payload(image.read_bytes())


def linux_fat_mounts() -> list[Path]:
    """Every FAT filesystem the kernel has mounted, wherever that is, from
    /proc/self/mountinfo. Field 5 is the mount point (spaces and the like
    escaped as \\040); the filesystem type follows the " - " separator."""
    try:
        lines = Path("/proc/self/mountinfo").read_text().splitlines()
    except OSError:
        return []
    found = []
    for line in lines:
        before, _, after = line.partition(" - ")
        fields = before.split()
        if len(fields) >= 5 and after.split()[:1] in (["vfat"], ["msdos"]):
            found.append(Path(re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), fields[4])))
    return found


def linux_mount_boot_drive() -> None:
    """If the boot drive is plugged in but nothing mounted it (no automount in
    this session), ask udisks to, as a file manager would."""
    device = Path("/dev/disk/by-label") / BOOT_LABEL
    if device.exists() and shutil.which("udisksctl"):
        subprocess.run(["udisksctl", "mount", "--no-user-interaction", "-b", str(device.resolve())],
                       capture_output=True)


def windows_removable_drives() -> list[Path]:
    """Mounted removable drives, without touching the others (an empty card
    reader would otherwise pop up a "no disk" dialog)."""
    import ctypes
    kernel32 = ctypes.windll.kernel32   # type: ignore[attr-defined]  (Windows only)
    kernel32.SetErrorMode(0x0001)       # SEM_FAILCRITICALERRORS: no dialogs
    mask, found = kernel32.GetLogicalDrives(), []
    for i in range(26):
        root = f"{chr(65 + i)}:\\"
        if mask & (1 << i) and kernel32.GetDriveTypeW(root) == 2:   # DRIVE_REMOVABLE
            found.append(Path(root))
    return found


def find_boot_drive(mount: bool = False) -> Path | None:
    """The RP2350 boot drive, if it is mounted: whichever drive holds an
    INFO_UF2.TXT naming the RP2350. mount: on Linux, mount it if it isn't."""
    if sys.platform == "darwin":
        candidates = sorted(Path("/Volumes").iterdir())
    elif os.name == "nt":
        candidates = windows_removable_drives()
    else:
        candidates = linux_fat_mounts()
        if mount and not any((c / "INFO_UF2.TXT").exists() for c in candidates):
            linux_mount_boot_drive()
            candidates = linux_fat_mounts()
    for drive in candidates:
        try:
            info = (drive / "INFO_UF2.TXT").read_text(errors="replace")
        except OSError:
            continue
        if BOOT_LABEL in info:
            return drive
    return None


def find_picotool() -> Path | None:
    """picotool dropped into tools/ (gitignored; Raspberry Pi's archives unpack
    to a picotool/ folder), else one on PATH."""
    exe = "picotool.exe" if os.name == "nt" else "picotool"
    for candidate in (TOOLS / exe, TOOLS / "picotool" / exe):
        if candidate.is_file():
            return candidate
    found = shutil.which("picotool")
    return Path(found) if found else None


def picotool_run(picotool: Path, *args: str) -> subprocess.CompletedProcess:
    try:
        return subprocess.run([str(picotool), *args], capture_output=True, text=True)
    except OSError as e:   # not executable, wrong platform...
        return subprocess.CompletedProcess([str(picotool)], 1, "", f"couldn't run {picotool}: {e}")


def usable_picotool() -> Path | None:
    """picotool 2 or later (1.x predates the RP2350), or None."""
    picotool = find_picotool()
    if picotool is None:
        return None
    version = picotool_run(picotool, "version")
    major = re.search(r"v(\d+)\.", version.stdout)
    if version.returncode or not major or int(major[1]) < 2:
        print(f"!! ignoring {picotool}: " + (version.stderr.strip() or "it needs to be version 2 or later"))
        return None
    return picotool


def flash_with_picotool(picotool: Path, image: Path, serial: str | None) -> bool:
    """Flash over the boot ROM's PICOBOOT USB interface: no drive involved.
    serial: the badge's USB serial number, so picotool flashes that board and
    no other one in BOOTSEL mode."""
    pick = ["--ser", serial] if serial else []
    print(f"==> waiting for the bootloader ({picotool})")
    last: list[subprocess.CompletedProcess] = []

    def ready() -> bool:
        last[:] = [picotool_run(picotool, "info", *pick)]
        return last[0].returncode == 0

    if not wait_for(20, ready):
        print("!! picotool can't reach the badge's bootloader:")
        for line in (last[0].stdout + last[0].stderr).strip().splitlines():
            print(f"     {line}")
        print("   On Linux, install picotool's udev rules; on Windows, see Zadig in picotool's README.\n"
              f"   Trying the {BOOT_LABEL} drive instead.")
        return False
    print(f"==> flashing {image.name} with picotool")
    if subprocess.run([str(picotool), "load", "-u", "-v", "-x", str(image), *pick]).returncode:
        print(f"!! picotool failed; trying the {BOOT_LABEL} drive instead")
        return False
    return True


def flash_with_drive(image: Path) -> None:
    """Copy the image onto the boot ROM's RP2350 drive."""
    if not wait_for(20, lambda: find_boot_drive(mount=True) is not None):
        # Not mounted (a Linux box without automount, say): do it by hand.
        print(f"!! no {BOOT_LABEL} drive showed up. If your computer shows one, copy this file onto it:\n"
              f"     {image}\n"
              "   If there is no drive: hold BOOT on the back of the badge, tap RESET, let go of BOOT.")
        if not wait_for(180, lambda: find_boot_drive(mount=True) is not None):
            sys.exit(f"gave up waiting for the {BOOT_LABEL} drive")
    drive = find_boot_drive(mount=True)
    assert drive is not None
    print(f"==> copying {image.name} to {drive}")
    data = image.read_bytes()
    try:
        with open(drive / image.name, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
    except OSError:
        pass   # the badge reboots as soon as it has the image, which can cut the write's tail off


def flash(args: list[str]) -> None:
    wipe, force, yes = "--wipe" in args, "--force" in args, "--yes" in args
    tag = pinned_tag()
    badge = read_badge()
    picotool = usable_picotool()
    in_bootsel = find_boot_drive() is not None or (
        picotool is not None and picotool_run(picotool, "info").returncode == 0)
    if badge is None and not in_bootsel:
        sys.exit("no badge found: plug it in with a data cable, or put it in BOOTSEL mode "
                 "(hold BOOT, tap RESET)")

    if badge and not badge.has_system and not wipe:
        print("==> the badge has no /system (another firmware layout, like v4), so this flashes\n"
              "    the -with-filesystem image, which puts the stock /system back")
        wipe = True
    image = download(tag, wipe)

    if badge and not force and matches(badge, image):
        print(f"==> the badge already runs {tag}")
        return
    if badge:
        print(f"    badge:  {badge.version}")
    print(f"    flash:  {image.name}" + ("  (resets /system to the stock apps)" if wipe else ""))
    if not ask(f"Flash {tag} onto the badge?", assume_yes=yes):
        sys.exit("not flashing")

    serial = None
    if badge:
        serial = badgelink.serial_number(badgelink.port())
        print("==> rebooting the badge into its bootloader")
        Badge(soft_reset=False).bootloader()
    if picotool is None or not flash_with_picotool(picotool, image, serial):
        flash_with_drive(image)

    print("==> waiting for the badge to restart")
    if not wait_for(60, lambda: badgelink.find_port() is not None):
        sys.exit("the badge didn't come back on USB: unplug it, plug it back in, and run tools/firmware")
    time.sleep(2)   # the port shows up a moment before MicroPython answers on it
    after = read_badge()
    if after and matches(after, image):
        print(f"==> the badge runs {tag}")
    else:
        sys.exit(f"the badge restarted, but doesn't report {tag}: {after.version if after else 'no answer'}")


def status() -> None:
    tag = pinned_tag()
    badge = read_badge()
    if badge is None:
        sys.exit(f"pinned: {tag}. No badge on USB to compare with.")
    image = download(tag, False)
    print(f"pinned: {tag}")
    print(f"badge:  {badge.version}" + ("" if badge.has_system else "  (no /system)"))
    if matches(badge, image):
        print(f"==> the badge runs {tag}")
    else:
        print("==> the badge runs something else: tools/firmware flash")
        sys.exit(1)


def main() -> None:
    command, args = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("", [])
    try:
        commands = {
            "": status,
            "flash": lambda: flash(args),
            "download": lambda: print(download(pinned_tag(), "--wipe" in args)),
        }
        if command not in commands:
            print(__doc__.split("\n\n", 1)[1].strip("\n"))
            sys.exit(1)
        commands[command]()
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
