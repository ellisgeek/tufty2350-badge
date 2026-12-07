"""What the badge is showing: which identity, in which look, with which
photo, and whether the photos change on their own. Remembered between
launches.

    selection = Selection(IDENTITIES, LOOKS, State, clock=lambda: badge.ticks)
    selection.look            # the Look to draw, already showing the identity
    selection.next_identity() # and step_look(n), step_photo(n), toggle_slideshow()
    selection.tick()          # once a frame: runs the slideshow

Looks are created on first use and kept, so switching back to one is
instant. Whenever the identity, look or photo changes, the look is brought
up to date and the choice is saved through store (the firmware's State on
the badge; anything with the same load / save in tests).

Nothing here touches the screen or the buttons, so it runs under plain
Python too.
"""

from random import randrange

NAME = "badge"          # the /state file
SLIDESHOW_MINUTES = 5


class Selection:
    def __init__(self, identities, looks, store, clock, slideshow_minutes=SLIDESHOW_MINUTES):
        self.identities = identities
        self.looks = looks
        self.store = store
        self.clock = clock
        self.slideshow_ms = slideshow_minutes * 60_000
        self.settings: dict = {       # mixed values, as saved in JSON
            "identity": identities[0].key,
            "look": looks[0].key,
            "photos": {},       # identity key -> index into its photos
            "slideshow": False,
        }
        store.load(NAME, self.settings)
        self.identity_index = _index_of(identities, self.settings["identity"])
        self.look_index = _index_of(looks, self.settings["look"])
        self.made = {}                  # look key -> Look, created on first use
        self.photo_since = clock()      # when the photo last changed, for the slideshow
        self._show(entered=True, save=False)    # nothing changed yet: no flash write

    # -- what's showing ---------------------------------------------------------

    @property
    def identity(self):
        return self.identities[self.identity_index]

    @property
    def slideshow(self):
        return self.settings["slideshow"]

    @property
    def photo_index(self):
        """The identity's chosen photo; a random one, from now on, if none is
        saved yet."""
        identity = self.identity
        photos = self.settings["photos"]
        if identity.key not in photos:
            photos[identity.key] = randrange(len(identity.photos))
        return photos[identity.key] % len(identity.photos)

    # -- changing it --------------------------------------------------------------

    def next_identity(self):
        self.identity_index = (self.identity_index + 1) % len(self.identities)
        self._show(entered=True)

    def step_look(self, step):
        self.look_index = (self.look_index + step) % len(self.looks)
        self._show(entered=True)

    def step_photo(self, step):
        """Show the identity's next (or previous) photo. False, and nothing
        happens, if it has only one."""
        identity = self.identity
        if len(identity.photos) < 2:
            return False
        self.settings["photos"][identity.key] = (self.photo_index + step) % len(identity.photos)
        self._show()
        return True

    def toggle_slideshow(self):
        """Turn the slideshow on or off; returns whether it's now on."""
        self.settings["slideshow"] = not self.settings["slideshow"]
        self.photo_since = self.clock()
        self._save()
        return self.settings["slideshow"]

    def tick(self):
        """Once a frame. True if the slideshow just moved to the next photo."""
        if self.slideshow and self.clock() - self.photo_since >= self.slideshow_ms:
            return self.step_photo(1)
        return False

    # -- inside ---------------------------------------------------------------------

    def _show(self, entered=False, save=True):
        """Bring the look up to date with the identity and photo, and save.
        entered: the identity or look itself changed, so the look starts over."""
        cls = self.looks[self.look_index]
        if cls.key not in self.made:
            self.made[cls.key] = cls()
        look = self.made[cls.key]
        photo = self.photo_index
        if getattr(look, "identity", None) is not self.identity or look.photo_index != photo:
            look.set_identity(self.identity, photo)
        self.look = look
        self.photo_since = self.clock()
        if entered:
            look.enter()
        if save:
            self._save()

    def _save(self):
        self.settings["identity"] = self.identity.key
        self.settings["look"] = self.looks[self.look_index].key
        self.store.save(NAME, self.settings)


def _index_of(options, key):
    return next((i for i, option in enumerate(options) if option.key == key), 0)
