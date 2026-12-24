"""SUBSTANTIVE. Compare every k=3 selection method with the best of all 56 triplets, and test agents against the rule.

This analysis reads only the sealed choices, the frozen estimator protocol and the
released Bluebird outcome panels of the fresh weighting study. It makes no model or
provider calls and does not rewrite any archived artifact. Its two questions are:

1. Hindsight gap. On each profile, how far is each method's loss from the best
   direction-weighted triplet among all 56 ways to choose three of eight cases, and
   how many of those 56 triplets beat it? The best triplet is chosen with the
   outcomes in hand, so it is a reference point, not a usable method.
2. Paired agents versus rule. Is the 0.11 m difference between the selective
   analyst (10.63 m) and the frozen statistical rule (10.52 m) distinguishable
   from zero across the 24 profiles?

Run from the study directory: ``python -m forecast_agents.selection_gaps``.
"""

import argparse
from itertools import product
import json
from math import comb, fsum
from pathlib import Path
from statistics import fmean, median
from tempfile import NamedTemporaryFile

import numpy as np

from . import budget_estimators as estimators
from . import budget_evaluation as evaluation


OUT = evaluation.OUT
DESTINATION = OUT.parent / "atlantic_selection_gaps_v1"
BUDGET = 3
TOLERANCE_M = 1e-9
# Published Table 4 values (metres, k=3, first round) checked before anything is written.
PUBLISHED_K3 = {"uniform_equal": 129.02, "frozen_rule": 10.52, "single_direction": 9.20,
                "team_direction": 9.74, "selective_equal": 88.50, "selective_direction": 10.63,
                "geometry": 8.17}
PUBLISHED_PAIRED = {"mean_difference_m": 0.11, "bootstrap_95_m": (-2.63, 3.53)}
ARMS = evaluation.ARMS
WEIGHTS = estimators.WEIGHTS


def _write(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(content)
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def rank_against(value, menu_losses):
    """One plus the number of triplets whose direction-weighted loss is strictly lower."""
    return 1 + sum(loss < value - TOLERANCE_M for loss in menu_losses)


def exact_sign_test(differences):
    """Two-sided exact binomial test on the signs of the non-tied differences."""
    lower = sum(value < -TOLERANCE_M for value in differences)
    higher = sum(value > TOLERANCE_M for value in differences)
    n = lower + higher
    if n == 0:
        return {"lower": 0, "higher": 0, "ties": len(differences), "p_two_sided": 1.0}
    tail = min(lower, higher)
    p = min(1.0, 2 * fsum(comb(n, i) for i in range(tail + 1)) / 2 ** n)
    return {"lower": lower, "higher": higher, "ties": len(differences) - n, "p_two_sided": p}


def exact_sign_flip_test(differences):
    """Exact two-sided paired permutation test of the mean difference.

    Under the null that the two methods are exchangeable within each profile, each
    profile's difference is equally likely to carry either sign. All 2^n sign
    patterns are enumerated by splitting the profiles into two halves.
    """
    values = np.asarray(differences, dtype=float)
    half = len(values) // 2

    def sums(part):
        signs = ((np.arange(2 ** len(part))[:, None] >> np.arange(len(part))) & 1) * 2 - 1
        return signs @ part

    left, right = sums(values[:half]), np.sort(sums(values[half:]))
    observed = abs(values.sum()) - 1e-12
    # Count pairs with |a + b| >= observed: b >= observed - a or b <= -observed - a.
    upper = len(right) - np.searchsorted(right, observed - left, side="left")
    lower = np.searchsorted(right, -observed - left, side="right")
    extreme = int(np.sum(upper + lower))
    return {"patterns": 2 ** len(values), "as_or_more_extreme": extreme,
            "p_two_sided": extreme / 2 ** len(values)}


def _menu_table(menu, features, outcomes):
    """Score all 56 triplets under every weighting in the frozen protocol."""
    plan = estimators.plan_budget(menu, BUDGET, features)
    scored = estimators.score_budget(plan, outcomes)
    rows = [{"selection": row["selection"],
             **{f"{weight}_m": 1_000 * row["weights"][weight]["loss_km"] for weight in WEIGHTS}}
            for row in scored["subsets"]]
    return plan, rows


def _profile(record, menu, features, outcomes):
    plan, rows = _menu_table(menu, features, outcomes)
    if len(rows) != comb(8, BUDGET):
        raise ValueError(f"{menu.case_id}: expected {comb(8, BUDGET)} triplets, found {len(rows)}")
    direction_losses = [row["direction_m"] for row in rows]
    best_index = min(range(len(rows)), key=lambda index: (direction_losses[index], rows[index]["selection"]))
    best = rows[best_index]
    any_weight = min(((row[f"{weight}_m"], weight, row["selection"]) for row in rows for weight in WEIGHTS))

    def control(selector, weight):
        indices = plan.control_indices[selector]
        losses = [rows[index][f"{weight}_m"] for index in indices]
        return {"loss_m": fmean(losses), "subsets": len(indices),
                "expected_rank": fmean(rank_against(loss, direction_losses) for loss in losses)}

    methods = {
        "uniform_equal": control("uniform", "equal"),
        "frozen_rule": control("direction_balanced", "direction"),
        "geometry": control("geometry_kmedoids", "geometry"),
    }
    for control_name, values in methods.items():
        saved = record["budgets"][str(BUDGET)]["controls"]
        selector, weight = {"uniform_equal": ("uniform", "equal"), "frozen_rule": ("direction_balanced", "direction"),
                            "geometry": ("geometry_kmedoids", "geometry")}[control_name]
        if abs(values["loss_m"] - 1_000 * saved[selector][weight]["mean_loss_km"]) > 1e-7:
            raise ValueError(f"{menu.case_id}: recomputed {control_name} differs from the study record")
    rounds = {}
    for repeat, decisions in record["budgets"][str(BUDGET)]["decisions"].items():
        rounds[repeat] = {}
        for arm, weight in product(ARMS, ("equal", "direction")):
            decision = decisions[arm]
            loss = decision["weights"][weight]["loss_m"]
            match = [row for row in rows if set(row["selection"]) == set(decision["selection"])]
            if len(match) != 1 or abs(match[0][f"{weight}_m"] - loss) > 1e-7:
                raise ValueError(f"{menu.case_id}/{arm}: frozen choice does not match the triplet table")
            rounds[repeat][f"{arm}_{weight}"] = {"selection": decision["selection"], "loss_m": loss,
                                                 "rank": rank_against(loss, direction_losses)}
    return {
        "case_id": menu.case_id, "boundary_id": menu.boundary_id, "direction_ratio": record["direction_ratio"],
        "panel_mean_m": record["panel_mean_m"],
        "best_direction_triplet": {"selection": best["selection"], "loss_m": best["direction_m"]},
        "best_triplet_any_weighting": {"selection": any_weight[2], "weighting": any_weight[1],
                                       "loss_m": any_weight[0]},
        "median_direction_triplet_loss_m": median(direction_losses),
        "controls": methods,
        "decisions": rounds,
    }


def _method_rows(profiles, repeat):
    """Per-profile loss and rank for each method in one decision round."""
    names = ["uniform_equal", "frozen_rule", "geometry"] + [f"{arm}_{weight}" for arm in ARMS
                                                             for weight in ("equal", "direction")]
    table = {}
    for name in names:
        losses, ranks = [], []
        for profile in profiles:
            if name in profile["controls"]:
                losses.append(profile["controls"][name]["loss_m"])
                ranks.append(profile["controls"][name]["expected_rank"])
            else:
                cell = profile["decisions"][repeat][name]
                losses.append(cell["loss_m"])
                ranks.append(cell["rank"])
        table[name] = {"losses": losses, "ranks": ranks}
    return table


def _summaries(profiles):
    best = [profile["best_direction_triplet"]["loss_m"] for profile in profiles]
    any_weight = [profile["best_triplet_any_weighting"]["loss_m"] for profile in profiles]
    result = {
        "profiles": len(profiles),
        "triplets_per_profile": comb(8, BUDGET),
        "mean_best_direction_triplet_m": fmean(best),
        "mean_best_triplet_any_weighting_m": fmean(any_weight),
        "mean_median_direction_triplet_m": fmean(p["median_direction_triplet_loss_m"] for p in profiles),
        "rounds": {},
    }
    for repeat in sorted(profiles[0]["decisions"]):
        table = _method_rows(profiles, repeat)
        result["rounds"][repeat] = {
            name: {"mean_loss_m": fmean(cell["losses"]),
                   "mean_gap_to_best_m": fmean(loss - floor for loss, floor in zip(cell["losses"], best, strict=True)),
                   "mean_rank_of_56": fmean(cell["ranks"]),
                   "median_rank_of_56": median(cell["ranks"]),
                   "profiles_at_best": sum(rank == 1 for rank in cell["ranks"])}
            for name, cell in table.items()
        }
    return result


def _paired(profiles, left, right, repeats):
    pairs = []
    for profile, repeat in product(profiles, repeats):
        def loss(name):
            if name in profile["controls"]:
                return profile["controls"][name]["loss_m"]
            return profile["decisions"][repeat][name]["loss_m"]
        pairs.append((profile, loss(left), loss(right)))
    summary = evaluation.paired_summary(pairs)
    differences = [row["difference_m"] for row in summary["profile_differences"]]
    absolute = sorted(abs(value) for value in differences)
    return {
        "left": left, "right": right, "rounds": list(repeats),
        "mean_left_m": summary["mean_left_m"], "mean_right_m": summary["mean_right_m"],
        "mean_difference_m": summary["mean_difference_m"],
        "median_difference_m": median(differences),
        "bootstrap_95_m": summary["bootstrap_95_m"],
        "sign_test": exact_sign_test(differences),
        "sign_flip_test": exact_sign_flip_test(differences),
        "median_absolute_profile_difference_m": median(absolute),
        "largest_absolute_profile_difference_m": absolute[-1],
        "profile_differences": summary["profile_differences"],
    }


def analyse(out=OUT):
    out = Path(out)
    result = evaluation.evaluate(out)
    features = evaluation._read(out / "estimator_protocol.json")["feature_scaling"]
    order = [row["case_id"] for row in result["profiles"]]
    menus = {case_id: estimators.load_menu(out, case_id) for case_id in order}
    profiles = [_profile(record, menus[record["case_id"]], features,
                         estimators.load_outcomes(out, menus[record["case_id"]]))
                for record in result["profiles"]]
    summary = _summaries(profiles)
    first = summary["rounds"]["1"]
    for name, published in PUBLISHED_K3.items():
        if round(first[name]["mean_loss_m"], 2) != published:
            raise ValueError(f"{name}: recomputed {first[name]['mean_loss_m']:.4f} m differs from Table 4 ({published})")
    rounds = tuple(sorted(profiles[0]["decisions"]))
    paired = {
        "round_1": {f"{left}_minus_{right}": _paired(profiles, left, right, ("1",))
                    for left, right in (("selective_direction", "frozen_rule"), ("team_direction", "frozen_rule"),
                                        ("single_direction", "frozen_rule"), ("geometry", "frozen_rule"),
                                        ("selective_direction", "geometry"))},
        "both_rounds": {f"{left}_minus_{right}": _paired(profiles, left, right, rounds)
                        for left, right in (("selective_direction", "frozen_rule"),
                                            ("team_direction", "frozen_rule"),
                                            ("single_direction", "frozen_rule"))},
    }
    primary = paired["round_1"]["selective_direction_minus_frozen_rule"]
    if (round(primary["mean_difference_m"], 2), tuple(round(v, 2) for v in primary["bootstrap_95_m"])) != (
            PUBLISHED_PAIRED["mean_difference_m"], PUBLISHED_PAIRED["bootstrap_95_m"]):
        raise ValueError("The published paired comparison did not reproduce")
    return {
        "analysis": {
            "unit": "m", "budget": BUDGET,
            "target": "Arithmetic mean of the eight signed report-gap-by-turn interactions per profile",
            "best_triplet": "Lowest direction-weighted absolute loss among all 56 triplets, chosen with outcomes in hand",
            "rank": "1 + number of the 56 direction-weighted triplets with strictly lower loss; "
                    "controls that sample several triplets report the expected rank",
            "paired_unit": "profile (rounds averaged within profile when both are used)",
            "bootstrap": {"seed": evaluation.BOOTSTRAP_SEED, "draws": evaluation.BOOTSTRAP_DRAWS,
                          "stratification": ["boundary_id", "balanced_or_asymmetric"]},
            "provider_calls": 0,
        },
        "sources": {"frozen_choices_sha256": result["frozen_choices_sha256"],
                    "outcome_manifest_sha256": result["outcome_manifest_sha256"],
                    "estimator_protocol_sha256": result["estimator_protocol_sha256"],
                    "estimator_source_sha256": result["estimator_source_sha256"],
                    "analysis_source_sha256": result["analysis_source_sha256"]},
        "summary": summary, "paired": paired, "profiles": profiles,
    }


LABELS = {"uniform_equal": "Uniform, equal", "frozen_rule": "Frozen statistical rule",
          "single_direction": "Single, direction", "team_direction": "Team, direction",
          "selective_equal": "Selective, equal", "selective_direction": "Selective, direction",
          "geometry": "Geometric representatives", "single_equal": "Single, equal", "team_equal": "Team, equal"}


def report(result):
    summary, paired = result["summary"], result["paired"]
    first = summary["rounds"]["1"]
    lines = [
        "# Selection gaps and paired comparison at three of eight cases", "",
        "Run `python -m forecast_agents.selection_gaps` from the study directory. The script reads the sealed choices "
        "and released outcome panels, checks the Table 4 values and the published paired interval, and makes no "
        "model or provider calls.", "",
        "## Best of all 56 triplets", "",
        f"For each of the {summary['profiles']} profiles I scored all {summary['triplets_per_profile']} triplets with "
        "direction weights and kept the lowest loss. That triplet is picked after seeing the outcomes, so it is a "
        "reference, not a method anyone could use. Its mean loss is "
        f"**{summary['mean_best_direction_triplet_m']:.2f} m**. Allowing any of the five weightings lowers it to "
        f"{summary['mean_best_triplet_any_weighting_m']:.2f} m. The median direction-weighted triplet averages "
        f"{summary['mean_median_direction_triplet_m']:.2f} m.", "",
        "Rank counts how many of the 56 direction-weighted triplets beat a method on a profile, plus one. "
        "For methods that sample several triplets (uniform, rule, geometry), it is the expected rank.", "",
        "| Method (first round) | Mean loss (m) | Gap to best (m) | Mean rank of 56 | Median rank | Profiles at best |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    for name in ("uniform_equal", "frozen_rule", "single_direction", "team_direction", "selective_equal",
                 "selective_direction", "geometry"):
        cell = first[name]
        lines.append(f"| {LABELS[name]} | {cell['mean_loss_m']:.2f} | {cell['mean_gap_to_best_m']:.2f} | "
                     f"{cell['mean_rank_of_56']:.1f} | {cell['median_rank_of_56']:.1f} | {cell['profiles_at_best']} |")
    if "2" in summary["rounds"]:
        second = summary["rounds"]["2"]
        lines.extend(["", "Second round (fresh specialist proposals, same map readings):", "",
                      "| Method | Mean loss (m) | Gap to best (m) | Mean rank of 56 |", "|---|---:|---:|---:|"])
        for name in ("single_direction", "team_direction", "selective_direction"):
            cell = second[name]
            lines.append(f"| {LABELS[name]} | {cell['mean_loss_m']:.2f} | {cell['mean_gap_to_best_m']:.2f} | "
                         f"{cell['mean_rank_of_56']:.1f} |")
    lines.extend(["", "## Agents versus the frozen rule", "",
                  "Each profile contributes one paired difference (left minus right, metres). The interval resamples "
                  "profiles within boundary and traffic mix (seed 1211, 10,000 draws), as in the paper. The sign test "
                  "and the exact sign-flip test enumerate all outcomes under the null that the two methods are "
                  "interchangeable within a profile.", "",
                  "| Comparison | Rounds | Mean diff. (m) | 95% interval (m) | Lower / higher | Sign test p | Sign-flip p |",
                  "|---|---|---:|---:|---:|---:|---:|"])
    for scope, label in (("round_1", "1"), ("both_rounds", "1–2")):
        for key, cell in paired[scope].items():
            low, high = cell["bootstrap_95_m"]
            lines.append(f"| {LABELS[cell['left']]} − {LABELS[cell['right']]} | {label} | "
                         f"{cell['mean_difference_m']:.2f} | {low:.2f} to {high:.2f} | "
                         f"{cell['sign_test']['lower']} / {cell['sign_test']['higher']} | "
                         f"{cell['sign_test']['p_two_sided']:.3f} | {cell['sign_flip_test']['p_two_sided']:.3f} |")
    primary = paired["round_1"]["selective_direction_minus_frozen_rule"]
    lines.extend(["", f"The selective analyst and the rule differ by {primary['mean_difference_m']:.2f} m on average, "
                  f"but single profiles differ by a median of {primary['median_absolute_profile_difference_m']:.2f} m "
                  f"(largest {primary['largest_absolute_profile_difference_m']:.2f} m) in either direction. "
                  "The data do not separate the two methods.", "",
                  "## Per profile (first round)", "",
                  "| Profile | Mix | Best (m) | Rule (m) | Selective (m) | Selective rank | Geometry (m) |",
                  "|---|---|---:|---:|---:|---:|---:|"])
    for profile in result["profiles"]:
        sel = profile["decisions"]["1"]["selective_direction"]
        lines.append(f"| {profile['case_id']} | {profile['direction_ratio']} | "
                     f"{profile['best_direction_triplet']['loss_m']:.2f} | "
                     f"{profile['controls']['frozen_rule']['loss_m']:.2f} | {sel['loss_m']:.2f} | {sel['rank']} | "
                     f"{profile['controls']['geometry']['loss_m']:.2f} |")
    lines.append("")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--destination", type=Path, default=DESTINATION)
    parser.add_argument("--check-only", action="store_true", help="Recompute and verify without writing files")
    args = parser.parse_args()
    result = analyse(args.out.resolve())
    if not args.check_only:
        _write(args.destination / "results.json", json.dumps(result, indent=2, allow_nan=False) + "\n")
        _write(args.destination / "REPORT.md", report(result))
    first = result["summary"]["rounds"]["1"]
    primary = result["paired"]["round_1"]["selective_direction_minus_frozen_rule"]
    print(json.dumps({
        "mean_best_direction_triplet_m": round(result["summary"]["mean_best_direction_triplet_m"], 4),
        "first_round": {name: {"loss_m": round(cell["mean_loss_m"], 4), "gap_m": round(cell["mean_gap_to_best_m"], 4),
                               "mean_rank": round(cell["mean_rank_of_56"], 2)}
                        for name, cell in first.items()},
        "selective_minus_rule": {"mean_m": round(primary["mean_difference_m"], 4),
                                 "bootstrap_95_m": [round(v, 4) for v in primary["bootstrap_95_m"]],
                                 "sign_test_p": round(primary["sign_test"]["p_two_sided"], 4),
                                 "sign_flip_p": round(primary["sign_flip_test"]["p_two_sided"], 4)},
    }, indent=2))


if __name__ == "__main__":
    main()
