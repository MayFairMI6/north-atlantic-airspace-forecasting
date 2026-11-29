"""SUBSTANTIVE: verify the replay contract across seeded Bluebird encounters."""

import argparse
import hashlib
import json
import platform
from importlib.metadata import version
from pathlib import Path

import numpy as np
from pyproj import Geod

from bluebird_dt.airspace_generator import SectorI
from bluebird_dt.scenario_manager import TwoAircraft
from bluebird_dt.utility.convert import FL_TO_FT, FT_TO_M

from replay_bluebird_tracks import HORIZONS, METRES_PER_FL, SECTOR_PROJECTION, STEP, constant_velocity

AIRCRAFT = ("AIR0", "AIR1")
SCENARIOS = ("overflier", "climber", "descender", "random")
SEEDS = (0, 1, 2, 11, 41)
CUTOFFS_S = (300, 585, 900)
DURATION_S = 1200
HISTORY_S = np.arange(-55, 1, STEP)
GEOD = Geod(ellps="WGS84")
REPLAY = Path(__file__).resolve().parents[1] / "outputs/forecast_pilot/bluebird_replay_v1/replay.json"


def simulate(scenario_type, seed):
    airspace, routes = SectorI(width=20, height=60, fl_limits=(200, 300)).generate_airspace()
    scenario = TwoAircraft(airspace, routes, total_time=DURATION_S, fl_limits=(200, 300),
                           scenario_type=scenario_type, random_seed=seed)
    sim = scenario.to_simulator(save_log_to_file=False, save_csv=False, autosave_interval=None,
                                attach_context_to_logger=False)
    times, records = [], []
    for tick in range(0, DURATION_S + STEP, STEP):
        env = sim.manager.environment
        np.testing.assert_equal(env.time, tick)
        if all(callsign in env.aircraft for callsign in AIRCRAFT):
            times.append(env.time)
            records.append([[env.aircraft[key].lon, env.aircraft[key].lat, env.aircraft[key].fl]
                            for key in AIRCRAFT])
        if tick < DURATION_S:
            sim.evolve(STEP)
    return np.asarray(times), np.asarray(records)


def check_window(times, positions, horizontal_m, vertical_m, cutoff_s):
    # The last of 12 observations is at cutoff. The next six positions are
    # used for scoring only. Baseline displacements come from the final 5 s.
    index = int(np.searchsorted(times, cutoff_s))
    observed = slice(index - len(HISTORY_S) + 1, index + 1)
    future = slice(index + 1, index + len(HORIZONS) + 1)
    np.testing.assert_array_equal(times[observed], cutoff_s + HISTORY_S)
    np.testing.assert_array_equal(times[future], cutoff_s + HORIZONS)
    history = positions[observed]
    truth = positions[future]
    forecast = constant_velocity(history)
    expected = history[-1] + HORIZONS[:, None, None] * (history[-1] - history[-2]) / STEP
    np.testing.assert_allclose(forecast, expected, rtol=0, atol=1e-8)
    horizontal = horizontal_m[future]
    vertical = vertical_m[future]
    nearest = int(np.argmin(horizontal))
    window = dict(
        cutoff_seconds=int(times[index]),
        history_timestamps_seconds=times[observed].tolist(),
        forecast_timestamps_seconds=times[future].tolist(),
        horizontal_separation_m=horizontal.tolist(),
        vertical_separation_m=vertical.tolist(),
        closest_horizon_s=int(HORIZONS[nearest]),
        closest_horizontal_m=float(horizontal[nearest]),
        closest_vertical_m=float(vertical[nearest]),
        mean_position_error_m=float(np.linalg.norm(forecast - truth, axis=-1).mean()),
    )
    return window, (history, truth, forecast)


def audit_case(scenario_type, seed, reference):
    times, raw = simulate(scenario_type, seed)
    np.testing.assert_array_equal(times, np.arange(0, DURATION_S + STEP, STEP))
    np.testing.assert_equal(np.isfinite(raw).all(), True)
    lon, lat, flight_level = raw.transpose(2, 0, 1)
    # AIR1 starts at the same, a lower, or a higher flight level than AIR0.
    entry_delta_fl = flight_level[0, 1] - flight_level[0, 0]
    realized_type = {-1: "climber", 0: "overflier", 1: "descender"}[int(np.sign(entry_delta_fl))]
    if scenario_type != "random":
        np.testing.assert_equal(realized_type, scenario_type)
    east, north = SECTOR_PROJECTION(lon, lat)
    positions = np.stack((east, north, flight_level * METRES_PER_FL), axis=-1)
    horizontal_m = np.linalg.norm(positions[:, 0, :2] - positions[:, 1, :2], axis=-1)
    geodesic_m = GEOD.inv(lon[:, 0], lat[:, 0], lon[:, 1], lat[:, 1])[2]
    np.testing.assert_allclose(horizontal_m, geodesic_m, rtol=0, atol=2)
    vertical_m = np.abs(positions[:, 0, 2] - positions[:, 1, 2])
    vertical_ft = np.abs(flight_level[:, 0] - flight_level[:, 1]) * FL_TO_FT
    np.testing.assert_allclose(vertical_m, vertical_ft * FT_TO_M, rtol=0, atol=1e-8)
    windows = [check_window(times, positions, horizontal_m, vertical_m, cutoff)
               for cutoff in CUTOFFS_S]
    demo_verified = reference is not None
    if demo_verified:
        cutoff = reference["cutoff_seconds"]
        reference_window, arrays = check_window(times, positions, horizontal_m, vertical_m, cutoff)
        for field in ("cutoff_seconds", "horizontal_separation_m", "vertical_separation_m",
                      "closest_horizon_s", "closest_horizontal_m", "closest_vertical_m",
                      "mean_position_error_m"):
            np.testing.assert_equal(reference_window[field], reference[field])
        for field, values in zip(("history_m", "truth_m", "constant_velocity_m"), arrays):
            np.testing.assert_array_equal(values, reference[field])
        np.testing.assert_array_equal(HISTORY_S, reference["history_seconds"])
        np.testing.assert_array_equal(HORIZONS, reference["horizons_seconds"])
    # A full-series digest detects changes away from the three forecast windows.
    track_hash = hashlib.sha256(times.astype("<f8").tobytes() + raw.astype("<f8").tobytes())
    horizontal_hash = hashlib.sha256(raw[..., :2].astype("<f8").tobytes())
    return dict(
        requested_scenario=scenario_type, realized_scenario=realized_type, seed=seed,
        first_overlap_s=int(times[0]), last_overlap_s=int(times[-1]), overlap_count=len(times),
        track_sha256=track_hash.hexdigest(),
        horizontal_track_sha256=horizontal_hash.hexdigest(),
        flight_level_ranges_by_aircraft=np.stack((flight_level.min(axis=0), flight_level.max(axis=0)),
                                                  axis=-1).tolist(),
        max_projected_geodesic_difference_m=float(np.abs(horizontal_m - geodesic_m).max()),
        max_pressure_altitude_conversion_residual_m=float(np.abs(vertical_m - vertical_ft * FT_TO_M).max()),
        existing_replay_verified=demo_verified,
        windows=[window for window, _ in windows],
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    out = parser.parse_args().out
    replay_bytes = REPLAY.read_bytes()
    references = {(row["scenario"], row["seed"]): row for row in json.loads(replay_bytes)}
    cases = [audit_case(scenario, seed, references.get((scenario, seed)))
             for scenario in SCENARIOS for seed in SEEDS]
    report = dict(
        software={name: version(name) for name in ("bluebird-dt", "numpy", "pyproj")},
        python=platform.python_version(), aircraft=AIRCRAFT, seeds=SEEDS, scenarios=SCENARIOS,
        cutoff_seconds=CUTOFFS_S, cadence_seconds=STEP,
        pressure_altitude_metres_per_flight_level=METRES_PER_FL,
        horizontal_tolerance_m=2, existing_replay_sha256=hashlib.sha256(replay_bytes).hexdigest(),
        cases=cases,
    )
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, allow_nan=False) + "\n")
    print(f"Checked {len(cases)} simulations and {sum(len(case['windows']) for case in cases)} windows.")


if __name__ == "__main__":
    main()
