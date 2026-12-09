#!/usr/bin/env python3
"""Set up this repo on a new machine, then put a badge on the right firmware
and deploy to it. Safe to run again: each step skips what's already done.

  uv run setup             set up this machine, then the badge if one is plugged in
  uv run setup --badge     only the badge: firmware, then deploy
  uv run setup --no-badge  only this machine
  uv run setup --wipe      flash the -with-filesystem image (resets /system to stock)
  uv run setup --yes       don't ask; take the defaults

Run it with uv, which first makes the venv (and brings a Python if this
machine has none):
  uv run setup

Needs git and uv. See docs/new-badge.md.
"""

import getpass
import re
import shutil
import subprocess
import sys

from tools import ROOT

SECRETS = ROOT / "secrets.py"
SECRETS_TEMPLATE = ROOT / "upstream" / "tufty2350" / "firmware" / "secrets.py"
REGIONS = ("us", "cuba", "eu", "moldova", "lebanon", "egypt", "chile", "australia", "nz")

ARGS = set(sys.argv[1:])
YES = "--yes" in ARGS
INTERACTIVE = sys.stdin.isatty() and not YES


def step(text: str) -> None:
    print(f"\n==> {text}", flush=True)


def run(*cmd: str) -> None:
    if subprocess.run(cmd, cwd=ROOT).returncode:
        sys.exit(f"setup: `{' '.join(cmd)}` failed")


def tool(name: str, *args: str) -> int:
    """Run another tool in its own process, with this (the venv's) Python."""
    return subprocess.run([sys.executable, "-m", f"tools.{name}", *args], cwd=ROOT).returncode


def ask(question: str, default: str = "") -> str:
    if not INTERACTIVE:
        return default
    hint = f" [{default}]" if default else ""
    return input(f"{question}{hint}: ").strip() or default


def confirm(question: str) -> bool:
    if YES:
        return True
    if not sys.stdin.isatty():
        print(f"{question} No: there's no terminal to ask in (pass --yes to do it anyway)")
        return False
    return input(f"{question} [Y/n] ").strip().lower() in ("", "y", "yes")


def need(program: str, how: str) -> None:
    if not shutil.which(program):
        sys.exit(f"setup: {program} isn't installed. {how}")


def write_secrets() -> None:
    """secrets.py from the stock template, with your Wi-Fi details filled in."""
    if SECRETS.exists():
        print("secrets.py exists; leaving it alone")
        return
    print("The clock and ISS tracker need Wi-Fi. Leave the network name empty to skip;\n"
          "you can edit secrets.py later. It is gitignored and copied to the badge.")
    values = {"WIFI_SSID": ask("Wi-Fi network name")}
    if values["WIFI_SSID"]:
        values["WIFI_PASSWORD"] = getpass.getpass("Wi-Fi password: ") if INTERACTIVE else ""
    while (region := ask(f"Wi-Fi region ({', '.join(REGIONS)})", "eu").lower()) not in REGIONS:
        print(f"  one of: {', '.join(REGIONS)}")
    values["REGION"] = region
    while True:
        timezone = ask("Hours from GMT (e.g. 0, 1, -7, 5.5)", "0")
        if re.fullmatch(r"[+-]?\d+(\.\d+)?", timezone):
            break
        print("  a number of hours, please")
    values["TIMEZONE"] = float(timezone) if "." in timezone else int(timezone)

    text = SECRETS_TEMPLATE.read_text()
    for name, value in values.items():
        text = re.sub(rf"^{name} = [^#\n]*?(\s*#.*)?$", lambda m, n=name, v=value: f"{n} = {v!r}{m[1] or ''}",
                      text, count=1, flags=re.M)
    SECRETS.write_text(text)
    print("wrote secrets.py")


def setup_machine() -> None:
    if sys.version_info < (3, 11):
        sys.exit("setup: needs Python 3.11 or later. Run it as `uv run setup`.")
    need("git", "Get it from https://git-scm.com/downloads.")
    need("uv", "Get it from https://docs.astral.sh/uv/getting-started/installation/.")

    step("fetching Pimoroni's firmware files (upstream/tufty2350)")
    run("git", "submodule", "update", "--init")

    step("installing the dev tools into .venv (ruff, ty, pytest, mpremote, MicroPython stubs)")
    run("uv", "sync")
    run("uv", "run", "--quiet", "stubs", "typeshed")

    step("Wi-Fi details (secrets.py)")
    write_secrets()

    if not (ROOT / "apps" / "badge" / "identities.py").exists():
        step("your badge's identity")
        print("The badge app shows the example people in apps/badge/identities_example.py.\n"
              "To make it yours, copy that file to apps/badge/identities.py (gitignored) and edit it.")

    step("building system/ (what goes on the badge)")
    if tool("build"):
        sys.exit("setup: assemble failed")


def setup_badge() -> None:
    # Imported here: mpremote and pyserial are only in the venv after uv sync.
    from tools import firmware
    from tools.lib.badge import Badge, BadgeError

    step("looking for a badge on USB")
    try:
        badge = Badge.find()
    except BadgeError as e:
        sys.exit(f"setup: {e}")
    while not badge:
        if not INTERACTIVE:
            print("No badge found. Plug it in and run: uv run setup --badge")
            return
        answer = input("No badge found. Plug it in with a data cable and press Enter (or type s to skip): ")
        if answer.strip().lower().startswith("s"):
            print("Skipped. When the badge is plugged in, run: uv run setup --badge")
            return
        badge = Badge.find()
    print(f"found it at {badge.device}")

    step("firmware")
    try:
        firmware.flash(wipe="--wipe" in ARGS, yes=YES)
    except BadgeError as e:
        sys.exit(f"setup: {e}")

    step("deploying this repo's /system to the badge")
    print("This makes the badge's /system match system/: files the repo doesn't have are\n"
          "removed. App settings in /state are kept.")
    if not confirm("Deploy?"):
        print("Skipped. Later: uv run badge deploy --delete")
        return
    if tool("badge", "deploy", "--delete"):
        sys.exit("setup: deploy failed; see above")

    step("checking the badge")
    tool("badge", "info")
    print("\nDone. The badge is on the pinned firmware with this repo's apps.")


def main() -> None:
    unknown = ARGS - {"--badge", "--no-badge", "--wipe", "--yes"}
    if unknown or {"--badge", "--no-badge"} <= ARGS:
        print(__doc__.split("\n\n", 1)[1].strip("\n"))
        sys.exit(1)
    try:
        if "--badge" not in ARGS:
            setup_machine()
        if "--no-badge" not in ARGS:
            setup_badge()
        else:
            print("\nThis machine is set up. To set up a badge: uv run setup --badge")
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
