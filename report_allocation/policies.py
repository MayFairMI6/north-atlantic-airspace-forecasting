"""Baseline allocations of extra reports: fixed rules, random and hindsight best.

A policy returns a boolean mask over a snapshot's aircraft with exactly
``budget`` aircraft selected (fewer only when the snapshot is smaller).
Rules read only the sparse-state tables from ``features``.
"""
from itertools import combinations
from math import comb

import numpy as np

EXACT_LIMIT = 400_000


def _top(score, budget):
    """Mask of the budget highest scores; ties broken by index for reproducibility."""
    order = np.lexsort((np.arange(len(score)), -np.asarray(score, float)))
    mask = np.zeros(len(score), bool)
    mask[order[:budget]] = True
    return mask


def _per_aircraft(pairs, values, n, reduce, empty):
    out = np.full(n, empty, float)
    for i, j, v in zip(pairs["i"], pairs["j"], values):
        out[i] = reduce(out[i], v)
        out[j] = reduce(out[j], v)
    return out


def rule_closest(aircraft, pairs, budget):
    """Fixed rule: aircraft in the closest predicted same-level approach first."""
    n = len(aircraft["report_age_min"])
    closest = _per_aircraft(pairs, pairs["predicted_min_nm"], n, min, np.inf)
    return _top(-closest, budget)


def rule_oldest(aircraft, pairs, budget):
    """Oldest latest report first."""
    return _top(aircraft["report_age_min"], budget)


def rule_risk(aircraft, pairs, budget):
    """Highest sparse-state forecast conflict share first."""
    n = len(aircraft["report_age_min"])
    risk = _per_aircraft(pairs, pairs["conflict_share"], n, max, 0.0)
    return _top(risk, budget)


def rule_borderline(aircraft, pairs, budget, flag_probability=0.2):
    """Pairs whose sparse-state share sits nearest the flag threshold first."""
    n = len(aircraft["report_age_min"])
    near = -np.abs(np.asarray(pairs["conflict_share"]) - flag_probability)
    score = _per_aircraft(pairs, np.where(np.asarray(pairs["conflict_share"]) > 0, near, -np.inf), n, max, -np.inf)
    return _top(score, budget)


RULES = {
    "closest_approach": rule_closest,
    "oldest_report": rule_oldest,
    "forecast_risk": rule_risk,
    "borderline_risk": rule_borderline,
}


def random_outcome(score, budget, *, draws=200, seed=0):
    """Mean true and false flags over random allocations."""
    rng = np.random.default_rng(seed)
    n = score.aircraft
    hits = []
    for _ in range(draws):
        mask = np.zeros(n, bool)
        mask[rng.choice(n, size=min(budget, n), replace=False)] = True
        hits.append(score.outcome(mask))
    return tuple(np.mean(hits, axis=0))


def best_allocation(score, budget):
    """Most true flags in hindsight, then fewest false flags; exact when feasible."""
    n = score.aircraft
    relevant = score.relevant_aircraft()
    size = min(budget, len(relevant))
    best = (score.outcome(np.zeros(n, bool)), np.zeros(n, bool))
    if size == 0:
        return best[1], True
    exact = comb(len(relevant), size) <= EXACT_LIMIT
    if exact:
        candidates = combinations(relevant.tolist(), size)
    else:  # greedy on true flags, then false flags
        chosen = []
        for _ in range(size):
            options = [k for k in relevant if k not in chosen]
            gains = []
            for k in options:
                mask = np.zeros(n, bool)
                mask[chosen + [k]] = True
                tp, fp = score.outcome(mask)
                gains.append((tp, -fp))
            chosen.append(options[int(max(range(len(options)), key=lambda x: gains[x]))])
        candidates = [tuple(chosen)]
    key = lambda out: (out[0], -out[1])
    for combo in candidates:
        mask = np.zeros(n, bool)
        mask[list(combo)] = True
        out = score.outcome(mask)
        if key(out) > key(best[0]):
            best = (out, mask)
    return best[1], exact


def pad(mask, budget, rng=None):
    """Spend the remaining budget on unselected aircraft (does not change flags)."""
    mask = mask.copy()
    free = np.flatnonzero(~mask)
    need = min(budget, len(mask)) - int(mask.sum())
    if need > 0:
        mask[free[:need]] = True
    return mask
