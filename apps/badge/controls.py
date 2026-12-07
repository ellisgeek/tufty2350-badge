"""Buttons to actions: short taps and long holds, alone or as chords.

Hand Controls a list of bindings once, then call update() every frame with
the buttons held right now and the time. It works out the rest:

  - A tap acts when its button comes back up, and only if the press was
    short (TAP_MS), so starting a hold never also taps.
  - A hold acts once, HOLD_MS after all its buttons went down; letting go
    early cancels it. update() returns how far through the furthest hold
    is, for a progress bar.
  - A chord outranks its parts. While every button of a hold is down, any
    tap or hold that uses only some of those buttons stands down: holding
    A + C never also taps A, and UP + DOWN never also fires the UP hold.

Buttons are whatever values the caller uses (the firmware's BUTTON_*
constants on the badge, strings in tests); nothing here touches the badge,
so it runs under plain Python too.
"""

HOLD_MS = 1000      # how long a hold takes to fire
TAP_MS = 400        # a press longer than this isn't a tap


class _Binding:
    def __init__(self, buttons, action, when):
        self.buttons = tuple(buttons)
        self.action = action
        self.when = when            # None, or a function saying whether it's live now
        self.down = None            # when its buttons were all down
        self.spoiled = False        # taps: a chord took this press over
        self.done = False           # holds: already fired this time

    def live(self):
        return self.when is None or self.when()

    def all_held(self, held):
        return all(button in held for button in self.buttons)

    def part_of(self, chord):
        """True if every one of this binding's buttons is in the (larger) chord."""
        return (len(self.buttons) < len(chord.buttons)
                and all(button in chord.buttons for button in self.buttons))


class tap(_Binding):
    """A short press of one button. when, if given, is checked as it fires."""

    def __init__(self, button, action, when=None):
        super().__init__((button,), action, when)


class hold(_Binding):
    """One or more buttons held together for HOLD_MS. when, if given, decides
    whether the hold counts at all (no progress bar either when it's off)."""

    def __init__(self, buttons, action, when=None):
        if not isinstance(buttons, (tuple, list)):
            buttons = (buttons,)
        super().__init__(buttons, action, when)


class Controls:
    def __init__(self, bindings, hold_ms=HOLD_MS, tap_ms=TAP_MS):
        self.taps = [b for b in bindings if isinstance(b, tap)]
        self.holds = [b for b in bindings if isinstance(b, hold)]
        self.hold_ms = hold_ms
        self.tap_ms = tap_ms
        self.held = set()

    def update(self, held, now):
        """Act on this frame's buttons. held is the set of buttons down right
        now; now is the time in ms. Returns the furthest hold's progress, 0-1
        (0 when none is under way)."""
        held = set(held)
        pressed = held - self.held
        released = self.held - held
        self.held = held

        # chords whose buttons are all down outrank anything made of their parts
        chords = [h for h in self.holds if len(h.buttons) > 1 and h.live() and h.all_held(held)]

        for binding in self.taps:
            button = binding.buttons[0]
            if button in pressed:
                binding.down = now
                binding.spoiled = False
            if any(binding.part_of(chord) for chord in chords):
                binding.spoiled = True
            if button in released:
                if (binding.down is not None and not binding.spoiled
                        and now - binding.down <= self.tap_ms and binding.live()):
                    binding.action()
                binding.down = None

        progress = 0
        for binding in self.holds:
            outranked = any(binding.part_of(chord) for chord in chords)
            if outranked or not binding.live() or not binding.all_held(held):
                binding.down = None
                binding.done = False
                continue
            if binding.down is None:
                binding.down = now
            if binding.done:
                continue
            t = (now - binding.down) / self.hold_ms
            if t >= 1:
                binding.done = True
                binding.action()
            else:
                progress = max(progress, t)
        return progress
