"""SUBSTANTIVE: build and verify the two-profile Bluebird architecture holdout."""

import argparse
from copy import deepcopy
from functools import cached_property
import json
import math
from pathlib import Path
from statistics import mean
import sys

from forecast_agents.evidence import (
    AGES, BASELINES, ISSUE_MIN, METRICS, TARGET_MIN, _center_fields,
    _load, _local_xy, _side, _verify,
)
from scripts.boundary_age_geometry import lat_lon_to_boundary_xy, signed_distance

ROOT = Path(__file__).resolve().parents[1]
HOLDOUT_DIR = ROOT / "outputs/forecast_pilot/atlantic_agent_holdout_v1"
HOLDOUT_CASES = {
    "gander_shanwick_p1": ("gander_shanwick", "Gander–Shanwick", 1, 29),
    "new_york_santa_maria_p2": ("new_york_santa_maria", "New York Oceanic East–Santa Maria", 2, 41),
}
EXCLUDED_PROFILES = (0, 3, 7)
ENERGY = "energy_score_km"
SCORE_METRICS = (*METRICS, ENERGY)
PROVENANCE = "simulation_archive_replay"
ENERGY_REASON = "Empirical energy score from saved endpoint draws. Constant velocity is a point mass."
SOURCE_MANIFEST_SHA256 = "0058af0ca0deea345c1a8a998b1ab6f4b940287fa7a012b28ba9388d8a4987c7"


def _flight_id(case):
    boundary, _, profile, _ = HOLDOUT_CASES[case]
    return f"{boundary}__p{profile}__steady__E1"


def _window_id(case, age):
    return f"{_flight_id(case)}__age{age:02d}"


def _scoring_row(window, outcome, methods):
    return {
        **{key: window[key] for key in ("case", "case_id", "age_min", "issue_min", "target_min")},
        "methods": methods,
        "truth_signed_distance_km": outcome["truth_signed_distance_km"],
        ENERGY: {key: method["metrics"][ENERGY] for key, method in methods.items()},
        "energy_score_reason": ENERGY_REASON,
        "provenance": PROVENANCE,
    }


def _method_scores(predictions):
    return {
        "valid": True,
        "predictions": predictions,
        "metrics": {key: mean(prediction[key] for prediction in predictions) for key in SCORE_METRICS},
    }


def _scored_prediction(prediction, truth_distance, horizontal_error, energy):
    distance = prediction["predicted_signed_distance_km"]
    error = distance - truth_distance
    return {
        **prediction,
        "horizontal_error_km": horizontal_error,
        "signed_distance_error_km": error,
        "absolute_signed_distance_error_km": abs(error),
        "covered80": horizontal_error <= prediction["radius80_km"],
        "correct_side": _side(distance) == _side(truth_distance),
        ENERGY: energy,
    }


class HoldoutArchive:
    """Expose only pre-forecast files until both ages have been forecast."""

    def __init__(self, directory=HOLDOUT_DIR):
        self.directory = Path(directory)
        self._forecasted = set()
        self._released = {}

    @cached_property
    def _manifest(self):
        document, _ = _load(self.directory / "manifest.json")
        _verify(document["schema_version"], 1, "holdout schema")
        _verify(document["selected_cases"], list(HOLDOUT_CASES), "holdout selection")
        _verify(document["future_state_poisoning_passed"], True, "holdout censoring")
        _verify(document["source"]["manifest_sha256"], SOURCE_MANIFEST_SHA256, "holdout source manifest pin")
        return document

    def _read(self, filename):
        document, digest = _load(self.directory / filename)
        _verify(digest, self._manifest["sha256"][filename], f"holdout {filename} digest")
        return document

    @cached_property
    def _inputs(self):
        records = self._read("inputs.json")
        _verify([row["case_id"] for row in records],
                [_window_id(case, age) for case in HOLDOUT_CASES for age in AGES], "holdout window set")
        return {row["case_id"]: row for row in records}

    @cached_property
    def _draws(self):
        return self._read("draws.json")

    @cached_property
    def _outcomes(self):
        return self._read("outcome.json")

    @cached_property
    def _reference(self):
        return {row["case_id"]: row for row in self._read("expected_reference.json")}

    def _window(self, case, age):
        if not isinstance(case, str) or case not in HOLDOUT_CASES:
            raise ValueError("Unknown Bluebird holdout case")
        if type(age) is not int or age not in AGES:
            raise ValueError("Report age must be 0 or 10 minutes")
        row = self._inputs[_window_id(case, age)]
        minutes = [10 - age, 15 - age, 20 - age]
        _verify([row["case"], row["age_min"], row["issue_min"], row["target_min"], row["report_minutes"]],
                [case, age, ISSUE_MIN, TARGET_MIN, minutes], "holdout window clock")
        _verify([report["minute"] for report in row["reports"]], minutes, "holdout report minutes")
        _verify(row["origin_lat_lon"], row["reports"][-1]["lat_lon"], "holdout report origin")
        return row

    def scenario(self, case):
        row = self._window(case, AGES[0])
        boundary_id, boundary, profile, seed = HOLDOUT_CASES[case]
        return {
            "case": case, "boundary": boundary, "boundary_id": boundary_id, "role": "held_out_profile",
            "flight_id": _flight_id(case), "profile_index": profile, "profile_seed": seed, "weather": "steady",
            "aircraft": "E1", "direction": "eastbound", "age_minutes": list(AGES), "issue_min": ISSUE_MIN,
            "target_min": TARGET_MIN, "boundary_lon_deg": row["boundary_lon_deg"],
            "boundary_lat_deg": row["boundary_lat_deg"], "provenance": PROVENANCE, "live_data": False,
        }

    def observe(self, case, age):
        row = self._window(case, age)
        fields = ("case", "case_id", "age_min", "issue_min", "target_min", "report_minutes",
                  "latest_report_min", "reports", "origin_lat_lon", "constant_velocity_east_north_km",
                  "forecast_frame", "provenance")
        return {field: deepcopy(row[field]) for field in fields}

    def _validate_forecasts(self, row):
        methods = row["methods"]
        _verify(list(methods), list(BASELINES), "holdout forecast methods")
        for name, method in methods.items():
            _verify(method["valid"], True, "holdout valid forecast")
            _verify([item["seed"] for item in method["predictions"]], BASELINES[name], f"{name} seeds")
            for item in method["predictions"]:
                draws = self._draws[item["draws_key"]]
                count = item["draw_count"]
                _verify(count, 1 if name == "two_report_constant_velocity" else 32, f"{name} draw rule")
                _verify(len(draws), count, f"{name} draw count")
                center = [mean(draw[axis] for draw in draws) for axis in (0, 1)]
                for field, value in _center_fields(row, center, item["radius80_km"]).items():
                    _verify(item[field], value, f"{name} {field}")

    def forecast(self, case, age):
        row = self._window(case, age)
        self._validate_forecasts(row)
        self._forecasted.add((case, age))
        result = {key: deepcopy(row[key]) for key in
                  ("case", "case_id", "age_min", "issue_min", "target_min", "methods", "provenance")}
        # The model sees disk forecasts and sample counts. The saved draws remain
        # outside the tool payload and support exact energy scoring after release.
        for method in result["methods"].values():
            for prediction in method["predictions"]:
                del prediction["draws_key"]
        return result

    def outcome(self, case):
        window = self._window(case, AGES[0])
        if any((case, age) not in self._forecasted for age in AGES):
            raise RuntimeError("Release the target outcome after both ages have been forecast")
        outcome = self._outcomes[case]
        projected = lat_lon_to_boundary_xy(window, outcome["truth_lat_lon"])
        _verify(outcome["truth_signed_distance_km"], signed_distance(window, projected), "holdout outcome geometry")
        _verify([outcome["case"], outcome["flight_id"], outcome["issue_min"], outcome["target_min"]],
                [case, _flight_id(case), ISSUE_MIN, TARGET_MIN], "holdout outcome identity")
        self._released[case] = outcome
        return deepcopy(outcome)

    def score(self, case, age):
        window = self._window(case, age)
        if case not in self._released:
            raise RuntimeError("Score the forecast after the target outcome has been released")
        outcome = self._released[case]
        truth_xy = _local_xy(outcome["truth_lat_lon"], window["origin_lat_lon"])
        truth_distance = outcome["truth_signed_distance_km"]
        reference = self._reference[window["case_id"]]
        methods = {}
        for name, method in window["methods"].items():
            predictions = []
            for prediction in method["predictions"]:
                draws = self._draws[prediction["draws_key"]]
                distance = math.dist(prediction["center_east_north_km"], truth_xy)
                # The empirical energy score uses independent draws from the
                # sample distribution with replacement, including diagonal terms.
                energy = mean(math.dist(draw, truth_xy) for draw in draws)
                energy -= 0.5 * mean(math.dist(left, right) for left in draws for right in draws)
                scored = _scored_prediction(prediction, truth_distance, distance, energy)
                del scored["draws_key"]
                stored, = (row for row in reference["methods"][name]["predictions"]
                           if row["seed"] == scored["seed"])
                for key in SCORE_METRICS:
                    _verify(scored[key], stored[key], f"{name} held-out seed {scored['seed']} {key}")
                predictions.append(scored)
            methods[name] = _method_scores(predictions)
            for key in SCORE_METRICS:
                _verify(methods[name]["metrics"][key], reference["methods"][name]["metrics"][key],
                        f"{name} held-out mean {key}")
        return _scoring_row(window, outcome, methods)


def _prepare(output):
    # These archive-build dependencies are intentionally absent from the
    # read-only tool path used by the agent and evaluator.
    sys.path.insert(0, str(ROOT / "scripts"))
    import numpy as np
    import torch
    from prepare_boundary_age import exact_indices, forecast_with_poisoning_check, write_frozen_json
    from run_oceanic_report_forecasts import errors
    from score_oceanic_twin_cadence import OUTPUT, PROTOCOL_SHA256, digest, east_north, freeze_model, load_protocol

    config = load_protocol()
    source_manifest, source_digest = _load(OUTPUT / "source_manifest.json")
    _verify(source_digest, SOURCE_MANIFEST_SHA256, "frozen cadence source manifest digest")
    _verify(source_manifest["protocol_sha256"], PROTOCOL_SHA256, "source protocol digest")
    states_path = OUTPUT / "states.npz"
    cadence_path = OUTPUT / "forecasts.npz"
    _verify(digest(states_path), source_manifest["states_sha256"], "source simulator-state digest")
    _verify(digest(cadence_path), source_manifest["forecasts_sha256"], "source cadence forecasts digest")
    seeds = config["profile"]["seeds"]
    eligible = sorted(set(range(1, len(seeds))) - set(EXCLUDED_PROFILES))
    boundaries = {item["id"]: item for item in config["boundaries"]}
    _verify([item[0] for item in HOLDOUT_CASES.values()], list(boundaries), "frozen boundary order")
    _verify([item[2] for item in HOLDOUT_CASES.values()], eligible[:len(HOLDOUT_CASES)], "preselected profiles")
    _verify(config["clock"]["cutoff_s"], ISSUE_MIN * 60, "source issue cutoff")
    _verify([item["bearing_deg"] for item in config["aircraft"] if item["id"] == "E1"], [90], "E1 direction")

    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    fitted, radii, training_hashes, max_calibration_error = freeze_model(config)
    _verify(training_hashes, source_manifest["reference_arrays_sha256"], "frozen development and calibration inputs")

    inputs, outcomes, draws_by_seed, references = [], {}, {}, []
    max_age0_cv_difference = 0.0
    with np.load(states_path) as archive, np.load(cadence_path) as cadence:
        seconds = archive["time_s"]
        clock = config["clock"]
        np.testing.assert_array_equal(seconds, np.arange(0, clock["duration_s"] + 1, clock["step_s"]))
        states_all = archive["states_lat_lon_fl"]
        _verify(list(states_all.shape), [source_manifest["expected_run_count"], len(seconds), len(config["aircraft"]), 3],
                "source Bluebird array shape")
        aircraft = archive["aircraft"].tolist().index("E1")
        target_index, = exact_indices(seconds, [TARGET_MIN * 60])
        for case, (boundary_id, _, profile, seed) in HOLDOUT_CASES.items():
            _verify(seeds[profile], seed, "profile seed")
            boundary = boundaries[boundary_id]
            run, = np.flatnonzero((archive["boundary_id"] == boundary_id) &
                                  (archive["profile_index"] == profile) & (archive["weather"] == "steady"))
            states = states_all[run, :, aircraft]
            geometry = {
                "boundary_lat_deg": boundary["latitude_deg"], "boundary_lon_deg": boundary["longitude_deg"],
                "destination_sign": 1,
            }
            rows = []
            for age in AGES:
                reports, features, _, basis, local = forecast_with_poisoning_check(
                    seconds, states, ISSUE_MIN, TARGET_MIN, age, fitted
                )
                origin = reports[-1, :2].tolist()
                case_id = _window_id(case, age)
                report_minutes = features["report_minutes"]
                row = {
                    "case": case, "case_id": case_id, "age_min": age, "issue_min": ISSUE_MIN,
                    "target_min": TARGET_MIN, "report_minutes": report_minutes, "latest_report_min": report_minutes[-1],
                    "reports": [{"minute": minute, "lat_lon": report[:2].tolist(), "flight_level": float(report[2]),
                                 "position_east_north_km": xy}
                                for minute, report, xy in zip(report_minutes, reports, features["positions_east_north_km"])],
                    "origin_lat_lon": origin, "constant_velocity_east_north_km": features["constant_velocity_east_north_km"],
                    "forecast_frame": "Latest-report east and north in kilometres", "provenance": PROVENANCE,
                    **geometry, "methods": {},
                }
                for name, predictor_seeds in BASELINES.items():
                    local_draws = local[name][:, 0]
                    # The archived full cadence experiment consumes one random
                    # stream across a batch. Its stochastic draws are not the
                    # draws of this single-window replay, as in the age pilot.
                    if age == 0 and name == "two_report_constant_velocity":
                        source_row, = np.flatnonzero(np.all(cadence["row_keys"] ==
                                                         [run, aircraft, 300, 600], axis=1))
                        expected = cadence[f"{name}_draws_m"][:, source_row]
                        np.testing.assert_allclose(local_draws, expected, rtol=1e-6, atol=0.001)
                        max_age0_cv_difference = max(max_age0_cv_difference, float(np.max(abs(local_draws - expected))))
                    predictions = []
                    for predictor_seed, draw_set, radius in zip(predictor_seeds, local_draws, np.ravel(radii[name])):
                        km = draw_set @ basis.T / 1000
                        draw_key = f"{case_id}__{name}__{predictor_seed}"
                        draws_by_seed[draw_key] = km.tolist()
                        predictions.append({
                            "seed": predictor_seed, "draws_key": draw_key, "draw_count": len(km),
                            **_center_fields(row, km.mean(axis=0).tolist(), float(radius / 1000)),
                        })
                    row["methods"][name] = {"valid": True, "predictions": predictions}
                rows.append(row)
            # Reveal and project the raw minute-30 simulator state only after
            # both report-age forecasts have been regenerated and checked.
            truth = states[target_index]
            truth_lat_lon = truth[:2].tolist()
            truth_distance = signed_distance(geometry, lat_lon_to_boundary_xy(geometry, truth_lat_lon))
            crossing_s = float(archive["crossing_s"][run, aircraft])
            _verify(_side(truth_distance), _side(TARGET_MIN * 60 - crossing_s), "target boundary side")
            outcome = {
                "case": case, "flight_id": _flight_id(case), "issue_min": ISSUE_MIN, "target_min": TARGET_MIN,
                "truth_lat_lon": truth_lat_lon, "truth_signed_distance_km": truth_distance,
                "crossing_min": crossing_s / 60, "provenance": PROVENANCE,
            }
            outcomes[case] = outcome
            for row in rows:
                inputs.append(row)
                truth_xy = east_north(truth, np.asarray(row["origin_lat_lon"])) / 1000
                methods = {}
                for name, method in row["methods"].items():
                    predictions = []
                    for prediction in method["predictions"]:
                        ensemble = np.asarray(draws_by_seed[prediction["draws_key"]])
                        horizontal, energy = errors(ensemble[None], truth_xy[None])
                        scored = _scored_prediction(prediction, truth_distance, float(horizontal[0]), float(energy[0]))
                        del scored["draws_key"]
                        predictions.append(scored)
                    methods[name] = _method_scores(predictions)
                references.append(_scoring_row(row, outcome, methods))

    output.mkdir(parents=True, exist_ok=True)
    files = {"inputs.json": inputs, "draws.json": draws_by_seed, "outcome.json": outcomes,
             "expected_reference.json": references}
    files_sha256 = {name: write_frozen_json(output / name, content) for name, content in files.items()}
    manifest = {
        "schema_version": 1, "provenance": PROVENANCE, "selected_cases": list(HOLDOUT_CASES),
        "profile_selection": "In source boundary order, assign the next lowest positive index unused in the OpenAI forecast comparisons.",
        "excluded_profile_indices": list(EXCLUDED_PROFILES),
        "issue_min": ISSUE_MIN, "target_min": TARGET_MIN, "age_minutes": list(AGES),
        "aircraft": "E1", "weather": "steady", "future_state_poisoning_passed": True,
        "draw_frame": "Ordered east/north endpoint pairs in kilometres, relative to the latest report in each window.",
        "energy_score": ENERGY_REASON,
        "sampling": "The frozen baselines use the original report-age pilot’s independent per-window draw regeneration with shared seed settings.",
        "source": {
            "directory": str(OUTPUT.relative_to(ROOT)), "manifest_sha256": source_digest,
            "states_sha256": source_manifest["states_sha256"], "protocol_sha256": PROTOCOL_SHA256,
            "cadence_forecasts_sha256": source_manifest["forecasts_sha256"],
            "development_calibration_sha256": training_hashes,
            "source_forecasts_sha256": source_manifest["source_forecasts_sha256"],
            "maximum_source_calibration_difference_m": max_calibration_error,
            "maximum_age0_cadence_constant_velocity_difference_m": max_age0_cv_difference,
        },
        "sha256": files_sha256,
    }
    write_frozen_json(output / "manifest.json", manifest)
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", help="Regenerate from the frozen simulator and source estimators")
    parser.add_argument("--directory", type=Path, default=HOLDOUT_DIR)
    args = parser.parse_args()
    if args.build:
        _prepare(args.directory)
    archive = HoldoutArchive(args.directory)
    for case in HOLDOUT_CASES:
        for age in AGES:
            archive.forecast(case, age)
        archive.outcome(case)
        for age in AGES:
            score = archive.score(case, age)
            print(score["case_id"], json.dumps(score[ENERGY], allow_nan=False))


if __name__ == "__main__":
    main()
