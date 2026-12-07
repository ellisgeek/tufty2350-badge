"""Stock look: the badge app Pimoroni ships. A white card over a rippling grid."""

import math

from looks.base import CARD_H, CARD_W, CX, CY, Look, card_transform

TEXT_COLOR = color.rgb(0, 0, 0)
TEXT_SHADOW = color.rgb(20, 40, 60, 100)


class Stock(Look):
    key = "stock"

    def __init__(self):
        self.background = color.rgb(255, 255, 255)

        # translucent white with a drop shadow and a dark outline
        self.shadow = shape.rounded_rectangle(4, 4, CARD_W, CARD_H, 7)
        self.body = shape.rounded_rectangle(0, 0, CARD_W, CARD_H, 7)
        self.outline = shape.rounded_rectangle(0, 0, CARD_W, CARD_H, 7).stroke(2)

    def draw_background(self):
        screen.pen = self.background
        screen.clear()

        # a grid of squares darkening in rings that pulse out from the card
        cx, cy = CX, CY - 8
        for row in range(12):
            y = row * 10
            for col in range(16):
                x = col * 10
                dist = math.sqrt((x + 5 - cx) ** 2 + (y + 5 - cy) ** 2)
                pulse = (math.sin(-badge.ticks / 400 + (dist / 6)) / 2) + 0.5
                pulse = 0.8 + (pulse / 2)
                screen.pen = color.rgb(0, 0, 0, 100 * pulse)
                screen.rectangle(x, y, 10, 10)

    def draw_card(self, width):
        transform = card_transform(width)
        for card_shape in (self.shadow, self.body, self.outline):
            card_shape.transform = transform

        screen.pen = color.rgb(50, 50, 50, 100)
        screen.shape(self.shadow)
        screen.pen = color.rgb(255, 255, 255, 90)
        screen.shape(self.body)
        screen.pen = color.rgb(0, 0, 0, 100)
        screen.shape(self.outline)

    def text(self, text, x, y):
        screen.pen = TEXT_SHADOW
        screen.text(text, x + 1, y + 1)
        screen.pen = TEXT_COLOR
        screen.text(text, x, y)

    def draw_subtitle(self, y):
        # a plain fade: the old line out, the new one in
        text, previous, t = self.detail()
        strength = 1.0
        if previous is not None:
            text, strength = (previous, 1 - t * 2) if t < 0.5 else (text, t * 2 - 1)
        w, _ = screen.measure_text(text)
        x = CX - w / 2
        screen.pen = color.rgb(20, 40, 60, int(100 * strength))
        screen.text(text, x + 1, y + 1)
        screen.pen = color.rgb(0, 0, 0, int(255 * strength))
        screen.text(text, x, y)
