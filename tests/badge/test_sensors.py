"""Battery and light readings turned into percentages."""

import sensors
from sensors import level_from_voltage, lux_from_counts


def test_clamps_at_the_ends():
    assert level_from_voltage(3.0) == 0
    assert level_from_voltage(3.30) == 0
    assert level_from_voltage(4.20) == 100
    assert level_from_voltage(4.35) == 100


def test_interpolates_between_points():
    assert level_from_voltage(3.84) == 50
    assert level_from_voltage(3.82) == 45


def test_rises_with_voltage():
    levels = [level_from_voltage(3.2 + i / 100) for i in range(110)]
    assert levels == sorted(levels)


def test_lux_matches_the_datasheet_point():
    # 0.6 mA is 1 mW/cm2 of 940 nm, whatever lux that is for the source
    counts = 600 / sensors.UA_PER_COUNT
    for source, lux_per_mw in sensors.LUX_PER_MW_CM2.items():
        assert abs(lux_from_counts(counts, source) - lux_per_mw) < 1


def test_lux_follows_the_fig4_power_law():
    # ten times the current is 10 ** (1 / 1.1) times the light
    ratio = lux_from_counts(40) / lux_from_counts(4)
    assert abs(ratio - 10 ** (1 / 1.1)) < 1e-9


def test_lux_stops_at_saturation_and_zero():
    assert lux_from_counts(0) == 0
    assert lux_from_counts(4095) == lux_from_counts(sensors.SATURATED_COUNTS)


def test_one_count_is_the_1k_resistor_current():
    assert abs(sensors.UA_PER_COUNT - 0.806) < 0.001
