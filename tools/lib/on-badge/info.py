# Runs ON the badge (MicroPython), via `uv run badge info`. Read-only: it reports
# the badge's state and changes nothing.
import gc
import os
import sys
import time

import machine


def section(title):
    print()
    print(title)


def row(label, value):
    print("  {:<16}{}".format(label, value))


def attempt(label, fn):
    try:
        row(label, fn())
    except Exception as e:  # noqa: BLE001
        row(label, "? ({})".format(e))


def size(n):
    for unit in ("B", "KB", "MB"):
        if n < 1024 or unit == "MB":
            return "{:.1f} {}".format(n, unit) if unit != "B" else "{} B".format(n)
        n /= 1024
    return str(n)


def storage(path):
    s = os.statvfs(path)
    total, free = s[1] * s[2], s[0] * s[3]
    return "{} used of {} ({} free, {}%)".format(
        size(total - free), size(total), size(free), round(100 * (total - free) / total) if total else 0)


def fs_type(path):
    try:
        import vfs
        for fs, mount in vfs.mount():
            if mount == path:
                return type(fs).__name__
    except Exception:  # noqa: BLE001, S110
        pass
    return ""


uname = os.uname()
section("Firmware")
row("board", uname.machine)
row("build", uname.version)
row("micropython", uname.release)
attempt("model / uid", lambda: "{} / {}".format(badge.model, badge.uid))
attempt("cpu", lambda: "{} MHz".format(machine.freq() // 1_000_000))

section("Storage")
for path in ("/", "/system"):
    attempt("{} {}".format(path, fs_type(path)).strip(), lambda path=path: storage(path))
attempt("/rom VfsRom", lambda: "read-only, {} fonts".format(len(os.listdir("/rom/fonts"))))
try:
    apps = sorted(d for d in os.listdir("/system/apps") if os.stat("/system/apps/" + d)[0] & 0x4000)
    row("apps", "{}: {}".format(len(apps), ", ".join(apps)))
except OSError as e:
    row("apps", "? ({})".format(e))
try:
    row("saved state", ", ".join(sorted(f.rsplit(".", 1)[0] for f in os.listdir("/state"))) or "none")
except OSError:
    row("saved state", "none")
# Anything else in the root shadows firmware modules for apps launched from
# the menu (it puts "/" first on sys.path), e.g. a stray /secrets.py.
expected = {"rom", "system", "state", ".fsbackup", ".fsbackup.crc32"}
stray = sorted(set(os.listdir("/")) - expected)
row("root extras", ", ".join(stray) + "  <- can shadow firmware modules" if stray else "none")

section("Memory")
gc.collect()
free, alloc = gc.mem_free(), gc.mem_alloc()
row("heap", "{} free of {}".format(size(free), size(free + alloc)))

section("Power")
# battery_level() is the firmware's estimate from the voltage, which reads
# high while charging.
attempt("battery", lambda: "{}% ({:.2f} V)".format(badge.battery_level(), badge.battery_voltage()))


def adc_breakdown():
    # Raw inputs behind battery_voltage(): it computes vbat_pin*2 / sense_1v1 * 1.1,
    # so it is only right if SENSE_1V1 really sits at 1.10 V.
    vbat = machine.ADC(machine.Pin.board.VBAT_SENSE)
    ref = machine.ADC(machine.Pin.board.SENSE_1V1)
    n = 50
    v = sum(vbat.read_u16() for _ in range(n)) / n
    r = sum(ref.read_u16() for _ in range(n)) / n
    k = 3.3 / 65536
    return "vbat {:.0f} ({:.3f} V x2 = {:.2f} V vs 3.3 V rail), 1v1 pin {:.0f} ({:.3f} V)".format(
        v, v * k, v * k * 2, r, r * k)


attempt("adc raw", adc_breakdown)
attempt("usb / charging", lambda: "{} / {}".format(
    "connected" if badge.usb_connected() else "no", "yes" if badge.is_charging() else "no"))
try:
    import powman
    reason = badge.wake_reason()
    names = [k for k in dir(powman) if k.startswith("WAKE_") and getattr(powman, k) == reason]
    row("last wake", names[0][5:].lower() if names else reason)
except Exception as e:  # noqa: BLE001
    row("last wake", "? ({})".format(e))


def light():
    # Photocurrent through R3 (1 kOhm); apps/badge/sensors.py turns it into lux
    # for the light source set there.
    sensor = machine.ADC(machine.Pin("LIGHT_SENSE"))
    counts = sum(sensor.read_u16() for _ in range(64)) / 64 / 16
    return "{:.2f} uA ({:.2f} ADC counts)".format(counts * 3.3 / 4096 / 1000 * 1e6, counts)


attempt("light sensor", light)

section("Clock")


def stamp(t):
    note = "" if t[0] >= 2025 else "  <- not set (clock app syncs it over Wi-Fi)"
    return "{:04}-{:02}-{:02} {:02}:{:02}:{:02}".format(*t[:6]) + note


attempt("system time", lambda: stamp(time.localtime()))
attempt("rtc chip", lambda: stamp(rtc.datetime()))

section("Settings (secrets.py)")
try:
    import secrets
    row("loaded via", "firmware wrapper" if hasattr(secrets, "require") else
        "a bare secrets.py (shadowing the firmware's; apps calling require() will crash)")
    for key in ("WIFI_SSID", "WIFI_PASSWORD", "REGION", "TIMEZONE"):
        value = getattr(secrets, key, None)
        shown = ("set" if value else "empty") if key == "WIFI_PASSWORD" else repr(value)
        row(key, shown)
except Exception as e:  # noqa: BLE001
    row("secrets", "? ({})".format(e))

section("Wi-Fi")
try:
    import network
    wlan = network.WLAN(network.STA_IF)
    if not wlan.active():
        row("status", "off")
    elif wlan.isconnected():
        row("status", "connected to {!r}, {}".format(wlan.config("ssid"), wlan.ifconfig()[0]))
    else:
        row("status", "on, not connected")
    row("mac", ":".join("{:02x}".format(b) for b in wlan.config("mac")))
except Exception as e:  # noqa: BLE001
    row("status", "? ({})".format(e))

print()
sys.exit()
