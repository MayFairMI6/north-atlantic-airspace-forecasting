"""SUBSTANTIVE. Reuse archived Bluebird panels under matched prevailing winds."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from hashlib import sha256
from math import fsum, isclose, sqrt
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from . import budget_profiles as profiles
from . import map_reading as records

frozen = profiles.frozen
lab = frozen.lab
ROOT = lab.ROOT / "outputs" / "forecast_pilot"
ARCHIVE = ROOT / "atlantic_weighting_v1"
OUT = ROOT / "atlantic_prevailing_winds_v1"
WINDS_EN_MPS = {
    "original": (18, -4),
    "reversed": (-18, 4),
    "crosswind": (0, sqrt(340)),
}
ALTERNATIVES = ("reversed", "crosswind")


class UnmatchedProfile(ValueError):
    """A declared design gate failed in a wind/weather cell."""


def _digest(array):
    return sha256(np.asarray(array, dtype="<f8").tobytes()).hexdigest()


def _read_checked(path, digest):
    if records.digest(path) != digest:
        raise ValueError(f"Archived weighting input changed: {path}")
    return records.read(path)


def _inputs_manifest():
    return records.read(ARCHIVE / "input_manifest.json")


def _archived_inputs(case_id, stage, manifest):
    folder = Path("inputs") / case_id
    hashes = manifest["profiles"][case_id]["hashes"]
    menu, geometry, clearance = (
        _read_checked(ARCHIVE / path, hashes[str(path)])
        for path in (folder / "menu.json", folder / "geometry.json", folder / "clearance.json")
    )
    if menu != stage.menu(case_id):
        raise ValueError(f"Archived menu differs from the registered roster: {case_id}")
    return menu["candidates"], geometry, clearance


def _configuration(case_id, regime):
    config = profiles._protocol(case_id)
    return {
        **config,
        "weather": {**config["weather"], "background_east_north_mps": WINDS_EN_MPS[regime]},
    }


def _simulate_prefix(case_id, stage, regime, weather, directory):
    from simulate_oceanic_twin_cadence import route_points

    prefix = profiles._isolated(profiles.mixed, profiles.MIXED_PREFIX_SHA256, "_prevailing_wind_prefix")
    prefix.GRID = profiles.GRID
    prefix.frozen = stage
    paired = []
    # The archived issue integrator stops at issue. Change only the last leg
    # when constructing each route, and compare every saved state through issue.
    for label, turn in lab.TURNS.items():
        path = directory / f"{weather}_{label}.npz"

        def route_with_turn(boundary, aircraft, profile, finish_km):
            distance, speed, _, seed = profile
            return route_points(boundary, aircraft, (distance, speed, turn, seed), finish_km)

        with patch("simulate_oceanic_twin_cadence.route_points", route_with_turn):
            try:
                prefix.simulate_prefix(case_id, weather, path)
            except ValueError as error:
                if "Issue prefix contains a meridian passage" in str(error):
                    raise UnmatchedProfile(f"{regime}/{weather}/{label}: {error}") from error
                raise
        with np.load(path) as archive:
            paired.append((archive["time_s"], archive["states"]))
    clock, states = paired[0]
    np.testing.assert_array_equal(clock, paired[1][0])
    if not np.array_equal(states, paired[1][1]):
        raise UnmatchedProfile(f"{regime}/{weather}: straight and turn states differ through issue")
    return clock, states


def _simulate_alternative(case_id, regime, mode, directory):
    stage = profiles.stage_two(case_id)
    config = _configuration(case_id, regime)
    # The namespace is private to this simulator subprocess. Both the prefix
    # and full runner read the intervention from startup into truth and forecast
    # wind fields, leaving the per-aircraft gust generator and seed unchanged.
    stage.lab = SimpleNamespace(**{**vars(stage.lab), "_protocol": lambda: config})
    clock = None
    weather_states = {}
    try:
        for weather in lab.WEATHERS:
            if mode == "prefix":
                time, states = _simulate_prefix(case_id, stage, regime, weather, directory)
            else:
                path = directory / f"{weather}_full.npz"
                try:
                    stage._simulate(case_id, weather, path, False)
                except ValueError as error:
                    if "Boundary timing failed" in str(error):
                        raise UnmatchedProfile(f"{regime}/{weather}: {error}") from error
                    raise
                except AssertionError as error:
                    # The full runner compares both common clocks and branch
                    # states. The saved prefix is also checked after subprocess return.
                    raise UnmatchedProfile(f"{regime}/{weather}: full run failed common prefix") from error
                with np.load(path) as archive:
                    time, states = archive["time_s"], archive["states"]
            if clock is None:
                clock = time
            else:
                np.testing.assert_array_equal(time, clock)
            weather_states[weather] = states
    except UnmatchedProfile as error:
        records.write(directory / "unmatched.json", str(error))
        return
    np.savez(directory / "tracks.npz", time_s=clock, **weather_states)


def _tracks(case_id, regime, mode):
    with TemporaryDirectory() as folder:
        directory = Path(folder)
        child = subprocess.run(
            [str(frozen.benchmark._bluebird_python()), "-m", __spec__.name,
             "simulate-private", case_id, regime, mode, str(directory)],
            cwd=lab.ROOT, capture_output=True, text=True, timeout=180, check=False,
        )
        if child.returncode:
            raise RuntimeError(f"Bluebird {mode} failed for {case_id}/{regime}: {child.stderr[-4000:]}")
        if (directory / "unmatched.json").is_file():
            raise UnmatchedProfile(records.read(directory / "unmatched.json"))
        with np.load(directory / "tracks.npz") as archive:
            clock = archive["time_s"]
            states = {weather: archive[weather] for weather in lab.WEATHERS}
    stop = lab.ISSUE_S if mode == "prefix" else lab.TARGET_S
    step = lab._protocol()["clock"]["step_s"]
    np.testing.assert_array_equal(clock, np.arange(0, stop + 1, step))
    shape = (len(clock), len(profiles.IDS), 3)
    if mode == "full":
        shape = (len(lab.TURNS), *shape)
    for weather, values in states.items():
        if values.shape != shape or not np.isfinite(values).all():
            raise ValueError(f"Unexpected track array for {case_id}/{regime}/{weather}")
        values.flags.writeable = False
    clock.flags.writeable = False
    return clock, states


def _issue_cells(menu, cases, regime, archived_clearance=None):
    regions = {row["region_id"]: row for case in cases.values() for row in case["regions"]}
    clearance = archived_clearance or {
        cid: round(abs(row["center_east_km"]) - row["east_radius_km"], 6)
        for cid, row in regions.items()
    }
    east, north = WINDS_EN_MPS[regime]
    rows = {}
    for candidate in menu:
        cid = candidate["candidate_id"]
        heading = candidate["initial_bearing_deg"]
        # Route-relative components use the declared due-east/due-west bearing.
        # Positive alongwind is a tailwind; positive crosswind pushes right.
        sign = {90: 1, 270: -1}[heading]
        rows[cid] = {
            "heading_deg": heading,
            "wind": candidate["wind"],
            "level": candidate["flight_level"],
            "clearance_km": clearance[cid],
            "radius_km": regions[cid]["radius_km"],
            "alongwind_mps": east * sign,
            "crosswind_mps": -north * sign,
        }
    return rows


def _issue_profile(case_id, manifest):
    stage = profiles.stage_two(case_id)
    menu, geometry, clearance_rows = _archived_inputs(case_id, stage, manifest)
    clearance = {row["candidate_id"]: row["signed_clearance_km"] for row in clearance_rows}
    issue = {"original": _issue_cells(menu, geometry, "original", clearance)}
    prefix_hashes = {}
    try:
        for regime in ALTERNATIVES:
            clock, states = _tracks(case_id, regime, "prefix")
            stage._tracks = lambda case, weather, prefix_only: (clock, states[weather])
            cases = {weather: stage.public_geometry(case_id, weather) for weather in lab.WEATHERS}
            issue[regime] = _issue_cells(menu, cases, regime)
            prefix_hashes[regime] = {weather: _digest(values) for weather, values in states.items()}
    except UnmatchedProfile as error:
        print(f"{case_id}: excluded at issue — {error}", flush=True)
        return case_id, None, str(error)
    finally:
        stage._tracks = profiles.tracks
    print(f"{case_id}: three issue profiles verified", flush=True)
    return case_id, issue, prefix_hashes


def prepare_issue(out, workers, case_ids=None):
    config = lab._protocol()
    if tuple(config["weather"]["background_east_north_mps"]) != WINDS_EN_MPS["original"]:
        raise ValueError("The original prevailing wind differs from the archived design")
    manifest = _inputs_manifest()
    case_ids = tuple(case_ids or profiles.GRID)
    if list(manifest["profile_order"]) != list(profiles.GRID):
        raise ValueError("Weighting input manifest and archived grid differ")
    lab._frozen_model()
    lab._observed_offsets()
    issue, prefixes, unmatched = {}, {}, {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        for case_id, rows, verification in pool.map(partial(_issue_profile, manifest=manifest), case_ids):
            if rows is None:
                unmatched[case_id] = verification
            else:
                issue[case_id] = rows
                prefixes[case_id] = verification
    if not issue:
        raise ValueError(f"No matched profiles at issue: {unmatched}")
    records.commit(out / "issue.json", issue)
    records.commit(out / "issue_receipt.json", {
        "issue_sha256": records.digest(out / "issue.json"),
        "archived_input_manifest_sha256": records.digest(ARCHIVE / "input_manifest.json"),
        "issue_s": lab.ISSUE_S,
        "target_s": lab.TARGET_S,
        "wind_east_north_mps": {name: list(vector) for name, vector in WINDS_EN_MPS.items()},
        "prefix_sha256": prefixes,
        "prefix_dimensions": "Inclusive issue clock × aircraft in A1–A4 order × latitude, longitude, flight level",
        "prefix_encoding": "C-order little-endian float64 bytes",
        "unmatched_at_issue": unmatched,
    })
    return issue


def _outcome_cells(panel):
    rows = {}
    for candidate in panel["candidates"]:
        cells = candidate["flow_cell_horizontal_error_km"]
        interaction = (cells["turn_long"] - cells["straight_long"]) - (cells["turn_short"] - cells["straight_short"])
        if not isclose(interaction, candidate[frozen.INTERACTION], rel_tol=0, abs_tol=1e-10):
            raise ValueError(f"Saved signed interaction differs from its four error cells: {candidate['candidate_id']}")
        rows[candidate["candidate_id"]] = {
            "interaction_m": 1000 * candidate[frozen.INTERACTION],
            "mean_endpoint_error_m": 1000 * fsum(cells.values()) / len(cells),
        }
    return rows


def _error_cells_m(panel):
    """Preserve all four mean horizontal error cells for independent recalculation."""
    return {
        candidate["candidate_id"]: {
            cell: 1000 * error for cell, error in candidate["flow_cell_horizontal_error_km"].items()
        }
        for candidate in panel["candidates"]
    }


def _score_profile(case_id, prefixes, manifest, issue):
    stage = profiles.stage_two(case_id)
    relative = f"unblinded_panels/{case_id}.json"
    original = _read_checked(ARCHIVE / relative, manifest["panel_sha256"][relative])
    original_schedule = stage._report_times(case_id)[0]
    if original["report_schedules"] != original_schedule:
        raise ValueError(f"Reporting schedules changed relative to archive for {case_id}")
    for candidate in original["candidates"]:
        confirmation = candidate["maneuver_confirmation"]
        if not confirmation["preissue_tracks_identical"] or not confirmation["realized_after_issue_by_target"]:
            raise ValueError(f"Archived profile fails the maneuver gate: {case_id}")
    outcomes = {"original": _outcome_cells(original)}
    error_cells = {"original": _error_cells_m(original)}
    confirmations = {}
    try:
        for regime in ALTERNATIVES:
            clock, states = _tracks(case_id, regime, "full")
            through_issue = clock <= lab.ISSUE_S
            for weather, values in states.items():
                for branch in values:
                    if _digest(branch[through_issue]) != prefixes[regime][weather]:
                        raise UnmatchedProfile(f"{regime}/{weather}: full track disagrees with sealed prefix")
                for plane_index, plane in enumerate(profiles.IDS):
                    try:
                        lab._confirm_maneuver(clock, values[:, :, plane_index])
                    except ValueError as error:
                        raise UnmatchedProfile(f"{regime}/{weather}/{plane}: {error}") from error
            stage._tracks = lambda case, weather, prefix_only: (clock, states[weather])
            panel = stage.hidden_panel(case_id)
            if panel["report_schedules"] != original_schedule:
                raise ValueError(f"Reporting schedules changed by prevailing wind: {case_id}/{regime}")
            outcomes[regime] = _outcome_cells(panel)
            error_cells[regime] = _error_cells_m(panel)
            confirmations[regime] = {
                candidate["candidate_id"]: candidate["maneuver_confirmation"]
                for candidate in panel["candidates"]
            }
    except UnmatchedProfile as error:
        print(f"{case_id}: excluded at target — {error}", flush=True)
        return case_id, None, str(error), None
    finally:
        stage._tracks = profiles.tracks
    if any(set(rows) != set(issue[regime]) for regime, rows in outcomes.items()):
        raise ValueError(f"Outcome roster differs from issue menu: {case_id}")
    print(f"{case_id}: matched issue prefixes, maneuvers, and error cells verified", flush=True)
    return case_id, outcomes, confirmations, error_cells


def release_outcomes(out, workers, freeze_path, freeze_sha256):
    if records.digest(freeze_path) != freeze_sha256:
        raise ValueError("The choice seal is required to release outcomes")
    receipt = records.read(out / "issue_receipt.json")
    issue = _read_checked(out / "issue.json", receipt["issue_sha256"])
    manifest = records.read(ARCHIVE / "outcome_manifest.json")
    lab._frozen_model()
    lab._observed_offsets()
    outcomes, confirmations, error_cells, unmatched = {}, {}, {}, {}

    def score(case_id):
        return _score_profile(case_id, receipt["prefix_sha256"][case_id], manifest, issue[case_id])

    with ThreadPoolExecutor(max_workers=workers) as pool:
        for case_id, rows, verification, cells in pool.map(score, issue):
            if rows is None:
                unmatched[case_id] = verification
            else:
                outcomes[case_id] = rows
                confirmations[case_id] = verification
                error_cells[case_id] = cells
    if not outcomes:
        raise ValueError(f"No verified outcomes: {unmatched}")
    if records.digest(freeze_path) != freeze_sha256:
        raise ValueError("The choice seal changed while outcomes were scored")
    records.commit(out / "outcomes.json", outcomes)
    records.commit(out / "error_cells.json", error_cells)
    records.commit(out / "outcome_receipt.json", {
        "issue_sha256": receipt["issue_sha256"],
        "choice_freeze_sha256": freeze_sha256,
        "outcomes_sha256": records.digest(out / "outcomes.json"),
        "archived_outcome_manifest_sha256": records.digest(ARCHIVE / "outcome_manifest.json"),
        "unmatched_at_issue": receipt["unmatched_at_issue"],
        "unmatched_at_target": unmatched,
        "maneuver_confirmations": confirmations,
    })
    return outcomes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    actions = parser.add_subparsers(dest="action", required=True)
    issue = actions.add_parser("issue")
    outcomes = actions.add_parser("outcomes")
    for action in (issue, outcomes):
        action.add_argument("--out", type=Path, default=OUT)
        action.add_argument("--workers", type=int, default=4, choices=range(1, 9))
    issue.add_argument("--case", choices=profiles.GRID, action="append")
    outcomes.add_argument("--freeze", type=Path, required=True)
    outcomes.add_argument("--freeze-sha256", required=True)
    simulate = actions.add_parser("simulate-private")
    simulate.add_argument("case_id", choices=profiles.GRID)
    simulate.add_argument("regime", choices=ALTERNATIVES)
    simulate.add_argument("mode", choices=("prefix", "full"))
    simulate.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.action == "simulate-private":
        _simulate_alternative(args.case_id, args.regime, args.mode, args.directory)
    elif args.action == "issue":
        prepare_issue(args.out, args.workers, args.case)
    else:
        release_outcomes(args.out, args.workers, args.freeze, args.freeze_sha256)


if __name__ == "__main__":
    main()
