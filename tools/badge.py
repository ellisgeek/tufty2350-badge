#!/usr/bin/env python3
"""Dev helper for the Pimoroni Tufty 2350 (Badgeware), over USB serial.

/system on the badge is a FAT volume that MicroPython mounts read-only. deploy,
pull and clean plan and apply their changes with tools/badgesync.py, which
remounts it read-write for the session and copies only files whose hashes
differ (docs/adr/0003, 0006).
No USB disk mode and no mounted drive, so this works the same on macOS,
Linux and Windows.

system/ mirrors /system on the badge. It isn't in git: tools/assemble builds it
from the upstream firmware (upstream/tufty2350) with our apps/ linked in, and
deploy and run rebuild it first.

  tools/badge deploy [--delete] [--dry-run]
                                 copy what changed in system/ to the badge, then reset
                                 it. --delete also removes files the repo doesn't have.
                                 --dry-run: print the sync plan and change nothing
  tools/badge pull [--delete] [--force] [--dry-run]
                                 copy what changed on the badge into system/: changes to
                                 our apps land in apps/ (refuses to overwrite local
                                 changes git can't restore without --force); changes to
                                 stock files are lost on the next assemble
  tools/badge run [--debug] <app|path>
                                 run an app straight from system/ (no copy), with its
                                 output here. --debug: on a crash, open a REPL with the
                                 app's module as `app` instead of resetting
  tools/badge clean [--dry-run]  remove junk (._*, .DS_Store, .Trashes...) that disk
                                 mode left on the badge; deploy does this too
  tools/badge disk               switch the badge to USB disk mode, for copying files by
                                 hand. Eject the drive to reboot it
  tools/badge info               firmware, storage, memory, battery, clock, settings and
                                 Wi-Fi state (read-only; badge resets after)
  tools/badge repl               attach to the badge's REPL / console output
  tools/badge reset              hard-reset the badge
  tools/badge shutdown [--ship]  power the badge off: A, B, C, Up or Down wakes it.
                                 --ship: shipping mode, only the reset button wakes it

Run it as `uv run badge <command>` (on macOS and Linux, tools/badge works too).
Env: BADGE_PORT (default: the first USB serial device that looks like a badge)
"""

import sys

from tools import ROOT, SYSTEM, badgelink
from tools.assemble import assemble
from tools.badgelink import Badge, TransportError
from tools.badgesync import BadgeTree, BuildTree, ConflictError, SyncError, SyncPlan, Tree, apply, clean_plan, plan

ON_BADGE = ROOT / "tools" / "on-badge"


def options(args: list[str], allowed: set[str]) -> set[str]:
    for arg in args:
        if arg not in allowed:
            sys.exit(f"unknown option: {arg} (allowed: {', '.join(sorted(allowed))})")
    return set(args)


def show_progress(action: str, rel: str, n: int, total: int) -> None:
    print(f"[{n}/{total}] {action} {rel}")


def carry_out(p: SyncPlan, source: Tree, target: Tree, *, dry_run: bool, force: bool = False,
              nothing: str) -> None:
    """Print a plan (dry run) or apply it, reporting conflicts and failures."""
    if dry_run:
        print("\n".join(p.describe()) or nothing)
        return
    if p.empty:
        print(f"==> {nothing}")
        return
    try:
        apply(p, source, target, force=force, progress=show_progress)
    except ConflictError as e:
        print("!! these files have local changes git can't give back, and differ on the badge:", file=sys.stderr)
        for rel in e.paths:
            print(f"     {rel}", file=sys.stderr)
        sys.exit("   commit or stash them first, or re-run with --force to overwrite")
    except SyncError as e:
        print(f"!! {e}", file=sys.stderr)
        print(f"   done: {len(e.done)} steps. Not done:", file=sys.stderr)
        for step in e.left:
            print(f"     {step}", file=sys.stderr)
        sys.exit("   run it again to finish: it only does what is still left")
    counts = [(len(p.copy), "copied {}"), (len(p.delete), "deleted {}"), (len(p.mkdir), "made {} folders")]
    print("==> " + ", ".join(text.format(n) for n, text in counts if n))


def cmd_deploy(args: list[str]) -> None:
    opts = options(args, {"--delete", "--dry-run"})
    assemble(quiet=True)
    build = BuildTree(SYSTEM, ROOT)
    with BadgeTree.open() as badge:
        print("==> comparing the build with the badge's /system")
        p = plan(build, badge, delete_extra="--delete" in opts, remove_junk=True)
        carry_out(p, build, badge, dry_run="--dry-run" in opts, nothing="the badge already matches the build")
        print("==> resetting badge")


def cmd_pull(args: list[str]) -> None:
    opts = options(args, {"--delete", "--force", "--dry-run"})
    assemble(quiet=True)
    build = BuildTree(SYSTEM, ROOT)
    with BadgeTree.open() as badge:
        print("==> comparing the badge's /system with the build")
        p = plan(badge, build, delete_extra="--delete" in opts)
        carry_out(p, badge, build, dry_run="--dry-run" in opts, force="--force" in opts,
                  nothing="the build already matches the badge")
    if not p.empty and "--dry-run" not in opts:
        print("==> review with: git status / git diff")


def cmd_clean(args: list[str]) -> None:
    opts = options(args, {"--dry-run"})
    with BadgeTree.open() as badge:
        carry_out(clean_plan(badge), badge, badge, dry_run="--dry-run" in opts, nothing="no junk on the badge")


def cmd_run(args: list[str]) -> None:
    debug = bool(args) and args[0] == "--debug"
    if debug:
        args = args[1:]
    if not args:
        sys.exit("usage: badge run [--debug] <app name | path inside apps/<name>/ or system/apps/<name>/>")
    assemble(quiet=True)
    # Accept an app name, or any path inside apps/<name>/ or system/apps/<name>/
    # (handy from VS Code).
    target = args[0].replace("\\", "/")
    root = ROOT.as_posix() + "/"
    if target.startswith(root):
        target = target[len(root):]
    target = target.removeprefix("system/")
    app = target.split("/")[1] if target.startswith("apps/") else target
    if not app or not (SYSTEM / "apps" / app).is_dir():
        sys.exit(f"no such app: system/apps/{app}")

    setup = f"""
import os, sys
os.chdir('/remote/apps/{app}')
sys.path.insert(0, '/remote/apps/{app}')
"""
    try:
        if not debug:
            print(f"==> running apps/{app} from system/ (Ctrl-C to stop, badge resets after)")
            badgelink.mpremote("mount", ".", "exec", setup + f"launch('/remote/apps/{app}')\n", cwd=SYSTEM)
            return
        # The firmware's fatal_error() shows the error on screen, waits for a
        # button and resets, which loses the app's state. Swap it for one that
        # prints the traceback and keeps the app's module (launch() unloads it
        # on the way out).
        print(f"==> debugging apps/{app} from system/ (Ctrl-C stops the app; on a crash you get a REPL)")
        badgelink.mpremote("mount", ".", "exec", setup + f"""
import builtins, badgeware

class _Crashed(BaseException):
    pass

def _post_mortem(title, error):
    print('- ERROR: ' + title)
    if isinstance(error, BaseException):
        sys.print_exception(error)
    else:
        print(error)
    builtins.app = sys.modules.get('/remote/apps/{app}')
    raise _Crashed()

badgeware.fatal_error = builtins.fatal_error = _post_mortem
try:
    launch('/remote/apps/{app}')
    print('==> the app exited')
except _Crashed:
    print('==> post-mortem REPL: the crashed app is loaded as app (try dir(app)); Ctrl-] to quit')
""", "repl", cwd=SYSTEM)
    except KeyboardInterrupt:
        pass
    finally:
        print("\n==> resetting badge")
        badgelink.reset_quietly()


def cmd_info() -> None:
    with Badge() as badge:
        try:
            badge.exec((ON_BADGE / "info.py").read_bytes(), timeout=None, echo=True)
        finally:
            badge.reset()


# The same two power-offs as holding the reset button until the case lights
# fade (with Up and Down held for shipping mode); see handle_long_press() in the
# firmware's modules/c/powman/powman.c. The call never returns: the badge drops
# off USB, so don't wait for its output. Plugging USB in doesn't wake it.
def cmd_shutdown(args: list[str]) -> None:
    call, wake = "powman.sleep()", "press A, B, C, Up or Down to wake it"
    if args == ["--ship"]:
        call, wake = "powman.shipping_mode()", "press the reset button to wake it"
    elif args:
        sys.exit("usage: tools/badge shutdown [--ship]")
    if not badgelink.find_port():
        sys.exit(f"no badge on USB: it may already be off ({wake}), or unplugged")
    Badge(soft_reset=False).no_follow(f"import powman; {call}")
    print(f"==> badge powered off ({wake})")


def cmd_disk() -> None:
    # _msc never returns: it serves the flash as a USB drive until the host ejects it.
    Badge(soft_reset=False).no_follow("import _msc")
    print("==> the badge is now a USB drive (TUFTY). Eject it from your computer to reboot the badge.")


def main() -> None:
    command, args = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("", [])
    try:
        commands = {
            "deploy": lambda: cmd_deploy(args),
            "pull": lambda: cmd_pull(args),
            "run": lambda: cmd_run(args),
            "clean": lambda: cmd_clean(args),
            "disk": cmd_disk,
            "info": cmd_info,
            "repl": lambda: sys.exit(badgelink.mpremote("repl")),
            "reset": lambda: Badge(soft_reset=False).reset(),
            "shutdown": lambda: cmd_shutdown(args),
        }
        if command not in commands:
            print(__doc__.split("\n\n", 3)[3].strip("\n"))
            sys.exit(1)
        commands[command]()
    except TransportError as e:
        sys.exit(f"lost the badge: {e}")
    except KeyboardInterrupt:
        sys.exit(130)


if __name__ == "__main__":
    main()
