"""SUBSTANTIVE: hold out interval-observed crossings of the Gander–Shanwick boundary."""

import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import numpy as np
from pyproj import Geod

from audit_atlantic_adsc import positions

MERIDIAN = -30
# A one-degree buffer at either end excludes the neighbouring control areas.
LAT_LIMITS = (46., 60.)
ALTITUDE_FT = (28_500., 42_000.)
ARC_M_PER_DEGREE = np.pi * 6_371_000 / 180
GAP_S = 1800
VERIFY_S = 2700
TRIGGER_KM = 180
SPLIT_TIMES = ('2023-08-17', '2023-09-14')
GEOD = Geod(ellps='WGS84')


def get_reports(source):
    by_plane = defaultdict(dict)
    conflicts = defaultdict(set)
    for plane, t, lat, lon, altitude, station in positions(source):
        if LAT_LIMITS[0] <= lat <= LAT_LIMITS[1] and -40 <= lon <= -20 and ALTITUDE_FT[0] <= altitude <= ALTITUDE_FT[1]:
            row = by_plane[plane].get(t)
            point = (lat, lon, altitude)
            if row is not None and row[:3] != point:
                conflicts[plane].add(t)
            by_plane[plane][t] = (*point, station)
    for plane, by_time in sorted(by_plane.items()):
        rows = sorted((t, *row) for t, row in by_time.items() if t not in conflicts[plane])
        if len(rows) < 2:
            continue
        values = np.asarray([r[:4] for r in rows], float)
        dt = np.diff(values[:, 0])
        _, _, ds = GEOD.inv(values[:-1, 2], values[:-1, 1], values[1:, 2], values[1:, 1])
        # Breaking at gaps and implausible ground speeds stops linking separate trips.
        breaks = np.flatnonzero((dt > GAP_S) | (ds / dt > 380) | (ds / dt < 110)) + 1
        for session in np.split(np.arange(len(values)), breaks):
            if len(session) >= 2:
                yield plane, values[session]


def find_triggers(series):
    """Each valid prefix can trigger once per continuous report session."""
    t, lat, lon, _alt = series.T
    # Any straddle is a fact about sampled positions. Later code only scores a
    # prospectively eligible trigger with a continuously observed bracket.
    straddles = np.flatnonzero(((lon[:-1] < MERIDIAN) & (lon[1:] > MERIDIAN)) |
                               ((lon[:-1] > MERIDIAN) & (lon[1:] < MERIDIAN)))
    for i in range(2, len(series)):
        side = np.sign(lon[i] - MERIDIAN)
        prefix = lon[i-2:i+1]
        if side == 0 or np.any((prefix - MERIDIAN) * side <= 0):
            continue
        if np.any(np.diff(prefix) * side >= 0):
            continue
        degree_scale = ARC_M_PER_DEGREE * np.cos(np.deg2rad(lat[i]))
        distance_km = abs(lon[i] - MERIDIAN) * degree_scale / 1000
        if not 0 < distance_km <= TRIGGER_KM:
            continue
        velocity_pair = (lon[i] - lon[i-1]) / (t[i] - t[i-1])
        past_time = t[i-2:i+1] - t[i]
        centered = past_time - past_time.mean()
        velocity_fit = centered @ (prefix - prefix[-1]) / (centered @ centered)
        # The three points are on one side and move monotonically toward 30 W.
        # Constant velocity is evaluated in longitude because the boundary is a meridian.
        estimate = [(MERIDIAN - lon[i]) / velocity_pair, (MERIDIAN - lon[i]) / velocity_fit]
        candidates = straddles[straddles >= i]
        observed = bool(len(candidates) and t[candidates[0] + 1] - t[i] <= VERIFY_S)
        if observed:
            j = int(candidates[0])
            lower, upper = t[j:j+2] - t[i]
        else:
            lower, upper = -1., -1.
        return i, (t[i], side, distance_km, lower, upper, *estimate)
    return None


def minutes(s):
    return np.quantile(s / 60, [.1, .5, .9]).tolist() if len(s) else None


def summarize(rows):
    if not len(rows):
        return {'triggers': 0, 'bracketed': 0}
    rows = np.asarray(rows)
    observed = rows[rows[:, 4] >= 0]
    output = {'triggers': len(rows), 'bracketed': len(observed), 'unverified_or_after_horizon': len(rows)-len(observed)}
    if not len(observed):
        return output
    lower, upper = observed[:, 3:5].T
    output.update(median_forecast_lead_bracket_min=[float(np.median(lower) / 60), float(np.median(upper) / 60)],
                  bracket_width_p10_p50_p90_min=minutes(upper - lower))
    for j, arm in enumerate(('two_report_constant_velocity', 'three_report_constant_velocity'), 5):
        point = observed[:, j]
        best_possible = np.maximum.reduce([lower - point, point - upper, np.zeros(len(point))])
        worst_possible = np.maximum(abs(point - lower), abs(point - upper))
        output[arm] = {'within_observed_bracket': int(np.sum(best_possible == 0)),
                       'mean_absolute_error_lower_bound_s': float(best_possible.mean()),
                       'mean_absolute_error_upper_bound_s': float(worst_possible.mean())}
    p1, p2 = observed[:, 5:7].T
    # Across one interval the difference of the two absolute errors has extrema
    # at bracket ends or an interior prediction. Thus the comparison is bounded
    # without imputing a crossing timestamp.
    points = np.column_stack([lower, upper, np.clip(p1, lower, upper), np.clip(p2, lower, upper)])
    difference = abs(points - p2[:, None]) - abs(points - p1[:, None])
    output['three_minus_two_error_bounds_s'] = [float(difference.min(axis=1).mean()), float(difference.max(axis=1).mean())]
    tol = .001
    output['identified_per_crossing_winner'] = {'two_report': int(np.sum(difference.min(axis=1) > tol)),
        'three_report': int(np.sum(difference.max(axis=1) < -tol)),
        'ambiguous_or_tied': int(np.sum((difference.min(axis=1) <= tol) & (difference.max(axis=1) >= -tol)))}
    return output


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source', type=Path)
    p.add_argument('out', type=Path)
    args = p.parse_args()
    cutoffs = [datetime.fromisoformat(d).replace(tzinfo=timezone.utc).timestamp() for d in SPLIT_TIMES]
    splits = ('development', 'calibration', 'held_out')
    selected = defaultdict(list)
    position_targets = defaultdict(list)
    sessions = Counter()
    overlap = defaultdict(set)
    for plane, session in get_reports(args.source):
        if np.any(session[:, 2] < MERIDIAN) and np.any(session[:, 2] > MERIDIAN):
            sessions['sessions_with_positions_on_both_sides'] += 1
        trigger = find_triggers(session)
        if trigger is None:
            continue
        index, row = trigger
        at = row[0]
        # Purge a complete crossing horizon around the two chronological cuts.
        if any(at - GAP_S * 2 < split < at + VERIFY_S for split in cutoffs):
            sessions['chronology_purged'] += 1
            continue
        split = splits[np.searchsorted(cutoffs, at, side='right')]
        selected[split].append(row)
        overlap[split].add(plane)
        if index + 1 < len(session):
            prefix = session[index-2:index+1]
            target = session[index+1]
            _, lat, lon, _ = prefix[-1]
            degrees = np.array([ARC_M_PER_DEGREE, ARC_M_PER_DEGREE * np.cos(np.deg2rad(lat)), .3048])
            local = (np.vstack((prefix, target))[:, 1:] - prefix[-1, 1:]) * degrees
            # The target is the immediately next qualifying position, on either
            # side. The requested elapsed time is an input, its position is not.
            position_targets[split].append((at, row[1], prefix[:, 0] - at, local[:3, [1,0,2]],
                                            target[0] - at, local[3, [1,0,2]], prefix[-1, 1:]))
    args.out.mkdir(parents=True, exist_ok=True)
    output = {}
    for name in splits:
        rows = sorted(selected[name])
        output[name] = {'pooled': summarize(rows),
                        'gander_to_shanwick': summarize([r for r in rows if r[1] < 0]),
                        'shanwick_to_gander': summarize([r for r in rows if r[1] > 0]),
                        'unique_airframes': len(overlap[name])}
        np.savez_compressed(args.out / f'{name}_intervals.npz', columns=['issue_utc_s', 'side', 'distance_km',
                            'crossing_lower_s', 'crossing_upper_s', 'two_report_s', 'three_report_s'], values=np.asarray(rows))
        target = sorted(position_targets[name], key=lambda row: (row[0], row[1], *row[3].ravel()))
        cutoff, side, times, prefix, horizon, truth, origin = map(np.asarray, zip(*target, strict=True))
        np.savez_compressed(args.out / f'{name}_positions.npz', cutoff=cutoff, side=side, history_time_s=times,
                            positions_m=prefix, horizon_s=horizon, target_m=truth, origin_lat_lon_ft=origin)
    with args.source.open('rb') as source:
        fingerprint = hashlib.file_digest(source, 'sha256').hexdigest()
    summary = {'data': 'https://doi.org/10.5281/zenodo.10041840', 'source_sha256': fingerprint,
               'meridian': MERIDIAN, 'latitude_limits': LAT_LIMITS, 'pressure_altitude_ft': ALTITUDE_FT,
               'gap_limit_seconds': GAP_S, 'verification_horizon_seconds': VERIFY_S, 'trigger_km': TRIGGER_KM,
               'split_dates_utc': SPLIT_TIMES, 'sessions': dict(sessions),
               'development_and_held_out_shared_airframes': len(overlap['development'] & overlap['held_out']),
               'results': output}
    (args.out / 'results.json').write_text(json.dumps(summary, indent=2, allow_nan=False) + '\n')
    print(json.dumps(output, indent=2))


if __name__ == '__main__':
    main()
