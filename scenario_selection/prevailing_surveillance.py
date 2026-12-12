"""Rank three-case subsets using surveillance and wind metadata only.

PROCEDURAL: This score selects cases for evaluation. It does not compute
forecast errors or make use of observed or simulated forecast outcomes.
"""

from collections import defaultdict
from itertools import combinations
from math import dist, fsum, sqrt


def surveillance_score(menu, subset):
    """Return conditional distribution discrepancy, with smaller scores preferred.

    A represented heading receives its share of the full menu in the scoring
    objective. A penalty of one per missing heading makes coverage take
    priority over within-heading fit, whose total contribution is at most one.

    Within each heading, compare the joint distributions of steady/gusty
    conditions, signed wind vectors, clearance, turn radius, and level. The
    distance assigns half of the squared budget to wind, 40% to horizontal
    geometry, and 10% to flight level. Gust status gets most of the wind budget
    because a steady and gusty run can share the same background wind vector.
    Normalize the wind vectors by their menu diameter to preserve their common
    physical units, and normalize clearance and radius by their own ranges.
    Level is categorical. The shared report schedule adds no case distinction.

    Half the empirical energy distance penalizes both shifts in the center
    and loss of spread. It also accounts for how wind and geometry are paired.
    Exact ties may be broken by lexicographic order of sorted candidate IDs.
    """
    chosen = set(subset)
    if len(chosen) != 3 or not chosen.issubset(menu):
        raise ValueError("Select three distinct candidate IDs from the menu.")

    by_heading = defaultdict(list)
    for candidate_id in sorted(menu):
        by_heading[menu[candidate_id]["heading_deg"]].append(candidate_id)

    wind_vectors = {
        candidate_id: (case["alongwind_mps"], case["crosswind_mps"])
        for candidate_id, case in menu.items()
    }
    wind_scale = max(
        (dist(a, b) for a, b in combinations(wind_vectors.values(), 2)),
        default=0,
    ) or 1
    geometry_keys = ("clearance_km", "radius_km")
    geometry_scales = {}
    for key in geometry_keys:
        values = [case[key] for case in menu.values()]
        geometry_scales[key] = max(values) - min(values) or 1

    def case_distance(left_id, right_id):
        left, right = menu[left_id], menu[right_id]
        wind_delta = dist(wind_vectors[left_id], wind_vectors[right_id]) / wind_scale
        geometry_delta = fsum(
            ((left[key] - right[key]) / geometry_scales[key]) ** 2
            for key in geometry_keys
        )
        return sqrt(
            0.375 * (left["wind"] != right["wind"])
            + 0.125 * wind_delta**2
            + 0.2 * geometry_delta
            + 0.1 * (left["level"] != right["level"])
        )

    def mean_distance(left_ids, right_ids):
        return fsum(
            case_distance(left_id, right_id)
            for left_id in left_ids
            for right_id in right_ids
        ) / (len(left_ids) * len(right_ids))

    terms = []
    for full in by_heading.values():
        selected = [candidate_id for candidate_id in full if candidate_id in chosen]
        if not selected:
            terms.append(1.0)
            continue
        discrepancy = (
            mean_distance(full, selected)
            - 0.5 * mean_distance(full, full)
            - 0.5 * mean_distance(selected, selected)
        )
        terms.append(len(full) / len(menu) * max(0.0, discrepancy))
    return fsum(terms)
