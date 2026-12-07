"""Selection, with fake looks, identities and storage instead of the badge."""

from selection import NAME, Selection


class Store:
    """State's load / save, in memory."""

    def __init__(self, saved=None):
        self.saved = saved
        self.saves = 0

    def load(self, name, data):
        assert name == NAME
        if self.saved:
            data.update(self.saved)

    def save(self, name, data):
        assert name == NAME
        self.saves += 1
        self.saved = {k: (dict(v) if isinstance(v, dict) else v) for k, v in data.items()}


class Clock:
    def __init__(self):
        self.now = 0

    def __call__(self):
        return self.now


class Identity:
    def __init__(self, key, photos):
        self.key = key
        self.photos = photos


ALEX = Identity("alex", ("a.png", "b.png", "c.png"))
SAM = Identity("sam", ("e.png",))


def look(key_):
    class FakeLook:
        key = key_
        photo_index = 0
        made = 0

        def __init__(self):
            type(self).made += 1
            self.entered = 0

        def set_identity(self, identity, photo_index):
            self.identity = identity
            self.photo_index = photo_index

        def enter(self):
            self.entered += 1

    return FakeLook


def selection(saved=None, minutes=5):
    looks = (look("tunnel"), look("nfo"))
    store, clock = Store(saved), Clock()
    s = Selection((ALEX, SAM), looks, store, clock, slideshow_minutes=minutes)
    return s, store, clock, looks


# -- starting up ---------------------------------------------------------------

def test_fresh_badge_starts_on_the_first_of_each():
    s, store, _, _ = selection()
    assert (s.identity.key, s.look.key) == ("alex", "tunnel")
    assert s.look.identity is ALEX
    assert s.look.entered == 1
    assert store.saves == 0


def test_resumes_what_was_saved():
    s, _, _, _ = selection({"identity": "sam", "look": "nfo", "photos": {}, "slideshow": True})
    assert (s.identity.key, s.look.key, s.slideshow) == ("sam", "nfo", True)


def test_unknown_saved_keys_fall_back_to_the_first():
    s, _, _, _ = selection({"identity": "gone", "look": "gone"})
    assert (s.identity.key, s.look.key) == ("alex", "tunnel")


# -- switching -----------------------------------------------------------------

def test_next_identity_updates_the_look_and_saves():
    s, store, _, _ = selection()
    s.next_identity()
    assert s.look.identity is SAM
    assert s.look.entered == 2
    assert store.saved["identity"] == "sam"


def test_looks_are_made_once_and_kept():
    s, store, _, looks = selection()
    s.step_look(1)
    s.step_look(1)
    s.step_look(-1)
    assert [cls.made for cls in looks] == [1, 1]
    assert store.saved["look"] == "nfo"


def test_a_kept_look_catches_up_with_the_identity():
    s, _, _, _ = selection()
    s.step_look(1)
    s.next_identity()
    s.step_look(1)
    assert s.look.key == "tunnel"
    assert s.look.identity is SAM


# -- photos --------------------------------------------------------------------

def test_step_photo_wraps_and_is_remembered_per_identity():
    s, store, _, _ = selection({"photos": {"alex": 2}})
    assert s.step_photo(1)
    assert s.look.photo_index == 0
    assert store.saved["photos"] == {"alex": 0}


def test_one_photo_cannot_step():
    s, store, _, _ = selection({"identity": "sam"})
    assert not s.step_photo(1)
    assert store.saves == 0


def test_unsaved_photo_is_picked_and_kept():
    s, _, _, _ = selection()
    first = s.photo_index
    assert first in range(3)
    assert s.photo_index == first


# -- slideshow -----------------------------------------------------------------

def test_slideshow_moves_on_after_the_interval_only_when_on():
    s, _, clock, _ = selection({"photos": {"alex": 0}}, minutes=1)
    clock.now = 60_000
    assert not s.tick()
    assert s.toggle_slideshow()
    clock.now += 59_999
    assert not s.tick()
    clock.now += 1
    assert s.tick()
    assert s.look.photo_index == 1
    assert not s.tick()


def test_a_manual_change_restarts_the_interval():
    s, _, clock, _ = selection({"photos": {"alex": 0}, "slideshow": True}, minutes=1)
    clock.now = 50_000
    s.step_photo(1)
    clock.now = 60_000
    assert not s.tick()
