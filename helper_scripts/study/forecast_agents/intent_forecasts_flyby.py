"""SUBSTANTIVE. Freeze an issue-only fly-by sensitivity analysis using the original bare forecasts."""

from __future__ import annotations

import argparse
from dataclasses import dataclass
import json
from math import radians, tan
from pathlib import Path
import sys

import numpy as np

from . import intent_forecasts as original


OUT = original.STUDY / "forecasts_flyby_v2"
ORIGINAL_FORECASTS = original.STUDY / "forecasts"
ORIGINAL_SEAL_SHA256 = "0ff903816b002f28bdca4c5b663cc9dd6433b6e3814324e106cae1c473bb043d"
OUTBOUND_LEAD_LIMIT = 0.5
MAX_CUMULATIVE_TURN_DEG = 270.0


@dataclass(frozen=True)
class NavigationPath:
    points: tuple[original.Position, ...]
    courses_deg: tuple[float, ...]
    sequenced_waypoints: tuple[str, ...]
    cumulative_turn_deg: float

    @property
    def endpoint(self):
        return self.points[-1]


def turn_towards(desired_deg, current_deg):
    return (desired_deg - current_deg + 180) % 360 - 180


def flyby_lead_m(position, fix, following, step_distance_m, radius_m):
    """Use the circular-turn tangent distance, limited to half the outbound leg."""
    _, back_deg, _ = position.inverse(fix)
    outbound_deg, _, outbound_length_m = fix.inverse(following)
    turn_deg = abs(turn_towards(outbound_deg, back_deg + 180))
    lead_m = radius_m * tan(radians(turn_deg / 2))
    return max(step_distance_m, min(OUTBOUND_LEAD_LIMIT * outbound_length_m, lead_m))


def navigate(track, fixes=(), vector_heading_deg=None):
    """Propagate only a reported state and the available ordered waypoints."""
    position = track.origin
    heading, speed_mps = track.latest_velocity()
    step_distance_m = speed_mps * original.STEP_S
    radius_m = speed_mps / radians(original.TURN_RATE_DEG_S)
    step_turn_limit = original.TURN_RATE_DEG_S * original.STEP_S
    next_fix = 0
    points, courses, sequenced = [position], [heading], []
    cumulative_turn = 0.0
    for elapsed in range(0, original.TARGET_S - original.ISSUE_S, original.STEP_S):
        desired = heading
        if vector_heading_deg is not None and elapsed < original.VECTOR_DURATION_S:
            desired = vector_heading_deg
        else:
            while next_fix < len(fixes):
                fix = fixes[next_fix]
                desired, _, remaining_m = position.inverse(fix.position)
                lead_m = step_distance_m
                if next_fix + 1 < len(fixes):
                    lead_m = flyby_lead_m(position, fix.position, fixes[next_fix + 1].position,
                                         step_distance_m, radius_m)
                if remaining_m > lead_m:
                    break
                sequenced.append(fix.ident)
                next_fix += 1
                desired = heading
        turn = max(-step_turn_limit, min(turn_towards(desired, heading), step_turn_limit))
        position = position.forward(heading + turn / 2, step_distance_m)
        heading = (heading + turn) % 360
        points.append(position)
        courses.append(heading)
        cumulative_turn += abs(turn)
    return NavigationPath(tuple(points), tuple(courses), tuple(sequenced), cumulative_turn)


def check_path(path, fixes, track, label):
    if path.points[0] != track.origin:
        raise ValueError(f"Forecast did not initialize at the latest report on {label}")
    if path.cumulative_turn_deg >= MAX_CUMULATIVE_TURN_DEG:
        raise ValueError(f"Forecast path has excess turning on {label}")
    if path.sequenced_waypoints != tuple(fix.ident for fix in fixes[:len(path.sequenced_waypoints)]):
        raise ValueError(f"Forecast sequenced waypoints out of order on {label}")
    if not fixes:
        return
    if len(path.sequenced_waypoints) == len(fixes):
        return
    remaining = fixes[len(path.sequenced_waypoints)].position
    final_minute = 60 // original.STEP_S
    _, _, before = path.points[-1 - final_minute].inverse(remaining)
    _, _, after = path.endpoint.inverse(remaining)
    if not after < before:
        raise ValueError(f"Forecast fails to approach its active waypoint in the final minute on {label}")


def read_sealed_inputs(evidence, archived):
    evidence_bytes = evidence.read_bytes()
    contents = (archived / "freeze_manifest.json").read_bytes()
    if original.digest(contents) != ORIGINAL_SEAL_SHA256:
        raise ValueError("The original forecast seal changed")
    manifest = json.loads(contents)
    if original.digest(evidence_bytes) != manifest["issue_evidence_sha256"]:
        raise ValueError("The issue evidence changed since the original forecast")
    products = {}
    for filename, label in (
        ("protocol.json", "protocol_sha256"),
        ("bare_flow_draws.npz", "bare_flow_draws_sha256"),
        ("frozen_predictions.jsonl", "predictions_sha256"),
    ):
        data = (archived / filename).read_bytes()
        if original.digest(data) != manifest[label]:
            raise ValueError(f"The original forecast artifact changed: {filename}")
        products[filename] = data
    source = original.digest(Path(__file__).with_name("intent_forecasts.py").read_bytes())
    if source != manifest["forecast_source_sha256"]:
        raise ValueError("The original forecast source changed")
    return evidence_bytes, manifest, products


def preregister(out, archived, manifest, products):
    first = json.loads(products["protocol.json"])
    protocol = {
        "study": first["study"],
        "estimator": "flyby_v2",
        "purpose": "Sensitivity to the filed-route waypoint transition rule, established before cohort target access.",
        "amendment": (
            "An issue-only path audit of the original sealed forecasts found that 96 of 192 filed trajectories "
            "accumulated at least 270 degrees of turn at the dogleg; the largest cumulative turn was 467.2 degrees. "
            "The original protocol and forecasts remain sealed for the registered comparison. Cohort outcome "
            "release was stopped before any targets were published or read. The fly-by rule was checked on "
            "issue-only geometry before this sensitivity forecast was sealed."
        ),
        "clock": first["clock"],
        "design": first["design"],
        "methods": first["methods"],
        "information_conditions": first["information_conditions"],
        "prediction": {
            **first["prediction"],
            "kinematics": (
                "Keep the original WGS84, latest-two ground speed, turn cap and integration. For each intermediate "
                "fix, use a lead distance of R tan(theta/2), where R is ground speed divided by turn rate in "
                "radians per second and theta is the turn from the inbound bearing to the next leg. Limit the "
                "lead to half the outbound leg and use at least one step of travel. After sequencing, steer "
                "toward the next fix. Capture a final fix within one step of travel."
            ),
            "bare_forecast_reuse": "Copy each original track-only coordinate pair and all archived bare flow draws byte for byte.",
            "turn_lead_outbound_fraction_cap": OUTBOUND_LEAD_LIMIT,
            "path_gates": (
                "Check sequencing order, require the filed route to progress through its inbound fix, dogleg "
                "and boundary fix, reject cumulative turn of 270 degrees or greater, and require each "
                "unreached active fix to get closer over the final minute. A named direct or rejoin fix "
                "beyond the forecast horizon need not be reached."
            ),
            "path_gate_max_cumulative_turn_deg": MAX_CUMULATIVE_TURN_DEG,
        },
        "original_freeze_sha256": ORIGINAL_SEAL_SHA256,
        "original_protocol_sha256": manifest["protocol_sha256"],
        "original_forecast_source_sha256": manifest["forecast_source_sha256"],
        "original_artifact_dir": archived.name,
        "forecast_source_sha256": original.digest(Path(__file__).read_bytes()),
    }
    data = original.json_bytes(protocol)
    original.freeze_bytes(out / "protocol.json", data)
    return protocol, original.digest(data)


def remaining_fixes(route, ident=None):
    return route.fixes[route.index(ident or route.next_fix_ident):]


def amended_rows(row, bare, track, scale, filed_delta, visible_delta):
    for method in original.METHODS:
        track_record = bare[row["scenario_id"], method]
        yield track_record
        base = np.array([track_record["east_m"], track_record["north_m"]])
        for information in original.INFORMATION[1:]:
            used = visible_delta is not None and information == "visible_clearance"
            offset = visible_delta if used else filed_delta
            point = base + offset
            # Use the reported origin and original projected coordinates for
            # all translations, preserving the comparison's shared frame.
            endpoint = original.position_from_offset(point, track.origin, scale)
            yield {
                **track_record, "information": information, "east_m": float(point[0]), "north_m": float(point[1]),
                "lat_deg": endpoint.lat_deg, "lon_deg": endpoint.lon_deg,
                "route_delta_east_m": float(offset[0]), "route_delta_north_m": float(offset[1]),
                "clearance_used": used,
                "clearance_available_s": row["clearance"]["available_s"] if used else None,
            }


def forecast_paths(evidence, protocol, original_points):
    # Reuse the source projection constant while preserving the original bare
    # forecast archives. The sensitivity changes only the filed waypoint rule.
    sys.path.insert(0, str(original.ROOT / "scripts"))
    from audit_gander_shanwick_crossings import ARC_M_PER_DEGREE

    archived = [json.loads(line) for line in original_points.splitlines()]
    bare = {(row["scenario_id"], row["method"]): row
            for row in archived if row["information"] == "track_only"}
    predictions, audit = [], []
    count_tracks = 0
    for case, track, filing, group in original.read_evidence(evidence, protocol):
        scale = original.local_scale(track.origin, ARC_M_PER_DEGREE)
        straight = navigate(track)
        if straight.endpoint != original.continuation(track):
            raise ValueError(f"Fly-by continuation altered the straight reference for {case}")
        base_m = original.east_north(straight.endpoint, track.origin, scale)
        filed_fixes = remaining_fixes(filing)
        filed = navigate(track, filed_fixes)
        check_path(filed, filed_fixes, track, group["filed"]["scenario_id"])
        if len(filed.sequenced_waypoints) < 3:
            raise ValueError(f"Filed path failed to progress through the dogleg for {case}")
        filed_delta = original.east_north(filed.endpoint, track.origin, scale) - base_m
        for variant in original.VARIANTS:
            row = group[variant]
            command = original.visible_command(row["clearance"], filing, original.ISSUE_S)
            path, visible_delta = filed, None
            if command is not None:
                fixes = remaining_fixes(filing, command.target_fix)
                path = navigate(track, fixes, command.vector_heading_deg)
                check_path(path, fixes, track, row["scenario_id"])
                visible_delta = original.east_north(path.endpoint, track.origin, scale) - base_m
            predictions.extend(amended_rows(row, bare, track, scale, filed_delta, visible_delta))
            audit.append({
                "scenario_id": row["scenario_id"], "variant": variant,
                "sequenced_waypoints": path.sequenced_waypoints, "cumulative_turn_deg": path.cumulative_turn_deg,
            })
        count_tracks += 1
    return predictions, audit, count_tracks


def run(evidence, out, archived):
    evidence_bytes, initial_manifest, products = read_sealed_inputs(evidence, archived)
    protocol, protocol_sha = preregister(out, archived, initial_manifest, products)
    predictions, path_audit, track_count = forecast_paths(
        evidence_bytes, protocol, products["frozen_predictions.jsonl"]
    )
    if len(predictions) != initial_manifest["prediction_row_count"] or track_count != initial_manifest["unique_tracks"]:
        raise ValueError("The forecast sensitivity does not cover the same paired study cohort")
    prediction_bytes = b"".join(
        (json.dumps(row, sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n").encode()
        for row in predictions
    )
    audit_data = original.json_bytes({"sanity_paths": path_audit, "paths_failed_gates": 0})
    original.freeze_bytes(out / "issue_path_audit.json", audit_data)
    original.freeze_bytes(out / "bare_flow_draws.npz", products["bare_flow_draws.npz"])
    original.freeze_bytes(out / "frozen_predictions.jsonl", prediction_bytes)
    manifest = {
        **initial_manifest, "estimator": "flyby_v2", "original_freeze_sha256": ORIGINAL_SEAL_SHA256,
        "forecast_source_sha256": protocol["forecast_source_sha256"], "protocol_sha256": protocol_sha,
        "predictions_sha256": original.digest(prediction_bytes), "issue_path_audit_sha256": original.digest(audit_data),
    }
    original.freeze_bytes(out / "freeze_manifest.json", original.json_bytes(manifest))
    print(f"Froze {len(predictions)} fly-by forecast sensitivity rows with {len(path_audit)} verified issue-only paths.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", type=Path, default=original.STUDY / "evidence/route_visible_inputs.jsonl")
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--archived", type=Path, default=ORIGINAL_FORECASTS)
    parser.add_argument("--preregister-only", action="store_true")
    args = parser.parse_args()
    if args.preregister_only:
        _, manifest, products = read_sealed_inputs(args.evidence, args.archived)
        _, checksum = preregister(args.out, args.archived, manifest, products)
        print(f"Frozen fly-by sensitivity protocol SHA-256 {checksum}")
    else:
        run(args.evidence, args.out, args.archived)


if __name__ == "__main__":
    main()
