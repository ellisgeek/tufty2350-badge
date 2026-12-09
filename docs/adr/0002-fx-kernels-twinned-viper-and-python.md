# Effect kernels are written twice: viper and plain Python

The glass looks' per-pixel inner loops are too slow in plain MicroPython; compiled with `@micropython.viper` they run about 10x faster on the badge (a 4-ball metaball field at full screen: 49 ms against about 475 ms). But the agent simulator runs a WebAssembly MicroPython with no native emitter, where a viper function is a SyntaxError. So each kernel exists twice with the same signature and maths, `looks/fx/viper.py` and `looks/fx/python.py`, and `looks/fx/__init__.py` imports the viper set and falls back to the Python one if that fails (`35a1550`). We rejected giving up viper (too slow on the badge) and giving up the simulator for these looks (agents could no longer see them).

## Consequences

- Every change to a kernel has to be made in both files, and kept pixel-identical.
- Frame rates can only be measured on the badge; the simulator shows the picture, not the speed.
- Viper is detected by trying it, not with `hasattr(micropython, "viper")`, which reports False on the badge even though viper works there.
