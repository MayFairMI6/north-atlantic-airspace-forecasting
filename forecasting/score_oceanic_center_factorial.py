"""SUBSTANTIVE: cross velocity centers with residual methods on the frozen 2025 transfer cohort."""

import argparse
import json
import platform
from pathlib import Path

import numpy as np
import torch

from confirm_oceanic_transfer_2025 import (
    FROZEN_COMMIT, FROZEN_PROTOCOL_SHA256, digest, load_protocol, verify_input_manifest, write_json,
)
from run_atlantic_crossings import date_bootstrap
from run_oceanic_report_forecasts import (
    BATCH, FIT_STEPS, FLOW_STEPS, HORIZON_QUANTILES, RESIDUAL_SCALE_FLOOR_M, RESIDUAL_SCALE_QUANTILE,
    SAMPLES, SECONDS_PER_MINUTE, SEEDS, WIDTH,
)
from run_oceanic_transfer import align_to_heading, flow_ensembles, heading_basis, prepare_relative, radii_and_score


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / 'outputs/forecast_pilot/oceanic_center_factorial_v1'
PLAN_PATH = DEFAULT_OUTPUT / 'protocol.json'
PLAN_SHA256 = 'f639aabdd2660aa13787528f5b72ff503b813edafa1c1293f9a1660434c4fc2f'
# Cross-check independently aggregated coverage as a dimensionless fraction.
# This tolerance compares two calculations of the same hit fraction. It is a floating-point
# audit threshold, not uncertainty in the forecast.
COVERAGE_AGGREGATION_ATOL = 1e-12
METRES_PER_KM = 1000
KM_PER_METRE = .001
PERCENTAGE_POINTS_PER_FRACTION = 100
ERROR_DECIMAL_PLACES = 2  # Table display in kilometres.
COVERAGE_DECIMAL_PLACES = 1  # Table display in percentage points.

ARM_LABELS = {
    'two_velocity': 'Two-report velocity',
    'three_velocity': 'Three-report velocity',
    'two_empirical': 'Two-report empirical resampling',
    'three_empirical': 'Three-report empirical resampling',
    'two_flow': 'Two-report conditional flow',
    'three_flow': 'Three-report conditional flow',
}
CONTRAST_LABELS = {
    'two_flow_minus_empirical': 'Flow − empirical, two reports',
    'three_flow_minus_empirical': 'Flow − empirical, three reports',
    'two_flow_minus_velocity': 'Flow − velocity, two reports',
    'three_flow_minus_velocity': 'Flow − velocity, three reports',
    'two_empirical_minus_velocity': 'Empirical − velocity, two reports',
    'three_empirical_minus_velocity': 'Empirical − velocity, three reports',
    'three_minus_two_velocity': 'Three − two reports, velocity',
    'three_minus_two_empirical': 'Three − two reports, empirical',
    'three_minus_two_flow': 'Three − two reports, flow',
    'flow_empirical_interaction': 'Flow − empirical interaction, three minus two reports',
}


def checked_file(path, expected_sha256):
    if digest(path) != expected_sha256:
        raise ValueError(f'File differs from the frozen input: {path}')
    return path


def load_frozen_inputs(plan):
    archive = ROOT / plan['confirmation_directory']
    if (FROZEN_COMMIT, FROZEN_PROTOCOL_SHA256) != (plan['confirmation_protocol_commit'],
                                                 plan['confirmation_protocol_sha256']):
        raise ValueError('Confirmation protocol identifier differs from the ablation plan')
    for filename, expected in plan['reuse_code_sha256'].items():
        checked_file(ROOT / filename, expected)
    for filename in ('source_manifest', 'results', 'forecasts'):
        key = 'manifest' if filename == 'source_manifest' else filename
        suffix = '.npz' if filename == 'forecasts' else '.json'
        checked_file(archive / (filename + suffix), plan[f'confirmation_{key}_sha256'])

    confirmation = load_protocol(archive / 'protocol.json')
    manifest = verify_input_manifest(confirmation, archive)
    reference = ROOT / confirmation['source_reference']
    target_file = archive / 'target_positions.npz'
    paths = (reference / 'development_positions.npz', reference / 'calibration_positions.npz', target_file)
    train, calibration, target = (align_to_heading(prepare_relative(path, False)) for path in paths)
    observed_counts = (len(train['truth']), len(calibration['truth']), len(target['truth']), len(np.unique(target['days'])))
    expected_counts = (plan['source']['development_rows'], plan['source']['calibration_rows'],
                       plan['target']['rows'], plan['target']['utc_issue_days'])
    if observed_counts != expected_counts or max(max(train['days']), max(calibration['days'])) >= min(target['days']):
        raise ValueError('Frozen cohorts differ in count or overlap by date')

    with np.load(target_file) as raw:
        cutoffs = raw['cutoff']
        lower, upper = np.asarray(confirmation['target_dates_utc'], dtype='datetime64[s]').astype('int64')
        if (np.any(cutoffs + raw['history_time_s'][:, 0] < lower) or
                np.any(cutoffs + raw['horizon_s'] >= upper) or
                np.any(np.diff(raw['history_time_s'], axis=1) <= 0) or np.any(raw['horizon_s'] <= 0)):
            raise ValueError('Frozen report timestamps failed chronology checks')
    return train, calibration, target, cutoffs, archive, manifest


def empirical_pairs(center, train, calibration, target, fixed_bases, recipe):
    # All bases come from the original two-report heading, including when the
    # residual itself is truth minus the three-report center. The extra rotation
    # inside the historical empirical routine is retained to reproduce its
    # floating-point behavior in the already heading-aligned coordinates.
    train_basis, cal_basis, target_basis = fixed_bases
    velocity_residuals = np.einsum('nd,ndk->nk', train['truth'] - train[center], train_basis)
    velocity_residuals /= train['horizon'][:, None]

    def sample(data, basis):
        generator = np.random.default_rng(recipe['sample_seed'])
        rows = generator.integers(len(velocity_residuals), size=(len(data['truth']), recipe['draws']))
        draws = np.einsum('ndk,nsk->nsd', basis, velocity_residuals[rows])
        return data[center][:, None] + data['horizon'][:, None, None] * draws

    return [(sample(calibration, cal_basis), sample(target, target_basis))]


def fit_flow_pairs(center, train, calibration, target):
    # The frozen implementation accepts its center as "three". Replace only
    # that slot so training labels and reconstruction change together while the
    # original heading-aligned history and elapsed-time features stay fixed.
    return flow_ensembles(*({**data, 'three': data[center]} for data in (train, calibration, target)))


def score_arm(name, pairs, calibration, target, arrays, per_case):
    summary, point, energy, radius = radii_and_score(pairs, calibration, target)
    cal_draws, test_draws = (np.stack(draws) for draws in zip(*pairs, strict=True))
    seed_point = np.linalg.norm(test_draws.mean(axis=2) - target['truth'], axis=-1)
    coverage = (seed_point <= radius[:, None]).mean(axis=0)
    np.testing.assert_allclose(coverage.mean(), summary['groups']['all']['coverage'], rtol=0, atol=COVERAGE_AGGREGATION_ATOL)
    arrays.update({name + '_target_m': test_draws, name + '_calibration_m': cal_draws, name + '_radius_m': radius})
    per_case[name] = {'point_m': point, 'energy_m': energy, 'coverage': coverage}
    return summary


def maximum_difference(actual, expected, tolerance):
    np.testing.assert_allclose(actual, expected, atol=tolerance, rtol=0, equal_nan=False)
    return float(np.max(np.abs(np.asarray(actual) - np.asarray(expected))))


def verify_archived_diagonal(archive, plan, arrays, scores, per_case, days):
    archive_results = json.loads((archive / 'results.json').read_text())
    rule = plan['archive_reproduction']
    tolerance_by_metric = {
        'n': 0, 'point_m': rule['error_absolute_tolerance_m'], 'energy_m': rule['error_absolute_tolerance_m'],
        'coverage': rule['coverage_absolute_tolerance'], 'region_area_km2': rule['area_absolute_tolerance_km2'],
    }
    differences = {}
    with np.load(archive / 'forecasts.npz') as old:
        for key in ('target_cutoffs_utc_s', 'target_query_s', 'target_truth_heading_m', 'calibration_truth_heading_m'):
            np.testing.assert_array_equal(arrays[key], old[key])
        for arm, original_name in rule['mapping'].items():
            array_differences = {}
            for suffix in ('target_m', 'calibration_m', 'radius_m'):
                array_differences[suffix] = maximum_difference(
                    arrays[f'{arm}_{suffix}'], old[f'{original_name}_{suffix}'],
                    rule['draw_and_radius_absolute_tolerance_m'],
                )
            actual, expected = scores[arm], archive_results['scores'][original_name]
            metric_differences = {
                'region_area_km2': maximum_difference(actual['region_area_km2'], expected['region_area_km2'],
                                                      tolerance_by_metric['region_area_km2'])
            }
            for group, metrics in actual['groups'].items():
                metric_differences[group] = {
                    metric: maximum_difference(value, expected['groups'][group][metric], tolerance_by_metric[metric])
                    for metric, value in metrics.items()
                }
            differences[arm] = {'original_name': original_name, 'maximum_array_difference': array_differences,
                                'absolute_score_differences': metric_differences}

    contrast_differences = {}
    for baseline in ('two_velocity', 'two_empirical'):
        old_name = 'flow_minus_' + rule['mapping'][baseline]
        old_contrast = archive_results['paired_source_day_bootstrap'][old_name]
        contrast_differences[old_name] = {}
        for metric in ('point_m', 'energy_m'):
            actual = date_bootstrap(per_case['three_flow'][metric] - per_case[baseline][metric], days)
            expected = old_contrast[metric]
            compare = [maximum_difference(actual[key], expected[key], tolerance_by_metric[metric])
                       for key in ('delta', 'percentile_95_interval')]
            np.testing.assert_array_equal(list(actual['by_date']), list(expected['by_date']))
            compare.append(maximum_difference(list(actual['by_date'].values()), list(expected['by_date'].values()),
                                             tolerance_by_metric[metric]))
            contrast_differences[old_name][metric] = max(compare)
    return {'passed': True, 'alignment_arrays_equal': True, 'arms': differences,
            'original_contrast_maximum_differences_m': contrast_differences}


def contrast_scores(plan, per_case, scores, days):
    contrasts = {}
    for contrast, weights in plan['contrasts'].items():
        paired = {}
        for metric in plan['paired_day_bootstrap']['metrics']:
            delta = sum(weight * per_case[arm][metric] for arm, weight in weights.items())
            paired[metric] = date_bootstrap(delta, days)
        paired['region_area_km2'] = {'delta': sum(weight * scores[arm]['region_area_km2'] for arm, weight in weights.items())}
        contrasts[contrast] = paired
    return contrasts


def run(plan):
    recipe = plan['flow_recipe']
    if (list(SEEDS), FIT_STEPS, FLOW_STEPS, SAMPLES) != (recipe['training_seeds'], recipe['training_updates_per_seed'],
                                                      recipe['euler_steps'], recipe['draws_per_seed']):
        raise ValueError('Flow recipe differs from the frozen implementation')
    torch.set_num_threads(recipe['torch_threads'])
    torch.use_deterministic_algorithms(recipe['deterministic_algorithms'])
    train, calibration, target, cutoffs, archive, manifest = load_frozen_inputs(plan)
    fixed_bases = tuple(heading_basis(data) for data in (train, calibration, target))
    arrays = {'target_cutoffs_utc_s': cutoffs, 'target_query_s': target['horizon'],
              'target_truth_heading_m': target['truth'], 'calibration_truth_heading_m': calibration['truth']}
    per_case, scores = {}, {}

    def score(name, pairs):
        scores[name] = score_arm(name, pairs, calibration, target, arrays, per_case)

    # Verify the already-published comparison before running the new arms.
    score('two_velocity', [(calibration['two'][:, None], target['two'][:, None])])
    score('two_empirical', empirical_pairs('two', train, calibration, target, fixed_bases, plan['empirical_recipe']))
    score('three_flow', fit_flow_pairs('three', train, calibration, target))
    verification = verify_archived_diagonal(archive, plan, arrays, scores, per_case, target['days'])
    print('Reproduced all frozen diagonal arms and archived contrasts.', flush=True)

    score('three_velocity', [(calibration['three'][:, None], target['three'][:, None])])
    score('three_empirical', empirical_pairs('three', train, calibration, target, fixed_bases, plan['empirical_recipe']))
    score('two_flow', fit_flow_pairs('two', train, calibration, target))

    per_case_arrays = {'target_cutoffs_utc_s': cutoffs, 'target_issue_day_utc': target['days'],
                       'target_query_s': target['horizon']}
    for arm in plan['arms']:
        for key, value in per_case[arm].items():
            suffix = 'covered' if key == 'coverage' else key
            per_case_arrays[f'{arm}_{suffix}'] = value

    result = {
        'status': plan['status'],
        'protocol_sha256': PLAN_SHA256,
        'source_manifest_sha256': plan['confirmation_manifest_sha256'],
        'fit_and_calibration_sha256': manifest['fit_and_calibration_sha256'],
        'target_positions_sha256': manifest['target_artifacts_sha256']['target_positions.npz'],
        'implementation_sha256': digest(Path(__file__)),
        'runtime': {'python': platform.python_version(), 'numpy': np.__version__, 'torch': torch.__version__,
                    'torch_threads': torch.get_num_threads()},
        'source_fit_windows': len(train['truth']),
        'source_calibration_windows': len(calibration['truth']),
        'target_windows': len(target['truth']),
        'target_utc_issue_days': len(np.unique(target['days'])),
        'target_query_minutes_p10_p50_p90': np.quantile(target['horizon'] / SECONDS_PER_MINUTE, HORIZON_QUANTILES).tolist(),
        'flow_scale_m': {
            center: max(RESIDUAL_SCALE_FLOOR_M, float(np.quantile(np.linalg.norm(train['truth'] - train[center], axis=-1),
                                                            RESIDUAL_SCALE_QUANTILE)))
            for center in ('two', 'three')
        },
        'flow_hidden_width': WIDTH,
        'flow_minibatch_size': BATCH,
        'scores': {arm: scores[arm] for arm in plan['arms']},
        'paired_day_bootstrap': contrast_scores(plan, per_case, scores, target['days']),
        'archive_reproduction': verification,
    }
    return result, arrays, per_case_arrays


def interval_text(result, scale, digits):
    value = result['delta'] * scale
    lo, hi = (number * scale for number in result['percentile_95_interval'])
    return f'{value:+.{digits}f} [{lo:+.{digits}f}, {hi:+.{digits}f}]'


def render_report(results):
    rows = []
    for name, score in results['scores'].items():
        pooled = score['groups']['all']
        rows.append(f"| {ARM_LABELS[name]} | {pooled['point_m'] / METRES_PER_KM:.2f} "
                    f"| {pooled['energy_m'] / METRES_PER_KM:.2f} | {pooled['coverage']:.1%} "
                    f"| {score['region_area_km2']:,.0f} |")
    contrasts = []
    for name, metrics in results['paired_day_bootstrap'].items():
        point, energy, coverage = (interval_text(metrics[key], scale, digits) for key, scale, digits in
                                   (('point_m', KM_PER_METRE, ERROR_DECIMAL_PLACES),
                                    ('energy_m', KM_PER_METRE, ERROR_DECIMAL_PLACES),
                                    ('coverage', PERCENTAGE_POINTS_PER_FRACTION, COVERAGE_DECIMAL_PLACES)))
        contrasts.append(f"| {CONTRAST_LABELS[name]} | {point} | {energy} | {coverage} "
                         f"| {metrics['region_area_km2']['delta']:+,.0f} |")
    arr_max = max(delta for arm in results['archive_reproduction']['arms'].values()
                  for delta in arm['maximum_array_difference'].values())
    paired = results['paired_day_bootstrap']
    within_two = paired['two_flow_minus_empirical']
    center_flow = paired['three_minus_two_flow']
    diagonal_point, diagonal_energy = (
        (center_flow[metric]['delta'] + within_two[metric]['delta']) / METRES_PER_KM for metric in ('point_m', 'energy_m')
    )
    query = results['target_query_minutes_p10_p50_p90'][1]
    return f"""# Forecast center and residual method on the 2025 North Atlantic transfer cohort

This retrospective ablation crossed two velocity centers with empirical residual resampling and conditional flow. We used all {results['target_windows']:,} previously scored Santa Maria–Shanwick windows across {results['target_utc_issue_days']} UTC issue days. Every arm received the elapsed time of the next recorded report, with a median query of {query:.2f} min. The ablation protocol was frozen before scoring the new arms. [Ablation protocol](protocol.json) · [2025 confirmation](../oceanic_confirmation_2025/REPORT.md)

We estimated the center using either the slope between the last two reports or least-squares velocity from all three reports. Both extrapolations started from the latest measured position. We kept the heading axis defined by the last two reports fixed across all arms and retained the same history and elapsed-time features for both flow fits. Both residual methods used {results['source_fit_windows']} Gander–Shanwick development windows. We fit each center's residuals separately and reused the frozen sample and training seeds. The three conditional-flow seeds contributed equally to reported scores.

## Forecast scores

Position error is the distance from the predictive mean to the recorded position. The energy score evaluates the distribution of forecast draws. Lower values indicate better accuracy for both measures. The {results['source_calibration_windows']}-window Gander–Shanwick calibration set supplied a fixed 80%-nominal disk per arm and seed. Area is averaged across seeds.

| Forecast | Position error (km) | Energy score (km) | Coverage | Disk area (km²) |
| --- | ---: | ---: | ---: | ---: |
{chr(10).join(rows)}

## Paired contrasts

Each difference averages the matched windows. Brackets give 95% percentile intervals from 4,000 resamples of paired UTC target issue days. Area differences use the fixed source calibration. Positive position and energy differences indicate higher error for the first term. The interaction subtracts the flow-minus-empirical difference with the two-report center from the same difference with the three-report center.

| Contrast | Position error (km) | Energy score (km) | Coverage (percentage points) | Disk area (km²) |
| --- | ---: | ---: | ---: | ---: |
{chr(10).join(contrasts)}

Empirical resampling scored lower on position error and energy with the two-report center. Conditional flow had lower mean errors with the three-report center. The interaction intervals lay below zero under both UTC-day and crossed day–aircraft resampling. The three-report flow advantage was sensitive to aircraft recurrence because its crossed-resampling intervals included zero. All three methods had lower observed errors with the two-report center. Two-report empirical resampling had the lowest pooled errors and smallest calibrated disk. [Independent audit](audit/REPORT.md)

The archived comparison of three-report flow with two-report empirical resampling had differences of {diagonal_point:+.2f} km in position error and {diagonal_energy:+.2f} km in energy score. Comparing flow to empirical at the two-report center accounts for {within_two['point_m']['delta'] / METRES_PER_KM:+.2f} km and {within_two['energy_m']['delta'] / METRES_PER_KM:+.2f} km, respectively. Switching flow from the two-report to the three-report center accounts for the remaining {center_flow['point_m']['delta'] / METRES_PER_KM:+.2f} km and {center_flow['energy_m']['delta'] / METRES_PER_KM:+.2f} km. This decomposition describes the shared 2025 cohort and its report-time queries.

## Reproduction

The two-report velocity, two-report empirical and three-report flow arms reproduced the archived target and calibration draws, calibrated radii, metrics and original paired contrasts. The largest absolute difference across archived draws and radii was {arr_max:.6g} m. Reproduce from the repository root with `python scripts/score_oceanic_center_factorial.py`. The scorer checks checksums for the frozen protocol, code and source inputs before running.

[Machine-readable results](results.json) · [Target and calibration draws](forecasts.npz) · [Per-window scores](per_case.npz)
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT, help='Directory for the ablation results')
    args = parser.parse_args()
    plan = json.loads(checked_file(PLAN_PATH, PLAN_SHA256).read_text())
    if args.output.resolve() == ROOT / plan['confirmation_directory']:
        parser.error('The ablation output directory must differ from the frozen confirmation directory')
    results, arrays, per_case = run(plan)
    args.output.mkdir(parents=True, exist_ok=True)
    if args.output.resolve() != PLAN_PATH.parent:
        (args.output / 'protocol.json').write_bytes(PLAN_PATH.read_bytes())
    np.savez_compressed(args.output / 'forecasts.npz', **arrays)
    np.savez_compressed(args.output / 'per_case.npz', **per_case)
    results['output_sha256'] = {name: digest(args.output / name) for name in ('forecasts.npz', 'per_case.npz')}
    write_json(args.output / 'results.json', results)
    (args.output / 'REPORT.md').write_text(render_report(results))
    print(f'Wrote ablation results to {args.output}', flush=True)


if __name__ == '__main__':
    main()
