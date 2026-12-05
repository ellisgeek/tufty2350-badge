"""Tufty's display driver (modules/c/st7789 in https://github.com/pimoroni/tufty2350).
Apps reach it as the global `display`."""

class ST7789:
    WIDTH: int
    HEIGHT: int
    def __init__(self) -> None: ...
    def update(self) -> None:
        """Push `screen` to the panel."""
    def fullres(self, enabled: bool, /) -> None:
        """320×240 if True, otherwise 160×120 (pixel-doubled)."""
    def backlight(self, brightness: float, /) -> None:
        """0.0 to 1.0."""
    def command(self, reg: int, data: tuple[int, ...] | None, /) -> None: ...
    def set_max_pio_clock(self, hz: int, /) -> None: ...
    def set_vsync(self, enabled: bool, /) -> None: ...
    def set_framerate(self, fps: int, /) -> None: ...
    def __buffer__(self, flags: int, /) -> memoryview:
        """The framebuffer (`screen` wraps it)."""
