"""SUBSTANTIVE: build and score a chronological JFK arrival and departure pilot."""

import argparse
from collections import Counter, defaultdict
import copy
import csv
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import numpy as np

from build_prefix_eligible_jfk import read_tracks
from forecast_flow_pilot import prepare_history

ROOT = Path(__file__).resolve().parents[1]
PRC = ROOT / 'data/private/international_surface_transfer_v1/raw'
JFK_LAT, JFK_LON = 40.6398, -73.7789
PRC_DAYS = (
    '2022-05-03', '2022-05-05', '2022-05-10', '2022-05-12', '2022-05-17', '2022-05-19',
    '2022-05-22', '2022-05-24', '2022-05-26', '2022-05-29', '2022-05-31', '2022-06-02',
)
HISTORY = np.arange(-55, 1, 5)
HORIZONS = np.arange(5, 31, 5)
SPLITS = ('train', 'validation', 'test')
PHASES = ('arrival_proxy', 'departure_proxy')
SCALE_M = 100.0
MAX_VERTICAL_MPS = 30.0


def point(rows, frame):
    observations = rows.get(frame, ())
    if len(observations) != 1:
        return None
    observation = observations[0]
    if not (observation.aircraft and observation.original and np.isfinite(observation[:3]).all()):
        return None
    if observation.altitude_ft < -50:
        return None
    return observation


def classify(history):
    """Use only the measured prefix to identify a low-altitude approach or climb-out proxy."""
    end = history[-1]
    altitude_change = end[2] - history[0, 2]
    ranges = np.linalg.norm(history[:, :2], axis=1)
    radial_change = ranges[-1] - ranges[0]
    if not (112.5 <= end[2] <= 5000 and end[3] >= 60 and ranges[-1] <= 10_000):
        return None
    if altitude_change <= -150 and radial_change <= -500:
        return 'arrival_proxy'
    if altitude_change >= 150 and radial_change >= 500:
        return 'departure_proxy'
    return None


def positions_m(observations):
    # The input reader converts horizontal kilometres to metres. Altitude is still in feet MSL.
    return np.asarray([p[:3] for p in observations], dtype=np.float64) * [1, 1, 0.3048]


def digest(path):
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def build(paths):
    data = {split: [] for split in SPLITS}
    coverage = []
    for index, path in enumerate(paths):
        day = datetime.fromtimestamp(int(path.stem.rsplit('_', 1)[1]), timezone.utc).date().isoformat()
        split = SPLITS[0 if index < 6 else 1 if index < 8 else 2]
        counts = Counter()
        tracks = read_tracks(path, counts)
        for track, rows in tracks.items():
            # Pick at most one causal cutoff per source-day track and phase. If its
            # labels are missing, count it as unscoreable instead of moving the cutoff.
            seen = set()
            for cutoff in range(min(rows) + 55, max(rows) + 1, 5):
                end = point(rows, cutoff)
                if end is None or not (112.5 <= end.altitude_ft <= 5000 and end.speed_kt >= 60):
                    continue
                prefix = [point(rows, cutoff + int(offset)) for offset in HISTORY]
                if any(p is None for p in prefix):
                    continue
                phase = classify(np.asarray([p[:4] for p in prefix]))
                if phase is None or phase in seen:
                    continue
                seen.add(phase)
                counts[f'{phase}_eligible'] += 1
                future = [point(rows, cutoff + int(offset)) for offset in HORIZONS]
                if any(p is None for p in future):
                    continue
                absolute = positions_m(prefix + future)
                key = f'{day}/{track}'
                data[split].append((absolute - absolute[11], phase, key, cutoff, absolute[11]))
                counts[f'{phase}_scoreable'] += 1
        record = dict(date=day, split=split, source=str(path.relative_to(ROOT)), sha256=digest(path))
        coverage.append(record | dict(counts))
        print(day, split, {k: v for k, v in counts.items() if k.endswith(('eligible', 'scoreable'))}, flush=True)
    return data, coverage


def interpolate(times, positions, wanted):
    """Interpolate within observed brackets of at most ten seconds, with no extrapolation."""
    right = np.searchsorted(times, wanted)
    if np.any(right == len(times)):
        return None
    exact = times[right] == wanted
    left = np.where(exact, right, right - 1)
    if np.any(left < 0) or np.any(times[right] - times[left] > 10):
        return None
    return np.column_stack([np.interp(wanted, times, axis) for axis in positions.T])


def plausible_altitude(times, positions, start, end):
    # Check raw consecutive reports, including any interpolation brackets.
    # z here is in feet. A gross one-report altitude jump can dominate CV.
    left = max(0, np.searchsorted(times, start, side='right') - 1)
    right = np.searchsorted(times, end) + 1
    climb_mps = np.diff(positions[left:right, 2]) * 0.3048 / np.diff(times[left:right])
    return bool(np.all(np.abs(climb_mps) <= MAX_VERTICAL_MPS))


def build_prc(paths, *, excluded_flights=(), test_only=False, source_days=None,
              airport='KJFK', reference=(JFK_LAT, JFK_LON), departure_only=False, on_eligible=None):
    import pyarrow.compute as pc
    import pyarrow.dataset as ds

    phases = {}
    flight_list = PRC / 'flight_list.csv'
    with flight_list.open(newline='') as source:
        for row in csv.DictReader(source):
            arrival = row['ades'] == airport
            departure = row['adep'] == airport
            if arrival != departure and (departure or not departure_only):
                phases[int(row['flight_id'])] = PHASES[0 if arrival else 1]
    ref_lat, ref_lon = reference
    field = ds.field
    # Include an apron around the study area so the ± time windows can extend
    # outside the 10 km cutoff radius without conditioning on future position.
    latitude = field('latitude')
    selection = (latitude > ref_lat - 0.25) & (latitude < ref_lat + 0.25)
    selection &= (field('longitude') > ref_lon - 0.33) & (field('longitude') < ref_lon + 0.33)
    selection &= field('flight_id').isin(list(phases))
    fields = ['flight_id', 'timestamp', 'latitude', 'longitude', 'altitude', 'groundspeed']
    data = {split: [] for split in SPLITS}
    coverage = []
    used = set(map(int, excluded_flights))
    for index, path in enumerate(paths):
        day = path.name[:10]
        split = 'test' if test_only else SPLITS[0 if index < 6 else 1 if index < 9 else 2]
        counts = Counter()
        table = ds.dataset(path).to_table(columns=fields, filter=selection)
        tracks = defaultdict(list)
        times = pc.cast(table['timestamp'], 'int64').to_numpy() / 1e9
        values = np.column_stack([table[name].to_numpy() for name in fields[2:]])
        values[:, 0] = np.deg2rad(values[:, 0] - ref_lat) * 6_371_000
        values[:, 1] = np.deg2rad(values[:, 1] - ref_lon) * 6_371_000 * np.cos(np.deg2rad(ref_lat))
        for flight, ts, (north, east, altitude, speed) in zip(table['flight_id'].to_pylist(), times, values):
            if np.isfinite([ts, north, east, altitude]).all() and altitude >= -50:
                tracks[flight].append((ts, east, north, altitude, speed))
        counts['raw_rows'] = len(table)
        counts['tracks'] = len(tracks)
        for flight, reports in tracks.items():
            if flight in used:
                continue
            rows = np.asarray(sorted(reports))
            unique_times, multiplicity = np.unique(rows[:, 0], return_counts=True)
            rows = rows[np.isin(rows[:, 0], unique_times[multiplicity == 1])]
            times, positions = rows[:, 0], rows[:, 1:]
            phase = phases[flight]
            for idx, cutoff in enumerate(times):
                if cutoff - times[0] < 55:
                    continue
                if not (112.5 <= positions[idx, 2] <= 5000 and positions[idx, 3] >= 60):
                    continue
                # The forecast starts at a real report. No post-cutoff report
                # can enter interpolation of the twelve historical positions.
                prefix = interpolate(times[:idx + 1], positions[:idx + 1, :3], cutoff + HISTORY)
                if prefix is None or classify(np.column_stack((prefix, np.full(12, positions[idx, 3])))) != phase:
                    continue
                if not plausible_altitude(times[:idx + 1], positions[:idx + 1], cutoff - 55, cutoff):
                    counts[f'{phase}_rejected_prefix_altitude_jump'] += 1
                    continue
                used.add(flight)
                counts[f'{phase}_eligible'] += 1
                # The optional observer sees the same causal cutoff even when its future is missing.
                if on_eligible is not None:
                    on_eligible(day, str(flight), phase, cutoff, prefix * [1, 1, 0.3048])
                future = interpolate(times[idx:], positions[idx:, :3], cutoff + HORIZONS)
                if future is not None and plausible_altitude(times[idx:], positions[idx:], cutoff, cutoff + 30):
                    absolute = np.concatenate((prefix, future)) * [1, 1, 0.3048]
                    data[split].append((absolute - absolute[11], phase, str(flight), cutoff, absolute[11]))
                    if source_days is not None:
                        source_days[str(flight)] = day
                    counts[f'{phase}_scoreable'] += 1
                elif future is not None:
                    counts[f'{phase}_unscoreable_future_altitude_jump'] += 1
                break
        coverage.append(dict(date=day, split=split, source=str(path.relative_to(ROOT)), sha256=digest(path)) | dict(counts))
        print(day, split, dict(counts), flush=True)
    return data, coverage


def arrays(records):
    windows, phase, track, cutoff, origin = zip(*records)
    return np.stack(windows), np.array(phase), np.array(track), np.array(cutoff), np.stack(origin)


def cv_fit(history):
    # Additional CV control: least-squares slope over the same six recent states
    # the network sees, anchored at the last observed position.
    times = HISTORY[-6:].astype(float)
    centered = times - times.mean()
    velocity = np.einsum('t,ntd->nd', centered, history[:, -6:]) / (centered @ centered)
    return velocity[:, None, :] * HORIZONS[None, :, None]


def prepare(windows, altitude_history='full', *, history_policy='recent'):
    history = windows[:, :12]
    condition, cv = prepare_history(history, history_policy)
    if altitude_history != 'full':
        # The six states retain their x, y, z and time slots to preserve capacity.
        condition.reshape(-1, 6, 4)[..., 2] = 0
    if altitude_history == 'last_altitude_only':
        # Windows are centered at the cutoff, so zero vertical displacement
        # holds the known last altitude. Earlier z cannot enter through the CV path.
        cv[..., 2] = 0
    truth = windows[:, 12:]
    return condition, ((truth - cv) / SCALE_M).reshape(-1, 18), cv, truth


def make_model(nn):
    return nn.Sequential(nn.Linear(43, 128), nn.SiLU(), nn.Linear(128, 128), nn.SiLU(), nn.Linear(128, 18))


def sample_flow(model, condition, reference):
    import torch

    # Use the original integration and seeded draws for reproducible point forecasts.
    model.eval()
    rng = torch.Generator().manual_seed(41)
    samples = []
    with torch.no_grad():
        for start in range(0, len(condition), 64):
            batch = torch.as_tensor(condition[start:start + 64]).repeat_interleave(20, dim=0)
            residual = torch.randn((len(batch), 18), generator=rng)
            for step in range(20):
                flow_time = torch.full((len(batch), 1), step / 20)
                residual += model(torch.cat((residual, batch, flow_time), dim=1)) / 20
            residual = residual.numpy().reshape(-1, 20, 6, 3) * SCALE_M
            samples.append(residual + reference[start:start + 64, None])
    return np.concatenate(samples)


def forecast(data, out, *, altitude_history='full', history_policy='recent', history_samplers=None):
    import torch
    from torch import nn

    torch.set_num_threads(2)
    torch.manual_seed(17)
    train_x, train_y, _, _ = prepare(arrays(data['train'])[0], altitude_history, history_policy=history_policy)
    val_x, val_y, _, _ = prepare(arrays(data['validation'])[0], altitude_history, history_policy=history_policy)
    test, phase, track, cutoff, origin = arrays(data['test'])
    test_x, _, residual_reference, truth = prepare(test, altitude_history, history_policy=history_policy)
    _, cv = prepare_history(test[:, :12], 'recent')
    train_x, train_y, val_x, val_y = [torch.as_tensor(a, dtype=torch.float32) for a in (train_x, train_y, val_x, val_y)]
    model = make_model(nn)
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.001)
    validation_rng = torch.Generator().manual_seed(29)
    val_noise = torch.randn(val_y.shape, generator=validation_rng)
    val_time = torch.rand((len(val_y), 1), generator=validation_rng)
    if history_samplers is not None:
        train_sample, validation_sample, test_sample = history_samplers
        train_rng = np.random.default_rng(17)
        # Separate streams make validation and test selections independent of
        # the number of training draws. Validation keeps its subsets fixed.
        val_x = validation_sample(np.arange(len(val_y)), np.random.default_rng(29))
        test_x = test_sample(np.arange(len(test_x)), np.random.default_rng(41))

    def loss(condition, target, noise, time):
        # Regress the velocity of a straight Gaussian-to-residual path. Flow
        # time is independent of the physical time axis of the 6×3 forecast.
        state = torch.lerp(noise, target, time)
        velocity = model(torch.cat((state, condition, time), dim=1))
        return (velocity - (target - noise)).square().mean()

    trace = []
    best = float('inf')
    for step in range(1, 1501):
        ids = torch.randint(len(train_y), (min(128, len(train_y)),))
        targets = train_y[ids]
        condition = train_x[ids] if history_samplers is None else train_sample(ids.numpy(), train_rng)
        train_loss = loss(condition, targets, torch.randn_like(targets), torch.rand((len(ids), 1)))
        optimizer.zero_grad()
        train_loss.backward()
        nn.utils.clip_grad_norm_(model.parameters(), 1)
        optimizer.step()
        if step % 100 == 0:
            with torch.no_grad():
                val_loss = float(loss(val_x, val_y, val_noise, val_time))
            trace.append(dict(step=step, loss=val_loss))
            if val_loss < best:
                best, best_step, checkpoint = val_loss, step, copy.deepcopy(model.state_dict())
    model.load_state_dict(checkpoint)
    torch.save(checkpoint, out / 'model.pt')
    samples = sample_flow(model, test_x, residual_reference)
    cv_recent_fit = cv_fit(test[:, :12])
    # Sensitivity control: use the same last pair horizontally and smooth
    # quantized altitude with a six-point vertical slope.
    cv_z_fit = cv.copy()
    cv_z_fit[..., 2] = cv_recent_fit[..., 2]
    np.savez_compressed(out / 'test_predictions.npz', samples=samples, cv=cv, cv_fit=cv_recent_fit,
                        cv_z_fit=cv_z_fit, truth=truth, history=test[:, :12], phase=phase, track=track,
                        cutoff=cutoff, origin_m=origin)
    return dict(best_step=best_step, validation_trace=trace, torch=torch.__version__,
                parameters=sum(p.numel() for p in model.parameters()),
                metrics=score(truth, phase, track, flow_mean=samples.mean(axis=1), cv=cv,
                              cv_fit=cv_recent_fit, cv_z_fit=cv_z_fit))


def score(truth, phase, track, *, pairs=None, **predictions):
    if pairs is None:
        pairs = [('flow_mean', baseline) for baseline in ('cv', 'cv_fit', 'cv_z_fit')]
    errors = {}
    for name, prediction in predictions.items():
        delta = prediction - truth
        errors[name] = dict(horizontal=np.linalg.norm(delta[..., :2], axis=-1),
                            vertical=np.abs(delta[..., 2]), three_d=np.linalg.norm(delta, axis=-1))
    report = {}
    for cohort in ('all', *PHASES):
        mask = np.ones(len(phase), dtype=bool) if cohort == 'all' else phase == cohort
        tracks, track_index = np.unique(track[mask], return_inverse=True)
        if not len(tracks):
            continue
        # Resample whole day-track IDs so paired differences keep both phases together.
        bootstrap = np.random.default_rng(42).integers(len(tracks), size=(2000, len(tracks)))
        track_counts = np.bincount(track_index)[bootstrap].sum(axis=1)
        summary = dict(n_windows=int(mask.sum()), n_day_tracks=len(tracks), errors_m={}, paired_ade_delta_m={})
        for name, dimensions in errors.items():
            summary['errors_m'][name] = {axis: dict(ade=float(err[mask].mean()), fde=float(err[mask, -1].mean()))
                                         for axis, err in dimensions.items()}
        for method, baseline in pairs:
            name = baseline if method == 'flow_mean' else f'{method}_minus_{baseline}'
            summary['paired_ade_delta_m'][name] = {}
            for axis in errors[method]:
                difference = (errors[method][axis][mask] - errors[baseline][axis][mask]).mean(axis=1)
                sums = np.bincount(track_index, weights=difference)
                intervals = np.quantile(sums[bootstrap].sum(axis=1) / track_counts, [0.025, 0.975])
                summary['paired_ade_delta_m'][name][axis] = dict(mean=float(difference.mean()), ci95=intervals.tolist())
        report[cohort] = summary
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--coverage-only', action='store_true')
    parser.add_argument('--source', choices=('prc', 'amelia'), default='prc')
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    raw = ROOT / 'data/private/forecast_pilot'
    paths = sorted(raw.glob('KJFK_*.csv'), key=lambda p: int(p.stem.rsplit('_', 1)[1]))
    paths += sorted((raw / 'prefix_eligible_v1').glob('KJFK_*.csv'), key=lambda p: int(p.stem.rsplit('_', 1)[1]))
    paths.sort(key=lambda p: int(p.stem.rsplit('_', 1)[1]))
    if args.source == 'amelia':
        if len(paths) != 10 or len({p.stem.rsplit('_', 1)[1] for p in paths}) != 10:
            raise ValueError('Expected the ten distinct April 2023 JFK source dates')
        data, coverage = build(paths)
        flight_list_sha256 = None
    else:
        paths = [PRC / f'{day}_columns.parquet' for day in PRC_DAYS]
        data, coverage = build_prc(paths)
        flight_list_sha256 = digest(PRC / 'flight_list.csv')
    totals = {split: dict(Counter(row[1] for row in records)) for split, records in data.items()}
    for split in SPLITS:
        totals[split]['distinct_day_tracks'] = len({row[2] for row in data[split]})
    report = dict(dataset=args.source, flight_list_sha256=flight_list_sha256, sources=coverage, totals=totals)
    (args.out / 'coverage.json').write_text(json.dumps(report, indent=2) + '\n')
    if not args.coverage_only:
        # An exploratory fit needs at least 30 scoreable tracks per phase in
        # each split, with every held-out day represented in each phase.
        if any(totals[split].get(phase, 0) < 30 for split in SPLITS for phase in PHASES):
            raise ValueError('Insufficient phase coverage for the planned chronological pilot')
        if any(not day.get(f'{phase}_scoreable', 0) for day in coverage if day['split'] != 'train' for phase in PHASES):
            raise ValueError('A held-out day has no scoreable windows in one phase')
        result = forecast(data, args.out)
        (args.out / 'results.json').write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
