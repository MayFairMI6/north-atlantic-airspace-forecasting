# SUBSTANTIVE: This criterion fixes the case selection used in the evaluation.
"""Rank triplets by issue-time balance for a heading-poststratified estimate."""

from __future__ import annotations

from collections import Counter
from collections.abc import Mapping, Sequence
from math import fsum
from statistics import fmean


def airspace_score(
    menu: Mapping[str, Mapping[str, str | float]], subset: Sequence[str]
) -> tuple[int, float, tuple[str, ...]]:
    """Return a lexicographic score, with smaller scores preferred.

    Both headings must be represented to estimate a mean over the full menu.
    Within each heading, compare the subset with the full set of cases in that
    heading. Give equal weight to four families: wind regime, flight level,
    airspace geometry (clearance and radius in km), and winds relative to track
    (alongwind and crosswind in m/s). Measure categorical imbalance by total
    variation and numeric imbalance by the absolute mean difference divided by
    the full within-heading range. A constant field contributes zero.

    Weight each heading's imbalance by its share of the full menu, as in
    poststratification. Matching these inputs preserves the mean of additive
    relationships in the balanced features. Only the issue-time candidate
    menu enters the score. Resolve ties at 12 decimal places by candidate ID.
    """
    selected = tuple(sorted(subset))
    if len(selected) != 3 or len(set(selected)) != 3:
        raise ValueError("A triplet must contain three distinct candidate IDs")

    rows_by_heading = {}
    selected_by_heading = {}
    for row in menu.values():
        rows_by_heading.setdefault(row["heading_deg"], []).append(row)
    for candidate_id in selected:
        row = menu[candidate_id]
        selected_by_heading.setdefault(row["heading_deg"], []).append(row)

    weighted_imbalances = []
    for heading, rows in rows_by_heading.items():
        chosen = selected_by_heading.get(heading)
        if not chosen:
            continue

        categorical_imbalances = []
        for field in ("wind", "level"):
            population_counts = Counter(row[field] for row in rows)
            selected_counts = Counter(row[field] for row in chosen)
            distance = 0.5 * fsum(
                abs(selected_counts[value] / len(chosen) - count / len(rows))
                for value, count in population_counts.items()
            )
            categorical_imbalances.append(distance)

        numeric_imbalances = []
        for field in ("clearance_km", "radius_km", "alongwind_mps", "crosswind_mps"):
            population = [float(row[field]) for row in rows]
            spread = max(population) - min(population)
            if spread:
                sample_mean = fmean(float(row[field]) for row in chosen)
                distance = abs(sample_mean - fmean(population)) / spread
            else:
                distance = 0.0
            numeric_imbalances.append(distance)

        # Average the two numeric fields within each family before weighting.
        imbalance = (fsum(categorical_imbalances) + 0.5 * fsum(numeric_imbalances)) / 4
        weighted_imbalances.append(len(rows) / len(menu) * imbalance)

    missing_headings = len(rows_by_heading) - len(selected_by_heading)
    return missing_headings, round(fsum(weighted_imbalances), 12), selected
