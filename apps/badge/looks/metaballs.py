"""Metaballs look: glowing blobs that drift, swell into each other and split,
banded inside with colours that flow inward, behind a dark glass card.
Hold B for the next palette.

The field is worked out per pixel at a quarter of the screen (80 x 60) by a
viper kernel (looks/fx), then scaled up 2x. On the badge that's around 15 ms
a frame; in the agent simulator, without viper, it's much slower but looks
the same."""

import math
from array import array

from looks.fx import canvas, metaballs
from looks.glass import GlassLook, blit_full

FIELD_W = 80
FIELD_H = 60
BAND_MS = 60        # the inside bands move one step this often

# Each ball: radius in field pixels, then x and y as (amplitude, speed,
# phase) for a sine path around the middle. Speeds are radians a second.
BALLS = (
    (9, (30, 0.53, 0.0), (19, 0.71, 1.0)),
    (8, (28, 0.37, 2.0), (21, 0.49, 0.3)),
    (11, (24, 0.29, 4.1), (16, 0.61, 2.2)),
    (7, (33, 0.67, 1.3), (22, 0.31, 4.0)),
    (10, (20, 0.43, 5.2), (18, 0.83, 3.1)),
)


def build_lut(background, glow, ramp):
    """The kernel's 128 colours: 64 of glow outside a ball (mostly
    background, rising fast near the edge), then 64 that cycle through the
    ramp's three colours and back, so the bands repeat seamlessly."""
    words = []
    for i in range(64):
        t = (i / 63) ** 3
        words.append(background.mix(glow, int(t * 255)).p)
    stops = (ramp[0], ramp[1], ramp[2], ramp[0])
    for i in range(64):
        segment = i * 3 / 64
        step = int(segment)
        words.append(stops[step].mix(stops[step + 1], int((segment - step) * 255)).p)
    return array("I", words)


class Metaballs(GlassLook):
    key = "metaballs"

    # (background, glow at the edge, then three colours the inside cycles through)
    PALETTES = (
        (color.rgb(8, 4, 24), color.rgb(120, 30, 140),
         (color.rgb(255, 60, 150), color.rgb(255, 150, 40), color.rgb(255, 235, 150))),
        (color.rgb(2, 8, 22), color.rgb(20, 80, 140),
         (color.rgb(40, 160, 255), color.rgb(150, 240, 255), color.rgb(240, 250, 255))),
        (color.rgb(4, 14, 6), color.rgb(30, 110, 40),
         (color.rgb(80, 255, 90), color.rgb(230, 255, 60), color.rgb(40, 200, 160))),
    )

    def __init__(self):
        self.balls = array("i", [0] * (len(BALLS) * 3))
        self.lut = array("I")
        super().__init__()

    def use_palette(self, palette):
        background, glow, ramp = palette
        self.lut = build_lut(background, glow, ramp)
        self.accent = ramp[1]

    def draw_background(self):
        seconds = badge.ticks / 1000
        balls = self.balls
        # quarter-pixel units: the kernel works in them so the balls glide
        for index, (radius, (ax, sx, px), (ay, sy, py)) in enumerate(BALLS):
            balls[index * 3] = int((FIELD_W / 2 + ax * math.sin(seconds * sx + px)) * 4)
            balls[index * 3 + 1] = int((FIELD_H / 2 + ay * math.sin(seconds * sy + py)) * 4)
            balls[index * 3 + 2] = (radius * 4) ** 2
        pixels, img = canvas(FIELD_W, FIELD_H)
        metaballs(pixels, FIELD_W, FIELD_H, balls, len(BALLS), self.lut,
                  -(badge.ticks // BAND_MS))
        blit_full(img)
