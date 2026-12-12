"""SUBSTANTIVE. Score frozen minute-25 forecasts on matching synthetic minute-35 targets.

Issue artifact verification and information controls precede the first target read.
The cluster bootstrap and geodesic scoring below implement the registered comparison.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
from itertools import product
import json
import math
from pathlib import Path
from statistics import fmean

import numpy as np
from pyproj import Geod, Proj

ROOT = Path(__file__).resolve().parents[1] / "outputs/forecast_pilot/route_intent_v1"
GEOD = Geod(ellps="WGS84")
METHODS = ("source_heading_aligned_flow", "two_report_constant_velocity")
VARIANTS = ("filed", "direct", "vector_rejoin")
INFORMATION = ("track_only", "filed_intent", "visible_clearance", "withheld_clearance")
METRICS = ("horizontal_m", "absolute_along_m", "absolute_cross_m")
COMPARISONS = (("visible_clearance", "filed_intent"), ("filed_intent", "track_only"),
               ("withheld_clearance", "filed_intent"), ("visible_clearance", "track_only"))
DESCRIPTORS = ("profile_id", "boundary_id", "aircraft_id", "weather_id", "variant")
DRAWS = 4000
SEED = 924
PILOT_PROFILES = {"budget_gander_01", "budget_santa_maria_01"}


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def rows(path):
    return [json.loads(line) for line in path.read_text().splitlines() if line.strip()]


def write_json(path, value):
    encoded = json.dumps(value, indent=2, allow_nan=False) + "\n"
    pending = path.with_suffix(".pending")
    pending.write_text(encoded)
    pending.replace(path)


def unique_index(records, key):
    index = {}
    for row in records:
        item = key(row)
        if item in index:
            raise ValueError(f"Duplicate record {item}")
        index[item] = row
    return index


def lonlat(position):
    lon, lat = position["lon_deg"], position["lat_deg"]
    if not (-180 <= lon <= 180 and -90 <= lat <= 90):
        raise ValueError(f"Invalid longitude/latitude {lon}, {lat}")
    return lon, lat


def same_case(issue, row):
    if any(issue[field] != row[field] for field in DESCRIPTORS):
        raise ValueError(f"Case descriptor mismatch for {issue['scenario_id']}")
    if (row["issue_s"], row["target_s"]) != (1500, 2100):
        raise ValueError("Unexpected issue or target clock")


def validate_design(issues):
    profile_sites = {(r["boundary_id"], r["profile_id"]) for r in issues.values()}
    if sorted(Counter(site for site, _ in profile_sites).values()) != [12, 12]:
        raise ValueError("Expected 12 profiles at each of the two registered boundaries")
    expected = {(site, profile, weather, ac, variant)
                for (site, profile), weather, ac, variant in product(
                    profile_sites, ("steady", "gusts"), ("A1", "A2", "A3", "A4"), VARIANTS)}
    existing = {(r["boundary_id"], r["profile_id"], r["weather_id"], r["aircraft_id"], r["variant"])
                for r in issues.values()}
    if len(issues) != len(expected) or expected != existing:
        raise ValueError("Incomplete or duplicate assignments in the issued design")


def verify_freeze(root, *, flyby=False):
    """No target paths are opened until independent issue/forecast checks succeed."""
    evidence = root / "evidence/route_visible_inputs.jsonl"
    forecast_dir = root / ("forecasts_flyby_v2" if flyby else "forecasts")
    source = Path(__file__).with_name("intent_forecasts_flyby.py" if flyby else "intent_forecasts.py")
    points = forecast_dir / "frozen_predictions.jsonl"
    manifest = json.loads((forecast_dir / "freeze_manifest.json").read_text())
    for path, key in ((evidence, "issue_evidence_sha256"), (points, "predictions_sha256"),
                      (forecast_dir / "protocol.json", "protocol_sha256"),
                      (source, "forecast_source_sha256"),
                      (forecast_dir / "bare_flow_draws.npz", "bare_flow_draws_sha256")):
        if sha256(path) != manifest[key]:
            raise ValueError(f"Freeze digest mismatch for {path.name}")
    if flyby:
        if (manifest["original_freeze_sha256"] != sha256(root / "forecasts/freeze_manifest.json")
                or manifest["bare_flow_draws_sha256"] != sha256(root / "forecasts/bare_flow_draws.npz")
                or manifest["issue_path_audit_sha256"] != sha256(forecast_dir / "issue_path_audit.json")):
            raise ValueError("Amended predictor does not bind the original forecast and bare flow draws")
    issues = unique_index(rows(evidence), lambda r: r["scenario_id"])
    forecasts = unique_index(rows(points), lambda r: (r["scenario_id"], r["method"], r["information"]))
    if manifest["scenario_count"] != len(issues) or manifest["prediction_row_count"] != len(forecasts):
        raise ValueError("Frozen record count mismatch")
    if manifest["forecast_target_data_read"] is not False or manifest["withheld_command_first_available_s"] <= 1500:
        raise ValueError("Freeze does not attest to a target-free issue and delayed clearance")
    validate_design(issues)
    check_forecasts(issues, forecasts)
    return issues, forecasts


def check_forecasts(issues, forecasts):
    """Enforce condition controls on predictions before access to realized outcomes."""
    expected = set(product(issues, METHODS, INFORMATION))
    if set(forecasts) != expected:
        raise ValueError("Frozen forecast keys do not cover every registered assignment")
    family_base = {}
    for (sid, method, info), row in forecasts.items():
        issue = issues[sid]
        same_case(issue, row)
        visible = info == "visible_clearance" and issue["variant"] != "filed"
        if row["clearance_available_s"] != (1500 if visible else None):
            raise ValueError("Invalid instruction availability at forecast issue")
        if row["status"] != "ok":
            continue
        if row["clearance_used"] is not visible:
            raise ValueError("Incorrect visibility or instruction usage")
        point = lonlat(row)
        # Filed, withheld and bare inputs are invariant across the same flown
        # alternatives; the baseline law may still differ by model.
        if not visible:
            family = tuple(issue[k] for k in DESCRIPTORS[:-1])
            baseline = "bare" if info == "track_only" else "filed"
            key = (family, method, baseline)
            if family_base.setdefault(key, point) != point:
                raise ValueError("Invariant issued information produced unequal forecasts")


def score_endpoint(target, prediction, axis_deg):
    """WGS84 target-to-prediction vector; forward/right are positive, distances in metres."""
    bearing, _, distance = GEOD.inv(*lonlat(target), *lonlat(prediction))
    angle = math.radians(bearing - axis_deg)
    along, cross = distance * math.cos(angle), distance * math.sin(angle)
    return {"horizontal_m": distance, "along_m": along, "cross_m": cross,
            "absolute_along_m": abs(along), "absolute_cross_m": abs(cross)}


def geometry_and_scores(issues, forecasts, targets):
    if set(targets) - set(issues):
        raise ValueError("Target without a registered assignment")
    axes, families, scores, failures = {}, {}, {}, {}
    for sid, issue in issues.items():
        # Compute the stratifying bearing entirely from the observed issue and filed route.
        start = lonlat(issue["reports"][-1])
        fix = next(w for w in issue["filed_route"] if w["ident"] == issue["next_filed_waypoint_ident_at_issue"])
        waypoint = lonlat(fix)
        axis, _, length = GEOD.inv(*start, *waypoint)
        if length <= 0 or not math.isfinite(axis):
            raise ValueError(f"Undefined filed axis for {sid}")
        axes[sid] = axis % 360
        family = tuple(issue[k] for k in DESCRIPTORS[:-1])
        if families.setdefault(family, (start, waypoint)) != (start, waypoint):
            raise ValueError("Flown variants have different issue positions or filed reference axes")
        target = targets.get(sid)
        if target is None or target.get("target_position") is None:
            failures[sid] = "target missing" if target is None else target.get("failure_reason", "target unavailable")
            continue
        same_case(issue, target)
        if start != lonlat(target["issue_position"]) or waypoint != lonlat(target["next_filed_waypoint_at_issue"]):
            raise ValueError("Issue-time scoring axis disagrees with the target ledger")
        endpoint = target["target_position"]
        lonlat(endpoint)
        for method, info in product(METHODS, INFORMATION):
            key = (sid, method, info)
            if forecasts[key]["status"] == "ok":
                scores[key] = score_endpoint(endpoint, forecasts[key], axis)
    return scores, axes, failures


def cluster_plan(issues):
    """Sample profiles, stratified by site. One draw indexes every weather/roster/arm identically."""
    clusters = sorted({(row["boundary_id"], row["profile_id"]) for row in issues.values()})
    sites = sorted({site for site, _ in clusters})
    rng = np.random.default_rng(SEED)
    pieces = []
    for site in sites:
        indices = [i for i, cluster in enumerate(clusters) if cluster[0] == site]
        pieces.append(rng.choice(indices, size=(DRAWS, len(indices)), replace=True))
    return clusters, np.concatenate(pieces, axis=1)


def paired_summary(ids, method, candidate, baseline, issues, scores, clusters, draws):
    differences = []
    by_profile = defaultdict(list)
    for sid in ids:
        left = scores.get((sid, method, candidate))
        right = scores.get((sid, method, baseline))
        if left is None or right is None:
            continue
        diff = np.array([left[m] - right[m] for m in METRICS])
        differences.append(diff)
        group = (issues[sid]["boundary_id"], issues[sid]["profile_id"])
        by_profile[group].append(diff)
    out = {"assigned": len(ids), "paired": len(differences), "unpaired": len(ids) - len(differences)}
    if not differences:
        return out
    # Ratio of resampled sums to counts preserves equal flight weights with missing targets.
    sums = np.array([np.sum(by_profile[c], axis=0) if by_profile[c] else np.zeros(3) for c in clusters])
    counts = np.array([len(by_profile[c]) for c in clusters])
    denominators = counts[draws].sum(axis=1)
    valid = denominators > 0
    replicate = sums[draws].sum(axis=1)[valid] / denominators[valid, None]
    out["profiles_with_pairs"] = int(np.sum(counts > 0))
    out["valid_bootstrap_draws"] = int(valid.sum())
    values = np.stack(differences)
    for i, metric in enumerate(METRICS):
        column = values[:, i]
        out[metric] = {
            "mean_delta": float(column.mean()), "percentile_95": np.quantile(replicate[:, i], [.025, .975]).tolist(),
            "lower": int(np.sum(column < 0)), "equal": int(np.sum(column == 0)), "higher": int(np.sum(column > 0)),
        }
    return out


def analyses(issues, scores, axes):
    output = {}
    plan = cluster_plan(issues)
    for variant, method in product(VARIANTS, METHODS):
        ids = sorted(sid for sid, row in issues.items() if row["variant"] == variant)
        groups = {}
        for info in INFORMATION:
            points = [scores[(sid, method, info)] for sid in ids if (sid, method, info) in scores]
            groups[info] = {"assigned": len(ids), "scored": len(points), "unscored": len(ids) - len(points)}
            if points:
                groups[info]["mean"] = {metric: fmean(p[metric] for p in points) for metric in points[0]}
        comparisons = {}
        for candidate, baseline in COMPARISONS:
            key = f"{candidate}_minus_{baseline}"
            comparisons[key] = paired_summary(ids, method, candidate, baseline, issues, scores, *plan)
        strata = defaultdict(list)
        for sid in ids:
            strata["boundary:" + issues[sid]["boundary_id"]].append(sid)
            strata["weather:" + issues[sid]["weather_id"]].append(sid)
            if sid in axes:
                compass = ("north", "east", "south", "west")[int((axes[sid] + 45) % 360 // 90)]
                strata["filed_bearing:" + compass].append(sid)
        stratified = {name: paired_summary(subset, method, "visible_clearance", "filed_intent",
                                            issues, scores, *plan) for name, subset in sorted(strata.items())}
        output.setdefault(variant, {})[method] = {"arms": groups, "comparisons": comparisons,
                                                  "visible_minus_filed_by_stratum": stratified}
    return output


def pilot_exclusion(issues, scores):
    subset = {sid: row for sid, row in issues.items() if row["profile_id"] not in PILOT_PROFILES}
    plan = cluster_plan(subset)
    return {variant: paired_summary(
        sorted(sid for sid, row in subset.items() if row["variant"] == variant),
        METHODS[0], "visible_clearance", "filed_intent", subset, scores, *plan,
    ) for variant in ("direct", "vector_rejoin")}


def independent_check(issues, targets, forecasts, scores, result):
    """Recompute horizontal distances by a target-centered ellipsoidal azimuthal equidistant projection.

    This uses a different code path in PROJ, the same ellipsoid and the same frozen point
    forecasts. The test is a computational cross-check; it does not validate the simulator.
    """
    differences = defaultdict(list)
    max_abs_error = 0.
    max_component_error = 0.
    example = None
    for sid in sorted(targets):
        if targets[sid].get("target_position") is None:
            continue
        target = targets[sid]
        lon, lat = lonlat(target["target_position"])
        projection = Proj(proj="aeqd", lon_0=lon, lat_0=lat, ellps="WGS84", units="m")
        azimuth, _, _ = GEOD.inv(*lonlat(target["issue_position"]), *lonlat(target["next_filed_waypoint_at_issue"]))
        azimuth = math.radians(azimuth)
        for method in METHODS:
            distances = {}
            for info in INFORMATION:
                key = (sid, method, info)
                if key not in scores:
                    continue
                x, y = projection(*lonlat(forecasts[key]))
                distances[info] = math.hypot(x, y)
                discrepancy = abs(distances[info] - scores[key]["horizontal_m"])
                max_abs_error = max(max_abs_error, discrepancy)
                # Independent rotation of east/north projection coordinates.
                along = x * math.sin(azimuth) + y * math.cos(azimuth)
                cross = x * math.cos(azimuth) - y * math.sin(azimuth)
                max_component_error = max(max_component_error, abs(along - scores[key]["along_m"]),
                                          abs(cross - scores[key]["cross_m"]))
            for candidate, baseline in COMPARISONS:
                if candidate in distances and baseline in distances:
                    group = (issues[sid]["variant"], method, f"{candidate}_minus_{baseline}")
                    differences[group].append(distances[candidate] - distances[baseline])
            if example is None and issues[sid]["variant"] == "direct" and method == METHODS[0] and len(distances) == 4:
                example = {"scenario_id": sid, "method": method,
                           "issue_position": target["issue_position"], "target_position": target["target_position"],
                           "filed_fix": target["next_filed_waypoint_at_issue"],
                           "conditions": {info: {"forecast_lon_lat_deg": list(lonlat(forecasts[(sid, method, info)])),
                                                  "projected_horizontal_m": distances[info],
                                                  "geodetic_scores": scores[(sid, method, info)]}
                                          for info in ("filed_intent", "visible_clearance")},
                           "visible_minus_filed_m": distances["visible_clearance"] - distances["filed_intent"]}
    max_mean_difference = 0.
    independent = {}
    for (variant, method, contrast), values in sorted(differences.items()):
        comparison = result[variant][method]["comparisons"][contrast]
        mean = fmean(values)
        if len(values) != comparison["paired"]:
            raise ValueError("Independent paired counts disagreed")
        max_mean_difference = max(max_mean_difference, abs(mean - comparison["horizontal_m"]["mean_delta"]))
        if contrast == "visible_clearance_minus_filed_intent":
            independent.setdefault(variant, {})[method] = mean
    if max(max_abs_error, max_component_error, max_mean_difference) > 1e-5:
        raise ValueError("Independent horizontal scoring disagreed by over 10 micrometres")
    return {"independent_visible_minus_filed_mean_m": independent, "comparisons_recomputed": len(differences),
            "max_endpoint_discrepancy_m": max_abs_error, "max_signed_component_discrepancy_m": max_component_error, "max_mean_delta_discrepancy_m": max_mean_difference,
            "worked_example_first_lexical_direct_flow": example}


def wrapped_delta(command, issue):
    return (command - issue + 180) % 360 - 180


def released_targets(root, issues):
    """Match every released endpoint to its own full-flight track and frozen issue receipt."""
    # The release receipt links both pre-outcome forecasting decisions, including the
    # initially stopped run. Verify these links before reading any realized coordinate.
    receipt = json.loads((root / "audit/outcome_release_receipt.json").read_text())
    links = {"primary_forecast_seal_sha256": "forecasts/freeze_manifest.json",
             "flyby_forecast_seal_sha256": "forecasts_flyby_v2/freeze_manifest.json",
             "issue_evidence_sha256": "evidence/route_visible_inputs.jsonl",
             "primary_predictions_sha256": "forecasts/frozen_predictions.jsonl",
             "flyby_predictions_sha256": "forecasts_flyby_v2/frozen_predictions.jsonl",
             "outcome_manifest_sha256": "audit/outcome_manifest.json"}
    if any(sha256(root / asset) != receipt[key] for key, asset in links.items()):
        raise ValueError("Dual-forecast outcome release receipt disagrees")
    manifest = json.loads((root / "audit/outcome_manifest.json").read_text())
    if sha256(root / "forecasts/freeze_manifest.json") != manifest["forecast_seal_sha256"]:
        raise ValueError("Outcome ledger is linked to a different forecast freeze")
    if sha256(root / "audit/evidence_manifest.json") != manifest["evidence_manifest_sha256"]:
        raise ValueError("Outcome ledger is linked to different issue evidence")
    assets = manifest["assets_sha256"]
    for asset, expected in assets.items():
        if sha256(root / asset) != expected:
            raise ValueError(f"Outcome digest mismatch for {asset}")
    target_name = "verification/route_targets.jsonl"
    if target_name not in assets:
        raise ValueError("Outcome ledger does not certify the targets")
    targets = unique_index(rows(root / target_name), lambda r: r["scenario_id"])
    if len(targets) != manifest["scenario_count"]:
        raise ValueError("Outcome manifest disagrees on scenario count")
    by_track = defaultdict(list)
    for target in targets.values():
        if target.get("target_position") is not None:
            by_track[target["full_tracks_file"]].append(target)
    for filename, records in by_track.items():
        if filename not in assets:
            raise ValueError("A target track was not certified by the simulator")
        with np.load(root / filename) as archive:
            clock = archive["time_s"].tolist()
            fields = archive["state_fields"].tolist()
            aircraft = archive["aircraft_id"].tolist()
            states = archive["states"]
            for row in records:
                ac = aircraft.index(row["aircraft_id"])
                for time_s, pos in ((row["issue_s"], row["issue_position"]), (row["target_s"], row["target_position"])):
                    observed = states[clock.index(time_s), ac]
                    if any(pos[field] != observed[fields.index(field)] for field in ("lat_deg", "lon_deg", "flight_level")):
                        raise ValueError(f"Target or origin differs from sampled full track: {row['scenario_id']}")
                if row["variant"] == "vector_rejoin":
                    hdg = fields.index("true_heading_deg")
                    h0, h1 = (float(states[clock.index(t), ac, hdg]) for t in (1500, 1800))
                    issue = issues[row["scenario_id"]]
                    commanded = issue["clearance"]["heading_deg"]
                    azimuth, _, _ = GEOD.inv(*lonlat(issue["reports"][-1]), *lonlat(row["next_filed_waypoint_at_issue"]))
                    # Both headings turn toward the south. Eastbound turns clockwise.
                    turn = 20. if math.sin(math.radians(azimuth)) > 0 else -20.
                    if commanded != int(round((h0 + turn) / 5) * 5) % 360:
                        raise ValueError("Issued instruction does not match 20-degree vector and 5-degree quantization")
                    actual = row["dynamics_confirmation"]
                    recorded = np.array([actual["absolute_change_from_issue_to_commanded_heading_deg"],
                                         actual["absolute_change_from_issue_to_achieved_heading_at_rejoin_issue_deg"]])
                    recomputed = np.abs([wrapped_delta(commanded, h0), wrapped_delta(h1, h0)])
                    if not np.allclose(recorded, recomputed, atol=1e-10, rtol=0):
                        raise ValueError("Vector turn magnitude disagrees with the independently sampled track")
    return targets, manifest, len(by_track)


def intervention_counts(issues, targets):
    expected = {"filed": (), "direct": (("route_direct_to", 1500),),
                "vector_rejoin": (("change_heading_to", 1500), ("route_direct_to", 1800))}
    ledger = {}
    for variant, sequence in expected.items():
        ids = [sid for sid, row in issues.items() if row["variant"] == variant]
        verified = 0
        events = 0
        missing_records = 0
        reached_fix = 0
        commanded_turns, achieved_turns, residuals = [], [], []
        for sid in ids:
            target = targets.get(sid)
            if target is None or "clearance_events" not in target:
                missing_records += 1
                continue
            recorded = target["clearance_events"]
            events += len(recorded)
            actual = [(event["action_kind"], event["simulator_issue_s"]) for event in recorded]
            if actual == list(sequence) and all(
                e["accepted"] and e["simulator_issue_s"] < e["first_kinematic_response_s"] <= 2100
                for e in recorded
            ):
                verified += 1
            if variant == "vector_rejoin":
                diagnostics = target["dynamics_confirmation"]
                reached_fix += int(diagnostics["rejoin_fix_reached_by_target"])
                commanded_turns.append(diagnostics["absolute_change_from_issue_to_commanded_heading_deg"])
                achieved_turns.append(diagnostics["absolute_change_from_issue_to_achieved_heading_at_rejoin_issue_deg"])
                residuals.append(diagnostics["vector_heading_error_at_rejoin_issue_deg"])
        ledger[variant] = {"assigned_aircraft": len(ids), "verified_native_action_sequences": verified,
                           "missing_event_records": missing_records, "failed_observed_sequences": len(ids) - verified - missing_records,
                           "native_events_recorded": events}
        if variant == "vector_rejoin":
            ledger[variant]["rejoin_fix_reached_by_target"] = reached_fix
            for key, data in (("absolute_commanded_change_deg", commanded_turns),
                              ("absolute_achieved_change_at_minute_30_deg", achieved_turns),
                              ("absolute_command_tracking_error_at_minute_30_deg", residuals)):
                if data:
                    ledger[variant][key] = {"min": min(data), "mean": fmean(data), "max": max(data)}
    return ledger


def changed_disclosure_effect(issues, initial_scores, revised_scores):
    # On the same truth, the difference between each arm's revised and original
    # loss is a paired quantity. Subtract the two arms' changes to form the interaction.
    changes = {key: {m: revised_scores[key][m] - initial[m] for m in METRICS}
               for key, initial in initial_scores.items() if key in revised_scores}
    plan = cluster_plan(issues)
    return {variant: {method: paired_summary(
        sorted(sid for sid, row in issues.items() if row["variant"] == variant), method,
        "visible_clearance", "filed_intent", issues, changes, *plan,
    ) for method in METHODS} for variant in VARIANTS}


def evaluate(root):
    issues, forecasts = verify_freeze(root)
    revised_issues, revised_forecasts = verify_freeze(root, flyby=True)
    if issues != revised_issues:
        raise ValueError("Fly-by sensitivity changed the issued cohort")
    for key, row in forecasts.items():
        if key[2] == "track_only":
            revised = revised_forecasts[key]
            if row["status"] != revised["status"] or (row["status"] == "ok" and lonlat(row) != lonlat(revised)):
                raise ValueError("Fly-by sensitivity changed the track-only baseline")
    target_path = root / "verification/route_targets.jsonl"
    targets, release, full_tracks = released_targets(root, issues)
    scores, axes, failures = geometry_and_scores(issues, forecasts, targets)
    summary = analyses(issues, scores, axes)
    revised_scores, revised_axes, revised_failures = geometry_and_scores(issues, revised_forecasts, targets)
    if revised_axes != axes or revised_failures != failures:
        raise ValueError("Fly-by sensitivity has unmatched flight targets")
    revised_summary = analyses(issues, revised_scores, axes)
    execution = intervention_counts(issues, targets)
    if sum(r["native_events_recorded"] for r in execution.values()) != release["native_clearance_events"]:
        raise ValueError("Native action count disagrees with release receipt")
    outcome = {"scope": "Offline synthetic aircraft; fixed simulator, design, fitted forecasts and intent rule.",
               "units": "metres", "sign": "Candidate minus comparator absolute error; negative means improvement.",
               "axis": "WGS84 azimuth from issue position to next filed fix; project target-to-prediction geodesic by bearing difference. Positive signed components point forward and right.",
               "estimand": "Mean over assigned aircraft with a valid endpoint and both point forecasts; retain assigned maneuver even if response fails. Missing endpoints have unidentified error.",
               "bootstrap": {"draws": DRAWS, "seed": SEED, "rng": "NumPy default_rng PCG64",
                             "interval": "2.5 and 97.5 percentiles (linear interpolation)",
                             "unit": "Whole profile, stratified by boundary, holding roster, weather and interventions together."},
               "availability": {"assigned_aircraft_branches": len(issues), "available_targets": len(issues) - len(failures),
                                "missing_targets_by_id": failures,
                                "simulator_reported_failures": release["failed_scenarios"],
                                "execution_by_assignment": execution,
                                "issued_forecast_rows": len(forecasts), "forecast_status": dict(Counter(r["status"] for r in forecasts.values())),
                                "scored_forecast_target_pairs": len(scores)},
               "by_flown_assignment": summary,
               "sensitivity_excluding_two_development_profiles": {
                   "excluded_profiles": sorted(PILOT_PROFILES), "method": METHODS[0],
                   "visible_minus_filed": pilot_exclusion(issues, scores)}}
    outcome["waypoint_flyby_sensitivity"] = {
        "status": "Pilot-driven predictor amendment frozen after initial issue and before target scoring.",
        "issued_forecast_rows": len(revised_forecasts), "scored_forecast_target_pairs": len(revised_scores),
        "forecast_status": dict(Counter(r["status"] for r in revised_forecasts.values())),
        "by_flown_assignment": revised_summary,
        "nonpilot_visible_minus_filed_flow": pilot_exclusion(issues, revised_scores),
        "change_in_disclosure_effect_revised_minus_initial": changed_disclosure_effect(issues, scores, revised_scores),
    }
    audit = independent_check(issues, targets, forecasts, scores, summary)
    audit["flyby_sensitivity"] = independent_check(issues, targets, revised_forecasts, revised_scores, revised_summary)
    write_json(root / "results.json", outcome)
    audit["sha256"] = {str(p.relative_to(root)): sha256(p) for p in (
        root / "design.json", root / "evidence/route_visible_inputs.jsonl", root / "forecasts/frozen_predictions.jsonl",
        root / "forecasts/freeze_manifest.json", root / "forecasts_flyby_v2/freeze_manifest.json",
        root / "forecasts_flyby_v2/frozen_predictions.jsonl", root / "audit/outcome_manifest.json",
        root / "audit/outcome_release_receipt.json", target_path, root / "results.json")}
    audit["full_tracks_independently_matched"] = full_tracks
    audit["issue_target_pairs_independently_matched"] = len(issues) - len(failures)
    audit["scorer_sha256"] = sha256(Path(__file__))
    audit["visibility_checks"] = "Exact point equality for all identical usable inputs across branch families, instruction availability at issue, complete forecast grid."
    write_json(root / "score_audit.json", audit)
    return outcome


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=ROOT)
    evaluate(parser.parse_args().root)
