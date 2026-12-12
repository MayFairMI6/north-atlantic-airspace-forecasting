"""SUBSTANTIVE. Freeze and score finite-panel scenario estimators at budgets 2–6."""

import argparse
from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from itertools import combinations
import json
from math import fsum, isclose, isfinite
from pathlib import Path
from statistics import fmean

import numpy as np


OUTPUT = Path(__file__).resolve().parents[1] / "outputs" / "forecast_pilot"
DEVELOPMENT = OUTPUT / "atlantic_mixed_panel_routing_v1"
TRIPLETS = OUTPUT / "atlantic_three_scenario_v1"
DESTINATION = OUTPUT / "atlantic_weighting_v1"
# Enumerating all subsets through six cases also tests odd and even sizes beyond the live
# agents’ budgets. No additional model responses are needed.
BUDGETS = (2, 3, 4, 5, 6)
SELECTORS = ("uniform", "direction_balanced", "wind_balanced", "joint_balanced", "geometry_kmedoids")
WEIGHTS = ("equal", "direction", "wind", "joint", "geometry")
INTERACTION = "signed_flow_gap_turn_interaction_km"
# Treat round-off in marginal-weight constraints and geometric ties consistently when
# enumerating subsets. This threshold does not select an effect size.
TOLERANCE = 1e-10
MIN_BUDGET = 2
ARCHIVED_TRIPLET_BUDGET_KEY = "3"
FULL_CIRCLE_DEG = 360
METRES_PER_KM = 1_000
ARCHIVED_LOSS_DECIMAL_PLACES = 2
ARCHIVED_SELECTIVE_EQUAL_LOSS_M = 96.95
ARCHIVED_SELECTIVE_DIRECTION_LOSS_M = 15.14
JSON_INDENT = 2


@dataclass(frozen=True)
class Candidate:
    candidate_id: str
    heading_deg: float
    wind: str
    clearance_km: float
    radius_km: float


@dataclass(frozen=True)
class Menu:
    case_id: str
    boundary_id: str
    candidates: tuple[Candidate, ...]


@dataclass(frozen=True)
class WeightPlan:
    values: tuple[float, ...]
    feasible: bool
    applied_weight: str


@dataclass(frozen=True)
class SubsetPlan:
    selection: tuple[str, ...]
    weights: dict[str, WeightPlan]


@dataclass(frozen=True)
class BudgetPlan:
    menu: Menu
    budget: int
    subsets: tuple[SubsetPlan, ...]
    control_indices: dict[str, tuple[int, ...]]


def _read(path):
    return json.loads(path.read_text())


def _digest(path):
    return sha256(path.read_bytes()).hexdigest()


def _index(rows, key):
    result = {row[key]: row for row in rows}
    if len(result) != len(rows):
        raise ValueError(f"Duplicate {key} in the candidate records")
    return result


def load_menu(root, case_id):
    """Read only issue-time candidate metadata, with no access to outcome files."""
    folder = Path(root) / "inputs" / case_id
    menu = _read(folder / "menu.json")
    if menu["case_id"] != case_id:
        raise ValueError(f"Menu case ID differs from the requested case {case_id}")
    geometry = _read(folder / "geometry.json")
    clearances = _index(_read(folder / "clearance.json"), "candidate_id")
    candidates = _index(menu["candidates"], "candidate_id")
    regions = _index([region for case in geometry.values() for region in case["regions"]], "region_id")
    if not candidates or candidates.keys() != clearances.keys() or candidates.keys() != regions.keys():
        raise ValueError(f"Menu, geometry and clearances have different candidates in {case_id}")
    result = []
    for candidate_id, row in sorted(candidates.items()):
        candidate = Candidate(candidate_id, float(row["initial_bearing_deg"]) % FULL_CIRCLE_DEG, row["wind"],
                              float(clearances[candidate_id]["signed_clearance_km"]),
                              float(regions[candidate_id]["radius_km"]))
        if candidate.radius_km <= 0 or not all(map(isfinite, (candidate.heading_deg, candidate.clearance_km,
                                                              candidate.radius_km))):
            raise ValueError(f"Invalid issue-time geometry for {case_id}/{candidate_id}")
        result.append(candidate)
    return Menu(case_id, menu["boundary_id"], tuple(result))


def load_outcomes(root, menu):
    """Read and verify only the signed interaction outcomes used for scoring."""
    path = Path(root) / "unblinded_panels" / f"{menu.case_id}.json"
    panel = _read(path)
    data = _index(panel["candidates"], "candidate_id")
    if panel["case_id"] != menu.case_id or data.keys() != {row.candidate_id for row in menu.candidates}:
        raise ValueError(f"Panel does not match the issue-time menu for {menu.case_id}")
    outcomes = {}
    for candidate_id, row in data.items():
        cells = row["flow_cell_horizontal_error_km"]
        signed = (cells["turn_long"] - cells["turn_short"]) - (cells["straight_long"] - cells["straight_short"])
        if not isclose(signed, row[INTERACTION], abs_tol=TOLERANCE, rel_tol=0):
            raise ValueError(f"Outcome cells do not match the signed interaction for {menu.case_id}/{candidate_id}")
        outcomes[candidate_id] = signed
    return outcomes


def _feature_blocks(candidates, wind_levels):
    # Two components preserve circular bearing distances. Scaling the whole pair
    # by one dispersion gives heading one contribution to the geometry distance.
    radians = np.deg2rad([row.heading_deg for row in candidates])
    heading = np.column_stack((np.cos(radians), np.sin(radians)))
    wind = np.array([[row.wind == level for level in wind_levels] for row in candidates], dtype=float)
    if not np.all(wind.sum(axis=1) == 1):
        raise ValueError("An issue-time wind level is absent from the development geometry scaling")
    return {"heading": heading, "wind": wind,
            "signed_clearance_km": np.array([[row.clearance_km] for row in candidates]),
            "forecast_radius_km": np.array([[row.radius_km] for row in candidates])}


def fit_feature_scaling(menus):
    """Fit geometry units on issue-time features of the declared development menus."""
    candidates = [row for menu in menus for row in menu.candidates]
    if not candidates:
        raise ValueError("Feature scaling requires development candidates")
    wind_levels = sorted({row.wind for row in candidates})
    features = {}
    for key, block in _feature_blocks(candidates, wind_levels).items():
        center = np.mean(block, axis=0)
        spread = float(np.sqrt(np.mean(np.sum((block - center) ** 2, axis=1))))
        # An invariant development feature contributes zero distance on every panel.
        features[key] = {"center": center.tolist(), "scale": spread if spread > TOLERANCE else None}
    return {"wind_levels": wind_levels, "features": features}


def _geometry_distances(menu, scaling):
    columns = []
    for key, block in _feature_blocks(menu.candidates, scaling["wind_levels"]).items():
        standard = scaling["features"][key]
        if standard["scale"] is not None:
            columns.append((block - standard["center"]) / standard["scale"])
    if not columns:
        return np.zeros((len(menu.candidates), len(menu.candidates)))
    features = np.column_stack(columns)
    return np.linalg.norm(features[:, None] - features[None, :], axis=2)


def _dummies(values):
    return np.array([[value == level for value in values] for level in sorted(set(values))], dtype=float)


def _project_uniform(matrix, target):
    """Project uniform weights onto exact marginal totals and the nonnegative orthant."""
    size = matrix.shape[1]
    uniform = np.full(size, 1 / size)
    # A missing positive-mass level is infeasible regardless of the other margins.
    if np.any((matrix.sum(axis=1) == 0) & (target > 0)):
        return None

    def solve(support):
        columns = matrix[:, support]
        base = uniform[support]
        # The minimum-norm correction is the Euclidean projection onto the
        # equality constraints, including redundant rows for the two marginals.
        correction = np.linalg.lstsq(columns, target - columns @ base, rcond=None)[0]
        active = base + correction
        if not np.all(np.abs(columns @ active - target) <= TOLERANCE) or np.any(active < -TOLERANCE):
            return None
        weights = np.zeros(size)
        weights[support] = np.maximum(active, 0)
        weights /= weights.sum()
        return weights if np.all(np.abs(matrix @ weights - target) <= TOLERANCE) else None

    projected = solve(list(range(size)))
    if projected is not None:
        return tuple(float(value) for value in projected)
    # With at most six slots there are at most 62 proper nonempty faces. This
    # also detects joint constraints with attainable individual margins but no
    # jointly feasible set of nonnegative weights.
    feasible = (solve(list(support)) for count in range(1, size)
                for support in combinations(range(size), count))
    best = min((row for row in feasible if row is not None),
               key=lambda row: float(np.sum((row - uniform) ** 2)), default=None)
    return tuple(float(value) for value in best) if best is not None else None


class _PanelDesign:
    """Precompute the issue-time margins and distances shared across subsets."""

    def __init__(self, menu, scaling):
        self.ids = tuple(row.candidate_id for row in menu.candidates)
        self.direction = _dummies([row.heading_deg for row in menu.candidates])
        self.wind = _dummies([row.wind for row in menu.candidates])
        self.joint = np.vstack((self.direction, self.wind))
        self.direction_target = self.direction.mean(axis=1)
        self.wind_target = self.wind.mean(axis=1)
        self.joint_target = np.concatenate((self.direction_target, self.wind_target))
        self.distances = _geometry_distances(menu, scaling)

    def plan_subset(self, indices):
        uniform = (1 / len(indices),) * len(indices)
        weights = {"equal": WeightPlan(uniform, True, "equal")}
        for key, matrix, target in (("direction", self.direction, self.direction_target),
                                    ("wind", self.wind, self.wind_target), ("joint", self.joint, self.joint_target)):
            calibrated = _project_uniform(matrix[:, indices], target)
            if calibrated is not None:
                weights[key] = WeightPlan(calibrated, True, key)
            else:
                fallback = weights.get("direction", weights["equal"])
                weights[key] = WeightPlan(fallback.values, False, fallback.applied_weight)
        distances = self.distances[:, indices]
        closest = np.isclose(distances, distances.min(axis=1, keepdims=True), atol=TOLERANCE, rtol=0)
        # Each menu candidate contributes 1/N across its closest selected medoids.
        geometry = (closest / closest.sum(axis=1, keepdims=True)).mean(axis=0)
        weights["geometry"] = WeightPlan(tuple(float(value) for value in geometry), True, "geometry")
        return SubsetPlan(tuple(self.ids[index] for index in indices), weights)

    def balance_objectives(self, indices):
        # Use integer count discrepancies with the shared denominator N * k.
        # This avoids rounding away ties between equally representative subsets.
        population_size = len(self.ids)
        budget = len(indices)
        objectives = []
        for matrix in (self.direction, self.wind):
            gap = population_size * matrix[:, indices].sum(axis=1) - budget * matrix.sum(axis=1)
            objectives.append(int(gap @ gap))
        return (*objectives, sum(objectives))


def plan_budget(menu, budget, scaling):
    """Build all issue-time selection and weight plans before scoring outcomes."""
    if not MIN_BUDGET <= budget <= min(len(menu.candidates), max(BUDGETS)):
        raise ValueError("Budget must be in 2–6 and no larger than the menu")
    design = _PanelDesign(menu, scaling)
    indices = tuple(combinations(range(len(menu.candidates)), budget))
    objectives = [(*design.balance_objectives(group), float(design.distances[:, group].min(axis=1).sum()))
                  for group in indices]
    controls = {"uniform": tuple(range(len(indices)))}
    for family, costs in zip(SELECTORS[1:], zip(*objectives), strict=True):
        best = min(costs)
        controls[family] = tuple(index for index, cost in enumerate(costs)
                                 if isclose(cost, best, abs_tol=TOLERANCE, rel_tol=0))
    subsets = tuple(design.plan_subset(group) for group in indices)
    return BudgetPlan(menu, budget, subsets, controls)


def _panel_mean(menu, outcomes):
    if outcomes.keys() != {row.candidate_id for row in menu.candidates} or not all(map(isfinite, outcomes.values())):
        raise ValueError(f"Scoring requires one finite outcome per menu candidate for {menu.case_id}")
    return fmean(outcomes.values())


def _score_subset(subset, outcomes, mean):
    results = {}
    for name, plan in subset.weights.items():
        weights = dict(zip(subset.selection, plan.values, strict=True))
        estimate = fsum(weight * outcomes[candidate_id] for candidate_id, weight in weights.items())
        results[name] = {"weights": weights, "estimate_km": estimate, "loss_km": abs(estimate - mean),
                         "feasible": plan.feasible, "applied_weight": plan.applied_weight}
    return {"selection": list(subset.selection), "weights": results}


def score_selection(menu, candidate_ids, outcomes, scaling):
    """Score an externally selected subset under the same five estimators."""
    selection = tuple(candidate_ids)
    selected = set(selection)
    indices = tuple(index for index, row in enumerate(menu.candidates) if row.candidate_id in selected)
    if not MIN_BUDGET <= len(selection) <= max(BUDGETS) or len(indices) != len(selection) or len(selected) != len(selection):
        raise ValueError("Selection must have 2–6 distinct issue-time candidate IDs")
    design = _PanelDesign(menu, scaling)
    return _score_subset(design.plan_subset(indices), outcomes, _panel_mean(menu, outcomes))


def score_budget(plan, outcomes):
    """Compute expected absolute loss over each frozen subset distribution."""
    mean = _panel_mean(plan.menu, outcomes)
    rows = [_score_subset(subset, outcomes, mean) for subset in plan.subsets]
    controls = {}
    for selector, indices in plan.control_indices.items():
        scores = {}
        for weight in WEIGHTS:
            variants = [rows[index]["weights"][weight] for index in indices]
            scores[weight] = {"mean_loss_km": fmean(row["loss_km"] for row in variants),
                              "subset_count": len(variants),
                              "infeasible_count": sum(not row["feasible"] for row in variants),
                              "applied_weight_counts": dict(Counter(row["applied_weight"] for row in variants))}
        controls[selector] = scores
    # Outcome-dependent equal-weight hindsight is a diagnostic lower bound for
    # equal-weight selection. It is excluded from selecting a deployable control.
    best = min(rows, key=lambda row: (row["weights"]["equal"]["loss_km"], row["selection"]))
    oracle = {"selection": best["selection"],
              **{key: best["weights"]["equal"][key] for key in ("loss_km", "estimate_km")}}
    return {"case_id": plan.menu.case_id, "budget": plan.budget, "panel_mean_km": mean,
            "subsets": rows, "controls": controls, "hindsight": oracle}


def _development_profiles(menus, scaling, triplet_choices):
    # Freeze every development subset and its weights before opening its outcomes.
    planned = {menu.case_id: {budget: plan_budget(menu, budget, scaling) for budget in BUDGETS}
               for menu in menus}
    rows = []
    for menu in menus:
        outcomes = load_outcomes(DEVELOPMENT, menu)
        budgets = {}
        for budget, plan in planned[menu.case_id].items():
            result = score_budget(plan, outcomes)
            budgets[str(budget)] = {"subset_count": len(plan.subsets), "controls": result["controls"],
                                    "hindsight": result["hindsight"]}
        archive = {arm: score_selection(menu, choice["selection"], outcomes, scaling)
                   for arm, choice in triplet_choices[menu.case_id].items()}
        rows.append({"case_id": menu.case_id, "boundary_id": menu.boundary_id,
                     "panel_mean_km": _panel_mean(menu, outcomes), "budgets": budgets,
                     "archived_live_analyst_triplets": archive})
    return rows


def _development_summary(profiles):
    summaries = {}
    for budget in BUDGETS:
        rows = [profile["budgets"][str(budget)] for profile in profiles]
        controls = {}
        for selector in SELECTORS:
            scores = {}
            for weight in WEIGHTS:
                cells = [row["controls"][selector][weight] for row in rows]
                scores[weight] = {"mean_loss_km": fmean(cell["mean_loss_km"] for cell in cells),
                                  "subset_count": sum(cell["subset_count"] for cell in cells),
                                  "infeasible_count": sum(cell["infeasible_count"] for cell in cells)}
            controls[selector] = scores
        summaries[str(budget)] = {"controls": controls,
                                  "mean_hindsight_equal_loss_km": fmean(row["hindsight"]["loss_km"] for row in rows)}
    return summaries


def _freeze_comparators(summary):
    comparators = {}
    for budget, result in summary.items():
        simple = [(selector, weight, result["controls"][selector][weight]["mean_loss_km"])
                  for selector in SELECTORS[:-1] for weight in WEIGHTS[:-1]]
        minimum = min(loss for _, _, loss in simple)
        selector, weight, loss = next(row for row in simple if row[2] <= minimum + TOLERANCE)
        comparators[budget] = {"selector": selector, "weight": weight, "development_mean_loss_km": loss}
    return comparators


def _triplet_reproduction(profiles, summary):
    previous = _read(TRIPLETS / "live_analyst_results.json")
    archive = {}
    for arm in ("luna_only", "selective_astra"):
        cells = [profile["archived_live_analyst_triplets"][arm]["weights"] for profile in profiles]
        archive[arm] = {weight: {"mean_loss_km": fmean(cell[weight]["loss_km"] for cell in cells),
                                 "infeasible_count": sum(not cell[weight]["feasible"] for cell in cells)}
                        for weight in WEIGHTS}
        if not isclose(archive[arm]["equal"]["mean_loss_km"], previous["mean_loss"][arm],
                       rel_tol=0, abs_tol=TOLERANCE):
            raise ValueError(f"The equal-weight archived triplet result did not reproduce for {arm}")
    direction = summary[ARCHIVED_TRIPLET_BUDGET_KEY]["controls"]["direction_balanced"]
    selective = archive["selective_astra"]
    if (round(METRES_PER_KM * selective["equal"]["mean_loss_km"], ARCHIVED_LOSS_DECIMAL_PLACES),
        round(METRES_PER_KM * selective["direction"]["mean_loss_km"], ARCHIVED_LOSS_DECIMAL_PLACES)) != (
            ARCHIVED_SELECTIVE_EQUAL_LOSS_M, ARCHIVED_SELECTIVE_DIRECTION_LOSS_M):
        raise ValueError("The archived selective triplet reweighting did not reproduce")
    return {"archived_live_analyst_triplets": archive,
            "exact_uniform_most_direction_balanced_triplets": {
                weight: {**direction[weight], "subsets_per_case": direction[weight]["subset_count"] // len(profiles)}
                for weight in ("equal", "direction")}}


def _dev_source_hashes(menus):
    paths = [DEVELOPMENT / "input_manifest.json", TRIPLETS / "live_analyst_choices.json",
             TRIPLETS / "live_analyst_results.json"]
    for menu in menus:
        paths.extend(DEVELOPMENT / "inputs" / menu.case_id / name for name in
                     ("menu.json", "clearance.json", "geometry.json"))
        paths.append(DEVELOPMENT / "unblinded_panels" / f"{menu.case_id}.json")
    return {path.relative_to(OUTPUT).as_posix(): _digest(path) for path in paths}


def freeze_development(destination=DESTINATION):
    """Use only the fixed archived development sources to freeze the fresh comparator."""
    destination = Path(destination)
    protocol_path = destination / "estimator_protocol.json"
    results_path = destination / "development_results.json"
    frozen_at = (_read(protocol_path)["frozen_at_utc"] if protocol_path.exists()
                 else datetime.now(timezone.utc).isoformat(timespec="seconds"))
    case_ids = _read(DEVELOPMENT / "input_manifest.json")["profile_order"]
    menus = [load_menu(DEVELOPMENT, case_id) for case_id in case_ids]
    scaling = fit_feature_scaling(menus)
    triplets_path = TRIPLETS / "live_analyst_choices.json"
    if _digest(triplets_path) != _read(TRIPLETS / "live_analyst_results.json")["choice_sha256"]:
        raise ValueError("The archived live triplet choices differ from their registered digest")
    profiles = _development_profiles(menus, scaling, _read(triplets_path))
    summary = _development_summary(profiles)
    results = {"units": "km", "development_case_order": case_ids, "profiles": profiles,
               "summary_by_budget": summary, "triplet_reproduction": _triplet_reproduction(profiles, summary)}
    result_bytes = (json.dumps(results, indent=JSON_INDENT, allow_nan=False) + "\n").encode()
    protocol = {
        "protocol_id": "atlantic-weighting-v1",
        "frozen_at_utc": frozen_at,
        "budgets": list(BUDGETS),
        "development_case_order": case_ids,
        "development_artifact_sha256": _dev_source_hashes(menus),
        "development_results_sha256": sha256(result_bytes).hexdigest(),
        "estimator_source_sha256": _digest(Path(__file__)),
        "target": "Equally weighted panel mean of the signed report-gap by turn interaction in km.",
        "loss": "Absolute estimation error in km, averaged first over exact subsets and then equally over cases.",
        "selector_order": list(SELECTORS),
        "weight_order": list(WEIGHTS),
        "selector_rules": {
            "uniform": "Uniform over all distinct unordered k-subsets.",
            "direction_balanced": "Uniform over k-subsets minimizing the sum of squared direction proportion gaps against the menu.",
            "wind_balanced": "Uniform over k-subsets minimizing the sum of squared wind proportion gaps against the menu.",
            "joint_balanced": "Uniform over k-subsets minimizing the sum of the two separate balance objectives.",
            "geometry_kmedoids": "Uniform over k-subsets minimizing the sum of Euclidean distances from menu candidates to their closest selected candidate.",
        },
        "weight_rules": {
            "equal": "Each selected candidate receives 1/k.",
            "direction": "Project the equal weights onto exact menu direction mass and nonnegativity.",
            "wind": "Project the equal weights onto exact menu wind mass and nonnegativity.",
            "joint": "Project the equal weights onto both sets of exact menu marginal masses and nonnegativity.",
            "geometry": "Assign each menu candidate's 1/N mass to its closest selected candidate, splitting ties equally.",
        },
        "categorical_fields": {"direction": "initial_bearing_deg modulo 360", "wind": "wind"},
        "projection": "Minimize sum of squared differences from 1/k. Include zero weights. Search all active faces when the equality projection fails nonnegativity.",
        "infeasible": "Preserve the infeasible flag for the requested weighting. Apply direction weights when feasible, else equal weights.",
        "feature_definition": "Circular cosine/sine of heading, one-hot wind regime, signed clearance in km, and forecast radius in km. Center each block by the pooled development mean, scale by its development root mean squared Euclidean deviation, and omit blocks with zero spread.",
        "feature_scaling_case_order": case_ids,
        "feature_scaling": scaling,
        "absolute_numerical_tolerance": TOLERANCE,
        "hindsight": "Lowest equal-weight loss over all k-subsets using known outcomes, with canonical candidate IDs breaking exact ties. Excluded from primary comparator selection.",
        "comparator_rule": "Choose the smallest development mean absolute loss from the first four selectors crossed with the first four weights for each budget. For differences within the numerical tolerance, use selector and then weight order. Apply the frozen pair unchanged on fresh cases.",
        "comparators": _freeze_comparators(summary),
        "outcome_separation": "Menu readers and weight planning accept only issue-time records. The feature scaling and comparator family choice use only the eight archived development cases. Outcome files enter the pipeline after selection and weight planning to score signed interaction loss.",
    }
    protocol_bytes = (json.dumps(protocol, indent=JSON_INDENT, allow_nan=False) + "\n").encode()
    destination.mkdir(parents=True, exist_ok=True)
    artifacts = ((results_path, result_bytes), (protocol_path, protocol_bytes))
    for path, contents in artifacts:
        if path.exists() and path.read_bytes() != contents:
            raise RuntimeError(f"Frozen development artifact differs from the current calculation: {path}")
    for path, contents in artifacts:
        if not path.exists():
            with path.open("xb") as artifact:
                artifact.write(contents)
    return protocol, results


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=["freeze-development"])
    parser.add_argument("--out", type=Path, default=DESTINATION)
    args = parser.parse_args()
    frozen, development = freeze_development(args.out)
    for budget, comparator in frozen["comparators"].items():
        print(f"Budget {budget}  {comparator['selector']} + {comparator['weight']}  "
              f"{METRES_PER_KM * comparator['development_mean_loss_km']:.2f} m")
