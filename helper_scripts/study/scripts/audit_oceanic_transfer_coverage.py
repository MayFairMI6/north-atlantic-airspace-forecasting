"""SUBSTANTIVE: choose and build a second date-separated oceanic boundary benchmark."""

import argparse
from collections import defaultdict
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import numpy as np
from shapely.geometry import Point, shape
from shapely.prepared import prep

from audit_atlantic_adsc import positions
from audit_gander_shanwick_crossings import ALTITUDE_FT, ARC_M_PER_DEGREE, GAP_S, GEOD, TRIGGER_KM, VERIFY_S, summarize


@dataclass(frozen=True)
class Boundary:
    key: str
    negative_area: str
    positive_area: str
    axis: int
    limit: float
    along: tuple[float, float]

    def along_value(self, lat, lon):
        return lat if self.axis == 2 else lon

    def signed_degrees(self, lat, lon):
        return (lon if self.axis == 2 else lat) - self.limit

    def accepts(self, lat, lon):
        return (self.along[0] <= self.along_value(lat, lon) <= self.along[1]
                and abs(self.signed_degrees(lat, lon)) <= (10 if self.axis == 2 else 6))

    def distance_km(self, lat, lon):
        scale = ARC_M_PER_DEGREE * (np.cos(np.deg2rad(lat)) if self.axis == 2 else 1)
        return abs(self.signed_degrees(lat, lon)) * scale / 1000


PAIRS = (
    Boundary('new_york_santa_maria', 'KZWY', 'LPPO', 2, -40, (28, 44)),
    Boundary('gander_new_york', 'KZWY', 'CZQX', 1, 45, (-50, -41)),
    Boundary('santa_maria_shanwick', 'LPPO', 'EGGX', 1, 45, (-29, -14)),
    Boundary('shanwick_reykjavik', 'EGGX', 'BIRD', 1, 61, (-29, -11)),
    Boundary('santa_maria_gander', 'LPPO', 'CZQX', 1, 45, (-39, -31)),
)


def table(source, first_year, until_year):
    groups = defaultdict(dict)
    conflicts = defaultdict(set)
    for plane, t, lat, lon, altitude, _station in positions(source):
        point = (lat, lon, altitude)
        if not first_year <= t < until_year:
            continue
        if t in groups[plane] and groups[plane][t] != point:
            conflicts[plane].add(t)
        groups[plane][t] = point
    # Keep ineligible records so a third-area visit separates the sessions.
    return {plane: np.array(sorted((t, *value) for t, value in rows.items() if t not in conflicts[plane]), dtype=float)
            for plane, rows in groups.items() if len(rows) > len(conflicts[plane])}


def sessions(values, pair, geometries):
    eligible = np.zeros(len(values), dtype=bool)
    for i, (_, lat, lon, altitude) in enumerate(values):
        if ALTITUDE_FT[0] <= altitude <= ALTITUDE_FT[1] and pair.accepts(lat, lon):
            sign = pair.signed_degrees(lat, lon)
            side = pair.negative_area if sign < 0 else pair.positive_area
            eligible[i] = sign != 0 and geometries[side].covers(Point(lon, lat))
    if eligible.sum() < 3:
        return
    speed = np.zeros(len(values)-1)
    adj = eligible[:-1] & eligible[1:]
    dt = np.diff(values[:, 0])
    _, _, length = GEOD.inv(values[:-1, 2][adj], values[:-1, 1][adj], values[1:, 2][adj], values[1:, 1][adj])
    speed[adj] = length / dt[adj]
    for indices in np.split(np.arange(len(values)), np.flatnonzero((dt > GAP_S) | (speed < 110) | (speed > 380)) + 1):
        if len(indices) >= 3:
            yield values[indices]


def issue_one(track, pair):
    t = track[:, 0]
    projected = track[:, pair.axis] - pair.limit
    for i in range(2, len(t)):
        side = np.sign(projected[i])
        history = projected[i-2:i+1]
        if np.any(history * side <= 0) or np.any(np.diff(history) * side >= 0):
            continue
        _, lat, lon, _ = track[i]
        distance_km = pair.distance_km(lat, lon)
        if not 0 < distance_km <= TRIGGER_KM:
            continue
        prefix = track[i-2:i+1]
        time = prefix[:, 0] - t[i]
        centered = time - time.mean()
        slope_pair = (history[-1] - history[-2]) / (time[-1] - time[-2])
        slope_fit = np.dot(centered, history - history[-1]) / np.dot(centered, centered)
        forecast = (-history[-1] / slope_pair, -history[-1] / slope_fit)
        on_other_side = np.flatnonzero(projected[i+1:] * side < 0)
        lower, upper = -1., -1.
        if len(on_other_side):
            j = i + 1 + on_other_side[0]
            if t[j] - t[i] <= VERIFY_S:
                lower, upper = t[j-1] - t[i], t[j] - t[i]
        observation = None
        if i+1 < len(t):
            surface_scales = [ARC_M_PER_DEGREE, ARC_M_PER_DEGREE * np.cos(np.deg2rad(lat)), .3048]
            xyz = ((track[i-2:i+2, 1:] - track[i, 1:]) * surface_scales)[:, [1, 0, 2]]
            observation = (t[i], side, time, xyz[:3], t[i+1] - t[i], xyz[-1], track[i, 1:])
        return (t[i], side, distance_km, lower, upper, *forecast), observation
    return None


def evaluate_pair(rows, pair, geometries, split_times):
    labels = ('development', 'calibration', 'held_out')
    issued, direct, seen = ({name: [] for name in labels} for _ in range(3))
    for plane, reports in rows.items():
        for track in sessions(reports, pair, geometries):
            result = issue_one(track, pair)
            if result is None:
                continue
            window, observation = result
            issue = window[0]
            if any(issue - 2 * GAP_S < cut < issue + VERIFY_S for cut in split_times):
                continue
            name = labels[np.searchsorted(split_times, issue, side='right')]
            issued[name].append(window)
            seen[name].append(plane)
            if observation is not None:
                direct[name].append(observation)
    return issued, direct, seen


def coverage(packs):
    issued, direct, _ = packs
    summary = {}
    for name, windows in issued.items():
        timestamps = np.asarray([r[0] for r in direct[name]], dtype='int64')
        days = timestamps.astype('datetime64[s]').astype('datetime64[D]')
        summary[name] = {'triggered': len(windows), 'bracketed': int(sum(r[4] >= 0 for r in windows)), 'next_positions': len(days),
                         'dates_with_next_positions': len(np.unique(days)),
                         'next_positions_negative': int(sum(r[1] < 0 for r in direct[name])),
                         'next_positions_positive': int(sum(r[1] > 0 for r in direct[name]))}
    return summary


def dump_pair(out, pair, packs):
    issued, direct, seen = packs
    for name, rows in direct.items():
        out.mkdir(parents=True, exist_ok=True)
        direct_rows = sorted(rows, key=lambda row: (row[0], row[1], *row[3].ravel()))
        cutoff, side, times, positions, horizon, target, origin = map(np.asarray, zip(*direct_rows, strict=True))
        np.savez_compressed(out / f'{name}_positions.npz', cutoff=cutoff, side=side, history_time_s=times,
                            positions_m=positions, horizon_s=horizon, target_m=target, origin_lat_lon_ft=origin)
        np.savez_compressed(out / f'{name}_intervals.npz', columns=['issue_utc_s', 'side', 'distance_km',
                            'crossing_lower_s', 'crossing_upper_s', 'two_report_s', 'three_report_s'],
                            values=np.array(sorted(issued[name])))
    summary = {'pair': pair.key, 'geographic_axis': 'longitude' if pair.axis == 2 else 'latitude', 'axis_value_deg': pair.limit,
               'negative_area': pair.negative_area, 'positive_area': pair.positive_area,
               'shared_development_held_out_airframes': len(set(seen['development']) & set(seen['held_out'])),
               'coverage': coverage(packs), 'crossing_results': {name: summarize(values) for name, values in issued.items()}}
    (out / 'crossing_results.json').write_text(json.dumps(summary, indent=2) + '\n')


def unix(day):
    return datetime.fromisoformat(day).replace(tzinfo=timezone.utc).timestamp()


def verify_shared_segments(geometries):
    for pair in PAIRS:
        for along in np.linspace(*pair.along, 9):
            for sign, area in ((-1, pair.negative_area), (1, pair.positive_area)):
                across = pair.limit + sign * .02
                point = Point(across, along) if pair.axis == 2 else Point(along, across)
                if not geometries[area].covers(point):
                    raise ValueError(f'{pair.key} does not match its published geometry on both sides')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source', type=Path)
    parser.add_argument('geometry', type=Path)
    parser.add_argument('out', type=Path)
    parser.add_argument('--start', default='2023-07-07', choices=('2023-07-07', '2024-01-01'),
                        help='Earliest report date permitted in the development cohort')
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with args.source.open('rb') as source:
        source_md5 = hashlib.file_digest(source, 'md5').hexdigest()
    if source_md5 != 'f7abe4cf168e8ff3b24623c44d895833':
        raise ValueError('Input does not match the published OpenSky v1.4 archive checksum')
    geo = json.loads(args.geometry.read_text())
    geometries = {r['properties']['code']: prep(shape(r['geometry'])) for r in geo['features']
                  if r['properties']['layer'] == 'high_level_research_context'}
    verify_shared_segments(geometries)
    split_days = ('2024-07-01', '2024-09-01')
    data = table(args.source, unix(args.start), unix('2025-01-01'))
    thresholds = {'development': (80, 10), 'calibration': (25, 5), 'held_out': (50, 5)}
    packs = {p.key: evaluate_pair(data, p, geometries, list(map(unix, split_days))) for p in PAIRS}
    coverage_rows = {key: coverage(pack) for key, pack in packs.items()}
    def passes(row, stages):
        return all(row[name]['next_positions'] >= thresholds[name][0] and row[name]['dates_with_next_positions'] >= thresholds[name][1]
                   for name in stages)
    # Prefer an authority pair with no authority overlap with the reference.
    # Within the remaining candidates, rank using development coverage only.
    ranked = sorted((p for p in PAIRS if passes(coverage_rows[p.key], ('development', 'calibration'))),
                    key=lambda p: (bool({'EGGX', 'CZQX'} & {p.negative_area, p.positive_area}),
                                   -coverage_rows[p.key]['development']['next_positions']))
    primary = ranked[0] if ranked else None
    # The frozen primary is scored only if its hold-out supplies enough points and dates.
    chosen = primary if primary and passes(coverage_rows[primary.key], ('held_out',)) else None
    result = {'source': 'https://doi.org/10.5281/zenodo.14659997', 'source_md5': source_md5,
              'geometry_sha256': hashlib.sha256(args.geometry.read_bytes()).hexdigest(),
              'report_date_range': [args.start, '2024-12-31'], 'split_dates_utc': split_days,
              'archive_airframes_in_period': len(data), 'threshold_positions_dates': thresholds, 'coverage': coverage_rows,
              'selected_before_held_out_gate': primary.key if primary else None,
              'scored_pair': chosen.key if chosen else None}
    (args.out / 'coverage.json').write_text(json.dumps(result, indent=2) + '\n')
    if chosen:
        dump_pair(args.out, chosen, packs[chosen.key])
    print(json.dumps(result, indent=2))


if __name__ == '__main__':
    main()
