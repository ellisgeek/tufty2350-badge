"""Build system/, the badge's /system as this repo wants it (see
tools/lib/build.py for what goes in it).

  uv run assemble           rebuild system/ if anything it's made from changed
  uv run assemble --force   rebuild it anyway
"""

import sys

from tools.lib.build import assemble


def main() -> None:
    if set(sys.argv[1:]) - {"--force", "--quiet"}:
        print(__doc__.split("\n\n", 1)[1].strip("\n"))
        sys.exit(1)
    assemble(force="--force" in sys.argv, quiet="--quiet" in sys.argv)


if __name__ == "__main__":
    main()
