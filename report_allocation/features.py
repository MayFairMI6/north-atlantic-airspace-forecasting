"""What a controller knows before requesting extra reports.

Every quantity here uses only the sparse reporting state, so a policy that
reads it never sees the withheld report or the truth.  The same table feeds
the fixed rules and the agent prompts.
"""
import numpy as np

from .conflicts import LEVEL_TOLERANCE_FT, NM, closest_approach
from .forecasts import SPARSE, constant_velocity, latest_report


def aircraft_table(windows):
    t_last, p_last, velocity, _ = latest_report(windows, SPARSE)
    now = constant_velocity(windows, SPARSE, np.zeros(len(windows)))
    heading = (np.degrees(np.arctan2(velocity[:, 0], velocity[:, 1])) + 360.0) % 360.0
    return {
        "report_age_min": -t_last / 60.0,
        "estimated_xy_km": now / 1000.0,
        "ground_speed_kt": np.linalg.norm(velocity, axis=1) * 3600.0 / NM,
        "track_deg": heading,
        "flight_level": np.round(windows.altitude_ft / 100.0).astype(int),
        "look_ahead_min": windows.horizon_s / 60.0,
    }


def pair_table(windows, forecaster, *, separation_nm, screen_km=400.0):
    """Same-level pairs with sparse-state geometry and forecast conflict share."""
    n = len(windows)
    separation = separation_nm * NM
    i, j = np.triu_indices(n, 1)
    same = np.abs(windows.altitude_ft[i] - windows.altitude_ft[j]) < LEVEL_TOLERANCE_FT
    t_last, p_last, velocity, _ = latest_report(windows, SPARSE)
    now = constant_velocity(windows, SPARSE, np.zeros(n))
    d_now = np.linalg.norm(now[i] - now[j], axis=1)
    keep = same & (d_now < screen_km * 1000.0)
    i, j = i[keep], j[keep]
    horizon = np.minimum(windows.horizon_s[i], windows.horizon_s[j])
    rel = now[i] - now[j]
    relv = velocity[i] - velocity[j]
    cpa, t_cpa = closest_approach(rel, relv, horizon)
    closure = -np.sum(rel * relv, axis=1) / np.maximum(np.linalg.norm(rel, axis=1), 1.0)
    start, draw_v = forecaster.draw_paths(windows, SPARSE)
    share = np.empty(len(i))
    for q in range(len(i)):
        rs = start[i[q]][:, None] - start[j[q]][None]
        rv = draw_v[i[q]][:, None] - draw_v[j[q]][None]
        share[q] = np.mean(closest_approach(rs, rv, horizon[q])[0] < separation)
    return {
        "i": i, "j": j,
        "distance_now_nm": d_now[keep] / NM,
        "predicted_min_nm": cpa / NM,
        "minutes_to_min": t_cpa / 60.0,
        "closure_kt": closure * 3600.0 / NM,
        "conflict_share": share,
    }


def developing_pairs(pairs, separation_nm):
    """Pairs whose estimated distance now is still outside the threshold.

    Pairs already inside need no forecast and are not scored, so a rule that
    ranks by closest approach must leave them out or it spends its reports there.
    """
    keep = pairs["distance_now_nm"] >= separation_nm
    return {name: values[keep] for name, values in pairs.items()}
