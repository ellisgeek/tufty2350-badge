"""Sleep and wake (modules/c/powman in https://github.com/pimoroni/tufty2350)."""

from typing import Final

from machine import Pin

WAKE_BUTTON_A: Final[int]
WAKE_BUTTON_B: Final[int]
WAKE_BUTTON_C: Final[int]
WAKE_BUTTON_UP: Final[int]
WAKE_BUTTON_DOWN: Final[int]
WAKE_DOUBLETAP: Final[int]
WAKE_USER_SW: Final[int]
WAKE_VBUS_DETECT: Final[int]
WAKE_RTC: Final[int]
WAKE_ALARM: Final[int]
WAKE_RESET: Final[int]
WAKE_WATCHDOG: Final[int]
WAKE_UNKNOWN: Final[int]

def sleep(timeout: float = ..., /) -> None:
    """Deep sleep until woken, or for `timeout` seconds."""
def goto_dormant_for(seconds: float, /) -> None: ...
def goto_dormant_until(time: tuple[int, ...], /) -> None:
    """Sleep until a time.localtime()-style tuple."""
def get_wake_reason() -> int: ...
def get_wake_buttons() -> tuple[Pin, ...]:
    """The buttons held as the badge woke."""
def shipping_mode() -> None: ...
def reset_into_msc() -> None:
    """Reboot into USB mass-storage mode."""
