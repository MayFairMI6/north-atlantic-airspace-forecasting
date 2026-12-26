"""SUBSTANTIVE: resample UTC days to bound policy differences.

A stacked snapshot mixes windows from many days, and one day's aircraft can
appear in many snapshots, so snapshots are not independent.  This is the
pigeonhole (two-way) bootstrap: draw days with replacement and weight every
pair by the product of its two days' counts.
"""
import numpy as np

RESAMPLES = 2000


def day_bootstrap(day_i, day_j, values, *, resamples=RESAMPLES, seed=0):
    """95% interval for sum(weight * value) rescaled to the observed pair count.

    day_i, day_j: (q,) integer UTC days of each pair's aircraft.
    values: (q,) paired per-pair difference, e.g. agent caught minus rule caught.
    Returns (total, low, high) in pairs.
    """
    values = np.asarray(values, float)
    days, codes = np.unique(np.concatenate([day_i, day_j]), return_inverse=True)
    a, b = codes[: len(values)], codes[len(values):]
    rng = np.random.default_rng(seed)
    nonzero = np.flatnonzero(values)
    totals = np.empty(resamples)
    for r in range(resamples):
        count = np.bincount(rng.integers(len(days), size=len(days)), minlength=len(days)).astype(float)
        weight = count[a] * count[b]
        total_weight = weight.sum()
        totals[r] = (weight[nonzero] @ values[nonzero]) * len(values) / total_weight if total_weight else 0.0
    low, high = np.quantile(totals, [0.025, 0.975])
    return float(values.sum()), float(low), float(high)
