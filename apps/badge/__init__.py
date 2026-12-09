import sys
import os
import math

APP_DIR = "/system/apps/badge"

sys.path.insert(0, APP_DIR)
os.chdir(APP_DIR)

from controls import Controls, hold, tap  # noqa: E402  (needs APP_DIR on sys.path first)
try:
    from identities import IDENTITIES  # noqa: E402  (yours, not in git)
except ImportError:
    from identities_example import IDENTITIES  # noqa: E402
from looks import LOOKS  # noqa: E402
from selection import SLIDESHOW_MINUTES, Selection  # noqa: E402

screen.antialias = screen.X2

# The app shell: draws the selected look and runs the card flip. Who the
# badge shows lives in identities.py (or identities_example.py), how it
# draws them in looks/ (see looks/base.py), which one is showing in
# selection.py, and how presses become actions in controls.py.
#
#   A / C tap       previous / next face: front (photo and name), back
#                   (socials), then whatever else the look has (QR code,
#                   live readings)
#   B hold          the look's own action, if it has one (glass looks:
#                   next palette; tunnel: next hue, then rainbow text)
#   UP / DOWN tap   previous / next photo, for identities with several
#   UP / DOWN hold  previous / next look
#   UP + DOWN hold  photo slideshow on / off: a new photo every
#                   SLIDESHOW_MINUTES
#   A + C hold      next identity
#   HOME hold       back to the menu (a tap does nothing, so a bump in a
#                   pocket or lanyard doesn't quit)
#
# Holds draw a bar filling along the bottom edge; letting go early cancels.
# Identity, look, each identity's photo and the slideshow setting are all
# remembered in /state/badge.json.

FLIP_SPEED = 95     # ms per third of the flip animation
NOTICE_MS = 1500    # how long a notice (e.g. "slideshow on") stays up
BUTTONS = (BUTTON_A, BUTTON_B, BUTTON_C, BUTTON_UP, BUTTON_DOWN, BUTTON_HOME)

# launch() makes any HOME press quit straight away, through an interrupt it
# set up before importing us. Take it off; the HOME hold below quits instead.
try:
    BUTTON_HOME.irq(None)
except Exception:  # noqa: BLE001  (the simulator's pins may not do interrupts)
    pass

selection = Selection(IDENTITIES, LOOKS, State, clock=lambda: badge.ticks)

face = 0                # index into the look's faces
flip_start = None       # badge.ticks when the current flip began, None if not flipping
notice = None           # (text, badge.ticks shown) for a brief message


def flip(step=1, to=None):
    """Start the flip animation, landing `step` faces on (or on face `to`)."""
    global flip_start, face
    flip_start = badge.ticks
    face = (face + step) % len(selection.look.faces) if to is None else to


def next_identity():
    selection.next_identity()
    flip(to=0)


def step_look(step):
    selection.step_look(step)
    flip(to=0)


def step_photo(step):
    if selection.step_photo(step) and face != 0:
        flip(to=0)


def toggle_slideshow():
    global notice
    state = f"every {SLIDESHOW_MINUTES} min" if selection.toggle_slideshow() else "off"
    notice = (f"slideshow {state}", badge.ticks)


controls = Controls([
    tap(BUTTON_A, lambda: flip(-1)),
    tap(BUTTON_C, flip),
    tap(BUTTON_UP, lambda: step_photo(-1)),
    tap(BUTTON_DOWN, lambda: step_photo(1)),
    hold(BUTTON_UP, lambda: step_look(-1)),
    hold(BUTTON_DOWN, lambda: step_look(1)),
    hold((BUTTON_UP, BUTTON_DOWN), toggle_slideshow),
    hold((BUTTON_A, BUTTON_C), next_identity),
    hold(BUTTON_B, lambda: selection.look.on_hold_b(), when=lambda: selection.look.uses_b_hold),
    hold(BUTTON_HOME, reset),   # firmware reset(): waits for HOME to come up, then reboots to the menu
])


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
    progress = controls.update([b for b in BUTTONS if badge.held(b)], badge.ticks)
    if selection.tick() and face != 0:
        flip(to=0)

    look = selection.look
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
