"""SUBSTANTIVE: run fresh, matched Bluebird cases for the experience ablation."""

from dataclasses import dataclass
from functools import lru_cache
from hashlib import sha256
from importlib.metadata import version
from importlib.util import find_spec
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

import numpy as np

from . import scenario_lab as lab


TAIL = "upper_quartile"
PRIMARY_METRIC = "horizontal_error_km"
FLOW = "source_heading_aligned_flow"


@dataclass(frozen=True)
class Trial:
    boundary: str
    start_distance_km: int
    speed_kt: int
    simulation_seed: int
    schedule_seed: int

    @property
    def profile_pair(self):
        return f"{self.start_distance_km}km_{self.speed_kt}kt"


# Fixed in design order before any forecast error was evaluated. Schedule
# seeds are shared by every candidate in a trial and withheld from its menu.
TRIALS = {
    "trial_01": Trial("gander_shanwick", 395, 446, 211, 7361),
    "trial_02": Trial("gander_shanwick", 400, 452, 223, 7951),
    "trial_03": Trial("gander_shanwick", 407, 460, 227, 8597),
    "trial_04": Trial("gander_shanwick", 410, 468, 229, 9323),
    "trial_05": Trial("new_york_santa_maria", 397, 449, 233, 10301),
    "trial_06": Trial("new_york_santa_maria", 403, 454, 239, 11321),
    "trial_07": Trial("new_york_santa_maria", 407, 465, 241, 12511),
    "trial_08": Trial("new_york_santa_maria", 410, 462, 251, 13721),
}


def cases():
    """Return the prespecified case IDs in design order."""
    return tuple(TRIALS)


def _trial(case):
    if not isinstance(case, str) or case not in TRIALS:
        raise ValueError(f"Unknown fresh scenario case {case!r}")
    return TRIALS[case]


def menu(case):
    """Return the full candidate menu without realised states or outcome scores."""
    trial = _trial(case)
    candidates = [
        {
            "candidate_id": f"{aircraft['id']}_{weather}",
            "aircraft": aircraft["id"],
            "weather": weather,
            "boundary": trial.boundary,
            "profile_pair": trial.profile_pair,
            "course_deg": aircraft["bearing_deg"],
            "flight_level": aircraft["flight_level"],
        }
        for aircraft in lab._protocol()["aircraft"]
        for weather in lab.WEATHERS
    ]
    return {
        "case_id": case,
        "boundary": trial.boundary,
        "profile_pair": trial.profile_pair,
        "profile": {"start_distance_km": trial.start_distance_km, "speed_kt": trial.speed_kt},
        "clock": dict(lab.CLOCK),
        "tail_definition": TAIL,
        "primary_metric": PRIMARY_METRIC,
        "method": FLOW,
        "maneuver_levels_deg": dict(lab.TURNS),
        "schedule_options": {
            "matched_pairs_per_candidate": lab.SCHEDULE_PAIR_COUNT,
            "short_gap_percentiles": [40, 60],
            "long_gap_percentile": 75,
            "earlier_gap_match_caliper_s": lab.EARLIER_GAP_CALIPER_S,
            "preassigned_schedule_seed_blinded": True,
        },
        "endpoint_source": "fresh_bluebird_simulation",
        "report_clock_source": "opensky_development_history_time_s",
        "candidates": candidates,
    }


def _simulate(case, weather, output):
    """Child entry point: pass fresh profile arguments to the pinned simulator."""
    from simulate_oceanic_twin_cadence import simulate_run

    if version("bluebird-dt") != "0.4.0":
        raise ValueError("Fresh matched trials require Bluebird 0.4.0")
    trial = _trial(case)
    frozen = lab._protocol()
    boundary = next(item for item in frozen["boundaries"] if item["id"] == trial.boundary)
    protocol = {
        **frozen,
        "clock": {**frozen["clock"], "cutoff_s": lab.ISSUE_S, "duration_s": lab.TARGET_S},
    }
    # The same seed, roster and wind configuration give both routes exactly
    # the same per-aircraft forcing. Only the final route leg is different.
    paired = [
        simulate_run(protocol, boundary, (trial.start_distance_km, trial.speed_kt, turn, trial.simulation_seed),
                     weather)
        for turn in lab.TURNS.values()
    ]
    np.testing.assert_array_equal(paired[0][0], paired[1][0])
    np.savez(output, time_s=paired[0][0], states=np.stack([row[1] for row in paired]))


def _bluebird_python():
    override = os.environ.get("BLUEBIRD_PYTHON")
    default = lab.ROOT.parent / "BluebirdATC-v0.4.0/.venv/bin/python"
    if override:
        choices = [Path(override).expanduser()]
    else:
        choices = [default]
        if find_spec("bluebird_dt") is not None:
            choices.append(Path(sys.executable))
    python = next((path for path in choices if path.is_file()), None)
    if python is None:
        raise RuntimeError("Set BLUEBIRD_PYTHON to an interpreter with the pinned Bluebird 0.4.0 environment.")
    # Preserve the final virtual-environment symlink when making the path absolute.
    return python.absolute()


@lru_cache(maxsize=len(TRIALS) * len(lab.WEATHERS))
def _tracks(case, weather):
    with TemporaryDirectory() as directory:
        output = Path(directory) / "tracks.npz"
        run = subprocess.run(
            [str(_bluebird_python()), "-m", "forecast_agents.experience_ablation_lab",
             "--simulate", case, weather, str(output)],
            cwd=lab.ROOT, capture_output=True, text=True, timeout=120, check=False,
        )
        if run.returncode:
            raise RuntimeError(f"Bluebird failed for {case} {weather}: {run.stderr.strip()[-2200:]}")
        with np.load(output) as archive:
            clock, states = archive["time_s"], archive["states"]
    protocol = lab._protocol()
    step = protocol["clock"]["step_s"]
    np.testing.assert_array_equal(clock, np.arange(0, lab.TARGET_S + 1, step))
    if states.shape != (len(lab.TURNS), len(clock), len(protocol["aircraft"]), 3):
        raise ValueError(f"Unexpected track shape for {case} {weather}: {states.shape}")
    prefix = clock <= lab.ISSUE_S
    if clock[prefix][-1] != lab.ISSUE_S:
        raise ValueError("Issue time falls off the simulation grid")
    np.testing.assert_array_equal(states[0, prefix], states[1, prefix])
    clock.flags.writeable = False
    states.flags.writeable = False
    return clock, states


def eligibility_preflight(case):
    """Check the common prefix and future maneuver without fitting or scoring forecasts."""
    plan = menu(case)
    for weather in lab.WEATHERS:
        clock, states = _tracks(case, weather)
        for plane in range(states.shape[2]):
            lab._confirm_maneuver(clock, states[:, :, plane])
    return {"case_id": case, "eligible_candidates": len(plan["candidates"])}


def _report_clock(case):
    schedules = lab._schedules(TAIL, _trial(case).schedule_seed)
    pairs = schedules["pairs"]
    report_times = np.asarray([pair[gap]["report_seconds"] for gap in ("short", "long") for pair in pairs])
    count = lab.SCHEDULE_PAIR_COUNT
    if (report_times.shape != (2 * count, lab.CLOCK["report_count"])
            or not np.isfinite(report_times).all()
            or np.unique(report_times, axis=0).shape[0] != len(report_times)
            or not np.all(report_times[:, 0] >= 0)
            or not np.all(np.diff(report_times, axis=1) > 0)
            or not np.all(report_times[:, -1] == lab.ISSUE_S)):
        raise ValueError("The report clocks must be unique, increasing and available by issue")
    latest_gaps = report_times[:, -1] - report_times[:, -2]
    earlier_gaps = report_times[:, 1] - report_times[:, 0]
    short_lower, short_upper = schedules["typical_latest_gap_bounds_s"]
    if (not np.all((short_lower <= latest_gaps[:count]) & (latest_gaps[:count] <= short_upper))
            or not np.all(latest_gaps[count:] >= schedules["tail_latest_gap_threshold_s"])
            or not np.all(latest_gaps[count:] > latest_gaps[:count])
            or not np.all(abs(earlier_gaps[count:] - earlier_gaps[:count]) <= lab.EARLIER_GAP_CALIPER_S)):
        raise ValueError("The matched earlier gaps or the latest-gap intervention failed validation")
    return schedules, report_times


def _flow_error_cells(draws, basis, targets, origin):
    """Return per-timing errors in km, with dimensions route, gap, timing pair."""
    from score_oceanic_twin_cadence import east_north

    truth_in_heading_frame = np.einsum("td,ndk->tnk", east_north(targets, origin), basis)
    # Draws are model seed × report schedule × ensemble draw × east/north in the
    # heading frame. Apply the source point-error reduction independently per seed.
    seed_means_m = draws.mean(axis=2)
    error_km = np.linalg.norm(seed_means_m[None] - truth_in_heading_frame[:, None], axis=-1).mean(axis=1) / 1000
    count = lab.SCHEDULE_PAIR_COUNT
    return error_km.reshape(len(lab.TURNS), 2, count)


def _summarize_cells(errors):
    straight, turn = errors[:, 1] - errors[:, 0]
    interaction = turn - straight
    return {
        "flow_cell_horizontal_error_km": {
            cell: float(values.mean())
            for cell, values in zip(lab.CELLS, errors.reshape(len(lab.CELLS), -1), strict=True)
        },
        "straight_long_minus_short_km": float(straight.mean()),
        "turn_long_minus_short_km": float(turn.mean()),
        "signed_flow_gap_turn_interaction_km": float(interaction.mean()),
        "interaction_range_across_timing_pairs_km": [float(interaction.min()), float(interaction.max())],
    }


def _evaluate_candidate(case, candidate, report_times, fitted):
    clock, states = _tracks(case, candidate["weather"])
    plane = next(index for index, spec in enumerate(lab._protocol()["aircraft"])
                 if spec["id"] == candidate["aircraft"])
    tracks = states[:, :, plane]
    at_issue = clock <= lab.ISSUE_S
    reports = lab._report_positions(clock[at_issue], tracks[0, at_issue], report_times)
    np.testing.assert_array_equal(reports, lab._report_positions(clock[at_issue], tracks[1, at_issue], report_times))
    # The common report positions and clocks produce one numerical forecast per
    # schedule. The identical draws are then scored against the two targets.
    basis, forecasts = lab._forecast(reports, report_times, fitted)
    draws = forecasts[FLOW]
    recipe = lab._protocol()["source_model"]
    if (draws.shape != (len(recipe["seeds"]), len(report_times), recipe["draws"], 2)
            or not np.isfinite(draws).all()):
        raise ValueError(f"Invalid frozen flow forecast for {case} {candidate['candidate_id']}")
    confirmation = lab._confirm_maneuver(clock, tracks)
    target_index = np.searchsorted(clock, lab.TARGET_S)
    if clock[target_index] != lab.TARGET_S:
        raise ValueError("Forecast target falls off the simulation grid")
    errors = _flow_error_cells(draws, basis, tracks[:, target_index], reports[0, -1])
    return {
        **candidate,
        **_summarize_cells(errors),
        "maneuver_confirmation": confirmation,
        "track_sha256": sha256(np.asarray(tracks, dtype="<f8").tobytes()).hexdigest(),
        "forecast_draws_sha256": sha256(np.asarray(draws, dtype="<f8").tobytes()).hexdigest(),
    }


def oracle(case):
    """Score all eight candidates after all experimental choices have been frozen."""
    plan = menu(case)
    trial = _trial(case)
    schedules, report_times = _report_clock(case)
    fitted, _, calibration_diff = lab._frozen_model()
    rows = [_evaluate_candidate(case, candidate, report_times, fitted) for candidate in plan["candidates"]]
    return {
        "case_id": case,
        "boundary": trial.boundary,
        "profile_pair": trial.profile_pair,
        "clock": plan["clock"],
        "primary_metric": PRIMARY_METRIC,
        "method": FLOW,
        "tail_definition": TAIL,
        "simulation_seed": trial.simulation_seed,
        "schedule_seed": trial.schedule_seed,
        "schedules": schedules,
        "candidates": rows,
        "provenance": {
            "endpoint_source": plan["endpoint_source"],
            "report_clock_source": plan["report_clock_source"],
            "report_clock_source_sha256": lab.OPEN_SKY_SHA256,
            "bluebird_distribution_version": "0.4.0",
            "reference_bluebird_commit": lab.BLUEBIRD_COMMIT,
            "frozen_model_manifest_sha256": lab.MODEL_MANIFEST_SHA256,
            "frozen_protocol_sha256": lab.PROTOCOL_SHA256,
            "maximum_source_calibration_difference_m": calibration_diff[FLOW],
            "common_report_histories_within_route_pairs": True,
            "common_report_clocks_across_candidates": True,
            "shared_weather_forcing_within_route_pairs": True,
            "identical_draws_reused_under_both_truths": True,
            "forecasts_built_before_target_lookup": True,
            "live_data": False,
        },
    }


if __name__ == "__main__":
    if len(sys.argv) != 5 or sys.argv[1] != "--simulate" or sys.argv[3] not in lab.WEATHERS:
        raise SystemExit("Use cases(), menu(), and oracle() from the benchmark runner.")
    _simulate(*sys.argv[2:])
