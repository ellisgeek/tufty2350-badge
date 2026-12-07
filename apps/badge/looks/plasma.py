"""Plasma look: the demoscene's oldest friend. Sine waves summed per pixel
and run through a colour table that rotates, so colour flows through the
shapes as they slowly morph. Hold B for the next palette."""

from looks.fx import SINE, canvas, lut, plasma
from looks.glass import GlassLook, blit_full

FIELD_W = 80
FIELD_H = 60

# (stops for a 256-colour lut that cycles, accent for the card's edge)
AMIGA = color.rgb(255, 90, 200)
COPPER = color.rgb(255, 170, 70)
ACID = color.rgb(120, 255, 120)


class Plasma(GlassLook):
    key = "plasma"
    PALETTES = (
        ([(0.0, color.rgb(10, 10, 80)), (0.25, color.rgb(120, 30, 170)), (0.5, AMIGA),
          (0.75, color.rgb(255, 200, 90))], AMIGA),
        ([(0.0, color.rgb(20, 6, 2)), (0.3, color.rgb(130, 50, 20)), (0.55, COPPER),
          (0.8, color.rgb(255, 240, 190))], COPPER),
        ([(0.0, color.rgb(5, 30, 20)), (0.3, color.rgb(20, 160, 120)), (0.55, ACID),
          (0.8, color.rgb(130, 40, 200))], ACID),
    )

    def __init__(self):
        self.lut = lut([(0.0, color.rgb(0, 0, 0)), (1.0, color.rgb(0, 0, 0))], 2)
        super().__init__()

    def use_palette(self, palette):
        stops, self.accent = palette
        self.lut = lut(stops, 256, cycle=True)

    def draw_background(self):
        t = badge.ticks
        pixels, img = canvas(FIELD_W, FIELD_H)
        plasma(pixels, FIELD_W, FIELD_H, SINE, self.lut, t // 23, t // 31, -(t // 19), t // 12)
        blit_full(img)
