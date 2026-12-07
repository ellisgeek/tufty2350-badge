"""Fire look: the classic, flames licking up from the bottom of the screen
behind the card. Hold B for the next flame (fire, gas, witchfire)."""

from looks.fx import canvas, fire, lut
from looks.glass import GlassLook, blit_full

FIELD_W = 80
FIELD_H = 60

BLACK = color.rgb(0, 0, 0)


class Fire(GlassLook):
    key = "fire"
    card_alpha = 130
    PALETTES = (
        ([(0.0, BLACK), (0.25, color.rgb(120, 10, 0)), (0.5, color.rgb(230, 70, 0)),
          (0.75, color.rgb(255, 190, 30)), (1.0, color.rgb(255, 255, 220))], color.rgb(255, 140, 30)),
        ([(0.0, BLACK), (0.25, color.rgb(10, 20, 110)), (0.5, color.rgb(30, 110, 255)),
          (0.75, color.rgb(120, 220, 255)), (1.0, color.rgb(240, 255, 255))], color.rgb(90, 180, 255)),
        ([(0.0, BLACK), (0.25, color.rgb(20, 80, 10)), (0.5, color.rgb(60, 200, 40)),
          (0.75, color.rgb(200, 255, 90)), (1.0, color.rgb(250, 255, 220))], color.rgb(120, 240, 80)),
    )

    def __init__(self):
        # two extra rows at the bottom: the fuel the kernel re-lights each frame
        self.heat = bytearray(FIELD_W * (FIELD_H + 2))
        self.seed = 12345
        self.lut = lut([(0.0, BLACK), (1.0, BLACK)], 2)
        super().__init__()

    def use_palette(self, palette):
        stops, self.accent = palette
        self.lut = lut(stops, 256)

    def draw_background(self):
        pixels, img = canvas(FIELD_W, FIELD_H)
        self.seed = fire(self.heat, pixels, FIELD_W, FIELD_H, self.lut, self.seed)
        blit_full(img)
