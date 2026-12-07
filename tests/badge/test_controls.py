"""Controls, driven by scripted button frames instead of the badge."""

from controls import HOLD_MS, TAP_MS, Controls, hold, tap


class Script:
    """Runs a Controls through frames 10 ms apart and records what fired."""

    FRAME_MS = 10

    def __init__(self, *bindings_of):
        self.fired = []
        self.now = 0
        self.progress = 0.0
        self.controls = Controls([make(self.fired) for make in bindings_of])

    def frames(self, held, ms):
        for _ in range(ms // self.FRAME_MS):
            self.progress = self.controls.update(held, self.now)
            self.now += self.FRAME_MS
        return self


def tap_on(button, name, when=None):
    return lambda fired: tap(button, lambda: fired.append(name), when=when)


def hold_on(buttons, name, when=None):
    return lambda fired: hold(buttons, lambda: fired.append(name), when=when)


BADGE = (
    tap_on("A", "prev face"),
    tap_on("C", "next face"),
    tap_on("UP", "prev photo"),
    tap_on("DOWN", "next photo"),
    hold_on("UP", "prev look"),
    hold_on("DOWN", "next look"),
    hold_on(("UP", "DOWN"), "slideshow"),
    hold_on(("A", "C"), "next identity"),
)


# -- taps ----------------------------------------------------------------------

def test_short_press_fires_on_release():
    s = Script(*BADGE).frames({"A"}, 100)
    assert s.fired == []
    s.frames(set(), 20)
    assert s.fired == ["prev face"]


def test_long_press_is_not_a_tap():
    s = Script(*BADGE).frames({"A"}, TAP_MS + 50).frames(set(), 20)
    assert s.fired == []


def test_tap_when_is_checked_as_it_fires():
    live = [False]
    s = Script(tap_on("B", "b", when=lambda: live[0])).frames({"B"}, 50).frames(set(), 20)
    assert s.fired == []
    live[0] = True
    s.frames({"B"}, 50).frames(set(), 20)
    assert s.fired == ["b"]


# -- holds ---------------------------------------------------------------------

def test_hold_fires_once_after_hold_ms():
    s = Script(*BADGE).frames({"DOWN"}, HOLD_MS - 50)
    assert s.fired == []
    assert s.progress > 0.9
    s.frames({"DOWN"}, 2000)
    assert s.fired == ["next look"]
    assert s.progress == 0


def test_letting_go_early_cancels():
    s = Script(*BADGE).frames({"DOWN"}, HOLD_MS // 2).frames(set(), 20)
    s.frames({"DOWN"}, HOLD_MS // 2).frames(set(), 20)
    assert s.fired == []


def test_hold_then_release_does_not_tap():
    s = Script(*BADGE).frames({"UP"}, HOLD_MS + 50).frames(set(), 20)
    assert s.fired == ["prev look"]


def test_hold_when_off_means_no_progress():
    s = Script(hold_on("B", "rainbow", when=lambda: False)).frames({"B"}, HOLD_MS + 50)
    assert (s.fired, s.progress) == ([], 0)


# -- chords --------------------------------------------------------------------

def test_chord_spoils_the_taps_of_its_buttons():
    s = Script(*BADGE).frames({"A"}, 30).frames({"A", "C"}, 100).frames(set(), 20)
    assert s.fired == []


def test_chord_fires_and_its_parts_dont():
    s = Script(*BADGE).frames({"UP"}, 50).frames({"UP", "DOWN"}, HOLD_MS + 500).frames(set(), 20)
    assert s.fired == ["slideshow"]


def test_identity_chord():
    s = Script(*BADGE).frames({"A", "C"}, HOLD_MS + 50).frames({"C"}, 30).frames(set(), 20)
    assert s.fired == ["next identity"]


def test_part_hold_starts_over_once_the_chord_ends():
    s = Script(*BADGE).frames({"UP", "DOWN"}, 300).frames({"UP"}, HOLD_MS - 100)
    assert s.fired == []
    s.frames({"UP"}, 200)
    assert s.fired == ["prev look"]
