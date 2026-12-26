"""Stacked traffic snapshots built from recorded windows.

The recorded cohorts are thin: in the saved windows a median of one aircraft
is in view at a time.  A snapshot therefore stacks windows recorded on
different UTC days at nearly the same time of day, each at its own recorded
position, level and cutoff.  Matching the time of day keeps the daily
direction of North Atlantic flow (the windows' own east/west mix at that hour),
and taking at most one window per day avoids stacking an airframe on itself.

Stacked snapshots are denser than any single recorded day and the encounters
in them did not happen.  What stays real is each aircraft's motion, its report
timing and the forecast errors that follow from them.
"""
import numpy as np

DEFAULT_AIRCRAFT = 24
DEFAULT_HOUR_BAND = 1.0


def hour_distance(a, b):
    d = np.abs(a - b) % 24.0
    return np.minimum(d, 24.0 - d)


def build(windows, count, *, aircraft=DEFAULT_AIRCRAFT, hour_band=DEFAULT_HOUR_BAND, seed=0,
          min_aircraft=8):
    """Return a list of index arrays, one per snapshot, reproducible from seed."""
    rng = np.random.default_rng(seed)
    hours, days = windows.hour_of_day, windows.utc_day
    snapshots, attempts = [], 0
    while len(snapshots) < count:
        attempts += 1
        if attempts > 50 * count:
            raise RuntimeError("Too few windows for the requested snapshots.")
        anchor = rng.integers(len(windows))
        near = np.flatnonzero(hour_distance(hours, hours[anchor]) <= hour_band)
        rng.shuffle(near)
        _, first = np.unique(days[near], return_index=True)
        chosen = near[np.sort(first)]
        rng.shuffle(chosen)
        chosen = chosen[:aircraft]
        if len(chosen) >= min_aircraft:
            snapshots.append(np.sort(chosen))
    return snapshots
