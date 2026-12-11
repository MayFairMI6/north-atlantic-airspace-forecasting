"""SUBSTANTIVE. Score frozen signed-clearance decisions and profile-paired contrasts."""

from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from math import isfinite
from statistics import fmean, median, stdev

import numpy as np

from . import clearance_decisions as study
from . import clearance_decisions_profiles as profiles
from . import map_reading as records
from . import visual_decisions_score as frozen


BOOTSTRAP_SEED = 30241
BOOTSTRAP_REPS = 20000
BOUNDARIES = (frozen.lab.GANDER, frozen.lab.SANTA_MARIA)
BANDS_KM = (2, 10, 25)
ARM_NAMES = {
    "luna_map": "Luna low · map",
    "luna_clearance": "Luna low · map + clearance",
    "astra_map": "Astra medium · map",
    "astra_clearance": "Astra medium · map + clearance",
}


def _classify(claims):
    tally = Counter((row["expected_value"], row["value"]) for row in claims)
    true_positive = tally["intersects", "intersects"]
    false_negative = tally["intersects", "separate"]
    true_negative = tally["separate", "separate"]
    false_positive = tally["separate", "intersects"]
    positive = true_positive + false_negative
    negative = true_negative + false_positive
    return {
        "claims": len(claims), "correct": true_positive + true_negative,
        "accuracy": (true_positive + true_negative) / len(claims) if claims else None,
        "eligible_intersections": positive, "eligible_separations": negative,
        "true_crossings": true_positive, "misses": false_negative,
        "true_separations": true_negative, "false_crossings": false_positive,
        "sensitivity": true_positive / positive if positive else None,
        "specificity": true_negative / negative if negative else None,
        "always_separate_accuracy": negative / len(claims) if claims else None,
        "exact_rule_accuracy": 1.0 if claims else None,
    }


def by_clearance_band(claims):
    bands = {}
    lower = 0
    for upper in (*BANDS_KM, float("inf")):
        label = f"{lower}–<{upper} km" if isfinite(upper) else f"≥{lower} km"
        bands[label] = _classify([row for row in claims if lower <= abs(row["signed_clearance_km"]) < upper])
        lower = upper
    return bands


def _candidate_claims(reply, exact, cases):
    by_id = {row["candidate_id"]: row for row in exact}
    claims = []
    for candidate_id, claim in reply["intersections"].items():
        checked = frozen.compare_claim({**claim, "candidate_id": candidate_id, "feature": "forecast_intersection"}, cases)
        signed = by_id[candidate_id]
        expected = "intersects" if signed["signed_clearance_km"] <= 0 else "separate"
        if checked["expected_value"] != expected or checked["frame_id"] != signed["frame_id"]:
            raise ValueError("Canonical geometry and independent clearance sign disagree")
        claims.append({**checked, "signed_clearance_km": signed["signed_clearance_km"]})
    return claims


def _effects(losses):
    lm, lc, am, ac = (losses[arm] for arm in study.ARMS)
    return {
        "clearance_minus_map_mean": ((lc - lm) + (ac - am)) / 2,
        "astra_minus_luna_mean": ((am - lm) + (ac - lc)) / 2,
        "clearance_by_advisor_interaction": (ac - am) - (lc - lm),
        "clearance_minus_map_luna": lc - lm,
        "clearance_minus_map_astra": ac - am,
        "astra_minus_luna_map": am - lm,
        "astra_minus_luna_clearance": ac - lc,
    }


def _score_profile(out, case_id, choice):
    # Score release is reachable only after all four arms of all twelve
    # profiles are receipt-verified against frozen selections.
    panel_path = out / "panels" / f"{case_id}.json"
    if not panel_path.is_file():
        records.commit(panel_path, profiles.stage_two().hidden_panel(case_id))
    panel = records.read(panel_path)
    folder = out / "inputs" / case_id
    cases = records.read(folder / "geometry.json")
    exact = records.read(folder / "clearance.json")
    index = {row["candidate_id"]: row for row in panel["candidates"]}
    if len(index) != 8 or len(panel["candidates"]) != 8 or set(index) != {r["candidate_id"] for r in exact}:
        raise ValueError("Expected eight matching candidate IDs in the outcome panel")
    values = {candidate_id: row[frozen.lab.INTERACTION] for candidate_id, row in index.items()}
    if not all(isfinite(value) for value in values.values()):
        raise ValueError("Non-finite interaction")
    center = fmean(values.values())

    def pair(candidates):
        return frozen.score_pair(candidates, index, center)

    all_pairs = [pair(ids) for ids in combinations(index, 2)]
    stratified = [row for row in all_pairs if row["covers_both_winds"]]
    if len(stratified) != 16:
        raise ValueError("Expected sixteen equally likely cross-wind pairs")
    cross_loss = fmean(row["loss_km"] for row in stratified)
    all_loss = fmean(row["loss_km"] for row in all_pairs)
    oracle = min(all_pairs, key=lambda row: row["loss_km"])
    decisions = {}
    for arm, decision in choice["decisions"].items():
        reply = decision["consultation"]["reply"]
        final = pair(decision["final_pair"])
        provisional = pair(decision["provisional_pair"])
        advised = pair((reply["first"], reply["second"]))
        decisions[arm] = {
            **decision,
            "final_score": final, "provisional_score": provisional, "advisor_pair_score": advised,
            "claims": _candidate_claims(reply, exact, cases),
            "loss_minus_cross_wind_random_km": final["loss_km"] - cross_loss,
            "loss_minus_any_random_km": final["loss_km"] - all_loss,
            "loss_minus_oracle_km": final["loss_km"] - oracle["loss_km"],
            "loss_minus_provisional_km": final["loss_km"] - provisional["loss_km"],
            "adopted_advisor_pair": set(final["pair"]) == set(advised["pair"]),
        }
    return {
        "case_id": case_id, "boundary_id": panel["profile"]["boundary"],
        "panel_sha256": records.digest(panel_path),
        "panel_mean_interaction_km": center, "candidate_interactions_km": values,
        "cross_wind_random_loss_km": cross_loss, "any_pair_random_loss_km": all_loss,
        "oracle": oracle, "cross_wind_oracle": min(stratified, key=lambda row: row["loss_km"]),
        "proposal_scores": {role: pair((proposal["first"], proposal["second"])) for role, proposal in
                            choice["proposals"]["proposals"].items()},
        "proposal_calls": sum(len(item["provider_calls"]) for item in choice["proposals"]["receipts"]),
        "proposal_estimated_cost_usd": sum(item["estimated_cost_usd"] for item in choice["proposals"]["receipts"]),
        "decisions": decisions,
        "paired_loss_effects_km": _effects({arm: item["final_score"]["loss_km"]
                                            for arm, item in decisions.items()}),
        "paired_claim_accuracy_effects": _effects({arm: _classify(item["claims"])["accuracy"]
                                                    for arm, item in decisions.items()}),
    }


def _paired(groups, unit_is_km=True):
    all_values = [value for group in groups for value in group]
    if any(not group for group in groups):
        raise ValueError("Each reported boundary needs data")
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    samples = [rng.choice(group, (BOOTSTRAP_REPS, len(group))).sum(axis=1) for group in groups]
    means = np.sum(samples, axis=0) / len(all_values)
    result = frozen._summarize_differences(all_values)
    if not unit_is_km:
        result["mean_difference"] = result.pop("mean_difference_km")
    result.update({
        "n_profiles": len(all_values),
        "profile_sd": stdev(all_values),
        "bootstrap_percentile_95": np.quantile(means, [0.025, 0.975]).tolist(),
    })
    return result


def _arm(rows, arm):
    selected = [row["decisions"][arm] for row in rows]
    claims = [claim for decision in selected for claim in decision["claims"]]
    return {
        "decisions": len(selected),
        "mean_loss_km": fmean(row["final_score"]["loss_km"] for row in selected),
        "profile_loss_sd_km": stdev(row["final_score"]["loss_km"] for row in selected),
        "mean_provisional_loss_km": fmean(row["provisional_score"]["loss_km"] for row in selected),
        "mean_advisor_pair_loss_km": fmean(row["advisor_pair_score"]["loss_km"] for row in selected),
        "mean_loss_minus_provisional_km": fmean(row["loss_minus_provisional_km"] for row in selected),
        "mean_loss_minus_cross_wind_random_km": fmean(row["loss_minus_cross_wind_random_km"] for row in selected),
        "mean_loss_minus_any_random_km": fmean(row["loss_minus_any_random_km"] for row in selected),
        "mean_loss_minus_oracle_km": fmean(row["loss_minus_oracle_km"] for row in selected),
        "changed_pairs": sum(row["changed_mind"] for row in selected),
        "adopted_advisor_pairs": sum(row["adopted_advisor_pair"] for row in selected),
        "cross_wind_pairs": sum(row["final_score"]["covers_both_winds"] for row in selected),
        "completed_consultations": sum(bool(row["consultation"]) for row in selected),
        "classifications": _classify(claims),
        "classifications_by_absolute_clearance_km": by_clearance_band(claims),
        "direct_provider_calls": sum(row["provider_calls"] for row in selected),
        "direct_estimated_cost_usd": sum(row["estimated_cost_usd"] for row in selected),
        "median_workflow_elapsed_s": median(row["elapsed_s"] for row in selected),
        "mean_workflow_elapsed_s": fmean(row["elapsed_s"] for row in selected),
        "mean_attributed_elapsed_s": fmean(row["attributed_elapsed_s"] for row in selected),
        "mean_attributed_cost_usd": fmean(row["attributed_estimated_cost_usd"] for row in selected),
        "total_attributed_cost_usd": sum(row["attributed_estimated_cost_usd"] for row in selected),
    }


def _summary(rows):
    split = {boundary: [row for row in rows if row["boundary_id"] == boundary] for boundary in BOUNDARIES}
    strata = (rows, *split.values())
    by_arm = {arm: _arm(rows, arm) for arm in study.ARMS}
    counts = [len(items) for items in strata]
    if counts != [12, 6, 6]:
        raise ValueError("Expected six receipt-verified profiles per boundary")

    def contrasts(metric, unit_is_km):
        return {
            effect: {
                "overall": _paired([[row[metric][effect] for row in items] for items in split.values()], unit_is_km),
                "by_boundary": {boundary: _paired([[row[metric][effect] for row in items]], unit_is_km)
                                for boundary, items in split.items()},
            }
            for effect in rows[0][metric]
        }

    clears = [claim["signed_clearance_km"] for row in rows
              for claim in row["decisions"]["luna_map"]["claims"]]
    return {
        "profiles": len(rows), "decisions": sum(row["decisions"] for row in by_arm.values()),
        "analysis_unit": "One fixed profile, with paired four-arm outcomes",
        "bootstrap": {"resamples": BOOTSTRAP_REPS, "seed": BOOTSTRAP_SEED,
                      "stratification": "Resample whole profiles within boundary"},
        "representative_clearance_km": {"minimum": min(clears), "maximum": max(clears),
                                        "n_unique_profile_candidates": len(clears),
                                        "intersections": sum(value <= 0 for value in clears)},
        "by_arm": by_arm, "by_boundary": {
            boundary: {arm: _arm(items, arm) for arm in study.ARMS} for boundary, items in split.items()},
        "paired_loss_effects": contrasts("paired_loss_effects_km", True),
        "paired_claim_accuracy_effects": contrasts("paired_claim_accuracy_effects", False),
        "comparators": {
            "mean_cross_wind_random_loss_km": fmean(row["cross_wind_random_loss_km"] for row in rows),
            "mean_any_random_loss_km": fmean(row["any_pair_random_loss_km"] for row in rows),
            "mean_best_pair_loss_km": fmean(row["oracle"]["loss_km"] for row in rows),
            "mean_best_cross_wind_pair_loss_km": fmean(row["cross_wind_oracle"]["loss_km"] for row in rows),
            "mean_proposal_loss_km_by_role": {
                role: fmean(row["proposal_scores"][role]["loss_km"] for row in rows)
                for role in study.stage_two.ROLE_INSTRUCTIONS
            },
        },
        "provider": {
            "direct_decision_calls": sum(row["direct_provider_calls"] for row in by_arm.values()),
            "shared_proposal_calls": sum(row["proposal_calls"] for row in rows),
            "total_calls": sum(row["direct_provider_calls"] for row in by_arm.values()) +
                           sum(row["proposal_calls"] for row in rows),
            "estimated_cost_usd": sum(row["total_attributed_cost_usd"] for row in by_arm.values()),
            "shared_proposal_estimated_cost_usd": sum(row["proposal_estimated_cost_usd"] for row in rows),
        },
    }


def report(summary):
    comparators = summary["comparators"]
    clearance = summary["representative_clearance_km"]
    provider = summary["provider"]
    lines = [
        "# Signed clearance and scenario selection", "",
        "A Luna low analyst selected two of eight simulated Bluebird scenarios in 12 fixed profiles, six per boundary. "
        "Each decision followed one native SDK consultation. Advisors used Luna low or Astra medium with the same six "
        "ordered maps and two independent proposals. The clearance arms also received the signed distance from "
        "each closed forecast region to the displayed meridian.", "",
        "Loss measures the absolute difference between the selected pair's mean signed report-gap by turn interaction "
        "and the full panel mean. All 48 decisions were sealed and checked against receipts before scoring.", "",
        "| Advisor and evidence | Mean loss (km) | Loss SD (km) | Changed pair | Both winds | Correct region claims | "
        "Mean SDK workflow (s) | Mean attributed cost (USD) |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for arm, row in summary["by_arm"].items():
        c = row["classifications"]
        n = row["decisions"]
        lines.append(f"| {ARM_NAMES[arm]} | {row['mean_loss_km']:.4f} | {row['profile_loss_sd_km']:.4f} | "
                     f"{row['changed_pairs']}/{n} | {row['cross_wind_pairs']}/{n} | "
                     f"{c['correct']}/{c['claims']} | {row['mean_workflow_elapsed_s']:.2f} | "
                     f"${row['mean_attributed_cost_usd']:.5f} |")
    lines.extend([
        "",
        f"The cross-wind random baseline averaged {comparators['mean_cross_wind_random_loss_km']:.4f} km across its "
        f"16 eligible pairs per profile. Uniform selection from all 28 distinct pairs averaged "
        f"{comparators['mean_any_random_loss_km']:.4f} km. The best eligible pair after unblinding averaged "
        f"{comparators['mean_best_pair_loss_km']:.4f} km. The scenario and surveillance proposals averaged "
        f"{comparators['mean_proposal_loss_km_by_role']['scenario']:.4f} and "
        f"{comparators['mean_proposal_loss_km_by_role']['surveillance']:.4f} km, respectively.", "",
        "| Paired loss contrast | Mean (km) | Exploratory 95% bootstrap interval (km) | "
        "Lower, higher, tied profiles | Exact sign p |",
        "|---|---:|---:|---:|---:|",
    ])
    for effect, split in summary["paired_loss_effects"].items():
        row = split["overall"]
        lo, hi = row["bootstrap_percentile_95"]
        lines.append(f"| {effect.replace('_', ' ').capitalize()} | {row['mean_difference_km']:+.4f} | "
                     f"[{lo:+.4f}, {hi:+.4f}] | {row['negative_profiles']}, {row['positive_profiles']}, "
                     f"{row['tied_profiles']} | {row['two_sided_exact_sign_p']:.3f} |")
    lines.extend([
        "",
        "Inference uses the 12 paired profile differences. Intervals resample profiles within boundary. "
        "Sign tests condition on non-ties. The intervals and tests are exploratory and use no multiplicity adjustment.", "",
        f"The representative profiles contained {clearance['intersections']} intersections among "
        f"{clearance['n_unique_profile_candidates']} region geometries. Signed clearances spanned "
        f"{clearance['minimum']:+.3f} to {clearance['maximum']:+.3f} km. "
        "The results data give confusion counts and classification metrics by exact clearance band.", "",
        f"The completed run recorded {provider['total_calls']} provider calls, including "
        f"{provider['shared_proposal_calls']} independent proposals and "
        f"{provider['direct_decision_calls']} decision calls. The token-priced estimate totalled "
        f"${provider['estimated_cost_usd']:.5f}. Each arm's mean attributed cost includes a quarter of its "
        "profile's proposal costs. SDK workflow time covers each analyst–advisor–analyst sequence.", "",
        "The findings apply to these simulated issue-time decision panels and tested model and effort settings.", "",
        "[Protocol](protocol.json) · [Input manifest](input_manifest.json) · "
        "[Frozen choices](frozen_choices.json) · [Results](results.json)", "",
    ])
    return "\n".join(lines)


def score(out, workers):
    freeze_file = out / "frozen_choices.json"
    if not freeze_file.is_file():
        raise ValueError("Complete choice freeze required before scoring")
    sealed = study.freeze(out, dispatch=False, workers=workers)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        jobs = [pool.submit(_score_profile, out, case_id, row) for case_id, row in sealed["profiles"].items()]
        rows = [job.result() for job in jobs]
    result = {"freeze_sha256": records.digest(freeze_file), "profiles": rows, "summary": _summary(rows)}
    records.commit(out / "results.json", result)
    (out / "REPORT.md").write_text(report(result["summary"]))
    print(f"Scored {result['summary']['decisions']} frozen choices", flush=True)
    return result
