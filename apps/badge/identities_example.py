"""Example identities, used when there's no identities.py. Copy this file
to identities.py (which git ignores) and make it yours: photos are PNGs in
this folder, about 50 x 50. Holding A + C steps through IDENTITIES, in
order; the first is the default on a fresh badge. See identity.py."""

from collections import OrderedDict

from identity import Identity

ALEX = Identity(
    "alex",
    "Alex Example",
    OrderedDict([
        ("Species", "Fox"),
        ("Pronouns", "they/them"),
    ]),
    ("placeholder.png",),
    OrderedDict([
        ("bluesky", "alex.example.com"),
        ("instagram", "alex.example"),
    ]),
    qr="https://example.com",
)

SAM = Identity(
    "sam",
    "Sam Sample",
    OrderedDict([
        ("Company", "Example Co"),
        ("Role", "Engineer"),
        ("Location", "Anytown"),
        ("Coffee", "not enough"),
    ]),
    ("placeholder.png",),
    OrderedDict([
        ("github", "samsample"),
    ]),
    qr="https://example.com/sam",
)

IDENTITIES = (ALEX, SAM)
