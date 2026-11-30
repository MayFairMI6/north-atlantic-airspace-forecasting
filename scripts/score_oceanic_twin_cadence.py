"""SUBSTANTIVE: compare frozen forecasts at matched simulator cutoffs and report cadences."""

import argparse
from itertools import product
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import torch

from audit_gander_shanwick_crossings import ARC_M_PER_DEGREE
from confirm_oceanic_transfer_2025 import digest, source_hashes, write_json
from run_oceanic_report_forecasts import FIT_STEPS, FLOW_STEPS, SAMPLES, SEEDS, errors, flow_model, sample
from run_oceanic_transfer import align_to_heading, empirical, heading_basis, prepare_relative, residual_archive
from simulate_oceanic_twin_cadence import OUTPUT, PROTOCOL_SHA256, ROOT, load_protocol

FROZEN_COMMIT = '607a23c'
SOURCE_DIR = ROOT / 'outputs/forecast_pilot/nat_boundaries_v1'
METHOD_LABELS = {
    'two_report_constant_velocity': 'Constant velocity',
    'source_residual_resampling': 'Residual resampling',
    'source_heading_aligned_flow': 'Heading-aligned flow',
}


def east_north(state, origin):
    """Convert latitude and longitude to local east/north metres in the source convention."""
    scale = ARC_M_PER_DEGREE * np.array([np.cos(np.deg2rad(origin[0])), 1.])
    return (state[..., [1, 0]] - origin[[1, 0]]) * scale


def assemble_inputs(config, times, prefix):
    """Only the clock and observations through issue can enter forecast construction."""
    clock = config['clock']
    cutoff = clock['cutoff_s']
    if times[-1] != cutoff or prefix.shape[1] != len(times):
        raise ValueError('Forecast assembly requires a prefix ending at issue')
    rows, crops, origins, offsets = [], [], [], []
    for run, aircraft, cadence, horizon in product(range(prefix.shape[0]), range(prefix.shape[2]),
                                                     clock['cadences_s'], clock['horizons_s']):
        history_offsets = np.arange(-2, 1) * cadence
        report_times = cutoff + history_offsets
        indices = np.searchsorted(times, report_times)
        if not np.array_equal(times[indices], report_times):
            raise ValueError('An input report is off the simulator clock')
        reports = prefix[run, indices, aircraft]
        origin = reports[-1]
        crops.append(east_north(reports, origin))
        offsets.append(history_offsets)
        origins.append(origin)
        rows.append((run, aircraft, cadence, horizon))
    row_ids = np.asarray(rows)
    return row_ids, np.asarray(origins), {
        'history_time_s': np.asarray(offsets), 'positions_m': np.asarray(crops),
        'horizon_s': row_ids[:, 3], 'cutoff': np.full(len(rows), cutoff),
        'side': np.zeros(len(rows)), 'target_m': np.zeros((len(rows), 2)),
    }


def freeze_model(config):
    recipe = config['source_model']
    if (tuple(recipe['seeds']), recipe['draws'], recipe['steps'], recipe['updates'], recipe['sample_seed']) != (
            SEEDS, SAMPLES, FLOW_STEPS, FIT_STEPS, 150):
        raise ValueError('The flow implementation no longer matches the frozen estimator')
    hashes = source_hashes(SOURCE_DIR)
    train, cal = (align_to_heading(prepare_relative(SOURCE_DIR / name, False)) for name in hashes)
    archive = residual_archive(train)
    target = train['truth'] - train['three']
    scale = max(100., float(np.quantile(np.linalg.norm(target, axis=-1), .75)))
    models = [flow_model(train['x'], target / scale, seed) for seed in SEEDS]
    fitted = (archive, models, scale)
    path = ROOT / config['source'] / 'forecasts.npz'
    if digest(path) != config['source_forecasts_sha256']:
        raise ValueError('Original forecast and radius archive failed its hash check')
    calibration = predict(cal, fitted)
    radii, maximum = {}, {}
    with np.load(path) as saved:
        for method in config['comparators']:
            expected = saved[method + '_calibration_m']
            np.testing.assert_allclose(calibration[method], expected, rtol=1e-6, atol=.001)
            maximum[method] = float(np.max(np.abs(calibration[method] - expected)))
            radii[method] = saved[method + '_radius_m']
    return fitted, radii, hashes, maximum


def predict(data, fitted):
    archive, models, scale = fitted
    return {
        'two_report_constant_velocity': data['two'][None, :, None, :],
        'source_residual_resampling': empirical(data, archive)[None],
        'source_heading_aligned_flow': np.stack([sample(model, data, scale) for model in models]),
    }


def forecast_from_states(config, times, states, fitted):
    pre = times <= config['clock']['cutoff_s']
    row_ids, origins, inputs = assemble_inputs(config, times[pre], states[:, pre])
    with TemporaryDirectory() as temp:
        path = Path(temp) / 'prefix_only.npz'
        np.savez_compressed(path, **inputs)
        source_frame = prepare_relative(path, False)
    draws = predict(align_to_heading(source_frame), fitted)
    return row_ids, origins, inputs, heading_basis(source_frame), draws


def score(args, config):
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    fitted, radii, source, calibration_diff = freeze_model(config)
    with np.load(args.out / 'states.npz') as archive:
        states, times = archive['states_lat_lon_fl'], archive['time_s']
        expected_runs = 1 if args.smoke else len(config['boundaries']) * len(config['profile']['seeds']) * 2
        if states.shape != (expected_runs, len(times), len(config['aircraft']), 3):
            raise ValueError('Simulation array shape differs from the frozen design')
        clock = config['clock']
        if not np.array_equal(times, np.arange(0, clock['duration_s'] + 1, clock['step_s'])):
            raise ValueError('Simulation time grid differs from the frozen design')
    rows, origins, inputs, basis, predictions = forecast_from_states(config, times, states, fitted)
    poison = states.copy()
    poison[:, times > config['clock']['cutoff_s']] = np.nan
    checked_rows, checked_origins, checked_inputs, _, checked_draws = forecast_from_states(config, times, poison, fitted)
    np.testing.assert_array_equal(rows, checked_rows)
    np.testing.assert_array_equal(origins, checked_origins)
    for key in inputs:
        np.testing.assert_array_equal(inputs[key], checked_inputs[key])
    for method in predictions:
        np.testing.assert_array_equal(predictions[method], checked_draws[method])
    endpoints = config['clock']['cutoff_s'] + rows[:, 3]
    endpoint_indices = np.searchsorted(times, endpoints)
    np.testing.assert_array_equal(times[endpoint_indices], endpoints)
    actual = states[rows[:, 0], endpoint_indices, rows[:, 1]]
    actual_m = np.asarray([east_north(point, origin) for point, origin in zip(actual, origins, strict=True)])
    truth = np.einsum('nd,ndk->nk', actual_m, basis)
    values = {'row_keys': rows, 'origin_lat_lon_fl': origins, 'endpoint_lat_lon_fl': actual,
              'heading_basis_east_north': basis, 'truth_heading_m': truth}
    for method, draws in predictions.items():
        values[method + '_draws_m'] = draws
        values[method + '_radii_m'] = radii[method]
    np.savez_compressed(args.out / 'forecasts.npz', **values)
    write_json(args.out / 'source_manifest.json', {
        'protocol_commit': FROZEN_COMMIT, 'protocol_sha256': PROTOCOL_SHA256,
        'source_forecasts_sha256': config['source_forecasts_sha256'], 'reference_arrays_sha256': source,
        'geometry_sha256': config['geometry_sha256'], 'maximum_source_calibration_difference_m': calibration_diff,
        'future_state_poisoning_passed': True, 'expected_run_count': expected_runs,
        'states_sha256': digest(args.out / 'states.npz'), 'forecasts_sha256': digest(args.out / 'forecasts.npz'),
    })
    print(f'Checked {len(rows)} forecast windows across {expected_runs} runs and three frozen methods.')


def summarize_cells(config, rows, per_case, run_boundaries, run_profiles, run_weather):
    cadence0 = config['clock']['cadences_s'][0]
    bootstrap = config['paired_uncertainty']
    results = []
    for boundary in config['boundaries']:
        in_boundary = run_boundaries[rows[:, 0]] == boundary['id']
        if not in_boundary.any():
            continue
        for cadence, horizon in product(config['clock']['cadences_s'], config['clock']['horizons_s']):
            mask = in_boundary & (rows[:, 2] == cadence) & (rows[:, 3] == horizon)
            base_mask = in_boundary & (rows[:, 2] == cadence0) & (rows[:, 3] == horizon)
            np.testing.assert_array_equal(rows[mask, :2], rows[base_mask, :2])
            profile_ids = run_profiles[rows[mask, 0]]
            unique = np.unique(profile_ids)
            draw_ids = np.random.default_rng(bootstrap['seed']).integers(len(unique),
                       size=(bootstrap['bootstrap_draws'], len(unique)))
            cell = {'boundary': boundary['id'], 'cadence_s': cadence, 'horizon_s': horizon,
                    'windows': int(mask.sum()), 'profiles': len(unique), 'methods': {}}
            regimes = run_weather[rows[mask, 0]]
            for method, (radius, point, energy, covered) in per_case.items():
                all_stats = {'point_m': point[:, mask], 'energy_m': energy[:, mask], 'coverage': covered[:, mask]}
                stats = {key: float(value.mean()) for key, value in all_stats.items()}
                stats['area_km2'] = float(np.pi * np.mean(radius**2) / 1e6)
                stats['weather'] = {arm: {key: float(value[:, regimes == arm].mean())
                                    for key, value in all_stats.items()} for arm in np.unique(regimes)}
                changes = {}
                for metric, values in zip(all_stats, (point, energy, covered.astype(float)), strict=True):
                    paired = (values[:, mask] - values[:, base_mask]).mean(axis=0)
                    means = np.asarray([paired[profile_ids == pk].mean() for pk in unique])
                    changes[metric] = {'mean': float(paired.mean()),
                                       'range_across_profiles': [float(means.min()), float(means.max())],
                                       'profile_bootstrap_95': np.quantile(means[draw_ids].mean(axis=1), [.025, .975]).tolist()}
                stats['paired_change_from_1_minute'] = changes
                cell['methods'][method] = stats
            results.append(cell)
    return results


def summarize(config, out):
    manifest = json.loads((out / 'source_manifest.json').read_text())
    for name in ('states', 'forecasts'):
        if digest(out / f'{name}.npz') != manifest[name + '_sha256']:
            raise ValueError(f'{name} failed the scoring manifest check')
    with np.load(out / 'states.npz') as states, np.load(out / 'forecasts.npz') as data:
        rows, truth = data['row_keys'], data['truth_heading_m']
        per_case = {}
        for method in config['comparators']:
            stacks, radius = data[method + '_draws_m'], data[method + '_radii_m']
            point, energy = map(np.stack, zip(*(errors(draws, truth) for draws in stacks), strict=True))
            if not np.isfinite(point).all() or not np.isfinite(energy).all():
                raise ValueError('Nonfinite metric reached reporting')
            per_case[method] = (radius, point, energy, point <= radius[:, None])
        cells = summarize_cells(config, rows, per_case, states['boundary_id'],
                                states['profile_index'], states['weather'])
        crossing = states['crossing_s']
        summary = {'scenario_runs': len(crossing), 'forecast_windows': len(rows),
                   'min_geometric_crossing_s': float(crossing.min()), 'max_geometric_crossing_s': float(crossing.max()),
                   'cells': cells}
    write_json(out / 'results.json', summary)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out', type=Path)
    p.add_argument('--smoke', action='store_true')
    p.add_argument('--from-saved', action='store_true', help='Rebuild metrics from saved draws and simulator states')
    args = p.parse_args()
    config = load_protocol()
    if not args.from_saved:
        score(args, config)
    summarize(config, args.out)


if __name__ == '__main__':
    main()
