"""SUBSTANTIVE: freeze empirical JFK corridors using only past aircraft positions."""

import argparse
from collections import Counter
import csv
import json
from pathlib import Path

import numpy as np

from forecast_jfk_3d import PRC, ROOT, build_prc, digest

OUT = ROOT / 'outputs/forecast_pilot/jfk_corridor_twin_v1'
CACHE = ROOT / 'local-results/jfk_corridor_cohort_windows_v1'
TEST_DATES = [f'2022-09-{day:02d}' for day in range(13, 30, 2)]


def cache_dates(paths):
    """One immutable-source cache per day, including eligible but unscoreable cases."""
    CACHE.mkdir(parents=True, exist_ok=True)
    for path in paths:
        day = path.name[:10]
        file = CACHE / f'{day}.npz'
        if file.exists():
            with np.load(file) as saved:
                source = json.loads(str(saved['source']))
            if source['sha256'] != digest(path):
                raise ValueError(f'Cached input differs from current source on {day}')
            continue
        flights, phases, cutoffs, prefixes = [], [], [], []

        def observe(_day, flight, phase, cutoff, prefix):
            flights.append(flight)
            phases.append(phase)
            cutoffs.append(cutoff)
            prefixes.append(prefix)

        data, sources = build_prc([path], test_only=True, on_eligible=observe)
        truth_by_id = {flight: windows[12:] for windows, _, flight, _, _ in data['test']}
        truth = np.full((len(flights), 6, 3), np.nan)
        for i, flight in enumerate(flights):
            if flight in truth_by_id:
                truth[i] = truth_by_id[flight]
        with file.with_suffix('.tmp').open('wb') as out:
            np.savez_compressed(out, track=np.array(flights, dtype=str), phase=np.array(phases, dtype=str),
                                cutoff=cutoffs, prefix_m=np.array(prefixes).reshape(-1, 12, 3),
                                truth=truth, source=json.dumps(sources[0]))
        file.with_suffix('.tmp').replace(file)


# Fixed in advance of reading calibration and test windows. An aircraft beyond
# these gates can remain unassigned even if one template happens to be closest.
MAX_RMS_M = 2200.0
MAX_HEADING_DEG = 25.0
MIN_MARGIN_M = 600.0
MIN_SEPARATION_M = 4000.0
MIN_HEADING_SEPARATION_DEG = 35.0
PHASE = 'arrival_proxy'
MIN_FLIGHTS = {'development': 100, 'calibration': 30, 'test': 30}


def dates_for_stage(stage, test_end):
    # The original May dates were irregular. June-August used the staged calendar.
    may = [3, 5, 10, 12, 17, 19, 22, 24, 26, 29, 31]
    development = [f'2022-05-{i:02d}' for i in may]
    for month, end in [(6, 30), (7, 30), (8, 18)]:
        development += [f'2022-{month:02d}-{i:02d}' for i in range(2, end + 1, 2)]
    calibration = [f'2022-08-{i:02d}' for i in range(20, 31, 2)]
    calibration += [f'2022-09-{i:02d}' for i in range(1, 12, 2)]
    groups = {'development': development}
    if stage in ('calibration', 'test'):
        groups['calibration'] = calibration
    if stage == 'test':
        groups['test'] = [d for d in TEST_DATES if d <= test_end]
    return groups


def read_arrivals(days, seen):
    parts = {name: [] for name in ('track', 'phase', 'cutoff', 'prefix_m', 'truth', 'date')}
    sources = []
    for day in days:
        file = CACHE / f'{day}.npz'
        with np.load(file) as d:
            source = json.loads(str(d['source']))
            del source['split']  # build_prc used one day at a time in extraction.
            keep = (d['phase'] == PHASE) & ~np.isin(d['track'], list(seen))
            source['eligible_duplicate_id_exclusions'] = int(((d['phase'] == PHASE) & ~keep).sum())
            seen.update(d['track'])
            sources.append(source)
            for name in parts:
                part = np.full(int(keep.sum()), day) if name == 'date' else d[name][keep]
                parts[name].append(part)
    return {name: np.concatenate(values) for name, values in parts.items()}, sources


def headings(paths):
    vector = paths[:, -1] - paths[:, 0]
    return np.degrees(np.arctan2(vector[:, 0], vector[:, 1])) % 360


def angle_diff(a, b):
    return np.abs((a[:, None] - b[None] + 180) % 360 - 180)


def distances(paths, templates):
    # RMS of pointwise horizontal Euclidean distances on the physical time grid.
    squared = np.zeros((len(paths), len(templates)))
    for time in range(paths.shape[1]):
        for coordinate in range(2):
            delta = paths[:, None, time, coordinate] - templates[None, :, time, coordinate]
            squared += delta * delta
    rms = np.sqrt(squared) / np.sqrt(paths.shape[1])
    return rms, angle_diff(headings(paths), headings(templates))


def assign(paths, templates):
    rms, angles = distances(paths, templates)
    ranking = np.argsort(rms, axis=1, kind='stable')
    row = np.arange(len(paths))
    first = ranking[:, 0]
    best = rms[row, first]
    margin = rms[row, ranking[:, 1]] - best if len(templates) > 1 else np.full(len(row), np.inf)
    reason = np.select([best > MAX_RMS_M, angles[row, first] > MAX_HEADING_DEG, margin < MIN_MARGIN_M],
                       ['outside_distance', 'outside_heading', 'ambiguous'], default='assigned')
    return first, reason, best, angles[row, first], margin


def discover(paths):
    # The seed with greatest local support wins. A second candidate must be both
    # directionally and spatially distinct from every previously accepted seed.
    rms, angles = distances(paths, paths)
    neighbours = (rms <= MAX_RMS_M) & (angles <= MAX_HEADING_DEG)
    available = np.ones(len(paths), dtype=bool)
    centers = []
    for _ in range(3):
        support = (neighbours & available[None, :]).sum(axis=1)
        support[~available] = 0
        if not support.max():
            break
        seed = int(np.argmax(support))
        center = np.median(paths[neighbours[seed] & available], axis=0)
        centers.append(center)
        separation, angular = distances(paths, center[None])
        available &= (separation[:, 0] >= MIN_SEPARATION_M) & (angular[:, 0] >= MIN_HEADING_SEPARATION_DEG)
    centers = np.asarray(centers)
    # Coordinatewise medians at twelve equally spaced historical times limit
    # the leverage of individual tracks. No future or scoreability enters fitting.
    for _ in range(8):
        label, reason, *_ = assign(paths, centers)
        refined = np.stack([np.median(paths[(label == i) & (reason == 'assigned')], axis=0)
                            for i in range(len(centers))])
        if np.array_equal(refined, centers):
            break
        centers = refined
    return centers


def source_direction(center):
    bearing = np.degrees(np.arctan2(*center[-1])) % 360
    names = ['north', 'northeast', 'east', 'southeast', 'south', 'southwest', 'west', 'northwest']
    return names[int((bearing + 22.5) // 45) % 8]


def geometry(dev):
    paths = dev['prefix_m'][:, :, :2]
    centers = discover(paths)
    labels, reasons, *_ = assign(paths, centers)
    entries = []
    for i, center in enumerate(centers):
        subset = (labels == i) & (reasons == 'assigned')
        scoreable = subset & np.isfinite(dev['truth']).all(axis=(1, 2))
        # Only development continuation is allowed in the static map prior.
        # Anchor median displacements at the prefix endpoint to avoid a jump.
        continuation = center[-1] + np.median(dev['truth'][scoreable, :, :2], axis=0)
        direction = source_direction(center)
        entries.append(dict(id=f'from_{direction}', label=f'{direction.capitalize()} approach', phase=PHASE,
                            incoming_bearing_true_deg=float(headings(center[None])[0]),
                            prefix_centerline_m=center.tolist(), centerline_m=np.vstack([center, continuation]).tolist(),
                            median_altitude_m=np.median(dev['prefix_m'][subset, :, 2], axis=0).tolist(),
                            development_prefix_count=int(subset.sum()), development_continuation_count=int(scoreable.sum())))
    if len(set(e['id'] for e in entries)) != len(entries):
        raise ValueError('Two distinct centers share the same geographic label')
    return dict(geometry_type='empirical recorded arrival track', reference_lat_lon=[40.6398, -73.7789],
                axes=['east_m', 'north_m'], time_s=list(range(-55, 31, 5)),
                assignment='absolute horizontal prefix RMS, heading and winner margin',
                fit='eligible development prefixes, including cases lacking usable future reports',
                continuation='median development displacement after cutoff, used as fixed geometry only',
                faa_geometry='FAA NASR archive index did not list the September 2022 cycle; the 2022-09-08 cycle page returned HTTP 404. No runway or procedure association verified.',
                faa_archive_url='https://www.faa.gov/air_traffic/flight_info/aeronav/aero_data/NASR_Subscription/',
                corridors=entries)


def distinctness_audit(dev, templates):
    # Independently refit on alternating complete development dates, then match
    # modes to frozen full-development prototypes by shape and heading.
    all_dates = np.unique(dev['date'])
    replication = {}
    for name, dates in [('alternate_odd', all_dates[::2]), ('alternate_even', all_dates[1::2])]:
        paths = dev['prefix_m'][np.isin(dev['date'], dates), :, :2]
        partial = discover(paths)
        rms, angles = distances(templates, partial)
        match = rms.argmin(axis=1)
        replication[name] = dict(n_dates=len(dates), nearest_mode_indices=match.tolist(),
                                 matched_unique=len(set(match)) == len(templates),
                                 rms_shift_m=rms[np.arange(len(templates)), match].tolist(),
                                 heading_shift_deg=angles[np.arange(len(templates)), match].tolist())
    rms, angles = distances(templates, templates)
    return dict(pairwise_prefix_rms_m=rms.tolist(), pairwise_heading_difference_deg=angles.tolist(),
                alternating_date_replication=replication)


def atomic_json(path, value):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')
    tmp.replace(path)


def save_split(out, split, group, sources, entries):
    templates = np.asarray([e['prefix_centerline_m'] for e in entries])
    ids = np.array([e['id'] for e in entries])
    label, reason, distance, angle, margin = assign(group['prefix_m'][:, :, :2], templates)
    scoreable = np.isfinite(group['truth']).all(axis=(1, 2))
    keep = (reason == 'assigned') & scoreable
    index = np.flatnonzero(keep)
    # Stable day/flight order makes replay selection and archive reproduction deterministic.
    index = index[np.lexsort((group['track'][index], group['date'][index]))]
    origin = group['prefix_m'][index, -1]
    result = {name: group[name][index] for name in ('track', 'phase', 'cutoff', 'truth', 'date')}
    result.update(history=group['prefix_m'][index] - origin[:, None], origin_m=origin, corridor=ids[label[index]])
    path = out / f'{split}.npz'
    with path.with_suffix('.tmp').open('wb') as dest:
        np.savez_compressed(dest, **result)
    path.with_suffix('.tmp').replace(path)
    audit_path = out / f'{split}_assignments.csv'
    with audit_path.with_suffix('.tmp').open('w', newline='') as dest:
        writer = csv.writer(dest, lineterminator='\n')
        writer.writerow(['date', 'flight_id', 'cutoff_utc_seconds', 'nearest_corridor', 'status', 'truth_available',
                         'prefix_rms_m', 'heading_disagreement_deg', 'runner_up_distance_margin_m'])
        for i in np.lexsort((group['track'], group['date'])):
            writer.writerow([group['date'][i], group['track'][i], group['cutoff'][i], ids[label[i]],
                             reason[i], int(scoreable[i]), round(distance[i], 3), round(angle[i], 3), round(margin[i], 3)])
    audit_path.with_suffix('.tmp').replace(audit_path)
    cutoff_dates = group['cutoff'].astype('int64').astype('datetime64[s]').astype('datetime64[D]').astype(str)
    by_corridor = {}
    for k, key in enumerate(ids):
        assigned = (label == k) & (reason == 'assigned')
        accepted = assigned & scoreable
        counts = dict(sorted(Counter(group['date'][accepted]).items()))
        by_corridor[key] = dict(assigned_eligible=int(assigned.sum()), scoreable=int(accepted.sum()),
                                dates=len(counts), scoreable_by_date=counts,
                                utc_cutoff_dates=len(np.unique(cutoff_dates[accepted])),
                                median_rms_m=float(np.median(distance[assigned])) if assigned.any() else None,
                                gate_pass=bool(accepted.sum() >= MIN_FLIGHTS[split] and
                                               (split == 'development' or len(counts) >= 3)))
    if len(np.unique(group['track'])) != len(group['track']):
        raise ValueError(f'Repeated flight within {split}')
    return dict(dates=[s['date'] for s in sources], sources=sources, eligible_arrivals=len(group['track']),
                earliest_eligible_cutoff_s=float(group['cutoff'].min()), latest_eligible_cutoff_s=float(group['cutoff'].max()),
                assigned_scoreable_after_source_date=int((cutoff_dates[index] > group['date'][index]).sum()),
                scoreable_arrivals=int(scoreable.sum()), assignment_status=dict(Counter(reason)),
                assigned_scoreable=int(keep.sum()), by_corridor=by_corridor, sha256=digest(path),
                assignments_sha256=digest(audit_path))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage', choices=['development', 'calibration', 'test'], default='test')
    parser.add_argument('--test-through', choices=[TEST_DATES[5], TEST_DATES[-1]], default=TEST_DATES[5])
    parser.add_argument('--out', type=Path, default=OUT)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    expected_hash = json.loads((ROOT / 'docs/prc_sources.json').read_text())['flight_list']['sha256']
    flight_list_hash = digest(PRC / 'flight_list.csv')
    if flight_list_hash != expected_hash:
        raise ValueError('Flight metadata differs from the pinned PRC roster')
    groups = dates_for_stage(args.stage, args.test_through)
    seen = set()
    splits = {}
    geom = None
    for split, days in groups.items():
        cache_dates([PRC / f'{day}_columns.parquet' for day in days])
        group, sources = read_arrivals(days, seen)
        if split == 'development':
            geom = geometry(group)
            entries = geom['corridors']
            templates = np.asarray([e['prefix_centerline_m'] for e in entries])
            geom['distinctness_audit'] = distinctness_audit(group, templates)
            path = args.out / 'corridor_geometry.json'
            if path.exists() and json.loads(path.read_text()) != geom:
                raise ValueError('Development geometry differs from previously frozen artifact')
            atomic_json(path, geom)
        if splits:
            previous = next(reversed(splits.values()))
            # The complete historical and scoring windows must also separate in
            # real UTC time. A partition can contain an overnight arrival.
            if previous['latest_eligible_cutoff_s'] + 30 >= group['cutoff'].min() - 55:
                raise ValueError('Time ranges overlap between consecutive splits')
        splits[split] = save_split(args.out, split, group, sources, entries)
        print(split, {c: v['scoreable'] for c, v in splits[split]['by_corridor'].items()}, flush=True)
    corridors = []
    for entry in entries:
        key = entry['id']
        gates = {split: row['by_corridor'][key]['gate_pass'] for split, row in splits.items()}
        corridors.append(dict(id=key, split_gates=gates, all_available_gates_pass=all(gates.values()),
                              retained=('test' in gates and all(gates.values()))))
    manifest = dict(dataset='OpenSky / EUROCONTROL Performance Review Commission 2022',
                    dataset_doi='10.4121/8cb8484b-dbe7-4750-8b87-a5b1dbc621b4.v2',
                    flight_list_sha256=flight_list_hash, stage=args.stage,
                    date_semantics='date is the PRC daily source partition. The cutoff is an observed UTC timestamp and may occur the following day. Full 55s histories and 30s scoring windows are strictly chronological between splits.',
                    assignment=dict(max_prefix_rms_m=MAX_RMS_M, max_heading_disagreement_deg=MAX_HEADING_DEG,
                                    min_winner_margin_m=MIN_MARGIN_M, minimum_seed_rms_m=MIN_SEPARATION_M,
                                    minimum_seed_heading_difference_deg=MIN_HEADING_SEPARATION_DEG),
                    truth='Real cutoff, 12 positions at 5s intervals, six subsequent positions at 5s intervals; report interpolation gap at most 10s; maximum absolute raw vertical rate 30m/s in each window; one earliest eligible cutoff per PRC flight ID. Prefix is frozen before future checks.',
                    minimum_scoreable_flights=MIN_FLIGHTS, minimum_calibration_test_dates=3,
                    extension_rule='Use Sep 13,15,17,19,21,23; extend as a block with Sep 25,27,29 only if a development/calibration-qualified corridor fails the test count or date gate. No performance metrics enter date selection.',
                    geometry_sha256=digest(args.out / 'corridor_geometry.json'), splits=splits, corridors=corridors)
    atomic_json(args.out / 'cohort_manifest.json', manifest)


if __name__ == '__main__':
    main()
