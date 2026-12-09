"""Run the badge in Pimoroni's Badgeware simulator (the one at try.badgewa.re),
with this repo's build in place of its demo apps. The engine and its two
front-ends live in tools/lib/simulator/.

The page, for people (port 8350):

  uv run sim serve [--port N]  serve the simulator at http://127.0.0.1:8350/; it
                               reloads on save
  uv run sim select <path>     show an app: a file or folder under apps/<app>/ (or
                               system/apps/<app>/), or anything else for the menu

The headless badge, for agents (port 8351; see .claude/skills/agent-sim/SKILL.md):

  uv run sim agent start [path] [--fresh] [--slowdown K]
                               (re)start on an app, or the menu with no path.
                               --fresh forgets /state. --slowdown: how many times
                               slower than this machine the badge runs (default 10)
  uv run sim agent screenshot [-o F] [--after MS] [--scale N]
                               save the screen as a PNG and print its path
  uv run sim agent press <btn>... [--ms N]
                               hold buttons together for N ms (default 150):
                               a b c up down home
  uv run sim agent hold [btn...]
                               hold buttons until the next hold; none = let go
  uv run sim agent log [--all] console output since the last `log` (or all)
  uv run sim agent status      app, frames, fps, held buttons, crash
  uv run sim agent stop

The two run separately, with their own ports and their own /state.
"""

from __future__ import annotations

import argparse
from pathlib import Path

from tools.lib.simulator import headless, page


def main() -> None:
    def port(p: argparse.ArgumentParser, default: int) -> argparse.ArgumentParser:
        p.add_argument("--port", type=int, default=default)
        return p

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    port(sub.add_parser("serve"), page.DEFAULT_PORT)
    port(sub.add_parser("select"), page.DEFAULT_PORT).add_argument("path", nargs="?", default="")

    agent = sub.add_parser("agent", help="the headless badge").add_subparsers(dest="verb", required=True)
    st = port(agent.add_parser("start"), headless.DEFAULT_PORT)
    st.add_argument("path", nargs="?", default="")
    st.add_argument("--fresh", action="store_true", help="start with an empty /state")
    st.add_argument("--slowdown", type=float, default=headless.SLOWDOWN,
                    help=f"CPU slowdown to match the badge (default {headless.SLOWDOWN})")
    shot = port(agent.add_parser("screenshot"), headless.DEFAULT_PORT)
    shot.add_argument("-o", "--out", type=Path, default=headless.SCREENSHOT)
    shot.add_argument("--after", type=int, default=0, metavar="MS", help="wait this long first")
    shot.add_argument("--scale", type=int, default=4)
    prs = port(agent.add_parser("press"), headless.DEFAULT_PORT)
    prs.add_argument("buttons", nargs="+", choices=headless.BUTTONS)
    prs.add_argument("--ms", type=int, default=150)
    port(agent.add_parser("hold"), headless.DEFAULT_PORT).add_argument(
        "buttons", nargs="*", choices=headless.BUTTONS)
    port(agent.add_parser("log"), headless.DEFAULT_PORT).add_argument("--all", action="store_true")
    port(agent.add_parser("status"), headless.DEFAULT_PORT)
    port(agent.add_parser("stop"), headless.DEFAULT_PORT)
    args = parser.parse_args()

    if args.command == "serve":
        page.serve(args.port)
    elif args.command == "select":
        page.select(args.path, args.port)
    else:
        {
            "start": lambda: headless.start(args.path, args.fresh, args.slowdown, args.port),
            "screenshot": lambda: headless.screenshot(args.out, args.after, args.scale, args.port),
            "press": lambda: headless.press(args.buttons, args.ms, args.port),
            "hold": lambda: headless.hold(args.buttons, args.port),
            "log": lambda: headless.log(args.all, args.port),
            "status": lambda: headless.status(args.port),
            "stop": lambda: headless.stop(),
        }[args.verb]()


if __name__ == "__main__":
    main()
