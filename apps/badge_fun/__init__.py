import sys
import os
import math
from random import randrange

APP_DIR = "/system/apps/badge_fun"

sys.path.insert(0, APP_DIR)
os.chdir(APP_DIR)

from identities import IDENTITIES  # noqa: E402  (needs APP_DIR on sys.path first)
from looks import LOOKS  # noqa: E402
from looks.base import Look  # noqa: E402

screen.antialias = screen.X2

# The app shell: input, the card flip, and switching identity and look, which
# are independent. Who the badge shows lives in identities.py; how it draws
# them lives in looks/ (see looks/base.py).
#
#   A / C tap       previous / next face: front (photo and name), back
#                   (socials), then whatever else the look has (QR code,
#                   live readings)
#   B hold          the look's own action (tunnel: rainbow text)
#   UP / DOWN tap   previous / next photo, for identities with several
#   UP / DOWN hold  previous / next look
#   UP + DOWN hold  photo slideshow on / off: a new photo every
#                   SLIDESHOW_MINUTES
#   A + C hold      next identity (Alex <-> Sam)
#
# The holds take HOLD_MS and draw a bar filling along the bottom edge;
# letting go early cancels. Taps act on release, and only when short, so
# starting a hold never also turns a page or changes the photo.
#
# Identity, look, each identity's photo and the slideshow setting are all
# remembered in /state/badge_fun.json.

HOLD_MS = 1000      # how long a hold takes to fire
TAP_MS = 400        # a press longer than this isn't a tap
FLIP_SPEED = 95     # ms per third of the flip animation
SLIDESHOW_MINUTES = 5
NOTICE_MS = 1500    # how long a notice (e.g. "slideshow on") stays up

settings: dict = {   # mixed values, as saved in JSON
    "identity": IDENTITIES[0].key,
    "look": LOOKS[0].key,
    "photos": {},          # identity key -> index into its photos
    "slideshow": False,
}
State.load("badge_fun", settings)


def index_of(options, key):
    return next((i for i, option in enumerate(options) if option.key == key), 0)


identity_index = index_of(IDENTITIES, settings["identity"])
look_index = index_of(LOOKS, settings["look"])

_looks: "dict[str, Look]" = {}


def photo_index() -> int:
    """The current identity's chosen photo; a random one if none is saved."""
    identity = IDENTITIES[identity_index]
    photos = settings["photos"]
    if identity.key not in photos:
        photos[identity.key] = randrange(len(identity.photos))
    return photos[identity.key] % len(identity.photos)


def current_look() -> Look:
    """The selected look, created on first use and kept, and switched to the
    selected identity and photo if it isn't showing them."""
    cls = LOOKS[look_index]
    if cls.key not in _looks:
        _looks[cls.key] = cls()
    look = _looks[cls.key]
    identity = IDENTITIES[identity_index]
    photo = photo_index()
    if getattr(look, "identity", None) is not identity or look.photo_index != photo:
        look.set_identity(identity, photo)
    return look


look = current_look()
look.enter()

face = 0                # index into look.faces
flip_start = None       # badge.ticks when the current flip began, None if not flipping
b_down = None           # badge.ticks when B went down, None while it's up
b_held = False          # this B press has already fired on_hold_b
photo_since = badge.ticks   # when the photo last changed, for the slideshow
notice = None           # (text, badge.ticks shown) for a brief message


def flip(step=1, to=None):
    """Start the flip animation, landing `step` faces on (or on face `to`)."""
    global flip_start, face
    flip_start = badge.ticks
    face = (face + step) % len(look.faces) if to is None else to


def save():
    settings["identity"] = IDENTITIES[identity_index].key
    settings["look"] = look.key
    State.save("badge_fun", settings)


def switched():
    """After the identity or look changes: save, and flip to the new front."""
    global look, b_down, photo_since
    look = current_look()
    look.enter()
    save()
    b_down = None
    photo_since = badge.ticks
    flip(to=0)


def step_photo(step):
    """Show the identity's next (or previous) photo, on the front."""
    global look, photo_since
    identity = IDENTITIES[identity_index]
    if len(identity.photos) < 2:
        return
    settings["photos"][identity.key] = (photo_index() + step) % len(identity.photos)
    look = current_look()
    save()
    photo_since = badge.ticks
    if face != 0:
        flip(to=0)


def toggle_slideshow():
    global photo_since, notice
    settings["slideshow"] = not settings["slideshow"]
    save()
    photo_since = badge.ticks
    state = f"every {SLIDESHOW_MINUTES} min" if settings["slideshow"] else "off"
    notice = (f"slideshow {state}", badge.ticks)


def slideshow():
    if settings["slideshow"] and badge.ticks - photo_since >= SLIDESHOW_MINUTES * 60_000:
        step_photo(1)


def next_identity():
    global identity_index
    identity_index = (identity_index + 1) % len(IDENTITIES)
    switched()


def step_look(step):
    global look_index
    look_index = (look_index + step) % len(LOOKS)
    switched()


class Hold:
    """Buttons held together for HOLD_MS fire an action, once per hold."""

    def __init__(self, buttons, action):
        self.buttons = buttons
        self.action = action
        self.down = None    # badge.ticks when they were all down
        self.done = False   # this hold has already fired

    @property
    def active(self) -> bool:
        return self.down is not None

    def update(self, blocked=False) -> float:
        """How far through the hold this is, 0-1 (0 when not holding, or
        once it has fired)."""
        if blocked or not all(badge.held(button) for button in self.buttons):
            self.down = None
            self.done = False
            return 0
        if self.down is None:
            self.down = badge.ticks
        if self.done:
            return 0
        progress = (badge.ticks - self.down) / HOLD_MS
        if progress >= 1:
            self.done = True
            self.action()
            return 0
        return progress


class Tap:
    """A short press, acted on when the button comes back up."""

    def __init__(self, button, action):
        self.button = button
        self.action = action
        self.down = None
        self.spoiled = False   # part of a combo this time

    def update(self, spoil=False):
        if badge.pressed(self.button):
            self.down = badge.ticks
            self.spoiled = False
        if spoil:
            self.spoiled = True
        if badge.released(self.button):
            if (self.down is not None and not self.spoiled
                    and badge.ticks - self.down <= TAP_MS):
                self.action()
            self.down = None


identity_hold = Hold((BUTTON_A, BUTTON_C), next_identity)
slideshow_hold = Hold((BUTTON_UP, BUTTON_DOWN), toggle_slideshow)
previous_look = Hold((BUTTON_UP,), lambda: step_look(-1))
next_look = Hold((BUTTON_DOWN,), lambda: step_look(1))
previous_face = Tap(BUTTON_A, lambda: flip(-1))
next_face = Tap(BUTTON_C, flip)
previous_photo = Tap(BUTTON_UP, lambda: step_photo(-1))
next_photo = Tap(BUTTON_DOWN, lambda: step_photo(1))


def handle_b():
    """B does nothing on its own; held, it's the look's own action."""
    global b_down, b_held
    if not look.uses_b_hold:
        return
    if badge.pressed(BUTTON_B):
        b_down = badge.ticks
        b_held = False
    if (b_down is not None and not b_held and badge.held(BUTTON_B)
            and badge.ticks - b_down >= HOLD_MS):
        b_held = True
        look.on_hold_b()
    if badge.released(BUTTON_B):
        b_down = None


def handle_input() -> float:
    """Every control, once a frame. Returns the progress of whichever hold is
    under way, for the bar."""
    progress = identity_hold.update()
    previous_face.update(spoil=identity_hold.active)
    next_face.update(spoil=identity_hold.active)
    # UP and DOWN together are the slideshow switch, not either look hold
    progress = max(progress, slideshow_hold.update())
    both = slideshow_hold.active
    progress = max(progress, previous_look.update(blocked=both), next_look.update(blocked=both))
    previous_photo.update(spoil=both)
    next_photo.update(spoil=both)
    handle_b()
    return progress


def draw_notice():
    """A brief message in a box at the bottom of the screen."""
    global notice
    if notice is None:
        return
    text, shown = notice
    if badge.ticks - shown > NOTICE_MS:
        notice = None
        return
    screen.font = font.winds
    w, h = screen.measure_text(text)
    x = (screen.width - w) / 2
    y = screen.height - h - 8
    screen.pen = color.rgb(0, 0, 0, 200)
    screen.rectangle(x - 4, y - 2, w + 8, h + 4)
    screen.pen = color.rgb(255, 255, 255)
    screen.text(text, x, y)


def draw_progress(progress: float):
    """A bar along the bottom edge while a hold is under way."""
    if progress <= 0.1:   # not yet: a brief press shouldn't flash it
        return
    w = screen.width * progress
    screen.pen = color.rgb(0, 0, 0, 160)
    screen.rectangle(0, screen.height - 4, screen.width, 4)
    screen.pen = color.rgb(255, 255, 255)
    screen.rectangle(0, screen.height - 3, w, 2)


def card_width() -> float:
    """1 normally; swings through -1 and back while flipping."""
    global flip_start
    if flip_start is None:
        return 1
    frame = badge.ticks - flip_start
    if frame > FLIP_SPEED * 3:
        flip_start = None
        return 1
    width = round(math.cos(frame / FLIP_SPEED) * 3) / 3
    # never zero, or the card disappears
    return max(0.1, width) if width > 0 else min(-0.1, width)


def init():
    pass


def update():
    progress = handle_input()
    slideshow()

    look.draw_background()
    look.draw_card(card_width())
    if flip_start is None:
        faces = look.faces
        getattr(look, "draw_" + faces[face % len(faces)])()
    look.draw_overlay()
    draw_notice()
    draw_progress(progress)


def on_exit():
    pass


run(update)
