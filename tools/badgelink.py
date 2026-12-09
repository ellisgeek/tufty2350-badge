"""Talking to the badge over USB serial, with mpremote's own Python code
(its SerialTransport) rather than its command line. Shared by tools/badge,
tools/firmware and tools/setup, and the same on macOS, Linux and Windows:
nothing here looks for a mounted drive.

Not a command: the tools import it (their folder is on sys.path). mpremote
and pyserial live in the project's .venv (`uv sync`), so a tool started with
any other Python is restarted with the venv's.
"""

import os
import subprocess
import sys
import time
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SYSTEM = ROOT / "system"   # built by tools/assemble; mirrors /system on the badge
# uv's project venv: .venv unless UV_PROJECT_ENVIRONMENT moves it (relative to the repo).
VENV = ROOT / os.environ.get("UV_PROJECT_ENVIRONMENT", ".venv")
VENV_PYTHON = VENV / ("Scripts/python.exe" if os.name == "nt" else "bin/python")


def _use_venv() -> None:
    """Re-run this tool with the venv's Python, which has mpremote."""
    if VENV_PYTHON.exists() and Path(sys.prefix).resolve() != VENV.resolve():
        argv = [str(VENV_PYTHON), *sys.argv]
        if os.name == "nt":   # no real exec on Windows
            sys.exit(subprocess.run(argv).returncode)
        os.execv(argv[0], argv)
    sys.exit("mpremote isn't installed: run `uv sync` (tools/setup does it for you)")


try:
    import serial.tools.list_ports
    from mpremote.transport import TransportError, TransportExecError
    from mpremote.transport_serial import SerialTransport
except ImportError:
    _use_venv()
    raise   # unreachable: _use_venv exits or execs

__all__ = ["TransportError", "TransportExecError"]

# MICROPY_HW_USB_VID/PID in the firmware's board/mpconfigboard.h. Not yet
# checked against a real badge, so any Raspberry Pi device (VID 2e8a) also counts.
BADGE_VID, BADGE_PID = 0x2E8A, 0x1101

# /system is a FAT volume that boot mounts read-only, so that MicroPython and
# a host in USB disk mode never write it at the same time. Over serial there
# is no host writing it, so a session can remount it read-write. The block
# device is the one the firmware's _boot_fat.py mounts: all of the user flash
# except the 1 MB LittleFS at the end. That arithmetic is copied, so it is
# checked: the new mount must be the same size as the one it replaces, or
# nothing gets written. The next reset puts /system back read-only.
RW_SYSTEM = """\
import os, rp2, vfs
try:
    _was = os.statvfs('/system')[:3]
except OSError:
    raise OSError('/system is not mounted: is this the v3 firmware?')
_f = rp2.Flash()
_n = _f.ioctl(4, 0) * _f.ioctl(5, 0) - 1024 * 1024
try:
    vfs.umount('/system')
except OSError:
    pass
vfs.mount(vfs.VfsFat(rp2.Flash(start=0, len=_n)), '/system')
if os.statvfs('/system')[:3] != _was:
    vfs.umount('/system')
    raise OSError('remounting /system read-write gave a different filesystem; not writing to it')
del _f, _n, _was
"""

CHUNK = 2048   # bytes per write; mpremote's own fs cp uses 256, which is slower


def settings() -> dict:
    return tomllib.loads((ROOT / "pyproject.toml").read_text())["tool"]["badgeware"]


def find_port() -> str | None:
    """The badge's serial port: $BADGE_PORT if set, else the one USB serial
    device with the badge's USB ID, else the one Raspberry Pi device. Never a
    guess between several: that could deploy to (or flash) the wrong board."""
    if os.environ.get("BADGE_PORT"):
        return os.environ["BADGE_PORT"]
    ports = list(serial.tools.list_ports.comports())
    for candidates in ([p for p in ports if p.vid == BADGE_VID and p.pid == BADGE_PID],
                       [p for p in ports if p.vid == BADGE_VID]):
        if len(candidates) == 1:
            return candidates[0].device
        if candidates:
            sys.exit("more than one possible badge on USB: set BADGE_PORT to one of "
                     + ", ".join(sorted(p.device for p in candidates)))
    return None


def serial_number(device: str) -> str | None:
    """The USB serial number of the device on this port: the chip's unique ID,
    which the boot ROM reports too, so picotool can pick the same board."""
    for p in serial.tools.list_ports.comports():
        if p.device == device:
            return p.serial_number
    return None


def port() -> str:
    found = find_port()
    if not found:
        sys.exit("no badge found on USB. Plug it in with a data cable (not a charge-only one) and\n"
                 "try again. If it is plugged in, set BADGE_PORT to its serial port.")
    return found


class Badge:
    """One serial connection to the badge, in the raw REPL.

        with Badge() as b:
            print(b.exec("print(1)"))

    Opening it interrupts whatever the badge was running and soft-resets it
    (pass soft_reset=False to skip that).
    """

    def __init__(self, soft_reset: bool = True):
        try:
            self.transport = SerialTransport(port(), baudrate=115200)
            self.transport.enter_raw_repl(soft_reset=soft_reset)
        except TransportError as e:
            sys.exit(f"couldn't talk to the badge: {e}")

    def __enter__(self) -> "Badge":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()

    def close(self) -> None:
        if self.transport is None:
            return
        try:
            self.transport.exit_raw_repl()
            self.transport.close()
        except Exception:  # noqa: BLE001, S110 - the badge may already have gone (reset, bootloader)
            pass
        self.transport = None

    def exec(self, code: str | bytes, timeout: float | None = 10, echo: bool = False) -> str:
        """Run code on the badge and return what it printed. An exception on
        the badge raises TransportExecError. timeout is how long the badge
        may go quiet (None: forever). echo: print its output as it comes."""
        def show(byte: bytes) -> None:
            sys.stdout.buffer.write(byte)
            sys.stdout.buffer.flush()

        out, err = self.transport.exec_raw(code, timeout=timeout, data_consumer=show if echo else None)
        if err:
            raise TransportExecError(out, err.decode(errors="replace"))
        return out.decode(errors="replace")

    def run_file(self, path: Path, timeout: float | None = None) -> str:
        return self.exec(path.read_bytes(), timeout=timeout)

    def writable_system(self) -> None:
        self.exec(RW_SYSTEM)

    def write(self, dest: str, data: bytes) -> None:
        self.exec(f"f=open({dest!r},'wb')\nw=f.write")
        for i in range(0, len(data), CHUNK):
            self.exec(f"w({data[i:i + CHUNK]!r})")
        self.exec("f.close()\ndel f, w")

    def read(self, src: str) -> bytes:
        return bytes(self.transport.fs_readfile(src, chunk_size=CHUNK))

    def no_follow(self, code: str) -> None:
        """Start code and hang up without waiting: for calls that never
        return, like a reset."""
        try:
            self.transport.exec_raw_no_follow(code)
        except TransportError:
            pass
        self.close()

    def reset(self) -> None:
        self.no_follow("import time, machine; time.sleep_ms(100); machine.reset()")

    def bootloader(self) -> None:
        self.no_follow("import time, machine; time.sleep_ms(100); machine.bootloader()")


def mpremote(*args: str, cwd: Path | None = None) -> int:
    """mpremote's command line, for the interactive parts (repl, mount)."""
    return subprocess.run([sys.executable, "-m", "mpremote", "connect", port(), *args], cwd=cwd).returncode


def reset_quietly() -> None:
    if find_port():
        try:
            Badge(soft_reset=False).reset()
        except SystemExit:
            pass


def wait_for(seconds: float, test) -> bool:
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if test():
            return True
        time.sleep(0.5)
    return False


def run_tool(name: str, *args: str) -> int:
    """Run another tool with this Python (works on Windows, where tools/<name>
    can't be started directly)."""
    return subprocess.run([sys.executable, str(ROOT / "tools" / name), *args]).returncode


def ask(question: str, default: bool = True, assume_yes: bool = False) -> bool:
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        print(f"{question} No: there's no terminal to ask in (pass --yes to do it anyway)")
        return False
    hint = "[Y/n]" if default else "[y/N]"
    answer = input(f"{question} {hint} ").strip().lower()
    return default if not answer else answer.startswith("y")
