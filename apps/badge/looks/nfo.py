"""NFO look: the badge as a release info file. A double-line box frame, an
ANSI-shaded header, an ANSI-dithered photo, and fields that type themselves
out behind a blinking block cursor."""

from looks.base import CX, Look, draw_scaled, ease, filtered, ink_rows, readings

W = screen.width
H = screen.height

CARD_Y = 3
CARD_W = 152
CARD_H = 114
LEFT = CX - CARD_W / 2

HEADER_FONT = font.kobold
FIELD_FONT = font.winds

TYPE_MS = 16          # ms per character typed
CURSOR_MS = 400       # cursor blink half-period
CURSOR_W = 4
ROW_H = 9             # pitch of the front's detail rows
SCROLL_MS = 4000      # details that don't fit: one row up this often
SLIDE_MS = 350        # ...taking this long to slide

# the 16 colours of a DOS text screen
BLACK = color.rgb(0, 0, 0)
BLUE = color.rgb(0, 0, 170)
CYAN = color.rgb(0, 170, 170)
GREY = color.rgb(170, 170, 170)
DARK_GREY = color.rgb(85, 85, 85)
LIGHT_BLUE = color.rgb(85, 85, 255)
LIGHT_CYAN = color.rgb(85, 255, 255)
LIGHT_MAGENTA = color.rgb(255, 85, 255)
WHITE = color.rgb(255, 255, 255)
ANSI = [
    BLACK, BLUE, color.rgb(0, 170, 0), CYAN, color.rgb(170, 0, 0), color.rgb(170, 0, 170),
    color.rgb(170, 85, 0), GREY, DARK_GREY, LIGHT_BLUE, color.rgb(85, 255, 85), LIGHT_CYAN,
    color.rgb(255, 85, 85), LIGHT_MAGENTA, color.rgb(255, 255, 85), WHITE,
]


# every colour an EGA card could show: 2 bits each of red, green and blue
EGA_LEVELS = (0, 85, 170, 255)
EGA = [color.rgb(r, g, b) for r in EGA_LEVELS for g in EGA_LEVELS for b in EGA_LEVELS]


class Nfo(Look):
    key = "nfo"
    card = rect(LEFT, CARD_Y, CARD_W, CARD_H)
    # bright white and black, both DOS colours, for the most contrast to scan
    qr_light = WHITE
    qr_dark = BLACK

    @property
    def faces(self):
        # the QR code is on the front here, not a face of its own
        return ("front", "back", "info")

    def __init__(self):
        self.outer = shape.rectangle(0, 0, CARD_W, CARD_H).stroke(1)
        self.inner = shape.rectangle(2, 2, CARD_W - 4, CARD_H - 4).stroke(1)
        # frame shading: blue at the top fading to cyan, like a block-shaded ANSI border
        self.frame_brush = brush.gradient(brush.LINEAR, 0, CARD_Y, 0, CARD_Y + CARD_H, [
            (0.0, LIGHT_BLUE), (0.5, CYAN), (1.0, BLUE),
        ])
        self.header_brush = brush.gradient(brush.LINEAR, 0, 0, 0, 1, [
            (0.0, WHITE), (0.45, LIGHT_CYAN), (0.55, CYAN), (1.0, BLUE),
        ])
        self.side = None      # which face was drawn last, to restart the typing on a flip
        self.since = 0
        self.budget = 0       # characters still allowed to appear this frame
        self.caret = None     # (x, y, height) just after the last character typed
        self.typed_at = None  # when the side finished typing out
        self.row_ink = (0, ROW_H - 1)

    def prepare(self):
        # the photo gets the EGA card's full 64 colours, not the 16 of the
        # text screen: those have no skin tones. A little extra saturation
        # first keeps faces warm instead of grey.
        self.photo = filtered(self.photo, lambda i: i.saturation(64),
                              lambda i: i.palette_dither(EGA, 48), background=BLACK)
        self.row_ink = ink_rows("ABCQgjpqy,/", FIELD_FONT)
        self.side = None

    def enter(self):
        self.side = None

    def draw_background(self):
        screen.pen = BLACK
        screen.clear()

    def draw_card(self, width):
        transform = self.flip_transform(width)
        self.outer.transform = transform
        self.inner.transform = transform
        screen.pen = self.frame_brush
        screen.shape(self.outer)
        screen.shape(self.inner)
        if abs(width) > 0.9:
            # corner studs, like the joints of a box-drawn frame
            screen.pen = LIGHT_MAGENTA
            for x in (LEFT, LEFT + CARD_W - 3):
                for y in (CARD_Y, CARD_Y + CARD_H - 3):
                    screen.rectangle(x, y, 3, 3)

    def text(self, text, x, y):
        screen.pen = GREY
        screen.text(text, x, y)

    # -- typing -------------------------------------------------------------

    def start_side(self, side):
        if self.side != side:
            self.side = side
            self.since = badge.ticks
            self.typed_at = None
        self.budget = (badge.ticks - self.since) // TYPE_MS
        self.caret = None

    def type(self, text, x, y, pen, cost=None, burst=1):
        """Draw as much of text as has been typed so far. cost, if given,
        makes the whole run appear at once for that many characters' time
        (rules, which nobody types one key at a time). burst types that many
        characters in each character's time, for a quick run like a dot
        leader sweeping across."""
        if self.budget <= 0:
            return
        if cost is None:
            shown = text[:self.budget * burst]
            self.budget -= -(-len(text) // burst)
        else:
            shown = text
            self.budget -= cost
        screen.pen = pen
        screen.text(shown, x, y)
        w, h = screen.measure_text(shown)
        self.caret = (x + w + 1, y, h)

    def draw_cursor(self):
        if self.caret and (badge.ticks // CURSOR_MS) % 2 == 0:
            x, y, h = self.caret
            screen.pen = GREY
            screen.rectangle(x, y + 1, CURSOR_W, h - 2)

    def header(self, text):
        # the title sits in a gap cut out of the top border
        screen.font = HEADER_FONT
        label = f"[ {text} ]"
        w, h = screen.measure_text(label)
        x = CX - w / 2
        y = CARD_Y - h / 2 + 1
        screen.pen = BLACK
        screen.rectangle(x - 2, CARD_Y - 1, w + 4, 5)
        self.header_brush.geometry(0, y, 0, y + h)
        screen.pen = self.header_brush
        screen.text(label, x, y)

    def field(self, label, value, x, y, width, next_y=None):
        """LABEL ...... value, with dot leaders filling the gap. A value too
        long for the row is cut short with '..'. Like rule(), the value runs
        to the row's end and the cursor then moves to the start of the next
        line, at next_y; with no next line (None) the value stops short to
        leave room for the cursor after it."""
        screen.font = FIELD_FONT
        if next_y is None:
            width -= CURSOR_W + 1
        label_w = screen.measure_text(label + " ")[0]
        room = width - label_w - 4
        if screen.measure_text(value)[0] > room:
            while value and screen.measure_text(value + "..")[0] > room:
                value = value[:-1]
            value = value.rstrip() + ".."
        value_w = screen.measure_text(value)[0]
        dot_w = screen.measure_text(".")[0] or 2
        dots = "." * max(2, int((width - label_w - value_w - 3) / dot_w))
        self.type(label, x, y, LIGHT_CYAN)
        self.type(dots, x + label_w, y, DARK_GREY, burst=4)
        done = self.budget >= len(value)
        self.type(value, x + width - value_w, y, WHITE)
        if done and next_y is not None and self.caret:
            self.caret = (x, next_y, self.caret[2])

    def rule(self, x, y, width, next_y=None):
        """A dashed line across the row. Like a terminal, the cursor then
        waits at the start of the next line, at next_y; with no room for one
        (next_y None) the line stops short to leave room for it alongside."""
        screen.font = FIELD_FONT
        dash_w = screen.measure_text("-")[0] or 4
        if next_y is None:
            width -= CURSOR_W + 1
        self.type("-" * int(width / dash_w), x, y, BLUE, cost=3)
        if next_y is not None and self.caret:
            self.caret = (x, next_y, self.caret[2])

    # -- faces --------------------------------------------------------------

    def draw_front(self):
        self.start_side("front")
        self.header(self.identity.name.upper())

        photo = self.photo
        screen.blit(photo, LEFT + 7, CARD_Y + 9)
        top = CARD_Y + 9 + photo.height

        # the QR code faces the photo from the right edge, at 2x for scanning
        if self.qr:
            size = self.qr.width * 2
            draw_scaled(self.qr, LEFT + CARD_W - 7 - size, CARD_Y + 7, 2)
            top = max(top, CARD_Y + 7 + size)

        # the name is already in the header; the details run full width
        # under the pictures. If they all fit, the hints take whatever room
        # is left; if not, they scroll.
        x = LEFT + 7
        width = CARD_W - 14
        y = top + 3
        limit = CARD_Y + CARD_H - 3      # first row the inner frame line covers
        screen.font = FIELD_FONT
        row_ink = screen.measure_text("X")[1]
        fits = max(1, int((limit - y - row_ink) // ROW_H) + 1)
        details = list(self.identity.details.items())
        if len(details) > fits:
            self.scroll_details(details, x, y, width, fits)
            return

        for label, value in details:
            below = y + ROW_H if y + ROW_H + row_ink <= limit else None
            self.field(label.upper(), value, x, y, width, below)
            y += ROW_H
        screen.font = FIELD_FONT
        hints = ("  Press A / C to turn pages.", "  Hold UP / DOWN: new look.")
        if y + 1 + row_ink <= limit:
            room = y + 10 + row_ink <= limit     # for a line under the rule
            self.rule(x, y + 1, width, y + 10 if room else None)
            y += 10
            for hint in hints:
                if y + row_ink > limit:
                    break
                self.type(hint, x, y, GREY)
                y += ROW_H
        self.draw_cursor()

    def scroll_details(self, details, x, top, width, fits):
        """More details than rows: type the first screenful, then scroll the
        list up a row at a time, round and round. Each scroll leaves an empty
        row at the bottom, and the next detail types itself into it."""
        # the window hugs the letters of the rows that fit whole, so the row
        # coming in shows only as it slides, never half-drawn at rest
        ink_top, ink_bottom = self.row_ink
        clip = screen.clip
        screen.clip = rect(LEFT + 3, top + ink_top - 1, CARD_W - 6,
                           (fits - 1) * ROW_H + ink_bottom - ink_top + 3)

        if self.typed_at is None:
            # still typing the first screenful
            for index in range(fits):
                label, value = details[index % len(details)]
                y = top + index * ROW_H
                self.field(label.upper(), value, x, y, width, y + ROW_H)
            if self.budget > 0:
                self.typed_at = badge.ticks    # the screenful is out
            self.draw_cursor()     # inside the window: under the last row it hides
            screen.clip = clip
            return

        # a pause after each row is typed, then a slide up, then the next row
        # types into the gap the slide left
        t = badge.ticks - self.typed_at - SCROLL_MS
        step, phase = divmod(max(t, 0), SCROLL_MS)
        sliding = t >= 0 and phase < SLIDE_MS
        if t < 0:
            first, offset, settled = 0, 0, fits
        elif sliding:
            first, offset, settled = step, ease(phase / SLIDE_MS) * ROW_H, fits
        else:
            first, offset, settled = step + 1, 0, fits - 1

        self.budget = 100_000                  # rows already typed show whole
        y = top - offset
        for index in range(settled):
            label, value = details[(first + index) % len(details)]
            row_y = y + index * ROW_H
            self.field(label.upper(), value, x, row_y, width, row_y + ROW_H)
        if settled < fits:
            self.budget = (phase - SLIDE_MS) // TYPE_MS
            self.caret = None
            label, value = details[(first + settled) % len(details)]
            row_y = y + settled * ROW_H
            self.field(label.upper(), value, x, row_y, width, row_y + ROW_H)
        if not sliding:
            self.draw_cursor()     # inside the window: under the last row it hides
        screen.clip = clip

    def draw_info(self):
        self.start_side("info")
        self.header("SYSTEM")
        x = LEFT + 7
        width = CARD_W - 14
        y = CARD_Y + 12
        for label, value in readings():
            self.field(label.upper(), value, x, y, width, y + 12)
            y += 12
        self.rule(x, y + 4, width, y + 16)
        self.type(">", x, y + 16, LIGHT_MAGENTA)
        self.draw_cursor()

    def draw_back(self):
        self.start_side("back")
        self.header("CONTACT")
        x = LEFT + 7
        width = CARD_W - 14
        y = CARD_Y + 12
        for key, handle in self.identity.socials.items():
            self.field(key.upper(), handle, x, y, width, y + 12)
            y += 12
        self.rule(x, y + 4, width, y + 16)
        self.type(">", x, y + 16, LIGHT_MAGENTA)
        self.draw_cursor()
