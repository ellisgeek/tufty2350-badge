"""Caustics look: sunlight through rippling water, the bright web of light
that dances on a pool floor. Full resolution so the lines stay sharp. Hold
B for the next water (pool, shallows, night swim)."""

from looks.fx import SINE, canvas, caustics, lut
from looks.glass import GlassLook, blit_full


class Caustics(GlassLook):
    key = "caustics"
    # (brightest line, the water just off a line, the water far from any)
    PALETTES = (
        (color.rgb(230, 255, 255), color.rgb(20, 140, 190), color.rgb(0, 70, 120)),
        (color.rgb(255, 250, 215), color.rgb(70, 175, 160), color.rgb(25, 110, 120)),
        (color.rgb(150, 200, 255), color.rgb(10, 40, 100), color.rgb(2, 10, 40)),
    )

    def __init__(self):
        self.lut = lut([(0.0, color.rgb(0, 0, 0)), (1.0, color.rgb(0, 0, 0))], 2)
        super().__init__()

    def use_palette(self, palette):
        line, near, far = palette
        # a sharp falloff from the line, then a slow fade into deep water
        self.lut = lut([(0.0, line), (0.06, line.mix(near, 140)), (0.2, near), (1.0, far)], 128)
        self.accent = line

    def draw_background(self):
        t = badge.ticks
        w, h = screen.width, screen.height
        pixels, img = canvas(w, h)
        caustics(pixels, w, h, SINE, self.lut, t // 45, t // 60, t // 38)
        blit_full(img)
