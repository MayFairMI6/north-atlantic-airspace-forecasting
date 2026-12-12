"""SUBSTANTIVE. Score frozen scenario choices against the complete simulated panels."""

import argparse
from collections import Counter
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from statistics import fmean
from tempfile import NamedTemporaryFile

import numpy as np

from . import budget_estimators as estimators


OUT = Path(__file__).resolve().parents[1] / "outputs/forecast_pilot/atlantic_weighting_v1"
BUDGETS = (2, 3, 4)
ARMS = ("single", "team", "selective")
ARM_LABELS = {"single": "Single agent", "team": "Specialist team", "selective": "Selective Astra"}
WEIGHTS = estimators.WEIGHTS
SELECTORS = estimators.SELECTORS
BALANCED_DIRECTION_RATIO = "2:2"
PROFILES_PER_BOUNDARY_BY_DIRECTION_RATIO = {BALANCED_DIRECTION_RATIO: 8, "3:1": 2, "1:3": 2}
HOLDOUT_PROFILE_COUNT = 24
BOUNDARY_COUNT = 2
CANDIDATES_PER_WIND = 4
FIRST_ROUND = 1
REPEAT_ROUND = 2
FIRST_ROUND_KEY = str(FIRST_ROUND)
REPEAT_ROUND_KEY = str(REPEAT_ROUND)
SUPPORTED_ROUND_COUNTS = (FIRST_ROUND, REPEAT_ROUND)
# Triplets are the registered primary comparison because the earlier eight-profile study
# suggested a directional imbalance at this size. Test on newly generated profiles.
PRIMARY_BUDGET_KEY = "3"
EASTBOUND_HEADING_DEG = 90
WESTBOUND_HEADING_DEG = 270
DIRECTION_LEVELS = ("east", "west")
WIND_LEVELS = ("steady", "gusts")
FAILURE_PROFILE_LIMIT = 5
METRES_PER_KM = 1_000
JSON_INDENT = 2
BOOTSTRAP_SEED = 1211
# Resample whole profiles within boundary and traffic mix. A fixed number of draws and seed
# make the reported percentile interval repeatable.
BOOTSTRAP_DRAWS = 10_000
BOOTSTRAP_95_QUANTILES = (0.025, 0.975)
TIE_TOLERANCE_M = 1e-9


def _read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def _digest(path):
    return sha256(path.read_bytes()).hexdigest()


def _write(path, content):
    # Replace only after the complete artifact has been serialized.
    with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as handle:
        temporary = Path(handle.name)
        handle.write(content)
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def direction(candidate):
    return {EASTBOUND_HEADING_DEG: "east", WESTBOUND_HEADING_DEG: "west"}[candidate.heading_deg]


def _coverage(candidates):
    headings = Counter(direction(candidate) for candidate in candidates)
    winds = Counter(candidate.wind for candidate in candidates)
    return {
        "direction_counts": {heading: headings[heading] for heading in DIRECTION_LEVELS},
        "wind_counts": {wind: winds[wind] for wind in WIND_LEVELS},
        "covers_both_directions": len(headings) == len(DIRECTION_LEVELS),
        "covers_both_winds": len(winds) == len(WIND_LEVELS),
    }


def _composition(menu):
    counts = {
        wind: Counter(direction(candidate) for candidate in menu.candidates if candidate.wind == wind)
        for wind in WIND_LEVELS
    }
    if counts["steady"] != counts["gusts"] or sum(counts["steady"].values()) != CANDIDATES_PER_WIND:
        raise ValueError(f"{menu.case_id}: expected the same four headings in each wind")
    return f"{counts['steady']['east']}:{counts['steady']['west']}"


def _frozen_decisions(seal, menus, rounds):
    """Validate the entire paired design before loading the first outcome."""
    expected = set(product(menus, BUDGETS, rounds, ARMS))
    choices = {}
    candidates = {case_id: {row.candidate_id for row in menu.candidates} for case_id, menu in menus.items()}
    for row in seal["decisions"]:
        case_id, budget, repeat, arm = key = (row["case_id"], row["budget"], row["round"], row["arm"])
        if type(budget) is not int or type(repeat) is not int or key not in expected or key in choices:
            raise ValueError(f"Unknown or duplicate decision {key}")
        selection = row["selection"]
        if (not isinstance(selection, list) or len(selection) != budget or len(set(selection)) != budget
                or not set(selection) <= candidates[case_id]):
            raise ValueError(f"{key}: expected {budget} distinct panel candidates")
        if type(row["routed"]) is not bool:
            raise ValueError(f"{key}: routed must be boolean")
        choices[key] = row
    if set(choices) != expected:
        raise ValueError(f"The choice freeze is incomplete. Missing {len(expected - choices.keys())} decisions")
    for case_id in menus:
        routes = {choices[case_id, budget, repeat, "selective"]["routed"]
                  for budget, repeat in product(BUDGETS, rounds)}
        if len(routes) != 1:
            raise ValueError(f"{case_id}: routing changed across budgets or rounds")
    for case_id, budget, repeat in product(menus, BUDGETS, rounds):
        team = choices[case_id, budget, repeat, "team"]
        selective = choices[case_id, budget, repeat, "selective"]
        if team["routed"] != selective["routed"]:
            raise ValueError(f"{case_id} / k={budget} / round {repeat}: the paired routing flags disagree")
        if not selective["routed"] and team["selection"] != selective["selection"]:
            raise ValueError(f"{case_id} / k={budget} / round {repeat}: the unrouted team decision was not reused")
    return choices


def _validate_design(menus):
    compositions = {case_id: _composition(menu) for case_id, menu in menus.items()}
    boundaries = {menu.boundary_id for menu in menus.values()}
    if len(boundaries) != BOUNDARY_COUNT:
        raise ValueError("The frozen test requires exactly two boundaries")
    for boundary in boundaries:
        mix = Counter(compositions[case_id] for case_id, menu in menus.items() if menu.boundary_id == boundary)
        if mix != PROFILES_PER_BOUNDARY_BY_DIRECTION_RATIO:
            raise ValueError(f"{boundary}: unexpected per-wind east:west profile mix {dict(mix)}")
    return compositions


def _verify_issue_inputs(out, study_protocol, order):
    if study_protocol["profile_order"] != order:
        raise ValueError("The choice freeze changed the registered profile order")
    for name in ("input_manifest.json", "estimator_protocol.json", "grid_registration.json"):
        if study_protocol["inputs"][name] != _digest(out / name):
            raise ValueError(f"The frozen protocol input changed: {name}")

    if study_protocol["code"]["budget_estimators.py"] != _digest(Path(estimators.__file__)):
        raise ValueError("The estimator implementation changed after protocol registration")
    manifest = _read(out / "input_manifest.json")
    if manifest["profile_order"] != order or set(manifest["profiles"]) != set(order):
        raise ValueError("The issue input manifest has a different profile roster")
    for case_id in order:
        hashes = manifest["profiles"][case_id]["hashes"]
        for name in ("menu.json", "clearance.json", "geometry.json"):
            relative = f"inputs/{case_id}/{name}"
            if hashes[relative] != _digest(out / relative):
                raise ValueError(f"The frozen issue input changed: {relative}")


def paired_summary(pairs):
    """Average repeats within profile, then resample paired profile differences.

    Each draw retains the observed number of profiles within each boundary and
    balanced/asymmetric stratum. Inputs and all reported losses are in metres.
    """
    by_profile = {}
    for profile, left, right in pairs:
        case_id = profile["case_id"]
        if case_id not in by_profile:
            by_profile[case_id] = (profile, [], [])
        _, left_values, right_values = by_profile[case_id]
        left_values.append(left)
        right_values.append(right)
    if not by_profile:
        return None

    strata = {}
    profiles = []
    for profile, left_values, right_values in by_profile.values():
        left, right = fmean(left_values), fmean(right_values)
        delta = left - right
        composition = "balanced" if profile["direction_ratio"] == BALANCED_DIRECTION_RATIO else "asymmetric"
        stratum = (profile["boundary_id"], composition)
        strata.setdefault(stratum, []).append(delta)
        profiles.append({"case_id": profile["case_id"], "left_m": left, "right_m": right, "difference_m": delta})
    size = len(profiles)
    comparison = np.zeros(BOOTSTRAP_DRAWS)
    generator = np.random.default_rng(BOOTSTRAP_SEED)
    for stratum in sorted(strata):
        delta = np.asarray(strata[stratum])
        indices = generator.integers(len(delta), size=(BOOTSTRAP_DRAWS, len(delta)))
        comparison += delta[indices].sum(axis=1)
    differences = [row["difference_m"] for row in profiles]
    lower = sum(value < -TIE_TOLERANCE_M for value in differences)
    higher = sum(value > TIE_TOLERANCE_M for value in differences)
    return {
        "profiles": size,
        "matched_rounds": sum(len(values) for _, values, _ in by_profile.values()),
        "mean_left_m": fmean(row["left_m"] for row in profiles),
        "mean_right_m": fmean(row["right_m"] for row in profiles),
        "mean_difference_m": fmean(differences),
        "bootstrap_95_m": np.quantile(comparison / size, BOOTSTRAP_95_QUANTILES).tolist(),
        "lower_profiles": lower,
        "tied_profiles": size - lower - higher,
        "higher_profiles": higher,
        "strata": [{"boundary_id": boundary, "composition": composition, "profiles": len(values)}
                   for (boundary, composition), values in sorted(strata.items())],
        "profile_differences": profiles,
    }


def _subgroups(pairs):
    profiles = [row for row, _, _ in pairs]
    groups = {
        "boundary": {key: [item for item in pairs if item[0]["boundary_id"] == key]
                     for key in sorted({row["boundary_id"] for row in profiles})},
        "direction_ratio": {key: [item for item in pairs if item[0]["direction_ratio"] == key]
                            for key in PROFILES_PER_BOUNDARY_BY_DIRECTION_RATIO},
        "composition": {
            "balanced": [item for item in pairs if item[0]["direction_ratio"] == BALANCED_DIRECTION_RATIO],
            "asymmetric": [item for item in pairs if item[0]["direction_ratio"] != BALANCED_DIRECTION_RATIO],
        },
    }
    return {dimension: {key: paired_summary(group) for key, group in values.items()}
            for dimension, values in groups.items()}


def _loss(row, budget, repeat, arm, weight):
    return row["budgets"][str(budget)]["decisions"][str(repeat)][arm]["weights"][weight]["loss_m"]


def _control_loss(row, budget, comparator):
    controls = row["budgets"][str(budget)]["controls"]
    return METRES_PER_KM * controls[comparator["selector"]][comparator["weight"]]["mean_loss_km"]


def _comparisons(rows, comparators, rounds):
    def compare(pairs, *, by_group=False):
        result = {
            "round_1": paired_summary([item for repeat, item in pairs if repeat == FIRST_ROUND]),
            "round_2": paired_summary([item for repeat, item in pairs if repeat == REPEAT_ROUND]),
            "both_rounds": paired_summary([item for _, item in pairs]) if len(rounds) == REPEAT_ROUND else None,
        }
        if by_group:
            result["subgroups"] = {
                "round_1": _subgroups([item for repeat, item in pairs if repeat == FIRST_ROUND]),
                "both_rounds": _subgroups([item for _, item in pairs]) if len(rounds) == REPEAT_ROUND else None,
            }
        return result

    contrasts = {}
    for budget in BUDGETS:
        frozen = comparators[str(budget)]
        arms = {}
        for arm in ARMS:
            current = [
                (repeat, (row, _loss(row, budget, repeat, arm, "direction"), _loss(row, budget, repeat, arm, "equal")))
                for row, repeat in product(rows, rounds)
            ]
            arms[arm] = compare(current, by_group=arm == "selective")
        versus_control = [
            (repeat, (row, _loss(row, budget, repeat, "selective", "direction"), _control_loss(row, budget, frozen)))
            for row, repeat in product(rows, rounds)
        ]
        budget_row = {
            "direction_minus_equal": arms,
            "selective_direction_minus_frozen_control": {"control": frozen, **compare(versus_control, by_group=True)},
        }
        for left, right in (("team", "single"), ("selective", "team")):
            arm_contrasts = {}
            for weight in WEIGHTS:
                paired = [
                    (repeat, (row, _loss(row, budget, repeat, left, weight), _loss(row, budget, repeat, right, weight)))
                    for row, repeat in product(rows, rounds)
                ]
                arm_contrasts[weight] = compare(paired)
                if left == "selective":
                    routed_pairs = [
                        (repeat, item)
                        for repeat, item in paired
                        if item[0]["budgets"][str(budget)]["decisions"][str(repeat)]["selective"]["routed"]
                    ]
                    arm_contrasts[weight]["routed_only"] = compare(routed_pairs, by_group=True)
            budget_row[f"{left}_minus_{right}"] = arm_contrasts
        contrasts[str(budget)] = budget_row

    budget_changes = {}
    for low, high in zip(BUDGETS, BUDGETS[1:]):
        for arm in ARMS:
            for weight in ("equal", "direction"):
                pairs = [
                    (repeat, (row, _loss(row, high, repeat, arm, weight), _loss(row, low, repeat, arm, weight)))
                    for row, repeat in product(rows, rounds)
                ]
                budget_changes.setdefault(f"{high}_minus_{low}", {}).setdefault(arm, {})[weight] = compare(pairs)
    return {"by_budget": contrasts, "budget_changes": budget_changes}


def _selection_diagnostics(rows, budget, arm):
    selections = [row["budgets"][str(budget)]["decisions"] for row in rows]
    paired = [(repeats[FIRST_ROUND_KEY][arm], repeats[REPEAT_ROUND_KEY][arm])
              for repeats in selections if REPEAT_ROUND_KEY in repeats]
    decisions = [decision[arm] for repeats in selections for decision in repeats.values()]
    agreement = [(set(first["selection"]), set(second["selection"])) for first, second in paired]
    routes = Counter("routed" if row["routed"] else "unrouted" for row in decisions)
    return {
        "decisions": len(decisions),
        "direction_counts": {heading: sum(row["direction_counts"][heading] for row in decisions)
                             for heading in DIRECTION_LEVELS},
        "wind_counts": {wind: sum(row["wind_counts"][wind] for row in decisions) for wind in WIND_LEVELS},
        "both_directions": sum(row["covers_both_directions"] for row in decisions),
        "both_winds": sum(row["covers_both_winds"] for row in decisions),
        "routes": dict(routes),
        "exact_repeat_matches": sum(first == second for first, second in agreement) if paired else None,
        "mean_repeat_jaccard": fmean(len(first & second) / len(first | second) for first, second in agreement) if paired else None,
        "mean_absolute_repeat_loss_change_m": {
            weight: fmean(abs(first["weights"][weight]["loss_m"] - second["weights"][weight]["loss_m"])
                          for first, second in paired)
            for weight in WEIGHTS
        } if paired else None,
        "infeasible": {weight: sum(not row["weights"][weight]["feasible"] for row in decisions) for weight in WEIGHTS},
        "fallbacks": {
            weight: dict(Counter(row["weights"][weight]["applied_weight"]
                                 for row in decisions if row["weights"][weight]["applied_weight"] != weight))
            for weight in WEIGHTS
        },
        "mean_loss_m": {weight: fmean(row["weights"][weight]["loss_m"] for row in decisions) for weight in WEIGHTS},
    }


def _routing_diagnostics(rows, budget):
    matched = [(row["case_id"], round_index, choices["team"], choices["selective"])
               for row in rows for round_index, choices in row["budgets"][str(budget)]["decisions"].items()]
    return {
        status: {
            "decision_pairs": len(subset),
            "profiles": len({case_id for case_id, _, _, _ in subset}),
            "changed_sets": sum(set(team["selection"]) != set(selective["selection"])
                                for _, _, team, selective in subset),
        }
        for status, subset in (
            ("routed", [item for item in matched if item[3]["routed"]]),
            ("unrouted", [item for item in matched if not item[3]["routed"]]),
        )
    }


def _failure_diagnostics(rows):
    # Rank paired profile averages; retained round records expose the exact
    # scenario mix, fallback and signed estimate behind each large error.
    profiles = []
    for row in rows:
        rounds = []
        for repeat, selection in row["budgets"][PRIMARY_BUDGET_KEY]["decisions"].items():
            item = selection["selective"]
            equal, direction_weight = (item["weights"][key] for key in ("equal", "direction"))
            rounds.append({
                "round": int(repeat),
                "selection": item["selection"],
                "equal_m": equal["loss_m"],
                "direction_m": direction_weight["loss_m"],
                "direction_delta_m": direction_weight["loss_m"] - equal["loss_m"],
                "direction_weights": direction_weight["weights"],
                "direction_weight_feasible": direction_weight["feasible"],
                "direction_counts": item["direction_counts"],
                "wind_counts": item["wind_counts"],
                "routed": item["routed"],
            })
        profiles.append({
            "case_id": row["case_id"], "boundary_id": row["boundary_id"], "direction_ratio": row["direction_ratio"],
            "panel_mean_m": row["panel_mean_m"],
            "mean_direction_loss_m": fmean(round_row["direction_m"] for round_row in rounds),
            "mean_direction_minus_equal_m": fmean(round_row["direction_delta_m"] for round_row in rounds),
            "rounds": rounds,
        })
    return {
        "largest_direction_losses": sorted(
            profiles, key=lambda row: (-row["mean_direction_loss_m"], row["case_id"]),
        )[:FAILURE_PROFILE_LIMIT],
        "largest_weighting_harms": sorted(
            (row for row in profiles if row["mean_direction_minus_equal_m"] > TIE_TOLERANCE_M),
            key=lambda row: (-row["mean_direction_minus_equal_m"], row["case_id"]),
        )[:FAILURE_PROFILE_LIMIT],
        "direction_fallback_rounds": [
            {"case_id": row["case_id"], **round_row}
            for row in profiles for round_row in row["rounds"] if not round_row["direction_weight_feasible"]
        ],
    }


def _score_profile(out, menu, ratio, features, choices, rounds):
    case_id = menu.case_id
    by_id = {candidate.candidate_id: candidate for candidate in menu.candidates}
    plans = {budget: estimators.plan_budget(menu, budget, features) for budget in estimators.BUDGETS}
    outcomes = estimators.load_outcomes(out, menu)
    record = {
        "case_id": case_id, "boundary_id": menu.boundary_id, "direction_ratio": ratio,
        "outcome_panel_sha256": _digest(out / "unblinded_panels" / f"{case_id}.json"),
        "candidate_outcomes_m": {key: METRES_PER_KM * value for key, value in outcomes.items()},
        "panel_mean_m": METRES_PER_KM * fmean(outcomes.values()),
        "panel_coverage": _coverage(menu.candidates),
        "budgets": {},
    }
    for budget, plan in plans.items():
        result = estimators.score_budget(plan, outcomes)
        decisions = {}
        for repeat in (rounds if budget in BUDGETS else ()):
            decisions[str(repeat)] = {}
            for arm in ARMS:
                frozen = choices[case_id, budget, repeat, arm]
                selected = estimators.score_selection(menu, frozen["selection"], outcomes, features)
                for weight in selected["weights"].values():
                    weight["estimate_m"] = METRES_PER_KM * weight["estimate_km"]
                    weight["loss_m"] = METRES_PER_KM * weight["loss_km"]
                decisions[str(repeat)][arm] = {
                    **selected, "routed": frozen["routed"],
                    **_coverage([by_id[key] for key in selected["selection"]]),
                }
        record["budgets"][str(budget)] = {
            "controls": result["controls"], "hindsight": result["hindsight"], "decisions": decisions,
        }
    return record


def evaluate(out):
    choice_path = out / "frozen_choices.json"
    protocol_path = out / "protocol.json"
    estimator_path = out / "estimator_protocol.json"
    sealed = _read(choice_path)
    if sealed["protocol_sha256"] != _digest(protocol_path):
        raise ValueError("The choice freeze does not match the study protocol")
    order = sealed["profile_order"]
    if len(order) != HOLDOUT_PROFILE_COUNT or len(set(order)) != HOLDOUT_PROFILE_COUNT:
        raise ValueError("The choice freeze requires 24 distinct profile IDs")
    _verify_issue_inputs(out, _read(protocol_path), order)
    menus = {case_id: estimators.load_menu(out, case_id) for case_id in order}
    compositions = _validate_design(menus)

    round_count = sealed["rounds"]
    if type(round_count) is not int or round_count not in SUPPORTED_ROUND_COUNTS:
        raise ValueError("The choice freeze requires one or two complete rounds")
    rounds = tuple(range(FIRST_ROUND, round_count + 1))
    choices = _frozen_decisions(sealed, menus, rounds)
    protocol = _read(estimator_path)
    comparators = protocol["comparators"]
    for budget in BUDGETS:
        frozen = comparators[str(budget)]
        if frozen["selector"] not in SELECTORS or frozen["weight"] not in WEIGHTS:
            raise ValueError(f"Unknown development comparator for k={budget}")
    choice_hash = _digest(choice_path)
    outcome_manifest_path = out / "outcome_manifest.json"
    outcome_manifest = _read(outcome_manifest_path)
    expected_outcomes = {f"unblinded_panels/{case_id}.json" for case_id in order}
    if (outcome_manifest["choice_freeze_sha256"] != choice_hash or outcome_manifest["profile_order"] != order
            or set(outcome_manifest["panel_sha256"]) != expected_outcomes):
        raise ValueError("The outcome manifest does not match the complete choice freeze")
    for relative_path, expected_hash in outcome_manifest["panel_sha256"].items():
        if _digest(out / relative_path) != expected_hash:
            raise ValueError(f"Outcome file does not match the release manifest: {relative_path}")

    # Every choice, menu and comparator has passed validation. Only now open
    # the outcome panels sealed away before decision collection.
    rows = [_score_profile(out, menus[key], compositions[key], protocol["feature_scaling"], choices, rounds)
            for key in order]
    control_summary = {
        str(budget): {
            selector: {weight: fmean(_control_loss(row, budget, {"selector": selector, "weight": weight}) for row in rows)
                       for weight in WEIGHTS}
            for selector in SELECTORS
        }
        for budget in estimators.BUDGETS
    }
    hindsight = {str(budget): METRES_PER_KM * fmean(row["budgets"][str(budget)]["hindsight"]["loss_km"] for row in rows)
                 for budget in estimators.BUDGETS}
    return {
        "analysis": {
            "unit": "m", "target": "Arithmetic mean of the eight signed report-gap-by-turn interactions",
            "loss": "Absolute error", "primary": "Selective Astra k=3 direction minus equal, round one",
            "tie_tolerance_m": TIE_TOLERANCE_M,
            "bootstrap": {"seed": BOOTSTRAP_SEED, "draws": BOOTSTRAP_DRAWS,
                          "stratification": ["boundary_id", "balanced_or_asymmetric"], "unit": "profile",
                          "interval": "percentile", "repeat_reduction": "average within profile"},
        },
        "frozen_choices_sha256": choice_hash,
        "outcome_manifest_sha256": _digest(outcome_manifest_path),
        "study_protocol_sha256": _digest(protocol_path),
        "estimator_protocol_sha256": _digest(estimator_path),
        "analysis_source_sha256": _digest(Path(__file__)),
        "estimator_source_sha256": _digest(Path(estimators.__file__)),
        "profiles": rows, "comparisons": _comparisons(rows, comparators, rounds),
        "summary": {
            "profiles": len(rows), "frozen_decisions": len(choices), "complete_rounds": round_count,
            "calls": sealed.get("calls"), "total_cost_usd": sealed.get("total_cost_usd"),
            "agent_diagnostics": {
                str(budget): {arm: _selection_diagnostics(rows, budget, arm) for arm in ARMS} for budget in BUDGETS
            },
            "routing_diagnostics": {str(budget): _routing_diagnostics(rows, budget) for budget in BUDGETS},
            "control_mean_loss_m": control_summary,
            "hindsight_mean_loss_m": hindsight,
            "failure_diagnostics": _failure_diagnostics(rows),
        },
    }


def _name(identifier):
    if identifier == "gander_shanwick":
        return "Gander–Shanwick"
    if identifier == "new_york_santa_maria":
        return "New York Oceanic East–Santa Maria"
    return identifier.replace("_", " ").replace("kmedoids", "k-medoids").capitalize()


def _format_effect(result):
    if result is None:
        return "—"
    low, high = result["bootstrap_95_m"]
    return f'{result["mean_difference_m"]:+.2f} [{low:+.2f}, {high:+.2f}]'


def _format_rounds(contrast):
    pooled = contrast["both_rounds"]
    return _format_effect(contrast["round_1"]), _format_effect(pooled)


def report(result):
    summary = result["summary"]
    comparisons = result["comparisons"]["by_budget"]
    primary = comparisons[PRIMARY_BUDGET_KEY]["direction_minus_equal"]["selective"]
    first = primary["round_1"]
    rounds = summary["complete_rounds"]
    sections = [
        "# Direction-weighted scenario selection in the North Atlantic",
        "",
        "The holdout comprised 24 fresh Bluebird simulation profiles at the Gander–Shanwick and New York Oceanic East–Santa Maria "
        "boundaries. Each boundary contributed eight profiles with a 2:2 eastbound-to-westbound aircraft ratio and two "
        "profiles each with 3:1 and 1:3 ratios. Each aircraft contributed a steady-wind and a gust case to its eight-case "
        "panel. The simulator used report clocks from recorded development histories.",
        "",
        "The target for each profile was the mean of the eight signed flow interactions. Each interaction subtracted the "
        "straight-flight long-minus-short report-gap error from the corresponding long-minus-short error during a turn. "
        "Forecast errors and selection loss use horizontal distances. Selection loss is the absolute gap between the "
        "subset estimate and the eight-case mean, in metres.",
        "",
        f"The choice freeze contains {summary['frozen_decisions']} decisions across {rounds} complete "
        f"{'round' if rounds == FIRST_ROUND else 'rounds'} for the single agent, specialist team and selective Astra arms. "
        "The specialist team received the independent proposals and Luna map reading. On routed profiles the selective "
        "analyst also received Astra's independent map reading. On unrouted profiles it reused the team selection. "
        "Routing, visual readings and issue evidence stayed fixed across scenario budgets and decision rounds.",
        "",
        "## Primary comparison",
        "",
        f"For the selective arm's first-round three-case selections, direction weighting yielded a mean error of "
        f"{first['mean_left_m']:.2f} m. Equal weighting of the same selections yielded {first['mean_right_m']:.2f} m. "
        f"The paired difference was {_format_effect(first)} m. Across {first['profiles']} profiles, "
        f"direction weighting reduced error on {first['lower_profiles']}, increased it on {first['higher_profiles']} "
        f"and tied on {first['tied_profiles']}.",
        "",
    ]
    if rounds == REPEAT_ROUND:
        pooled = primary["both_rounds"]
        sections.extend([
            f"Averaging two rounds within each profile gave {pooled['mean_left_m']:.2f} m with direction weighting "
            f"and {pooled['mean_right_m']:.2f} m with equal weighting. The paired difference was "
            f"{_format_effect(pooled)} m. Round two on its own yielded {_format_effect(primary['round_2'])} m.",
            "",
        ])
    sections.extend([
        "Bracketed values are 95% percentile intervals from 10,000 paired profile resamples with seed 1211. "
        "Each draw preserved the profile count within each boundary and within its balanced and asymmetric roster groups. "
        "Weighted-minus-equal and all other paired contrasts favor the first condition when negative. Secondary and subgroup "
        "intervals are descriptive and use the same bootstrap procedure.",
        "",
        "| Boundary or roster group | Profiles | Round one difference [95% interval] (m) | Both rounds (m) |",
        "|---|---:|---:|---:|",
    ])
    for dimension, groups in primary["subgroups"]["round_1"].items():
        for group, values in groups.items():
            pooled_groups = primary["subgroups"]["both_rounds"]
            pooled = None if pooled_groups is None else pooled_groups[dimension][group]
            name = group.title() if dimension == "composition" else _name(group)
            sections.append(f"| {name} | {values['profiles']} | {_format_effect(values)} | {_format_effect(pooled)} |")

    sections.extend([
        "",
        "## Frozen controls and advisory effect",
        "",
        "The comparator at each budget was selected on previously scored development panels. The table compares that frozen "
        "issue-time comparator with the selective arm's direction-weighted choices. The routed-only rows compare the selective "
        "and specialist team responses on the profiles eligible for Astra review. These rows include the variability of the "
        "final analyst's response.",
        "",
        "| k | Paired comparison | Profiles | Round one difference [95% interval] (m) | Both rounds (m) |",
        "|---:|---|---:|---:|---:|",
    ])
    for budget, effects in comparisons.items():
        development = effects["selective_direction_minus_frozen_control"]
        comparator = development["control"]
        name = f"{_name(comparator['selector'])}, {comparator['weight']} weights"
        first_effect, pooled_effect = _format_rounds(development)
        n_profiles = development["round_1"]["profiles"]
        sections.append(f"| {budget} | Selective direction minus {name} | {n_profiles} | {first_effect} | {pooled_effect} |")
        for weight in ("equal", "direction"):
            team_minus_single = effects["team_minus_single"][weight]
            selective_minus_team = effects["selective_minus_team"][weight]
            for label, matching in (
                ("Team minus single", team_minus_single),
                ("Selective minus team", selective_minus_team),
                ("Selective minus team, routed only", selective_minus_team["routed_only"]),
            ):
                first_effect, pooled_effect = _format_rounds(matching)
                n_profiles = matching["round_1"]["profiles"] if matching["round_1"] else 0
                sections.append(f"| {budget} | {label}, {weight} weights | "
                                f"{n_profiles} | {first_effect} | {pooled_effect} |")

    sections.extend([
        "",
        "Direction, wind and joint calibration use the panel's known composition. Where exact calibration is infeasible on "
        "the selected subset, the estimator uses direction weights if feasible and equal weights otherwise. "
        "Geometry weights use issue-time nearest "
        "representatives. Counts of every applied fallback are available per frozen decision and per enumerated control set.",
        "",
        "## Budget and selection stability",
        "",
        "| k | Arm | Equal loss (m) | Direction loss (m) | Wind loss (m) | Joint loss (m) | Geometry loss (m) | "
        "Both headings | Both winds | Direction fallback | Exact repeat matches |",
        "|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    for budget, diagnostics in summary["agent_diagnostics"].items():
        for arm, row in diagnostics.items():
            losses = " | ".join(f"{row['mean_loss_m'][weight]:.2f}" for weight in WEIGHTS)
            count = row["decisions"]
            matches = f"{row['exact_repeat_matches']}/{summary['profiles']}" if rounds == REPEAT_ROUND else "—"
            sections.append(f"| {budget} | {ARM_LABELS[arm]} | {losses} | {row['both_directions']}/{count} | "
                            f"{row['both_winds']}/{count} | {row['infeasible']['direction']}/{count} | {matches} |")
    triple = summary["agent_diagnostics"][PRIMARY_BUDGET_KEY]["selective"]
    headings, winds = triple["direction_counts"], triple["wind_counts"]
    sections.extend([
        "",
        f"Across three-case selective decisions, the selected slots included {headings['east']} eastbound, "
        f"{headings['west']} westbound, {winds['steady']} steady-wind and {winds['gusts']} gust cases.",
        "",
    ])
    if rounds == REPEAT_ROUND:
        sections.extend([
            "Mean losses average both rounds within profile. Exact repeat matches count identical candidate sets regardless "
            "of the order returned. The results also give mean repeat Jaccard overlap and absolute repeat loss changes.",
            "",
        ])
    sections.extend([
        "The following paired effects measure the selective arm's change when adding a scenario, "
        "with each budget chosen independently.",
        "",
        "| Budget change | Estimator | Round one difference [95% interval] (m) | Both rounds (m) |",
        "|---|---|---:|---:|",
    ])
    for change, arms in result["comparisons"]["budget_changes"].items():
        high, low = change.split("_minus_")
        for weight in ("equal", "direction"):
            first_effect, pooled_effect = _format_rounds(arms["selective"][weight])
            sections.append(f"| {high} minus {low} scenarios | {weight.capitalize()} | {first_effect} | {pooled_effect} |")
    sections.extend([
        "",
        "| k | Routed profiles | Routed choices changed | Unrouted choices changed | "
        "Uniform equal loss (m) | Equal-weight hindsight (m) |",
        "|---:|---:|---:|---:|---:|---:|",
    ])
    for budget, routing in summary["routing_diagnostics"].items():
        routed, unrouted = routing["routed"], routing["unrouted"]
        uniform = summary["control_mean_loss_m"][budget]["uniform"]["equal"]
        oracle = summary["hindsight_mean_loss_m"][budget]
        sections.append(f"| {budget} | {routed['profiles']}/{summary['profiles']} | "
                        f"{routed['changed_sets']}/{routed['decision_pairs']} | "
                        f"{unrouted['changed_sets']}/{unrouted['decision_pairs']} | {uniform:.2f} | {oracle:.2f} |")
    sections.extend([
        "",
        "Uniform loss integrates all candidate sets at the given budget. Hindsight chooses the equal-weight set with the "
        "smallest realized loss after observing all eight outcomes. The results contain all 25 control selector–estimator "
        "combinations at each budget, candidate counts by heading and wind regime, and paired budget changes for every arm.",
        "",
        "## Large errors and weighting harms",
        "",
        "Largest errors below refer to the selective arm's three-case direction estimates. The profile means use all sealed "
        "rounds. The change column compares direction and equal estimates of the same sets.",
        "",
        "| Profile | Eastbound:westbound | Direction loss (m) | Direction minus equal (m) |",
        "|---|---:|---:|---:|",
    ])
    failure = summary["failure_diagnostics"]
    for row in failure["largest_direction_losses"]:
        sections.append(f"| {row['case_id']} | {row['direction_ratio']} | {row['mean_direction_loss_m']:.2f} | "
                        f"{row['mean_direction_minus_equal_m']:+.2f} |")
    harms = failure["largest_weighting_harms"]
    if harms:
        worst = harms[0]
        examples = ", ".join(
            f"{row['direction_counts']['east']} eastbound and {row['direction_counts']['west']} westbound"
            for row in worst["rounds"]
        )
        sections.extend([
            "",
            f"The largest directional weighting harm was {worst['mean_direction_minus_equal_m']:+.2f} m on "
            f"`{worst['case_id']}`. Its selected heading mix by round was {examples}.",
        ])
    fallback = len(failure["direction_fallback_rounds"])
    sections.extend([
        "",
        f"Direction calibration was infeasible in {fallback}/{summary['profiles'] * rounds} selective triple choices. "
        "The results identify those selections and retain the individual case interactions, weighted estimates and panel means.",
        "",
        "The experiment measures the accuracy of a subset estimate within these fixed simulated panels and a fixed model "
        "and reporting setup. The small asymmetric subgroups and shared map readings limit what the repeat analyses establish.",
        "",
    ])
    if summary["calls"] is not None and summary["total_cost_usd"] is not None:
        sections.extend([
            f"The frozen call ledger records {summary['calls']} provider calls at an estimated "
            f"${summary['total_cost_usd']:.4f} USD.",
            "",
        ])
    sections.extend([
        "With Python 3.12 and NumPy installed, run `python -m forecast_agents.budget_evaluation` from the repository "
        "root to regenerate the score and report offline.",
        "",
        "[Study protocol](protocol.json) · [Estimator protocol](estimator_protocol.json) · "
        "[Choice freeze](frozen_choices.json) · [Outcome release](outcome_manifest.json) · [Results](results.json)",
        "",
    ])
    sections.extend(["", "## Exact finite-menu controls", "",
        "The five- and six-case budgets use statistical controls only. Every value below averages absolute loss over eligible sets before averaging profiles. The geometry selector uses nearest-representative weights.", "",
        "| Cases | All sets | Uniform (m) | Direction-balanced, equal (m) | Direction-balanced, weighted (m) | Geometry (m) |",
        "|---:|---:|---:|---:|---:|---:|"])
    for k, controls in summary["control_mean_loss_m"].items():
        count = result["profiles"][0]["budgets"][k]["controls"]["uniform"]["equal"]["subset_count"]
        sections.append(f"| {k} | {count} | {controls['uniform']['equal']:.2f} | "
                        f"{controls['direction_balanced']['equal']:.2f} | "
                        f"{controls['direction_balanced']['direction']:.2f} | "
                        f"{controls['geometry_kmedoids']['geometry']:.2f} |")
    sections.extend(["", "[Geometry derivations](../../../docs/SCENARIO_GEOMETRY.md) · [Usage and timing](decision_audit.json)", ""])
    return "\n".join(sections)


def score(out):
    result = evaluate(out)
    content = json.dumps(result, indent=JSON_INDENT, allow_nan=False) + "\n"
    markdown = report(result)
    _write(out / "results.json", content)
    _write(out / "REPORT.md", markdown)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    result = score(args.out.resolve())
    print(f"Scored {result['summary']['profiles']} panels and {result['summary']['frozen_decisions']} frozen decisions.")
