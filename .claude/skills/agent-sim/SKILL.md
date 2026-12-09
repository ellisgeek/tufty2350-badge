---
name: agent-sim
description: Run a badge app headlessly and look at its screen, press its buttons and read its console, without a browser or the user's help. Use to see what an app under apps/ draws, check a change works, reproduce a bug, or test button input and saved state.
---

# Agent simulator

`uv run sim agent` runs the web simulator's MicroPython core under Node: the same firmware Python, the repo's `system/` (stock firmware plus our `apps/`, built by `start`), no browser. It is yours. The user's simulator page (`uv run sim serve`, port 8350) is separate, and both can run at once, so leave theirs alone. `uv run sim --help` lists every command and flag.

## Loop

1. `uv run sim agent start apps/<app>` (any file inside the app works). It returns once the first frame is drawn, or reports the crash.
2. Act: `press <buttons> --ms N` for taps, long holds and combos (`press a c --ms 1200` holds both together); `hold` / `hold` with no buttons for a hold that spans several screenshots.
3. Look: `uv run sim agent screenshot --after <ms>`, then open the printed PNG with Read. Every look is a screenshot you actually Read: describe the frame from the image, never from the code.
4. `uv run sim agent log` for print() output and tracebacks since your last `log`; `status` for fps, held buttons and `crashed`.
5. After editing any file under `apps/`, `start` again: the runner loads files once and never reloads.
6. `uv run sim agent stop` when the task is done. The runner otherwise keeps a core busy in the background.

Done means: you have Read a screenshot showing the behaviour you set out to check, and `log` shows no traceback.

## Gotchas

- **Time is real.** Animations, flips and hold timers run on `badge.ticks`. A screenshot straight after `press` can land mid-animation; use `--after` to let it settle (for example `--after 500` after a card flip). `--after` is the way to wait: shell `sleep` is blocked.
- **Speed.** Each frame's CPU time is stretched by `SLOWDOWN` in `tools/lib/simulator/headless.py` (default 10) to approximate the badge's 200 MHz RP2350. That figure is a benchmark-based estimate, not a measurement on the badge, so treat fps from `status` as approximate and say so when a conclusion rests on it. `start --slowdown 1` runs unthrottled for quick checks where speed doesn't matter.
- **Saved state persists.** `/state` (what `State.save` writes) lives in `.sim/agent/state/` and survives `start`, like the badge's flash, so an app can resume in a mode a previous run left it in. `start --fresh` begins from defaults; use it whenever a result depends on starting state. To seed a state yourself, `stop` first, then write the JSON there: a running runner saves its own `/state` over the folder when it stops.
- **Screen size.** Apps draw at 160x120 (LORES) or 320x240 (HIRES). Screenshots are scaled with hard pixel edges (`--scale`, default 4) so pixel text is readable.
- **No Home.** `home` is accepted, but apps exit to the menu through a firmware interrupt this core may not fire. To get to the menu, `start` with no path.
- **What it can't show.** Wi-Fi, the real clock and sensors behave as in the web simulator, not the badge. Case lights appear only as numbers in `status`.
