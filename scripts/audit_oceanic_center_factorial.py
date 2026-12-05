"""SUBSTANTIVE: independently verify the frozen-cohort forecast factorial and dependence sensitivity."""

import argparse
from collections import defaultdict
from datetime import date
import hashlib
import json
from pathlib import Path

import numpy as np

from audit_atlantic_adsc import positions


ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / 'outputs' / 'forecast_pilot'
FROZEN = PILOT / 'oceanic_confirmation_2025'
FACTORIAL = PILOT / 'oceanic_center_factorial_v1'
ARCHIVES = ROOT / 'local-results' / 'adsc'
TRANSFER = {'two_velocity': 'two_report_constant_velocity',
            'two_empirical': 'source_residual_resampling', 'three_flow': 'source_heading_aligned_flow'}
ARMS = tuple(f'{center}_{method}' for center in ('two', 'three') for method in ('velocity', 'empirical', 'flow'))
METRICS = ('point_m', 'energy_m', 'coverage')
REPLICATES = 4000
PROTOCOL_SHA256 = '850055a75f8908fa2bb2368fad12804809603e3c02065f26ed6e3902cb8683c6'


def sha256(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def require_hash(path, expected):
    actual = sha256(path)
    if actual != expected:
        raise ValueError(f'Hash mismatch for {path}: {actual}')


def load_json(path):
    return json.loads(path.read_text())


def load_arrays(path):
    with np.load(path) as arrays:
        return dict(arrays)


def verify_inputs():
    require_hash(FROZEN / 'protocol.json', PROTOCOL_SHA256)
    protocol = load_json(FROZEN / 'protocol.json')
    manifest = load_json(FROZEN / 'source_manifest.json')
    source = ROOT / protocol['source_reference']
    for directory, checksum_map in ((FROZEN, manifest['target_artifacts_sha256']),
                                    (source, manifest['fit_and_calibration_sha256'])):
        for name, checksum in checksum_map.items():
            require_hash(directory / name, checksum)
    source_hash = load_json(source / 'results.json')['source_sha256']
    return protocol, source, {str(FROZEN.name): manifest['raw_archive']['sha256'], str(source.name): source_hash}


def identify_aircraft(archive, cohorts):
    # Candidate records share the issue timestamp and exact latest lat/lon/alt.
    # Require the same address on all four timestamps and all projected points.
    # Conflicting coordinates for an address/timestamp make that record unusable.
    required_times = set()
    for cohort in cohorts:
        required_times.update((cohort['cutoff'][:, None] + cohort['history_time_s']).ravel())
        required_times.update(cohort['cutoff'] + cohort['horizon_s'])
    reports_by_time = defaultdict(lambda: defaultdict(set))
    for aircraft, at, lat, lon, altitude, _authority in positions(archive):
        if at in required_times:
            reports_by_time[at][aircraft].add((lat, lon, altitude))

    meters_per_degree = np.pi * 6_371_000 / 180
    mapped = []
    for cohort in cohorts:
        identifiers = []
        rows = zip(*(cohort[name] for name in ('cutoff', 'origin_lat_lon_ft', 'history_time_s', 'horizon_s',
                                              'positions_m', 'target_m')), strict=True)
        for index, (cutoff, origin, history, horizon, prefix, target) in enumerate(rows):
            times = cutoff + np.append(history, horizon)
            offsets = np.vstack((prefix, target))
            scale = [meters_per_degree, meters_per_degree * np.cos(np.deg2rad(origin[0])), .3048]
            matches = []
            for aircraft, records in reports_by_time[cutoff].items():
                if records != {tuple(origin)}:
                    continue
                linked = [reports_by_time[at].get(aircraft, set()) for at in times]
                if all(len(record) == 1 for record in linked):
                    raw = np.asarray([next(iter(record)) for record in linked])
                    projected = ((raw - origin) * scale)[:, [1, 0, 2]]
                    if np.allclose(projected, offsets, rtol=0, atol=1e-8):
                        matches.append(aircraft)
            if len(matches) != 1:
                raise ValueError(f'{archive.name}: row {index} has {len(matches)} verified aircraft matches')
            identifiers.append(matches[0].lower())
        mapped.append(np.array(identifiers))
    return mapped


def issue_days(target):
    return target['cutoff'].astype('datetime64[s]').astype('datetime64[D]').astype(str)


def independently_project(cohort):
    points = cohort['positions_m'][..., :2]
    times = cohort['history_time_s']
    horizon = cohort['horizon_s']
    np.testing.assert_array_equal(points[:, -1], 0)
    np.testing.assert_array_equal(times[:, -1], 0)
    if not (np.diff(times, axis=1) > 0).all() or not (horizon > 0).all():
        raise ValueError('The frozen prefix and endpoint times must be strictly increasing')
    latest_velocity = (points[:, 2] - points[:, 1]) / (times[:, 2] - times[:, 1])[:, None]
    # The least-squares slope is a time-gap-squared-weighted mean of all pairwise slopes.
    older, newer = np.triu_indices(3, k=1)
    gaps = times[:, newer] - times[:, older]
    displacement = points[:, newer] - points[:, older]
    fitted_velocity = (gaps[..., None] * displacement).sum(axis=1) / (gaps**2).sum(axis=1)[:, None]
    unit = latest_velocity / np.hypot(latest_velocity[:, 0], latest_velocity[:, 1])[:, None]

    def rotate(coordinates):
        axes = unit[:, None] if coordinates.ndim == 3 else unit
        along = np.sum(axes * coordinates, axis=-1)
        left = axes[..., 0] * coordinates[..., 1] - axes[..., 1] * coordinates[..., 0]
        return np.stack((along, left), axis=-1)

    return {
        'horizon': horizon,
        'truth': rotate(cohort['target_m'][:, :2]),
        'two': horizon[:, None] * rotate(latest_velocity),
        'three': horizon[:, None] * rotate(fitted_velocity),
        'features': np.column_stack((times[:, :2] / 1800, rotate(points[:, :2]).reshape(len(points), 4) / 200000,
                                     horizon / 1800, np.zeros(len(points)))),
    }


def independently_resample(train, forecast, center, draw_count, sample_seed):
    velocities = (train['truth'] - train[center]) / train['horizon'][:, None]
    rng = np.random.default_rng(sample_seed)
    indices = rng.integers(len(velocities), size=(len(forecast['truth']), draw_count))
    return forecast[center][:, None] + forecast['horizon'][:, None, None] * velocities[indices]


def independent_scores(draws, calibration_draws, target_truth, calibration_truth, coverage):
    # For the finite-ensemble energy score, summing unordered pairs and dividing
    # by S² is equivalent to half the mean over all S² ordered pairs.
    if not (np.isfinite(draws).all() and np.isfinite(calibration_draws).all()):
        raise ValueError('Nonfinite draw in the score receipt')
    rank = int(np.ceil((len(calibration_truth) + 1) * coverage))

    def distance(difference):
        return np.hypot(difference[..., 0], difference[..., 1])

    point = distance(draws.mean(axis=2) - target_truth)
    sample_size = draws.shape[2]
    a, b = np.triu_indices(sample_size, k=1)
    energy = distance(draws - target_truth[:, None]).mean(axis=2)
    energy -= distance(draws[:, :, a] - draws[:, :, b]).sum(axis=2) / sample_size**2
    calibration_error = distance(calibration_draws.mean(axis=2) - calibration_truth)
    radius = np.sort(calibration_error, axis=1)[:, rank - 1]
    # Each flow seed represents its own distribution and calibration center.
    # Average the seed scores and indicators within each case to preserve pairing.
    metrics = dict(zip(METRICS, (point.mean(axis=0), energy.mean(axis=0), (point <= radius[:, None]).mean(axis=0)),
                       strict=True))
    return metrics, radius


def verify_forecasts(factorial, protocol, original, train, calibration, target, frozen, rerun_flow):
    archive = load_arrays(factorial / 'forecasts.npz')
    per_case = load_arrays(factorial / 'per_case.npz')
    for data in (archive, per_case, original):
        np.testing.assert_array_equal(data['target_cutoffs_utc_s'], frozen['cutoff'])
        np.testing.assert_array_equal(data['target_query_s'], frozen['horizon_s'])
    np.testing.assert_array_equal(per_case['target_issue_day_utc'], issue_days(frozen))
    for name, cohort in (('calibration', calibration), ('target', target)):
        np.testing.assert_allclose(archive[f'{name}_truth_heading_m'], cohort['truth'], rtol=0, atol=1e-8)
    recipe = protocol['source_fit']
    metrics, checks = {}, {}
    for arm in ARMS:
        center, method = arm.split('_')
        source_scale = None
        if method == 'flow' and rerun_flow:
            rebuilt, source_scale = independently_refit(train, calibration, target, center, recipe)
        counts = (len(recipe['flow_seed_order']) if method == 'flow' else 1,
                  1 if method == 'velocity' else recipe['draws'])
        worst_difference = 0.
        for name, cohort in (('calibration', calibration), ('target', target)):
            arm_draws = archive[f'{arm}_{name}_m']
            np.testing.assert_equal(arm_draws.shape, (counts[0], len(cohort['truth']), counts[1], 2))
            if method == 'velocity':
                expected = cohort[center][None, :, None]
            elif method == 'empirical':
                expected = independently_resample(train, cohort, center, recipe['draws'], recipe['sample_seed'])[None]
            elif rerun_flow:
                expected = rebuilt[name]
            else:
                continue
            tolerance_m = .02 if method == 'flow' else 1e-8
            np.testing.assert_allclose(arm_draws, expected, rtol=0, atol=tolerance_m, err_msg=arm)
            worst_difference = max(worst_difference, float(np.abs(arm_draws - expected).max()))
        checks[arm] = {'reconstructed_draws_max_abs_difference_m': worst_difference
                       if method != 'flow' or rerun_flow else None,
                       'independently_refit_source_scale_m': source_scale}
        if arm in TRANSFER:
            maximum = 0.
            for name in ('target_m', 'calibration_m', 'radius_m'):
                expected = original[f'{TRANSFER[arm]}_{name}']
                actual = archive[f'{arm}_{name}']
                tolerance_m = .02 if method == 'flow' else 1e-8
                np.testing.assert_allclose(actual, expected, rtol=0, atol=tolerance_m,
                                           err_msg=f'Frozen reproduction: {arm}')
                maximum = max(maximum, float(np.abs(actual - expected).max()))
            checks[arm]['frozen_draws_and_radius_max_abs_difference_m'] = maximum
        arm_metrics, radius = independent_scores(archive[f'{arm}_target_m'], archive[f'{arm}_calibration_m'],
                                                 target['truth'], calibration['truth'], protocol['region_target_coverage'])
        np.testing.assert_allclose(archive[f'{arm}_radius_m'], radius, rtol=0, atol=1e-8)
        for key, values in arm_metrics.items():
            name = f'{arm}_{"covered" if key == "coverage" else key}'
            np.testing.assert_allclose(per_case[name], values, rtol=0, atol=1e-8, err_msg=name)
        metrics[arm] = arm_metrics
        checks[arm]['mean_disk_area_km2'] = float(np.pi * np.square(radius / 1_000).mean())
    return metrics, checks


def independently_refit(train, calibration, target, center, recipe):
    # Reuse the frozen estimator and Euler integrator; reconstruct inputs, scales
    # and output centers from the raw freeze rather than the factorial runner.
    import torch
    from run_oceanic_report_forecasts import FIT_STEPS, FLOW_STEPS, SAMPLES, flow_model, sample

    np.testing.assert_equal((FIT_STEPS, FLOW_STEPS, SAMPLES),
                            (recipe['updates'], recipe['euler_steps'], recipe['draws']))
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    residual = train['truth'] - train[center]
    scale = max(100., float(np.quantile(np.hypot(residual[:, 0], residual[:, 1]), .75)))
    fitted = [flow_model(train['features'], residual / scale, seed) for seed in recipe['flow_seed_order']]
    draws = {name: np.stack([sample(model, {'x': cohort['features'], 'three': cohort[center]}, scale)
                             for model in fitted])
             for name, cohort in (('calibration', calibration), ('target', target))}
    return draws, scale


def paired_contrasts(metrics, keys=METRICS):
    contrasts = {}
    for center in ('two', 'three'):
        for left, right in (('flow', 'empirical'), ('flow', 'velocity'), ('empirical', 'velocity')):
            contrasts[f'{center}_{left}_minus_{right}'] = {
                metric: metrics[f'{center}_{left}'][metric] - metrics[f'{center}_{right}'][metric] for metric in keys}
    for method in ('velocity', 'empirical', 'flow'):
        contrasts[f'three_minus_two_{method}'] = {
            metric: metrics[f'three_{method}'][metric] - metrics[f'two_{method}'][metric] for metric in keys}
    contrasts['flow_empirical_interaction'] = {
        metric: contrasts['three_flow_minus_empirical'][metric] - contrasts['two_flow_minus_empirical'][metric]
        for metric in keys}
    return contrasts


def bootstrap_weights(labels, seed):
    levels, index = np.unique(labels, return_inverse=True)
    rng = np.random.default_rng(seed)
    selection = rng.integers(len(levels), size=(REPLICATES, len(levels)))
    level_counts = np.stack([np.bincount(draw, minlength=len(levels)) for draw in selection])
    return level_counts[:, index]


def dependence_sensitivity(contrasts, days, aircraft, subset):
    keys = [(arm, metric) for arm in contrasts for metric in METRICS]
    deltas = np.column_stack([contrasts[arm][metric][subset] for arm, metric in keys])
    day = bootstrap_weights(days[subset], 2022)
    airframe = bootstrap_weights(aircraft[subset], 2023)
    output = {arm: {} for arm in contrasts}
    # Whole-day and whole-aircraft resamples are one-factor checks. In the
    # crossed resample each observed window gets the product of its independently
    # drawn day and aircraft counts, preserving sparse observed intersections.
    for name, weights in (('issue_day', day), ('aircraft', airframe), ('day_and_aircraft', day * airframe)):
        totals = weights.sum(axis=1)
        if np.any(totals == 0):
            raise ValueError(f'Empty bootstrap replicate in {name}')
        values = (weights @ deltas) / totals[:, None]
        interval = np.quantile(values, [.025, .975], axis=0).T
        for (arm, metric), estimate, bounds in zip(keys, deltas.mean(axis=0), interval, strict=True):
            result = output[arm].setdefault(metric, {'delta': float(estimate)})
            result[f'{name}_95_interval'] = bounds.tolist()
    return output


def validate_summary(result, checked, metrics, contrasts, sensitivity, days, side):
    groups = {'all': np.ones(len(side), dtype=bool), 'negative_origin': side < 0, 'positive_origin': side > 0}
    for arm, rows in metrics.items():
        summary = result['scores'][arm]
        np.testing.assert_allclose(summary['region_area_km2'], checked[arm]['mean_disk_area_km2'], rtol=0, atol=1e-8)
        scale = checked[arm]['independently_refit_source_scale_m']
        if scale is not None:
            np.testing.assert_allclose(result['flow_scale_m'][arm.split('_')[0]], scale, rtol=0, atol=1e-8)
        for name, subset in groups.items():
            original = summary['groups'][name]
            np.testing.assert_equal(original['n'], int(subset.sum()))
            for metric in METRICS:
                np.testing.assert_allclose(original[metric], rows[metric][subset].mean(), rtol=0, atol=1e-8)
    area_contrasts = paired_contrasts({arm: {'area': info['mean_disk_area_km2']} for arm, info in checked.items()},
                                      ('area',))
    unique_days = np.unique(days)
    for arm, rows in sensitivity.items():
        arm_result = result['paired_day_bootstrap'][arm]
        np.testing.assert_allclose(arm_result['region_area_km2']['delta'], area_contrasts[arm]['area'],
                                   rtol=0, atol=1e-8)
        for metric, intervals in rows.items():
            original = arm_result[metric]
            np.testing.assert_allclose(original['delta'], intervals['delta'], rtol=0, atol=1e-8)
            np.testing.assert_allclose(original['percentile_95_interval'], intervals['issue_day_95_interval'],
                                       rtol=0, atol=1e-8)
            np.testing.assert_array_equal(list(original['by_date']), unique_days)
            np.testing.assert_allclose(list(original['by_date'].values()),
                                       [contrasts[arm][metric][day == days].mean() for day in unique_days],
                                       rtol=0, atol=1e-8)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--factorial', type=Path, default=FACTORIAL)
    parser.add_argument('--target-archive', type=Path, default=ARCHIVES / 'adsc_v15.txt')
    parser.add_argument('--source-archive', type=Path, default=ARCHIVES / 'adsc_decoded.txt')
    parser.add_argument('--identity-only', action='store_true')
    parser.add_argument('--rerun-flow', action='store_true')
    args = parser.parse_args()

    protocol, source, hashes = verify_inputs()
    require_hash(args.target_archive, hashes[FROZEN.name])
    require_hash(args.source_archive, hashes[source.name])
    frozen = load_arrays(FROZEN / 'target_positions.npz')
    source_data = [load_arrays(source / f'{name}_positions.npz') for name in ('development', 'calibration')]
    target_aircraft, = identify_aircraft(args.target_archive, [frozen])
    development, calibration = identify_aircraft(args.source_archive, source_data)
    days = issue_days(frozen)
    day_bounds = np.asarray([date.fromisoformat(value).toordinal() - date(1970, 1, 1).toordinal()
                             for value in protocol['target_dates_utc']]) * 86400
    if (np.any(frozen['cutoff'] + frozen['history_time_s'][:, 0] < day_bounds[0])
            or np.any(frozen['cutoff'] + frozen['horizon_s'] >= day_bounds[1])
            or any(max(issue_days(data)) >= min(days) for data in source_data)):
        raise ValueError('The cohorts fail chronological separation')
    absent = ~np.isin(target_aircraft, np.concatenate((development, calibration)))
    counts = np.unique(target_aircraft, return_counts=True)[1]
    target_summary = load_json(FROZEN / 'cohort.json')
    np.testing.assert_equal((len(days), len(np.unique(days)), len(counts)),
                            tuple(target_summary[key] for key in ('matched_position_windows', 'utc_issue_days',
                                                                  'matched_position_airframes')))
    identities = {
        'matching_rule': 'Checksum-pinned local ADS-C archives. Exactly one ICAO address matches all four timestamps and 3D positions of each row.',
        'source_archives_sha256': hashes,
        'target_windows': len(days), 'target_issue_days': len(np.unique(days)), 'target_aircraft': len(counts),
        'target_aircraft_with_multiple_windows': int((counts > 1).sum()), 'max_windows_per_target_aircraft': int(counts.max()),
        'target_aircraft_on_multiple_issue_days': int(sum(len(np.unique(days[target_aircraft == code])) > 1
                                                        for code in np.unique(target_aircraft))),
        'occupied_day_aircraft_pairs': len(np.unique(np.column_stack((days, target_aircraft)), axis=0)),
        'development_aircraft': len(np.unique(development)), 'calibration_aircraft': len(np.unique(calibration)),
        'target_aircraft_seen_in_development': len(np.intersect1d(target_aircraft, development)),
        'target_aircraft_seen_in_calibration': len(np.intersect1d(target_aircraft, calibration)),
        'target_windows_absent_in_development_and_calibration': int(absent.sum()),
        'target_aircraft_absent_in_development_and_calibration': len(np.unique(target_aircraft[absent])),
        'target_days_with_aircraft_absent_in_development_and_calibration': len(np.unique(days[absent])),
    }
    output = args.factorial / 'audit'
    output.mkdir(parents=True, exist_ok=True)
    (output / 'aircraft_mapping.json').write_text(json.dumps(identities, indent=2) + '\n')
    print(json.dumps(identities, indent=2))
    if args.identity_only:
        return

    previous = load_json(FROZEN / 'results.json')
    require_hash(FROZEN / 'forecasts.npz', previous['forecast_arrays_sha256'])
    original = load_arrays(FROZEN / 'forecasts.npz')
    train, calibration_data, target = map(independently_project, (*source_data, frozen))
    metrics, checks = verify_forecasts(args.factorial, protocol, original, train, calibration_data, target,
                                       frozen, args.rerun_flow)
    contrasts = paired_contrasts(metrics)
    full = dependence_sensitivity(contrasts, days, target_aircraft, np.ones(len(days), dtype=bool))
    unseen = dependence_sensitivity(contrasts, days, target_aircraft, absent)
    results = load_json(args.factorial / 'results.json')
    for name, expected in results['output_sha256'].items():
        require_hash(args.factorial / name, expected)
    validate_summary(results, checks, metrics, contrasts, full, days, frozen['side'])
    audit = {
        'status': 'Verified against independently reconstructed centers, residual draws, scores and paired accounting.',
        'inputs_sha256': {name: sha256(args.factorial / name) for name in
                          ('protocol.json', 'forecasts.npz', 'per_case.npz', 'results.json')},
        'audit_code_sha256': sha256(Path(__file__)),
        'draw_and_metric_checks': checks,
        'aircraft_mapping': identities,
        'bootstrap': {'replicates': REPLICATES, 'day_seed': 2022, 'aircraft_seed': 2023,
                      'weighting': 'Window-weighted paired deltas. Crossed weights multiply independently sampled cluster multiplicities.',
                      'reference': 'https://doi.org/10.1214/07-AOAS122',
                      'qualification': 'Retrospective sensitivity on sparse day-by-aircraft cells with fixed fitted models.'},
        'all_target_windows': full,
        'target_aircraft_absent_in_development_and_calibration': unseen,
    }
    (output / 'independent_results.json').write_text(json.dumps(audit, indent=2, allow_nan=False) + '\n')
    print(f'Audit verified all {len(ARMS)} arms and {len(contrasts)} paired contrasts.')


if __name__ == '__main__':
    main()
