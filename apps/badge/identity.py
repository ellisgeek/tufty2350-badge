"""Who the badge says you are, separate from how it looks (looks/): any
look can show any identity. Your identities go in identities.py (not in git;
copy identities_example.py to start)."""

from collections import OrderedDict


class Identity:
    def __init__(self, key: str, name: str, details: "OrderedDict[str, str]",
                 photos: "tuple[str, ...]", socials: "OrderedDict[str, str]",
                 qr: "str | None" = None):
        self.key = key            # saved to /state; keep it stable
        self.name = name
        # label -> value, e.g. species or role. Cards show the first one under
        # the name; looks with room for more (NFO) list them all.
        self.details = details
        # UP / DOWN step through these; the choice is remembered, and an
        # identity with none chosen yet starts on a random one
        self.photos = photos
        self.socials = socials    # icon name in assets/socials/ -> handle
        # A link to show as a QR code (its own card face, or on the NFO's
        # front). Keep it short: up to 32 characters fits the smallest code
        # that holds a URL at 2x scale. None for no QR.
        self.qr = qr

    def detail_lines(self) -> "list[str]":
        """Every detail as a labelled line to show on its own, since "not
        enough" means little without "coffee"."""
        return [f"{label}: {value}" for label, value in self.details.items()] or [""]
