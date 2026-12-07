"""GlassLook: a full-screen effect behind a frosted card (the effect is
blurred where the card sits, then darkened) with an edge in the effect's
colour, and white text with a shadow. The fx looks
(metaballs, plasma, fire, caustics, voxel) build on it: each draws its
effect in draw_background and sets accent.

Most have palettes: hold B for the next. A look lists them in PALETTES and
builds whatever it needs from one in use_palette(palette)."""

from looks.base import CARD_H, CARD_W, Look

TEXT_COLOR = color.rgb(255, 255, 255)
TEXT_SHADOW = color.rgb(0, 0, 0, 160)


class GlassLook(Look):
    uses_b_hold = True
    PALETTES: tuple = ()
    card_alpha = 110          # how dark the glass is (0-255)
    frost = 3                 # blur radius behind the card, in pixels (0 for clear glass)

    def __init__(self):
        self.accent = color.rgb(255, 255, 255)
        self.palette_index = 0
        self.body = shape.rounded_rectangle(0, 0, CARD_W, CARD_H, 7)
        self.edge = shape.rounded_rectangle(0, 0, CARD_W, CARD_H, 7).stroke(1)
        self.frost_brush = brush.blur(self.frost) if self.frost else None
        if self.PALETTES:
            self.use_palette(self.PALETTES[0])

    def use_palette(self, palette) -> None:
        """Build the effect's colours from one of PALETTES."""

    def on_hold_b(self):
        if self.PALETTES:
            self.palette_index = (self.palette_index + 1) % len(self.PALETTES)
            self.use_palette(self.PALETTES[self.palette_index])

    def draw_card(self, width):
        transform = self.flip_transform(width)
        self.body.transform = transform
        self.edge.transform = transform
        if self.frost_brush is not None:
            screen.pen = self.frost_brush
            screen.shape(self.body)
        screen.pen = color.rgb(0, 0, 0, self.card_alpha)
        screen.shape(self.body)
        screen.pen = self.accent
        screen.shape(self.edge)

    def text(self, text, x, y):
        screen.pen = TEXT_SHADOW
        screen.text(text, x + 1, y + 1)
        screen.pen = TEXT_COLOR
        screen.text(text, x, y)


def blit_full(img) -> None:
    """Scale an effect's image up to the whole screen, smoothed."""
    screen.blit(img, rect(0, 0, img.width, img.height),
                rect(0, 0, screen.width, screen.height), image.BILINEAR)
