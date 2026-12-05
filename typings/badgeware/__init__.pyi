"""The Badgeware runtime (frozen into the firmware). Hand-written against
Badgeware v3.1.1: modules/common/badgeware/ in https://github.com/pimoroni/tufty2350.

Most of this is also available as globals (see typings/__builtins__.pyi); apps
only import from here for the names that are not.
"""

from typing import Any, Callable, Generic, NoReturn, TypeVar, overload

from machine import Pin
from picovector import color, image, pixel_font, vector_font
from st7789 import ST7789

_R = TypeVar("_R")

DEFAULT_FONT: pixel_font
display: ST7789

def set_brightness(value: float) -> None:
    """Display backlight, 0.0 to 1.0."""

def reset() -> NoReturn: ...
def launch(path: str) -> Any: ...
def get_exception(e: BaseException) -> str: ...
def message(title: str, msg: str, window: image | None = None) -> None:
    """Draw a message box over the screen."""
def fatal_error(title: str, error: str | BaseException) -> NoReturn: ...

class _run(Generic[_R]):
    """The app loop. run(update) calls update() every frame (clearing the screen
    before and showing it after) until it returns something other than None."""

    start: int
    duration: int | None
    """Milliseconds the loop was given, or None."""
    result: _R | None
    """What the update function returned to end the loop."""

    @overload
    def __init__(self, update: Callable[[], _R | None], /) -> None:
        """Run update() every frame until it returns something other than None."""
    @overload
    def __init__(self, *, duration: int | None = None) -> None:
        """run(duration=ms)(update): stop after `duration` milliseconds."""
    def __call__(self, update: Callable[[], _R | None], /) -> None: ...
    @property
    def ticks(self) -> int:
        """Milliseconds since this loop started."""
    @property
    def progress(self) -> float:
        """How far through `duration` the loop is, 0 to 1 (0 with no duration)."""

class Badge:
    model: str
    """"tufty", "badger" or "blinky"."""
    uid: str
    default_clear: color | None
    """Colour the screen is cleared to each frame; None to not clear it."""
    default_pen: color
    """Colour screen.pen is reset to each frame."""
    first_update: bool

    @property
    def ticks(self) -> int:
        """Milliseconds since power-on, as of the last poll()."""
    @property
    def ticks_delta(self) -> int:
        """Milliseconds between the last two polls."""
    @property
    def resolution(self) -> tuple[int, int]: ...
    def poll(self) -> None: ...
    def clear(self) -> bool: ...
    def update(self) -> bool:
        """Show the frame, then clear() and poll()."""
    @overload
    def mode(self) -> int | None: ...
    @overload
    def mode(self, mode: int) -> None:
        """Set the display mode: LORES or HIRES, optionally | VSYNC (Tufty)."""
    def battery_voltage(self) -> float: ...
    def battery_level(self) -> int:
        """Battery level estimate, 0-100."""
    def usb_connected(self) -> bool: ...
    def is_charging(self) -> bool: ...
    def disk_free(self, mountpoint: str = "/system") -> tuple[int, int, int]:
        """(total, used, free) bytes."""
    def light_level(self) -> int:
        """Raw u16 reading of the light sensor (Tufty only)."""
    @overload
    def pressed(self) -> list[Pin]: ...
    @overload
    def pressed(self, button: Pin) -> bool:
        """Did the button go down this frame?"""
    @overload
    def held(self) -> list[Pin]: ...
    @overload
    def held(self, button: Pin) -> bool:
        """Is the button down?"""
    @overload
    def released(self) -> list[Pin]: ...
    @overload
    def released(self, button: Pin) -> bool:
        """Did the button come up this frame?"""
    @overload
    def changed(self) -> list[Pin]: ...
    @overload
    def changed(self, button: Pin) -> bool: ...
    @overload
    def caselights(self) -> list[float]: ...
    @overload
    def caselights(self, level: float, /) -> list[float]: ...
    @overload
    def caselights(self, l1: float, l2: float, l3: float, l4: float, /) -> list[float]:
        """Rear LED brightness, 0-1, for all four or each one."""
    def sleep(self, duration: float | None = None) -> None:
        """Deep sleep, for `duration` seconds or until woken. Wakes as a reset."""
    def wake_reason(self) -> int:
        """One of the powman.WAKE_* constants."""
    def woken_by_button(self) -> bool: ...
    def pressed_to_wake(self, button: Pin) -> bool: ...
    def woken_by_reset(self) -> bool: ...

class RTC:
    @overload
    def datetime(self) -> tuple[int, int, int, int, int, int, int]: ...
    @overload
    def datetime(self, dt: tuple[int, ...]) -> None: ...
    def localtime_to_rtc(self) -> None: ...
    def rtc_to_localtime(self) -> None: ...
    def time_from_ntp(self) -> None: ...
    def set_timer(self, ticks: int, enable_interrupt: bool = True) -> None: ...
    def timer_elapsed(self) -> bool: ...
    def set_alarm(self, hours: int = 0, minutes: int = 0, seconds: int = 0) -> None:
        """Wake the badge after this long (from sleep)."""
    def clear_alarm(self) -> None: ...
    def alarm_status(self) -> bool: ...

class _text:
    @staticmethod
    def scroll(
        text: str,
        font_face: pixel_font | vector_font | None = None,
        font_size: float | None = None,
        target: image | None = None,
        speed: float = 25,
        gap: int | None = None,
        align: str | int = "middle",
    ) -> Callable[[], float]:
        """Returns an update function that draws `text` scrolling through `target`
        (default: screen) and returns how many times it has scrolled past."""

class State:
    """App settings saved as JSON in /state/<app>.json."""
    @staticmethod
    def load(app: str, defaults: dict[str, Any]) -> bool:
        """Load into `defaults` in place; True if a saved state was read."""
    @staticmethod
    def save(app: str, data: dict[str, Any]) -> None: ...
    @staticmethod
    def modify(app: str, data: dict[str, Any]) -> None: ...
    @staticmethod
    def delete(app: str) -> None: ...
