# The tools are one package, run as uv commands

The tools started as extensionless scripts in `tools/`. That worked on macOS and Linux, but on Windows each needed `uv run python tools/<name>`. The scripts reached each other in three ways: loading another script's source by hand, a subprocess, or putting `tools/` on the import path. And tests couldn't import them at all. So `tools/` is now a Python package (one module per command, plus the shared `badgelink` and `badgesync`). The project is installed into its own venv in editable mode, and each command is a `[project.scripts]` entry point: `uv run badge deploy` is the same on every OS. A one-line shell launcher per command (`tools/badge`, `tools/sim`...) keeps `tools/<command>` working on macOS and Linux, from any folder.

## Consequences

- The package is called `tools`, a generic name. That's safe because it's only installed into this project's venv, never published.
- The editable install puts the repo root on the venv's import path, so `apps`, `tests` and the like are importable from the venv. The repo-root `secrets.py` doesn't shadow Python's own `secrets` module, because the standard library comes first on the path.
- `uv run` syncs the venv before every command, which costs a few tens of milliseconds and keeps the venv in step with `uv.lock`.
- A new command needs a module with a `main()`, a line in `[project.scripts]`, and, if `tools/<command>` should work, a launcher.
