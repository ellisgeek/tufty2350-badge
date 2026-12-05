import sys
import os
import math
from random import choice
from collections import OrderedDict

APP_DIR = "/system/apps/badge_fun"

sys.path.insert(0, APP_DIR)
os.chdir(APP_DIR)


CX = screen.width / 2
CY = screen.height / 2

screen.antialias = screen.X2

photos = [
    "avatar.png",
    "avatar2.png",
    "avatar3.png",
    "avatar4.png"
]

# details to be shown on the card
id_photo = image.load(choice(photos))
id_name = "Alex Example"
id_role = "Fox"

# see the 'assets/social' folder to see what's supported
id_socials: "OrderedDict[str, dict[str, image | str | None]]" = OrderedDict([
    ("telegram", {"icon": None, "handle": "@alexexample"}),
    ("photo", {"icon": None, "handle": "https://example.com"}),
    ("bluesky", {"icon": None, "handle": "alex.example.com"}),
    # ("github", {"icon": None, "handle": "samsample"}),
    ("instagram", {"icon": None, "handle": "alex.example"}),
])

# load in the social icons
for key in id_socials.keys():
    id_socials[key]["icon"] = image.load(f"assets/socials/{key}.png")

# id card variables
# id card: dark glass with a glowing edge in the tunnel's colour
CARD_W = 140
CARD_H = 100
card_body = shape.rounded_rectangle(0, 0, CARD_W, CARD_H, 7)
card_edge = shape.rounded_rectangle(0, 0, CARD_W, CARD_H, 7).stroke(1)
card_glow = shape.rounded_rectangle(-1.5, -1.5, CARD_W + 3, CARD_H + 3, 8.5).stroke(2)
card_shapes = (card_glow, card_body, card_edge)

TEXT_COLOR = color.rgb(235, 240, 250)
TEXT_SHADOW = color.rgb(0, 0, 0, 170)

# hold B this long to toggle the rainbow text; a shorter press flips the card
RAINBOW_HOLD_MS = 1000
rainbow = False
b_down = None   # badge.ticks when B went down, None while it's up
b_long = False  # this press has already toggled the rainbow
# Keep the field near-black so the point cloud carries the contrast.
lightness = 4
hue = 211
chroma = 182
# the field takes a fraction of the dots' chroma: at full chroma a dark colour
# is out of gamut and clamps to a much brighter indigo
BACKGROUND_CHROMA = 0.35


def make_background():
    return color.oklch(lightness, int(chroma * BACKGROUND_CHROMA), hue)


background = make_background()
tunnel_palette = [background]
flip = False
flip_start = 0
rear_view = False
card_pos = (10, 10)

small_font = font.winds
large_font = font.nope

# Dot tunnel: rings of dots at increasing depth, each centred on a winding
# path. The camera rides the path, so near rings surround the screen and the
# far end of the tube swings off to the side as the path bends away.
TUNNEL_RINGS = 40       # rings in view at once
TUNNEL_POINTS = 24      # dots per ring
TUNNEL_SPACING = 0.35   # world distance between rings
TUNNEL_SPEED = 0.0012   # world units per millisecond
TUNNEL_FOCAL = 90       # projection scale in pixels (larger = narrower lens)
TUNNEL_TWIST = 0.5      # radians each ring is rotated relative to the last
TUNNEL_DEPTH = TUNNEL_RINGS * TUNNEL_SPACING

ring_dirs = tuple(
    (math.cos(index * math.pi * 2 / TUNNEL_POINTS),
     math.sin(index * math.pi * 2 / TUNNEL_POINTS))
    for index in range(TUNNEL_POINTS)
)


def tunnel_path(w):
    # centre of the tunnel at world depth w; tube radius is 1
    return (
        2.2 * math.sin(w * 0.23) + 1.0 * math.sin(w * 0.41 + 1.3),
        1.6 * math.cos(w * 0.19) + 0.7 * math.sin(w * 0.37 + 2.1),
    )


def refresh_background_palette():
    tunnel_palette[:] = [
        color.oklch(
            75 + int((index / 15) * 160),
            int(chroma * (0.5 + (index / 15) * 0.25)),
            (218 - int((index / 15) * 85) + hue - 211) % 255,
        )
        for index in range(16)
    ]


refresh_background_palette()


def draw_background():
    put = screen.put
    palette = tunnel_palette
    top = len(palette) - 1
    travel = badge.ticks * TUNNEL_SPEED
    cam_x, cam_y = tunnel_path(travel)
    first = int(travel / TUNNEL_SPACING) + 1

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
        screen.pen = palette[int(level * top)]

        scale = TUNNEL_FOCAL / z
        path_x, path_y = tunnel_path(w)
        center_x = CX + (path_x - cam_x) * scale
        center_y = CY + (path_y - cam_y) * scale

        # rotate each ring a little so the dots line up into spirals
        twist = ring * TUNNEL_TWIST
        rc = math.cos(twist) * scale
        rs = math.sin(twist) * scale

        # skip rings that are entirely off screen
        if (center_x + scale < 0 or center_x - scale > screen.width or
                center_y + scale < 0 or center_y - scale > screen.height):
            continue

        for c, s in ring_dirs:
            put(center_x + c * rc - s * rs, center_y + s * rc + c * rs)


def rainbow_hue(offset=0):
    return int(badge.ticks / 8 + offset) % 256


def shadow_text(text, x, y):
    if not rainbow:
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


def center_text(text, y):
    w, _ = screen.measure_text(text)
    shadow_text(text, (screen.width / 2) - (w / 2), y)


def draw_card(x, y, width):
    transform = mat3().translate(x, y).scale(width, 1).translate(-CARD_W / 2, 0)
    for card_shape in card_shapes:
        card_shape.transform = transform

    edge_hue = rainbow_hue() if rainbow else hue
    screen.pen = color.oklch(170, int(chroma * 0.7), edge_hue, 70)
    screen.shape(card_glow)
    screen.pen = color.oklch(12, int(chroma * 0.15), hue, 190)
    screen.shape(card_body)
    screen.pen = color.oklch(215, int(chroma * 0.5), edge_hue)
    screen.shape(card_edge)


def init():
    pass


def change_background(h=None, c=None):
    # a little helper to change the background color
    global background, hue, chroma

    if h:
        hue += h
        hue = hue % 255
        background = make_background()

    if c:
        chroma += c
        chroma = clamp(chroma, 0, 255)
        background = make_background()

    if h or c:
        refresh_background_palette()


def update():
    global flip, flip_start, rear_view, background, rainbow, b_down, b_long

    # unpack the x and y for the card
    x, y = card_pos

    width = 1

    # clear the screen
    screen.pen = background
    screen.clear()
    draw_background()

    if badge.pressed(BUTTON_B):
        b_down = badge.ticks
        b_long = False

    if (b_down is not None and not b_long and badge.held(BUTTON_B)
            and badge.ticks - b_down >= RAINBOW_HOLD_MS):
        rainbow = not rainbow
        b_long = True

    if badge.released(BUTTON_B):
        if b_down is not None and not b_long:
            flip = True
            flip_start = badge.ticks
            rear_view = not rear_view
        b_down = None

    if badge.held(BUTTON_UP):
        change_background(h=-5)

    if badge.held(BUTTON_DOWN):
        change_background(h=5)

    if badge.held(BUTTON_C):
        change_background(c=5)

    if badge.held(BUTTON_A):
        change_background(c=-5)

    if flip:
        # create a spin animation that runs over 100ms
        speed = 95
        frame = badge.ticks - flip_start

        # calculate the width of the tile during this part of the animation
        width = round(math.cos(frame / speed) * 3) / 3

        # ensure the width never reduces to zero or the icon disappears
        width = max(0.1, width) if width > 0 else min(-0.1, width)

        # once the animation has completed unset the spin flag
        if frame > (speed * 3):
            flip = False

    # draw the card
    draw_card(CX, y, width)

    photo_y = y + 15 + id_photo.height
    socials_y = 22

    if not flip:
        # Draw the card information
        if not rear_view:
            screen.font = large_font
            screen.blit(id_photo, vec2(CX - id_photo.width / 2, y + 10))
            center_text(id_name, photo_y)
            screen.font = small_font
            center_text(id_role, photo_y + 12)
        else:
            for account in id_socials.items():
                screen.font = large_font
                y_offset = 1
                screen.pen = color.rgb(100, 100, 100)
                screen.shape(shape.rounded_rectangle(20, socials_y, 17, 17, 3))
                icon = account[1]["icon"]
                if isinstance(icon, image):
                    screen.blit(icon, vec2(20, socials_y))
                handle = account[1]["handle"]
                if isinstance(handle, str) and 15 <= len(handle):
                    screen.font = small_font
                    y_offset = 2
                if isinstance(handle, str):
                    shadow_text(handle, 40, socials_y + y_offset)
                socials_y += 21


def on_exit():
    pass


run(update)
