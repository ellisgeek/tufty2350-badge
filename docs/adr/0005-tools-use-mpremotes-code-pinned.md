# The tools use mpremote's own Python code, pinned to one version

The tools need to do many small things on the badge in one connection: run code, read a file list, then write, remove and make folders. Running mpremote's command line once per step was slow and meant packing long command lines (Windows caps their length). Talking the serial protocol ourselves would have meant re-implementing mpremote's raw REPL. So `tools/badgelink.py` imports mpremote's `SerialTransport` and uses it directly (`235e438`). mpremote doesn't promise that class as a stable interface, so `pyproject.toml` pins mpremote to exactly 1.29.0, the release that matches the firmware's MicroPython.

## Consequences

- Upgrading mpremote means checking the transport methods the tools call (`enter_raw_repl`, `exec_raw`, `exec_raw_no_follow`, `fs_readfile`) still exist and behave the same.
- mpremote's command line is still used for `repl` and `run`, where its console and `mount` handling are the point.
- The tools need the project's venv, where mpremote is installed. A tool started with any other Python starts itself again with the venv's.
