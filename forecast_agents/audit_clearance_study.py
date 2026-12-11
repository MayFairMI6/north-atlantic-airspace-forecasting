"""SUBSTANTIVE. Independently verify archived inputs, receipts, and clearance scores."""

import argparse
from collections import Counter
from datetime import datetime, timezone
from decimal import Decimal
from hashlib import sha256
from itertools import combinations, product
import json
from math import comb, cos, floor, isclose, isfinite, pi, radians, sqrt
from pathlib import Path
import re
from statistics import fmean, median, stdev


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs/forecast_pilot"
BOUNDARY_LAT = {"gander_shanwick": 53, "new_york_santa_maria": 36}
MODEL = {"luna": ("gpt-6-luna", "low"), "astra": ("gpt-6.2-astra", "medium")}
ARMS = {f"{family}_{dose}": (family, dose) for family, dose in product(MODEL, ("map", "clearance"))}
# Study receipt price schedule, in nanodollars per token. The two write rates
# bound the estimate if the receipt reports writes without their TTL split.
RATES = {"gpt-6-luna": (100, 10, 125, 250, 500), "gpt-6.2-astra": (8000, 400, 10000, 20000, 40000)}
ISSUE_CLOCKS = (1380, 1440, 1500)
TIE_KM = 1e-8
INTERACTION = "signed_flow_gap_turn_interaction_km"


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read(path):
    with path.open(encoding="utf-8") as stream:
        return json.load(stream)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def text_hash(value):
    return sha256(value.encode("utf-8")).hexdigest()


def close(left, right, *, tolerance=1e-10):
    return isclose(left, right, rel_tol=0, abs_tol=tolerance)


def geometry_label(region, boundary):
    """Use the closed horizontal interval of the ellipse at its center's latitude.

    The two endpoints are the global horizontal extrema. Every value between
    them has a point inside the ellipse at the center's latitude. Decimal
    arithmetic preserves exact tangency at the archive's six-decimal precision.
    The signed clearance is the distance to the nearer endpoint on that side.
    """
    meridian, center, radius = map(Decimal, (str(boundary), str(region["center_east_km"]),
                                            str(region["east_radius_km"])))
    require(all(value.is_finite() for value in (meridian, center, radius)) and radius > 0,
            "An ellipse requires finite coordinates and a positive east semiaxis")
    left, right = center - radius, center + radius
    reaches = left <= meridian <= right
    side = "east" if center > meridian else "west" if center < meridian else "on_boundary"
    clearance = left - meridian if center >= meridian else meridian - right
    return {"value": "intersects" if reaches else "separate", "clearance_km": float(clearance), "side": side}


def audit_geometry(cases, menu):
    labels = {}
    require(set(cases) == {"steady", "gusts"}, "Expected both wind sequences")
    candidates = {entry["candidate_id"]: entry for entry in menu["candidates"]}
    require(len(menu["candidates"]) == len(candidates) == 8, "Expected eight distinct candidate IDs")
    require(menu["clock"]["issue_s"] == 1500 and menu["clock"]["target_s"] == 2100,
            "Decision input differs from the fixed issue clock or horizon")
    lat_origin = BOUNDARY_LAT[menu["boundary_id"]]
    for wind, case in cases.items():
        frames = case["frames"]
        require(case["case_id"] == f"{menu['case_id']}_{wind}" and case["boundary_id"] == menu["boundary_id"]
                and case["provenance"] == "Bluebird simulation", "Case identity or provenance changed")
        require(tuple(frame["clock_s"] for frame in frames) == ISSUE_CLOCKS
                and case["issue_s"] == 1500 and case["target_s"] == 2100, "Unexpected decision frames")
        expected = {key for key, value in candidates.items() if value["wind"] == wind}
        require(len(case["regions"]) == len(expected) == 4
                and {region["region_id"] for region in case["regions"]} == expected, "Wind hull is incomplete")
        issue = frames[-1]
        aircraft = {row["aircraft_id"]: row for row in issue["aircraft"]}
        require(all(len(frame["aircraft"]) == len(aircraft) == 4
                    and {row["aircraft_id"] for row in frame["aircraft"]} == set(aircraft) for frame in frames),
                "Displayed aircraft changed within a wind sequence")
        for region in case["regions"]:
            candidate = region["region_id"]
            require(region["aircraft_id"] == candidates[candidate]["aircraft_id"], "Candidate refers to another aircraft")
            # The latest report is fixed at issue. Recover its latitude from
            # the independently archived north coordinate and spherical scale.
            north_km = aircraft[region["aircraft_id"]]["north_km"]
            latest_lat = lat_origin + north_km / 6371 * 180 / pi
            expected_east = region["radius_km"] * cos(radians(lat_origin)) / cos(radians(latest_lat))
            require(region["radius_km"] > 0 and close(expected_east, region["east_radius_km"], tolerance=2e-6),
                    f"East semiaxis does not match issue latitude for {candidate}")
            labels[candidate] = {**geometry_label(region, case["boundary_east_km"]), "frame_id": issue["frame_id"]}
    return labels


def pair(record, first, second, candidates):
    selection = [record[first], record[second]]
    require(len(set(selection)) == 2 and set(selection) <= set(candidates), "Decision pair is ineligible")
    return selection


def request_receipt(folder, request_id):
    return folder / "api" / (sha256(request_id.encode()).hexdigest() + ".json")


def model_matches(actual, requested):
    return actual == requested or bool(re.fullmatch(re.escape(requested) + r"-\d{4}-\d{2}-\d{2}", actual or ""))


def call_cost(calls):
    priced = [call for call in calls if call["estimated_cost_usd"] is not None]
    totals = sum(call["cost_nanodollars"] for call in priced) / 1_000_000_000
    return {"provider_calls": len(calls), "unpriced_calls": len(calls) - len(priced),
            "known_estimated_cost_usd": totals, "estimated_cost_usd": totals if len(priced) == len(calls) else None}


def verify_price(call):
    nano = call.get("cost_nanodollars")
    price = call["estimated_cost_usd"]
    if nano is None:
        return price is None
    if type(nano) is not int or nano < 0 or price != nano / 1e9:
        return False
    tokens = call["token_counts"]
    input_tokens, output_tokens = tokens["input_tokens"], tokens["output_tokens"]
    cached = tokens["cached_input_tokens"] or 0
    writes = tokens["cache_write_tokens"] or 0
    if (any(type(number) is not int or number < 0 for number in (input_tokens, output_tokens, cached, writes))
            or cached + writes > input_tokens or call["service_tier"] not in ("default", "standard")):
        return False
    regular_rate, cached_rate, write_min_rate, write_max_rate, output_rate = RATES[call["requested_model"]]
    base = (input_tokens - cached - writes) * regular_rate + cached * cached_rate
    input_multiple, output_multiple = (2, 1.5) if input_tokens > 272_000 else (1, 1)
    response_cost = int(output_tokens * output_rate * output_multiple)
    bounds = [(base + writes * rate) * input_multiple + response_cost for rate in (write_min_rate, write_max_rate)]
    return bounds[0] <= nano <= bounds[1]


def audit_receipt(path, request_id, roles, configurations, images_by_role):
    receipt = read(path)
    require(receipt["request_id"] == request_id and receipt["status"] == "completed", f"Incomplete receipt {path.name}")
    calls = receipt["provider_calls"]
    require([call["role"] for call in calls] == roles, f"Provider call roles or count changed for {request_id}")
    metadata = {"executor": receipt["request"], "advisor": receipt["request"].get("advisor")}
    fingerprint = text_hash(canonical({"request": receipt["request"], "runtime": receipt["runtime"], "version": 1}))
    require(receipt["request_sha256"] == fingerprint, f"Receipt input fingerprint changed for {request_id}")
    for sequence, call in enumerate(calls, 1):
        role = call["role"]
        requested, effort = configurations[role]
        spec = metadata[role]
        require(call["sequence"] == sequence and call["http_status"] == 200 and call["status"] == "completed"
                and call["response_id"] and call["openai_request_id"] and call["client_request_id"]
                and isfinite(call["elapsed_s"]) and call["elapsed_s"] >= 0, f"Invalid provider evidence for {request_id}")
        require(call["requested_model"] == spec["model"] == requested and model_matches(call["model"], requested)
                and call["reasoning_effort"] == spec["reasoning_effort"] == effort,
                f"Provider did not use specified model and reasoning effort for {request_id}")
        require(call["max_output_tokens"] == spec["max_output_tokens"]
                and call["image_count"] == len(images_by_role[role]) and call["input_images"] == spec["images"]
                and [image["sha256"] for image in spec["images"]] == images_by_role[role],
                f"Provider received different image evidence for {request_id}")
        require(verify_price(call), f"Invalid receipt pricing for {request_id}")
    total = call_cost(calls)
    usage = receipt["usage"]
    require(usage["calls"] == total["provider_calls"] and usage["unpriced_calls"] == total["unpriced_calls"]
            and receipt["estimated_cost_usd"] == total["estimated_cost_usd"]
            and receipt["known_estimated_cost_usd"] == total["known_estimated_cost_usd"],
            f"Provider usage or cost totals do not reconcile for {request_id}")
    return receipt


def provider_times(calls):
    return [datetime.fromisoformat(call["started_at"].replace("Z", "+00:00")) for call in calls]


def written_at(path):
    return datetime.fromtimestamp(path.stat().st_mtime, timezone.utc)


def audit_coverage(calls, paths, certified_begin, certified_end):
    """Reconcile physical receipt inventory, distinct calls, and local chronology."""
    for field in ("response_id", "openai_request_id", "client_request_id"):
        require(len({call[field] for call in calls}) == len(calls), f"Duplicated provider {field}")
    provider_start = min(provider_times(calls))
    require(written_at(certified_begin) <= provider_start and max(map(written_at, paths)) <= written_at(certified_end),
            "Local artifact timestamps disagree with frozen-input and receipt chronology")
    return {**call_cost(calls), "by_requested_model": {
        name: call_cost([call for call in calls if call["requested_model"] == name])
        for name in sorted({call["requested_model"] for call in calls})},
        "verified_receipts": len(paths)}


def decision_inputs(out):
    protocol = read(out / "protocol.json")
    manifest = read(out / "input_manifest.json")
    profiles = protocol["profiles"]
    require(len(profiles) == 12 and list(profiles) == protocol["profile_order"] and set(profiles) == set(manifest)
            and Counter(profile["boundary"] for profile in profiles.values()) == dict.fromkeys(BOUNDARY_LAT, 6),
            "Representative profile allocation changed")
    require(all(len({profile[field] for profile in profiles.values()}) == 12
                for field in ("simulation_seed", "schedule_seed", "start_distance_km", "speed_kt")),
            "The profile registry shares an initial condition or seed")
    require(protocol["rounds_per_profile"] == protocol["consultations_per_decision"] == 1
            and (protocol["lead_model"], protocol["lead_reasoning_effort"]) == MODEL["luna"],
            "Analyst model, rounds, or allowed consultation changed")
    require(protocol["arms"] == {arm: {"advisor_model": MODEL[family][0], "reasoning_effort": MODEL[family][1],
                                       "signed_clearance": dose == "clearance"}
                                for arm, (family, dose) in ARMS.items()}, "Decision factorial differs from protocol")
    require(set(protocol["condition_order"]) == set(profiles)
            and all(Counter(order[position] for order in protocol["condition_order"].values()) == dict.fromkeys(ARMS, 3)
                    for position in range(4)), "Decision order does not counterbalance positions")
    verify_hashes(ROOT / "forecast_agents", protocol["source_sha256"])
    labels, menus = {}, {}
    for case_id, profile in profiles.items():
        folder = out / "inputs" / case_id
        asset = manifest[case_id]
        verify_hashes(out, asset["hashes"])
        menu = read(folder / "menu.json")
        geometry = read(folder / "geometry.json")
        paths = [f"inputs/{case_id}/{wind}_{clock}.png" for wind in ("steady", "gusts") for clock in ISSUE_CLOCKS]
        require(asset["image_files"] == paths
                and set(asset["hashes"]) == set(paths + [f"inputs/{case_id}/{name}.json"
                                                        for name in ("geometry", "menu", "clearance")]),
                "Unexpected input file or image sequence")
        require(menu["case_id"] == case_id and menu["boundary_id"] == profile["boundary"]
                and menu["start_distance_km"] == profile["start_distance_km"]
                and menu["true_airspeed_kt"] == profile["speed_kt"] and menu["clock"] == protocol["clock"],
                "Issue menu differs from the registered profile")
        labels[case_id] = audit_geometry(geometry, menu)
        clearance = read(folder / "clearance.json")
        expected = [{"candidate_id": key, "frame_id": row["frame_id"], "signed_clearance_km": row["clearance_km"]}
                    for key, row in sorted(labels[case_id].items())]
        require(clearance == expected, f"Supplied decision clearance or cited frame differs for {case_id}")
        menus[case_id] = menu
    return protocol, manifest, menus, labels


def audit_proposals(folder, sealed, candidates, common_prompt, cap):
    require(read(folder / "proposals.json") == sealed and sealed["round"] == 1
            and len(sealed["receipts"]) == 2 and set(sealed["proposals"]) == {"scenario", "surveillance"},
            "Shared independent proposals absent or changed")
    paths, calls = [], []
    for role, stored in zip(("scenario", "surveillance"), sealed["receipts"], strict=True):
        request_id = f"clearance-decisions-v1:{sealed['case_id']}:proposal:{role}"
        path = request_receipt(folder, request_id)
        receipt = audit_receipt(path, request_id, ["executor"], {"executor": MODEL["luna"]}, {"executor": []})
        require(stored["request_id"] == request_id and receipt["output"] == sealed["proposals"][role]
                and digest(path) == stored["receipt_sha256"] and receipt["provider_calls"] == stored["provider_calls"]
                and receipt["elapsed_s"] == stored["elapsed_s"] and receipt["estimated_cost_usd"] == stored["estimated_cost_usd"]
                and receipt["request"]["max_output_tokens"] == cap and not receipt["advisor_calls"]
                and receipt["request"]["prompt_sha256"] == text_hash(common_prompt), "Proposal receipt does not match freeze")
        pair(receipt["output"], "first", "second", candidates)
        paths.append(path)
        calls.extend(receipt["provider_calls"])
    require(calls[0]["wire_request_sha256"] != calls[1]["wire_request_sha256"], "Proposal roles shared the same wire request")
    return paths, calls


def audit_decision_cell(folder, arm, choice, sealed, protocol, menu, labels, image_paths, image_hashes):
    request_id = f"clearance-decisions-v1:{menu['case_id']}:{arm}"
    path = request_receipt(folder, request_id)
    family, dose = ARMS[arm]
    receipt = audit_receipt(path, request_id, ["executor", "advisor", "executor"],
                            {"executor": MODEL["luna"], "advisor": MODEL[family]},
                            {"executor": [], "advisor": image_hashes})
    propositions = canonical(sealed["proposals"])
    require(choice["case_id"] == menu["case_id"] and choice["arm"] == arm and choice["round"] == 1
            and choice["request_id"] == request_id and choice["receipt_sha256"] == digest(path)
            and read(folder / "decision.json") == choice and choice["proposals_sha256"] == text_hash(propositions),
            "Frozen decision or shared proposal hash does not match")
    common = f"{protocol['goal']}\n\nProfile menu:\n{canonical(menu)}"
    menu_and_proposals = f"\n\nIndependent proposals:\n{propositions}"
    question = protocol["question"]
    analyst = common + menu_and_proposals + f"\n\nFixed consultation question:\n{question}"
    frame_ids = [Path(name).stem for name in image_paths]
    advisor = common + f"\n\nThe evidence is grouped by wind with ordered frame IDs {canonical(frame_ids)}."
    advisor += menu_and_proposals
    if dose == "clearance":
        clearance = [{"candidate_id": name, "frame_id": row["frame_id"], "signed_clearance_km": row["clearance_km"]}
                     for name, row in sorted(labels.items())]
        advisor += ("\n\nExact projected signed clearances to the displayed meridian at issue, in kilometres:\n"
                    + canonical(clearance))
    spec = receipt["request"]
    advisor_spec = spec["advisor"]
    cap = protocol["provider_call_budget"]["max_output_tokens_per_provider_call"]
    require(spec["prompt_sha256"] == text_hash(analyst) and advisor_spec["prompt_sha256"] == text_hash(advisor)
            and advisor_spec["fixed_question_sha256"] == text_hash(question)
            and advisor_spec["instructions_sha256"] == text_hash(protocol["advisor_instructions"])
            and advisor_spec["choice"] == "required" and spec["max_output_tokens"] == advisor_spec["max_output_tokens"] == cap
            and all(image["detail"] == "high" for image in advisor_spec["images"]),
            f"Receipt conditions do not match the independently reconstructed prompts for {request_id}")
    final = pair(receipt["output"], "final_first", "final_second", labels)
    provisional = pair(receipt["output"], "provisional_first", "provisional_second", labels)
    consultation, = receipt["advisor_calls"]
    args, reply = consultation["arguments"], consultation["output"]
    require(consultation["status"] == "completed" and consultation["tool_name"] == advisor_spec["tool_name"]
            and consultation["question_sent"] == question and consultation["tool_call_id"]
            and json.loads(consultation["tool_result"]) == reply
            and set(pair(args, "provisional_first", "provisional_second", labels)) == set(provisional),
            "Consultation is absent, does not match the provisional selection, or changed the fixed question")
    pair(reply, "first", "second", labels)
    require(choice["final_pair"] == final and choice["provisional_pair"] == provisional
            and choice["rationale"] == receipt["output"]["rationale"] and choice["changed_mind"] == (set(final) != set(provisional))
            and choice["consultation"] == {"arguments": args, "question_sent": question, "reply": reply,
                                          "tool_call_id": consultation["tool_call_id"]}, "Decision diverges from receipt output")
    require(set(reply["intersections"]) == set(labels) and all(
        set(row) == {"value", "frame_id"} and row["frame_id"] == labels[name]["frame_id"]
        and row["value"] in ("intersects", "separate") for name, row in reply["intersections"].items()),
        "Advisor did not classify each region with the correct issue frame")
    require(choice["provider_calls"] == 3 and choice["elapsed_s"] == receipt["elapsed_s"]
            and choice["estimated_cost_usd"] == receipt["estimated_cost_usd"], "Decision accounting diverges from receipt")
    for field in ("elapsed_s", "estimated_cost_usd"):
        parts = [stored[field] for stored in sealed["receipts"]]
        expected = None if None in [receipt[field], *parts] else receipt[field] + sum(parts) / 4
        require(choice["attributed_" + field] == expected, "Per-decision shared proposal accounting changed")
    return path, receipt["provider_calls"], [(labels[name]["value"], row["value"])
                                             for name, row in reply["intersections"].items()]


def decision_freeze(out, protocol, manifest, menus, labels):
    path = out / "frozen_choices.json"
    require(path.is_file(), "Outcome audit requires the complete decision freeze")
    frozen = read(path)
    require(frozen["protocol_sha256"] == digest(out / "protocol.json")
            and frozen["input_manifest_sha256"] == digest(out / "input_manifest.json")
            and list(frozen["profiles"]) == protocol["profile_order"], "Decision freeze misses a protocol, input, or profile")
    paths, calls, classifications = [], [], {arm: [] for arm in ARMS}
    for case_id, profile in frozen["profiles"].items():
        folder = out / "runs" / case_id
        menu = menus[case_id]
        image_paths = manifest[case_id]["image_files"]
        image_hashes = [manifest[case_id]["hashes"][name] for name in image_paths]
        proposals, choices = profile["proposals"], profile["decisions"]
        require(proposals["case_id"] == case_id and list(choices) == protocol["condition_order"][case_id]
                and set(choices) == set(ARMS), "Decision freeze lacks shared proposals or a balanced four-arm sequence")
        common_prompt = f"{protocol['goal']}\n\nProfile menu:\n{canonical(menu)}"
        cap = protocol["provider_call_budget"]["max_output_tokens_per_provider_call"]
        profile_paths, profile_calls = audit_proposals(folder / "proposals", proposals, labels[case_id], common_prompt, cap)
        for arm, choice in choices.items():
            receipt_path, arm_calls, arm_labels = audit_decision_cell(folder / arm, arm, choice, proposals, protocol,
                                                                     menu, labels[case_id], image_paths, image_hashes)
            profile_paths.append(receipt_path)
            profile_calls.extend(arm_calls)
            classifications[arm].extend(arm_labels)
        timestamps = provider_times(profile_calls)
        require(timestamps == sorted(timestamps), f"Provider dispatch sequence disagrees with registration for {case_id}")
        require(len(profile_calls) == 14 and len(profile_paths) == 6, f"Unexpected call inventory for {case_id}")
        paths.extend(profile_paths)
        calls.extend(profile_calls)
    require(set((out / "runs").glob("*/*/api/*.json")) == set(paths), "Additional or unidentified decision receipts exist")
    totals = audit_coverage(calls, paths, out / "input_manifest.json", path)
    require(totals["provider_calls"] == 168 and Counter(call["requested_model"] for call in calls)
            == {MODEL["luna"][0]: 144, MODEL["astra"][0]: 24}, "Decision provider-call budget or model split changed")
    totals.update({"profiles": 12, "decisions": 48, "input_regions": sum(map(len, labels.values())),
                   "freeze_sha256": digest(path), "classification_counts": {arm: counts(rows) for arm, rows in classifications.items()},
                   "minimum_signed_clearance_km": min(row["clearance_km"] for group in labels.values() for row in group.values()),
                   "geometry_truth": dict(Counter(row["value"] for group in labels.values() for row in group.values()))})
    return frozen, totals


def exact_sign(values):
    positive = sum(value > TIE_KM for value in values)
    negative = sum(value < -TIE_KM for value in values)
    non_ties = positive + negative
    tail = sum(comb(non_ties, seen) for seen in range(min(positive, negative) + 1))
    return {"mean_difference_km": fmean(values), "positive_profiles": positive, "negative_profiles": negative,
            "tied_profiles": len(values) - non_ties, "two_sided_exact_sign_p": min(1, 2 * tail / 2 ** non_ties)}


def counts(rows):
    totals = Counter()
    for expected, actual in rows:
        totals["true_positive" if actual == "intersects" else "false_negative"] += expected == "intersects"
        totals["true_negative" if actual == "separate" else "false_positive"] += expected == "separate"
    return {field: totals[field] for field in ("true_positive", "true_negative", "false_positive", "false_negative")}


def verify_hashes(root, items):
    for name, expected in items.items():
        require(digest(root / name) == expected, f"Frozen input bytes changed: {name}")


def challenge_bank(out, protocol):
    cases_path, keys_path = out / "cases.json", out / "keys.json"
    require(digest(cases_path) == protocol["case_sha256"] and digest(keys_path) == protocol["key_sha256"],
            "Challenge cases or keys changed after protocol freeze")
    source = OUTPUT / "oceanic_twin_cadence_v1"
    require(digest(source / "states.npz") == protocol["source_state_sha256"]
            and digest(source / "source_manifest.json") == protocol["source_manifest_sha256"]
            and digest(ROOT / "forecast_agents/visual_frames_render.py") == protocol["renderer_sha256"],
            "Challenge source archive, model manifest, or renderer differs from its preregistered bytes")
    verify_hashes(out, protocol["image_sha256"])
    cases, keys = read(cases_path), read(keys_path)
    groups = protocol["groups"]
    image_ids = [case for group in groups.values() for case in group]
    require(len(groups) == 4 and all(len(group) == 6 for group in groups.values())
            and len(image_ids) == len(set(image_ids)) == len(cases) == len(keys) == 24
            and set(image_ids) == set(cases) == set(keys), "Challenge cases are missing or repeated")
    scale = protocol["scale"]
    require(scale["png_width_px"] == 1716 and scale["png_height_px"] == 1161
            and close(scale["ambiguous_at_most_px"], 1 + sum((scale["meridian_stroke_pt"], scale["ellipse_stroke_pt"]))
                      * 132 / 144), "Challenge ambiguity criterion or renderer dimensions changed")
    labels, strata = {}, Counter()
    source_runs = set()
    for case_id, case in cases.items():
        key = keys[case_id]
        issue, = case["frames"]
        region, = case["regions"]
        require(case_id == issue["frame_id"] == case["case_id"] and case["boundary_id"] == key["boundary_id"]
                and issue["clock_s"] == case["issue_s"] == key["issue_s"] in protocol["issue_s"]
                and case["target_s"] - case["issue_s"] == protocol["horizon_s"], "Challenge source clock or ID changed")
        label = geometry_label(region, case["boundary_east_km"])
        west, east, south, north = case["camera_km"]
        x, y, a, b = (region[field] for field in ("center_east_km", "center_north_km", "east_radius_km", "radius_km"))
        require(west < x - a < x + a < east and south < y - b < y + b < north
                and west < case["boundary_east_km"] < east, "Challenge geometry extends outside the visible map")
        expected_scale = min(1716 * .891 / (east - west), 8.8 * 132 * .793 / (north - south))
        require(close(expected_scale, scale["pixels_per_km"]), "Challenge conversion from kilometres to pixels changed")
        pixels = abs(label["clearance_km"] * expected_scale)
        band = "ambiguous" if pixels <= scale["ambiguous_at_most_px"] else "near" if pixels <= 14 else "far"
        require(label["value"] == key["truth"] and label["side"] == key["center_side"]
                and label["clearance_km"] == key["clearance_km"] == key["reported_clearance_km"]
                and close(label["clearance_km"] * expected_scale, key["clearance_px"])
                and band == key["band"], f"Challenge label, band, or scalar differs for {case_id}")
        lat, lon = key["report_origin_lat_lon"]
        local_x, local_y = key["forecast_center_local_km"]
        boundary_lat = BOUNDARY_LAT[case["boundary_id"]]
        boundary_lon = {53: -30, 36: -40}[boundary_lat]
        east_scale = cos(radians(boundary_lat)) / cos(radians(lat))
        arc_km = pi * 6371 / 180
        require(close(a, b * east_scale, tolerance=2e-6)
                and close(x, (lon - boundary_lon) * arc_km * cos(radians(boundary_lat)) + local_x * east_scale,
                          tolerance=1e-6)
                and close(y, (lat - boundary_lat) * arc_km + local_y, tolerance=1e-6),
                f"Archived forecast projection disagrees with challenge case {case_id}")
        source = key["source"]
        require(source["report_seconds"] == [issue["clock_s"] - 120, issue["clock_s"] - 60, issue["clock_s"]]
                and source["calibration_seed"] == 17 and key["run"] not in source_runs,
                "Challenge report prefix, calibration seed, or source-run uniqueness changed")
        source_runs.add(key["run"])
        strata[case["boundary_id"], label["side"], label["value"], band] += 1
        labels[case_id] = {**label, "band": band}
    expected_strata = set(product(BOUNDARY_LAT, ("west", "east"), ("intersects", "separate"),
                                  ("ambiguous", "near", "far")))
    require(set(strata) == expected_strata and all(value == 1 for value in strata.values()),
            "Challenge is not balanced across boundary, side, class, and clearance band")
    for group in groups.values():
        require(Counter((labels[key]["value"], labels[key]["band"]) for key in group)
                == dict.fromkeys(product(("intersects", "separate"), ("ambiguous", "near", "far")), 1),
                "Challenge group lacks its class-by-band allocation")
    return labels


def percentile_bounds(values):
    ordered = sorted(values)

    def interpolate(probability):
        index = (len(ordered) - 1) * probability
        lower = floor(index)
        return ordered[lower] + (index - lower) * (ordered[lower + 1] - ordered[lower])

    return [interpolate(0.025), interpolate(0.975)]


def challenge_audit(out):
    protocol_path, frozen_path = out / "protocol.json", out / "frozen_responses.json"
    protocol = read(protocol_path)
    labels = challenge_bank(out, protocol)
    require(digest(out / "bank_preparation.json") == protocol["bank_preparation_sha256"], "Challenge bank freeze changed")
    frozen = read(frozen_path)
    require(set(frozen) == set(protocol["groups"]) and protocol["request_count_ceiling"] == 16,
            "Challenge response freeze is incomplete")
    require(all(Counter(rows[position] for rows in protocol["request_order"].values()) == dict.fromkeys(ARMS, 1)
                for position in range(4)), "Challenge request order is not counterbalanced")
    paths, calls = [], []
    judgments, durations, expenses = ({arm: {} for arm in ARMS}, {arm: [] for arm in ARMS}, {arm: [] for arm in ARMS})
    for group, case_ids in protocol["groups"].items():
        require(set(frozen[group]) == set(ARMS), "Challenge freeze omits a condition")
        image_files = [f"frames/{case_id}.png" for case_id in case_ids]
        images = [protocol["image_sha256"][name] for name in image_files]
        group_calls = []
        for arm in protocol["request_order"][group]:
            family, dose = ARMS[arm]
            request_id = f"astra-clearance-challenge-v1:{group}:{arm}"
            folder = out / "runs" / group / arm
            path = request_receipt(folder, request_id)
            spec = protocol["requests"][group][arm]
            receipt = audit_receipt(path, request_id, ["executor"], {"executor": MODEL[family]}, {"executor": images})
            saved, actual = frozen[group][arm], receipt["request"]
            model, effort = MODEL[family]
            condition = protocol["conditions"][arm]
            require(condition == {"model": model, "reasoning_effort": effort, "signed_clearance_supplied": dose == "clearance"}
                    and spec["request_id"] == request_id and spec["model"] == model and spec["reasoning_effort"] == effort
                    and spec["image_files"] == image_files and spec["image_detail"] == "high"
                    and all(image["detail"] == "high" for image in actual["images"])
                    and spec["max_output_tokens"] == actual["max_output_tokens"] == 4096
                    and spec["prompt_sha256"] == actual["prompt_sha256"] == text_hash(spec["prompt"])
                    and spec["instructions_sha256"] == actual["instructions_sha256"] == text_hash(protocol["instructions"]),
                    "Challenge receipt differs from registered evidence or model controls")
            base = protocol["requests"][group][f"{family}_map"]["prompt"]
            if dose == "clearance":
                scalar_lines = [f"{case_id}: {labels[case_id]['clearance_km']:+.6f} km" for case_id in case_ids]
                require(spec["prompt"].startswith(base + "\n\n") and spec["prompt"].splitlines()[-6:] == scalar_lines,
                        "Challenge treatment does not supply each verified signed clearance")
            else:
                require(base == protocol["requests"][group]["luna_map"]["prompt"] and " km" not in base,
                        "Map-only requests differ by model or contain numerical evidence")
            answer = receipt["output"]
            call, = receipt["provider_calls"]
            require(saved["labels"] == answer and set(answer) == set(case_ids) and all(type(v) is bool for v in answer.values())
                    and saved["receipt_sha256"] == digest(path) and not receipt["advisor_calls"]
                    and saved["model"] == call["model"] and saved["reasoning_effort"] == effort
                    and saved["response_id"] == call["response_id"] and saved["usage"] == receipt["usage"]
                    and saved["elapsed_s"] == receipt["elapsed_s"] and saved["estimated_cost_usd"] == receipt["estimated_cost_usd"],
                    "Challenge judgments or accounting disagree with the frozen receipt")
            judgments[arm].update(answer)
            durations[arm].append(receipt["elapsed_s"])
            expenses[arm].append(receipt["estimated_cost_usd"])
            paths.append(path)
            group_calls.append(call)
        require(provider_times(group_calls) == sorted(provider_times(group_calls)), "Challenge protocol order differs from receipts")
        calls.extend(group_calls)
    require(set((out / "runs").glob("*/*/api/*.json")) == set(paths), "Additional or unidentified challenge receipts exist")
    totals = audit_coverage(calls, paths, protocol_path, frozen_path)
    require(totals["provider_calls"] == 16 and Counter(call["requested_model"] for call in calls)
            == {MODEL["luna"][0]: 8, MODEL["astra"][0]: 8}, "Challenge call budget or model split changed")
    result_path = out / "results.json"
    require(written_at(result_path) >= written_at(frozen_path), "Challenge score predates the response freeze")
    results = read(result_path)
    by_arm, bands = audit_challenge_scores(out, protocol, labels, judgments, durations, expenses, results)
    return {**totals, "cases": 24, "judgments": 96, "classification_counts": by_arm,
            "by_band_counts": bands, "response_freeze_sha256": digest(frozen_path), "results_sha256": digest(result_path)}


def audit_challenge_scores(out, protocol, labels, judgments, durations, expenses, results):
    judgments["always_separate"] = dict.fromkeys(labels, False)
    judgments["geometry_rule"] = {key: row["value"] == "intersects" for key, row in labels.items()}
    require(judgments == results["judgments"] and results["fair_coin_expected_balanced_accuracy"] == .5,
            "Challenge score used different predictions or coin baseline")
    cases = read(out / "cases.json")
    subsets = {"all": list(labels)}
    for key, row in labels.items():
        for category in (row["band"], row["side"], cases[key]["boundary_id"]):
            subsets.setdefault(category, []).append(key)
    subset_counts, metrics = {}, {}
    for arm, predictions in judgments.items():
        subset_counts[arm] = {}
        for name, keys in subsets.items():
            subset_counts[arm][name] = challenge_metric(labels, keys, predictions, results["metrics"][arm][name])[0]
        if arm in ARMS:
            metrics[arm] = {group: challenge_metric(labels, keys, predictions, results["group_metrics"][arm][group])[1]
                            for group, keys in protocol["groups"].items()}
            resource = results["resource_use"][arm]
            require(resource["calls"] == 4 and resource["per_request_elapsed_s"] == durations[arm]
                    and resource["per_request_estimated_cost_usd"] == expenses[arm]
                    and resource["mean_elapsed_s"] == fmean(durations[arm])
                    and resource["estimated_cost_usd"] == (sum(expenses[arm]) if None not in expenses[arm] else None),
                    "Challenge cost or latency totals differ from receipts")
    contrasts = {"luna_clearance_minus_map": (0, 1), "astra_clearance_minus_map": (2, 3),
                 "astra_minus_luna_map": (0, 2), "astra_minus_luna_clearance": (1, 3),
                 "astra_minus_luna_clearance_gain": (2, 3, 1, 0)}
    sites = [[group for group, keys in protocol["groups"].items() if cases[keys[0]]["boundary_id"] == site]
             for site in BOUNDARY_LAT]
    names = tuple(ARMS)
    for contrast, positions in contrasts.items():
        for metric in ("balanced_accuracy", "sensitivity", "specificity"):
            changes = {group: sum((-1 if i % 2 == 0 else 1) * metrics[names[position]][group][metric]
                                  for i, position in enumerate(positions)) for group in protocol["groups"]}
            permutations = product(*(product(groups, repeat=len(groups)) for groups in sites))
            means = [fmean(changes[group] for block in drawing for group in block) for drawing in permutations]
            reported = results["paired"][contrast][metric]
            require(reported["bootstrap_ordered_draws"] == len(means) == 16 and close(reported["mean"], fmean(changes.values()))
                    and all(close(changes[name], reported["per_group"][name]) for name in changes)
                    and all(close(a, b) for a, b in zip(percentile_bounds(means), reported["bootstrap_percentile_95"], strict=True)),
                    "Challenge paired contrast or resampling interval differs")
    return {arm: rows["all"] for arm, rows in subset_counts.items()}, {
        arm: {band: rows[band] for band in ("ambiguous", "near", "far")} for arm, rows in subset_counts.items()}


def challenge_metric(labels, keys, predicted, reported):
    tally = counts((labels[key]["value"], "intersects" if predicted[key] else "separate") for key in keys)
    tp, tn, fp, fn = (tally[key] for key in ("true_positive", "true_negative", "false_positive", "false_negative"))
    require(reported["true_positives"] == tp and reported["true_negatives"] == tn
            and set(reported["false_positives"]) == {key for key in keys if predicted[key] and labels[key]["value"] == "separate"}
            and set(reported["misses"]) == {key for key in keys if not predicted[key] and labels[key]["value"] == "intersects"},
            "Challenge confusion counts or error IDs differ")
    rates = {}
    for metric, correct, total in (("sensitivity", tp, tp + fn), ("specificity", tn, tn + fp), ("accuracy", tp + tn, len(keys))):
        rates[metric] = correct / total
        row = reported[metric]
        # Wilson interval in count units before dividing by the adjusted total.
        z = 1.959963984540054
        adjusted = total + z * z
        center = (correct + z * z / 2) / adjusted
        half_width = z * sqrt(correct * (total - correct) / total + z * z / 4) / adjusted
        interval = [max(0, center - half_width), min(1, center + half_width)]
        require(row["correct"] == correct and row["count"] == total and row["rate"] == rates[metric],
                "Challenge sensitivity, specificity, or accuracy differs")
        require(all(close(left, right) for left, right in zip(row["wilson_95"], interval, strict=True)),
                "Challenge Wilson interval differs")
    rates["balanced_accuracy"] = (rates["sensitivity"] + rates["specificity"]) / 2
    require(close(rates["balanced_accuracy"], reported["balanced_accuracy"]), "Challenge balanced accuracy differs")
    return tally, rates


def panel_interaction(candidate):
    cells = candidate["flow_cell_horizontal_error_km"]
    require(set(cells) == {"straight_short", "straight_long", "turn_short", "turn_long"}
            and all(isfinite(value) and value >= 0 for value in cells.values()), "Unexpected panel error cells")
    straight = cells["straight_long"] - cells["straight_short"]
    turn = cells["turn_long"] - cells["turn_short"]
    interaction = turn - straight
    require(close(straight, candidate["straight_long_minus_short_km"])
            and close(turn, candidate["turn_long_minus_short_km"])
            and close(interaction, candidate[INTERACTION]), "Panel interaction has a sign or cell mismatch")
    return interaction


def panel_losses(panel, candidates, choices):
    require(len(panel["candidates"]) == 8 and {row["candidate_id"] for row in panel["candidates"]} == set(candidates),
            "Outcome panel differs from the complete issue-time menu")
    for row in panel["candidates"]:
        expected = candidates[row["candidate_id"]]
        require(all(row[key] == expected[key] for key in expected), "Panel metadata changed after the decision freeze")
    interactions = {row["candidate_id"]: panel_interaction(row) for row in panel["candidates"]}
    center = fmean(interactions.values())
    return interactions, center, {arm: abs(fmean(interactions[key] for key in choice["final_pair"]) - center)
                                  for arm, choice in choices.items()}


def contrasts(values):
    luna = values["luna_clearance"] - values["luna_map"]
    astra = values["astra_clearance"] - values["astra_map"]
    maps = values["astra_map"] - values["luna_map"]
    clearances = values["astra_clearance"] - values["luna_clearance"]
    return {"clearance_minus_map_luna": luna, "clearance_minus_map_astra": astra,
            "astra_minus_luna_map": maps, "astra_minus_luna_clearance": clearances,
            "clearance_minus_map_mean": fmean((luna, astra)), "astra_minus_luna_mean": fmean((maps, clearances)),
            "clearance_by_advisor_interaction": astra - luna}


def paired_bootstrap(groups, seed, repetitions):
    # Draw profile indices within each site, preserving each profile's four-arm
    # contrast. Independent percentile interpolation uses the sorted draws.
    import numpy as np

    rng = np.random.default_rng(seed)
    samples = np.zeros(repetitions)
    size = 0
    for values in groups:
        indices = rng.integers(0, len(values), size=(repetitions, len(values)))
        samples += np.asarray(values)[indices].sum(axis=1)
        size += len(values)
    return percentile_bounds(samples / size)


def compare_paired(reported, groups, plan, mean_key):
    values = [value for items in groups for value in items]
    actual = exact_sign(values)
    mean = actual.pop("mean_difference_km")
    require(close(mean, reported[mean_key]) and reported["n_profiles"] == len(values)
            and close(stdev(values), reported["profile_sd"])
            and all(close(value, reported[field]) for field, value in actual.items()),
            "Paired estimate, sign direction, tie count, or exact sign test differs")
    interval = paired_bootstrap(groups, plan["bootstrap_seed"], plan["bootstrap_reps"])
    require(all(close(left, right) for left, right in zip(interval, reported["bootstrap_percentile_95"], strict=True)),
            "Paired bootstrap interval differs")


def decision_outcomes(out, protocol, menus, labels, frozen, verified):
    seal = out / "frozen_choices.json"
    require(verified["freeze_sha256"] == digest(seal) and verified["decisions"] == 48,
            "Completed receipt-matched freeze required before accessing any outcome")
    path = out / "results.json"
    require(written_at(path) >= written_at(seal), "Decision results predate the freeze")
    results = read(path)
    plan = read(out / "scoring_plan.json")
    require(plan["score_source_sha256"] == digest(ROOT / "forecast_agents/clearance_decisions_score.py")
            and written_at(out / "scoring_plan.json") <= written_at(seal) and results["freeze_sha256"] == verified["freeze_sha256"],
            "Scoring plan or results do not match the decision seal")
    reported_rows = results["profiles"]
    require([row["case_id"] for row in reported_rows] == protocol["profile_order"], "Results are missing a profile")
    records, panel_hashes = {}, {}
    require({panel.stem for panel in (out / "panels").glob("*.json")} == set(frozen["profiles"]),
            "Unexpected or missing outcome panels")
    for row in reported_rows:
        case_id = row["case_id"]
        panel = out / "panels" / f"{case_id}.json"
        panel_hashes[case_id] = digest(panel)
        require(panel_hashes[case_id] == row["panel_sha256"] and written_at(panel) >= written_at(seal),
                "Panel changed or its local timestamp predates the decision seal")
        choices = frozen["profiles"][case_id]
        records[case_id] = check_profile_outcomes(read(panel), row, choices, protocol["profiles"][case_id],
                                                 menus[case_id], labels[case_id])
    for arm in ARMS:
        outcome_losses = [records[case_id]["losses"][arm] for case_id in records]
        scores = results["summary"]["by_arm"][arm]
        decision_resources = [choice["decisions"][arm] for choice in frozen["profiles"].values()]
        correctness = verified["classification_counts"][arm]
        classifications = scores["classifications"]
        require(scores["decisions"] == len(outcome_losses) == 12 and close(scores["mean_loss_km"], fmean(outcome_losses))
                and close(scores["profile_loss_sd_km"], stdev(outcome_losses))
                and scores["direct_provider_calls"] == sum(row["provider_calls"] for row in decision_resources) == 36
                and close(scores["median_workflow_elapsed_s"], median(row["elapsed_s"] for row in decision_resources))
                and close(scores["mean_workflow_elapsed_s"], fmean(row["elapsed_s"] for row in decision_resources))
                and close(scores["mean_attributed_elapsed_s"], fmean(row["attributed_elapsed_s"] for row in decision_resources))
                and close(scores["mean_attributed_cost_usd"], fmean(row["attributed_estimated_cost_usd"] for row in decision_resources))
                and classifications["true_crossings"] == correctness["true_positive"]
                and classifications["true_separations"] == correctness["true_negative"]
                and classifications["false_crossings"] == correctness["false_positive"]
                and classifications["misses"] == correctness["false_negative"], "Arm score, classification, latency, or cost differs")
    for family, computation, mean_key in (("paired_loss_effects", "loss_effects", "mean_difference_km"),
                                          ("paired_claim_accuracy_effects", "claim_effects", "mean_difference")):
        for name, contrast in results["summary"][family].items():
            by_site = {site: [record[computation][name] for case, record in records.items()
                              if protocol["profiles"][case]["boundary"] == site] for site in BOUNDARY_LAT}
            compare_paired(contrast["overall"], list(by_site.values()), plan, mean_key)
            for site, values in by_site.items():
                compare_paired(contrast["by_boundary"][site], [values], plan, mean_key)
    summary = results["summary"]
    provider = summary["provider"]
    comparators = summary["comparators"]
    require(all(close(comparators[key], fmean(row[field] for row in reported_rows)) for key, field in (
        ("mean_cross_wind_random_loss_km", "cross_wind_random_loss_km"),
        ("mean_any_random_loss_km", "any_pair_random_loss_km"),
    )) and close(comparators["mean_best_pair_loss_km"], fmean(row["oracle"]["loss_km"] for row in reported_rows))
            and close(comparators["mean_best_cross_wind_pair_loss_km"],
                      fmean(row["cross_wind_oracle"]["loss_km"] for row in reported_rows)), "Aggregate comparator differs")
    require(summary["profiles"] == 12 and summary["decisions"] == 48
            and provider["total_calls"] == verified["provider_calls"] == 168
            and provider["direct_decision_calls"] == 144 and provider["shared_proposal_calls"] == 24
            and close(provider["estimated_cost_usd"], verified["estimated_cost_usd"]), "Total score accounting differs from receipts")
    return {"scored_profiles": len(records), "scored_candidate_interactions": 8 * len(records),
            "scored_pair_choices": 4 * len(records), "panels_created_after_freeze_locally": True,
            "panel_sha256": panel_hashes, "results_sha256": digest(path), "scoring_plan_sha256": digest(out / "scoring_plan.json"),
            "mean_loss_km_by_arm": {arm: values["mean_loss_km"] for arm, values in summary["by_arm"].items()},
            "paired_loss_effects": {name: value["overall"] for name, value in summary["paired_loss_effects"].items()}}


def check_profile_outcomes(panel, row, choices, spec, menu, labels):
    case_id = menu["case_id"]
    require(panel["case_id"] == row["case_id"] == case_id and panel["profile"] == spec
            and row["boundary_id"] == spec["boundary"] and panel["provenance"]["positions_are_simulated"]
            and panel["provenance"]["clock_offsets_are_from_recorded_development_histories"], "Outcome provenance changed")
    timing_pairs = panel["report_schedules"]["pairs"]
    require(len(timing_pairs) == 8 and len({pair["pair_id"] for pair in timing_pairs}) == 8
            and all(len(pair[gap]["report_seconds"]) == 3 and pair[gap]["report_seconds"][-1] == 1500
                    for pair in timing_pairs for gap in ("short", "long")), "Outcome timing-panel design changed")
    candidates = {entry["candidate_id"]: entry for entry in menu["candidates"]}
    interactions, center, losses = panel_losses(panel, candidates, choices["decisions"])
    require(set(row["candidate_interactions_km"]) == set(interactions)
            and all(close(value, row["candidate_interactions_km"][name]) for name, value in interactions.items())
            and close(row["panel_mean_interaction_km"], center), "Reported final interaction or panel mean differs")

    def pair_mean(pair):
        return fmean(interactions[candidate] for candidate in pair)

    any_pair, cross_wind = [], []
    for selection in combinations(candidates, 2):
        loss = abs(pair_mean(selection) - center)
        any_pair.append(loss)
        if len({candidates[candidate]["wind"] for candidate in selection}) == 2:
            cross_wind.append(loss)
    require(len(any_pair) == 28 and len(cross_wind) == 16
            and close(row["any_pair_random_loss_km"], fmean(any_pair))
            and close(row["cross_wind_random_loss_km"], fmean(cross_wind))
            and close(row["oracle"]["loss_km"], min(any_pair))
            and close(row["cross_wind_oracle"]["loss_km"], min(cross_wind)), "Random or best-pair comparator differs")
    accuracy = {}
    for arm, scored in row["decisions"].items():
        frozen = choices["decisions"][arm]
        advice = frozen["consultation"]["reply"]
        selections = {"final_score": frozen["final_pair"], "provisional_score": frozen["provisional_pair"],
                      "advisor_pair_score": [advice["first"], advice["second"]]}
        for key, selection in selections.items():
            check = scored[key]
            raw_mean = pair_mean(selection)
            winds = {candidates[name]["wind"] for name in selection}
            require(check["pair"] == selection and close(check["pair_mean_km"], raw_mean)
                    and close(check["loss_km"], abs(raw_mean - center)) and check["wind_conditions"] == sorted(winds)
                    and check["covers_both_winds"] == (len(winds) == 2), "Selection score or wind coverage differs")
        claims = {claim["candidate_id"]: claim for claim in scored["claims"]}
        require(len(scored["claims"]) == 8 and set(claims) == set(labels)
                and all(claims[key]["expected_value"] == label["value"] and claims[key]["signed_clearance_km"] == label["clearance_km"]
                        and claims[key]["frame_id"] == label["frame_id"] and claims[key]["value"] == advice["intersections"][key]["value"]
                        and claims[key]["supported"] == (label["value"] == advice["intersections"][key]["value"])
                        for key, label in labels.items()), "Reported classifications differ from receipt or geometry")
        accuracy[arm] = sum(claim["supported"] for claim in claims.values()) / len(claims)
    loss_effects, claim_effects = contrasts(losses), contrasts(accuracy)
    require(all(close(value, row["paired_loss_effects_km"][key]) for key, value in loss_effects.items())
            and all(close(value, row["paired_claim_accuracy_effects"][key]) for key, value in claim_effects.items()),
            "Profile-level factorial contrast differs")
    return {"losses": losses, "loss_effects": loss_effects, "claim_effects": claim_effects}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--decisions", type=Path, default=OUTPUT / "astra_clearance_decisions_v1")
    parser.add_argument("--challenge", type=Path, default=OUTPUT / "astra_clearance_challenge_v1")
    parser.add_argument("--freeze-only", action="store_true", help="Reconcile frozen decisions without opening any panel")
    options = parser.parse_args()
    setup = decision_inputs(options.decisions)
    frozen, audited = decision_freeze(options.decisions, *setup)
    if options.freeze_only:
        print(json.dumps(audited, indent=2, allow_nan=False))
        return
    protocol, _, menus, labels = setup
    decision_results = decision_outcomes(options.decisions, protocol, menus, labels, frozen, audited)
    challenge_results = challenge_audit(options.challenge)
    report = {
        "status": "passed", "challenge": challenge_results, "decisions": {**audited, **decision_results},
        "combined_provider_calls": challenge_results["provider_calls"] + audited["provider_calls"],
        "combined_unpriced_calls": challenge_results["unpriced_calls"] + audited["unpriced_calls"],
        "combined_known_estimated_cost_usd": challenge_results["known_estimated_cost_usd"] + audited["known_estimated_cost_usd"],
        "scope": "Offline recomputation from frozen geometry, provider receipts, and archived panel error-cell means. "
                 "Chronology evidence combines receipt times and local file timestamps. "
                 "Panel simulation trajectories and provider billing statements were outside this audit.",
    }
    path = options.decisions / "audit.json"
    serialized = json.dumps(report, indent=2, allow_nan=False) + "\n"
    if path.exists():
        require(path.read_text() == serialized, "Existing audit differs from independent replay")
    else:
        temporary = path.with_suffix(".json.tmp")
        temporary.write_text(serialized)
        temporary.replace(path)
    print(f"Verified {challenge_results['judgments']} challenge judgments and {audited['decisions']} frozen decisions: {path}")


if __name__ == "__main__":
    main()
