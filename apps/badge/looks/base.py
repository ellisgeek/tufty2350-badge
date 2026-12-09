"""What a look is. The app shell (badge/__init__.py) owns input, the
flip animation and switching; a look owns how the badge is drawn. Who the
badge says you are is separate (identity.py): any look can show any
identity.

To add a look: subclass Look in its own module under looks/, fill in the
three drawing hooks, and add the class to LOOKS in looks/__init__.py.
Anything derived from the identity (a filtered photo, scroller text) goes
in prepare(), which runs again whenever the identity changes. Override
draw_front / draw_back only if the layout itself should change; the
defaults lay out the photo, name, subtitle and socials inside the look's
card (a rect). A look with its own card size or place sets card, and the
flip and every default face follow it.
"""

import time

import sensors
from identity import Identity

CX = screen.width / 2
CY = screen.height / 2

# The default ID card, centred horizontally.
CARD_W = 140
CARD_H = 100
CARD_Y = 10

large_font = font.nope
small_font = font.winds

_icons: "dict[str, image]" = {}


def social_icon(key: str) -> image:
    """An icon from assets/socials/, loaded once and shared between looks."""
    if key not in _icons:
        _icons[key] = image.load(f"assets/socials/{key}.png")
    return _icons[key]


def filtered(photo: image, *filters, background: "color | None" = None) -> image:
    """A 32-bit copy of photo with image filters applied, e.g.
    filtered(p, lambda i: i.c64()). Palettised PNGs can't be drawn into, so
    effects always go on a copy.

    Filters work on solid colour and fill in transparent pixels (a dither
    speckles them, a palette mapping paints them), so the result takes its
    transparency back from photo afterwards. background is what the filters
    see behind the photo: it decides how the edges blend, not what shows."""
    w, h = photo.width, photo.height
    work = image(w, h)
    if background is not None:
        work.pen = background
        work.rectangle(0, 0, w, h)
    work.blit(photo, 0, 0)
    for apply in filters:
        apply(work)

    out = image(w, h)   # starts fully transparent
    for y in range(h):
        for x in range(w):
            alpha = photo.get(x, y).a
            if alpha:
                c = work.get(x, y)
                out.pen = color.rgb(c.r, c.g, c.b, alpha)
                out.put(x, y)
    return out


def qr_code(link: str, light: color, dark: color) -> image:
    """A QR code for link, recoloured. Keep light much lighter than dark, the
    way round a phone expects, or it won't scan."""
    code = image.qr(link, image.QR_LOW, 2)   # 2-module quiet zone included
    palette = code.palette
    if palette:
        palette[:] = [light if entry.luminance > 0.5 else dark for entry in palette]
    return code


DETAIL_MS = 10000     # how long each detail stays up under the name

READINGS_MS = 3000   # how often live readings refresh (the battery read is slow)
_readings: "list[tuple[str, str]]" = []
_readings_at = None


def readings() -> "list[tuple[str, str]]":
    """Live badge readings as (label, value) rows: clock, battery, light.
    Cached for READINGS_MS and shared between looks."""
    global _readings, _readings_at
    now = badge.ticks
    if _readings_at is not None and now - _readings_at < READINGS_MS:
        return _readings
    _readings_at = now

    rows = []
    year, month, day, hour, minute, second = time.localtime()[:6]
    if year >= 2025:   # older means the clock was never set (see badgeware/rtc.py)
        rows.append(("time", f"{hour:02}:{minute:02}:{second:02}"))
        rows.append(("date", f"{year}-{month:02}-{day:02}"))
    else:
        rows.append(("time", "not set"))

    try:
        volts = sensors.battery_voltage()
        level = f"{sensors.level_from_voltage(volts)}% {volts:.2f}V"
        if badge.is_charging():
            level += " charging"
        elif badge.usb_connected():
            level += " on usb"
        rows.append(("battery", level))
    except Exception:  # noqa: BLE001 - simulators lack machine.mem32 / ADC pins
        rows.append(("battery", "unknown"))

    try:
        lux, saturated = sensors.light_lux()
        rows.append(("light", f"{'>' if saturated else ''}{lux:.0f} lx"))
    except Exception:  # noqa: BLE001 - simulators lack the ADC pins
        pass

    _readings = rows
    return rows


def ink_rows(text: str, text_font) -> "tuple[int, int]":
    """The first and last rows text actually inks in text_font, measured
    from the y it's drawn at. Pixel fonts leave blank rows in their cells
    (above caps, below for descenders), so a cell's height is a poor guide
    to where letters visibly start and end. Renders once offscreen; call it
    when preparing a layout, not every frame."""
    screen.font = text_font
    w, h = screen.measure_text(text)
    scratch = image(int(w) + 1, int(h) + 1)
    scratch.font = text_font
    scratch.pen = color.rgb(255, 255, 255)
    scratch.text(text, 0, 0)
    inked = [y for y in range(scratch.height)
             if any(scratch.get(x, y).a for x in range(scratch.width))]
    return (inked[0], inked[-1]) if inked else (0, int(h) - 1)


def image_ink_rows(img: image) -> "tuple[int, int]":
    """The first and last rows of img with anything visible in them, so a
    picture with transparent margins can be centred on what shows."""
    inked = [y for y in range(img.height) if any(img.get(x, y).a for x in range(img.width))]
    return (inked[0], inked[-1]) if inked else (0, img.height - 1)


def ease(t: float) -> float:
    """Smoothstep: 0 to 1, slow at both ends."""
    return t * t * (3 - 2 * t)


def draw_scaled(img: image, x: float, y: float, scale: int) -> None:
    """Blit img at a whole-number scale with hard pixel edges."""
    screen.blit(img, rect(0, 0, img.width, img.height),
                rect(x, y, img.width * scale, img.height * scale), image.NEAREST)


class Look:
    # Saved to /state to remember the look between launches; keep it stable.
    key = ""

    # True if the look does something on a long B press (on_hold_b).
    uses_b_hold = False

    # Where the card sits. The flip turns it about its centre, and the
    # default faces lay out inside it; a look with its own card sets this.
    card = rect(CX - CARD_W / 2, CARD_Y, CARD_W, CARD_H)

    # QR colours (see qr_code).
    qr_light = color.rgb(255, 255, 255)
    qr_dark = color.rgb(0, 0, 0)

    # Set by set_identity before the first draw.
    identity: Identity
    photo: image
    qr: "image | None" = None
    photo_index = 0
    lines: "list[str]" = [""]

    # how long the change from one detail to the next takes (see detail())
    detail_transition_ms = 450
    roll_font = None
    roll = (0, 0)

    def set_identity(self, identity: Identity, photo_index: int = 0) -> None:
        """Show identity, with its photo number photo_index."""
        self.identity = identity
        self.photo_index = photo_index % len(identity.photos)
        self.photo = image.load(identity.photos[self.photo_index])
        self.qr = qr_code(identity.qr, self.qr_light, self.qr_dark) if identity.qr else None
        self.lines = identity.detail_lines()
        self.roll_font = None
        self.prepare()

    def detail(self) -> "tuple[str, str | None, float]":
        """The detail line to show now, the one it's replacing, and how far
        through the change it is (0-1). The previous line is None once the
        change is over, or when there's only one detail to show."""
        lines = self.lines
        if len(lines) == 1:
            return lines[0], None, 1
        now = badge.ticks
        index = now // DETAIL_MS % len(lines)
        t = (now % DETAIL_MS) / self.detail_transition_ms
        if t >= 1:
            return lines[index], None, 1
        return lines[index], lines[index - 1], t

    @property
    def faces(self) -> "tuple[str, ...]":
        """The card's faces in the order A / C step through them: draw_<face>."""
        return ("front", "back", "qr", "info") if self.qr else ("front", "back", "info")

    # -- hooks every look fills in ------------------------------------------

    def draw_background(self) -> None:
        """Fill the whole screen."""
        raise NotImplementedError

    def draw_card(self, width: float) -> None:
        """The card body. width runs 1 to -1 and back during a flip; scale
        horizontally by it (flip_transform does)."""
        raise NotImplementedError

    def text(self, text: str, x: float, y: float) -> None:
        """Draw text in the look's style, in the current font."""
        raise NotImplementedError

    # -- optional hooks -------------------------------------------------------

    def prepare(self) -> None:
        """Derive whatever depends on self.identity / self.photo."""

    def enter(self) -> None:
        """Called each time the look becomes active."""

    def on_hold_b(self) -> None:
        """B held for a second (only if uses_b_hold)."""

    def draw_overlay(self) -> None:
        """Drawn last, over the card, even mid-flip: scrollers, scanlines."""

    # -- layout ----------------------------------------------------------------

    def flip_transform(self, width: float) -> mat3:
        """Places a card-sized shape built at (0, 0) on the card, scaled
        horizontally about its centre by the flip's width."""
        card = self.card
        return mat3().translate(card.x + card.w / 2, card.y).scale(width, 1).translate(-card.w / 2, 0)

    def center_text(self, text: str, y: float) -> None:
        w, _ = screen.measure_text(text)
        self.text(text, CX - w / 2, y)

    def draw_front(self) -> None:
        screen.font = large_font
        top = self.card.y
        screen.blit(self.photo, vec2(CX - self.photo.width / 2, top + 10))
        photo_y = top + 15 + self.photo.height
        self.center_text(self.identity.name, photo_y)
        screen.font = small_font
        self.draw_subtitle(photo_y + 12)

    def draw_subtitle(self, y: float) -> None:
        """The detail line under the name, in the current font. By default a
        change rolls the old line up and out of a window as the new one rolls
        in, like an odometer; looks override it with their own effect."""
        text, previous, t = self.detail()
        if previous is None:
            self.center_text(text, y)
            return
        top, bottom = self.roll_rows()
        h = bottom - top + 3                      # one row either side, and a shadow
        clip = screen.clip
        screen.clip = rect(0, y + top - 1, screen.width, h)
        shift = h * ease(t)
        self.center_text(previous, y - shift)
        self.center_text(text, y + h - shift)
        screen.clip = clip

    def roll_rows(self) -> "tuple[int, int]":
        """The rows the detail lines ink in the current font, so the roll's
        window hugs the letters and not the font's padded cell. Measured once
        per identity and font."""
        text_font = screen.font
        if text_font is not None and self.roll_font is not text_font:
            rows = [ink_rows(line, text_font) for line in self.lines]
            screen.font = text_font
            self.roll = (min(r[0] for r in rows), max(r[1] for r in rows))
            self.roll_font = text_font
        return self.roll

    def draw_qr(self) -> None:
        """The QR code as large as fits the card, the link under it."""
        if not self.qr:
            return
        link = self.identity.qr or ""
        caption = link.split("://", 1)[-1]
        screen.font = small_font
        caption_h = screen.measure_text(caption)[1]
        room = self.card.h - caption_h - 12
        scale = max(1, int(room // self.qr.height))
        size = self.qr.width * scale
        top = self.card.y + 4 + (room - size) / 2
        draw_scaled(self.qr, CX - size / 2, top, scale)
        self.center_text(caption, top + size + 3)

    def draw_info(self) -> None:
        """Live readings, one label and value per row."""
        rows = readings()
        screen.font = small_font
        # values line up one gap after the widest label
        x = self.card.x + 10
        value_x = x + max(screen.measure_text(label.upper())[0] for label, _ in rows) + 6
        y = self.card.y + 12
        for label, value in rows:
            screen.font = small_font
            self.text(label.upper(), x, y + 2)
            screen.font = large_font
            self.text(value, value_x, y)
            y += 16

    def draw_back(self) -> None:
        x = self.card.x + 10
        y = self.card.y + 12
        for key, handle in self.identity.socials.items():
            screen.pen = color.rgb(100, 100, 100)
            screen.shape(shape.rounded_rectangle(x, y, 17, 17, 3))
            screen.blit(social_icon(key), vec2(x, y))
            # long handles drop to the small font to fit the card
            if len(handle) >= 15:
                screen.font = small_font
                self.text(handle, x + 20, y + 2)
            else:
                screen.font = large_font
                self.text(handle, x + 20, y + 1)
            y += 21
