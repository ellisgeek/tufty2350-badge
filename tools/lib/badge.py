"""One badge, followed as it changes how it shows up on USB: a MicroPython
serial port, then (to flash it) the RP2350's boot ROM, then a serial port
again, perhaps under another name. A Badge keeps the badge's identity, its
port and its chip's serial number, so each step talks to the same badge and
never to another one plugged in next to it.

    badge = Badge.find()          # None: no badge; BadgeError: more than one
    badge.firmware().version      # what it runs
    badge.flash(image)            # bootloader, write, wait for this badge, read it again

Everything it needs from the machine goes through Usb. HostUsb is the real
one (pyserial, mpremote, picotool, the boot ROM's drive); the tests use a
fake. The badge, firmware and setup commands use it.
"""

from __future__ import annotations

import functools
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from tools import ROOT

# MICROPY_HW_USB_VID/PID in the firmware's board/mpconfigboard.h. Not yet
# checked against a real badge, so any Raspberry Pi device (VID 2e8a) also counts.
BADGE_VID, BADGE_PID = 0x2E8A, 0x1101
BOOT_LABEL = "RP2350"   # the drive the RP2350's boot ROM shows in BOOTSEL mode
TOOLS = ROOT / "tools"
RETURN_TIMEOUT = 60     # seconds a flashed badge may take to come back on USB
PROBE = "import sys, vfs\nprint(sys.version)\nprint(any(m == '/system' for _, m in vfs.mount()))"


class BadgeError(Exception):
    """Something about the badge the user has to sort out; the message says what."""


@dataclass(frozen=True)
class Port:
    device: str            # /dev/cu.usbmodem1101, /dev/ttyACM0, COM3
    vid: int | None = None
    pid: int | None = None
    serial: str | None = None   # the chip's unique ID, which the boot ROM reports too


@dataclass(frozen=True)
class Firmware:
    version: str        # sys.version, e.g. "3.4.0; MicroPython bw-1.29.0-gc on 2026-09-23"
    has_system: bool    # v3's FAT /system is mounted


class Connection(Protocol):
    """An open serial session with the badge (badgelink.SerialConnection)."""

    def exec(self, code: str, timeout: float | None = 10, echo: bool = False) -> str: ...
    def reset(self) -> None: ...        # these two hang up
    def bootloader(self) -> None: ...
    def close(self) -> None: ...


class Usb(Protocol):
    """What a Badge needs from the machine it is plugged into."""

    settle: float   # seconds from a port showing up to MicroPython answering on it

    def serial_ports(self) -> list[Port]: ...
    def connect(self, device: str, soft_reset: bool) -> Connection: ...
    def in_bootsel(self, serial: str | None) -> bool: ...
    def load(self, image: Path, serial: str | None) -> None:
        """Write image to a badge waiting in BOOTSEL (that one, if serial is
        known). Raises BadgeError if it can't."""
        ...


def pick(ports: list[Port], override: str | None = None) -> Port | None:
    """The badge among these serial ports: the override ($BADGE_PORT) if set,
    else the one port with the badge's USB ID, else the one Raspberry Pi
    device. Never a guess between several: that could deploy to, or flash,
    the wrong badge."""
    if override:
        return next((p for p in ports if p.device == override), Port(override))
    for candidates in ([p for p in ports if p.vid == BADGE_VID and p.pid == BADGE_PID],
                       [p for p in ports if p.vid == BADGE_VID]):
        if len(candidates) == 1:
            return candidates[0]
        if candidates:
            raise BadgeError("more than one possible badge on USB: set BADGE_PORT to one of "
                             + ", ".join(sorted(p.device for p in candidates)))
    return None


def wait_for(seconds: float, test) -> bool:
    deadline = time.monotonic() + seconds
    while True:
        if test():
            return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.5)


class Badge:
    """One badge. port is None while it waits in BOOTSEL."""

    def __init__(self, port: Port | None, usb: Usb):
        self.port, self.usb = port, usb
        self.serial = port.serial if port else None

    @classmethod
    def find(cls, usb: Usb | None = None) -> Badge | None:
        """The badge on a serial port, or None. BadgeError if there is more
        than one candidate."""
        usb = usb or HostUsb()
        port = pick(usb.serial_ports(), os.environ.get("BADGE_PORT"))
        return cls(port, usb) if port else None

    @classmethod
    def waiting_in_bootsel(cls, usb: Usb | None = None) -> Badge | None:
        """A badge already in BOOTSEL mode (no serial port to find it by)."""
        usb = usb or HostUsb()
        return cls(None, usb) if usb.in_bootsel(None) else None

    @property
    def device(self) -> str:
        if self.port is None:
            raise BadgeError("the badge is in BOOTSEL mode: it has no serial port until it restarts")
        return self.port.device

    def connect(self, soft_reset: bool = True) -> Connection:
        return self.usb.connect(self.device, soft_reset)

    def firmware(self) -> Firmware:
        """What the badge runs. Leaves it reset (running its menu)."""
        connection = self.connect()
        try:
            lines = connection.exec(PROBE).strip().splitlines()
        except Exception as e:   # mpremote's TransportError, without importing mpremote here
            connection.close()
            raise BadgeError(f"couldn't read the badge's firmware: {e}") from e
        connection.reset()
        return Firmware(lines[0].strip(), lines[-1].strip() == "True")

    def flash(self, image: Path, say=print) -> Firmware:
        """Put this badge into its bootloader, write image, wait for this
        same badge to come back, and return what it runs now."""
        if self.port is not None:
            say("==> rebooting the badge into its bootloader")
            self.connect(soft_reset=False).bootloader()
        self.usb.load(image, self.serial)
        say("==> waiting for the badge to restart")
        if not wait_for(RETURN_TIMEOUT, self._back):
            raise BadgeError("the badge didn't come back on USB: unplug it, plug it back in, "
                             "and run: uv run firmware")
        time.sleep(self.usb.settle)
        return self.firmware()

    def _back(self) -> bool:
        """Is this badge on a serial port again? By its serial number if
        known: its port's name may have changed, and another badge may be
        plugged in."""
        ports = self.usb.serial_ports()
        if self.serial:
            port = next((p for p in ports if p.serial == self.serial), None)
        else:
            port = pick(ports, os.environ.get("BADGE_PORT"))
        if port:
            self.port = port
        return port is not None


# ── for the tools: the badge's port, or exit with what to do ──

def find_port() -> str | None:
    try:
        badge = Badge.find()
    except BadgeError as e:
        sys.exit(str(e))
    return badge.device if badge else None


def port() -> str:
    found = find_port()
    if not found:
        sys.exit("no badge found on USB. Plug it in with a data cable (not a charge-only one) and\n"
                 "try again. If it is plugged in, set BADGE_PORT to its serial port.")
    return found


# ── this machine ──

class HostUsb:
    settle = 2.0

    def serial_ports(self) -> list[Port]:
        from serial.tools import list_ports
        return [Port(p.device, p.vid, p.pid, p.serial_number) for p in list_ports.comports()]

    def connect(self, device: str, soft_reset: bool) -> Connection:
        from tools.lib.badgelink import SerialConnection   # needs mpremote
        return SerialConnection(soft_reset=soft_reset, port=device)

    def in_bootsel(self, serial: str | None) -> bool:
        if find_boot_drive() is not None:
            return True
        picotool = usable_picotool()
        return picotool is not None and picotool_run(picotool, "info", *ser(serial)).returncode == 0

    def load(self, image: Path, serial: str | None) -> None:
        picotool = usable_picotool()
        if picotool is None or not flash_with_picotool(picotool, image, serial):
            flash_with_drive(image)


def ser(serial: str | None) -> list[str]:
    """picotool's option to pick one badge by serial number. MicroPython's USB
    port reports the chip ID in lowercase hex, the boot ROM in uppercase, and
    picotool matches it case-sensitively."""
    return ["--ser", serial.upper()] if serial else []


# picotool: the boot ROM's PICOBOOT USB interface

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


@functools.cache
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
    """Flash over PICOBOOT: no drive involved. False if it didn't work, so
    the caller can try the drive."""
    print(f"==> waiting for the bootloader ({picotool})")
    last: list[subprocess.CompletedProcess] = []

    def ready() -> bool:
        last[:] = [picotool_run(picotool, "info", *ser(serial))]
        return last[0].returncode == 0

    if not wait_for(20, ready):
        print("!! picotool can't reach the badge's bootloader:")
        for line in (last[0].stdout + last[0].stderr).strip().splitlines():
            print(f"     {line}")
        print("   On Linux, install picotool's udev rules; on Windows, see Zadig in picotool's README.\n"
              f"   Trying the {BOOT_LABEL} drive instead.")
        return False
    print(f"==> flashing {image.name} with picotool")
    if subprocess.run([str(picotool), "load", "-u", "-v", "-x", str(image), *ser(serial)]).returncode:
        print(f"!! picotool failed; trying the {BOOT_LABEL} drive instead")
        return False
    return True


# the boot ROM's drive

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


def flash_with_drive(image: Path) -> None:
    """Copy the image onto the boot ROM's RP2350 drive."""
    if not wait_for(20, lambda: find_boot_drive(mount=True) is not None):
        # Not mounted (a Linux box without automount, say): do it by hand.
        print(f"!! no {BOOT_LABEL} drive showed up. If your computer shows one, copy this file onto it:\n"
              f"     {image}\n"
              "   If there is no drive: hold BOOT on the back of the badge, tap RESET, let go of BOOT.")
        if not wait_for(180, lambda: find_boot_drive(mount=True) is not None):
            raise BadgeError(f"gave up waiting for the {BOOT_LABEL} drive")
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
