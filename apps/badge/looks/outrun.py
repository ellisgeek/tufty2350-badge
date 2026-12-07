"""Outrun look: a striped sun setting behind a mountain range, a neon grid
rushing towards you, and chrome lettering over the top."""

import math

from looks.base import CARD_H, CARD_W, CARD_Y, CX, Look

W = screen.width
H = screen.height

HORIZON = 66
SUN_Y = 48
SUN_R = 26

GRID_SPEED = 0.0012     # grid rows per millisecond
GRID_ROWS = 9           # horizontal lines on the floor
GRID_COLUMNS = 9        # vertical lines either side of the centre
CAMERA = 18             # height of the eye above the floor, in px at depth 1

NAME_FONT = font.absolute
SUBTITLE_FONT = font.lookout

NEON_PINK = color.rgb(255, 50, 200)
NEON_CYAN = color.rgb(40, 240, 255)
NIGHT = color.rgb(14, 0, 34)


def sky_stops():
    return [
        (0.00, color.rgb(10, 0, 40)),
        (0.45, color.rgb(90, 10, 110)),
        (0.80, color.rgb(220, 40, 130)),
        (1.00, color.rgb(255, 140, 70)),
    ]


class Outrun(Look):
    key = "outrun"
    detail_transition_ms = 700

    def __init__(self):
        self.sky = brush.gradient(brush.LINEAR, 0, 0, 0, HORIZON, sky_stops())
        self.sun = shape.circle(CX, SUN_Y, SUN_R)
        self.sun_brush = brush.gradient(brush.LINEAR, 0, SUN_Y - SUN_R, 0, SUN_Y + SUN_R, [
            (0.0, color.rgb(255, 240, 110)),
            (0.5, color.rgb(255, 140, 60)),
            (1.0, color.rgb(255, 40, 140)),
        ])
        # two ridges of jagged mountains, the far one lighter
        self.far_ridge = self.ridge(((0, 50), (18, 56), (34, 46), (52, 58), (70, 52), (92, 60),
                                     (110, 47), (130, 55), (146, 49), (160, 54)))
        self.near_ridge = self.ridge(((0, 58), (14, 62), (26, 55), (40, 63), (120, 63), (134, 54),
                                      (148, 61), (160, 57)))
        # chrome: sky above a hard horizon line, sunset reflected below
        self.chrome = brush.gradient(brush.LINEAR, 0, 0, 0, 1, [
            (0.00, color.rgb(120, 200, 255)),
            (0.46, color.rgb(250, 250, 255)),
            (0.50, color.rgb(40, 20, 90)),
            (0.70, color.rgb(200, 60, 170)),
            (1.00, color.rgb(255, 210, 140)),
        ])
        self.body = shape.rounded_rectangle(0, 0, CARD_W, CARD_H, 4)
        self.card_edge = shape.rounded_rectangle(0, 0, CARD_W, CARD_H, 4).stroke(1)
        self.card_glow = shape.rounded_rectangle(-1, -1, CARD_W + 2, CARD_H + 2, 5).stroke(2)
        self.frost = brush.blur(3)     # frosted glass: blur what's behind the card

    @staticmethod
    def ridge(points):
        outline = [vec2(x, y) for x, y in points]
        outline += [vec2(W, HORIZON + 1), vec2(0, HORIZON + 1)]
        return shape.custom(outline)

    def draw_background(self):
        t = badge.ticks

        screen.pen = self.sky
        screen.rectangle(0, 0, W, HORIZON)

        # the sun, with gaps sliding down through its lower half
        screen.pen = self.sun_brush
        screen.shape(self.sun)
        screen.pen = self.sky
        drift = (t / 90) % 6
        for band in range(5):
            y = SUN_Y + 2 + band * 6 + drift
            if y >= HORIZON:
                break
            gap = 1 + (y - SUN_Y) / 9   # gaps widen towards the bottom
            screen.rectangle(CX - SUN_R, y, SUN_R * 2, gap)

        screen.pen = color.rgb(60, 10, 90)
        screen.shape(self.far_ridge)
        screen.pen = color.rgb(30, 0, 50)
        screen.shape(self.near_ridge)

        # the floor: rows at depths 1..GRID_ROWS, all creeping closer
        screen.pen = NIGHT
        screen.rectangle(0, HORIZON, W, H - HORIZON)
        travel = (t * GRID_SPEED) % 1
        for row in range(GRID_ROWS):
            depth = GRID_ROWS - row - travel + 0.2
            y = HORIZON + CAMERA / depth
            if y >= H:
                continue
            fade = min(1, 1.6 / depth)
            screen.pen = color.rgb(int(255 * fade), int(50 * fade), int(200 * fade))
            screen.hspan(0, y, W)
        screen.pen = NEON_PINK
        for column in range(-GRID_COLUMNS, GRID_COLUMNS + 1):
            # a line on the floor at x = column, from far away to the bottom edge
            bottom = CX + column * 22
            screen.line(CX + column * 1.2, HORIZON, bottom, H)

        # a glow along the horizon
        screen.pen = color.rgb(255, 120, 200, 140)
        screen.hspan(0, HORIZON, W)

    def draw_card(self, width):
        transform = self.flip_transform(width)
        for card_shape in (self.body, self.card_edge, self.card_glow):
            card_shape.transform = transform
        screen.pen = self.frost
        screen.shape(self.body)
        screen.pen = color.rgb(10, 0, 30, 70)
        screen.shape(self.body)
        screen.pen = color.rgb(40, 240, 255, 70)
        screen.shape(self.card_glow)
        screen.pen = NEON_CYAN
        screen.shape(self.card_edge)

    def text(self, text, x, y):
        screen.pen = color.rgb(120, 0, 100)
        screen.text(text, x + 1, y + 1)
        screen.pen = NEON_CYAN
        screen.text(text, x, y)

    def draw_front(self):
        photo = self.photo
        screen.blit(photo, vec2(CX - photo.width / 2, CARD_Y + 6))

        screen.font = NAME_FONT
        name = self.identity.name.upper()
        w, h = screen.measure_text(name)
        x = CX - w / 2
        y = CARD_Y + 60
        screen.pen = color.rgb(20, 0, 50)
        screen.text(name, x + 1, y + 1)
        self.chrome.geometry(0, y, 0, y + h)
        screen.pen = self.chrome
        screen.text(name, x, y)

        screen.font = SUBTITLE_FONT
        self.draw_subtitle(CARD_Y + 78)

    def draw_subtitle(self, y):
        # a neon sign: the old tube sputters out, goes dark, and the new one
        # sputters on
        text, previous, t = self.detail()
        lit = True
        if previous is not None:
            if t < 0.5:
                text = previous
            # flicker more the closer to the dark middle of the change
            sputter = (badge.ticks // 45 * 7919) % 100 / 100
            lit = sputter > 1 - abs(t - 0.5) * 2 and not 0.4 < t < 0.6
        w, _ = screen.measure_text(text)
        x = CX - w / 2
        if not lit:
            # an unlit tube is still faintly visible
            screen.pen = color.rgb(90, 30, 80)
            screen.text(text, x, y)
            return
        # neon tube: a soft halo, then the bright core
        glow = 0.5 + math.sin(badge.ticks / 250) * 0.15
        screen.pen = color.rgb(255, 50, 200, int(110 * glow))
        for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            screen.text(text, x + ox, y + oy)
        screen.pen = color.rgb(255, 170, 240)
        screen.text(text, x, y)
