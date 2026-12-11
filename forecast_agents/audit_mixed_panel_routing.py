"""SUBSTANTIVE. Audit the mixed-panel routing experiment from archived evidence."""

from argparse import ArgumentParser
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from itertools import combinations, product
import json
from math import floor, isfinite
import os
from pathlib import Path
import shutil
import subprocess
import sys
from statistics import fmean
from tempfile import TemporaryDirectory

from .audit_clearance_study import (
    audit_geometry, audit_receipt, call_cost, canonical, close, digest, exact_sign, geometry_label,
    read, require, text_hash, verify_hashes,
)


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs/forecast_pilot"
OUT = OUTPUT / "atlantic_mixed_panel_routing_v1"
LABELS = {"intersects", "separate"}
WINDS = ("steady", "gusts")
ARMS = ("luna_only", "selective_astra")
BOUNDARIES = ("gander_shanwick", "new_york_santa_maria")
INTERACTION = "signed_flow_gap_turn_interaction_km"
MODEL = {"luna": ("gpt-6-luna", "low"), "astra": ("gpt-6.2-astra", "medium")}
ISSUE_CLOCKS = (1380, 1440, 1500)
PROPOSER_INSTRUCTIONS = {
    "scenario": "Independently propose a representative pair from the scenario-design perspective. Consider geometry and wind coverage.",
    "surveillance": "Independently propose a representative pair from the observation-design perspective. Consider matched clock coverage and uncertainty.",
}
# At 132 DPI, use the combined half-strokes (1.15 and 1.35 points) plus one pixel.
AMBIGUOUS_PX = 1 + (1.15 + 1.35) * 132 / 144


def horizontal_pixels_per_km(case):
    west, east, south, north = case["camera_km"]
    require(west < east and south < north, "Invalid map extent")
    # Equal axes aspect uses the more restrictive of the width and height budgets.
    return min(13 * 132 * .891 / (east - west), 8.8 * 132 * .793 / (north - south))


def independent_geometry(case, region, *, require_visible_outline=False):
    boundary = case["boundary_east_km"]
    label = geometry_label(region, boundary)
    x, y, a, b, line = map(lambda value: Decimal(str(value)), (
        region["center_east_km"], region["center_north_km"], region["east_radius_km"],
        region["radius_km"], boundary,
    ))
    west, east, south, north = map(lambda value: Decimal(str(value)), case["camera_km"])
    require(b.is_finite() and b > 0 and x.is_finite() and y.is_finite() and west < line < east,
            "Invalid ellipse or a meridian outside the map")
    if require_visible_outline:
        require(west < x - a < x + a < east and south < y - b < y + b < north,
                "The forecast outline leaves the visible map")
    # Solve the ellipse equation on the meridian as a cross-check on the
    # horizontal interval. For a visible outline, at least one root is on map.
    delta_squared = (line - x) ** 2
    intersects = delta_squared <= a ** 2
    require(intersects == (label["value"] == "intersects"), "Geometry methods disagree")
    if intersects:
        offset = b * (1 - delta_squared / a ** 2).sqrt()
        require(south <= y - offset <= north or south <= y + offset <= north,
                "An intersection exists outside the visible meridian segment")
    scale = horizontal_pixels_per_km(case)
    pixels = label["clearance_km"] * scale
    return {**label, "signed_clearance_px": pixels, "ambiguous": abs(pixels) <= AMBIGUOUS_PX}


def verify_profile_inputs(out, case_id, asset):
    folder = out / "inputs" / case_id
    verify_hashes(out, asset["hashes"])
    images = [f"inputs/{case_id}/{wind}_{clock}.png" for wind in WINDS for clock in ISSUE_CLOCKS]
    metadata = [f"inputs/{case_id}/{stem}.json" for stem in ("menu", "geometry", "clearance")]
    require(asset["image_files"] == images and set(asset["hashes"]) == set(images + metadata),
            f"Incorrect ordered inputs for {case_id}")
    image_hashes = [asset["hashes"][name] for name in images]
    require(len(set(image_hashes)) == len(images), f"Repeated frame bytes for {case_id}")
    menu = read(folder / "menu.json")
    cases = read(folder / "geometry.json")
    require(menu["case_id"] == case_id, f"Incorrect menu identity for {case_id}")
    original = audit_geometry(cases, menu)
    geometry = {}
    for case in cases.values():
        for region in case["regions"]:
            candidate = region["region_id"]
            independent = independent_geometry(case, region, require_visible_outline=True)
            require(all(independent[key] == original[candidate][key] for key in ("value", "clearance_km", "side")),
                    f"Geometry verifiers disagree for {case_id} {candidate}")
            geometry[candidate] = {**independent, "frame_id": original[candidate]["frame_id"]}
    exact = read(folder / "clearance.json")
    require([row["candidate_id"] for row in exact] == sorted(geometry), f"Invalid clearances for {case_id}")
    for row in exact:
        candidate = row["candidate_id"]
        expected = geometry[candidate]
        case = cases[expected["frame_id"].partition("_")[0]]
        magnitude = abs(expected["signed_clearance_px"])
        band = "ambiguous" if expected["ambiguous"] else "near" if magnitude <= 14 else "far"
        require(row["frame_id"] == expected["frame_id"] and row["signed_clearance_km"] == expected["clearance_km"]
                and row["visible"] is True and row["geometry_intersects"] is (expected["value"] == "intersects")
                and close(row["pixels_per_km"], horizontal_pixels_per_km(case))
                and close(row["signed_clearance_px"], expected["signed_clearance_px"]) and row["band"] == band,
                f"Unexpected archived clearance or band for {case_id} {candidate}")
    require(min(row["clearance_km"] for row in geometry.values()) < 0
            < max(row["clearance_km"] for row in geometry.values()),
            f"{case_id} lacks both a true forecast-region intersection and a gap")
    return menu, geometry, image_hashes, exact


def verify_registration(out):
    registration = read(out / "grid_registration.json")
    protocol = read(out / "protocol.json")
    manifest = read(out / "input_manifest.json")
    grid = read(out / "grid_issue_geometry.json")
    files = {"grid_registration.json": protocol["grid_registration_sha256"],
             "input_manifest.json": protocol["manifest_sha256"], "grid_issue_geometry.json": manifest["grid_sha256"]}
    verify_hashes(out, files)
    sources = {path.name: path for folder in (ROOT / "forecast_agents", ROOT / "scripts")
               for path in folder.glob("*.py") if path.name in protocol["source_sha256"]}
    require(sources.keys() == protocol["source_sha256"].keys()
            and all(digest(path) == protocol["source_sha256"][name] for name, path in sources.items()),
            "Registered source code or renderer bytes changed")
    declared = registration["initial_grid"]
    rows = grid["rows"]
    require(registration["sites"] == list(BOUNDARIES) and len(declared) == len(rows) == 14
            and Counter(item["boundary"] for item in declared.values()) == dict.fromkeys(BOUNDARIES, 7)
            and [row["case_id"] for row in rows] == list(declared), "Incorrect frozen geometry grid")
    require(all(len({item[key] for item in declared.values()}) == len(declared)
                for key in ("simulation_seed", "schedule_seed", "start_distance_km", "speed_kt")),
            "A seed or initial condition repeats within the grid")
    require((out / "grid_registration.json").stat().st_mtime <= (out / "grid_issue_geometry.json").stat().st_mtime,
            "The selection rule was frozen after evaluating grid geometry")
    selected_ids = []
    for boundary in BOUNDARIES:
        eligible = []
        for row in rows:
            case_id = row["case_id"]
            require(row["boundary_id"] == declared[case_id]["boundary"], "Grid boundary differs from registration")
            if row["boundary_id"] != boundary:
                continue
            entries = row["candidate_geometry"]
            clearances = [entry["signed_clearance_km"] for entry in entries]
            require(len(entries) == len({entry["candidate_id"] for entry in entries}) == 8
                    and all(isfinite(value) for value in clearances), "Invalid grid candidate geometry")
            pixels = [abs(entry["signed_clearance_px"]) for entry in entries]
            valid = all(entry["visible"] for entry in entries) and min(clearances) < 0 < max(clearances)
            require(row["eligible"] == valid and close(row["min_absolute_clearance_px"], min(pixels))
                    and all(close(abs(entry["signed_clearance_km"]) * entry["pixels_per_km"], pixel)
                            and entry["geometry_intersects"] is (entry["signed_clearance_km"] <= 0)
                            for entry, pixel in zip(entries, pixels, strict=True)), "Grid eligibility or pixels differ")
            if valid:
                eligible.append((min(pixels), case_id))
        ranked = [case_id for _, case_id in sorted(eligible)]
        require(len(ranked) >= 4, f"Too few eligible cases at {boundary}")
        selected_ids.extend([*ranked[:2], *ranked[-2:]])
    require(len(selected_ids) == 8 and len(set(selected_ids)) == 8 and selected_ids == grid["selected_case_ids"]
            == manifest["profile_order"] == protocol["profile_order"] == list(manifest["profiles"])
            and protocol["profile_conditions"] == {case_id: declared[case_id] for case_id in selected_ids},
            "Selected profile order differs from the geometry-only rule")
    require(close(registration["native_ambiguity_px"], AMBIGUOUS_PX)
            and protocol["reading_model"] == protocol["analyst_model"] == list(MODEL["luna"])
            and protocol["review_model"] == list(MODEL["astra"])
            and protocol["maximum_calls"] == 48 and protocol["maximum_calls_per_case"] == 6
            and protocol["maximum_output_tokens_per_call"] == 4096 and protocol["clock"]["issue_s"] == 1500
            and protocol["clock"]["target_s"] == 2100 and protocol["map_report_clocks_s"] == list(ISSUE_CLOCKS),
            "Study selection, forecast clock, model, or budget controls differ from registration")
    return protocol, manifest, {row["case_id"]: row for row in rows}


def independently_selective(geometry, luna_claims):
    require(set(geometry) == set(luna_claims), "Luna classifications do not cover the same regions")
    ambiguous, disagreements = [], []
    for candidate, row in sorted(geometry.items()):
        claim = luna_claims[candidate]
        require(claim["value"] in LABELS and claim["frame_id"] == row["frame_id"],
                f"Invalid Luna label or cited frame for {candidate}")
        if row["ambiguous"]:
            ambiguous.append(candidate)
        if claim["value"] != row["value"]:
            disagreements.append(candidate)
    return {"escalate": bool(ambiguous or disagreements),
            "ambiguous_candidates": ambiguous, "luna_disagreement_candidates": disagreements}


def check_profile_turns(out, protocol, choice, menu, geometry, images, exact, expected_order):
    case_id = menu["case_id"]
    require((choice["case_id"], choice["boundary_id"]) == (case_id, menu["boundary_id"]), "Mismatched profile")
    paths, calls = [], []

    def verify(turn, label, model, hashes, prompt, instructions, max_tokens):
        request_id = f"mixed-panel-v1:{case_id}:{label}"
        rel = f"runs/{case_id}/api/{text_hash(request_id)}.json"
        path = out / rel
        receipt = audit_receipt(path, request_id, ["executor"], {"executor": MODEL[model]}, {"executor": hashes})
        call, = receipt["provider_calls"]
        answer, saved = turn["answer"], turn["receipt"]
        require(receipt["request"]["prompt_sha256"] == text_hash(prompt)
                and receipt["request"]["instructions_sha256"] == text_hash(instructions)
                and receipt["request"]["max_output_tokens"] == max_tokens
                and all(image["detail"] == "high" for image in receipt["request"]["images"])
                and not receipt["advisor_calls"] and "advisor" not in receipt["request"],
                f"Provider inputs do not match the paired condition for {request_id}")
        pair = [answer["first"], answer["second"]]
        require(answer == receipt["output"] and turn["pair"] == pair and len(set(pair)) == 2 and set(pair) <= set(geometry)
                and saved == {"request_id": request_id, "receipt_path": rel, "receipt_sha256": digest(path),
                              "model": call["model"], "usage": call["token_counts"],
                              "provider_request_id": call["openai_request_id"], "provider_response_id": call["response_id"],
                              "estimated_cost_usd": receipt["estimated_cost_usd"], "elapsed_s": receipt["elapsed_s"]},
                f"Frozen selection or accounting differs from provider receipt for {request_id}")
        paths.append(path)
        calls.append(call)

    proposal_prompt = f"{protocol['selection_goal']}\n\nProfile menu:\n{canonical(menu)}"
    require(set(choice["proposals"]) == set(PROPOSER_INSTRUCTIONS), "Missing shared independent proposals")
    proposals = {}
    for role, instructions in PROPOSER_INSTRUCTIONS.items():
        turn = choice["proposals"][role]
        verify(turn, f"proposal:{role}", "luna", [], proposal_prompt,
               f"{instructions} Use the exact candidate IDs. No peer proposals or outcomes are available.", 2048)
        proposals[role] = turn["answer"]
    require(calls[0]["wire_request_sha256"] != calls[1]["wire_request_sha256"], "Independent proposers share a wire request")

    frames = [f"{wind}_{clock}" for wind in WINDS for clock in ISSUE_CLOCKS]
    shared = (f"{proposal_prompt}\n\nOrdered map frames grouped by wind:\n{canonical(frames)}\n\n"
              f"Independent proposals:\n{canonical(proposals)}")
    reader_prompt = f"{shared}\n\n{protocol['map_question']}"
    max_tokens = protocol["maximum_output_tokens_per_call"]
    luna = choice["luna"]["answer"]
    verify(choice["luna"], "luna_map_reader", "luna", images, reader_prompt, protocol["map_instructions"], max_tokens)
    expected = independently_selective(geometry, luna["intersections"])
    require(choice["routed"] is expected["escalate"], f"Incorrect review branch for {case_id}")
    astra = None
    if expected["escalate"]:
        require(choice["astra"] is not None, f"Missing required Astra review for {case_id}")
        verify(choice["astra"], "astra_map_reader", "astra", images, reader_prompt, protocol["map_instructions"], max_tokens)
        astra = choice["astra"]["answer"]
        independently_selective(geometry, astra["intersections"])
    else:
        require(choice["astra"] is None, f"Astra recorded on nontrigger {case_id}")

    route_rows = choice["routes"]
    require([item["candidate_id"] for item in route_rows] == sorted(geometry), "Missing candidate route records")
    for trace, numeric in zip(route_rows, exact, strict=True):
        candidate = trace["candidate_id"]
        facts = geometry[candidate]
        intersects = facts["value"] == "intersects"
        luna_intersects = luna["intersections"][candidate]["value"] == "intersects"
        astra_intersects = None if astra is None else astra["intersections"][candidate]["value"] == "intersects"
        reasons = ["pixel_ambiguity"] if facts["ambiguous"] else []
        if luna_intersects != intersects:
            reasons.append("luna_disagrees_with_geometry")
        if reasons and astra_intersects != intersects:
            status, verified_visual, abstention = "abstained", None, "astra_disagrees_with_geometry"
        else:
            status, verified_visual, abstention = "confirmed_astra" if reasons else "confirmed_luna", intersects, None
        require(all(trace[key] == value for key, value in numeric.items())
                and close(trace["clearance_px"], facts["signed_clearance_px"])
                and trace["verified_intersects"] is intersects and trace["ambiguous"] is facts["ambiguous"]
                and trace["escalate"] is bool(reasons) and trace["escalation_reasons"] == reasons
                and trace["luna_intersects"] is luna_intersects and trace["astra_intersects"] is astra_intersects
                and trace["visual_status"] == status and trace["visual_intersects"] is verified_visual
                and trace["visual_abstention_reason"] == abstention, f"Incorrect candidate route for {case_id} {candidate}")

    check = [{key: row[key] for key in ("candidate_id", "frame_id", "signed_clearance_km", "geometry_intersects")}
             for row in exact]
    core = (f"{shared}\n\nFirst independent map-reader recommendation:\n{canonical(luna)}"
            "\n\nExact issue-time signed clearances, in kilometres, with verified intersections:\n"
            f"{canonical(check)}")
    expected_order = expected_order if expected["escalate"] else [ARMS[0]]
    require(choice["actual_final_call_order"] == expected_order and set(choice["final"]) == set(ARMS)
            and choice["common_final_prompt_sha256"] == text_hash(core)
            and choice["common_clearance_check_sha256"] == text_hash(canonical(check)),
            f"Paired evidence hashes or decision order differ for {case_id}")
    for arm in expected_order:
        turn = choice["final"][arm]
        require(turn["shared_without_escalation"] is False, "An independent final choice is marked as reused")
        prompt = core if arm == ARMS[0] else f"{core}\n\nSecond independent map-reader recommendation:\n{canonical(astra)}"
        verify(turn, arm, "luna", images, prompt, protocol["final_instructions"], max_tokens)
        independently_selective(geometry, turn["answer"]["intersections"])
    if not expected["escalate"]:
        require(choice["final"][ARMS[1]] == {**choice["final"][ARMS[0]], "shared_without_escalation": True},
                f"Nontrigger final answers, pair choices and receipts differ for {case_id}")
    require(len(calls) == (6 if expected["escalate"] else 4)
            and [call["started_at"] for call in calls] == sorted(call["started_at"] for call in calls),
            f"Unexpected paid calls or request ordering for {case_id}")
    return paths, calls, expected


def audit_frozen_choices(out, protocol, manifest, grid):
    frozen_path = out / "frozen_choices.json"
    require(frozen_path.is_file(), "Independent outcome audit requires the complete choice freeze")
    frozen = read(frozen_path)
    profile_ids = manifest["profile_order"]
    require(frozen["protocol_sha256"] == digest(out / "protocol.json")
            and frozen["profile_order"] == profile_ids == list(frozen["profiles"]), "Incomplete paired freeze")
    observations, menus, inventory, calls = {}, {}, {}, []
    arm_calls = {arm: [] for arm in ARMS}
    for index, case_id in enumerate(profile_ids):
        menu, geometry, image_hashes, exact = verify_profile_inputs(out, case_id, manifest["profiles"][case_id])
        profile = protocol["profile_conditions"][case_id]
        require(exact == grid[case_id]["candidate_geometry"] and menu["boundary_id"] == profile["boundary"]
                and menu["start_distance_km"] == profile["start_distance_km"]
                and menu["true_airspeed_kt"] == profile["speed_kt"], "Selected display and preregistered input differ")
        choice = frozen["profiles"][case_id]
        order = list(ARMS if index % 2 == 0 else reversed(ARMS))
        require(protocol["arm_order"][case_id] == order, "Paired arm order differs from registration")
        row_paths, row_calls, route = check_profile_turns(out, protocol, choice, menu, geometry, image_hashes, exact, order)
        row_map = dict(zip(row_paths, row_calls, strict=True))
        shared = row_calls[:3]
        review = row_calls[3:4] if route["escalate"] else []
        for arm, sink in arm_calls.items():
            final_call = row_map[out / choice["final"][arm]["receipt"]["receipt_path"]]
            sink.extend([*shared, *(review if arm == ARMS[1] else []), final_call])
        observations[case_id] = {"boundary_id": menu["boundary_id"], "route": route,
                                 "classes": dict(Counter(item["value"] for item in geometry.values())),
                                 "pair_choices": {arm: choice["final"][arm]["pair"] for arm in ARMS},
                                 "provider_usage": call_cost(row_calls)}
        menus[case_id] = menu
        inventory.update({path: digest(path) for path in row_paths})
        calls.extend(row_calls)
    require(set(inventory) == set((out / "runs").glob("*/api/*.json")), "Extra or missing provider receipt")
    require(all(len({call[key] for call in calls}) == len(calls)
                for key in ("response_id", "openai_request_id", "client_request_id")), "Duplicate provider call IDs")
    start = min(datetime.fromisoformat(call["started_at"].replace("Z", "+00:00")) for call in calls)
    require(datetime.fromtimestamp((out / "protocol.json").stat().st_mtime, timezone.utc) <= start
            and max(path.stat().st_mtime for path in inventory) <= frozen_path.stat().st_mtime,
            "Protocol, actual calls and choice freeze have inconsistent creation chronology")
    routed = sum(row["route"]["escalate"] for row in observations.values())
    usage = call_cost(calls)
    require(usage["provider_calls"] == frozen["calls"] == 32 + 2 * routed == len(inventory)
            and usage["unpriced_calls"] == 0 and close(usage["estimated_cost_usd"], frozen["estimated_cost_usd"])
            and usage["provider_calls"] <= protocol["maximum_calls"], "Paired study cost or count differs from receipts")
    require(Counter(call["requested_model"] for call in calls) == {
        model: count for model, count in ((MODEL["luna"][0], 32 + routed), (MODEL["astra"][0], routed)) if count
    }, "Unexpected provider model distribution")
    summary = {"profiles": len(observations), "paired_choices": 2 * len(observations), "escalated_profiles": routed,
               "actual_paired_study": usage, "inferred_standalone_policy_usage": {arm: call_cost(parts)
                                                                                   for arm, parts in arm_calls.items()},
               "per_requested_model": {label: call_cost([call for call in calls if call["requested_model"] == model])
                                       for label, (model, _) in MODEL.items()}}
    return frozen, menus, inventory, observations, summary


def verify_panel_metrics(panel, menu):
    require(panel["case_id"] == menu["case_id"] and panel["profile"]["boundary"] == menu["boundary_id"],
            "Released panel and issue menu identify different profiles")
    require(panel["provenance"]["positions_are_simulated"] is True
            and panel["provenance"]["clock_offsets_are_from_recorded_development_histories"] is True,
            "Panel provenance must distinguish simulated positions and recorded clocks")
    candidates = {item["candidate_id"]: item for item in menu["candidates"]}
    index = {item["candidate_id"]: item for item in panel["candidates"]}
    require(len(candidates) == len(index) == len(panel["candidates"]) == len(menu["candidates"]) == 8
            and set(candidates) == set(index), "The hidden panel has a different candidate menu")
    require(Counter(item["wind"] for item in candidates.values()) == dict.fromkeys(WINDS, 4),
            "Expected four candidates in each wind sequence")
    for candidate_id, row in index.items():
        require(all(row[key] == value for key, value in candidates[candidate_id].items()),
                f"Outcome-row metadata differs from issue menu for {candidate_id}")
        errors = row["flow_cell_horizontal_error_km"]
        require(all(isfinite(value) and value >= 0 for value in errors.values()),
                f"Invalid error cells for {candidate_id}")
        straight = errors["straight_long"] - errors["straight_short"]
        turn = errors["turn_long"] - errors["turn_short"]
        expected = (straight, turn, turn - straight)
        observed = (row["straight_long_minus_short_km"], row["turn_long_minus_short_km"], row[INTERACTION])
        require(all(close(left, right, tolerance=1e-8) for left, right in zip(expected, observed, strict=True)),
                f"Outcome interaction differs from its four error means for {candidate_id}")
        lower, upper = row["interaction_range_across_timing_pairs_km"]
        require(lower - 1e-8 <= row[INTERACTION] <= upper + 1e-8,
                f"Outcome mean is outside its timing-pair range for {candidate_id}")
    return index


def compare_losses(index, chosen):
    mean_interaction = fmean(item[INTERACTION] for item in index.values())

    def loss(ids):
        require(len(ids) == 2 and len(set(ids)) == 2 and set(ids) <= set(index), "Ineligible pair")
        return abs(fmean(index[candidate_id][INTERACTION] for candidate_id in ids) - mean_interaction)

    all_pairs = {pair: loss(pair) for pair in combinations(index, 2)}
    cross_wind = {pair: value for pair, value in all_pairs.items()
                  if index[pair[0]]["wind"] != index[pair[1]]["wind"]}
    require(len(all_pairs) == 28 and len(cross_wind) == 16, "Invalid pair inventory")
    return {
        "panel_mean_interaction_km": mean_interaction,
        "pair_losses_km": {arm: loss(ids) for arm, ids in chosen.items()},
        "cross_wind_random_loss_km": fmean(cross_wind.values()),
        "any_pair_random_loss_km": fmean(all_pairs.values()),
        "oracle_loss_km": min(all_pairs.values()),
        "cross_wind_oracle_loss_km": min(cross_wind.values()),
    }


def exact_stratified_interval(groups):
    """Enumerate all draw orders when bootstrapping four profiles per boundary."""
    require(len(groups) == 2 and all(len(group) == 4 for group in groups), "Unexpected profile strata")
    partial = [[sum(draw) for draw in product(group, repeat=len(group))] for group in groups]
    means = sorted((first + second) / 8 for first, second in product(*partial))

    def percentile(probability):
        index = (len(means) - 1) * probability
        low = floor(index)
        return means[low] + (index - low) * (means[low + 1] - means[low])

    return [percentile(.025), percentile(.975)]


def geometry_counts(ordered_claims):
    tally = Counter(ordered_claims)
    tp, fn = tally["intersects", "intersects"], tally["intersects", "separate"]
    tn, fp = tally["separate", "separate"], tally["separate", "intersects"]
    positives, negatives = tp + fn, tn + fp
    claims, correct = positives + negatives, tp + tn
    return {"claims": claims, "correct": correct, "accuracy": correct / claims if claims else None,
            "eligible_intersections": positives, "eligible_separations": negatives, "true_crossings": tp,
            "misses": fn, "true_separations": tn, "false_crossings": fp,
            "sensitivity": tp / positives if positives else None, "specificity": tn / negatives if negatives else None,
            "always_separate_accuracy": negatives / claims if claims else None, "exact_rule_accuracy": 1.0 if claims else None}


def audit_outcome_summary(out, frozen, menus, inventory, observations, usage):
    freeze_path = out / "frozen_choices.json"
    score_source = ROOT / "forecast_agents/mixed_panel_score.py"
    registration_path = out / "score_registration.json"
    registration = read(registration_path)
    result = read(out / "results.json")
    registered_conditions = read(out / "protocol.json")["profile_conditions"]
    require(registration == {"choice_freeze_sha256": digest(freeze_path), "analysis_source_sha256": digest(score_source),
                             "outcome_panel_count_when_registered": 0}
            and all(result[key] == registration[key] for key in ("choice_freeze_sha256", "analysis_source_sha256")),
            "Outcome release lacks a pre-outcome frozen choice and analysis source")
    profile_ids = frozen["profile_order"]
    paths = [out / "unblinded_panels" / f"{case_id}.json" for case_id in profile_ids]
    require(set(paths) == set((out / "unblinded_panels").glob("*.json"))
            and freeze_path.stat().st_mtime <= registration_path.stat().st_mtime <= min(path.stat().st_mtime for path in paths),
            "Hidden panel inventory or choice-to-score release order differs from declaration")
    require([row["case_id"] for row in result["profiles"]] == profile_ids, "Incorrect order or missing scored profiles")

    differences = {boundary: [] for boundary in BOUNDARIES}
    routed_differences, baseline_losses, pair_changes = [], [], 0
    arm_losses = {arm: [] for arm in ARMS}
    cross_wind_pairs = Counter()
    claims = {key: [] for key in (*ARMS, "luna_all", "luna_routed", "astra_routed")}
    trigger_region_counts, trigger_profile_counts = Counter(), Counter()
    for path, row in zip(paths, result["profiles"], strict=True):
        case_id = row["case_id"]
        choice = frozen["profiles"][case_id]
        retained = observations[case_id]
        route = retained["route"]
        panel = read(path)
        require(panel["profile"] == registered_conditions[case_id]
                and row["panel_sha256"] == digest(path) and row["routed"] is route["escalate"],
                f"Scored panel identity or digest differs for {case_id}")
        index = verify_panel_metrics(panel, menus[case_id])
        losses = compare_losses(index, retained["pair_choices"])
        difference = losses["pair_losses_km"][ARMS[1]] - losses["pair_losses_km"][ARMS[0]]
        changed = set(retained["pair_choices"][ARMS[0]]) != set(retained["pair_choices"][ARMS[1]])
        boundary = retained["boundary_id"]
        require(row["boundary_id"] == boundary and row["pair_changed"] is changed
                and close(row["paired_loss_difference_km"], difference)
                and close(row["panel_mean_interaction_km"], losses["panel_mean_interaction_km"])
                and row["candidate_interactions_km"] == {candidate: item[INTERACTION] for candidate, item in index.items()}
                and row["routing"] == choice["routes"], f"Panel scores or route copies differ for {case_id}")
        expected_baselines = {"cross_wind": losses["cross_wind_random_loss_km"], "any_pair": losses["any_pair_random_loss_km"],
                              "oracle": losses["oracle_loss_km"], "cross_wind_oracle": losses["cross_wind_oracle_loss_km"]}
        expected_report = {**row["baseline_loss_km"], "oracle": row["oracle"]["loss_km"],
                           "cross_wind_oracle": row["cross_wind_oracle"]["loss_km"]}
        require(all(close(value, expected_report[key]) for key, value in expected_baselines.items()),
                f"Random or oracle baselines differ for {case_id}")
        baseline_losses.append(expected_baselines)
        differences[boundary].append(difference)
        pair_changes += changed
        if route["escalate"]:
            routed_differences.append(difference)
        else:
            require(difference == 0 and not changed, "Nontrigger profiles must tie exactly")

        def claim_rows(turn):
            return [{"candidate_id": item["candidate_id"], "frame_id": item["frame_id"], "band": item["band"],
                     "expected_value": "intersects" if item["verified_intersects"] else "separate",
                     "value": turn["answer"]["intersections"][item["candidate_id"]]["value"]} for item in choice["routes"]]

        def collect(label, claimed, recorded):
            require(claimed == recorded, f"Unexpected claim scoring inputs for {case_id} {label}")
            claims[label].extend((item["expected_value"], item["value"]) for item in claimed)

        for arm in ARMS:
            summary = row["arms"][arm]
            pair = retained["pair_choices"][arm]
            winds = sorted({index[candidate]["wind"] for candidate in pair})
            require(summary["score"]["pair"] == pair and summary["score"]["wind_conditions"] == winds
                    and summary["score"]["covers_both_winds"] is (len(winds) == 2)
                    and close(summary["score"]["loss_km"], losses["pair_losses_km"][arm]),
                    f"Reported chosen pair or loss differs for {case_id} {arm}")
            arm_losses[arm].append(losses["pair_losses_km"][arm])
            cross_wind_pairs[arm] += len(winds) == 2
            collect(arm, claim_rows(choice["final"][arm]), summary["claims"])
        luna = claim_rows(choice["luna"])
        collect("luna_all", luna, row["luna_claims"])
        if route["escalate"]:
            collect("luna_routed", luna, row["luna_claims"])
            collect("astra_routed", claim_rows(choice["astra"]), row["astra_claims"])
        else:
            require(not row["astra_claims"], f"Scorer counted an unrequested Astra reply for {case_id}")
        for reason, hits in (("pixel_ambiguity", route["ambiguous_candidates"]),
                             ("luna_disagrees_with_geometry", route["luna_disagreement_candidates"])):
            if hits:
                trigger_region_counts[reason] += len(hits)
                trigger_profile_counts[reason] += 1
        retained["outcome"] = {**losses, "paired_loss_difference_km": difference, "pair_changed": changed}

    paired = exact_sign([item for values in differences.values() for item in values])
    interval = exact_stratified_interval(list(differences.values()))
    reported = result["summary"]
    reported_pair = reported["paired"]
    require(all(close(value, reported_pair[key]) for key, value in paired.items())
            and all(close(value, observed) for value, observed in zip(interval, reported_pair["bootstrap_interval_95_km"], strict=True))
            and reported_pair["bootstrap_draws"] == 65_536
            and all(close(fmean(values), reported_pair["by_boundary_mean_difference_km"][boundary])
                    for boundary, values in differences.items()), "Paired effect, sign test or bootstrap interval differs")
    require((reported["profiles"], reported["paired_decisions"], reported["routed_profiles"], reported["changed_pairs"])
            == (8, 16, usage["escalated_profiles"], pair_changes), "Incorrect score summary denominators")
    if routed_differences:
        require(all(close(value, reported["routed_profiles_paired"][key]) for key, value in exact_sign(routed_differences).items()),
                "Routed subset loss summary differs")
    all_counts = {name: geometry_counts(pairs) for name, pairs in claims.items()}
    expected = {key: fmean(row[key] for row in baseline_losses) for key in baseline_losses[0]}
    require(all(close(value, reported["expected_loss_km"][key]) for key, value in expected.items())
            and all(reported["classifications"][name] == all_counts[name] for name in ("luna_all", "luna_routed", "astra_routed"))
            and reported["trigger_candidate_counts"] == dict(trigger_region_counts)
            and reported["trigger_profile_counts"] == dict(trigger_profile_counts)
            and reported["ambiguous_regions"] == trigger_region_counts["pixel_ambiguity"], "Incorrect aggregate geometry or baseline summary")
    for arm in ARMS:
        summary = reported["by_arm"][arm]
        require(close(summary["mean_loss_km"], fmean(arm_losses[arm])) and summary["cross_wind_pairs"] == cross_wind_pairs[arm]
                and summary["final_classifications"] == all_counts[arm]
                and close(summary["estimated_standalone_cost_usd"], usage["inferred_standalone_policy_usage"][arm]["estimated_cost_usd"]),
                f"Aggregate policy scores or inferred cost differ for {arm}")
    calls = [read(path)["provider_calls"][0] for path in inventory]
    provider = reported["provider"]
    models = {call["model"] for call in calls}
    require(provider["calls"] == usage["actual_paired_study"]["provider_calls"]
            and set(provider["by_model"]) == models
            and close(provider["estimated_cost_usd"], usage["actual_paired_study"]["estimated_cost_usd"]),
            "Reported study cost differs")
    for model in models:
        items = [call for call in calls if call["model"] == model]
        value = provider["by_model"][model]
        require(value["calls"] == len(items) and close(value["estimated_cost_usd"], call_cost(items)["estimated_cost_usd"])
                and all(value[key] == sum(call["token_counts"][key] for call in items) for key in ("input_tokens", "output_tokens")),
                f"Aggregate usage differs for {model}")
    return {"mean_loss_km": {arm: fmean(values) for arm, values in arm_losses.items()}, "changed_pairs": pair_changes,
            "paired": {**paired, "bootstrap_interval_95_km": interval, "bootstrap_draws": 65_536},
            "mean_baseline_loss_km": expected, "classifications": all_counts,
            "trigger_region_counts": dict(trigger_region_counts), "trigger_profile_counts": dict(trigger_profile_counts),
            "analysis_sha256": registration["analysis_source_sha256"], "results_sha256": digest(out / "results.json")}


def offline_replay(module, arguments, *, hash_seed=0):
    """Run a read-only replay without credentials and reject network attempts."""
    source = """import sys

def deny_network(event, args):
    if event in {'socket.connect', 'socket.getaddrinfo', 'socket.gethostbyname', 'socket.gethostbyaddr'}:
        print('Offline audit blocked a network attempt: ' + event, file=sys.stderr)
        raise RuntimeError('Offline audit blocked a network attempt: ' + event)

sys.addaudithook(deny_network)
"""
    with TemporaryDirectory(prefix="mixed-panel-offline-") as temporary:
        Path(temporary, "sitecustomize.py").write_text(source, encoding="utf-8")
        environment = {key: value for key, value in os.environ.items()
                       if not key.startswith(("OPENAI_", "AZURE_OPENAI_", "ANTHROPIC_", "OPENROUTER_"))}
        environment["PYTHONPATH"] = os.pathsep.join(filter(None, (temporary, environment.get("PYTHONPATH"))))
        environment["PYTHONHASHSEED"] = str(hash_seed)
        result = subprocess.run([sys.executable, "-m", module, *map(str, arguments)], cwd=ROOT,
                                capture_output=True, text=True, env=environment, timeout=180)
    require(result.returncode == 0 and "Offline audit blocked" not in result.stderr,
            f"Offline replay failed for {module}: {result.stderr[-3000:]}")
    return result.stdout


def replay_clean_study(out, receipt_digests, profile_ids, *, regenerate=False, workers=4, hash_seed=0):
    registered = ("protocol.json", "input_manifest.json", "grid_registration.json", "grid_issue_geometry.json",
                  "frozen_choices.json", "score_registration.json")
    panels = [f"unblinded_panels/{case_id}.json" for case_id in profile_ids]
    expected = ["results.json", "REPORT.md", *panels]
    contents = {name: digest(out / name) for name in (*registered, *expected)}
    with TemporaryDirectory(prefix="mixed-panel-clean-study-") as temporary:
        clean = Path(temporary)
        for name in registered:
            shutil.copy2(out / name, clean / name)
        inputs = ("inputs", "runs") if regenerate else ("inputs", "runs", "unblinded_panels")
        for folder in inputs:
            shutil.copytree(out / folder, clean / folder)
        unwritten = expected if regenerate else ("results.json", "REPORT.md")
        require(not any((clean / name).exists() for name in unwritten), "Replay must start without generated outputs")
        messages = offline_replay("forecast_agents.mixed_panel_score", ("--out", clean, "--workers", workers),
                                  hash_seed=hash_seed)
        differing = [name for name in expected if digest(clean / name) != contents[name]]
        serialization_only = [name for name in differing if name.endswith(".json") and read(clean / name) == read(out / name)]
        changed_values = [name for name in differing if name not in serialization_only]
        require(all(digest(clean / name) == contents[name] for name in registered), "The replay changed its frozen inputs")
        require({str(path.relative_to(clean)): digest(path) for path in (clean / "runs").glob("*/api/*.json")}
                == {str(path.relative_to(out)): checksum for path, checksum in receipt_digests.items()},
                "The clean offline replay mutated or created an SDK receipt")
        require(not changed_values or regenerate, f"The offline replay from archived panels changed {changed_values}")
        details = {}
        for name in (item for item in panels if item in changed_values):
            old, new = read(out / name), read(clean / name)
            rows = list(zip(old["candidates"], new["candidates"], strict=True))
            require(all(left["candidate_id"] == right["candidate_id"] for left, right in rows),
                    f"Panel regeneration changed candidate IDs for {name}")
            details[name] = {"changed_track_hashes": sum(left["track_sha256"] != right["track_sha256"] for left, right in rows),
                             "changed_draw_hashes": sum(left["forecast_draws_sha256"] != right["forecast_draws_sha256"] for left, right in rows),
                             "max_interaction_change_km": max(abs(left[INTERACTION] - right[INTERACTION]) for left, right in rows)}
        earlier = read(out / "results.json")["summary"]["paired"]
        later = read(clean / "results.json")["summary"]["paired"]
    return {"provider_credentials_removed": True, "python_network_attempts_blocked": True,
            "provider_calls": 0, "unchanged_receipts": len(receipt_digests), "regenerated_outcome_panels": regenerate,
            "python_hash_seed": hash_seed,
            "byte_identical_outputs": [name for name in unwritten if name not in differing],
            "serialization_only_differences": serialization_only, "output_value_differences": changed_values,
            "regeneration_differences": details, "paired_contrast_identical": earlier == later,
            "result": messages.strip()}


def audit_tool_demo(folder):
    challenge = OUTPUT / "astra_clearance_challenge_v1"
    manifest = read(challenge / "protocol.json")
    cases = read(challenge / "cases.json")
    require(digest(challenge / "cases.json") == manifest["case_sha256"], "Demo case bank changed")
    case_ids = ("C06", "C02")
    cache = folder / "api"
    receipt_inventory = {path: digest(path) for path in cache.glob("*.json")}
    used_receipts, observations, all_calls = set(), {}, []

    for case_id in case_ids:
        case = cases[case_id]
        issue, = case["frames"]
        region, = case["regions"]
        image_name = f"frames/{case_id}.png"
        image_hash = digest(challenge / image_name)
        require(issue["clock_s"] == case["issue_s"] and image_hash == manifest["image_sha256"][image_name],
                f"Demo image is not the registered issue frame for {case_id}")
        geometry = independent_geometry(case, region, require_visible_outline=True)
        result = read(folder / f"{case_id}.json")
        evidence, policy = result["evidence"], result["policy"]
        view = evidence["issue_case"]
        require(view["frame_id"] == case_id and view["clock_s"] == issue["clock_s"]
                and view["camera_km"] == case["camera_km"] and view["boundary_east_km"] == case["boundary_east_km"]
                and view["regions"] == [region] and view["aircraft"] == issue["aircraft"]
                and evidence["issue_case_sha256"] == text_hash(canonical(view))
                and evidence["case_source_sha256"] == manifest["case_sha256"]
                and evidence["image_sha256"] == image_hash and evidence["image_dimensions_px"] == [1716, 1161]
                and close(evidence["pixels_per_km"], horizontal_pixels_per_km(case))
                and evidence["signed_clearance_km"] == geometry["clearance_km"]
                and evidence["image_binding"] == {"method": "frozen_manifest",
                                                  "manifest_sha256": digest(challenge / "protocol.json")},
                f"Tool evidence and frozen issue geometry differ for {case_id}")
        require(policy["id"] == "atlantic-geometry-router-v1"
                and policy["final_authority"] == "canonical_issue_time_geometry"
                and close(policy["ambiguity_threshold_native_px"], AMBIGUOUS_PX), "Unexpected tool policy")

        def verify_stage(family):
            stage = result[family]
            request_id = stage["request_id"]
            path = cache / (sha256(request_id.encode()).hexdigest() + ".json")
            receipt = audit_receipt(path, request_id, ["executor"], {"executor": MODEL[family]},
                                    {"executor": [image_hash]})
            require(stage["sdk_receipt"] == receipt and stage["sdk_receipt_sha256"] == receipt_inventory[path]
                    and not receipt["advisor_calls"] and stage["status"] == "completed" and not stage["cache_hit"],
                    f"Demo result differs from original {family} SDK receipt for {case_id}")
            require(receipt["request"]["images"][0]["detail"] == "high"
                    and receipt["request"]["prompt_sha256"] == text_hash(
                        "Using only this issue-time image, does its forecast region intersect the vertical boundary meridian?"),
                    f"Demo reader received unexpected evidence for {case_id}")
            judgment = receipt["output"]["judgment"]
            require(judgment in LABELS and stage["judgment"] == judgment
                    and stage["intersects"] is (judgment == "intersects"), "Demo judgment differs from receipt")
            used_receipts.add(path)
            return judgment, receipt["provider_calls"]

        luna, calls = verify_stage("luna")
        reasons = ["pixel_ambiguity"] if geometry["ambiguous"] else []
        if luna != geometry["value"]:
            reasons.append("luna_disagrees_with_geometry")
        if reasons:
            astra, astra_calls = verify_stage("astra")
            calls += astra_calls
            require(astra == geometry["value"], f"Escalated demo {case_id} did not confirm canonical geometry")
        else:
            require(result["astra"] == {"status": "not_requested", "intersects": None},
                    f"Astra requested on nontrigger demo {case_id}")
        final = result["final"]
        expected = geometry["value"] == "intersects"
        require(final["geometry_intersects"] is expected and final["verified_intersects"] is expected
                and final["signed_clearance_km"] == geometry["clearance_km"]
                and close(final["clearance_px"], geometry["signed_clearance_px"])
                and final["ambiguous"] is geometry["ambiguous"] and final["escalate"] is bool(reasons)
                and final["escalation_reasons"] == reasons and final["visual_intersects"] is expected
                and final["visual_status"] == ("confirmed_astra" if reasons else "confirmed_luna")
                and final["visual_abstention_reason"] is None, f"Incorrect demo route for {case_id}")
        usage = call_cost(calls)
        original_cost = {key: usage[key] for key in ("provider_calls", "known_estimated_cost_usd", "estimated_cost_usd")}
        original_cost["priced_calls"] = usage["provider_calls"] - usage["unpriced_calls"]
        require(result["provider_usage"] == {"all_receipts": original_cost, "this_invocation": original_cost},
                f"Demo provider cost does not reconcile for {case_id}")
        replay_args = ("--case-json", challenge / "cases.json", "--case-id", case_id, "--image", challenge / image_name,
                       "--manifest", challenge / "protocol.json", "--cache-dir", cache, "--cache-only")
        with TemporaryDirectory(prefix="geometry-router-audit-") as temporary:
            replay_path = Path(temporary, "replay.json")
            offline_replay("forecast_agents.geometry_router", (*replay_args, "--output", replay_path))
            replay = read(replay_path)
        # Current reports add the model configuration and identify the source
        # image hash explicitly. Validate these while preserving the live file.
        added_policy = {"readers": {family: {"model": model, "reasoning_effort": effort}
                                    for family, (model, effort) in MODEL.items()}}
        added_evidence = {"source_image_sha256": image_hash}
        require(replay["policy"] in (policy, {**policy, **added_policy})
                and replay["evidence"] in (evidence, {**evidence, **added_evidence}) and replay["final"] == final
                and all(replay[family]["cache_hit"] is True for family in (("luna", "astra") if reasons else ("luna",)))
                and replay["provider_usage"]["all_receipts"] == original_cost
                and replay["provider_usage"]["this_invocation"] == {key: 0 for key in original_cost},
                f"Offline demo replay changed {case_id} or incurred calls")
        observations[case_id] = {"geometry": geometry, "escalation_reasons": reasons,
                                 "visual_status": final["visual_status"], "cost": usage,
                                 "offline_replay_provider_calls": 0}
        all_calls.extend(calls)

    require(used_receipts == set(receipt_inventory)
            and {path: digest(path) for path in cache.glob("*.json")} == receipt_inventory,
            "Unexpected demo receipts or the offline replay mutated the receipts")
    require(observations["C06"]["escalation_reasons"] == ["pixel_ambiguity"]
            and observations["C02"]["escalation_reasons"] == [], "Demo did not exercise its registered branches")
    return {"scope": "Two existing challenge maps through the SDK CLI", "cases": observations, "cost": call_cost(all_calls)}


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT, help="study archive containing the frozen choices and scored panels")
    parser.add_argument("--tool-demo", type=Path, default=OUTPUT / "atlantic_geometry_router_v1/live",
                        help="archive containing the two SDK CLI demo cases")
    args = parser.parse_args()
    out = args.out.resolve()
    frozen, menus, inventory, observations, cost = audit_frozen_choices(out, *verify_registration(out))
    scores = audit_outcome_summary(out, frozen, menus, inventory, observations, cost)
    # A second hash seed deliberately exercises unordered JSON counter keys.
    replay = replay_clean_study(out, inventory, frozen["profile_order"], hash_seed=3)
    regeneration = replay_clean_study(out, inventory, frozen["profile_order"], regenerate=True)
    demo = audit_tool_demo(args.tool_demo.resolve())
    audit = {"status": "verified", "choice_freeze_sha256": digest(out / "frozen_choices.json"),
             "profiles": observations, "study_usage": cost, "scores": scores, "clean_offline_replay": replay,
             "offline_simulator_regeneration": regeneration,
             "sdk_cli_demo": demo,
             "scope": "Simulated study profiles and an independent two-map SDK demonstration. Provider costs are estimates from archived token counts."}
    destination = out / "audit.json"
    with TemporaryDirectory(dir=out, prefix="audit-") as temporary:
        pending = Path(temporary, "audit.json")
        pending.write_text(json.dumps(audit, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        pending.replace(destination)
    print(f"Verified {len(observations)} paired profiles and the two-case SDK demo. Audit written to {destination}")


if __name__ == "__main__":
    main()
