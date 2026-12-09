# Deploy, pull and clean plan between two trees, and a failed deploy is fixed by deploying again

Deploy, pull and clean each worked out their own changes, sent MicroPython code to the badge themselves, and had drifted apart. We moved them into one module, `tools/lib/badgesync.py`, built around two trees with the same small interface (list with hashes, read, write, remove, make a folder). The badge tree works over serial and owns the read-write remount (see ADR 0003). The build tree writes through the build's links into our apps, and reports the paths git couldn't restore. One function plans a sync plan from either tree to the other: a deploy plans from the build to the badge, a pull from the badge to the build. A second function carries it out. A plan is a value, so `--dry-run` prints it, and tests check plans against in-memory trees. The same contract tests run against the real badge on request (`pytest -m badge`, inside `/system/.badgesync-test/`).

A failed deploy is not rolled back. Rolling back would mean reading every file before overwriting it, roughly doubling the time over serial. That protection isn't needed, because the next deploy compares hashes and repairs whatever the failed one left half done. If `/system` were ever beyond that, reflashing with the `-with-filesystem` image and deploying again always works (ADR 0004). A session always ends by resetting the badge, even when it fails.

## Consequences

- A half-finished deploy can leave some apps broken until the next deploy. The error lists what was done and what wasn't.
- If half-finished deploys turn out to hurt, writing every file under a temporary name and renaming them into place at the end can be added inside `apply` without changing the interface.
- Junk and ignore rules live in `badgesync`, the one place deploy, pull and clean all read them.
