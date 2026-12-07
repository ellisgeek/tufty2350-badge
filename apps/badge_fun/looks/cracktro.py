"""Cracktro look: copper bars over a parallax starfield, a copper-gradient
logo, a photo cut down to an Amiga screen's 32 colours and a sine scroller
along the bottom."""

import math
from random import randint

from looks.base import (CX, CY, Look, card_transform, ease, filtered, image_ink_rows, ink_rows,
                        small_font, social_icon)

W = screen.width
H = screen.height

CARD_Y = 3
CARD_W = 150
CARD_H = 92

# the logo uses the first of these that fits the card
LOGO_FONTS = (font.unfair, font.absolute, font.yesterday)
TEXT_FONT = font.hungry
HANDLE_FONT = font.memo
SCROLL_FONT = font.curse

# Copper bars: each is a stack of hspans, dark at the edges, bright in the middle.
BARS = 5
BAR_HALF = 6                  # rows each side of a bar's centre
BAR_SWING = 40                # how far the bars swing from the centre line
BAR_HUE_STEP = 51             # hue difference between neighbouring bars (0-255)

# Starfield: three layers scrolling left at different speeds.
STAR_LAYERS = ((0.012, 90), (0.025, 160), (0.05, 255))   # (px per ms, brightness)
STARS_PER_LAYER = 14

SCROLL_Y = 100                # top of the sine scroller's line
SCROLL_SPEED = 0.045          # px per ms
SCROLL_AMPLITUDE = 3


def amiga_palette(photo, count=32):
    """The photo's most common colours at the Amiga's 12-bit depth (4 bits a
    channel, 4096 possible), up to count of them: the original chipset showed
    32 at once. Transparent pixels don't vote."""
    votes = {}
    for y in range(photo.height):
        for x in range(photo.width):
            c = photo.get(x, y)
            if c.a < 128:
                continue
            key = (c.r >> 4, c.g >> 4, c.b >> 4)
            votes[key] = votes.get(key, 0) + 1
    common = sorted(votes, key=lambda k: -votes[k])[:count]
    return [color.rgb(r * 17, g * 17, b * 17) for r, g, b in common]


# what a line is made of while it decrypts
SCRAMBLE = "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789#$%&*+=?@"


def scroll_message(identity):
    parts = [identity.name]
    parts += identity.detail_lines()
    parts += [f"{key}: {handle}" for key, handle in identity.socials.items()]
    parts.append("greetings to everyone at the party")
    return ("   ***   ".join(parts) + "   ***   ").upper()


class Cracktro(Look):
    key = "cracktro"
    detail_transition_ms = 700
    card_y = CARD_Y
    card_h = CARD_H

    def __init__(self):
        self.hue = 0
        self.bars = []
        self.build_bars()

        self.stars = [
            [(randint(0, W - 1), randint(0, H - 1)) for _ in range(STARS_PER_LAYER)]
            for _ in STAR_LAYERS
        ]
        self.star_pens = [color.rgb(v, v, v) for _, v in STAR_LAYERS]

        # logo copper: a band of warm stops, slid up and down each frame
        self.logo_brush = brush.gradient(brush.LINEAR, 0, 0, 0, 24, [
            (0.00, color.rgb(120, 40, 0)),
            (0.25, color.rgb(255, 170, 30)),
            (0.40, color.rgb(255, 255, 220)),
            (0.55, color.rgb(255, 120, 20)),
            (0.75, color.rgb(170, 30, 60)),
            (1.00, color.rgb(255, 200, 60)),
        ])

        self.card = shape.rectangle(0, 0, CARD_W, CARD_H)
        self.card_edge = shape.rectangle(0, 0, CARD_W, CARD_H).stroke(1)

        self.message = ""
        self.offsets = []
        self.message_width = 1

    def prepare(self):
        self.photo = filtered(self.photo, lambda i: i.palette_dither(amiga_palette(i), 48))

        # the front's layout: the logo font that fits, and the photo centred
        # in the gap between the logo's letters and the subtitle's
        name = self.identity.name.upper()
        for logo_font in LOGO_FONTS:
            screen.font = logo_font
            if screen.measure_text(name)[0] <= CARD_W - 8:
                break
        self.logo_font = logo_font
        self.logo_y = CARD_Y + 5
        logo_bottom = self.logo_y + ink_rows(name, logo_font)[1]

        # detail lines too wide for the card drop their label here; the
        # scroller still carries them in full
        screen.font = TEXT_FONT
        self.lines = [line if screen.measure_text(line.upper())[0] <= CARD_W - 8
                      else line.split(": ", 1)[-1] for line in self.lines]

        subtitle = self.lines[0].upper()
        sub_top, sub_bottom = ink_rows(subtitle, TEXT_FONT)
        self.subtitle_y = CARD_Y + CARD_H - 5 - sub_bottom   # inked as far from the bottom as the logo from the top
        gap_top = logo_bottom + 1
        gap_bottom = self.subtitle_y + sub_top - 1
        ink_top, ink_bottom = image_ink_rows(self.photo)
        shown = ink_bottom - ink_top + 1
        self.photo_y = round(gap_top + (gap_bottom - gap_top + 1 - shown) / 2) - ink_top
        # the scroller: each character's x offset, measured once
        screen.font = SCROLL_FONT
        self.message = scroll_message(self.identity)
        self.offsets = []
        x = 0
        for char in self.message:
            self.offsets.append(x)
            x += screen.measure_text(char)[0]
        self.message_width = x

    def build_bars(self):
        # one list of (row offset, colour) per bar
        self.bars = []
        for bar in range(BARS):
            hue = (self.hue + bar * BAR_HUE_STEP) % 256
            rows = []
            for dy in range(-BAR_HALF, BAR_HALF + 1):
                level = 1 - abs(dy) / (BAR_HALF + 1)
                rows.append((dy, color.oklch(40 + int(level * 200), 140, hue)))
            self.bars.append(rows)

    def draw_background(self):
        screen.pen = color.rgb(0, 0, 0)
        screen.clear()
        t = badge.ticks

        for layer, (speed, _) in enumerate(STAR_LAYERS):
            screen.pen = self.star_pens[layer]
            shift = t * speed
            for x, y in self.stars[layer]:
                screen.put((x - shift) % W, y)

        # draw the bars furthest-first, so they cross over each other like a
        # rotating cylinder
        phase = t * 0.0021
        order = sorted(range(BARS), key=lambda i: math.cos(phase + i * 0.5))
        for bar in order:
            centre = int(CY - 8 + math.sin(phase + bar * 0.5) * BAR_SWING)
            for dy, pen in self.bars[bar]:
                screen.pen = pen
                screen.hspan(0, centre + dy, W)

    def draw_card(self, width):
        transform = card_transform(width, CARD_Y, CARD_W)
        self.card.transform = transform
        self.card_edge.transform = transform
        screen.pen = color.rgb(0, 0, 20, 150)   # let the bars show through
        screen.shape(self.card)
        screen.pen = color.rgb(200, 200, 255)
        screen.shape(self.card_edge)

    def text(self, text, x, y):
        screen.pen = color.rgb(30, 20, 90)
        screen.text(text, x + 1, y + 1)
        screen.pen = color.rgb(240, 240, 255)
        screen.text(text, x, y)

    def logo(self, text, y):
        screen.font = self.logo_font
        w, h = screen.measure_text(text)
        x = CX - w / 2
        # dark outline first, then the copper face
        screen.pen = color.rgb(20, 0, 40)
        for ox, oy in ((-1, 0), (1, 0), (0, -1), (0, 1), (1, 1)):
            screen.text(text, x + ox, y + oy)
        slide = math.sin(badge.ticks / 300) * 6
        self.logo_brush.geometry(0, y - 6 + slide, 0, y + h + 6 + slide)
        screen.pen = self.logo_brush
        screen.text(text, x, y)

    def draw_front(self):
        self.logo(self.identity.name.upper(), self.logo_y)
        screen.blit(self.photo, CX - self.photo.width / 2, self.photo_y)
        screen.font = TEXT_FONT
        self.draw_subtitle(self.subtitle_y)

    def draw_subtitle(self, y):
        # decrypt: the new line arrives as noise and locks in left to right
        text, previous, t = self.detail()
        text = text.upper()
        if previous is not None:
            locked = int(len(text) * ease(t))
            noise = "".join(" " if char == " " else SCRAMBLE[randint(0, len(SCRAMBLE) - 1)]
                            for char in text[locked:])
            text = text[:locked] + noise
        self.center_text(text, y)

    def draw_back(self):
        y = CARD_Y + 6
        for key, handle in self.identity.socials.items():
            screen.blit(social_icon(key), 12, y)
            screen.font = HANDLE_FONT if len(handle) < 15 else small_font
            self.text(handle, 34, y + 5)
            y += 21

    def draw_overlay(self):
        screen.font = SCROLL_FONT
        t = badge.ticks
        scroll = (t * SCROLL_SPEED) % self.message_width
        for index, char in enumerate(self.message):
            x = self.offsets[index] - scroll
            if x < -10:
                x += self.message_width   # wrap round for a seamless loop
            if x > W or x < -10 or char == " ":
                continue
            y = SCROLL_Y + math.sin(t / 180 + x / 14) * SCROLL_AMPLITUDE
            screen.pen = color.rgb(0, 0, 0)
            screen.text(char, x + 1, y + 1)
            screen.pen = color.oklch(200, 150, int(x * 1.6 + t / 6) % 256)
            screen.text(char, x, y)
