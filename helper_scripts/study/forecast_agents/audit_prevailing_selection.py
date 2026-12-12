"""SUBSTANTIVE: Independently replay the sealed prevailing-wind evaluation.

Rebuild controls from integer category counts and estimates from per-case
outcomes. Recompute the original regime's outcomes from the four archived
error cells. This module never imports the selection or simulation code.
"""

from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
import json
from math import fsum, isclose, isfinite
from pathlib import Path
from random import Random
from statistics import mean, quantiles


OUTPUTS = Path(__file__).resolve().parents[1] / "outputs" / "forecast_pilot"
REGIMES = ("original", "reversed", "crosswind")
SEAL_SHA256 = "76501c1e4aed1d0fa8be2e55687f3900f0b2860b2ff5a0b36f25877a02e1fb47"
ENDPOINT = "mean_endpoint_error_m"
EFFECT = "interaction_m"
CELL_NAMES = ("turn_long", "turn_short", "straight_long", "straight_short")
TOLERANCE_M = 1e-9


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def require(condition, context):
    if not condition:
        raise ValueError(context)


def compare(expected, actual, path):
    """Checks every reported field independently reconstructed by this audit."""
    if isinstance(expected, dict):
        for key, item in expected.items():
            require(key in actual, f"Missing {path}.{key}")
            compare(item, actual[key], f"{path}.{key}")
    elif isinstance(expected, list):
        require(len(expected) == len(actual), f"Length mismatch at {path}")
        for index, (left, right) in enumerate(zip(expected, actual)):
            compare(left, right, f"{path}[{index}]")
    elif isinstance(expected, float):
        require(isclose(expected, actual, rel_tol=0, abs_tol=TOLERANCE_M),
                f"Mismatch at {path}: {expected} versus {actual}")
    else:
        require(expected == actual, f"Mismatch at {path}: {expected} versus {actual}")


def from_cells(cells):
    require(cells.keys() == set(CELL_NAMES), f"Wrong four-cell design: {cells.keys()}")
    require(all(isfinite(value) and value >= 0 for value in cells.values()),
            "Invalid endpoint error")
    # All four inputs are in metres and have already been averaged over schedules.
    turn_gap = cells["turn_long"] - cells["turn_short"]
    straight_gap = cells["straight_long"] - cells["straight_short"]
    return {EFFECT: turn_gap - straight_gap, ENDPOINT: mean(cells.values())}


def archived_original(archive, issue, manifest):
    source = {}
    profiles = {}
    original_cells = {}
    require(set(issue) == set(manifest["profile_order"]), "Archived roster differs")
    for profile, regimes in issue.items():
        relative = f"unblinded_panels/{profile}.json"
        path = archive / relative
        require(digest(path) == manifest["panel_sha256"][relative], f"Hash mismatch: {relative}")
        panel = read(path)
        require(panel["case_id"] == profile and len(panel["candidates"]) == 8,
                f"Invalid original panel {profile}")
        profiles[profile] = panel["profile"]
        source[profile] = {}
        original_cells[profile] = {}
        for case in panel["candidates"]:
            case_id = case["candidate_id"]
            require(case_id not in source[profile], f"Duplicate {profile}/{case_id}")
            for regime, menu in regimes.items():
                compare({"heading_deg": case["initial_bearing_deg"],
                         "level": case["flight_level"], "wind": case["wind"]},
                        menu[case_id], f"issue case {profile}/{regime}/{case_id}")
            require(case["maneuver_confirmation"]["realized_after_issue_by_target"]
                    and case["maneuver_confirmation"]["preissue_tracks_identical"],
                    f"Original maneuver gate failure for {profile}/{case_id}")
            cells_m = {label: value * 1000
                       for label, value in case["flow_cell_horizontal_error_km"].items()}
            original_cells[profile][case_id] = cells_m
            recomputed = from_cells(cells_m)
            compare(recomputed[EFFECT], case["signed_flow_gap_turn_interaction_km"] * 1000,
                    f"archived interaction {profile}/{case_id}")
            source[profile][case_id] = recomputed
        require(source[profile].keys() == regimes["original"].keys(), f"Roster mismatch: {profile}")
    return source, profiles, original_cells


def wind_labels(menu, wind_vector):
    east, north = wind_vector
    result = {"direction": {}, "exposure": {}, "signed_exposure": {}}
    for case_id, meta in menu.items():
        heading = meta["heading_deg"]
        factor = {90: 1, 270: -1}[heading]
        along, cross = factor * east, -factor * north
        compare(float(along), meta["alongwind_mps"], f"alongwind for {case_id}")
        compare(float(cross), meta["crosswind_mps"], f"crosswind for {case_id}")
        if abs(cross) > abs(along):
            broad, signed = "cross", "right" if cross > 0 else "left"
        else:
            broad = signed = "tail" if along > 0 else "head"
        result["direction"][case_id] = heading
        result["exposure"][case_id] = broad
        result["signed_exposure"][case_id] = signed
    return result


def balance(triplets, labels):
    population = Counter(labels.values())
    losses = {}
    for picked in triplets:
        observed = Counter(labels[case_id] for case_id in picked)
        # The common squared denominator cancels in comparisons.
        losses[picked] = sum(
            (len(labels) * observed[group] - len(picked) * count) ** 2
            for group, count in population.items()
        )
    best = min(losses.values())
    return {picked for picked, error in losses.items() if error == best}


def category_weights(picked, labels):
    counts = Counter(labels[case_id] for case_id in picked)
    full = Counter(labels.values())
    fallback = counts.keys() != full.keys()
    if fallback:
        return (1 / len(picked),) * len(picked), True
    # Each selected case carries its stratum's population share divided by
    # the number of selected cases in that stratum.
    return tuple(full[labels[i]] / (len(labels) * counts[labels[i]]) for i in picked), False


def audit_panel(profile, regime, menu, choices, outcomes, meta, wind_vector):
    context = f"{profile}/{regime}"
    require(len(menu) == 8 and menu.keys() == outcomes.keys(), f"Invalid roster: {context}")
    labels = wind_labels(menu, wind_vector)
    all_triplets = set(combinations(sorted(menu), 3))
    controls = {name: balance(all_triplets, group) for name, group in labels.items()}
    controls["uniform"] = all_triplets
    methods = set(controls) | {"airspace", "surveillance", "team"}
    require(choices.keys() == methods, f"Invalid sealed methods: {context}")
    selected = {}
    for method, triplets in choices.items():
        distinct = {tuple(sorted(ids)) for ids in triplets}
        require(len(distinct) == len(triplets) and distinct <= all_triplets,
                f"Invalid sealed triplets: {context}/{method}")
        if method in controls:
            require(distinct == controls[method], f"Balancing mismatch: {context}/{method}")
        else:
            require(len(distinct) == 1, f"Invalid specialist choice: {context}/{method}")
        selected[method] = distinct

    weights = {mode: {picked: category_weights(picked, group) for picked in all_triplets}
               for mode, group in labels.items()}
    identity = {}
    for method in ("exposure", "signed_exposure"):
        weights_identical = weights[method] == weights["direction"]
        identical_triplets = selected[method] == selected["direction"]
        expected = regime != "crosswind" or method == "signed_exposure"
        require(weights_identical == identical_triplets == expected,
                f"Unexpected compass and exposure identity: {context}/{method}")
        identity[method] = {
            "identical_triplet_universes": identical_triplets,
            "identical_estimator_weights_and_fallback_on_all_triplets": weights_identical,
            "eligible_triplets": len(selected[method]),
        }
    identity["direction_eligible_triplets"] = len(selected["direction"])
    if regime == "crosswind":
        require(selected["exposure"] == all_triplets
                and all(not fallback and w == (1 / 3,) * 3
                        for w, fallback in weights["exposure"].values()),
                f"Crosswind exposure should be uniform with equal weights: {context}")

    require(all(isfinite(row[EFFECT]) and isfinite(row[ENDPOINT]) and row[ENDPOINT] >= 0
                for row in outcomes.values()), f"Invalid outcome values: {context}")
    truth = mean(row[EFFECT] for row in outcomes.values())
    scores, fallback_counts = {}, {}
    for method, triplets in selected.items():
        scores[method], fallback_counts[method] = {}, {}
        for estimator in ("equal", *labels):
            estimates = []
            fallback_count = 0
            for picked in sorted(triplets):
                values = [outcomes[i][EFFECT] for i in picked]
                if estimator == "equal":
                    estimates.append(mean(values))
                else:
                    case_weights, fallback = weights[estimator][picked]
                    estimates.append(fsum(weight * value for weight, value in zip(case_weights, values)))
                    fallback_count += fallback
            scores[method][estimator] = mean(abs(estimate - truth) for estimate in estimates)
            if estimator != "equal":
                fallback_counts[method][estimator] = fallback_count
    by_heading = defaultdict(list)
    for case_id, row in outcomes.items():
        by_heading[labels["direction"][case_id]].append(row[ENDPOINT])
    east, west = (mean(by_heading[heading]) for heading in (90, 270))
    ordered = sorted(outcomes, key=lambda i: outcomes[i][ENDPOINT], reverse=True)
    require(outcomes[ordered[1]][ENDPOINT] != outcomes[ordered[2]][ENDPOINT],
            f"Top-two endpoint-error tie crosses the cutoff: {context}")
    return {
        "profile": profile, "site": meta["boundary"], "balanced": len(by_heading[90]) == 4,
        "regime": regime, "scores": scores, "fallback_counts": fallback_counts,
        "east_error_m": east, "west_error_m": west, "east_minus_west_m": east - west,
        "eastbound_among_top_two": sum(labels["direction"][i] == 90 for i in ordered[:2]),
        "panel_mean_effect_m": truth,
    }, identity


def paired_contrast(rows, comparator, comparator_estimator, numpy_intervals):
    by_profile = defaultdict(list)
    for row in rows:
        key = (row["site"], row["balanced"], row["profile"])
        by_profile[key].append(row["scores"]["team"]["direction"]
                               - row["scores"][comparator][comparator_estimator])
    strata = defaultdict(list)
    for (site, balanced, profile), differences in by_profile.items():
        require(len(differences) == len(REGIMES), f"Incomplete contrast: {profile}")
        strata[site, balanced].append(mean(differences))

    # The independent standard-library interval checks the finding's
    # sensitivity to the bootstrap implementation and random draw stream.
    random = Random(1211)
    buckets = [strata[key] for key in sorted(strata)]
    draws = [fsum(value for bucket in buckets for value in random.choices(bucket, k=len(bucket)))
             / len(by_profile) for _ in range(10_000)]
    percentile = quantiles(draws, n=40, method="inclusive")
    result = {
        "mean_difference_m": mean(mean(differences) for differences in by_profile.values()),
        "independent_profile_bootstrap_95_m": [percentile[0], percentile[-1]],
    }
    if numpy_intervals:
        import numpy as np

        rng = np.random.default_rng(1211)
        accumulation = np.zeros(10_000)
        for bucket in buckets:
            resampled = rng.choice(bucket, size=(10_000, len(bucket)), replace=True)
            accumulation += resampled.sum(axis=1)
        result["profile_bootstrap_95_m"] = np.quantile(
            accumulation / len(by_profile), [0.025, 0.975],
        ).tolist()
    return result


def audit(study, archive, *, numpy_intervals=False):
    seal_path = study / "selections.json"
    require(digest(seal_path) == SEAL_SHA256, "Choices differ from commit d7a051e")
    seal = read(seal_path)
    for name in ("issue", "protocol"):
        require(digest(study / f"{name}.json") == seal[f"{name}_sha256"], f"Sealed {name} changed")
    issue, protocol = (read(study / f"{name}.json") for name in ("issue", "protocol"))
    require(len(issue) == 24 and seal["choices"].keys() == issue.keys(), "Wrong sealed roster")
    archived_manifest_path = archive / "outcome_manifest.json"
    original, metadata, original_cells = archived_original(archive, issue, read(archived_manifest_path))
    outcomes_path = study / "outcomes.json"
    released = read(outcomes_path)
    receipt = read(study / "outcome_receipt.json")
    compare({
        "issue_sha256": seal["issue_sha256"], "choice_freeze_sha256": SEAL_SHA256,
        "outcomes_sha256": digest(outcomes_path),
        "archived_outcome_manifest_sha256": digest(archived_manifest_path),
    }, receipt, "outcome_receipt")
    excluded = sorted(set(issue) - set(released))
    require(released and released.keys() <= issue.keys()
            and set(excluded) == receipt["unmatched_at_target"].keys(), "Wrong matched roster")
    cells_path = study / "error_cells.json"
    cells = read(cells_path)
    require(cells.keys() == released.keys(), "Replay roster differs from the outcome release")
    rows, identities = [], {}
    for profile in sorted(released):
        require(released[profile].keys() == cells[profile].keys() == set(REGIMES),
                f"Missing regime: {profile}")
        identities[profile] = {}
        for regime in REGIMES:
            require(cells[profile][regime].keys() == released[profile][regime].keys()
                    == original[profile].keys(), f"Roster differs in {profile}/{regime}")
            replay = {i: from_cells(values) for i, values in cells[profile][regime].items()}
            if regime == "original":
                compare(original_cells[profile], cells[profile][regime], f"replay cells {profile}")
                replay = original[profile]
            compare(replay, released[profile][regime], f"released outcomes {profile}/{regime}")
            row, identity = audit_panel(
                profile, regime, issue[profile][regime], seal["choices"][profile][regime],
                replay, metadata[profile],
                protocol["regimes_east_north_mps"][regime],
            )
            rows.append(row)
            identities[profile][regime] = identity

    summary, differences = {}, defaultdict(dict)
    for regime in REGIMES:
        subset = [row for row in rows if row["regime"] == regime]
        for row in subset:
            differences[row["profile"]][regime] = row["east_minus_west_m"]
        summary[regime] = {
            "profiles": len(subset),
            "eastbound_higher": sum(row["east_minus_west_m"] > 0 for row in subset),
            "eastbound_among_top_two": sum(row["eastbound_among_top_two"] for row in subset),
            "east_minus_west_m": mean(row["east_minus_west_m"] for row in subset),
            "loss_m": {
                method: {estimator: mean(row["scores"][method][estimator] for row in subset)
                         for estimator in rows[0]["scores"][method]}
                for method in rows[0]["scores"]
            },
        }
    reversals = [profile for profile, regime in differences.items()
                 if regime["original"] * regime["reversed"] < 0]
    contrasts = {
        "team_minus_direction": paired_contrast(rows, "direction", "direction", numpy_intervals),
        "team_minus_exposure": paired_contrast(rows, "exposure", "direction", numpy_intervals),
        "team_minus_exposure_own_weights": paired_contrast(rows, "exposure", "exposure", numpy_intervals),
    }
    comparable = {
        "summary": summary, "matched_profiles": len(released), "excluded_profiles": excluded,
        "heading_ranking_flips": len(reversals), "seal_sha256": SEAL_SHA256,
        "outcomes_sha256": digest(outcomes_path), "rows": rows,
    }
    for label in ("team_minus_direction", "team_minus_exposure"):
        comparable[label] = {name: value for name, value in contrasts[label].items()
                             if name != "independent_profile_bootstrap_95_m"}
    results_path = study / "results.json"
    compare(comparable, read(results_path), "results")
    return {
        **comparable,
        "source_coverage": {
            "original_archived_profiles_recomputed": len(original),
            "original_archived_error_cells_recomputed": sum(4 * len(panel) for panel in original.values()),
            "alternative_replay_error_cells_recomputed": sum(
                4 * len(panel[regime]) for panel in cells.values() for regime in REGIMES[1:]
            ),
            "replayed_error_cells_sha256": digest(cells_path),
            "results_sha256": digest(results_path),
            "reported_numpy_bootstrap_intervals_reproduced": numpy_intervals,
        },
        "heading_ranking_flip_profiles": reversals,
        "heading_error_gap_m_by_profile": differences,
        "compass_exposure_checks_by_profile": identities,
        **contrasts,
    }


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--study", type=Path, default=OUTPUTS / "atlantic_prevailing_winds_v1")
    parser.add_argument("--archive", type=Path, default=OUTPUTS / "atlantic_weighting_v1")
    parser.add_argument("--numpy-intervals", action="store_true",
                        help="Also reproduce the study's NumPy bootstrap intervals")
    args = parser.parse_args()
    print(json.dumps(audit(args.study, args.archive, numpy_intervals=args.numpy_intervals),
                     indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
