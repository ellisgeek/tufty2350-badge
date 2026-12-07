"""Voxel look: flying low over hills, lakes and snowy peaks, Comanche-style,
behind the card. Hold B to switch between day and dusk.

The landscape is a 128 x 128 height map that wraps, made once from sine
waves (a fraction of a second on the badge, the first time the look is
shown). Each frame a viper kernel marches a ray per screen column across it.
"""

import math
from array import array

from looks.fx import SINE, canvas, voxel
from looks.glass import GlassLook, blit_full

MAP = 128
STEPS = 90          # how far each ray marches, in map cells
PROJ = 8            # projection scale: screen pixels per height unit at a distance of 1
HORIZON = 46        # screen row of the horizon
FOV = 1.1           # radians across the screen
SPEED = 7.0         # cells a second
CLEARANCE = 38      # the camera's height above the ground under it
FOG_BANDS = 8
WATER = 62          # height of the lakes' surface

# Sine terms for the height map: (cycles across x, cycles across y, height).
# Whole numbers of cycles, so the map tiles.
TERMS = ((1, 0, 34), (0, 1, 30), (1, 1, 22), (2, -1, 16), (3, 2, 10), (5, 1, 6), (4, -5, 5), (7, 6, 3))

# Terrain by height: (top of the band, colour)
BANDS = (
    (WATER, color.rgb(30, 80, 150)),
    (WATER + 6, color.rgb(200, 185, 120)),
    (95, color.rgb(80, 150, 60)),
    (125, color.rgb(40, 105, 45)),
    (150, color.rgb(110, 100, 90)),
    (192, color.rgb(80, 75, 72)),
    (256, color.rgb(240, 245, 250)),
)
SHADES = (70, 85, 100, 115)     # lightness for a slope facing away from the light ... towards it

# (zenith, haze at the horizon, light tint over the terrain, card accent)
PALETTES = (
    (color.rgb(40, 100, 200), color.rgb(190, 215, 240), None, color.rgb(255, 255, 255)),
    (color.rgb(40, 20, 80), color.rgb(250, 140, 90), color.rgb(255, 110, 60), color.rgb(255, 170, 110)),
)


def make_map():
    """Heights (bytes, lakes flattened to WATER) and each cell's colour index:
    band * len(SHADES) + shade, lit from the north-west."""
    raw = []
    for y in range(MAP):
        for x in range(MAP):
            v = 0
            for fx, fy, amp in TERMS:
                v += amp * (SINE[((fx * x + fy * y) * 2) & 255] - 127)
            raw.append(v)
    low, high = min(raw), max(raw)
    heights = bytearray([max(WATER, int((v - low) * 220 / (high - low))) for v in raw])

    colours = bytearray(MAP * MAP)
    for y in range(MAP):
        for x in range(MAP):
            here = heights[y * MAP + x]
            band = 0
            while here > BANDS[band][0]:
                band += 1
            slope = here - heights[((y + 1) % MAP) * MAP + (x + 1) % MAP]
            shade = 1 if band == 0 else max(0, min(len(SHADES) - 1, 1 + slope // 3))
            colours[y * MAP + x] = band * len(SHADES) + shade
    return heights, colours


class Voxel(GlassLook):
    key = "voxel"
    card_alpha = 90
    PALETTES = PALETTES

    def __init__(self):
        self.heights, self.colours = make_map()
        self.lut = array("I")
        self.sky = array("I")
        h = screen.height
        # per march step: projection scale (x256), and the fog band's lut offset
        self.depth = array("I", [0, 0])
        for z in range(1, STEPS):
            self.depth.append(PROJ * 256 // z)
            self.depth.append(min(FOG_BANDS - 1, z * FOG_BANDS // STEPS) * len(BANDS) * len(SHADES))
        self.rays = array("I", [0] * (screen.width * 2))
        self.x = 0.0
        self.y = 0.0
        self.cam_h = 200.0
        self.last = badge.ticks
        self.sky_rows = h
        super().__init__()

    def use_palette(self, palette):
        zenith, haze, tint, self.accent = palette
        terrain = []
        for _, base in BANDS:
            if tint is not None:
                base = base.mix(tint, 70)
            for lightness in SHADES:
                terrain.append(base.scale(lightness))
        words = []
        for fog in range(FOG_BANDS):
            amount = int(255 * (fog / FOG_BANDS) ** 1.5)
            words.extend(c.mix(haze, amount).p for c in terrain)
        self.lut = array("I", words)
        rows = self.sky_rows
        self.sky = array("I", [zenith.mix(haze, int(255 * min(1, row / HORIZON) ** 2)).p for row in range(rows)])

    def ground(self, x, y):
        return self.heights[(int(y) % MAP) * MAP + int(x) % MAP]

    def draw_background(self):
        now = badge.ticks
        dt = min(100, now - self.last) / 1000
        self.last = now
        seconds = now / 1000
        heading = seconds * 0.07 + 0.8 * math.sin(seconds * 0.11)
        fx, fy = math.cos(heading), math.sin(heading)
        self.x = (self.x + fx * SPEED * dt) % MAP
        self.y = (self.y + fy * SPEED * dt) % MAP

        # follow the ground, looking a little ahead so hills don't hit us
        target = max(self.ground(self.x, self.y), self.ground(self.x + fx * 6, self.y + fy * 6)) + CLEARANCE
        self.cam_h += (target - self.cam_h) * min(1.0, dt * 2.5)

        w = screen.width
        spread = math.tan(FOV / 2)
        rays = self.rays
        for sx in range(w):
            u = (sx - w / 2) / (w / 2) * spread
            rays[sx * 2] = int((fx - fy * u) * 256) + 32768
            rays[sx * 2 + 1] = int((fy + fx * u) * 256) + 32768

        pixels, img = canvas(w, screen.height)
        voxel(pixels, w, screen.height, self.heights, self.colours, self.lut, self.sky, rays,
              self.depth, STEPS, int(self.x * 256), int(self.y * 256), int(self.cam_h), HORIZON)
        blit_full(img)
