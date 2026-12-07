"""Per-pixel effects: the inner loops that are too slow in plain Python.

On the badge they're compiled with @micropython.viper into machine code
(about 10x faster). The firmware has viper even though
hasattr(micropython, "viper") says it doesn't; the agent simulator's
WebAssembly MicroPython really doesn't, and a viper function there is a
SyntaxError. So the kernels live twice, with the same signatures: fx/viper.py
for speed, fx/python.py so the simulator can still show the picture.

Every kernel writes 32-bit pixels (color.p words) into a buffer an image
wraps: image(w, h, buffer).
"""

import math
from array import array

try:
    from looks.fx.viper import BIAS, caustics, dots, fire, metaballs, plasma, voxel
    COMPILED = True
except Exception as error:  # noqa: BLE001  (SyntaxError without viper; anything a kernel trips on)
    print("fx: viper kernels unavailable, using plain Python:", repr(error))
    from looks.fx.python import BIAS, caustics, dots, fire, metaballs, plasma, voxel
    COMPILED = False

__all__ = ["BIAS", "COMPILED", "SINE", "canvas", "caustics", "dots", "fire", "lut", "metaballs", "plasma", "voxel"]

# One turn of a sine wave in 256 steps, 0-254 (127 is zero), for kernels
# that sum waves with table lookups instead of math.sin.
SINE = array("I", [127 + round(127 * math.sin(i * math.pi / 128)) for i in range(256)])

_canvases: "dict[tuple[int, int], tuple[array, image]]" = {}


def canvas(w: int, h: int) -> "tuple[array, image]":
    """A w x h pixel buffer for a kernel to fill, and an image wrapping it to
    blit. Shared by every look that asks for the same size: only one look
    draws at a time, and the badge keeps every look it has shown, so a buffer
    each would add up."""
    key = (w, h)
    if key not in _canvases:
        pixels = array("I", [0] * (w * h))
        _canvases[key] = (pixels, image(w, h, pixels))
    return _canvases[key]


def lut(stops, size: int, cycle: bool = False) -> array:
    """size colours (as kernel words) graded through stops, a list of
    (position 0-1, color). cycle: the last stop blends back into the first,
    for luts that rotate."""
    if cycle:
        stops = list(stops) + [(1.0, stops[0][1])]
    words = []
    for i in range(size):
        t = i / (size - 1 if not cycle else size)
        k = 0
        while k < len(stops) - 2 and t > stops[k + 1][0]:
            k += 1
        (t0, c0), (t1, c1) = stops[k], stops[k + 1]
        f = 0 if t1 == t0 else min(1.0, max(0.0, (t - t0) / (t1 - t0)))
        words.append(c0.mix(c1, int(f * 255)).p)
    return array("I", words)
