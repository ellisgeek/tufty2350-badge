"""Battery and light readings, fixed up from the stock badge.* ones.

Shared with the menu (apps/menu/sensors.py links here).

Battery: badge.battery_voltage() measures VBAT against the SENSE_1V1 pin and
assumes that pin sits at 1.10 V. It is the RP2350 core rail, which this firmware
raises to 1.20 V to run at 250 MHz, so the stock reading is ~8% low and
battery_level() shows 0% with hours left. Here the real regulator setting is
read from the POWMAN VREG register instead.
"""

# RP2350 POWMAN VREG register: VSEL in bits 8:4, 0.55 V + 0.05 V per step.
_POWMAN_VREG = 0x4010000C

# Single-cell LiPo resting voltage -> percent. Readings run high while
# charging, and a little low under heavy load.
_CURVE = (
    (3.30, 0), (3.60, 5), (3.69, 10), (3.73, 20), (3.77, 30), (3.80, 40),
    (3.84, 50), (3.87, 60), (3.95, 70), (4.02, 80), (4.11, 90), (4.20, 100),
)


def core_voltage() -> float:
    import machine
    vsel = (machine.mem32[_POWMAN_VREG] >> 4) & 0x1F
    return 0.55 + 0.05 * vsel


def battery_voltage(samples: int = 10) -> float:
    import machine
    vbat = machine.ADC(machine.Pin("VBAT_SENSE"))
    ref = machine.ADC(machine.Pin("SENSE_1V1"))
    v = sum(vbat.read_u16() for _ in range(samples))
    r = sum(ref.read_u16() for _ in range(samples))
    # VBAT goes through a 1:2 divider; the ratio cancels the 3.3 V rail.
    return 2 * v / r * core_voltage()


def level_from_voltage(volts: float) -> int:
    if volts <= _CURVE[0][0]:
        return 0
    for (v0, p0), (v1, p1) in zip(_CURVE, _CURVE[1:]):  # noqa: B905 - MicroPython zip has no strict=
        if volts <= v1:
            return round(p0 + (p1 - p0) * (volts - v0) / (v1 - v0))
    return 100


# Light: an Everlight PT19-21C/L41/TR8 phototransistor from SENSOR_POWER,
# emitter into LIGHT_SENSE with 1 kOhm (R3) to ground, so the photocurrent is
# V / 1 kOhm: one 12-bit ADC count is 3.3 V / 4096 / 1 kOhm = 0.81 uA.
#
# Datasheet: 0.6 mA typical (0.3 min) at 1 mW/cm2 of 940 nm, and current goes
# as irradiance^1.1 (Fig.4: 3.5 uA at 0.01, 0.55 mA at 1 mW/cm2), so the
# irradiance is inverted from that power law rather than assumed linear.
#
# Lux per mW/cm2 depends on the light's spectrum, because the sensor peaks
# in the infrared (Fig.2) and lux only counts what eyes see. LUX_PER_MW_CM2
# below is Fig.2 integrated against each source and the CIE eye response:
# how many lux of that light give the current of 1 mW/cm2 at 940 nm.
# Room light here is white LED; pick another with LIGHT_SOURCE. The datasheet
# allows a 2x spread between parts (0.3-0.6 mA): set CALIBRATION to
# phone-lux-meter reading / badge reading to correct for this one.
LUX_PER_MW_CM2 = {
    "led": 5900,            # neutral/cool white LED, 4000-5000 K
    "warm_led": 4800,       # warm white LED, 2700-3000 K
    "daylight": 1800,       # sun / sky (5800 K)
    "incandescent": 580,    # filament and halogen bulbs (2856 K)
}
LIGHT_SOURCE = "led"
CALIBRATION = 1.0

UA_PER_COUNT = 3.3 / 4096 / 1000 * 1e6
_IC_UA_AT_1MW = 600.0       # datasheet typical, 1 mW/cm2 at 940 nm
_SLOPE = 1.1                # Fig.4 log-log slope
# The emitter can rise to about SENSOR_POWER - Vce(sat) = 3.3 - 0.4 V, so
# above ~2.9 mA the transistor saturates and the reading stops rising.
SATURATED_COUNTS = 2.9 / 3.3 * 4096


def light_counts(samples: int = 64) -> float:
    """Average 12-bit ADC reading of the light sensor (read_u16 is it << 4)."""
    import machine
    sensor = machine.ADC(machine.Pin("LIGHT_SENSE"))
    return sum(sensor.read_u16() for _ in range(samples)) / samples / 16


def lux_from_counts(counts: float, source: str = "") -> float:
    """Lux for a 12-bit reading; past SATURATED_COUNTS it is a lower bound."""
    ua = min(counts, SATURATED_COUNTS) * UA_PER_COUNT
    if ua <= 0:
        return 0.0
    mw_cm2 = (ua / _IC_UA_AT_1MW) ** (1 / _SLOPE)
    return mw_cm2 * LUX_PER_MW_CM2[source or LIGHT_SOURCE] * CALIBRATION


def light_lux() -> "tuple[float, bool]":
    """(lux, saturated): saturated means it's at least that bright."""
    counts = light_counts()
    return lux_from_counts(counts), counts >= SATURATED_COUNTS
