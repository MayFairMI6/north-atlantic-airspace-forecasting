"""SUBSTANTIVE: compare six locally fitted Bay Area endpoint forecast arms."""

import argparse
import csv
import hashlib
import json
import math
import platform
from pathlib import Path

import numpy as np
import torch

from benchmark_sfo_flow_tiny import REPORTS_PER_BLOCK
from run_oceanic_report_forecasts import (
    BATCH, FIT_STEPS, FLOW_STEPS, HORIZONTAL_COMPONENTS, SEEDS, SQUARE_METRES_PER_SQUARE_KM, WIDTH,
    errors, flow_model,
)


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / 'outputs/forecast_pilot/sfo_matched_v1'
DEFAULT_INPUT = ROOT / 'outputs/forecast_pilot/sfo_independent_v1/windows.npz'
# The longest velocity center uses the three most recent native reports.
# Three reports support both a last-displacement velocity and a least-squares slope. Giving
# both methods that same prefix isolates the velocity estimator.
MAX_CENTER_REPORTS = 3
INTERPOLATION_GAP_QUANTILES = [.5, .9, 1]  # Median, p90 and maximum, in seconds.
VELOCITY_AUDIT_ROWS_PER_COHORT = 30
SYNTHETIC_VELOCITY_CHECK_ATOL_M = 1e-10
PROJECTED_VELOCITY_CHECK_ATOL_M = 1e-7
FLOW_DRAW_BLOCK_WINDOWS = 256  # Bound the number of repeated conditioning rows.
ENERGY_BLOCK_WINDOWS = 256  # Bound pairwise-draw distances in memory.
MIN_BOOTSTRAP_CLUSTERS = 2
MEAN_BOOTSTRAP_BLOCK_REPLICATES = 100
AREA_BOOTSTRAP_BLOCK_REPLICATES = 50

ARM_LABELS = {
    'two_velocity': 'Two-report velocity',
    'three_velocity': 'Three-report velocity',
    'two_historical': 'Two-report historical residuals',
    'three_historical': 'Three-report historical residuals',
    'two_flow': 'Two-report compact flow',
    'three_flow': 'Three-report compact flow',
}
METRICS = ('endpoint_m', 'energy_m', 'coverage')
PAIRS = (
    ('three_velocity', 'two_velocity'),
    ('three_historical', 'two_historical'),
    ('three_flow', 'two_flow'),
    ('two_historical', 'two_velocity'),
    ('three_historical', 'three_velocity'),
    ('two_flow', 'two_velocity'),
    ('three_flow', 'three_velocity'),
    ('two_flow', 'two_historical'),
    ('three_flow', 'three_historical'),
)
CONTRASTS = {f'{a}_minus_{b}': {a: 1, b: -1} for a, b in PAIRS}
CONTRASTS['center_by_residual_interaction'] = {
    'three_flow': 1, 'three_historical': -1, 'two_flow': -1, 'two_historical': 1,
}


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def hash_identifiers(values):
    return hashlib.sha256('\n'.join(map(str, sorted(values))).encode()).hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')


def endpoint_positions(times, xy, target, maximum_gap):
    """Use an exact future report or a short interpolation bracket.

    Times are strictly positive seconds relative to issue. Positions have
    shape [window, future report, east/north], in projected metres.
    """
    left_index = (times < target).sum(axis=1) - 1
    right_index = left_index + 1
    rows = np.arange(len(times))
    left_time = times[rows, left_index.clip(0)]
    right_time = times[rows, right_index.clip(max=times.shape[1] - 1)]
    left_xy = xy[rows, left_index.clip(0)]
    right_xy = xy[rows, right_index.clip(max=times.shape[1] - 1)]
    right_exists = right_index < times.shape[1]
    exact = right_exists & (right_time == target) & np.isfinite(right_xy).all(axis=1)
    gap = right_time - left_time
    bracket = (
        (left_index >= 0) & right_exists & (target < right_time)
        & (gap <= maximum_gap) & np.isfinite(left_xy).all(axis=1)
        & np.isfinite(right_xy).all(axis=1)
    )
    positions = np.full((len(times), HORIZONTAL_COMPONENTS), np.nan)
    positions[exact] = right_xy[exact]
    weight = (target - left_time[bracket]) / gap[bracket]
    positions[bracket] = left_xy[bracket] + weight[:, None] * (right_xy[bracket] - left_xy[bracket])
    status = np.select([exact, bracket], ['exact', 'interpolated'], default='unverified')
    return positions, status, np.where(exact, 0, np.where(bracket, gap, np.nan))


def motion_stratum(origin, times, xy, endpoint, protocol):
    # This function consumes realized motion only to define test scoring
    # strata. Its output is never passed to fit, draw generation or calibration.
    inner = [endpoint_positions(times, xy, t, protocol['maximum_verification_gap_s'])[0]
             for t in protocol['motion_chord_times_s'][1:-1]]
    chords = np.diff(np.stack([origin, *inner, endpoint], axis=1), axis=1)
    headings = np.arctan2(chords[..., 1], chords[..., 0])
    differences = np.diff(headings, axis=1)
    wrapped = (differences + np.pi) % (2 * np.pi) - np.pi
    amount = np.rad2deg(np.abs(wrapped).sum(axis=1))
    valid = (np.linalg.norm(chords, axis=2) >= protocol['minimum_motion_chord_m']).all(axis=1)
    amount[~valid] = np.nan
    labels = np.select(
        [~valid, amount <= protocol['straight_max_degrees'], amount >= protocol['turning_min_degrees']],
        ['unclassified', 'straight', 'turning'], default='intermediate',
    )
    return labels, amount


def validate_arrays(data):
    ht = data['history_t_s'].astype(np.float64)
    ft = data['future_t_s'].astype(np.float64)
    n = len(ht)
    if ht.shape != (n, REPORTS_PER_BLOCK) or ft.shape != ht.shape:
        raise ValueError('Expected matching 43-report history and outcome time arrays')
    if not (np.isfinite(ht).all() and np.isfinite(ft).all() and (ht[:, -1] == 0).all()
            and (ft[:, 0] > 0).all() and (np.diff(ht, axis=1) > 0).all()
            and (np.diff(ft, axis=1) > 0).all()):
        raise ValueError('Each prefix must end at issue, followed by strictly ascending outcomes')
    issue = data['issue_time_unix_s'].astype(np.float64)
    split = data['split'].astype(str)
    flight = data['flight_id'].astype(str)
    window = data['window_id'].astype(str)
    icao = data['icao24'].astype(str) if 'icao24' in data else None
    if not np.isfinite(issue).all() or len(np.unique(window)) != n:
        raise ValueError('Issue times must be finite and window identifiers unique')
    day = issue.astype('int64').astype('datetime64[s]').astype('datetime64[D]').astype(str)
    if 'source_utc_date' in data and not np.array_equal(day, data['source_utc_date']):
        raise ValueError('UTC issue dates differ from the declared source dates')
    phases = ('train', 'val', 'test')
    if set(np.unique(split)) != set(phases):
        raise ValueError('Development, calibration and test partitions are required')
    by_phase = {phase: split == phase for phase in phases}
    to_check = {'flight': flight, 'UTC issue day': day}
    if icao is not None:
        to_check['ICAO aircraft address'] = icao
    for name, identifiers in to_check.items():
        blocked = [set(identifiers[by_phase[phase]]) for phase in phases]
        if sum(map(len, blocked)) != len(set.union(*blocked)):
            raise ValueError(f'{name} overlaps chronological partitions')
    # Check the complete observed time spans, not just issue points.
    for earlier, later in zip(phases[:-1], phases[1:], strict=True):
        a, b = by_phase[earlier], by_phase[later]
        if np.max(issue[a] + ft[a, -1]) >= np.min(issue[b] + ht[b, 0]):
            raise ValueError(f'Timestamp ranges overlap between {earlier} and {later}')
    return ht, ft, issue, split, flight, window, day, icao


def velocity_centers(t, local_history, horizon):
    """Use actual report times, anchoring both forecasts at the last position."""
    centered_time = t - t.mean(axis=1, keepdims=True)
    slope_three = np.einsum('nt,ntd->nd', centered_time, local_history)
    slope_three /= (centered_time ** 2).sum(axis=1, keepdims=True)
    slope_two = local_history[:, 1, :] / t[:, 1, None]
    return slope_two * horizon, slope_three * horizon


def assemble(source, protocol):
    with np.load(source, allow_pickle=False) as raw:
        ht, ft, issue, split, flight, window, day, icao = validate_arrays(raw)
        history = raw['history_xyz_m'][:, -MAX_CENTER_REPORTS:, :HORIZONTAL_COMPONENTS].astype(np.float64)
        future = raw['future_xyz_m'][:, :, :HORIZONTAL_COMPONENTS].astype(np.float64)
    horizon = protocol['horizon_s']
    truth_xy, target_status, bracket_gap = endpoint_positions(
        ft, future, horizon, protocol['maximum_verification_gap_s'],
    )
    history_t = ht[:, -MAX_CENTER_REPORTS:]
    displacement = history - history[:, -1, None]
    chord = -displacement[:, 1]
    chord_length = np.linalg.norm(chord, axis=1)
    prefix_ok = (np.isfinite(history).all(axis=(1, 2))
                 & (chord_length >= protocol['minimum_latest_history_chord_m']))
    issues = np.isfinite(truth_xy).all(axis=1) & prefix_ok
    motions, turn_degrees = motion_stratum(history[:, -1], ft, future, truth_xy, protocol)

    # Both velocity definitions and the residual models share the same frame,
    # drawn from the latest observed segment alone. A rotation does not change
    # horizontal errors or disk area. Along-heading is x and left is y.
    unit = chord[issues] / chord_length[issues, None]
    basis = np.stack((unit, np.column_stack((-unit[:, 1], unit[:, 0]))), axis=-1)
    local_history = np.einsum('ntd,ndk->ntk', displacement[issues], basis)
    local_truth = np.einsum('nd,ndk->nk', truth_xy[issues] - history[issues, -1], basis)
    t = history_t[issues]
    two, three = velocity_centers(t, local_history, horizon)
    # Latest point is the origin and the penultimate point has zero lateral
    # coordinate by construction. Keep the remaining nontrivial prefix inputs.
    x = np.column_stack((t[:, :2], local_history[:, 0, :], local_history[:, 1, 0]))
    score = {
        'x': x, 'two': two, 'three': three, 'truth': local_truth, 'day': day[issues],
        'flight': flight[issues], 'window': window[issues], 'issue': issue[issues],
        'split': split[issues], 'motion': motions[issues], 'turn_degrees': turn_degrees[issues],
        'verification': target_status[issues], 'bracket_gap_s': bracket_gap[issues],
        'history_projected_xy_m': history[issues], 'history_time_s': t,
        'basis': basis, 'target_projected_xy_m': truth_xy[issues],
    }
    if icao is not None:
        score['icao'] = icao[issues]
    cohorts, cohort_receipt = {}, {}
    for phase in ('train', 'val', 'test'):
        candidate = split == phase
        selected = score['split'] == phase
        cohort = {key: values[selected] for key, values in score.items()}
        cohorts[phase] = cohort
        dates, counts = np.unique(cohort['day'], return_counts=True)
        if not len(dates):
            raise ValueError(f'No verified +{horizon}s endpoints in {phase}')
        interpolation_gaps = cohort['bracket_gap_s'][cohort['verification'] == 'interpolated']
        cohort_receipt[phase] = {
            'source_windows': int(candidate.sum()),
            'prefix_failed': int(np.count_nonzero(candidate & ~prefix_ok)),
            'unverified_endpoint_with_valid_prefix': int(np.count_nonzero(candidate & prefix_ok & ~issues)),
            'verified_windows': int(selected.sum()),
            'exact_endpoints': int(np.count_nonzero(cohort['verification'] == 'exact')),
            'interpolated_endpoints': int(np.count_nonzero(cohort['verification'] == 'interpolated')),
            'interpolation_gap_p50_p90_max_s': (np.quantile(interpolation_gaps, INTERPOLATION_GAP_QUANTILES).tolist()
                                                 if len(interpolation_gaps) else None),
            'flights': len(np.unique(cohort['flight'])),
            'windows_by_issue_day_utc': dict(zip(dates.tolist(), counts.tolist(), strict=True)),
            'window_ids_sha256': hash_identifiers(cohort['window']),
        }
        if icao is not None:
            cohort_receipt[phase]['aircraft'] = len(np.unique(cohort['icao']))
    return cohorts, cohort_receipt


def audit_velocity(cohorts, horizon):
    # Cross-check the vectorized, rotated slope against an independent scalar
    # two-point calculation and least-squares fit in projected east/north.
    t = np.array([[-13., -4., 0.]])
    velocity = np.array([17., -4.])
    two, three = velocity_centers(t, t[:, :, None] * velocity, horizon)
    np.testing.assert_allclose(two[0], velocity * horizon, atol=SYNTHETIC_VELOCITY_CHECK_ATOL_M, rtol=0)
    np.testing.assert_allclose(three[0], velocity * horizon, atol=SYNTHETIC_VELOCITY_CHECK_ATOL_M, rtol=0)
    worst = {'two': 0., 'three': 0.}
    for cohort in cohorts.values():
        selected = np.unique(np.linspace(0, len(cohort['x']) - 1, VELOCITY_AUDIT_ROWS_PER_COHORT, dtype=int))
        for row in selected:
            actual_history = cohort['history_projected_xy_m'][row]
            historical_times = cohort['history_time_s'][row]
            expected = {
                'two': (actual_history[-1] - actual_history[-2]) / -historical_times[-2] * horizon,
                'three': np.polyfit(historical_times, actual_history - actual_history[-1], 1)[0] * horizon,
            }
            for mode, projected in expected.items():
                vector = cohort['basis'][row] @ cohort[mode][row]
                np.testing.assert_allclose(vector, projected, atol=PROJECTED_VELOCITY_CHECK_ATOL_M, rtol=0)
                worst[mode] = max(worst[mode], float(np.max(np.abs(vector - projected))))
    return worst


@torch.no_grad()
def flow_draws(model, features, center, scale, noise, euler_steps):
    result = np.empty(noise.shape, dtype=np.float64)
    n_draws = noise.shape[1]
    for start in range(0, len(features), FLOW_DRAW_BLOCK_WINDOWS):
        block = slice(start, start + FLOW_DRAW_BLOCK_WINDOWS)
        context = torch.as_tensor(features[block], dtype=torch.float32).repeat_interleave(n_draws, dim=0)
        state = noise[block].reshape(-1, HORIZONTAL_COMPONENTS).clone()
        for step in range(euler_steps):
            time = torch.full((len(state), 1), step / euler_steps)
            field = model(torch.cat((state, time, context), dim=1))
            state += field / euler_steps
        result[block] = state.numpy().reshape(-1, n_draws, HORIZONTAL_COMPONENTS) * scale + center[block, None]
    return result


def generate_forecasts(cohorts, protocol, output):
    train, calibration, test = (cohorts[key] for key in ('train', 'val', 'test'))
    phases = (calibration, test)
    mean = train['x'].mean(axis=0)
    std = np.maximum(train['x'].std(axis=0), protocol['feature_std_floor_s_m'])
    feature_arrays = [(phase['x'] - mean) / std for phase in (train, *phases)]
    n_seeds = len(protocol['flow_fit_seeds'])
    n_draws = protocol['draws_per_seed']
    # Match residual draws across the velocity centers with common random
    # numbers, including the empirical archive indices and flow base noise.
    rng = np.random.default_rng(protocol['historical_sampling_seed'])
    historical_indices = [rng.integers(len(train['x']), size=(len(phase['x']), n_seeds * n_draws))
                          for phase in phases]
    generator = torch.Generator().manual_seed(protocol['flow_sampling_seed'])
    noise = [[torch.randn((len(phase['x']), n_draws, HORIZONTAL_COMPONENTS), generator=generator)
              for phase in phases] for _ in range(n_seeds)]
    forecasts, residual_scales, checkpoint = {}, {}, {}
    for center in ('two', 'three'):
        archive = train['truth'] - train[center]
        scale = max(protocol['flow_residual_scale_floor_m'],
                    float(np.quantile(np.linalg.norm(archive, axis=1),
                                      protocol['flow_training_residual_scale_quantile'])))
        residual_scales[center] = scale
        forecasts[f'{center}_velocity'] = [phase[center][:, None] for phase in phases]
        forecasts[f'{center}_historical'] = [phase[center][:, None] + archive[indices]
                                             for phase, indices in zip(phases, historical_indices, strict=True)]
        seed_draws = []
        for seed, shared_noise in zip(protocol['flow_fit_seeds'], noise, strict=True):
            print(f'Fitting {center}-report flow with seed {seed}', flush=True)
            model = flow_model(feature_arrays[0], archive / scale, seed)
            checkpoint[f'{center}_{seed}'] = model.state_dict()
            seed_draws.append([flow_draws(model, features, phase[center], scale, base,
                                          protocol['flow_euler_steps'])
                               for features, phase, base in zip(feature_arrays[1:], phases, shared_noise, strict=True)])
        forecasts[f'{center}_flow'] = [np.concatenate(draws, axis=1) for draws in zip(*seed_draws, strict=True)]
    torch.save(checkpoint, output / 'flow_weights.pt')
    normalization = {'feature_mean_s_m': mean.tolist(), 'feature_std_s_m': std.tolist(),
                     'flow_residual_scale_m': residual_scales}
    return forecasts, normalization


def evaluate(ensemble, truth):
    # Pairwise distances scale quadratically with the number of draws. Keep
    # memory bounded while using the same energy-score formula as Atlantic.
    point, energy = np.empty(len(truth)), np.empty(len(truth))
    for start in range(0, len(truth), ENERGY_BLOCK_WINDOWS):
        block = slice(start, start + ENERGY_BLOCK_WINDOWS)
        point[block], energy[block] = errors(ensemble[block], truth[block])
    if not np.isfinite(point).all() or not np.isfinite(energy).all():
        raise ValueError('Nonfinite endpoint or energy score')
    return point, energy


def test_strata(cohort):
    return {'all': np.ones(len(cohort['x']), dtype=bool),
            **{group: cohort['motion'] == group
               for group in ('straight', 'turning', 'intermediate', 'unclassified')}}


def initial_scores(forecasts, calibration, test, protocol):
    probability = protocol['nominal_disk_coverage']
    rank = math.ceil((len(calibration['truth']) + 1) * probability)
    if rank > len(calibration['truth']):
        raise ValueError('Too few calibration windows for the nominal radius')
    groups = test_strata(test)
    results, cal_errors, test_metrics = {}, {}, {}
    for arm in ARM_LABELS:
        cal_draws, test_draws = forecasts[arm]
        cal_errors[arm] = np.linalg.norm(cal_draws.mean(axis=1) - calibration['truth'], axis=1)
        rad = float(np.partition(cal_errors[arm], rank - 1)[rank - 1])
        point, energy = evaluate(test_draws, test['truth'])
        if arm.endswith('_velocity'):
            assert np.array_equal(point, energy)
        covered = point <= rad
        area = float(np.pi * rad ** 2 / SQUARE_METRES_PER_SQUARE_KM)
        test_metrics[arm] = np.column_stack((point, energy, covered))
        results[arm] = {
            'radius_m': rad, 'area_km2': area,
            'calibration_window_coverage': float((cal_errors[arm] <= rad).mean()),
            'strata': {group: {metric: float(value) for metric, value in
                               zip(METRICS, test_metrics[arm][keep].mean(axis=0), strict=True)}
                       for group, keep in groups.items() if keep.any()},
        }
    return rank, results, cal_errors, test_metrics


def bootstrap_means(matrix, cluster, protocol):
    # All arm/metric columns share the same cluster draws. Each replication
    # retains every window in a sampled cluster, including repeated windows.
    labels, inverse = np.unique(cluster, return_inverse=True)
    n = len(labels)
    if n < MIN_BOOTSTRAP_CLUSTERS:
        return None
    sums = np.zeros((n, matrix.shape[1]))
    np.add.at(sums, inverse, matrix)
    sizes = np.bincount(inverse)
    seed = protocol['bootstrap_seed']
    rng = np.random.default_rng(seed)
    count = protocol['bootstrap_replicates']
    sampled_means = np.empty((count, matrix.shape[1]))
    probability = np.full(n, 1 / n)
    for start in range(0, count, MEAN_BOOTSTRAP_BLOCK_REPLICATES):
        block = slice(start, min(start + MEAN_BOOTSTRAP_BLOCK_REPLICATES, count))
        sampled = rng.multinomial(n, probability, size=block.stop - start)
        sampled_means[block] = (sampled @ sums) / (sampled @ sizes)[:, None]
    tail = (1 - protocol['interval_probability']) / 2
    return np.quantile(sampled_means, [tail, 1 - tail], axis=0).T.tolist()


def bootstrap_areas(cal_errors, cluster, protocol):
    """Paired radius uncertainty under resampling of calibration clusters."""
    labels, inverse = np.unique(cluster, return_inverse=True)
    n = len(labels)
    if n < MIN_BOOTSTRAP_CLUSTERS:
        return None
    sorted_rows = {arm: np.argsort(values, kind='stable') for arm, values in cal_errors.items()}
    count = protocol['bootstrap_replicates']
    rng = np.random.default_rng(protocol['bootstrap_seed'])
    sampling_prob = np.full(n, 1 / n)
    nominal = protocol['nominal_disk_coverage']
    sampled_area = np.empty((count, len(ARM_LABELS)))
    n_per_cluster = np.bincount(inverse)
    for start in range(0, count, AREA_BOOTSTRAP_BLOCK_REPLICATES):
        block = slice(start, min(start + AREA_BOOTSTRAP_BLOCK_REPLICATES, count))
        weights = rng.multinomial(n, sampling_prob, size=block.stop - start)
        sizes = weights @ n_per_cluster
        ranks = np.ceil((sizes + 1) * nominal).astype(int)
        if (ranks > sizes).any():
            raise ValueError('A calibration cluster replication is too small to estimate area')
        for j, arm in enumerate(ARM_LABELS):
            order = sorted_rows[arm]
            accumulated = np.cumsum(weights[:, inverse[order]], axis=1)
            index = (accumulated < ranks[:, None]).sum(axis=1)
            sampled_area[block, j] = np.pi * cal_errors[arm][order[index]] ** 2 / SQUARE_METRES_PER_SQUARE_KM
    return sampled_area


def contrast_weights():
    return np.array([[contrast.get(arm, 0) for arm in ARM_LABELS] for contrast in CONTRASTS.values()])


def area_intervals(cal_errors, calibration, protocol):
    weights = contrast_weights()
    tail = (1 - protocol['interval_probability']) / 2
    intervals = {}
    for name in ('day', 'flight'):
        sampled = bootstrap_areas(cal_errors, calibration[name], protocol)
        intervals[name] = (None if sampled is None else
                           np.quantile(sampled @ weights.T, [tail, 1 - tail], axis=0).T.tolist())
    return intervals


def paired_results(test_metrics, test, protocol):
    weights = contrast_weights()
    arm_array = np.stack(list(test_metrics.values()), axis=1)
    contrast_array = np.einsum('ca,nam->ncm', weights, arm_array)
    result, strata = {}, {}
    for group, keep in test_strata(test).items():
        labels, counts = np.unique(test['day'][keep], return_counts=True)
        strata[group] = {'n': int(keep.sum()), 'flights': len(np.unique(test['flight'][keep])),
                         'issue_days': len(labels), 'windows_by_issue_day': dict(zip(labels.tolist(), counts.tolist()))}
        if not keep.any():
            continue
        delta = contrast_array[keep]
        by_issue_day = {day: delta[test['day'][keep] == day].mean(axis=0) for day in labels}
        matrix = delta.reshape(len(delta), -1)
        intervals = {}
        cluster_types = ('day', 'flight', 'icao') if 'icao' in test else ('day', 'flight')
        for cluster in cluster_types:
            quantiles = bootstrap_means(matrix, test[cluster][keep], protocol)
            intervals[cluster] = (None if quantiles is None else
                                  np.asarray(quantiles).reshape(len(CONTRASTS), len(METRICS), 2))
        result[group] = {}
        for i, name in enumerate(CONTRASTS):
            result[group][name] = {
                metric: {
                    'delta': float(delta[:, i, j].mean()),
                    'paired_95_by_issue_day': None if intervals['day'] is None else intervals['day'][i, j].tolist(),
                    'paired_95_by_flight': None if intervals['flight'] is None else intervals['flight'][i, j].tolist(),
                    'paired_95_by_aircraft': None if intervals.get('icao') is None else intervals['icao'][i, j].tolist(),
                    'delta_by_issue_day': {day: float(means[i, j]) for day, means in by_issue_day.items()},
                }
                for j, metric in enumerate(METRICS)
            }
    return result, strata


def save_forecasts(output, cohorts, forecasts, test_metrics):
    output_arrays = {}
    for tag, block in (('calibration', cohorts['val']), ('test', cohorts['test'])):
        for name in ('window', 'flight', 'day', 'issue', 'basis', 'truth', 'verification', 'bracket_gap_s',
                     'target_projected_xy_m', 'history_time_s', 'history_projected_xy_m'):
            output_arrays[f'{tag}_{name}'] = block[name]
        if 'icao' in block:
            output_arrays[f'{tag}_icao'] = block['icao']
    for arm, (cal, test) in forecasts.items():
        output_arrays[f'{arm}_calibration_draws_m'] = cal
        output_arrays[f'{arm}_test_draws_m'] = test
    np.savez_compressed(output / 'endpoint_draws.npz', **output_arrays)
    test = cohorts['test']
    fields = ['window', 'flight', 'day', 'issue', 'motion', 'turn_degrees', 'verification', 'bracket_gap_s']
    columns = {key: test[key] for key in fields}
    if 'icao' in test:
        columns['icao'] = test['icao']
    for arm, scores in test_metrics.items():
        columns.update({f'{arm}_{metric}': scores[:, j] for j, metric in enumerate(METRICS)})
    with (output / 'test_window_scores.csv').open('w', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(columns)
        writer.writerows(zip(*columns.values(), strict=True))


def run(source, protocol_path, output):
    config = json.loads(protocol_path.read_text())
    files = [source, protocol_path, Path(__file__), Path(__file__).with_name('run_oceanic_report_forecasts.py')]
    manifests = [source.with_name(name) for name in ('data_manifest.json', 'acquisition_manifest.json')]
    files.extend(path for path in manifests if path.is_file())
    input_hashes = {str(path.resolve()): sha256(path) for path in files}
    if manifests[0].is_file():
        declared = json.loads(manifests[0].read_text())['dataset_sha256']
        if declared != input_hashes[str(source.resolve())]:
            raise ValueError('The window archive differs from the source manifest')
    frozen_model = (tuple(config['flow_fit_seeds']), config['flow_updates_per_seed'], config['flow_width'],
                    config['flow_fit_batch'], config['flow_euler_steps'])
    if frozen_model != (SEEDS, FIT_STEPS, WIDTH, BATCH, FLOW_STEPS):
        raise ValueError('Protocol and reused flow implementation differ')
    if config['motion_chord_times_s'][0] != 0 or config['motion_chord_times_s'][-1] != config['horizon_s']:
        raise ValueError('Motion chords must span issue to verification')
    torch.set_num_threads(config['torch_threads'])
    torch.use_deterministic_algorithms(True)
    cohorts, cohort_receipt = assemble(source, config)
    audit = audit_velocity(cohorts, config['horizon_s'])
    print(json.dumps(cohort_receipt), flush=True)
    output.mkdir(parents=True, exist_ok=True)
    forecasts, normalization = generate_forecasts(cohorts, config, output)
    calibration, test = cohorts['val'], cohorts['test']
    rank, scores, cal_errors, per_window = initial_scores(forecasts, calibration, test, config)
    paired, strata = paired_results(per_window, test, config)
    area_ci = area_intervals(cal_errors, calibration, config)
    area = np.asarray([scores[arm]['area_km2'] for arm in ARM_LABELS])
    area_deltas = contrast_weights() @ area
    paired_areas = {
        name: {'delta_km2': float(area_deltas[j]),
               'paired_95_calibration_days_km2': None if area_ci['day'] is None else area_ci['day'][j],
               'paired_95_calibration_flights_km2': None if area_ci['flight'] is None else area_ci['flight'][j]}
        for j, name in enumerate(CONTRASTS)
    }
    save_forecasts(output, cohorts, forecasts, per_window)
    result = {
        'study': config['study'],
        'protocol': config,
        'inputs_sha256': input_hashes,
        'outputs_sha256': {name: sha256(output / name) for name in
                           ('endpoint_draws.npz', 'test_window_scores.csv', 'flow_weights.pt')},
        'runtime': {'python': platform.python_version(), 'numpy': np.__version__, 'torch': torch.__version__,
                    'platform': platform.platform()},
        'chronology_audit': {'full_window_spans_disjoint': True, 'issue_days_disjoint': True,
                             'flights_disjoint': True, 'icao_aircraft_disjoint': 'icao' in test},
        'velocity_independent_check_max_abs_change_m': audit,
        'cohorts': cohort_receipt,
        'fit_normalization': normalization,
        'calibration_rank': rank,
        'stratum_counts': strata,
        'scores': scores,
        'paired_contrasts': paired,
        'paired_calibration_area_contrasts': paired_areas,
    }
    write_json(output / 'results.json', result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--input', type=Path, default=DEFAULT_INPUT)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUT)
    parser.add_argument('--protocol', type=Path, default=DEFAULT_OUT / 'protocol.json')
    args = parser.parse_args()
    result = run(args.input, args.protocol, args.output)
    for arm, values in result['scores'].items():
        print(arm, values['strata']['all'], 'area_km2', values['area_km2'])


if __name__ == '__main__':
    main()
