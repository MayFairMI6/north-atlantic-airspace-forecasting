"""SUBSTANTIVE: compare local and frozen flow with an empirical uncertainty baseline."""

import argparse
import json
import math
from pathlib import Path

import numpy as np
import torch

from run_atlantic_crossings import date_bootstrap
from run_jfk_corridor_forecasts import digest
from run_oceanic_report_forecasts import (
    HORIZON_QUANTILES, HORIZONTAL_COMPONENTS, HISTORY_POSITION_FEATURES, NOMINAL_DISK_COVERAGE,
    RESIDUAL_SCALE_FLOOR_M, RESIDUAL_SCALE_QUANTILE, SAMPLES, SECONDS_PER_MINUTE, SEEDS,
    SQUARE_METRES_PER_SQUARE_KM, errors, flow_model, prepare, sample,
)

# The flattened history features follow two time offsets in the compact input.
HISTORY_POSITION_START = 2
HISTORY_POSITION_STOP = 6
HISTORY_POSITIONS = 2  # The latest report is the local origin.
# Reusing the archive-index stream makes the empirical comparator reproducible when the target
# flight or velocity center changes.
EMPIRICAL_SAMPLE_SEED = 150  # Fixed archive-index draws for each sampled cohort.


def prepare_relative(path, rotated):
    data = prepare(path)
    if rotated:
        # The first projected coordinate is normal to the boundary. Rotate
        # the second-boundary parallel by 90 degrees to match the source basis.
        for key in ('truth', 'two', 'three'):
            data[key] = data[key][:, [1, 0]] * [1, -1]
        xy = data['x'][:, HISTORY_POSITION_START:HISTORY_POSITION_STOP].reshape(-1, HISTORY_POSITIONS, HORIZONTAL_COMPONENTS)
        data['x'][:, HISTORY_POSITION_START:HISTORY_POSITION_STOP] = (xy[:, :, [1, 0]] * [1, -1]).reshape(-1, HISTORY_POSITION_FEATURES)
    return data


def heading_basis(data):
    direction = data['two'] / np.linalg.norm(data['two'], axis=1, keepdims=True)
    return np.stack((direction, np.column_stack((-direction[:, 1], direction[:, 0]))), axis=-1)


def align_to_heading(data):
    basis = heading_basis(data)
    aligned = {**data, 'x': data['x'].copy()}
    for key in ('truth', 'two', 'three'):
        aligned[key] = np.einsum('nd,ndk->nk', data[key], basis)
    historical_xy = data['x'][:, HISTORY_POSITION_START:HISTORY_POSITION_STOP].reshape(-1, HISTORY_POSITIONS, HORIZONTAL_COMPONENTS)
    aligned['x'][:, HISTORY_POSITION_START:HISTORY_POSITION_STOP] = np.einsum('nsd,ndk->nsk', historical_xy, basis).reshape(-1, HISTORY_POSITION_FEATURES)
    # Which side of a meridian an aircraft occupies has a different geographic
    # meaning from the side of a parallel. Homogeneous geometry gets zero here.
    aligned['x'][:, -1] = 0
    return aligned


def residual_archive(train):
    basis = heading_basis(train)
    return np.einsum('nd,ndk->nk', train['truth'] - train['two'], basis) / train['horizon'][:, None]


def empirical(data, archive):
    # Sample training-only velocity residuals in along- and cross-heading
    # metres per second, then project them for the requested elapsed time.
    rng = np.random.default_rng(EMPIRICAL_SAMPLE_SEED)
    rows = rng.integers(len(archive), size=(len(data['truth']), SAMPLES))
    residuals = np.einsum('ndk,nsk->nsd', heading_basis(data), archive[rows])
    return data['two'][:, None] + data['horizon'][:, None, None] * residuals


def flow_ensembles(train, validation, test):
    target = train['truth'] - train['three']
    scale = max(RESIDUAL_SCALE_FLOOR_M, float(np.quantile(np.linalg.norm(target, axis=-1), RESIDUAL_SCALE_QUANTILE)))
    ensembles = []
    for seed in SEEDS:
        model = flow_model(train['x'], target / scale, seed)
        ensembles.append((sample(model, validation, scale), sample(model, test, scale)))
    return ensembles


def radii_and_score(pairs, validation, test):
    rank = math.ceil((len(validation['truth']) + 1) * NOMINAL_DISK_COVERAGE)
    if rank > len(validation['truth']):
        raise ValueError('The calibration cohort is too small for 80% coverage')
    endpoint, energy, region_radii = [], [], []
    for cal_draws, test_draws in pairs:
        cal_dist, _ = errors(cal_draws, validation['truth'])
        dist, score = errors(test_draws, test['truth'])
        region_radii.append(np.partition(cal_dist, rank-1)[rank-1])
        endpoint.append(dist)
        energy.append(score)
    endpoint, energy = np.asarray(endpoint), np.asarray(energy)
    if not np.isfinite(endpoint).all() or not np.isfinite(energy).all():
        raise ValueError('A nonfinite forecast reached the scoring step')
    radii = np.asarray(region_radii)
    groups = {'all': np.ones(len(test['truth']), dtype=bool), 'negative_origin': test['side'] < 0, 'positive_origin': test['side'] > 0}
    scores = {'region_area_km2': float(np.pi * np.mean(radii**2) / SQUARE_METRES_PER_SQUARE_KM), 'groups': {}}
    for group, keep in groups.items():
        if not keep.any():
            scores['groups'][group] = {'n': 0}
            continue
        scores['groups'][group] = {'n': int(keep.sum()), 'point_m': float(endpoint[:,keep].mean()),
                                   'energy_m': float(energy[:,keep].mean()), 'coverage': float((endpoint[:,keep] <= radii[:,None]).mean())}
    return scores, endpoint.mean(axis=0), energy.mean(axis=0), radii


def evaluate(source, local, test):
    def baseline(key):
        return [(local[1][key][:, None], test[key][:, None])]

    scenarios = {'two_report_point': (baseline('two'), local[1], 'local'), 'three_report_point': (baseline('three'), local[1], 'local')}
    fits = {'local': local}
    if source is not None:
        fits['frozen'] = source
    for name, (train, val) in fits.items():
        archive = residual_archive(train)
        scenarios[f'{name}_empirical'] = ([(empirical(val, archive), empirical(test, archive))], val, name)
        scenarios[f'{name}_flow'] = (flow_ensembles(train, val, test), val, name)
    scores, per_row, out = {}, {}, {}
    for name, (draw_pairs, val, origin) in scenarios.items():
        scores[name], endpoint, energy, radii = radii_and_score(draw_pairs, val, test)
        scores[name]['calibration_site'] = origin
        per_row[name] = (endpoint, energy)
        out[f'{name}_m'] = np.stack([t for _, t in draw_pairs])
        out[f'{name}_radius_m'] = radii
    contrasts = {}
    for model, baseline_model in (('local_flow','local_empirical'), ('frozen_flow','frozen_empirical'), ('frozen_flow','local_flow'),
                                  ('local_flow','two_report_point'), ('frozen_flow','two_report_point')):
        if model not in per_row:
            continue
        contrasts[f'{model}_minus_{baseline_model}'] = {
            metric: date_bootstrap(a-b, test['days'])
            for metric,a,b in zip(('point_m','energy_m'),per_row[model],per_row[baseline_model],strict=True)
        }
    return scores, contrasts, out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('reference', type=Path)
    p.add_argument('target', type=Path)
    args = p.parse_args()
    config = json.loads((args.target / 'crossing_results.json').read_text())
    files = ('development_positions.npz','calibration_positions.npz','held_out_positions.npz')
    rotating = config['geographic_axis'] == 'latitude'
    source = tuple(prepare_relative(args.reference / filename, False) for filename in files[:2])
    target = tuple(prepare_relative(args.target / filename, rotating) for filename in files)
    date_bounds = {'reference_dev_end': str(max(source[0]['days'])), 'reference_calibration_end': str(max(source[1]['days'])),
                   'target_dev_start': str(min(target[0]['days'])), 'target_dev_end': str(max(target[0]['days'])),
                   'target_calibration_end': str(max(target[1]['days'])),
                   'target_test_start': str(min(target[2]['days'])), 'target_test_end': str(max(target[2]['days']))}
    if not max(date_bounds['reference_dev_end'], date_bounds['reference_calibration_end'],
               date_bounds['target_dev_end'], date_bounds['target_calibration_end']) < date_bounds['target_test_start']:
        raise ValueError('A fit or calibration block overlaps the target test')
    scores, contrasts, arrays = evaluate(source, target[:2], target[2])
    receipt = {'target_pair': config['pair'], 'dates': date_bounds, 'queries_minutes_p10_p50_p90':
               np.quantile(target[2]['horizon'] / SECONDS_PER_MINUTE, HORIZON_QUANTILES).tolist(), 'seeds': SEEDS, 'draws': SAMPLES,
               'source_arrays_sha256': {name: digest(args.reference / name) for name in files[:2]},
               'target_arrays_sha256': {name: digest(args.target / name) for name in files},
               'test_coordinates': 'boundary normal and tangent in metres', 'scores': scores,
               'paired_day_bootstrap': contrasts}
    (args.target / 'transfer_results.json').write_text(json.dumps(receipt, indent=2, allow_nan=False) + '\n')
    np.savez_compressed(args.target / 'transfer_draws.npz', **arrays)
    reference_test = prepare_relative(args.reference / files[2], False)
    original_scores, original_contrasts, _ = evaluate(None, source, reference_test)
    (args.target / 'reference_check.json').write_text(json.dumps({
        'pair': 'gander_shanwick', 'scores': original_scores, 'paired_day_bootstrap': original_contrasts,
        'arrays_sha256': {name: digest(args.reference / name) for name in files},
    }, indent=2, allow_nan=False) + '\n')
    raw_target = prepare_relative(args.target / files[2], False)
    heading_source = tuple(align_to_heading(data) for data in source)
    heading_target = align_to_heading(raw_target)
    checks = {'native_east_north': (source, raw_target), 'heading_without_boundary_sign': (heading_source, heading_target)}
    diagnostic = {}
    for name, (data, observed) in checks.items():
        alt_paths = flow_ensembles(*data, observed)
        diagnostic[name] = radii_and_score(alt_paths, data[1], observed)[0]
    (args.target / 'representation_check.json').write_text(json.dumps({
        'analysis_status': 'Retrospective comparison after the primary transfer result. Target dates reused.',
        'source_only_flow': diagnostic,
    }, indent=2, allow_nan=False) + '\n')
    for key, value in scores.items():
        print(key, value['groups']['all'], value['region_area_km2'])


if __name__ == '__main__':
    main()
