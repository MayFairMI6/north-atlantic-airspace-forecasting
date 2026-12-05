"""SUBSTANTIVE: gate replay evidence by forecast stage and recheck archive metrics."""

from copy import deepcopy
from functools import cached_property
from hashlib import sha256
import json
import math
from pathlib import Path
from statistics import mean

from scripts.boundary_age_geometry import (
    ARC_KM_PER_DEGREE,
    correction_center_to_east_north,
    east_north_to_boundary_xy,
    heading_to_east_north,
    lat_lon_to_boundary_xy,
    signed_distance,
)

ARCHIVE_DIR = Path(__file__).resolve().parents[1] / "outputs/forecast_pilot/boundary_age_v1"
ISSUE_MIN = 20
TARGET_MIN = 30
AGES = (0, 10)
CASES = {
    "new_york_santa_maria": ("New York Oceanic East–Santa Maria", 7, 113, "focal"),
    "gander_shanwick": ("Gander–Shanwick", 3, 53, "held_out_profile"),
}
BASELINES = {
    "two_report_constant_velocity": [None],
    "source_residual_resampling": [150],
    "source_heading_aligned_flow": [17, 29, 41],
}
PROMPTS = ("concise", "examples")
METRICS = (
    "absolute_signed_distance_error_km",
    "horizontal_error_km",
    "covered80",
    "area80_km2",
    "signed_distance_error_km",
    "correct_side",
)
ENERGY_SCORE_REASON = "The boundary archive provides forecast centers and disks. It has no endpoint draws for energy scoring."
CORRECTION_FIELDS = {"along_km", "left_km", "radius80_km"}


def _verify(actual, expected, label):
    """Allow numerical roundoff while checking geometry and metric records."""
    if isinstance(actual, (list, tuple)) and isinstance(expected, (list, tuple)):
        if len(actual) == len(expected):
            for left, right in zip(actual, expected):
                _verify(left, right, label)
            return
    elif type(actual) in (int, float) and type(expected) in (int, float):
        if math.isclose(actual, expected, rel_tol=1e-10, abs_tol=1e-8):
            return
    elif type(actual) is type(expected) and actual == expected:
        return
    raise ValueError(f"Archive validation failed for {label}")


def _unique_fields(pairs):
    result = dict(pairs)
    if len(result) != len(pairs):
        raise ValueError("Duplicate field in archived JSON")
    return result


def _load(path):
    raw = path.read_bytes()
    return json.loads(raw, object_pairs_hook=_unique_fields), sha256(raw).hexdigest()


def _local_xy(lat_lon, origin):
    latitude, longitude = lat_lon
    origin_lat, origin_lon = origin
    return [
        (longitude - origin_lon) * ARC_KM_PER_DEGREE * math.cos(math.radians(origin_lat)),
        (latitude - origin_lat) * ARC_KM_PER_DEGREE,
    ]


def _side(distance):
    return (distance > 0) - (distance < 0)


def _center_fields(window, center, radius):
    if not math.isfinite(radius) or radius < 0 or not all(map(math.isfinite, center)):
        raise ValueError("Invalid archived forecast center or radius")
    projected = east_north_to_boundary_xy(window, center)
    return {
        "center_east_north_km": list(center),
        "center_boundary_xy_km": list(projected),
        "predicted_signed_distance_km": signed_distance(window, projected),
        "radius80_km": radius,
        "area80_km2": math.pi * radius**2,
    }


class EvidenceArchive:
    """One replay's read-only tools, with audited forecasts preceding truth release."""

    def __init__(self, directory=ARCHIVE_DIR):
        self.directory = Path(directory)
        self._forecasts = {}
        self._released = {}

    @cached_property
    def _manifest(self):
        manifest, _ = _load(self.directory / "cases.json")
        _verify(manifest["schema_version"], 1, "case archive schema")
        _verify(manifest["provenance"]["future_state_poisoning_passed"], True, "case input isolation")
        return manifest

    @cached_property
    def _tracks(self):
        tracks, digest = _load(self.directory / "tracks.json")
        _verify(digest, self._manifest["provenance"]["tracks_sha256"], "track digest")
        _verify(tracks["schema_version"], 1, "track schema")
        return tracks

    @cached_property
    def _scores(self):
        scores, _ = _load(self.directory / "scores.json")
        return scores

    def _window(self, case, age):
        if not isinstance(case, str) or case not in CASES:
            raise ValueError("Unknown boundary replay case")
        if type(age) is not int or age not in AGES:
            raise ValueError("Report age must be 0 or 10 minutes")
        _, profile, seed, _ = CASES[case]
        flight_id = f"{case}__p{profile}__steady__E1"
        case_id = f"{flight_id}__age{age:02d}"
        window, = (row for row in self._manifest["cases"] if row["case_id"] == case_id)
        _verify(
            [window["flight_id"], window["boundary_id"], window["profile_index"], window["profile_seed"],
             window["weather"], window["aircraft"], window["direction"], window["destination_sign"],
             window["age_min"], window["issue_min"], window["target_min"], window["report_minutes"]],
            [flight_id, case, profile, seed, "steady", "E1", "eastbound", 1,
             age, ISSUE_MIN, TARGET_MIN, [10 - age, 15 - age, ISSUE_MIN - age]],
            case_id,
        )
        return window

    def scenario(self, case):
        window = self._window(case, AGES[0])
        boundary, profile, seed, role = CASES[case]
        return {
            "case": case, "boundary": boundary, "role": role, "flight_id": window["flight_id"],
            "profile_index": profile, "profile_seed": seed, "weather": "steady", "aircraft": "E1",
            "direction": "eastbound", "age_minutes": list(AGES), "issue_min": ISSUE_MIN,
            "target_min": TARGET_MIN, "boundary_lon_deg": window["boundary_lon_deg"],
            "boundary_lat_deg": window["boundary_lat_deg"], "provenance": "simulation_archive_replay",
            "live_data": False,
        }

    def _track_for(self, window):
        track, = (row for row in self._tracks["tracks"] if row["flight_id"] == window["flight_id"])
        for field in ("boundary_id", "profile_index", "profile_seed", "weather", "aircraft", "direction",
                      "destination_sign", "boundary_lat_deg", "boundary_lon_deg"):
            _verify(track[field], window[field], f"track {field}")
        return track

    def _track_state(self, track, minute):
        index = self._tracks["time_s"].index(minute * 60)
        return track["states_lat_lon_fl"][index]

    def _request(self, window, prompt):
        request_id = f'{window["case_id"]}__{prompt}'
        _verify(window["request_ids"][prompt], request_id, "request ID")
        request, digest = _load(self.directory / "requests" / f"{request_id}.json")
        _verify(digest, self._manifest["request_sha256"][request_id], "request digest")
        selection = self._manifest["selection"]
        _verify(
            [request["model"], request["store"], request["max_output_tokens"], request["reasoning"]["effort"]],
            [selection["model"], False, selection["max_output_tokens"], selection["reasoning_effort"]],
            "request settings",
        )
        return request_id, request, digest

    def _observed_fields(self, window):
        minutes = window["report_minutes"]
        track = self._track_for(window)
        states = [self._track_state(track, minute) for minute in minutes]
        if not all(all(map(math.isfinite, state)) for state in states):
            raise ValueError("Nonfinite position or flight level in an observed track sample")
        origin = states[-1][:2]
        positions = [_local_xy(state[:2], origin) for state in states]
        _verify([state[:2] for state in states], window["report_lat_lon"], "reported track positions")
        _verify(origin, window["origin_lat_lon"], "report-frame origin")
        # In the last-report (east, north) frame, the latest report is at zero.
        # Only the time between the final two reports enters constant velocity.
        speed_factor = (TARGET_MIN - minutes[-1]) / (minutes[-1] - minutes[-2])
        cv = [-value * speed_factor for value in positions[-2]]
        rounded_cv = [round(value, 5) for value in cv]
        _verify(cv, window["cv_east_north_km"], "constant-velocity center")
        _verify(rounded_cv, window["request_cv_east_north_km"], "rounded request center")
        inputs = {
            "report_minutes": minutes,
            "positions_east_north_km": [[round(value, 5) for value in point] for point in positions],
            "issue_minute": ISSUE_MIN,
            "target_minute": TARGET_MIN,
            "constant_velocity_east_north_km": rounded_cv,
        }
        # The provider correction rotates relative to the rounded observations.
        # Baseline centers use the original simulator precision.
        for points, field in ((positions, "heading_basis_east_north"),
                              (inputs["positions_east_north_km"], "request_heading_basis_east_north")):
            east, north = (-value for value in points[-2])
            length = math.hypot(east, north)
            _verify([[east / length, -north / length], [north / length, east / length]],
                    window[field], field)
        reports = [
            {"minute": minute, "lat_lon": state[:2], "flight_level": state[2], "position_east_north_km": position}
            for minute, state, position in zip(minutes, states, inputs["positions_east_north_km"])
        ]
        return origin, cv, inputs, reports

    def observe(self, case, age):
        window = self._window(case, age)
        origin, _, inputs, reports = self._observed_fields(window)
        _, request, _ = self._request(window, "concise")
        _verify(json.loads(request["input"]), inputs, "archived concise request inputs")
        return {
            "case": case, "case_id": window["case_id"], "age_min": age, "issue_min": ISSUE_MIN,
            "target_min": TARGET_MIN, "report_minutes": list(inputs["report_minutes"]),
            "latest_report_min": inputs["report_minutes"][-1], "reports": reports,
            "origin_lat_lon": origin, "constant_velocity_east_north_km": inputs["constant_velocity_east_north_km"],
            "forecast_frame": self._manifest["geometry"]["forecast_frame"],
            "provenance": "simulation_archive_replay",
        }

    def _baseline_forecasts(self, window, cv):
        provenance = self._manifest["provenance"]
        methods = {}
        for arm, seeds in BASELINES.items():
            items = window["baselines"][arm]
            _verify([item["seed"] for item in items], seeds, f"{arm} seeds")
            _verify([item["radius80_km"] for item in items], provenance["calibration_radius80_km"][arm],
                    f"{arm} calibration radius")
            predictions = []
            for item in items:
                center = heading_to_east_north(window, item["center_along_left_km"])
                if arm == "two_report_constant_velocity":
                    _verify(center, cv, "constant-velocity forecast")
                prediction = _center_fields(window, center, item["radius80_km"])
                _verify(prediction["center_east_north_km"], item["center_east_north_km"], f"{arm} center")
                _verify(prediction["center_boundary_xy_km"], item["center_boundary_xy_km"], f"{arm} projection")
                _verify(prediction["predicted_signed_distance_km"], item["signed_distance_km"], f"{arm} distance")
                predictions.append({"seed": item["seed"], **prediction})
            methods[arm] = {"valid": True, "predictions": predictions}
        return methods

    def _response_forecast(self, window, inputs, prompt):
        request_id, request, request_hash = self._request(window, prompt)
        _verify(json.loads(request["input"]), inputs, f"{prompt} request inputs")
        attempt, _ = _load(self.directory / "attempts" / f"{request_id}.json")
        _verify([attempt["request_id"], attempt["request_sha256"], bool(attempt["attempted_utc"])],
                [request_id, request_hash, True], f"{prompt} attempt receipt")
        response, response_hash = _load(self.directory / "responses" / f"{request_id}.json")
        _verify(response["status"], "completed", f"{prompt} response status")
        for name in ("model", "instructions", "max_output_tokens"):
            _verify(response[name], request[name], f"{prompt} response {name}")
        provider_id = response["id"]
        if not isinstance(provider_id, str) or not provider_id:
            raise ValueError("Missing provider response identifier")
        parts = [part for item in response["output"] if item["type"] == "message" for part in item["content"]]
        _verify([part["type"] for part in parts], ["output_text"], f"{prompt} response message")
        correction = json.loads(parts[0]["text"], object_pairs_hook=_unique_fields)
        if not isinstance(correction, dict) or correction.keys() != CORRECTION_FIELDS:
            raise ValueError(f"Invalid fields in {prompt} forecast")
        if any(type(value) not in (int, float) or not math.isfinite(value) for value in correction.values()):
            raise ValueError(f"Invalid numerical value in {prompt} forecast")
        center = correction_center_to_east_north(window, correction["along_km"], correction["left_km"])
        return {
            "valid": True, "request_id": request_id, "request_sha256": request_hash,
            "response_sha256": response_hash, "provider_response_id": provider_id,
            "status": "completed",
            "predictions": [{"seed": None, **correction, **_center_fields(window, center, correction["radius80_km"])}],
        }

    def forecast(self, case, age):
        window = self._window(case, age)
        _, cv, inputs, _ = self._observed_fields(window)
        methods = self._baseline_forecasts(window, cv)
        for prompt in PROMPTS:
            methods[prompt] = self._response_forecast(window, inputs, prompt)
        # This stage extracts only centers, radii and receipts. Scored archive
        # records and the track's minute-30 state are read after the forecast pair.
        result = {
            "case": case, "case_id": window["case_id"], "age_min": age, "issue_min": ISSUE_MIN,
            "target_min": TARGET_MIN, "methods": methods, "provenance": "simulation_archive_replay",
        }
        self._forecasts[(case, age)] = result
        return deepcopy(result)

    def outcome(self, case):
        self._window(case, AGES[0])
        if any((case, age) not in self._forecasts for age in AGES):
            raise RuntimeError("Release the target outcome after both ages have been forecast")
        window = self._window(case, AGES[0])
        track = self._track_for(window)
        lat_lon = self._track_state(track, TARGET_MIN)[:2]
        projected = lat_lon_to_boundary_xy(window, lat_lon)
        distance = signed_distance(window, projected)
        for age in AGES:
            paired = self._window(case, age)
            _verify(lat_lon, paired["truth_lat_lon"], "paired endpoint")
            _verify(projected, paired["truth_boundary_xy_km"], "paired boundary projection")
            _verify(distance, paired["truth_signed_distance_km"], "paired target signed distance")
            _verify(track["crossing_s"], paired["crossing_s"], "simulated crossing time")
        result = {
            "case": case, "flight_id": window["flight_id"], "issue_min": ISSUE_MIN, "target_min": TARGET_MIN,
            "truth_lat_lon": lat_lon, "truth_signed_distance_km": distance, "crossing_min": track["crossing_s"] / 60,
            "provenance": "simulation_archive_replay",
        }
        self._released[case] = result
        return deepcopy(result)

    def score(self, case, age):
        window = self._window(case, age)
        if case not in self._released:
            raise RuntimeError("Score the forecast after the target outcome has been released")
        outcome = self._released[case]
        lat_lon, distance = outcome["truth_lat_lon"], outcome["truth_signed_distance_km"]
        # The truth is the same geodetic point at both ages, but each age has
        # a different latest-report origin when measuring horizontal error.
        truth_local = _local_xy(lat_lon, window["origin_lat_lon"])
        _verify(truth_local, window["truth_east_north_km"], "scoring-frame truth")
        receipt, = (row for row in self._scores if row["case_id"] == window["case_id"])
        _verify(receipt["truth_lat_lon"], lat_lon, "score receipt target")
        _verify(receipt["truth_signed_distance_km"], distance, "score receipt distance")
        methods = deepcopy(self._forecasts[(case, age)]["methods"])
        for name, method in methods.items():
            archived = receipt["methods"][name]
            _verify(method["valid"], archived["valid"], f"{name} score receipt status")
            if name in PROMPTS:
                for field in ("request_id", "request_sha256", "response_sha256", "provider_response_id", "status"):
                    _verify(method[field], archived[field], f"{name} {field}")
            _verify(len(method["predictions"]), len(archived["predictions"]), f"{name} forecast count")
            for prediction, stored in zip(method["predictions"], archived["predictions"]):
                signed_error = prediction["predicted_signed_distance_km"] - distance
                horizontal_error = math.dist(prediction["center_east_north_km"], truth_local)
                prediction.update(
                    signed_distance_error_km=signed_error,
                    absolute_signed_distance_error_km=abs(signed_error),
                    horizontal_error_km=horizontal_error,
                    covered80=horizontal_error <= prediction["radius80_km"],
                    correct_side=_side(prediction["predicted_signed_distance_km"]) == _side(distance),
                )
                for field, value in stored.items():
                    _verify(prediction[field], value, f"{name} {field}")
            method["metrics"] = {
                metric: mean(item[metric] for item in method["predictions"])
                for metric in METRICS
            }
            for field in METRICS:
                _verify(method["metrics"][field], archived["metrics"][field], f"{name} mean {field}")
        return {
            "case": case, "case_id": window["case_id"], "age_min": age, "issue_min": ISSUE_MIN,
            "target_min": TARGET_MIN, "methods": methods, "truth_signed_distance_km": distance,
            "energy_score_km": None, "energy_score_reason": ENERGY_SCORE_REASON,
            "provenance": "simulation_archive_replay",
        }


_default = EvidenceArchive()
scenario = _default.scenario
observe = _default.observe
forecast = _default.forecast
outcome = _default.outcome
score = _default.score
