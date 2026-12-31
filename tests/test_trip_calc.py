"""Verify ported React trip calculator formulas match route_engine.osm_plan & web/app.js."""

import math

import pytest

from route_engine.osm_plan import buses_needed


def _js_calculate_trip_plan(km: float, speed: float, rest: int, hours: int, every: int) -> dict:
    """Exact Python equivalent of frontend/src/lib/tripCalc.ts and web/app.js."""
    ride_min = max(1, math.floor((km / speed) * 60 + 0.5))
    turn_min = ride_min + rest
    round_trip_min = 2 * turn_min
    trips_per_bus = math.floor((hours * 60 + rest) / turn_min)
    n_buses = math.ceil(round_trip_min / every)
    return {
        "ride_min": ride_min,
        "turn_min": turn_min,
        "round_trip_min": round_trip_min,
        "trips_per_bus": trips_per_bus,
        "buses_needed": n_buses,
    }


@pytest.mark.parametrize("km", [1.5, 4.2, 7.7, 12.0, 18.6, 25.0])
def test_trip_calculator_matches_buses_needed_default_params(km: float):
    py_ride, py_buses = buses_needed(km)
    js_res = _js_calculate_trip_plan(km=km, speed=15, rest=10, hours=16, every=15)
    assert js_res["ride_min"] == py_ride
    assert js_res["buses_needed"] == py_buses


def test_trip_calculator_worked_example():
    res = _js_calculate_trip_plan(km=7.7, speed=15, rest=10, hours=16, every=15)
    assert res["ride_min"] == 31
    assert res["round_trip_min"] == 82
    assert res["buses_needed"] == 6
    assert res["trips_per_bus"] == 23
