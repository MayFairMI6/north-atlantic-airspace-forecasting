"""SUBSTANTIVE: matched Bluebird maneuver-by-reporting-gap experiment."""

from copy import deepcopy
from functools import lru_cache
from hashlib import sha256
import importlib.util
import json
from math import pi
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

from scripts.boundary_age_geometry import (
    east_north_to_boundary_xy,
    lat_lon_to_boundary_xy,
    signed_distance,
)

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))  # The frozen scripts use sibling imports.
from simulate_oceanic_twin_cadence import OUTPUT, PROTOCOL_SHA256, load_protocol


ISSUE_S = 1500
TARGET_S = 2100
CLOCK = {
    "issue_s": ISSUE_S,
    "target_s": TARGET_S,
    "horizon_s": TARGET_S - ISSUE_S,
    "latest_report_age_s": 0,
    "report_count": 3,
}
PAIRS = {
    "405km_445kt": {"start_distance_km": 405, "speed_kt": 445, "straight_seed": 67,
                    "turn_seed": 79, "archive_profile_indices": [4, 5]},
    "405km_460kt": {"start_distance_km": 405, "speed_kt": 460, "straight_seed": 127,
                    "turn_seed": 127, "archive_profile_indices": None},
}
WEATHERS = ("steady", "gusts")
SCHEDULE_SEEDS = (17, 29, 41, 53)
TAILS = {"upper_quartile": 0.75, "upper_decile": 0.90}
SCHEDULE_PAIR_COUNT = 8
EARLIER_GAP_CALIPER_S = 30
METRICS = {
    "horizontal_error_km": "Euclidean endpoint error of the predictive mean in kilometres.",
    "energy_score_km": "Empirical energy score of the endpoint distribution in kilometres.",
    "absolute_signed_distance_error_km": "Absolute error in perpendicular signed distance to the meridian in kilometres.",
    "covered80": "Fraction of schedule-by-seed forecasts hitting their source-calibrated 80% disks.",
    "area80_km2": "Mean source-calibrated disk area in square kilometres.",
}
PRIMARY_METRICS = tuple(METRICS)[:3]
DESIGN_FIELDS = ("boundary", "aircraft", "profile_pair", "weather", "schedule_seed", "tail_definition", "primary_metric")
OPEN_SKY_HISTORY = ROOT / "outputs/forecast_pilot/nat_boundaries_v1/development_positions.npz"
OPEN_SKY_SHA256 = "5712a19b873814c2c7c808cd4e559146a9583d2ce9f8fe273ba342a1e8705a19"
STATES_SHA256 = "57d73a99a5d9f68697a4186f518184d13b75c04f4498facf34227b405d2efcfc"
MODEL_MANIFEST_SHA256 = "0058af0ca0deea345c1a8a998b1ab6f4b940287fa7a012b28ba9388d8a4987c7"
BLUEBIRD_COMMIT = "d25de6ced993f0e3e1b0a9e07d3b57d9fdd38959"
TURNS = {"straight": 0, "turn": 20}
CELLS = ("straight_short", "straight_long", "turn_short", "turn_long")


def _checked_bytes(path, expected):
    contents = path.read_bytes()
    if sha256(contents).hexdigest() != expected:
        raise ValueError(f"Scenario lab source changed: {path.name}")
    return contents


@lru_cache(maxsize=1)
def _protocol():
    return load_protocol()


@lru_cache(maxsize=1)
def _observed_offsets():
    _checked_bytes(OPEN_SKY_HISTORY, OPEN_SKY_SHA256)
    # Only the timestamps are loaded. Development positions, target labels,
    # and next-report horizons cannot enter the cadence sampler.
    with np.load(OPEN_SKY_HISTORY) as archive:
        offsets = archive["history_time_s"]
    if (offsets.ndim != 2 or offsets.shape[1] != 3 or not np.isfinite(offsets).all()
            or not np.all(np.diff(offsets, axis=1) > 0) or not np.all(offsets[:, 2] == 0)):
        raise ValueError("Invalid source development report clocks")
    return offsets


@lru_cache(maxsize=len(TAILS))
def _timing_pool(tail_definition):
    offsets = _observed_offsets()
    eligible = np.flatnonzero(offsets[:, 0] >= -ISSUE_S)
    latest_gap = -offsets[:, 1]
    earlier_gap = offsets[:, 1] - offsets[:, 0]
    typical_limits = np.quantile(latest_gap[eligible], [0.40, 0.60])
    tail_threshold = np.quantile(latest_gap[eligible], TAILS[tail_definition])
    typical = eligible[(latest_gap[eligible] >= typical_limits[0]) & (latest_gap[eligible] <= typical_limits[1])]
    tail = eligible[latest_gap[eligible] >= tail_threshold]

    def distinct_rows(rows):
        # Duplicate timestamp triples represent the same intervention.
        _, positions = np.unique(offsets[rows], axis=0, return_index=True)
        return sorted(rows[positions].tolist())

    candidates = sorted(
        (abs(earlier_gap[short] - earlier_gap[long]), short, long)
        for short in distinct_rows(typical) for long in distinct_rows(tail)
        if abs(earlier_gap[short] - earlier_gap[long]) <= EARLIER_GAP_CALIPER_S
    )
    # Greedy closest-first matching makes a deterministic, disjoint pool
    # before the selected design seed draws eight pairs without replacement.
    used_short, used_long, matches = set(), set(), []
    for distance, short, long in candidates:
        if short in used_short or long in used_long:
            continue
        used_short.add(short)
        used_long.add(long)
        matches.append((float(distance), short, long))
    if len(matches) < SCHEDULE_PAIR_COUNT:
        raise ValueError(f"Insufficient matched timestamps for {tail_definition}")
    return {
        "source_histories": len(offsets), "histories_fitting_simulation_prefix": len(eligible),
        "typical_latest_gap_percentiles": [40, 60], "typical_latest_gap_bounds_s": typical_limits.tolist(),
        "typical_histories": len(typical), "tail_latest_gap_percentile": int(TAILS[tail_definition] * 100),
        "tail_latest_gap_threshold_s": float(tail_threshold), "tail_histories_including_ties": len(tail),
        "earlier_gap_match_caliper_s": EARLIER_GAP_CALIPER_S,
        "available_disjoint_pairs": len(matches),
    }, matches


def _schedules(tail_definition, seed):
    pool, matches = _timing_pool(tail_definition)
    offsets = _observed_offsets()
    rng = np.random.default_rng(seed)
    selected = sorted(rng.choice(len(matches), SCHEDULE_PAIR_COUNT, replace=False).tolist())

    def report(row):
        times = offsets[row]
        return {"source_row": row, "report_seconds": (ISSUE_S + times).tolist(),
                "latest_gap_s": float(-times[1]), "earlier_gap_s": float(times[1] - times[0])}

    return {**pool, "pairs": [
        {"pair_id": f"{tail_definition}_{index:02d}", "short": report(matches[index][1]),
         "long": report(matches[index][2]), "earlier_gap_abs_difference_s": matches[index][0]}
        for index in selected
    ]}


def catalog():
    """Expose eligible experimental choices and timing provenance without outcome metrics."""
    protocol = _protocol()
    boundaries = [item["id"] for item in protocol["boundaries"]]
    aircraft = [item["id"] for item in protocol["aircraft"]]
    choices = dict(boundary=boundaries, aircraft=aircraft, profile_pair=list(PAIRS), weather=list(WEATHERS),
                   schedule_seed=list(SCHEDULE_SEEDS), tail_definition=list(TAILS), primary_metric=list(PRIMARY_METRICS))
    return {
        "choices": choices,
        "eligible_scenarios": [dict(boundary=boundary, aircraft=plane, profile_pair=pair, weather=weather)
                               for boundary in boundaries for plane in aircraft for pair in PAIRS for weather in WEATHERS],
        "clock": dict(CLOCK),
        "profiles": deepcopy(PAIRS),
        "maneuver_levels_deg": dict(TURNS),
        "schedule_options": {tail: deepcopy(_timing_pool(tail)[0]) for tail in TAILS},
        "metrics": dict(METRICS),
        "provenance": {
            "endpoint_source": "bluebird_simulation",
            "schedule_source": "opensky_development_history_time_s",
            "schedule_source_rows_are_flight_outcomes": False,
            "live_data": False,
            "turn_timing": "A planned future 20-degree turn is compared with a 0-degree route at the same issue time.",
            "forecast_controls": list(protocol["comparators"]),
            "gust_matching": "Both routes use the same aircraft-specific synthetic gust sequence.",
            "prior_api_focal_profiles": {"gander_shanwick": [1, 3], "new_york_santa_maria": [0, 2, 7]},
        },
    }


def _simulate(boundary_id, pair_id, weather):
    from importlib.metadata import version
    from simulate_oceanic_twin_cadence import simulate_run

    if version("bluebird-dt") != "0.4.0":
        raise ValueError("The matched-pair simulation requires the frozen Bluebird 0.4.0 version")
    protocol = _protocol()
    boundary = next(boundary for boundary in protocol["boundaries"] if boundary["id"] == boundary_id)
    pair = PAIRS[pair_id]
    rows = [simulate_run(protocol, boundary, (pair["start_distance_km"], pair["speed_kt"], turn, pair["straight_seed"]),
                         weather) for turn in TURNS.values()]
    np.testing.assert_array_equal(rows[0][0], rows[1][0])
    return rows[0][0], np.stack([row[1] for row in rows])


def _fresh_tracks(boundary_id, pair_id, weather):
    if importlib.util.find_spec("bluebird_dt") is not None:
        return _simulate(boundary_id, pair_id, weather)
    default_python = ROOT.parent / "BluebirdATC-v0.4.0/.venv/bin/python"
    python = Path(os.environ.get("BLUEBIRD_PYTHON", default_python)).expanduser()
    if not python.is_file():
        raise RuntimeError("Set BLUEBIRD_PYTHON to a Python interpreter with the repository's Bluebird requirements.")
    with TemporaryDirectory() as directory:
        output = Path(directory) / "matched_states.npz"
        run = subprocess.run([str(python), "-m", "forecast_agents.scenario_lab", "--simulate",
                              boundary_id, pair_id, weather, str(output)], cwd=ROOT, capture_output=True,
                             text=True, timeout=120, check=False)
        if run.returncode:
            raise RuntimeError(f"Bluebird matched-pair simulation failed: {run.stderr.strip()[-1800:]}")
        with np.load(output) as archive:
            return archive["time_s"], archive["states"]


@lru_cache(maxsize=8)
def _tracks(boundary, pair_id, weather):
    archive_rows = PAIRS[pair_id]["archive_profile_indices"]
    if weather == "steady" and archive_rows is not None:
        path = OUTPUT / "states.npz"
        _checked_bytes(path, STATES_SHA256)
        with np.load(path) as archive:
            selected = [np.flatnonzero((archive["boundary_id"] == boundary) & (archive["weather"] == weather)
                                       & (archive["profile_index"] == row)).item() for row in archive_rows]
            np.testing.assert_array_equal(archive["aircraft"], [row["id"] for row in _protocol()["aircraft"]])
            return archive["time_s"], archive["states_lat_lon_fl"][selected], "simulation_archive_replay"
    clock, states = _fresh_tracks(boundary, pair_id, weather)
    return clock, states, "bluebird_simulation"


@lru_cache(maxsize=1)
def _frozen_model():
    import torch
    from score_oceanic_twin_cadence import freeze_model

    manifest = json.loads(_checked_bytes(OUTPUT / "source_manifest.json", MODEL_MANIFEST_SHA256))
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    fitted, radii, source_hashes, calibration_diff = freeze_model(_protocol())
    if source_hashes != manifest["reference_arrays_sha256"]:
        raise ValueError("Frozen model inputs disagree with its source manifest")
    return fitted, radii, calibration_diff


def _report_positions(clock, prefix, schedule_times):
    """Extract sampled observations from simulator positions through issue only."""
    if clock[-1] != ISSUE_S or len(prefix) != len(clock):
        raise ValueError("Scenario forecasts require a track prefix ending at issue")
    if schedule_times.min() < clock[0] or not np.all(schedule_times[:, -1] == ISSUE_S):
        raise ValueError("A three-report schedule falls outside the available prefix")
    # OpenSky offsets can include fractional seconds. Interpolate each spatial
    # coordinate on Bluebird's 2-second grid without rounding the report clock.
    reports = np.stack([np.interp(schedule_times, clock, prefix[:, k]) for k in range(prefix.shape[-1])], axis=-1)
    if not np.isfinite(reports).all():
        raise ValueError("Nonfinite simulator position in observed report history")
    return reports


def _forecast(reports, report_times, fitted):
    from run_oceanic_transfer import align_to_heading, heading_basis, prepare_relative
    from score_oceanic_twin_cadence import east_north, predict

    origin = reports[0, -1]
    with TemporaryDirectory() as directory:
        path = Path(directory) / "prefix.npz"
        rows = len(reports)
        np.savez(path, history_time_s=report_times - ISSUE_S, positions_m=east_north(reports, origin),
                 horizon_s=np.full(rows, CLOCK["horizon_s"]), cutoff=np.full(rows, ISSUE_S), side=np.zeros(rows),
                 target_m=np.zeros((rows, 2)))
        input_data = prepare_relative(path, False)
    aligned = align_to_heading(input_data)
    # The frozen sampler starts from seed 150 on each call. Use the same
    # random draws for both gap arms and all schedule pairs, within each model.
    forecasts = [predict({key: value[i:i + 1] for key, value in aligned.items()}, fitted) for i in range(rows)]
    return heading_basis(input_data), {method: np.concatenate([row[method] for row in forecasts], axis=1)
                                      for method in forecasts[0]}


def _confirm_maneuver(clock, tracks):
    from score_oceanic_twin_cadence import east_north

    initial_separation_km = np.linalg.norm(east_north(tracks[1, 0], tracks[0, 0])) / 1000
    separation_km = np.linalg.norm(np.stack([
        east_north(turn, straight) for turn, straight in zip(tracks[1], tracks[0], strict=True)
    ]), axis=-1) / 1000
    separated = np.flatnonzero(separation_km >= 0.1)
    if not len(separated):
        raise ValueError("Future Bluebird tracks never reached the maneuver-separation threshold")
    first = separated[0]
    target = np.searchsorted(clock, TARGET_S)
    prior = np.searchsorted(clock, TARGET_S - 30)
    vectors = np.asarray([east_north(track[target], track[prior]) for track in tracks])
    ground_directions = np.degrees(np.arctan2(vectors[:, 0], vectors[:, 1])) % 360
    difference = float(abs((ground_directions[1] - ground_directions[0] + 180) % 360 - 180))
    if not ISSUE_S < clock[first] <= TARGET_S or difference < 10 or initial_separation_km != 0:
        raise ValueError("Future Bluebird states failed to confirm a matched start and realized post-issue maneuver")
    return {
        "realized_after_issue_by_target": True, "first_100m_route_separation_s": int(clock[first]),
        "target_ground_track_direction_difference_deg": difference,
        "target_route_separation_km": float(separation_km[target]),
        "separation_threshold_km": 0.1, "ground_track_direction_window_s": 30,
        "preissue_tracks_identical": True, "scored_after_forecast": True,
    }


def _scores(truth, origin, basis, forecasts, radii, boundary, direction):
    from run_oceanic_report_forecasts import errors
    from score_oceanic_twin_cadence import east_north

    geometry = dict(boundary_lat_deg=boundary["latitude_deg"], boundary_lon_deg=boundary["longitude_deg"],
                    origin_lat_lon=origin[:2], destination_sign=1 if direction == 90 else -1)
    truth_heading = np.einsum("d,ndk->nk", east_north(truth, origin), basis)
    truth_boundary = signed_distance(geometry, lat_lon_to_boundary_xy(geometry, truth[:2]))
    metrics, centers = {}, {}
    for method, distribution in forecasts.items():
        if not np.isfinite(distribution).all():
            raise ValueError(f"Nonfinite forecast generated for {method}")
        point_m, energy_m = (np.stack(score) for score in zip(*(errors(draws, truth_heading) for draws in distribution)))
        radii_m = np.asarray(radii[method]).reshape(-1, 1)
        projected_km = np.einsum("ndk,snk->snd", basis, distribution.mean(axis=2)) / 1000
        geography = [[east_north_to_boundary_xy(geometry, center) for center in seed] for seed in projected_km]
        boundary_error = abs(geometry["destination_sign"] * np.asarray(geography)[..., 0] - truth_boundary)
        values = (point_m / 1000, energy_m / 1000, boundary_error, point_m <= radii_m,
                  np.broadcast_to(pi * (radii_m / 1000) ** 2, point_m.shape))
        metrics[method] = {metric: value.mean(axis=0) for metric, value in zip(METRICS, values, strict=True)}
        centers[method] = projected_km.mean(axis=0)
    return metrics, centers, truth_boundary


@lru_cache(maxsize=64)
def _execute(boundary, aircraft, profile_pair, weather, schedule_seed, tail_definition):
    schedules = _schedules(tail_definition, schedule_seed)
    protocol = _protocol()
    boundary_config = next(item for item in protocol["boundaries"] if item["id"] == boundary)
    plane = next(i for i, item in enumerate(protocol["aircraft"]) if item["id"] == aircraft)
    direction = protocol["aircraft"][plane]["bearing_deg"]
    clock, all_states, source = _tracks(boundary, profile_pair, weather)
    np.testing.assert_array_equal(clock, np.arange(0, TARGET_S + 1, protocol["clock"]["step_s"]))
    tracks = all_states[:, :, plane]
    at_issue = clock <= ISSUE_S
    np.testing.assert_array_equal(tracks[0, at_issue], tracks[1, at_issue])
    pair_data = schedules["pairs"]
    report_times = np.asarray([pair[gap]["report_seconds"] for gap in ("short", "long") for pair in pair_data])
    # The routes share the entire prefix, so forecast once per unique timing
    # schedule and reuse those identical forecast draws under both truths.
    reports = _report_positions(clock[at_issue], tracks[0, at_issue], report_times)
    poisoned = tracks.copy()
    poisoned[:, ~at_issue] = np.nan
    poisoned_reports = _report_positions(clock[at_issue], poisoned[0, at_issue], report_times)
    np.testing.assert_array_equal(reports, poisoned_reports)
    fitted, radii, calibration_diff = _frozen_model()
    basis, predictions = _forecast(reports, report_times, fitted)
    poisoned_basis, poisoned_predictions = _forecast(poisoned_reports, report_times, fitted)
    np.testing.assert_array_equal(basis, poisoned_basis)
    for method, draws in predictions.items():
        np.testing.assert_array_equal(draws, poisoned_predictions[method])

    # Target states and maneuver checks are released only after every timing
    # intervention has received the frozen model and control forecasts.
    confirmation = _confirm_maneuver(clock, tracks)
    targets = tracks[:, np.searchsorted(clock, TARGET_S)]
    origin = reports[0, -1]
    profiles, cells, row_scores = {}, {}, {}
    profile_config = PAIRS[profile_pair]
    archive_indices = profile_config["archive_profile_indices"]
    n = len(pair_data)
    for index, profile in enumerate(TURNS):
        metrics, centers, signed_truth = _scores(targets[index], origin, basis, predictions, radii,
                                                  boundary_config, direction)
        profiles[profile] = {
            "planned_boundary_turn_deg": TURNS[profile], "start_distance_km": profile_config["start_distance_km"],
            "speed_kt": profile_config["speed_kt"], "target_lat_lon": targets[index, :2].tolist(),
            "truth_signed_distance_km": float(signed_truth), "issue_lat_lon": origin[:2].tolist(),
            "archive_profile_index": archive_indices[index] if source == "simulation_archive_replay" else None,
            "simulation_seed": profile_config[f"{profile}_seed"] if source == "simulation_archive_replay"
                               else profile_config["straight_seed"],
        }
        for gap, selection in (("short", slice(0, n)), ("long", slice(n, 2 * n))):
            key = f"{profile}_{gap}"
            row_scores[key] = {method: {metric: values[selection] for metric, values in scores.items()}
                               for method, scores in metrics.items()}
            cells[key] = {
                "profile": profile, "gap": gap, "schedule_pair_count": n,
                "methods": {method: {metric: float(values.mean()) for metric, values in scores.items()}
                            for method, scores in row_scores[key].items()},
                "mean_predicted_offsets_east_north_km": {method: values[selection].mean(axis=0).tolist()
                                                        for method, values in centers.items()},
            }
    paired = {}
    for method in predictions:
        paired[method] = {}
        for metric in METRICS:
            straight = row_scores["straight_long"][method][metric] - row_scores["straight_short"][method][metric]
            turn = row_scores["turn_long"][method][metric] - row_scores["turn_short"][method][metric]
            interaction = turn - straight
            paired[method][metric] = {
                "straight_long_minus_short": float(straight.mean()), "turn_long_minus_short": float(turn.mean()),
                "turn_minus_straight": float(interaction.mean()),
                "range_across_timing_pairs": [float(interaction.min()), float(interaction.max())],
            }
    return {
        "clock": dict(CLOCK), "schedules": schedules, "profiles": profiles, "maneuver_confirmation": confirmation,
        "counts": {"matched_schedule_pairs": n, "unique_forecast_inputs": 2 * n, "forecast_windows": 4 * n,
                   "distinct_simulated_endpoints": 2, "simulated_profile_pairs": 1,
                   "method_seed_count": {method: len(draws) for method, draws in predictions.items()}},
        "cells": cells, "paired_gap_penalty": paired,
        "provenance": {
            "source_type": source, "endpoint_source": "bluebird_simulation", "live_data": False,
            "schedule_source": "opensky_development_history_time_s", "schedule_source_sha256": OPEN_SKY_SHA256,
            "schedule_source_fields": ["history_time_s"], "bluebird_commit": BLUEBIRD_COMMIT,
            "archived_simulator_states_sha256": STATES_SHA256 if source == "simulation_archive_replay" else None,
            "selected_simulated_tracks_sha256": sha256(np.asarray(tracks, dtype="<f8").tobytes()).hexdigest(),
            "frozen_model_manifest_sha256": MODEL_MANIFEST_SHA256, "frozen_protocol_sha256": PROTOCOL_SHA256,
            "maximum_source_calibration_difference_m": calibration_diff,
            "future_state_poisoning_passed": True, "forecast_before_target_lookup": True,
            "planned_profile_pair_before_endpoint_scoring": True, "shared_weather_forcing_within_pair": True,
            "gust_seed": profile_config["straight_seed"] if weather == "gusts" else None,
            "same_truth_within_profile": True, "nominal_disk_coverage": 0.8,
            "supports_live_validation": False, "supports_population_calibration": False,
        },
    }


def execute(design):
    """Validate the design, then compute the four paired cells and their interaction."""
    if not isinstance(design, dict) or set(design) != set(DESIGN_FIELDS):
        raise ValueError(f"The design must specify exactly: {', '.join(DESIGN_FIELDS)}")
    choices = catalog()["choices"]
    for field in DESIGN_FIELDS:
        value = design[field]
        expected_type = int if field == "schedule_seed" else str
        if type(value) is not expected_type or value not in choices[field]:
            raise ValueError(f"Invalid {field}. Choose from {choices[field]}")
    result = deepcopy(_execute(*(design[field] for field in DESIGN_FIELDS[:-1])))
    metric = design["primary_metric"]
    primary = {method: margins[metric] for method, margins in result["paired_gap_penalty"].items()}
    return {"design": dict(design), "primary_result": {"metric": metric, "methods": deepcopy(primary)}, **result}


if __name__ == "__main__":
    if len(sys.argv) != 6 or sys.argv[1] != "--simulate":
        raise SystemExit("Run the scenario lab through its catalog() and execute() functions.")
    sim_time, sim_states = _simulate(*sys.argv[2:5])
    np.savez(sys.argv[5], time_s=sim_time, states=sim_states)
