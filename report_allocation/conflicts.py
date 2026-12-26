"""Near-conflict truth and forecast flags for one snapshot.

Near-conflict (a distance proxy, not the full set of North Atlantic
separation rules): two aircraft within ``LEVEL_TOLERANCE_FT`` vertically whose
horizontal distance falls below ``separation_m`` between the decision time and
the earlier of their next recorded reports.  Pairs already closer than the
threshold at decision time are visible without any forecast and are left out
of scoring; they are counted separately.

Truth paths run straight from each aircraft's cutoff report to its next
recorded report.  What an aircraft did between those reports was not
recorded, so the straight line is the same convention the repository's
reporting-gap study uses.

A pair is flagged when the share of forecast draw pairs (every draw of one
aircraft against every draw of the other) that come within the threshold
reaches ``flag_probability``.  Each aircraft's draws depend on whether it got
an extra report, so each pair has four flag probabilities, indexed by
2 * extra(i) + extra(j).
"""
from dataclasses import dataclass

import numpy as np

from .forecasts import EXTRA, SPARSE, truth_paths

NM = 1852.0
DEFAULT_SEPARATION_NM = 50.0
LEVEL_TOLERANCE_FT = 1000.0
DEFAULT_FLAG_PROBABILITY = 0.2


def closest_approach(rel_start, rel_velocity, horizon):
    """Minimum distance and its time for straight relative motion on [0, horizon]."""
    speed2 = np.sum(rel_velocity ** 2, axis=-1)
    t = -np.sum(rel_start * rel_velocity, axis=-1) / np.where(speed2 > 0, speed2, 1.0)
    t = np.clip(np.where(speed2 > 0, t, 0.0), 0.0, horizon)
    gap = rel_start + rel_velocity * t[..., None]
    return np.linalg.norm(gap, axis=-1), t


def first_loss_time(rel_start, rel_velocity, separation, horizon):
    """Earliest time distance drops below separation, or nan."""
    a = np.sum(rel_velocity ** 2, axis=-1)
    b = 2 * np.sum(rel_start * rel_velocity, axis=-1)
    c = np.sum(rel_start ** 2, axis=-1) - separation ** 2
    disc = b * b - 4 * a * c
    with np.errstate(invalid="ignore", divide="ignore"):
        t = (-b - np.sqrt(disc)) / (2 * a)
    ok = (disc >= 0) & (a > 0) & (t >= 0) & (t <= horizon)
    return np.where(ok, t, np.nan)


@dataclass(frozen=True)
class SnapshotScore:
    """Scorable pairs of one snapshot, local aircraft indices."""

    aircraft: int
    pairs: np.ndarray            # (q, 2)
    developing: np.ndarray       # (q,) true near-conflict
    probability: np.ndarray      # (q, 4) flag probability by extra-report pattern
    loss_time_s: np.ndarray      # (q,) first true loss time, nan if none
    visible_pairs: int           # same-level pairs already inside the threshold
    flag_probability: float

    def flags(self, extra):
        """Boolean flags for an extra-report mask over the snapshot's aircraft."""
        extra = np.asarray(extra, bool)
        pattern = 2 * extra[self.pairs[:, 0]] + extra[self.pairs[:, 1]]
        return self.probability[np.arange(len(self.pairs)), pattern] >= self.flag_probability

    def outcome(self, extra):
        flagged = self.flags(extra)
        return int(np.sum(flagged & self.developing)), int(np.sum(flagged & ~self.developing))

    def relevant_aircraft(self):
        """Aircraft whose extra report can change at least one flag."""
        flags = self.probability >= self.flag_probability
        changes = flags.any(axis=1) != flags.all(axis=1)
        return np.unique(self.pairs[changes].ravel())


def score_snapshot(windows, forecaster, *, separation_nm=DEFAULT_SEPARATION_NM,
                   flag_probability=DEFAULT_FLAG_PROBABILITY, screen_km=400.0, track=None):
    """Scorable pairs and flag probabilities for windows forming one snapshot.

    track: optional (time_s (steps,), xy (n, steps, 2)) known positions from the
    decision onward, used as truth in place of the straight line between reports.
    """
    n = len(windows)
    separation = separation_nm * NM
    i, j = np.triu_indices(n, 1)
    same_level = np.abs(windows.altitude_ft[i] - windows.altitude_ft[j]) < LEVEL_TOLERANCE_FT
    start, velocity = truth_paths(windows)
    rel0 = start[i] - start[j]
    d0 = np.linalg.norm(rel0, axis=-1)
    # Aircraft farther apart than the screen cannot close inside the windows used here.
    near = same_level & (d0 < screen_km * 1000.0)
    visible = int(np.sum(near & (d0 < separation)))
    keep = near & (d0 >= separation)
    i, j = i[keep], j[keep]
    horizon = np.minimum(windows.horizon_s[i], windows.horizon_s[j])
    relv = velocity[i] - velocity[j]
    cpa, _ = closest_approach(rel0[keep], relv, horizon)
    developing = cpa < separation
    loss = first_loss_time(rel0[keep], relv, separation, horizon)
    if track is not None:
        time_s, xy = track
        distance = np.linalg.norm(xy[i] - xy[j], axis=-1)                # (q, steps)
        inside = (distance < separation) & (time_s[None] <= horizon[:, None])
        developing = inside.any(axis=1)
        loss = np.where(developing, time_s[inside.argmax(axis=1)], np.nan)

    paths = {state: forecaster.draw_paths(windows, state) for state in (SPARSE, EXTRA)}
    probability = np.zeros((len(i), 4))
    for column, (si, sj) in enumerate([(SPARSE, SPARSE), (SPARSE, EXTRA), (EXTRA, SPARSE), (EXTRA, EXTRA)]):
        (s_i, v_i), (s_j, v_j) = paths[si], paths[sj]
        for q in range(len(i)):
            rel_s = s_i[i[q]][:, None, :] - s_j[j[q]][None, :, :]
            rel_v = v_i[i[q]][:, None, :] - v_j[j[q]][None, :, :]
            dist, _ = closest_approach(rel_s, rel_v, horizon[q])
            probability[q, column] = np.mean(dist < separation)
    return SnapshotScore(n, np.stack([i, j], axis=1).reshape(-1, 2), developing, probability,
                         loss, visible, flag_probability)
