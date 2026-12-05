"""SUBSTANTIVE. Score the Stage 2 pairs and exact wind-stratified comparator."""

from collections import Counter
from itertools import product
from math import comb, isfinite
from statistics import fmean

from . import visual_decisions_lab as lab
from . import visual_frames as replay


POLICIES = ("mandatory", "adaptive")
MODALITIES = ("ordered_maps", "numeric")
ARMS = tuple(product(POLICIES, MODALITIES))
TIE_TOLERANCE_KM = 1e-8


def compare_claim(claim, cases):
    """Recompute a cited geometric claim directly from the public replay marks."""
    feature, candidate, cited = claim["feature"], claim["candidate_id"], claim["frame_id"]
    frame_matches = [
        (case, frame)
        for case in cases.values()
        for frame in case["frames"]
        if frame["frame_id"] == cited
    ]
    expected = None
    if len(frame_matches) == 1:
        case, cited_frame = frame_matches[0]
        region = next((item for item in case["regions"] if item["region_id"] == candidate), None)
        if region is not None:
            positions = {
                frame["frame_id"]: next(item["east_km"] for item in frame["aircraft"]
                                        if item["aircraft_id"] == region["aircraft_id"])
                for frame in case["frames"]
            }
            boundary = case["boundary_east_km"]
            if feature == "boundary_side":
                expected = replay.boundary_side(positions[cited], boundary)
            elif feature == "forecast_intersection" and cited_frame["clock_s"] == case["issue_s"]:
                expected = "intersects" if replay.intersects_boundary(region, boundary) else "separate"
            elif feature == "distance_trend":
                # Trend uses all supplied frames through the cited clock.
                ordered = [positions[frame["frame_id"]] for frame in case["frames"]
                           if frame["clock_s"] <= cited_frame["clock_s"]]
                expected = replay.boundary_motion(ordered, boundary)
    return {**claim, "expected_value": expected, "supported": expected == claim["value"]}


def score_pair(pair, index, panel_mean):
    if len(pair) != 2 or len(set(pair)) != 2 or any(candidate not in index for candidate in pair):
        raise ValueError("Each selected pair must contain two different eligible candidates")
    pair_mean = fmean(index[candidate][lab.INTERACTION] for candidate in pair)
    winds = sorted({index[candidate]["wind"] for candidate in pair})
    return {
        "pair": list(pair), "pair_mean_km": pair_mean, "loss_km": abs(pair_mean - panel_mean),
        "wind_conditions": winds, "covers_both_winds": len(winds) == 2,
    }


def _summarize_differences(values):
    positive = sum(value > TIE_TOLERANCE_KM for value in values)
    negative = sum(value < -TIE_TOLERANCE_KM for value in values)
    non_ties = positive + negative
    # The null has two equiprobable signs conditional on a nonzero difference.
    p_value = min(1.0, 2 * sum(comb(non_ties, k) for k in range(min(positive, negative) + 1)) / 2**non_ties)
    return {
        "mean_difference_km": fmean(values), "positive_profiles": positive, "negative_profiles": negative,
        "tied_profiles": len(values) - non_ties, "two_sided_exact_sign_p": p_value,
    }


def score_profile(panel, decisions, claims_cases):
    index = {item["candidate_id"]: item for item in panel["candidates"]}
    strata = [[candidate for candidate, item in index.items() if item["wind"] == wind]
              for wind in ("steady", "gusts")]
    if len(panel["candidates"]) != 8 or len(index) != 8 or [len(stratum) for stratum in strata] != [4, 4]:
        raise ValueError("The panel requires four distinct candidates in each wind stratum")
    if not all(isfinite(item[lab.INTERACTION]) for item in index.values()):
        raise ValueError("Interactions must be finite")
    panel_mean = fmean(item[lab.INTERACTION] for item in index.values())
    baseline_pairs = [score_pair(pair, index, panel_mean) for pair in product(*strata)]
    baseline_loss = fmean(item["loss_km"] for item in baseline_pairs)
    results = []
    for decision in decisions:
        selection = score_pair(decision["final_pair"], index, panel_mean)
        specialist = decision["consultation"]
        results.append({
            **decision,
            "final_score": selection,
            "provisional_score": score_pair(decision["provisional_pair"], index, panel_mean),
            "difference_from_expected_baseline_loss_km": selection["loss_km"] - baseline_loss,
            "fraction_stratified_pairs_at_least_as_accurate": sum(
                row["loss_km"] <= selection["loss_km"] + TIE_TOLERANCE_KM for row in baseline_pairs
            ) / len(baseline_pairs),
            "specialist_geometry_checks": [compare_claim(claim, claims_cases)
                                            for claim in specialist["reply"]["claims"]] if specialist else [],
        })
    losses = {
        f"{policy}_{modality}": fmean(row["final_score"]["loss_km"] for row in results
                                      if (row["policy"], row["modality"]) == (policy, modality))
        for policy, modality in ARMS
    }
    mm, mn, am, an = (losses[f"{policy}_{modality}"] for policy, modality in ARMS)
    effects = {
        "adaptive_minus_mandatory_km": ((am - mm) + (an - mn)) / 2,
        "ordered_maps_minus_numeric_km": ((mm - mn) + (am - an)) / 2,
        "policy_by_modality_difference_km": (am - an) - (mm - mn),
        "adaptive_minus_mandatory_maps_km": am - mm,
        "adaptive_minus_mandatory_numeric_km": an - mn,
        "ordered_maps_minus_numeric_mandatory_km": mm - mn,
        "ordered_maps_minus_numeric_adaptive_km": am - an,
    }
    return {
        "case_id": panel["case_id"], "boundary_id": panel["profile"]["boundary"],
        "panel_mean_interaction_km": panel_mean, "candidate_interactions_km": {
            candidate: item[lab.INTERACTION] for candidate, item in index.items()
        },
        "stratified_random_baseline": {
            "expected_loss_km": baseline_loss, "enumerated_pairs": baseline_pairs,
            "minimum_loss_km": min(row["loss_km"] for row in baseline_pairs),
            "maximum_loss_km": max(row["loss_km"] for row in baseline_pairs),
        },
        "decisions": results, "mean_loss_km_by_condition": losses, "paired_differences_km": effects,
    }


def _summarize_by_condition(profiles):
    rows = [row for profile in profiles for row in profile["decisions"]]
    conditions = {}
    for policy, modality in ARMS:
        subset = [row for row in rows if (row["policy"], row["modality"]) == (policy, modality)]
        counts = Counter(tuple(row["final_score"]["wind_conditions"]) for row in subset)
        claims = [claim for row in subset for claim in row["specialist_geometry_checks"]]
        costs = [row["attributed_estimated_cost_usd"] for row in subset]
        times = [row["attributed_elapsed_s"] for row in subset]
        conditions[f"{policy}_{modality}"] = {
            "decisions": len(subset),
            "mean_loss_km": fmean(row["final_score"]["loss_km"] for row in subset),
            "mean_difference_from_expected_baseline_loss_km": fmean(
                row["difference_from_expected_baseline_loss_km"] for row in subset),
            "pairs_with_both_winds": counts[("gusts", "steady")],
            "pairs_with_only_steady": counts[("steady",)], "pairs_with_only_gusts": counts[("gusts",)],
            "decisions_with_consultation": sum(row["consultation"] is not None for row in subset),
            "changes_of_mind": sum(row["changed_mind"] for row in subset),
            "mean_final_minus_provisional_loss_km": fmean(
                row["final_score"]["loss_km"] - row["provisional_score"]["loss_km"] for row in subset),
            "specialist_geometry_claims": len(claims), "grounded_specialist_geometry_claims": sum(
                claim["supported"] for claim in claims),
            "mean_attributed_sdk_elapsed_s": fmean(times) if all(x is not None for x in times) else None,
            "mean_estimated_cost_usd": fmean(costs) if all(x is not None for x in costs) else None,
            "decisions_with_unpriced_calls": sum(cost is None for cost in costs),
        }
    return conditions


def summarize(profiles):
    effects = next(iter(profiles))["paired_differences_km"]
    paired = {}
    for effect in effects:
        paired[effect] = {
            "overall": _summarize_differences([profile["paired_differences_km"][effect] for profile in profiles]),
            "by_boundary": {
                boundary: _summarize_differences([profile["paired_differences_km"][effect] for profile in profiles
                                                 if profile["boundary_id"] == boundary])
                for boundary in (lab.GANDER, lab.SANTA_MARIA)
            },
        }
    decisions = [row for profile in profiles for row in profile["decisions"]]
    shared_calls = {(row["case_id"], row["round"]): row["shared_proposal_call_count"] for row in decisions}
    return {
        "profiles": len(profiles),
        "decisions": len(decisions),
        "total_provider_calls_including_shared_proposals": sum(shared_calls.values()) + sum(
            row["cell_provider_calls"] for row in decisions),
        "total_estimated_cost_usd": sum(row["attributed_estimated_cost_usd"] for row in decisions) if all(
            row["attributed_estimated_cost_usd"] is not None for row in decisions) else None,
        "expected_stratified_random_loss_km": fmean(
            row["stratified_random_baseline"]["expected_loss_km"] for row in profiles),
        "by_condition": _summarize_by_condition(profiles),
        "paired_differences": paired,
        "analysis_unit": "Profile after averaging its two independent model proposal rounds",
        "inference": "Exploratory exact sign tests conditional on non-ties, without multiplicity correction",
        "scope": "Two fixed North Atlantic boundaries and simulated matched Bluebird panels",
    }


def report_markdown(results, specialist_model, analyst_model):
    summary = results["summary"]

    def quantity(value, precision=5, prefix=""):
        return "Unavailable" if value is None else f"{prefix}{value:.{precision}f}"

    lines = [
        "# Scenario selection using ordered aviation maps", "",
        f"The study scored {summary['decisions']} decisions on {summary['profiles']} simulated Bluebird profiles, "
        f"with two independent proposal rounds per profile. The analyst used `{analyst_model}` and all "
        f"consultations used `{specialist_model}`. Lower loss means a selected pair's mean signed gap-by-turn "
        "interaction was closer to the full eight-scenario panel mean.", "",
        f"The random comparator selects one steady and one gust scenario uniformly. Its exact expected "
        f"loss was {quantity(summary['expected_stratified_random_loss_km'])} km, averaging all 16 cross-wind "
        "pairs within each profile before pooling profiles.", "",
        "## Conditions", "",
        "| Policy | Specialist evidence | Mean loss, km | Both winds | Consulted | Changed selection | Grounded claims | Mean time, s | Mean cost, USD |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for policy, modality in ARMS:
        row = summary["by_condition"][f"{policy}_{modality}"]
        denominator = row["decisions"]
        lines.append(
            f"| {policy.title()} | {modality.replace('_', ' ').capitalize()} | {quantity(row['mean_loss_km'])} | "
            f"{row['pairs_with_both_winds']}/{denominator} | {row['decisions_with_consultation']}/{denominator} | "
            f"{row['changes_of_mind']}/{denominator} | {row['grounded_specialist_geometry_claims']}/{row['specialist_geometry_claims']} | "
            f"{quantity(row['mean_attributed_sdk_elapsed_s'], 2)} | {quantity(row['mean_estimated_cost_usd'], 6, '$')} |"
        )
    lines += [
        "",
        "Each decision includes its own recorded model time and estimated cost plus one quarter of the shared "
        "proposal time and estimated cost. These are sums of SDK turn durations. The table's coverage and "
        "consultation denominators count decisions. Grounded claims use the canonical frame geometry.", "",
        "## Paired differences by profile", "",
        "| Profile | Adaptive − mandatory, km | Ordered maps − numeric, km | Policy × modality, km | Random expected loss, km |",
        "|---|---:|---:|---:|---:|",
    ]
    for row in results["profiles"]:
        effects = row["paired_differences_km"]
        lines.append(
            f"| {row['case_id']} | {quantity(effects['adaptive_minus_mandatory_km'])} | "
            f"{quantity(effects['ordered_maps_minus_numeric_km'])} | {quantity(effects['policy_by_modality_difference_km'])} | "
            f"{quantity(row['stratified_random_baseline']['expected_loss_km'])} |"
        )
    lines += [
        "",
        "The policy and evidence differences each average over the other factor. The interaction subtracts "
        "the mandatory map-versus-numeric difference from the adaptive map-versus-numeric difference. "
        "The profile table averages both rounds before any paired comparison. Individual decisions, "
        "consultation exchanges, alternative wind coverage, boundary splits and exact sign tests are in `results.json`.",
        "",
        f"The completed study used {summary['total_provider_calls_including_shared_proposals']} provider requests. "
        f"Total estimated cost was {quantity(summary['total_estimated_cost_usd'], 6, '$')}. Findings apply to "
        "the simulated profiles and two boundaries studied.", "",
    ]
    return "\n".join(lines)
