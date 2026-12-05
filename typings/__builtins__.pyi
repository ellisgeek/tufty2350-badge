"""Globals the Badgeware firmware puts into `builtins`, available to every app
without an import. Hand-written against Badgeware v3.1.1: see
modules/common/badgeware/ in https://github.com/pimoroni/tufty2350.

This file shadows the MicroPython stubs' own __builtins__.pyi, so their
MicroPython-only builtins are re-exported first.
"""

from typing import Any, Callable, Final, NoReturn, TypeVar

# `@micropython.native` / `.viper` work without an import: the compiler
# handles the name itself.
import micropython as micropython
from _mpy_shed._mpy_builtins import const as const
from _mpy_shed._mpy_builtins import ptr as ptr
from _mpy_shed._mpy_builtins import ptr8 as ptr8
from _mpy_shed._mpy_builtins import ptr16 as ptr16
from _mpy_shed._mpy_builtins import ptr32 as ptr32
from _mpy_shed._mpy_builtins import uint as uint
from badgeware import RTC, Badge, State as State, _run, _text
from machine import Pin

# everything in picovector is copied into builtins
from picovector import algorithm as algorithm
from picovector import brush as brush
from picovector import color as color
from picovector import font as font
from picovector import image as image
from picovector import mat3 as mat3
from picovector import palette as palette
from picovector import pixel_font as pixel_font
from picovector import rect as rect
from picovector import shape as shape
from picovector import spritesheet as spritesheet
from picovector import tween as tween
from picovector import vec2 as vec2
from picovector import vector_font as vector_font
from st7789 import ST7789

_N = TypeVar("_N", int, float)

# ── display and app loop (badgeware/__init__.py) ────────────────────────────
screen: image
"""The framebuffer: draw into it, and it is shown at the end of each frame.
Replaced by a new image when badge.mode() switches resolution."""

display: ST7789
"""The display driver. display.update() pushes `screen` to the panel."""

run = _run
loop: _run[Any]
"""The loop that is running right now (None outside of run())."""

def launch(path: str) -> Any:
    """Import and run an app by path, returning what its on_exit() returns."""

def reset() -> NoReturn:
    """Reset the badge (waits for HOME to be released first)."""

def fatal_error(title: str, error: str | BaseException) -> NoReturn:
    """Show an error box, wait for a button, then reset."""

# antialias and text layout constants, hoisted from image
OFF: Final[int]
X2: Final[int]
X4: Final[int]
LEFT: Final[int]
CENTER: Final[int]
RIGHT: Final[int]
TOP: Final[int]
MIDDLE: Final[int]
BOTTOM: Final[int]
CLIP: Final[int]
ELLIPSES: Final[int]

# ── badge.py ─────────────────────────────────────────────────────────────────
badge: Badge

LORES: Final[int]
"""badge.mode(): 160×120 (Tufty)."""
HIRES: Final[int]
"""badge.mode(): 320×240 (Tufty)."""
VSYNC: Final[int]
"""badge.mode(): wait for vertical sync (Tufty)."""
FAST_UPDATE: Final[int]
FULL_UPDATE: Final[int]
MEDIUM_UPDATE: Final[int]
DITHER: Final[int]

BUTTON_A: Pin
BUTTON_B: Pin
BUTTON_C: Pin
BUTTON_UP: Pin
BUTTON_DOWN: Pin
BUTTON_HOME: Pin

# ── math.py ──────────────────────────────────────────────────────────────────
def clamp(v: _N, vmin: _N, vmax: _N) -> _N:
    """v limited to the range vmin to vmax."""

def rnd(v1: int, v2: int | None = None) -> int:
    """A random int from 0 to v1, or v1 to v2 (inclusive)."""

def frnd(v1: float, v2: float | None = None) -> float:
    """A random float from 0 to v1, or v1 to v2."""

# ── text.py ──────────────────────────────────────────────────────────────────
text = _text

def add_glyph(name: str, fn: Callable[[image, list[str], bool], int | None] | None) -> None:
    """Register an inline [name] or [name:a,b] glyph renderer for screen.text().
    fn(image, params, measure) returns the advance width when measure is True,
    otherwise draws at image.cursor and returns None. Pass None to remove one."""

def add_sprite(name: str, img: image) -> None:
    """Register an image for the inline [sprite:name] text markup."""

# ── filesystem.py, memory.py, rtc.py ─────────────────────────────────────────
def file_exists(path: str) -> bool: ...
def is_dir(path: str) -> bool: ...

def free(message: str = "") -> None:
    """Print free RAM in KB (after a gc), with the change since the last call."""

rtc: RTC
