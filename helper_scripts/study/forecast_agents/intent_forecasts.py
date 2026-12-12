"""SUBSTANTIVE. Freeze paired track, filed-route, and clearance forecasts before scoring."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from itertools import product
import json
from math import isfinite
from pathlib import Path
import re
import sys
from tempfile import NamedTemporaryFile

import numpy as np
from pyproj import Geod


ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / "outputs/forecast_pilot/route_intent_v1"
SOURCE = ROOT / "outputs/forecast_pilot/oceanic_twin_cadence_v1"
SOURCE_MANIFEST_SHA256 = "0058af0ca0deea345c1a8a998b1ab6f4b940287fa7a012b28ba9388d8a4987c7"
SOURCE_CODE = (
    "forecast_agents/budget_profiles.py",
    "scripts/score_oceanic_twin_cadence.py",
    "scripts/run_oceanic_transfer.py",
    "scripts/run_oceanic_report_forecasts.py",
    "scripts/audit_gander_shanwick_crossings.py",
    "scripts/confirm_oceanic_transfer_2025.py",
    "scripts/simulate_oceanic_twin_cadence.py",
)
ISSUE_S = 1500
TARGET_S = 2100
REPORT_TIMES_S = (900, 1200, 1500)
WITHHELD_RELEASE_S = 1800
VECTOR_DURATION_S = 300
STEP_S = 5
TURN_RATE_DEG_S = 1.0
GEOD = Geod(ellps="WGS84")
INFORMATION = ("track_only", "filed_intent", "visible_clearance", "withheld_clearance")
METHODS = ("two_report_constant_velocity", "source_heading_aligned_flow")
VARIANTS = ("filed", "direct", "vector_rejoin")
WEATHER = ("steady", "gusts")
ROSTER = ("A1", "A2", "A3", "A4")
JOIN_METADATA = ("scenario_id", "profile_id", "boundary_id", "aircraft_id", "aircraft_type", "weather_id", "variant")
PREDICTION_CLOCK = {"issue_s": ISSUE_S, "target_s": TARGET_S}
DIRECT = re.compile(r"Proceed direct ([A-Z0-9]+)\.")
VECTOR = re.compile(r"Fly heading (\d{3}) degrees true for 5 minutes, then proceed direct ([A-Z0-9]+)\.")


@dataclass(frozen=True)
class Position:
    lat_deg: float
    lon_deg: float

    @classmethod
    def from_record(cls, row):
        position = cls(float(row["lat_deg"]), float(row["lon_deg"]))
        if not (-90 <= position.lat_deg <= 90 and -180 <= position.lon_deg <= 180):
            raise ValueError(f"Invalid coordinates: {position}")
        return position

    def forward(self, bearing_deg, distance_m):
        lon, lat, _ = GEOD.fwd(self.lon_deg, self.lat_deg, bearing_deg, distance_m)
        return Position(lat, lon)

    def inverse(self, other):
        return GEOD.inv(self.lon_deg, self.lat_deg, other.lon_deg, other.lat_deg)


@dataclass(frozen=True)
class Fix:
    ident: str
    position: Position

    @classmethod
    def from_record(cls, row):
        return cls(row["ident"], Position.from_record(row))


@dataclass(frozen=True)
class Track:
    """Only the positions of the three reports available at issue."""

    positions: tuple[Position, ...]

    @property
    def origin(self):
        return self.positions[-1]

    def latest_velocity(self):
        _, backward_deg, distance_m = self.positions[-2].inverse(self.origin)
        if not isfinite(distance_m) or distance_m <= 0:
            raise ValueError("The latest two reports do not identify a moving aircraft")
        return (backward_deg + 180) % 360, distance_m / (REPORT_TIMES_S[-1] - REPORT_TIMES_S[-2])


@dataclass(frozen=True)
class FiledRoute:
    fixes: tuple[Fix, ...]
    next_fix_ident: str

    def index(self, ident):
        return next(index for index, fix in enumerate(self.fixes) if fix.ident == ident)

    def remaining(self, ident=None):
        start = self.index(ident or self.next_fix_ident)
        return tuple(fix.position for fix in self.fixes[start:])


@dataclass(frozen=True)
class Clearance:
    target_fix: str
    vector_heading_deg: int | None = None


def digest(data):
    return sha256(data).hexdigest()


def json_bytes(value):
    return (json.dumps(value, indent=2, sort_keys=True, allow_nan=False) + "\n").encode()


def freeze_bytes(path, content):
    """Publish each immutable artifact atomically and check reruns byte for byte."""
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.is_file():
        with NamedTemporaryFile(dir=path.parent) as temp:
            temp.write(content)
            temp.flush()
            try:
                path.hardlink_to(temp.name)
            except FileExistsError:
                pass
    if path.read_bytes() != content:
        raise ValueError(f"Frozen forecast artifact differs from the current input: {path}")


def manifest_signature(source_bytes):
    if digest(source_bytes) != SOURCE_MANIFEST_SHA256:
        raise ValueError("The Gander source-model manifest changed")
    source = json.loads(source_bytes)
    if source["protocol_commit"] != "607a23c":
        raise ValueError("The Gander source protocol commit changed")
    return {field: source[field] for field in (
        "protocol_commit", "protocol_sha256", "reference_arrays_sha256", "source_forecasts_sha256"
    )}


def preregister(out):
    from . import budget_profiles

    source = manifest_signature((SOURCE / "source_manifest.json").read_bytes())
    protocol = {
        "study": "North Atlantic route intent forecast",
        "design": {
            "profile_ids": list(budget_profiles.GRID), "aircraft_ids": ROSTER, "weather_ids": WEATHER,
            "variants": VARIANTS, "outcomes": "prospective simulated continuations",
        },
        "clock": {
            **PREDICTION_CLOCK, "report_time_s": REPORT_TIMES_S,
            "reports_available_by_issue": True, "visible_command_available_s": ISSUE_S,
            "withheld_command_first_available_s": WITHHELD_RELEASE_S, "withheld_arm_issue_count": 1,
        },
        "methods": METHODS,
        "information_conditions": {
            "track_only": "Use report clocks and positions only.",
            "filed_intent": "Use reports and the available ordered filing and reported next fix.",
            "visible_clearance": "Use filed inputs plus a direct or compound true-heading/vector/rejoin command available by issue. No issued change uses the filed forecast.",
            "withheld_clearance": "Use the same issue inputs as filed intent. All instruction fields are withheld, with no updated forecast after disclosure.",
        },
        "prediction": {
            "track_only": "Stored Gander source implementation. Use latest-two extrapolation or the mean of the heading-aligned residual flow draws, as declared by method.",
            "flow_sampling": "Three model-fit seeds 17, 29, 41, 32 samples per seed, 20 flow steps, sample seed 150 reset for each track; all 96 draws weighted equally for the point forecast.",
            "initial_state": "Latest report position plus terminal WGS84 bearing and mean ground speed from the latest two reports.",
            "kinematics": "WGS84 stepwise propagation, using the latest-two observed ground speed throughout. Straight continuation holds the initial true track. Route steering aims at the next ordered fix. A fix is sequenced within one step of travel. Follow the last true track after the final fix. Each turn uses the shortest angular change, capped by a generic rate limit, with midpoint integration.",
            "turn_rate_deg_per_s": TURN_RATE_DEG_S,
            "kinematic_step_s": STEP_S,
            "compound_clearance": "Hold the instructed true heading for the stated five minutes from issue, then proceed direct to its named rejoin fix and follow the remaining filed fixes. Handle true heading as a desired ground direction in this forecast approximation. No future wind estimates, simulator turn response, aircraft-specific dynamics, or true issue velocity are used.",
            "translation": "In the source local east/north metres convention at the latest report, add (filed kinematic endpoint − straight kinematic endpoint) to the bare forecast. Then add (instructed kinematic endpoint − filed kinematic endpoint) for a timely command. Apply the same translation to every draw.",
            "exact_aliases": "Withheld clearance equals filed intent in all rows. Visible clearance without a change equals filed intent.",
            "coordinates": "Store east/north metres and corresponding WGS84 latitude and longitude in degrees; prescribed local conversion follows the archived baseline.",
            "available_forecast_inputs": "Scenario and regime identifiers, aircraft category, and true airspeed are retained for joins or descriptive purposes and do not enter the estimator.",
        },
        "source_model": source,
        "source_model_manifest_sha256": SOURCE_MANIFEST_SHA256,
        "forecast_source_sha256": digest(Path(__file__).read_bytes()),
        "dependency_sha256": {name: digest((ROOT / name).read_bytes()) for name in SOURCE_CODE},
    }
    content = json_bytes(protocol)
    freeze_bytes(out / "protocol.json", content)
    return protocol, digest(content)


def visible_command(row, route, issue_s):
    """Read command content only after verifying its availability."""

    if row is None or row["available_s"] > issue_s:
        return None
    if row["issue_s"] > row["available_s"]:
        raise ValueError("A command cannot be available before it is issued")
    if row["kind"] == "direct":
        match = DIRECT.fullmatch(row["text"])
        fix = Fix.from_record(row["waypoint"])
        if match is None or match[1] != fix.ident:
            raise ValueError("The direct command does not match the visible text")
        command = Clearance(fix.ident)
    elif row["kind"] == "vector_rejoin":
        match = VECTOR.fullmatch(row["text"])
        fix = Fix.from_record(row["rejoin_waypoint"])
        heading = row["heading_deg"]
        if (match is None or int(match[1]) != heading or not 0 <= heading < 360 or match[2] != fix.ident
                or row["heading_reference"] != "true" or row["duration_s"] != VECTOR_DURATION_S):
            raise ValueError("The compound vector and rejoin do not match the visible text")
        command = Clearance(fix.ident, int(heading))
    else:
        raise ValueError(f"Unrecognized visible command: {row['kind']}")
    if fix not in route.fixes:
        raise ValueError(f"Command fix differs from the filed waypoint: {fix.ident}")
    if route.index(fix.ident) < route.index(route.next_fix_ident):
        raise ValueError(f"Command fix precedes the current filed leg: {fix.ident}")
    return command


def track_and_filing(row):
    if row["issue_s"] != ISSUE_S or row["target_s"] != TARGET_S:
        raise ValueError("Unexpected forecast timing")
    reports = row["reports"]
    if tuple(report["time_s"] for report in reports) != REPORT_TIMES_S:
        raise ValueError("Expected the fixed three-report clock")
    for report in reports:
        if not report["time_s"] <= report["available_s"] <= ISSUE_S:
            raise ValueError("A required report was unavailable at issue")
    if not row["filed_route_available_s"] <= row["route_status_available_s"] <= ISSUE_S:
        raise ValueError("The filed route or next-fix report was unavailable at issue")

    track = Track(tuple(Position.from_record(report) for report in reports))
    route = FiledRoute(tuple(Fix.from_record(fix) for fix in row["filed_route"]),
                       row["next_filed_waypoint_ident_at_issue"])
    fixes = {fix.ident for fix in route.fixes}
    if len(fixes) != len(route.fixes) or route.next_fix_ident not in fixes:
        raise ValueError("Expected unique filed fixes and a valid reported next fix")
    return track, route


def continuation(track, route=(), vector_heading_deg=None):
    position = track.origin
    heading, speed_mps = track.latest_velocity()
    distance_m = speed_mps * STEP_S
    next_fix = 0
    for elapsed in range(0, TARGET_S - ISSUE_S, STEP_S):
        desired = heading
        if vector_heading_deg is not None and elapsed < VECTOR_DURATION_S:
            desired = vector_heading_deg
        else:
            while next_fix < len(route):
                desired, _, remaining_m = position.inverse(route[next_fix])
                if remaining_m > distance_m:
                    break
                next_fix += 1
                desired = heading
        change = (desired - heading + 180) % 360 - 180
        bound = TURN_RATE_DEG_S * STEP_S
        turn = max(-bound, min(change, bound))
        position = position.forward(heading + turn / 2, distance_m)
        heading = (heading + turn) % 360
    return position


def local_scale(origin, arc):
    # Preserve the exact coordinates used by the frozen model's features.
    return arc * np.array([np.cos(np.deg2rad(origin.lat_deg)), 1.0])


def east_north(position, origin, scale):
    return np.array([position.lon_deg - origin.lon_deg, position.lat_deg - origin.lat_deg]) * scale


def position_from_offset(offset_m, origin, scale):
    lon, lat = offset_m / scale
    return Position(origin.lat_deg + float(lat), origin.lon_deg + float(lon))


def legacy_model():
    # The archived scripts import their siblings using simple module names.
    sys.path.insert(0, str(ROOT / "scripts"))
    import torch
    from audit_gander_shanwick_crossings import ARC_M_PER_DEGREE
    from score_oceanic_twin_cadence import freeze_model, load_protocol

    source = manifest_signature((SOURCE / "source_manifest.json").read_bytes())
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    fitted, _, source_hashes, calibration = freeze_model(load_protocol())
    if source_hashes != source["reference_arrays_sha256"]:
        raise ValueError("The source model arrays changed")
    return fitted, ARC_M_PER_DEGREE, calibration


def bare_forecast(track, fitted, scale):
    from run_oceanic_report_forecasts import sample
    from run_oceanic_transfer import align_to_heading, heading_basis, prepare_relative

    positions = np.array([east_north(position, track.origin, scale) for position in track.positions])
    # The archived feature loader expects a label slot. This fixed zero array
    # is an interface placeholder. Forecast inference consumes only x and three.
    training_format = BytesIO()
    np.savez(training_format, history_time_s=np.array([REPORT_TIMES_S]) - ISSUE_S, positions_m=positions[None],
             horizon_s=np.array([TARGET_S - ISSUE_S]), cutoff=np.array([ISSUE_S]), side=np.zeros(1),
             target_m=np.zeros((1, 2)))
    training_format.seek(0)
    input_data = prepare_relative(training_format, False)
    basis = heading_basis(input_data)[0]
    aligned = align_to_heading(input_data)
    _, models, residual_scale = fitted
    draws = np.stack([sample(model, aligned, residual_scale)[0] for model in models]) @ basis.T
    points = {METHODS[0]: input_data["two"][0], METHODS[1]: draws.mean(axis=(0, 1))}
    if not np.isfinite(draws).all() or not np.isfinite(points[METHODS[0]]).all():
        raise ValueError("A track-only model generated nonfinite output")
    return points, draws


def read_evidence(evidence_bytes, protocol):
    # Join labels never enter either motion model. They key the controlled
    # replications and permit exact matching of the three future branches.
    by_track = {}
    seen = set()
    for line in evidence_bytes.splitlines():
        row = json.loads(line)
        case = tuple(row[name] for name in ("profile_id", "weather_id", "aircraft_id"))
        branch = row["variant"]
        scenario_id = row["scenario_id"]
        if scenario_id in seen or scenario_id != "__".join((*case, branch)):
            raise ValueError(f"Invalid or duplicate scenario identity: {scenario_id}")
        seen.add(scenario_id)
        group = by_track.setdefault(case, {})
        if branch in group:
            raise ValueError(f"Duplicate treatment branch for {case}: {branch}")
        group[branch] = row
    design = protocol["design"]
    grid = tuple(product(design["profile_ids"], design["weather_ids"], design["aircraft_ids"]))
    if set(by_track) != set(grid):
        raise ValueError("The evidence does not contain every registered profile, weather regime and aircraft")
    for case in grid:
        group = by_track[case]
        if set(group) != set(VARIANTS):
            raise ValueError(f"Missing or unexpected treatment branch for {case}")
        shared = track_and_filing(group["filed"])
        if any(track_and_filing(row) != shared for row in group.values()):
            raise ValueError(f"Issue reports or filing changed across treatments for {case}")
        # All intent-free predictions are constructed once from the common
        # reports, while withheld inputs are exactly the common filing.
        yield case, *shared, group


def scenario_forecasts(row, track, route, scale, points, straight_m, filed_m):
    clearance = visible_command(row["clearance"], route, ISSUE_S)
    if (clearance is None) != (row["variant"] == "filed"):
        raise ValueError("The visible command does not match its recorded availability")
    applied = clearance is not None
    if applied and (clearance.vector_heading_deg is not None) != (row["variant"] == "vector_rejoin"):
        raise ValueError("The visible command does not match its recorded treatment")

    filed_delta = filed_m - straight_m
    clearance_delta = np.zeros(2)
    if applied:
        instructed = continuation(track, route.remaining(clearance.target_fix), clearance.vector_heading_deg)
        clearance_delta = east_north(instructed, track.origin, scale) - filed_m
    deltas = (np.zeros(2), filed_delta, filed_delta + clearance_delta, filed_delta)
    join_metadata = {field: row[field] for field in JOIN_METADATA}
    for method, bare in points.items():
        # The withheld and no-change arms reuse the corresponding arrays
        # without a numeric operation, ensuring bit-for-bit agreement.
        filed = bare + filed_delta
        visible = filed + clearance_delta if applied else filed
        for information, prediction, delta in zip(INFORMATION, (bare, filed, visible, filed), deltas, strict=True):
            point = position_from_offset(prediction, track.origin, scale)
            used = applied and information == "visible_clearance"
            yield {
                **join_metadata, **PREDICTION_CLOCK, "method": method, "information": information, "status": "ok",
                "lat_deg": point.lat_deg, "lon_deg": point.lon_deg, "east_m": float(prediction[0]),
                "north_m": float(prediction[1]), "origin_lat_deg": track.origin.lat_deg,
                "origin_lon_deg": track.origin.lon_deg, "route_delta_east_m": float(delta[0]),
                "route_delta_north_m": float(delta[1]), "clearance_used": used,
                "clearance_available_s": row["clearance"]["available_s"] if used else None,
            }


def run(evidence, out):
    protocol, protocol_digest = preregister(out)
    evidence_bytes = evidence.read_bytes()
    groups = list(read_evidence(evidence_bytes, protocol))
    fitted, arc, calibration = legacy_model()
    predictions, bare_draws, track_ids = [], [], []
    for case, track, route, group in groups:
        scale = local_scale(track.origin, arc)
        points, draws = bare_forecast(track, fitted, scale)
        straight_m = east_north(continuation(track), track.origin, scale)
        filed_m = east_north(continuation(track, route.remaining()), track.origin, scale)
        for variant in VARIANTS:
            predictions.extend(scenario_forecasts(group[variant], track, route, scale, points, straight_m, filed_m))
        track_ids.append("__".join(case))
        bare_draws.append(draws)

    draws_file = BytesIO()
    np.savez_compressed(draws_file, track_ids=np.asarray(track_ids), fit_seeds=np.array([17, 29, 41]),
                        track_only_draws_east_north_m=np.asarray(bare_draws))
    draws_bytes = draws_file.getvalue()
    prediction_bytes = b"".join(
        (json.dumps(row, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode()
        for row in predictions
    )
    freeze_bytes(out / "bare_flow_draws.npz", draws_bytes)
    freeze_bytes(out / "frozen_predictions.jsonl", prediction_bytes)
    manifest = {
        "issue_evidence_sha256": digest(evidence_bytes), "protocol_sha256": protocol_digest,
        "forecast_source_sha256": protocol["forecast_source_sha256"],
        "predictions_sha256": digest(prediction_bytes), "bare_flow_draws_sha256": digest(draws_bytes),
        "scenario_count": len(groups) * len(VARIANTS), "prediction_row_count": len(predictions),
        "unique_tracks": len(groups), "source_calibration_maximum_difference_m": calibration,
        "withheld_command_first_available_s": WITHHELD_RELEASE_S,
        "forecast_target_data_read": False,
    }
    freeze_bytes(out / "freeze_manifest.json", json_bytes(manifest))
    print(f"Froze {len(predictions)} point forecasts for {manifest['scenario_count']} aircraft continuations.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=STUDY / "forecasts")
    parser.add_argument("--evidence", type=Path, default=STUDY / "evidence/route_visible_inputs.jsonl")
    parser.add_argument("--preregister-only", action="store_true")
    args = parser.parse_args()
    if args.preregister_only:
        _, checksum = preregister(args.out)
        print(f"Frozen route-intent protocol SHA-256 {checksum}")
    else:
        run(args.evidence, args.out)


if __name__ == "__main__":
    main()
