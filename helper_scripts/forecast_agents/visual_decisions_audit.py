"""PROCEDURAL. Audit completed Stage 2 receipts and reproduce the reported arithmetic."""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from datetime import datetime
from itertools import product
from math import comb, isclose
from pathlib import Path
from statistics import mean

from . import visual_decisions as study


stage_one = study.stage_one

# Expected sizes from the two-round visual consultation study.
NUMERICAL_CHECK_TOLERANCE = 1e-11
DIRECTION_TIE_TOLERANCE = 1e-8
EXPECTED_RECEIPTS = 144
EXPECTED_PROPOSALS = 48
EXPECTED_DECISIONS = 96
DECISIONS_PER_ARM = 24
PROFILE_COUNT = 12

def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def close(actual, expected, detail):
    require(isclose(actual, expected, rel_tol=NUMERICAL_CHECK_TOLERANCE, abs_tol=NUMERICAL_CHECK_TOLERANCE), detail)


def receipt(directory, folder, reference, seen_paths):
    path = study._receipt_path(folder, reference["request_id"])
    require(path not in seen_paths, f"Duplicate reference to {path}")
    seen_paths.add(path)
    require(stage_one.digest(path) == reference["receipt_sha256"], f"Receipt hash mismatch at {path}")
    data = stage_one.read(path)
    require(data["status"] == "completed" and data["request_id"] == reference["request_id"],
            f"Unmatched receipt {path.relative_to(directory)}")
    return data


def candidate_interactions(panel):
    values = {}
    wind_groups = defaultdict(list)
    for candidate in panel["candidates"]:
        cells = candidate["flow_cell_horizontal_error_km"]
        difference = (cells["turn_long"] - cells["turn_short"]) - (cells["straight_long"] - cells["straight_short"])
        close(candidate[study.lab.INTERACTION], difference, candidate["candidate_id"])
        values[candidate["candidate_id"]] = difference
        wind_groups[candidate["wind"]].append(difference)
    require(len(values) == 8 and Counter(map(len, wind_groups.values())) == {4: 2},
            f"Unbalanced candidate panel in {panel['case_id']}")
    return values, wind_groups


def audit(directory, stage_one_directory):
    gate = study._stage_one_gate(stage_one_directory)
    protocol = study._protocol(directory, gate)
    preregistration = stage_one.read(directory / "preregistration.json")
    selections_path = directory / "frozen_selections.json"
    frozen = stage_one.read(selections_path)
    results_path = directory / "scoring" / "results.json"
    results = stage_one.read(results_path)
    require(frozen["protocol_sha256"] == stage_one.digest(directory / "protocol.json"), "Selection protocol mismatch")
    require(results["frozen_selections_sha256"] == stage_one.digest(selections_path), "Results selection mismatch")
    selections = frozen["selections"]
    require(list(selections) == preregistration["profile_order"], "Profile manifest mismatch")
    score_profiles = {profile["case_id"]: profile for profile in results["profiles"]}
    require(len(score_profiles) == len(results["profiles"]) == len(selections), "Scored profiles differ from selections")
    arm_losses, baseline_losses, profile_contrasts = defaultdict(list), [], defaultdict(list)
    consultations, changes = Counter(), Counter()
    proposal_calls, cell_calls = [], []
    delivered_claim_counts, reported_questions = Counter(), Counter()
    seen_paths = set()
    last_response_times = []
    for case_id, decisions in selections.items():
        profile = score_profiles[case_id]
        panel_path = directory / "scoring" / "panels" / f"{case_id}.json"
        panel = stage_one.read(panel_path)
        require(panel["case_id"] == case_id and panel["profile"] == preregistration["profiles"][case_id],
                f"Profile inputs differ at {case_id}")
        candidates, winds = candidate_interactions(panel)
        population_mean = mean(candidates.values())
        close(profile["panel_mean_interaction_km"], population_mean, f"{case_id} panel mean")
        baseline = mean(abs((a + b) / 2 - population_mean) for a, b in product(winds["steady"], winds["gusts"]))
        close(profile["stratified_random_baseline"]["expected_loss_km"], baseline, f"{case_id} random comparator")
        baseline_losses.append(baseline)
        profile_losses = defaultdict(list)
        for round_id in preregistration["rounds"]:
            folder = directory / "runs" / case_id / f"round_{round_id}"
            proposals = stage_one.read(folder / "proposals" / "proposals.json")
            require(len(proposals["receipts"]) == len(proposals["proposals"]) == 2, f"Unshared proposals at {folder}")
            for reference in proposals["receipts"]:
                proposal = receipt(directory, folder / "proposals", reference, seen_paths)
                role = reference["request_id"].rsplit(":", 1)[-1]
                require(proposal["output"] == proposals["proposals"][role], f"Proposal changed at {folder}")
                require(len(proposal["provider_calls"]) == 1, f"Unexpected proposal call count at {folder}")
                proposal_calls.extend(proposal["provider_calls"])
                last_response_times.append(datetime.fromisoformat(proposal["finished_at"]).timestamp())
            round_decisions = [row for row in decisions if row["round"] == round_id]
            require([[row["policy"], row["modality"]] for row in round_decisions]
                    == preregistration["condition_order"][case_id][str(round_id)], f"Condition order differs at {folder}")
            for row in round_decisions:
                policy, mode = row["policy"], row["modality"]
                arm = f"{policy}_{mode}"
                row_folder = folder / policy / mode
                cell = receipt(directory, row_folder, row, seen_paths)
                require(stage_one.read(row_folder / "decision.json") == row, f"Decision was changed at {row_folder}")
                require(row["proposals_sha256"] == study._hash_text(study._json(proposals)), f"Proposal hash at {row_folder}")
                output = cell["output"]
                pair = [output["final_first"], output["final_second"]]
                require(pair == row["final_pair"] and len(set(pair)) == 2, f"Final pair mismatch at {row_folder}")
                observations = cell["advisor_calls"]
                expected_roles = ["executor", "advisor", "executor"] if observations else ["executor"]
                require([call["role"] for call in cell["provider_calls"]] == expected_roles,
                        f"Call ordering differs at {row_folder}")
                require(policy != "mandatory" or len(observations) == 1, f"Missing mandatory consultation at {row_folder}")
                require(len(observations) <= 1 and bool(observations) == bool(row["consultation"]),
                        f"Consultation allowance differs at {row_folder}")
                if observations:
                    advisor = cell["provider_calls"][1]
                    image_hashes = protocol["public_inputs"][case_id]["image_sha256"] if mode == "ordered_maps" else []
                    require([image["sha256"] for image in advisor["input_images"]] == image_hashes,
                            f"Ordered image exposure differs at {row_folder}")
                    require(observations[0]["question_sent"] == preregistration["question"]
                            and observations[0]["output"] == row["consultation"]["reply"],
                            f"Advisor exchange differs at {row_folder}")
                    delivered_claim_counts[len(observations[0]["output"]["claims"])] += 1
                    reported_questions[observations[0]["arguments"]["question"]
                                       == preregistration["question"]] += 1
                consultations[arm] += len(observations)
                changes[arm] += set(pair) != set(row["provisional_pair"])
                loss = abs(mean(candidates[candidate] for candidate in pair) - population_mean)
                scored = next(item for item in profile["decisions"] if item["request_id"] == row["request_id"])
                close(scored["final_score"]["loss_km"], loss, f"Individual loss at {row_folder}")
                arm_losses[arm].append(loss)
                profile_losses[arm].append(loss)
                cell_calls.extend(cell["provider_calls"])
                last_response_times.append(datetime.fromisoformat(cell["finished_at"]).timestamp())
        require(panel_path.stat().st_mtime >= selections_path.stat().st_mtime > max(last_response_times),
                f"Outcome-release ordering differs at {case_id}")
        mm, mn, am, an = (mean(profile_losses[key]) for key in
                          ("mandatory_ordered_maps", "mandatory_numeric", "adaptive_ordered_maps", "adaptive_numeric"))
        for key, effect in {
            "adaptive_minus_mandatory_km": (am + an - mm - mn) / 2,
            "ordered_maps_minus_numeric_km": (mm + am - mn - an) / 2,
            "policy_by_modality_difference_km": am - an - mm + mn,
            "adaptive_minus_mandatory_maps_km": am - mm,
            "adaptive_minus_mandatory_numeric_km": an - mn,
            "ordered_maps_minus_numeric_mandatory_km": mm - mn,
            "ordered_maps_minus_numeric_adaptive_km": am - an,
        }.items():
            close(profile["paired_differences_km"][key], effect, f"{case_id} {key}")
            profile_contrasts[key].append(effect)

    all_calls = proposal_calls + cell_calls
    require(seen_paths == set((directory / "runs").glob("**/api/*.json")), "Unreferenced Stage 2 receipt(s)")
    require(len(seen_paths) == EXPECTED_RECEIPTS and len(proposal_calls) == EXPECTED_PROPOSALS and sum(map(len, arm_losses.values())) == EXPECTED_DECISIONS,
            "Stage 2 required decision count mismatch")
    for key in ("openai_request_id", "client_request_id", "response_id"):
        identifiers = {call[key] for call in all_calls}
        require(len(identifiers) == len(all_calls) and all(identifiers), f"Duplicate or missing {key}")
    summary = results["summary"]
    for arm, values in arm_losses.items():
        record = summary["by_condition"][arm]
        require(len(values) == record["decisions"] == DECISIONS_PER_ARM and consultations[arm] == record["decisions_with_consultation"]
                and changes[arm] == record["changes_of_mind"], f"Condition totals mismatch for {arm}")
        close(record["mean_loss_km"], mean(values), arm)
    for key, effects in profile_contrasts.items():
        overall = summary["paired_differences"][key]["overall"]
        close(overall["mean_difference_km"], mean(effects), key)
        wins, losses = (sum(value * sign > DIRECTION_TIE_TOLERANCE for value in effects) for sign in (1, -1))
        n = wins + losses
        expected = min(1.0, 2 * sum(comb(n, k) / 2**n for k in range(min(wins, losses) + 1)))
        require((wins, losses, PROFILE_COUNT - n) == (overall["positive_profiles"], overall["negative_profiles"], overall["tied_profiles"]),
                f"Sign counts differ for {key}")
        close(overall["two_sided_exact_sign_p"], expected, key)
    close(summary["expected_stratified_random_loss_km"], mean(baseline_losses), "Overall random baseline")
    require(summary["total_provider_calls_including_shared_proposals"] == len(all_calls), "Provider request count mismatch")
    known_cost = sum(call.get("cost_nanodollars") or 0 for call in all_calls) / 1e9
    unpriced = sum(call.get("cost_nanodollars") is None for call in all_calls)
    if unpriced:
        require(summary["total_estimated_cost_usd"] is None, "An incomplete price was recorded as a study total")
    else:
        close(summary["total_estimated_cost_usd"], known_cost, "Provider call cost sum")
    report = {
        "preregistration_sha256": stage_one.digest(directory / "preregistration.json"),
        "protocol_sha256": stage_one.digest(directory / "protocol.json"),
        "frozen_selections_sha256": stage_one.digest(selections_path),
        "results_sha256": stage_one.digest(results_path),
        "verified_profiles": len(selections), "verified_receipts": len(seen_paths),
        "unique_provider_calls": len(all_calls), "shared_proposal_calls": len(proposal_calls),
        "decision_provider_calls": len(cell_calls), "unpriced_provider_calls": unpriced,
        "known_estimated_cost_usd": known_cost,
        "advisor_claim_counts": {str(count): cases for count, cases in sorted(delivered_claim_counts.items())},
        "analyst_copied_fixed_question_verbatim": reported_questions[True],
        "analyst_question_was_replaced_by_fixed_question": reported_questions[False],
        "provider_tokens": {field: sum((call["token_counts"] or {}).get(field) or 0 for call in all_calls)
                            for field in ("input_tokens", "output_tokens", "reasoning_tokens")},
    }
    stage_one.commit(directory / "scoring" / "audit.json", report)
    return report


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--directory", default=study.OUT, type=Path)
    parser.add_argument("--stage-one-directory", default=stage_one.OUT, type=Path)
    args = parser.parse_args()
    print(audit(args.directory, args.stage_one_directory))
