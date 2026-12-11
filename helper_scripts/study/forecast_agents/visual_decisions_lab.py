"""SUBSTANTIVE. Prepare blinded Stage 2 profiles and score the hidden Bluebird panel."""

import argparse
from dataclasses import asdict
from functools import lru_cache
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
import random
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from . import experience_ablation_lab as benchmark
from . import scenario_lab as lab
from . import visual_frames as replay


GANDER = "gander_shanwick"
SANTA_MARIA = "new_york_santa_maria"
Trial = benchmark.Trial
FLOW = benchmark.FLOW
TAIL = benchmark.TAIL
PRIMARY_METRIC = benchmark.PRIMARY_METRIC
INTERACTION = "signed_flow_gap_turn_interaction_km"
EVIDENCE_TIMES_S = (1380, 1440, lab.ISSUE_S)

# Hold these choices before any candidate interaction is computed. Distances,
# speeds, forcing seeds and schedule seeds are fresh relative to the prior lab.
TRIALS = {
    "gander_01": Trial(GANDER, 398, 444, 3089, 20011),
    "gander_02": Trial(GANDER, 401, 447, 3109, 20021),
    "gander_03": Trial(GANDER, 404, 450, 3119, 20023),
    "gander_04": Trial(GANDER, 408, 455, 3121, 20029),
    "gander_05": Trial(GANDER, 411, 459, 3137, 20047),
    "gander_06": Trial(GANDER, 413, 464, 3163, 20051),
    "santa_maria_01": Trial(SANTA_MARIA, 399, 444, 3167, 20063),
    "santa_maria_02": Trial(SANTA_MARIA, 402, 448, 3169, 20071),
    "santa_maria_03": Trial(SANTA_MARIA, 405, 451, 3181, 20089),
    "santa_maria_04": Trial(SANTA_MARIA, 409, 456, 3187, 20101),
    "santa_maria_05": Trial(SANTA_MARIA, 412, 460, 3191, 20107),
    "santa_maria_06": Trial(SANTA_MARIA, 414, 466, 3203, 20113),
}


def preregistered_profiles():
    return {case_id: asdict(trial) for case_id, trial in TRIALS.items()}


def menu(case_id):
    """List candidates and shared design metadata without any outcome or seed."""
    trial = TRIALS[case_id]
    candidates = [
        {
            "candidate_id": f"{plane['id']}_{wind}",
            "aircraft_id": plane["id"],
            "wind": wind,
            "initial_bearing_deg": plane["bearing_deg"],
            "flight_level": plane["flight_level"],
        }
        for plane in lab._protocol()["aircraft"]
        for wind in lab.WEATHERS
    ]
    random.Random(f"stage2-menu-v1:{case_id}").shuffle(candidates)
    return {
        "case_id": case_id,
        "boundary_id": trial.boundary,
        "start_distance_km": trial.start_distance_km,
        "true_airspeed_kt": trial.speed_kt,
        "clock": dict(lab.CLOCK),
        "planned_turn_deg": dict(lab.TURNS),
        "matched_report_schedule_pairs": lab.SCHEDULE_PAIR_COUNT,
        "candidates": candidates,
        "source": "simulated Bluebird 0.4.0 with recorded development report clocks",
    }


def _simulate(case_id, wind, output, prefix_only):
    """Private simulator subprocess. The public invocation saves only a prefix."""
    from simulate_oceanic_twin_cadence import simulate_run

    if version("bluebird-dt") != "0.4.0":
        raise ValueError("Stage 2 requires Bluebird 0.4.0")
    trial = TRIALS[case_id]
    frozen = lab._protocol()
    boundary = next(item for item in frozen["boundaries"] if item["id"] == trial.boundary)
    config = {**frozen, "clock": {**frozen["clock"], "cutoff_s": lab.ISSUE_S, "duration_s": lab.TARGET_S}}
    paired = [
        simulate_run(config, boundary, (trial.start_distance_km, trial.speed_kt, turn, trial.simulation_seed), wind)
        for turn in lab.TURNS.values()
    ]
    times = paired[0][0]
    np.testing.assert_array_equal(times, paired[1][0])
    issue_prefix = times <= lab.ISSUE_S
    np.testing.assert_array_equal(paired[0][1][issue_prefix], paired[1][1][issue_prefix])
    if prefix_only:
        np.savez(output, time_s=times[issue_prefix], states=paired[0][1][issue_prefix])
    else:
        np.savez(output, time_s=times, states=np.stack([row[1] for row in paired]))


@lru_cache(maxsize=48)
def _tracks(case_id, wind, prefix_only):
    with TemporaryDirectory() as directory:
        output = Path(directory) / "tracks.npz"
        mode = "prefix" if prefix_only else "full"
        child = subprocess.run(
            [str(benchmark._bluebird_python()), "-m", "forecast_agents.visual_decisions_lab",
             "--simulate-private", case_id, wind, mode, str(output)],
            cwd=lab.ROOT, capture_output=True, text=True, timeout=120, check=False,
        )
        if child.returncode:
            raise RuntimeError(f"Bluebird {mode} generation failed for {case_id} ({wind}): {child.stderr[-1800:]}")
        with np.load(output) as archive:
            clock, states = archive["time_s"], archive["states"]
    stop = lab.ISSUE_S if prefix_only else lab.TARGET_S
    step = lab._protocol()["clock"]["step_s"]
    np.testing.assert_array_equal(clock, np.arange(0, stop + 1, step))
    shape = (len(clock), len(lab._protocol()["aircraft"]), 3)
    if not prefix_only:
        shape = (len(lab.TURNS), *shape)
    if states.shape != shape or not np.isfinite(states).all():
        raise ValueError("Unexpected state dimensions or non-finite simulator output")
    clock.flags.writeable = states.flags.writeable = False
    return clock, states


def _report_times(case_id):
    schedules = lab._schedules(TAIL, TRIALS[case_id].schedule_seed)
    times = np.asarray([
        pair[gap]["report_seconds"]
        for gap in ("short", "long")
        for pair in schedules["pairs"]
    ])
    return schedules, times


def public_geometry(case_id, wind):
    """Build map coordinates and forecast ellipses using only issue-time evidence."""
    trial = TRIALS[case_id]
    _, schedules = _report_times(case_id)
    # Only the first short schedule is used for the displayed forecast regions.
    # Neither the prefix nor the displayed region is the panel evaluation itself.
    schedule = schedules[:1]
    clock, positions = _tracks(case_id, wind, True)
    fitted, radii, _ = lab._frozen_model()
    aircraft = lab._protocol()["aircraft"]
    frames, regions = [], []
    for second in EVIDENCE_TIMES_S:
        points = [
            replay.projected_aircraft(trial.boundary, plane["id"], position[:2])
            for plane, position in zip(aircraft, positions[np.searchsorted(clock, second)], strict=True)
        ]
        frames.append(replay.frame(f"{wind}_{second}", second, points))

    for plane_index, plane in enumerate(aircraft):
        reports = lab._report_positions(clock, positions[:, plane_index], schedule)
        basis, forecasts = lab._forecast(reports, schedule, fitted)
        draws = forecasts[FLOW]
        # The panel uses seed-specific errors. For the display only, use one
        # prespecified source seed and its own source-calibrated 80% radius.
        point_km = basis[0] @ draws[0, 0].mean(axis=0) / 1000
        origin = reports[0, -1, :2]
        candidate_id = f"{plane['id']}_{wind}"
        regions.append(replay.projected_region(
            trial.boundary, candidate_id, plane["id"], origin, point_km, float(radii[FLOW][0]) / 1000,
            label=candidate_id,
        ))
    return replay.public_case(f"{case_id}_{wind}", trial.boundary, lab.ISSUE_S, lab.TARGET_S, frames, regions)


def hidden_panel(case_id):
    """Evaluate all eight simulated candidate interactions during score release."""
    plan = menu(case_id)
    schedules, report_times = _report_times(case_id)
    fitted, _, calibration_diff = lab._frozen_model()
    plane_indices = {plane["id"]: index for index, plane in enumerate(lab._protocol()["aircraft"])}
    rows = []
    for candidate in plan["candidates"]:
        clock, states = _tracks(case_id, candidate["wind"], False)
        tracks = states[:, :, plane_indices[candidate["aircraft_id"]]]
        at_issue = clock <= lab.ISSUE_S
        reports = lab._report_positions(clock[at_issue], tracks[0, at_issue], report_times)
        np.testing.assert_array_equal(reports, lab._report_positions(clock[at_issue], tracks[1, at_issue], report_times))
        basis, forecasts = lab._forecast(reports, report_times, fitted)
        draws = forecasts[FLOW]
        source = lab._protocol()["source_model"]
        if draws.shape != (len(source["seeds"]), len(report_times), source["draws"], 2) or not np.isfinite(draws).all():
            raise ValueError(f"Invalid frozen flow forecast for {case_id} {candidate['candidate_id']}")
        confirmation = lab._confirm_maneuver(clock, tracks)
        target_index = np.searchsorted(clock, lab.TARGET_S)
        errors = benchmark._flow_error_cells(draws, basis, tracks[:, target_index], reports[0, -1])
        rows.append({
            **candidate,
            **benchmark._summarize_cells(errors),
            "maneuver_confirmation": confirmation,
            "track_sha256": sha256(np.asarray(tracks, dtype="<f8").tobytes()).hexdigest(),
            "forecast_draws_sha256": sha256(np.asarray(draws, dtype="<f8").tobytes()).hexdigest(),
        })
    return {
        "case_id": case_id, "profile": asdict(TRIALS[case_id]), "candidates": rows,
        "report_schedules": schedules,
        "provenance": {
            "bluebird_version": "0.4.0", "reference_bluebird_commit": lab.BLUEBIRD_COMMIT,
            "frozen_protocol_sha256": lab.PROTOCOL_SHA256, "model_manifest_sha256": lab.MODEL_MANIFEST_SHA256,
            "report_clock_source_sha256": lab.OPEN_SKY_SHA256,
            "maximum_source_calibration_difference_m": calibration_diff[FLOW],
            "positions_are_simulated": True, "clock_offsets_are_from_recorded_development_histories": True,
        },
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--simulate-private", action="store_true", required=True)
    parser.add_argument("case_id", choices=TRIALS)
    parser.add_argument("wind", choices=lab.WEATHERS)
    parser.add_argument("mode", choices=("prefix", "full"))
    parser.add_argument("output", type=Path)
    arguments = parser.parse_args()
    _simulate(arguments.case_id, arguments.wind, arguments.output, arguments.mode == "prefix")
