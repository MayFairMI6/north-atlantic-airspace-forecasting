"""SUBSTANTIVE: score paired Atlantic wind forecasts using frozen archive draws."""

import argparse
import hashlib
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np

PILOT = Path(__file__).resolve().parents[1] / "outputs/forecast_pilot"
SOURCE = PILOT / "oceanic_twin_cadence_v1"
STUDY = PILOT / "atlantic_wind_pair_v1"
PROTOCOL_SHA256 = "8946a92d0cda8f4cad9ef4a6f1efea709033737694cd4fb6989bfdd20e8f160e"
CADENCE_S = 300
ISSUE_S = 1200
HORIZON_S = 600
EXPECTED_CASES = 128
PROFILES_PER_BOUNDARY = 8
# Match the original frozen cadence evaluation's projection, draws and bootstrap.
SOURCE_METRES_PER_DEGREE = np.pi * 6_371_000 / 180
ARCHIVE_TOLERANCE_M = 1e-8
WIND_TOLERANCE_MPS = 1e-12
BOOTSTRAP_DRAWS = 4000
BOOTSTRAP_SEED = 924
PRIMARY_ACCURACY = 0.75
SYMMETRIC_ACCURACIES = (0.5, PRIMARY_ACCURACY, 1.0)
METHODS = {
    "flow": "source_heading_aligned_flow",
    "constant_velocity": "two_report_constant_velocity",
}
TRUTHS = ("no_reversal", "reversal")
SIGNALS = ("quiet", "warning")
CELLS = ("correct_quiet", "false_alarm", "missed_reversal", "detected_reversal")


def checked_json(path, expected_hash):
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != expected_hash:
        raise ValueError(f"{path.name} failed its frozen SHA-256 check")
    return json.loads(data)


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def project_east_north(endpoint, origin):
    """Convert lat/lon in degrees to local east/north displacement in metres."""
    scale = SOURCE_METRES_PER_DEGREE * np.column_stack(
        (np.cos(np.deg2rad(origin[:, 0])), np.ones(len(origin)))
    )
    return (endpoint[..., [1, 0]] - origin[:, [1, 0]]) * scale


def issue_forecasts(archive, select, heading_basis, protocol):
    """Construct both signals using only the archived prefix forecasts and protocol."""
    prior = np.array(protocol["prior_wind_east_north_mps"], dtype=float)
    issued = np.array(
        [protocol["no_warning_wind_east_north_mps"],
         protocol["issued_warning_wind_east_north_mps"]],
        dtype=float,
    )
    np.testing.assert_array_equal(issued[0], prior)
    # Track-derived ground motion already includes the prior wind. Add the
    # forecast change alone, in metres, to each seed's point forecast.
    shift_m = (issued - prior) * HORIZON_S
    model_forecasts = {}
    for method, archived_key in METHODS.items():
        # The draw array is seed × case × draw × along/cross-track metre.
        heading_centres = archive[archived_key + "_draws_m"][:, select].mean(axis=2)
        east_north_centres = np.einsum("nij,snj->sni", heading_basis, heading_centres)
        issued_centres = east_north_centres[None] + shift_m[:, None, None, :]
        np.testing.assert_array_equal(issued_centres[0], east_north_centres)
        model_forecasts[method] = (heading_centres, east_north_centres, issued_centres)
    return prior, issued, model_forecasts


def score_cells(prior, issued, model_forecasts, endpoints, realized_winds):
    """Return per-case errors on axes truth × signal × case."""
    # Neither target positions nor target winds enter the issue function.
    # Each signal/track forecast is broadcast unchanged to both truth arms.
    wind_persistence = np.linalg.norm(prior - realized_winds, axis=-1)
    wind_predictions = np.broadcast_to(issued, (len(TRUTHS), *issued.shape))
    np.testing.assert_array_equal(wind_predictions[0], wind_predictions[1])
    wind_issued = np.linalg.norm(
        wind_predictions[:, :, None, :] - realized_winds[:, None], axis=-1,
    )
    baselines = {
        "wind_vector_error_mps": np.broadcast_to(wind_persistence[:, None], wind_issued.shape),
    }
    updates = {"wind_vector_error_mps": wind_issued}
    for method, (_, centre, corrected) in model_forecasts.items():
        targets = endpoints[:, None, None, :, :]
        prediction = np.broadcast_to(corrected, (len(TRUTHS), *corrected.shape))
        np.testing.assert_array_equal(prediction[0], prediction[1])
        # The original comparison computes an error for each seed's draw
        # mean and averages the errors over seeds, equally per flight case.
        base = np.linalg.norm(centre[None, None] - targets, axis=-1).mean(axis=2)
        updated = np.linalg.norm(prediction - targets, axis=-1).mean(axis=2)
        key = method + "_endpoint_error_m"
        baselines[key] = np.broadcast_to(base, updated.shape)
        updates[key] = updated
    for key, base in baselines.items():
        np.testing.assert_array_equal(base[:, 0], updates[key][:, 0])
        if not np.isfinite(updates[key]).all() or not np.isfinite(base).all():
            raise ValueError(f"Nonfinite {key} reached evaluation")
    return baselines, updates


def accuracy_weights(accuracy):
    # Each truth is equally probable. Sensitivity and specificity are both
    # accuracy, so correct and incorrect signals share each truth's 1/2.
    return 0.5 * np.array(
        [[accuracy, 1 - accuracy], [1 - accuracy, accuracy]], dtype=float,
    )


def break_even_accuracy(delta):
    inaccurate = float(np.sum(delta * accuracy_weights(0.0)))
    accurate = float(np.sum(delta * accuracy_weights(1.0)))
    slope = accurate - inaccurate
    value = -inaccurate / slope if slope else None
    return {
        "symmetric_accuracy": value if value is not None and 0 <= value <= 1 else None,
        "all_accuracies_tie": inaccurate == accurate == 0,
        "delta_at_zero_accuracy": inaccurate,
        "delta_at_perfect_accuracy": accurate,
    }


def profile_bootstrap_indices(boundaries, profiles, select):
    """Stratify by boundary and keep all selected observations of each profile."""
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    site_draws = []
    for boundary in np.unique(boundaries[select]):
        in_boundary = select & (boundaries == boundary)
        profile_rows = [
            np.flatnonzero(in_boundary & (profiles == profile))
            for profile in np.unique(profiles[in_boundary])
        ]
        if len(profile_rows) != PROFILES_PER_BOUNDARY:
            raise ValueError(f"{boundary} does not have {PROFILES_PER_BOUNDARY} profiles")
        if len({len(rows) for rows in profile_rows}) != 1:
            raise ValueError(f"{boundary} has an unbalanced number of cases across profiles")
        choice = rng.integers(len(profile_rows), size=(BOOTSTRAP_DRAWS, len(profile_rows)))
        site_draws.append(np.asarray(profile_rows)[choice].reshape(BOOTSTRAP_DRAWS, -1))
    return np.concatenate(site_draws, axis=1)


def comparison(base, updated, delta, select, resamples):
    mean_delta = delta[select].mean(axis=-1)
    boot_delta = delta[resamples].mean(axis=-1)
    return {
        "persistence_mean": float(base[select].mean()),
        "issued_mean": float(updated[select].mean()),
        "issued_minus_persistence": float(mean_delta),
        "paired_profile_bootstrap_95": np.quantile(boot_delta, [0.025, 0.975]).tolist(),
    }


def summarize(select, boundaries, profiles, baselines, updates, realized_winds, issued):
    draws = profile_bootstrap_indices(boundaries, profiles, select)
    groups = {
        "cases": int(select.sum()),
        "profiles_by_boundary": {
            str(site): len(np.unique(profiles[select & (boundaries == site)]))
            for site in np.unique(boundaries[select])
        },
        "four_cells": {},
        "symmetric_accuracy": {},
        "break_even": {},
    }
    deltas = {key: updates[key] - base for key, base in baselines.items()}
    for cell, (truth, signal) in zip(CELLS, np.ndindex(len(TRUTHS), len(SIGNALS))):
        cell_results = {
            "truth": TRUTHS[truth],
            "signal": SIGNALS[signal],
            "issued_east_north_mps": issued[signal].tolist(),
            "actual_interval_mean_east_north_mps": realized_winds[truth, select].mean(axis=0).tolist(),
        }
        for key, base in baselines.items():
            cell_results[key] = comparison(
                base[truth, signal], updates[key][truth, signal],
                deltas[key][truth, signal], select, draws,
            )
        groups["four_cells"][cell] = cell_results
    for accuracy in SYMMETRIC_ACCURACIES:
        weights = accuracy_weights(accuracy)[..., None]
        groups["symmetric_accuracy"][str(accuracy)] = {
            key: comparison(
                (base * weights).sum(axis=(0, 1)), (updates[key] * weights).sum(axis=(0, 1)),
                (deltas[key] * weights).sum(axis=(0, 1)), select, draws,
            )
            for key, base in baselines.items()
        }
    for key, delta in deltas.items():
        groups["break_even"][key] = break_even_accuracy(delta[..., select].mean(axis=-1))
    return groups


def load_cadence(source, protocol):
    manifest = json.loads((source / "source_manifest.json").read_text())
    source_hashes = {}
    for name in ("forecasts", "states"):
        source_hashes[name] = sha256(source / f"{name}.npz")
        if source_hashes[name] != manifest[f"{name}_sha256"]:
            raise ValueError(f"{name} failed the archived SHA-256 check")
    source_protocol = checked_json(source / "protocol.json", manifest["protocol_sha256"])
    np.testing.assert_array_equal(
        source_protocol["weather"]["background_east_north_mps"],
        protocol["prior_wind_east_north_mps"],
    )
    if source_protocol["clock"]["cutoff_s"] != ISSUE_S:
        raise ValueError("Cadence study issue time differs from the frozen design")
    with np.load(source / "states.npz", allow_pickle=False) as archive:
        states = dict(archive)
    with np.load(source / "forecasts.npz", allow_pickle=False) as archive:
        all_rows = archive["row_keys"]
        select = (all_rows[:, 2] == CADENCE_S) & (all_rows[:, 3] == HORIZON_S)
        rows = all_rows[select]
        run, aircraft = rows[:, :2].T
        expected_pairs = np.indices((len(states["boundary_id"]), len(states["aircraft"])))
        np.testing.assert_array_equal(rows[:, :2], expected_pairs.reshape(2, -1).T)
        if len(rows) != EXPECTED_CASES:
            raise ValueError("Expected all 128 cadence-study aircraft cases")
        basis = archive["heading_basis_east_north"][select]
        np.testing.assert_allclose(
            np.einsum("nij,nik->njk", basis, basis),
            np.broadcast_to(np.eye(2), basis.shape), atol=1e-12, rtol=0,
        )
        # Freeze both warnings before opening endpoints for either arm.
        prior, issued, forecasts = issue_forecasts(archive, select, basis, protocol)
        origin = archive["origin_lat_lon_fl"][select]
        target = archive["endpoint_lat_lon_fl"][select]
        truth_heading = archive["truth_heading_m"][select]
    track = states["states_lat_lon_fl"]
    issue_idx, = np.flatnonzero(states["time_s"] == ISSUE_S)
    target_idx, = np.flatnonzero(states["time_s"] == ISSUE_S + HORIZON_S)
    np.testing.assert_array_equal(track[run, issue_idx, aircraft], origin)
    np.testing.assert_array_equal(track[run, target_idx, aircraft], target)
    truth_en = project_east_north(target, origin)
    np.testing.assert_allclose(
        np.einsum("nij,nj->ni", basis, truth_heading), truth_en,
        atol=ARCHIVE_TOLERANCE_M, rtol=0,
    )
    for method, (heading, east_north, _) in forecasts.items():
        original_error = np.linalg.norm(heading - truth_heading[None], axis=-1)
        projected_error = np.linalg.norm(east_north - truth_en[None], axis=-1)
        np.testing.assert_allclose(original_error, projected_error, atol=ARCHIVE_TOLERANCE_M, rtol=0)
    return states, source_protocol, source_hashes, run, aircraft, origin, target, prior, issued, forecasts


def verify_simulation_receipt(targets, source_protocol, source_hashes, states):
    # The simulator verifies full paths and prefixes before writing the endpoint-only
    # archive. Bind those checks to the exact archived and generated input files.
    path = targets.with_name("simulation_receipt.json")
    receipt = json.loads(path.read_text())
    step_s = source_protocol["clock"]["step_s"]
    n_runs = len(states["boundary_id"])
    n_frames = len(states["time_s"])
    n_prefix = ISSUE_S // step_s + 1
    prefix_hash = hashlib.sha256(states["states_lat_lon_fl"][:, :n_prefix].tobytes()).hexdigest()
    target_hash = sha256(targets)
    expected = {
        "registered_protocol_sha256": PROTOCOL_SHA256,
        "archived_states_sha256": source_hashes["states"],
        "reversal_targets_sha256": target_hash,
        "issue_s": ISSUE_S,
        "target_s": ISSUE_S + HORIZON_S,
        "forcing_step_s": step_s,
        "run_count": n_runs,
        "aircraft_count": EXPECTED_CASES,
        "baseline_bytewise_full_path_frames_per_aircraft": n_frames,
        "baseline_bytewise_crossings": True,
        "reversal_bytewise_prefix_frames_per_aircraft_including_issue": n_prefix,
        "baseline_position_prefix_sha256": prefix_hash,
        "reversal_position_prefix_sha256": prefix_hash,
        "identical_bytewise_pressure_altitude_frames_per_aircraft": n_frames,
        "bytewise_identical_gust_updates_per_aircraft": n_frames - 1,
        "checked_postissue_wind_updates_through_target_per_aircraft": HORIZON_S // step_s,
        "observed_horizontal_position_change_first_postissue_step_aircraft_count": EXPECTED_CASES,
    }
    for key, value in expected.items():
        if receipt.get(key) != value:
            raise ValueError(f"Simulation receipt failed validation for {key}")
    return target_hash, sha256(path)


def load_targets(path, states, source_protocol, run, aircraft, target, prior):
    with np.load(path, allow_pickle=False) as data:
        for key in ("boundary_id", "profile_index", "weather", "aircraft"):
            np.testing.assert_array_equal(data[key], states[key])
        np.testing.assert_array_equal(
            data["profile_seed"], np.asarray(source_protocol["profile"]["seeds"])[states["profile_index"]],
        )
        np.testing.assert_array_equal(data["issue_s"], ISSUE_S)
        np.testing.assert_array_equal(data["target_s"], ISSUE_S + HORIZON_S)
        np.testing.assert_array_equal(data["prior_mean_wind_en_mps"], prior)
        endpoints = np.stack([data[f"{truth}_target_lat_lon_fl"][run, aircraft] for truth in TRUTHS])
        winds = np.stack([data[f"{truth}_mean_wind_en_mps"][run, aircraft] for truth in TRUTHS])
    np.testing.assert_array_equal(endpoints[0], target)
    if endpoints.shape != (len(TRUTHS), EXPECTED_CASES, 3):
        raise ValueError("Target archive does not supply one endpoint per truth and case")
    if winds.shape != (len(TRUTHS), EXPECTED_CASES, 2):
        raise ValueError("Target archive does not supply one interval-mean wind per truth and case")
    return endpoints, winds


def evaluate(targets=STUDY / "reversal_targets.npz", source=SOURCE):
    protocol = checked_json(STUDY / "protocol.json", PROTOCOL_SHA256)
    states, source_protocol, source_hashes, run, aircraft, origin, target, prior, issued, forecasts = (
        load_cadence(source, protocol)
    )
    target_hash, receipt_hash = verify_simulation_receipt(
        targets, source_protocol, source_hashes, states,
    )
    endpoints, winds = load_targets(targets, states, source_protocol, run, aircraft, target, prior)
    np.testing.assert_array_equal(endpoints[0, :, 2], endpoints[1, :, 2])
    actual_change = np.asarray(protocol["reversal_wind_east_north_mps"]) - prior
    np.testing.assert_allclose(
        winds[1] - winds[0], np.broadcast_to(actual_change, winds[0].shape),
        atol=WIND_TOLERANCE_MPS, rtol=0,
    )
    baselines, updates = score_cells(
        prior, issued, forecasts, project_east_north(endpoints, origin), winds,
    )
    boundaries = states["boundary_id"][run]
    profiles = states["profile_index"][run]
    weather = states["weather"][run]
    roster = {row["id"]: row["bearing_deg"] for row in source_protocol["aircraft"]}
    directions = np.array([
        {90: "eastbound", 270: "westbound"}[roster[name]] for name in states["aircraft"][aircraft]
    ])
    axes = {"boundary": boundaries, "direction": directions, "wind_regime": weather}
    archived = json.loads((source / "results.json").read_text())
    archived_points = {
        cell["boundary"]: cell["methods"] for cell in archived["cells"]
        if cell["cadence_s"] == CADENCE_S and cell["horizon_s"] == HORIZON_S
    }
    for boundary in np.unique(boundaries):
        select = boundaries == boundary
        for method, name in METHODS.items():
            measured = baselines[method + "_endpoint_error_m"][0, 0, select].mean()
            np.testing.assert_allclose(
                measured, archived_points[boundary][name]["point_m"],
                atol=ARCHIVE_TOLERANCE_M, rtol=0,
            )
    report = {
        "design": protocol["design"],
        "cadence_s": CADENCE_S,
        "issue_s": ISSUE_S,
        "horizon_s": HORIZON_S,
        "primary_symmetric_accuracy": PRIMARY_ACCURACY,
        "prior_wind_east_north_mps": prior.tolist(),
        "warning_wind_east_north_mps": issued[1].tolist(),
        "warning_displacement_east_north_m": ((issued[1] - prior) * HORIZON_S).tolist(),
        "accuracy_assumption": "Equal truth prevalence. Symmetric accuracy means equal sensitivity and specificity.",
        "score_definition": "Mean Euclidean horizontal error in the archive projection, averaging per-seed mean-draw errors. Wind vector errors use simulator interval means.",
        "difference_definition": "Issued minus persistence. Negative means lower error with the issued signal.",
        "projection": "Local east/north metres based on radius 6,371,000 m and cosine of issue latitude. Pressure altitude excluded.",
        "bootstrap": {"unit": "scenario profile within boundary", "draws": BOOTSTRAP_DRAWS, "seed": BOOTSTRAP_SEED},
        "validation": {
            "exact_archived_endpoints_without_reversal": True,
            "simulation_receipt_matches_archives": True,
            "prefix_matches_archived_digest": True,
            "realized_mean_wind_change_mps_tolerance": WIND_TOLERANCE_MPS,
            "published_archived_control_reproduced": True,
            "archived_control_metres_tolerance": ARCHIVE_TOLERANCE_M,
            "exact_no_signal_identity": True,
            "exact_forecast_identity_across_truth_arms": True,
            "cases": EXPECTED_CASES,
        },
        "input_sha256": {
            "protocol": PROTOCOL_SHA256,
            **source_hashes,
            "targets": target_hash,
            "simulation_receipt": receipt_hash,
        },
        "overall": summarize(
            np.ones(len(run), dtype=bool), boundaries, profiles, baselines, updates, winds, issued,
        ),
        "subgroups": {},
    }
    for key, labels in axes.items():
        report["subgroups"][key] = {
            str(label): summarize(labels == label, boundaries, profiles, baselines, updates, winds, issued)
            for label in np.unique(labels)
        }
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--targets", type=Path, default=STUDY / "reversal_targets.npz")
    parser.add_argument("--out", type=Path, help="Also write an atomic JSON result to this path")
    args = parser.parse_args()
    result = json.dumps(evaluate(args.targets), indent=2, allow_nan=False) + "\n"
    if args.out:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=args.out.parent, delete=False) as temp:
            temp.write(result)
        Path(temp.name).replace(args.out)
    print(result, end="")


if __name__ == "__main__":
    main()
