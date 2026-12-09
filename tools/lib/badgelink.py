"""Talking to the badge over USB serial, with mpremote's own Python code
(its SerialTransport) rather than its command line. Used by
tools/lib/badge.py, tools/lib/badgesync.py and the badge command, and the
same on macOS, Linux and Windows: nothing here looks for a mounted drive.
Which port is the badge's is tools/lib/badge.py's business.

Not a command: the tools import it. mpremote and pyserial live in the
project's venv, which `uv run` uses.
"""

import subprocess
import sys
from pathlib import Path

from tools.lib.badge import find_port
from tools.lib.badge import port as badge_port

try:
    from mpremote.transport import TransportError, TransportExecError
    from mpremote.transport_serial import SerialTransport
except ImportError:
    sys.exit("mpremote isn't installed: run `uv sync` (uv run setup does it for you)")

__all__ = ["TransportError", "TransportExecError"]

class SerialConnection:
    """One serial connection to the badge, in the raw REPL.

        with SerialConnection() as b:
            print(b.exec("print(1)"))

    Opening it interrupts whatever the badge was running and soft-resets it
    (pass soft_reset=False to skip that). port: the badge's serial port, if
    the caller already knows it (tools/lib/badge.py finds it otherwise).
    """

    def __init__(self, soft_reset: bool = True, port: str | None = None):
        try:
            self.transport = SerialTransport(port or badge_port(), baudrate=115200)
            self.transport.enter_raw_repl(soft_reset=soft_reset)
        except TransportError as e:
            sys.exit(f"couldn't talk to the badge: {e}")

    def __enter__(self) -> "SerialConnection":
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

    def no_follow(self, code: str) -> None:
        """Start code and hang up without waiting: for calls that never
        return, like a reset."""
        try:
            self.transport.exec_raw_no_follow(code)
        except TransportError:
            pass
        self.close()

    def reset(self) -> None:
        self.no_follow(_BUILTINS_ONLY + "time.sleep_ms(100); machine.reset()")

    def bootloader(self) -> None:
        self.no_follow(_BUILTINS_ONLY + "time.sleep_ms(100); machine.bootloader()")


# After `badge run`, the badge can still have the host's folder mounted at
# /remote, and still be in it, when mpremote has gone. A file there may stand in
# for time or machine, so a plain import asks the host for one and waits forever.
# Emptying sys.path first leaves only the built-ins to import.
_BUILTINS_ONLY = ("import sys\nsys.path.clear()\n"
                  "for m in ('time', 'machine'): sys.modules.pop(m, None)\n"
                  "import time, machine\n")


def mpremote(*args: str, cwd: Path | None = None) -> int:
    """mpremote's command line, for the interactive parts (repl, mount)."""
    return subprocess.run([sys.executable, "-m", "mpremote", "connect", badge_port(), *args], cwd=cwd).returncode


def reset_quietly() -> None:
    if find_port():
        try:
            SerialConnection(soft_reset=False).reset()
        except SystemExit as e:
            print(f"!! {e}: the badge may not have reset; press its reset button", file=sys.stderr)


def ask(question: str, default: bool = True, assume_yes: bool = False) -> bool:
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        print(f"{question} No: there's no terminal to ask in (pass --yes to do it anyway)")
        return False
    hint = "[Y/n]" if default else "[y/N]"
    answer = input(f"{question} {hint} ").strip().lower()
    return default if not answer else answer.startswith("y")
