"""SUBSTANTIVE: build date-separated eastern Atlantic meridian crossing windows."""

import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path

import numpy as np
import pyarrow.dataset as ds

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / 'data/private/international_surface_transfer_v1/raw'
SOURCE_MANIFEST = ROOT / 'outputs/forecast_pilot/jfk_corridor_twin_v1/cohort_manifest.json'
MERIDIAN = -11.0
APPROACH_DEGREES = 0.33
EARTH_M = 6_371_000.
HISTORY = np.arange(-50, 1, 10)
HORIZONS = np.arange(30, 181, 30)
MAX_GAP = 10


def usable_segments(values):
    return np.all(np.diff(values[:, 0]) <= MAX_GAP)


def reasonable_motion(positions, spacing):
    north = np.diff(positions[:, 0]) * np.pi / 180 * EARTH_M
    east = np.diff(positions[:, 1]) * np.pi / 180 * EARTH_M * np.cos(np.deg2rad(positions[:-1, 0]))
    return np.all(np.hypot(east, north) <= 400 * spacing)


def select_cutoff(values, direction):
    # A flight has one trigger. It is selected from the measured prefix even if
    # the later scoring window is unavailable. Columns are UTC, lat, lon, feet.
    trigger = MERIDIAN - direction * APPROACH_DEGREES
    relative = direction * (values[:, 2] - trigger)
    candidates = np.flatnonzero((relative[1:] >= 0) & (relative[:-1] < 0)) + 1
    times = values[:, 0]
    for i in candidates:
        if relative[i] > .05 or not usable_segments(values[i - 1:i + 1]):
            continue
        end = times[i]
        first = np.searchsorted(times, end + HISTORY[0], side='right') - 1
        if first < 0 or not usable_segments(values[first:i + 1]):
            continue
        history = np.array([np.interp(end + HISTORY, times[first:i + 1], col[first:i + 1]) for col in values.T[1:]]).T
        if direction * (history[-1, 1] - history[0, 1]) >= .03 and reasonable_motion(history, 10):
            return i, history
    return None


def window(values, i, history, direction):
    times = values[:, 0]
    t = times[i]
    last = np.searchsorted(times, t + HORIZONS[-1])
    if last == len(times) or not usable_segments(values[i:last + 1]):
        return None
    weather_cutoff = values[i, 1:].copy()
    fine_grid = np.arange(0, HORIZONS[-1] + 1, 10)
    future = np.array([np.interp(t + fine_grid, times[i:last + 1], col[i:last + 1]) for col in values.T[1:]]).T
    if not reasonable_motion(future, 10):
        return None
    truth = future[HORIZONS // 10]
    crossing = direction * (values[i:last + 1, 2] - MERIDIAN)
    reached = np.flatnonzero(crossing >= 0)
    crossing_s = -1.
    if len(reached):
        k = reached[0]
        if k == 0:
            raise ValueError('The forecast cutoff must precede the meridian')
        crossing_s = times[i + k - 1] - t + (times[i + k] - times[i + k - 1]) * (-crossing[k - 1]) / (crossing[k] - crossing[k - 1])
        if crossing_s > HORIZONS[-1]:
            crossing_s = -1.
    east_per_degree = EARTH_M * np.pi / 180 * np.cos(np.deg2rad(weather_cutoff[0]))
    north_per_degree = EARTH_M * np.pi / 180
    dimensions = np.array((east_per_degree, north_per_degree, 0.3048))
    origin = weather_cutoff[[1, 0, 2]]
    position = lambda geo: (geo[:, [1, 0, 2]] - origin) * dimensions
    return t, position(history), position(truth), weather_cutoff, (MERIDIAN - weather_cutoff[1]) * east_per_degree, crossing_s


def cohort(raw):
    splits = json.loads(SOURCE_MANIFEST.read_text())['splits']
    days = {name: sorted(split['dates']) for name, split in splits.items()}
    with (raw / 'flight_list.csv').open() as f:
        flights = {int(r['flight_id']): (1 if r['adep'] == 'KJFK' else -1) for r in csv.DictReader(f)
                   if {r['adep'], r['ades']} == {'KJFK', 'EGLL'}}
    field = ds.field
    bounds = (field('latitude') >= 45.) & (field('latitude') <= 58.)
    search = (field('flight_id').isin(list(flights)) & bounds & (field('longitude') >= -18) &
              (field('longitude') <= -10) & (field('altitude') >= 27000))
    cols = ['timestamp', 'latitude', 'longitude', 'altitude']
    chosen = set()
    def read_days(dates):
        result, counts = [], Counter()
        for day in dates:
            source = raw / f'{day}_columns.parquet'
            data = ds.dataset(source).to_table(columns=['flight_id', *cols], filter=search).sort_by([('flight_id','ascending'), ('timestamp','ascending')])
            ids = data['flight_id'].to_numpy()
            if not len(ids):
                continue
            columns = np.column_stack([data[cols[0]].to_numpy().astype('int64') / 1e9, *(data[k].to_numpy() for k in cols[1:])])
            for idx in np.split(np.arange(len(ids)), np.flatnonzero(np.diff(ids)) + 1):
                flight = int(ids[idx[0]])
                if flight in chosen:
                    continue
                values = columns[idx]
                values = values[np.isfinite(values).all(axis=1)]
                _, unique = np.unique(values[:, 0], return_index=True)
                values = values[unique]
                selected = select_cutoff(values, flights[flight])
                if selected is None:
                    counts['no_valid_trigger'] += 1
                    continue
                chosen.add(flight)
                score = window(values, *selected, flights[flight])
                if score is None:
                    counts['trigger_without_complete_future'] += 1
                    continue
                result.append((flight, day, flights[flight], *score))
                counts['retained'] += 1
        return result, counts
    return [(name, *read_days(dates)) for name, dates in days.items()]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--out', required=True, type=Path)
    p.add_argument('--raw', type=Path, default=RAW)
    a = p.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    manifest = {'meridian_deg': MERIDIAN, 'trigger_distance_deg': APPROACH_DEGREES, 'max_gap_s': MAX_GAP,
                'history_s': HISTORY.tolist(), 'horizons_s': HORIZONS.tolist(), 'splits': {}}
    previous_end = -np.inf
    for name, rows, counts in cohort(a.raw):
        flight, day, direction, times, hist, truth, origin, target, event = map(np.array, zip(*rows, strict=True))
        if min(times) + HISTORY.min() <= previous_end:
            raise ValueError('Complete observation and scoring dates are not disjoint')
        previous_end = max(times) + HORIZONS.max()
        path = a.out / f'{name}.npz'
        np.savez_compressed(path, flight=flight, source_date=day, direction=direction, cutoff=times,
                            history=hist, truth=truth, origin_lat_lon_ft=origin, meridian_east_m=target, crossing_s=event)
        manifest['splits'][name] = {'counts': dict(counts), 'eastbound': int(sum(direction > 0)), 'westbound': int(sum(direction < 0)),
                                    'crossings': int(sum(event >= 0)), 'dates': sorted(set(day)),
                                    'window_sha256': hashlib.sha256(path.read_bytes()).hexdigest()}
        print(name, manifest['splits'][name])
    (a.out / 'cohort.json').write_text(json.dumps(manifest, indent=2) + '\n')


if __name__ == '__main__':
    main()
