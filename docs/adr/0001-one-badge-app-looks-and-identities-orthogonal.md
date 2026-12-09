# One Badge app, with looks and identities chosen independently

The badge started with two apps, `badge_boring_human` (the stock ID card filled in) and `badge_fun` (a fancier variant), each hard-wiring both who it showed and how it drew them. We folded them into a single Badge app where any look can show any identity, and each is switched and remembered on its own (`cb4da9f`). Pimoroni's own approach, one app per badge design, would have meant one more app every time we added a look or a person, and no way to show one identity in a different style without duplicating it.

## Consequences

- A look must cope with any identity: any number of details, photos and socials, with or without a QR link.
- Identities live in one place (`identities.py`), apart from looks, which is what later let them be kept out of git.
- The saved selection in `/state/badge.json` refers to identities and looks by stable keys, so renaming a key loses that part of the selection on badges that saved it.
