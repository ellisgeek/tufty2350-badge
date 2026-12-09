#!/usr/bin/env python3
"""A headless badge for agents: the simulator's MicroPython core under Node,
with no browser and no page. Separate from `uv run sim` (the simulator page for
people); the two can run at the same time.

  uv run agent-sim start [path] [--fresh] [--slowdown K]
                                           (re)start on an app: a file or folder
                                           under apps/<app>/, or nothing
                                           for the menu. --fresh forgets /state.
                                           --slowdown: see SLOWDOWN below.
  uv run agent-sim screenshot [-o F] [--after MS] [--scale N]
                                           save the screen as a PNG (default
                                           .sim/agent/screen.png) and print its path
  uv run agent-sim press <btn>... [--ms N]
                                           hold buttons together for N ms (default
                                           150): a b c up down home
  uv run agent-sim hold [btn...]           hold buttons until the next hold; none = let go
  uv run agent-sim log [--all]             console output since the last `log` (or all)
  uv run agent-sim status                  app, frames, fps, held buttons, crash
  uv run agent-sim stop

The runner (tools/lib/simulator/agent-runner.mjs) keeps running in the background
between commands. It doesn't reload on save: run `start` again after an edit.
/state is kept in .sim/agent/state/ across restarts, like the badge's flash.
Instructions for agents: .claude/skills/agent-sim/SKILL.md.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from tools import ROOT, sim
from tools.lib.build import fresh_build

AGENT_DIR = ROOT / ".sim" / "agent"
STATE_DIR = AGENT_DIR / "state"
PID_FILE = AGENT_DIR / "runner.pid"
CURSOR_FILE = AGENT_DIR / "log.cursor"
RUNNER_LOG = AGENT_DIR / "runner.log"
FILES_FILE = AGENT_DIR / "files.json"  # the build, for the runner
SCREENSHOT = AGENT_DIR / "screen.png"
RUNNER = ROOT / "tools" / "lib" / "simulator" / "agent-runner.mjs"
BUTTONS = ("a", "b", "c", "up", "down", "home")
DEFAULT_PORT = 8351
# How many times slower than this machine the badge's CPU runs MicroPython: the
# runner stretches each frame's CPU time by this much. 1 = unthrottled.
# Estimated from Pystone 1.2: this core under Node on an Apple Silicon Mac does
# ~39,000 pystones/s. The Tufty runs its RP2350 at 200 MHz; published figures
# put an RP2040 at 125 MHz at ~1,300 and the RP2350 at 150 MHz ~1.9x that, so
# ~3,300 at 200 MHz, or ~4,600 with Pimoroni's interpreter speed-ups (+~39%).
# That's 8.5-12x; 10 splits it. Rendering is C (PicoVector), which may not
# scale the same way: compare an app's fps here with its fps on the badge, and
# adjust this constant if they disagree.
SLOWDOWN = 10.0


def call(path: str, port: int, method: str = "GET", timeout: float = 30) -> bytes:
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as reply:
            return reply.read()
    except urllib.error.HTTPError as err:
        detail = err.read().decode(errors="replace").strip()
        try:
            detail = json.loads(detail)["error"]
        except (ValueError, KeyError):
            pass
        sys.exit(f"agent-sim: {detail or err.reason}")
    except (urllib.error.URLError, ConnectionError):
        sys.exit("agent-sim: not running: start it with `uv run agent-sim start <app>`")


def stop(quiet: bool = False) -> None:
    try:
        pid = int(PID_FILE.read_text())
    except (FileNotFoundError, ValueError):
        if not quiet:
            print("agent-sim: not running")
        return
    try:
        os.kill(pid, signal.SIGTERM)  # the runner saves /state on its way out
        # On Windows that was already TerminateProcess, and os.kill(pid, 0)
        # would kill rather than probe, so there is nothing to wait for.
        if os.name != "nt":
            for _ in range(50):
                os.kill(pid, 0)
                time.sleep(0.05)
            os.kill(pid, signal.SIGKILL)
    except (ProcessLookupError, OSError):
        pass
    PID_FILE.unlink(missing_ok=True)
    if not quiet:
        print("agent-sim: stopped")


def start(target: str, fresh: bool, slowdown: float, port: int) -> None:
    node = shutil.which("node")
    if not node:
        sys.exit("agent-sim: needs Node.js 18.3 or later on PATH")
    site = sim.ensure_simulator()
    build = fresh_build()
    app = build.app_for(target) if target else None
    if target and not app:
        sys.exit(f"agent-sim: {target} isn't an app (apps/<app>/)")

    stop(quiet=True)
    if fresh:
        shutil.rmtree(STATE_DIR, ignore_errors=True)
    AGENT_DIR.mkdir(parents=True, exist_ok=True)
    CURSOR_FILE.write_text("0")
    FILES_FILE.write_text(json.dumps({rel: str(path) for rel, path in build.files().items()}))
    with RUNNER_LOG.open("w") as out:
        proc = subprocess.Popen(
            [node, str(RUNNER), "--sim", str(site / "simulator"), "--files", str(FILES_FILE),
             "--state", str(STATE_DIR), "--app", app or "", "--port", str(port),
             "--slowdown", str(slowdown)],
            stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True,
        )
    PID_FILE.write_text(str(proc.pid))

    # wait for the first frame (or a crash, or the runner dying)
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            sys.exit(f"agent-sim: the runner exited ({proc.returncode}); see {RUNNER_LOG}\n"
                     + RUNNER_LOG.read_text()[-2000:])
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/status", timeout=3) as reply:
                status = json.loads(reply.read())
            if status["frames"] or status["crashed"]:
                print(f"agent-sim: running {status['app']} on port {port}"
                      + (f" (crashed: {status['crashed']})" if status["crashed"] else ""))
                return
        except (OSError, ValueError):  # not listening yet, or busy mid-frame
            pass
        time.sleep(0.1)
    sys.exit(f"agent-sim: no frame after 20 s; see {RUNNER_LOG}")


def main() -> None:
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    st = sub.add_parser("start", parents=[common])
    st.add_argument("path", nargs="?", default="")
    st.add_argument("--fresh", action="store_true", help="start with an empty /state")
    st.add_argument("--slowdown", type=float, default=SLOWDOWN,
                    help=f"CPU slowdown to match the badge (default {SLOWDOWN})")
    shot = sub.add_parser("screenshot", parents=[common])
    shot.add_argument("-o", "--out", type=Path, default=SCREENSHOT)
    shot.add_argument("--after", type=int, default=0, metavar="MS", help="wait this long first")
    shot.add_argument("--scale", type=int, default=4)
    prs = sub.add_parser("press", parents=[common])
    prs.add_argument("buttons", nargs="+", choices=BUTTONS)
    prs.add_argument("--ms", type=int, default=150)
    hld = sub.add_parser("hold", parents=[common])
    hld.add_argument("buttons", nargs="*", choices=BUTTONS)
    lg = sub.add_parser("log", parents=[common])
    lg.add_argument("--all", action="store_true")
    sub.add_parser("status", parents=[common])
    sub.add_parser("stop", parents=[common])
    args = parser.parse_args()

    if args.command == "start":
        start(args.path, args.fresh, args.slowdown, args.port)
    elif args.command == "stop":
        stop()
    elif args.command == "screenshot":
        if args.after:
            time.sleep(args.after / 1000)
        image = call(f"/screenshot?scale={args.scale}", args.port)
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes(image)
        print(args.out)
    elif args.command == "press":
        query = urllib.parse.urlencode({"buttons": ",".join(args.buttons), "ms": args.ms})
        call(f"/press?{query}", args.port, "POST", timeout=args.ms / 1000 + 10)
    elif args.command == "hold":
        call("/hold?" + urllib.parse.urlencode({"buttons": ",".join(args.buttons)}), args.port, "POST")
    elif args.command == "log":
        since = 0 if args.all else int(CURSOR_FILE.read_text() or 0) if CURSOR_FILE.exists() else 0
        reply = json.loads(call(f"/log?since={since}", args.port))
        for line in reply["lines"]:
            print(line)
        CURSOR_FILE.write_text(str(reply["next"]))
    else:
        print(call("/status", args.port).decode().strip())


if __name__ == "__main__":
    main()
