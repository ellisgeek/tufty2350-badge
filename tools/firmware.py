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
import shutil
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

from tools import ROOT, settings
from tools.badgelink import ask
from tools.board import Board, BoardError, Firmware

CACHE = ROOT / ".firmware"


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


def matches(firmware: Firmware, image: Path) -> bool:
    """The MicroPython version string is compiled into the image, with the
    build's git tag and date, so an exact match means the same build."""
    return firmware.version.encode() in uf2_payload(image.read_bytes())


def flash(wipe: bool = False, force: bool = False, yes: bool = False) -> None:
    tag = pinned_tag()
    board = Board.find() or Board.waiting_in_bootsel()
    if board is None:
        sys.exit("no badge found: plug it in with a data cable, or put it in BOOTSEL mode "
                 "(hold BOOT, tap RESET)")
    running = board.firmware() if board.port else None

    if running and not running.has_system and not wipe:
        print("==> the badge has no /system (another firmware layout, like v4), so this flashes\n"
              "    the -with-filesystem image, which puts the stock /system back")
        wipe = True
    image = download(tag, wipe)

    if running and not force and matches(running, image):
        print(f"==> the badge already runs {tag}")
        return
    if running:
        print(f"    badge:  {running.version}")
    print(f"    flash:  {image.name}" + ("  (resets /system to the stock apps)" if wipe else ""))
    if not ask(f"Flash {tag} onto the badge?", assume_yes=yes):
        sys.exit("not flashing")

    after = board.flash(image)
    if not matches(after, image):
        sys.exit(f"the badge restarted, but doesn't report {tag}: {after.version}")
    print(f"==> the badge runs {tag}")


def status() -> None:
    tag = pinned_tag()
    board = Board.find()
    if board is None:
        sys.exit(f"pinned: {tag}. No badge on USB to compare with.")
    running = board.firmware()
    image = download(tag, False)
    print(f"pinned: {tag}")
    print(f"badge:  {running.version}" + ("" if running.has_system else "  (no /system)"))
    if matches(running, image):
        print(f"==> the badge runs {tag}")
    else:
        print("==> the badge runs something else: tools/firmware flash")
        sys.exit(1)


def main() -> None:
    command, args = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("", [])
    try:
        commands = {
            "": status,
            "flash": lambda: flash("--wipe" in args, "--force" in args, "--yes" in args),
            "download": lambda: print(download(pinned_tag(), "--wipe" in args)),
        }
        if command not in commands:
            print(__doc__.split("\n\n", 1)[1].strip("\n"))
            sys.exit(1)
        commands[command]()
    except BoardError as e:
        sys.exit(str(e))
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
