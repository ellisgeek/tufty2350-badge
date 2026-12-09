"""The headless badge, for agents: `uv run sim agent ...`. The simulator's
MicroPython core under Node (agent-runner.mjs, next to this file), with no
browser and no page.

The runner keeps running in the background between commands, serving a small
control API on its port. It doesn't reload on save: start it again after an
edit. /state is kept in .sim/agent/state/ across restarts, like the badge's
flash. Instructions for agents: .claude/skills/agent-sim/SKILL.md.
"""

from __future__ import annotations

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

from tools.lib.simulator import HERE, SIM_DIR, Simulator

AGENT_DIR = SIM_DIR / "agent"
STATE_DIR = AGENT_DIR / "state"
PID_FILE = AGENT_DIR / "runner.pid"
CURSOR_FILE = AGENT_DIR / "log.cursor"
RUNNER_LOG = AGENT_DIR / "runner.log"
IMAGE_FILE = AGENT_DIR / "image.json"  # every file on the simulated badge, for the runner
SCREENSHOT = AGENT_DIR / "screen.png"
RUNNER = HERE / "agent-runner.mjs"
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
        sys.exit(f"sim agent: {detail or err.reason}")
    except (urllib.error.URLError, ConnectionError):
        sys.exit("sim agent: not running: start it with `uv run sim agent start <app>`")


def stop(quiet: bool = False) -> None:
    try:
        pid = int(PID_FILE.read_text())
    except (FileNotFoundError, ValueError):
        if not quiet:
            print("sim agent: not running")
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
        print("sim agent: stopped")


def start(target: str, fresh: bool, slowdown: float, port: int) -> None:
    node = shutil.which("node")
    if not node:
        sys.exit("sim agent: needs Node.js 18.3 or later on PATH")
    sim = Simulator.fresh()
    app = sim.app_for(target) if target else None
    if target and not app:
        sys.exit(f"sim agent: {target} isn't an app (apps/<app>/)")

    stop(quiet=True)
    if fresh:
        shutil.rmtree(STATE_DIR, ignore_errors=True)
    AGENT_DIR.mkdir(parents=True, exist_ok=True)
    CURSOR_FILE.write_text("0")
    IMAGE_FILE.write_text(json.dumps({badge_path: str(file) for badge_path, file in sim.image().items()}))
    with RUNNER_LOG.open("w") as out:
        proc = subprocess.Popen(
            [node, str(RUNNER), "--engine", str(sim.engine), "--image", str(IMAGE_FILE),
             "--program", sim.program(app), "--state", str(STATE_DIR), "--app", app or "menu", "--port", str(port),
             "--slowdown", str(slowdown)],
            stdout=out, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, start_new_session=True,
        )
    PID_FILE.write_text(str(proc.pid))

    # wait for the first frame (or a crash, or the runner dying)
    deadline = time.monotonic() + 20
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            sys.exit(f"sim agent: the runner exited ({proc.returncode}); see {RUNNER_LOG}\n"
                     + RUNNER_LOG.read_text()[-2000:])
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{port}/status", timeout=3) as reply:
                status = json.loads(reply.read())
            if status["frames"] or status["crashed"]:
                print(f"sim agent: running {status['app']} on port {port}"
                      + (f" (crashed: {status['crashed']})" if status["crashed"] else ""))
                return
        except (OSError, ValueError):  # not listening yet, or busy mid-frame
            pass
        time.sleep(0.1)
    sys.exit(f"sim agent: no frame after 20 s; see {RUNNER_LOG}")


def screenshot(out: Path, after_ms: int, scale: int, port: int) -> None:
    if after_ms:
        time.sleep(after_ms / 1000)
    image = call(f"/screenshot?scale={scale}", port)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(image)
    print(out)


def press(buttons: list[str], ms: int, port: int) -> None:
    query = urllib.parse.urlencode({"buttons": ",".join(buttons), "ms": ms})
    call(f"/press?{query}", port, "POST", timeout=ms / 1000 + 10)


def hold(buttons: list[str], port: int) -> None:
    call("/hold?" + urllib.parse.urlencode({"buttons": ",".join(buttons)}), port, "POST")


def log(everything: bool, port: int) -> None:
    since = 0 if everything else int(CURSOR_FILE.read_text() or 0) if CURSOR_FILE.exists() else 0
    reply = json.loads(call(f"/log?since={since}", port))
    for line in reply["lines"]:
        print(line)
    CURSOR_FILE.write_text(str(reply["next"]))


def status(port: int) -> None:
    print(call("/status", port).decode().strip())
