"""SUBSTANTIVE: freeze and audit position labels at scheduled oceanic forecast times."""

import argparse
from collections import defaultdict
from dataclasses import dataclass
from itertools import combinations
import json
from pathlib import Path

import numpy as np

from confirm_oceanic_transfer_2025 import ROOT, digest, source_hashes, write_json

FROZEN_COMMIT = 'e2cc15cbd895df3bae322bfd1bce9e59e8ad8a31'
PROTOCOL_SHA256 = '9d94acc3615fa7bae055aa6d868fdddc184dd504b432594e0c0432f49f1035fb'
OUTPUT = ROOT / 'outputs/forecast_pilot/oceanic_independent_fixed_horizon_v1'
REFERENCE = ROOT / 'outputs/forecast_pilot/nat_boundaries_v1'
REFERENCE_DRAW_FILE = ROOT / 'outputs/forecast_pilot/oceanic_confirmation_2025/forecasts.npz'
INPUTS = ('cohort.json', 'targets.npz')
POSITION_FIELDS = ('cutoff', 'side', 'history_time_s', 'positions_m', 'horizon_s', 'target_m', 'origin_lat_lon_ft')
SPLITS = ('full', 'earlier', 'recent_2025')


@dataclass(frozen=True)
class Label:
    lower: np.ndarray
    upper: np.ndarray

    @property
    def width_s(self):
        return float(self.upper[0] - self.lower[0])

    def position_at(self, time, geod):
        if self.width_s == 0:
            return self.lower[1:].copy()
        weight = (time - self.lower[0]) / self.width_s
        a, _, distance = geod.inv(self.lower[2], self.lower[1], self.upper[2], self.upper[1])
        lon, lat, _ = geod.fwd(self.lower[2], self.lower[1], a, weight * distance)
        ft = self.lower[3] + weight * (self.upper[3] - self.lower[3])
        return np.array([lat, lon, ft])


def observed_support(future, query):
    """The future contains genuine, consecutive post-cutoff reports in one session."""
    i = np.searchsorted(future[:, 0], query)
    if i < len(future) and future[i, 0] == query:
        return Label(future[i], future[i])
    if 0 < i < len(future):
        return Label(future[i - 1], future[i])
    return None


def geometry_for(protocol, geometry_file):
    from shapely.geometry import Point, shape
    from shapely.prepared import prep

    polygons = {row['properties']['code']: shape(row['geometry'])
                for row in json.loads(geometry_file.read_text())['features']
                if row['properties']['layer'] == 'high_level_research_context'}
    if set(polygons) != {'CZQX', 'EGGX', 'BIRD', 'ENOB', 'KZWY', 'LPPO'}:
        raise ValueError('Unexpected high-level oceanic areas')
    pairs = {frozenset((a, b)) for a, b in combinations(sorted(set(polygons) - {'CZQX', 'EGGX'}), 2)
             if polygons[a].boundary.intersection(polygons[b].boundary).length > 0}
    if pairs != {frozenset((row['west'], row['east'])) for row in protocol['candidates']}:
        raise ValueError('Candidate list differs from the independent shared boundaries')
    for row in protocol['candidates']:
        for lat in np.linspace(*row['latitude_range_deg'], 17):
            lon = row['longitude_deg']
            if not (polygons[row['west']].covers(Point(lon - .02, lat))
                    and polygons[row['east']].covers(Point(lon + .02, lat))):
                raise ValueError(f"Shared meridian check failed for {row['key']}")
    return {name: prep(polygon) for name, polygon in polygons.items()}


def utc_days(times):
    return np.asarray(times, dtype='int64').astype('datetime64[s]').astype('datetime64[D]')


def pass_gate(values, protocol):
    gate = protocol['gate']
    return (values['eligible_windows'] >= gate['min_windows_per_pair_per_horizon']
            and values['issue_days'] >= gate['min_issue_days_per_pair_per_horizon'])


def screen_pair(protocol, settings, reports, areas):
    from audit_gander_shanwick_crossings import ALTITUDE_FT, ARC_M_PER_DEGREE, GEOD, summarize
    from audit_oceanic_transfer_coverage import Boundary, issue_one, sessions, unix

    pair = Boundary(settings['key'], settings['west'], settings['east'], 2, settings['longitude_deg'],
                    tuple(settings['latitude_range_deg']))
    start, end = map(unix, protocol['target_dates_utc'])
    middle = unix(protocol['recent_start_utc'])
    blocks = {'full': (start, end), 'earlier': (start, middle), 'recent_2025': (middle, end)}
    horizon_list = protocol['fixed_horizons_s']
    truth_config = protocol['truth']
    support = {(split, h): defaultdict(int) for split in SPLITS for h in horizon_list}
    examples = {(split, h): [] for split in SPLITS for h in horizon_list}
    triggers, airframes = [], set()
    for airframe, rows in reports.items():
        # Keep intervening rows in each retained aircraft's track so they can break continuity.
        maybe = ((rows[:, 1] >= pair.along[0]) & (rows[:, 1] <= pair.along[1])
                 & (np.abs(rows[:, 2] - pair.limit) <= 10) & (rows[:, 3] >= ALTITUDE_FT[0])
                 & (rows[:, 3] <= ALTITUDE_FT[1]))
        if np.count_nonzero(maybe) < 3:
            continue
        for track in sessions(rows, pair, areas):
            issued = issue_one(track, pair)
            if issued is None:
                continue
            window, _ = issued
            cutoff, side = window[:2]
            i = np.searchsorted(track[:, 0], cutoff)
            prefix, future = track[i-2:i+1], track[i+1:]
            airframes.add(airframe)
            triggers.append(window)
            lat, lon, feet = prefix[-1, 1:]
            scales = [ARC_M_PER_DEGREE * np.cos(np.deg2rad(lat)), ARC_M_PER_DEGREE, .3048]
            origin = np.array([lat, lon, feet])
            positions = (prefix[:, [2, 1, 3]] - origin[[1, 0, 2]]) * scales
            for h in horizon_list:
                query = cutoff + h
                label = observed_support(future, query)
                for split, (lo, hi) in blocks.items():
                    if not lo <= prefix[0, 0] <= cutoff < query < hi:
                        continue
                    counts = support[split, h]
                    counts['issue_opportunities'] += 1
                    available = future[future[:, 0] < hi, 0]
                    counts['has_later_report'] += bool(len(available))
                    counts['has_near_report'] += bool(np.any(np.abs(available - query) <=
                                                            truth_config['diagnostic_near_report_s']))
                    if label is None or label.upper[0] >= hi:
                        continue
                    counts['has_bracket'] += 1
                    counts['within_loose_bracket'] += label.width_s <= truth_config['diagnostic_loose_bracket_s']
                    if label.width_s > truth_config['max_bracket_s']:
                        continue
                    target = (label.position_at(query, GEOD)[[1, 0, 2]] - origin[[1, 0, 2]]) * scales
                    row = (cutoff, side, prefix[:, 0] - cutoff, positions, h, target, origin)
                    examples[split, h].append((row, label.lower[0] - cutoff, label.upper[0] - cutoff))
    receipt = {'trigger_airframes': len(airframes), 'crossing_intervals': summarize(triggers), 'horizons': {}}
    arrays = {}
    counts_keys = ('issue_opportunities', 'has_later_report', 'has_near_report', 'has_bracket', 'within_loose_bracket')
    for h in horizon_list:
        counts_by_block = {}
        for split in SPLITS:
            cells = sorted(examples[split, h], key=lambda item: (item[0][0], item[0][1], *item[0][3].ravel()))
            counts = {k: support[split, h][k] for k in counts_keys}
            counts.update(eligible_windows=len(cells), issue_days=len(np.unique(utc_days([item[0][0] for item in cells]))),
                          exact_reports=int(sum(lower == upper for _, lower, upper in cells)),
                          interpolated_targets=int(sum(lower != upper for _, lower, upper in cells)))
            counts['passes_gate'] = pass_gate(counts, protocol)
            counts_by_block[split] = counts
        selected = next((s for s in ('recent_2025', 'full') if counts_by_block[s]['passes_gate']), None)
        receipt['horizons'][str(h)] = {'counts': counts_by_block, 'scoring_block': selected}
        # Keep every strict match from the full block and its actual bracket for reproducibility.
        # The recent subset is reconstructed by checking the timestamps of the whole window.
        cells = sorted(examples['full', h], key=lambda item: (item[0][0], item[0][1], *item[0][3].ravel()))
        if cells:
            key = f'{pair.key}_{h}_'
            arrays.update({key + field: np.asarray(values) for field, values in
                           zip(POSITION_FIELDS, zip(*(item[0] for item in cells), strict=True), strict=True)})
            arrays[key + 'truth_bounds_s'] = np.asarray([item[1:] for item in cells])
    return receipt, arrays


def build(protocol, archive, geometry, output):
    from audit_oceanic_transfer_coverage import table, unix

    md5 = digest(archive, 'md5')
    if md5 != protocol['archive']['md5'] or digest(geometry) != protocol['geometry_sha256']:
        raise ValueError('Archive or control-area geometry failed the protocol checksum')
    areas = geometry_for(protocol, geometry)
    reports = table(archive, *map(unix, protocol['target_dates_utc']))
    arrays, pairs = {}, {}
    for settings in protocol['candidates']:
        pairs[settings['key']], target_arrays = screen_pair(protocol, settings, reports, areas)
        arrays.update(target_arrays)
    receipt = {'archive_unique_report_times': sum(map(len, reports.values())), 'archive_airframes': len(reports),
               'pairs': pairs}
    write_json(output / 'cohort.json', receipt)
    np.savez_compressed(output / 'targets.npz', **arrays)
    write_json(output / 'source_manifest.json', {
        'protocol_commit': FROZEN_COMMIT, 'protocol_sha256': PROTOCOL_SHA256,
        'archive': {**protocol['archive'], 'file': 'adsc_decoded.txt', 'bytes': archive.stat().st_size,
                    'sha256': digest(archive)},
        'geometry_sha256': protocol['geometry_sha256'], 'reference_fit_and_calibration_sha256': source_hashes(REFERENCE),
        'reference_forecasts_sha256': protocol['fit_and_calibration']['reference_forecast_sha256'],
        'saved_inputs_sha256': {name: digest(output / name) for name in INPUTS},
    })
    print(json.dumps({pair: {h: [v['counts']['full']['eligible_windows'], v['scoring_block']]
                             for h, v in item['horizons'].items()} for pair, item in pairs.items()}))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('archive', type=Path)
    parser.add_argument('geometry', type=Path)
    parser.add_argument('output', type=Path, nargs='?', default=OUTPUT)
    args = parser.parse_args()
    protocol_path = OUTPUT / 'protocol.json'
    if digest(protocol_path) != PROTOCOL_SHA256:
        raise ValueError('Protocol no longer matches the frozen commit')
    args.output.mkdir(parents=True, exist_ok=True)
    build(json.loads(protocol_path.read_text()), args.archive, args.geometry, args.output)


if __name__ == '__main__':
    main()
