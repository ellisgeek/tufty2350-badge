"""Tunnel look: the demo effect of flying down a winding tube of dots, behind
a dark glass card. Hold B for the next colour; after the last comes rainbow
sine text."""

import math
from array import array

from looks.base import CARD_H, CARD_W, CX, CY, Look
from looks.fx import BIAS, dots

# Dot tunnel: rings of dots at increasing depth, each centred on a winding
# path. The camera rides the path, so near rings surround the screen and the
# far end of the tube swings off to the side as the path bends away.
TUNNEL_RINGS = 64       # rings in view at once
TUNNEL_POINTS = 48      # dots per ring
TUNNEL_SPACING = 0.22   # world distance between rings
TUNNEL_SPEED = 0.0012   # world units per millisecond
TUNNEL_FOCAL = 90       # projection scale in pixels (larger = narrower lens)
TUNNEL_TWIST = 0.31     # radians each ring is rotated relative to the last
TUNNEL_DEPTH = TUNNEL_RINGS * TUNNEL_SPACING

# each dot's direction round its ring, (cos, sin) in 1/256 biased by 256, for fx.dots
RING_DIRS = array("I", [
    round(f(index * math.pi * 2 / TUNNEL_POINTS) * 256) + 256
    for index in range(TUNNEL_POINTS) for f in (math.cos, math.sin)
])

# Keep the field near-black so the point cloud carries the contrast.
LIGHTNESS = 4
# The field takes a fraction of the dots' chroma: at full chroma a dark colour
# is out of gamut and clamps to a much brighter indigo.
BACKGROUND_CHROMA = 0.35

# Hold B steps through these (oklch hue, 0-255; every colour in the look is
# worked out from it), then rainbow text.
HUES = (211, 20, 60, 110, 160)

TEXT_COLOR = color.rgb(235, 240, 250)
TEXT_SHADOW = color.rgb(0, 0, 0, 170)


def tunnel_path(w):
    # centre of the tunnel at world depth w; tube radius is 1
    return (
        2.2 * math.sin(w * 0.23) + 1.0 * math.sin(w * 0.41 + 1.3),
        1.6 * math.cos(w * 0.19) + 0.7 * math.sin(w * 0.37 + 2.1),
    )


def rainbow_hue(offset=0):
    return int(badge.ticks / 8 + offset) % 256


class Tunnel(Look):
    key = "tunnel"
    uses_b_hold = True

    def __init__(self):
        self.palette_index = 0
        self.hue = HUES[0]
        self.chroma = 182
        self.rainbow = False
        self.palette = []
        self.palette_words = array("I")
        self.rings = array("I", [0] * (TUNNEL_RINGS * 5))   # per ring, for fx.dots
        self.background = color.rgb(0, 0, 0)
        self.refresh_colors()

        # dark glass with a glowing edge in the tunnel's colour
        self.body = shape.rounded_rectangle(0, 0, CARD_W, CARD_H, 7)
        self.edge = shape.rounded_rectangle(0, 0, CARD_W, CARD_H, 7).stroke(1)
        self.glow = shape.rounded_rectangle(-1.5, -1.5, CARD_W + 3, CARD_H + 3, 8.5).stroke(2)

    def refresh_colors(self):
        hue, chroma = self.hue, self.chroma
        self.background = color.oklch(LIGHTNESS, int(chroma * BACKGROUND_CHROMA), hue)
        self.palette = [
            color.oklch(
                75 + int((index / 15) * 160),
                int(chroma * (0.5 + (index / 15) * 0.25)),
                (218 - int((index / 15) * 85) + hue - 211) % 255,
            )
            for index in range(16)
        ]
        self.palette_words = array("I", [c.p for c in self.palette])

    def on_hold_b(self):
        # step through the hues, then rainbow text, then back to the first
        self.palette_index = (self.palette_index + 1) % (len(HUES) + 1)
        self.rainbow = self.palette_index == len(HUES)
        if not self.rainbow:
            self.hue = HUES[self.palette_index]
            self.refresh_colors()

    def draw_background(self):
        screen.pen = self.background
        screen.clear()

        # Python works out each ring; fx.dots plots all their dots at once
        palette = self.palette_words
        top = len(palette) - 1
        travel = badge.ticks * TUNNEL_SPEED
        cam_x, cam_y = tunnel_path(travel)
        first = int(travel / TUNNEL_SPACING) + 1
        rings = self.rings
        count = 0

        # far to near, so the brighter, denser far rings sit underneath
        for ring in range(first + TUNNEL_RINGS - 1, first - 1, -1):
            w = ring * TUNNEL_SPACING
            z = w - travel
            if z < 0.3:
                continue
            depth = z / TUNNEL_DEPTH

            # dim up close, bright in the distance, fading in at the far end
            level = min(1.0, 0.2 + depth * 1.4) * min(1.0, (1 - depth) / 0.12)
            if level <= 0:
                continue

            scale = TUNNEL_FOCAL / z
            path_x, path_y = tunnel_path(w)
            center_x = CX + (path_x - cam_x) * scale
            center_y = CY + (path_y - cam_y) * scale

            # skip rings that are entirely off screen
            if (center_x + scale < 0 or center_x - scale > screen.width or
                    center_y + scale < 0 or center_y - scale > screen.height):
                continue

            # rotate each ring a little so the dots line up into spirals
            twist = ring * TUNNEL_TWIST
            at = count * 5
            rings[at] = int(center_x * 256) + BIAS
            rings[at + 1] = int(center_y * 256) + BIAS
            rings[at + 2] = int(math.cos(twist) * scale * 256) + BIAS
            rings[at + 3] = int(math.sin(twist) * scale * 256) + BIAS
            rings[at + 4] = palette[int(level * top)]
            count += 1

        dots(screen.raw, screen.stride // 4, screen.width, screen.height,
             rings, count, RING_DIRS, TUNNEL_POINTS)

    def draw_card(self, width):
        transform = self.flip_transform(width)
        for card_shape in (self.glow, self.body, self.edge):
            card_shape.transform = transform

        chroma = self.chroma
        edge_hue = rainbow_hue() if self.rainbow else self.hue
        screen.pen = color.oklch(170, int(chroma * 0.7), edge_hue, 70)
        screen.shape(self.glow)
        screen.pen = color.oklch(12, int(chroma * 0.15), self.hue, 190)
        screen.shape(self.body)
        screen.pen = color.oklch(215, int(chroma * 0.5), edge_hue)
        screen.shape(self.edge)

    def text(self, text, x, y):
        if not self.rainbow:
            screen.pen = TEXT_SHADOW
            screen.text(text, x + 1, y + 1)
            screen.pen = TEXT_COLOR
            screen.text(text, x, y)
            return

        # one character at a time: each bobs on a sine wave and takes its own hue
        phase = badge.ticks / 160
        for index, char in enumerate(text):
            if char == " ":
                continue
            char_x = round(x + screen.measure_text(text[:index])[0])
            char_y = round(y + math.sin(phase - index * 0.55) * 2)
            screen.pen = TEXT_SHADOW
            screen.text(char, char_x + 1, char_y + 1)
            screen.pen = color.oklch(205, 150, rainbow_hue(index * 14))
            screen.text(char, char_x, char_y)
