"""SUBSTANTIVE. Recalculate the matched Bay Area scores from stored rows or draws."""

import argparse
import csv
import hashlib
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

import numpy as np


REPOSITORY = Path(__file__).resolve().parents[1]
DEFAULT_RESULTS = REPOSITORY / 'outputs/forecast_pilot/sfo_matched_v1'
DEFAULT_SOURCE = REPOSITORY / 'outputs/forecast_pilot/sfo_independent_v1/windows.npz'


def check_hash(path, expected):
    with path.open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual != expected:
        raise ValueError(f'SHA-256 differs for {path}')


def local_input(recorded, source):
    """Resolve the original receipt's repository paths from this checkout."""
    path = Path(recorded)
    if path.name in ('windows.npz', 'data_manifest.json', 'acquisition_manifest.json'):
        return source if path.name == 'windows.npz' else source.with_name(path.name)
    for marker in ('outputs', 'scripts'):
        if marker in path.parts:
            return REPOSITORY.joinpath(*path.parts[path.parts.index(marker):])
    return path if path.is_absolute() else REPOSITORY / path


def recalculate(directory):
    results = json.loads((directory / 'results.json').read_text())
    scores_path = directory / 'test_window_scores.csv'
    for path in (scores_path, directory / 'flow_weights.pt'):
        check_hash(path, results['outputs_sha256'][path.name])
    with scores_path.open(newline='') as stream:
        rows = list(csv.DictReader(stream))

    cohort = results['cohorts']['test']
    groups = np.array([row['motion'] for row in rows])
    days = np.array([row['day'] for row in rows])
    assert len({row['window'] for row in rows}) == len(rows) == cohort['verified_windows']
    dates, counts = np.unique(days, return_counts=True)
    assert dict(zip(dates, counts, strict=True)) == cohort['windows_by_issue_day_utc']

    error_metrics = ('endpoint_m', 'energy_m', 'coverage')
    by_arm = {}
    for arm, summary in results['scores'].items():
        raw = np.asarray([[float(row[f'{arm}_{metric}']) for metric in error_metrics] for row in rows])
        by_arm[arm] = raw
        for name, recorded in summary['strata'].items():
            keep = np.ones(len(groups), dtype=bool) if name == 'all' else groups == name
            np.testing.assert_allclose(raw[keep].mean(axis=0), [recorded[m] for m in error_metrics],
                                       rtol=0, atol=1e-9)

    # Recompute each reported paired delta and each UTC issue-day difference.
    n_paired = 0
    aircraft_path = directory / 'aircraft_weighted_sensitivity.json'
    sensitivity = json.loads(aircraft_path.read_text())
    check_hash(scores_path, sensitivity['source_window_scores_sha256'])
    check_hash(directory / 'results.json', sensitivity['source_run_receipt_sha256'])
    aircraft_rows = defaultdict(list)
    for j, row in enumerate(rows):
        aircraft_rows[row['icao']].append(j)
    assert len(aircraft_rows) == sensitivity['aircraft']
    equal_weighted_checks = 0
    for group, contrasts in results['paired_contrasts'].items():
        keep = np.ones(len(groups), dtype=bool) if group == 'all' else groups == group
        for name, metrics in contrasts.items():
            if name == 'center_by_residual_interaction':
                delta = (by_arm['three_flow'] - by_arm['three_historical']
                         - by_arm['two_flow'] + by_arm['two_historical'])
            else:
                first, second = name.split('_minus_')
                delta = by_arm[first] - by_arm[second]
            computed = delta[keep].mean(axis=0)
            np.testing.assert_allclose(computed, [metrics[k]['delta'] for k in error_metrics], rtol=0, atol=1e-8)
            for day in np.unique(days[keep]):
                np.testing.assert_allclose(delta[keep & (days == day)].mean(axis=0),
                                           [metrics[k]['delta_by_issue_day'][day] for k in error_metrics],
                                           rtol=0, atol=1e-8)
            if group == 'all' and name in sensitivity['contrasts']:
                for j, key in enumerate(error_metrics):
                    means = [statistics.fmean(delta[indices, j]) for indices in aircraft_rows.values()]
                    np.testing.assert_allclose(statistics.fmean(means), sensitivity['contrasts'][name][key]['delta'],
                                               rtol=0, atol=1e-9)
                    equal_weighted_checks += 1
            n_paired += len(error_metrics)

    return results, rows, by_arm, n_paired, equal_weighted_checks


def audit(directory, source, *, draws=None, scores_only=False):
    results, rows, by_arm, n_paired, equal_weighted_checks = recalculate(directory)
    summary = {
        'passed': True,
        'all_held_out_windows_checked': len(rows),
        'paired_deltas_checked': n_paired,
        'equal_aircraft_weighted_deltas_checked': equal_weighted_checks,
    }
    if scores_only:
        return {
            **summary,
            'scope': 'archived per-window scores',
            'mean_endpoint_error_m': {arm: float(values[:, 0].mean()) for arm, values in by_arm.items()},
            'mean_energy_score_m': {arm: float(values[:, 1].mean()) for arm, values in by_arm.items()},
        }

    for path, expected in results['inputs_sha256'].items():
        check_hash(local_input(path, source), expected)
    draws = draws if draws is not None else directory / 'endpoint_draws.npz'
    check_hash(draws, results['outputs_sha256']['endpoint_draws.npz'])

    window_ids = np.array([row['window'] for row in rows])
    days = np.array([row['day'] for row in rows])
    check = {}
    with np.load(draws) as data, np.load(source) as input_data:
        np.testing.assert_array_equal(window_ids, data['test_window'])
        np.testing.assert_array_equal(days, data['test_day'])
        truth = data['test_truth']
        cal_truth = data['calibration_truth']
        states = input_data['future_xyz_m']
        elapsed = input_data['future_t_s']
        indexes = {value: j for j, value in enumerate(input_data['window_id'])}
        archived_verification = data['test_verification']
        selected = np.unique(np.r_[np.flatnonzero(archived_verification == 'exact'),
                                  np.linspace(0, len(rows) - 1, 180, dtype=int)])
        horizon = results['protocol']['horizon_s']
        expected = []
        for j in selected:
            raw = indexes[window_ids[j]]
            expected.append([np.interp(horizon, elapsed[raw], states[raw, :, axis]) for axis in (0, 1)])
        np.testing.assert_allclose(data['test_target_projected_xy_m'][selected], expected, rtol=0, atol=1e-8)
        rank = math.ceil((len(cal_truth) + 1) * results['protocol']['nominal_disk_coverage'])
        assert results['calibration_rank'] == rank

        for arm, summary in results['scores'].items():
            raw = by_arm[arm]
            ensemble = data[f'{arm}_test_draws_m']
            calibrated = data[f'{arm}_calibration_draws_m']
            err_xy = ensemble.mean(axis=1) - truth
            error = np.hypot(err_xy[:, 0], err_xy[:, 1])
            val_xy = calibrated.mean(axis=1) - cal_truth
            radius = np.sort(np.hypot(val_xy[:, 0], val_xy[:, 1]))[rank - 1]
            np.testing.assert_allclose(error, raw[:, 0], rtol=0, atol=1e-10)
            np.testing.assert_allclose(radius, summary['radius_m'], rtol=0, atol=1e-10)
            np.testing.assert_allclose(math.pi * (radius / 1000) ** 2, summary['area_km2'], rtol=0, atol=1e-10)
            np.testing.assert_array_equal(error <= summary['radius_m'] + 1e-11, raw[:, 2])

            # Verify energy with distances between unique unordered pairs.
            # Multiplicity in the double sum and the factor of 1/2 cancel.
            subset = ensemble[selected]
            x, y = subset[..., 0], subset[..., 1]
            left, right = np.triu_indices(subset.shape[1], k=1)
            separation = np.hypot(x[:, left] - x[:, right], y[:, left] - y[:, right]).sum(axis=1)
            source_distance = np.hypot(x - truth[selected, 0, None], y - truth[selected, 1, None])
            energy = source_distance.mean(axis=1) - separation / subset.shape[1] ** 2
            np.testing.assert_allclose(energy, raw[selected, 1], rtol=0, atol=1e-10)
            check[arm] = {'point_absolute_discrepancy_m': float(np.max(np.abs(error - raw[:, 0]))),
                          'energy_absolute_discrepancy_m': float(np.max(np.abs(energy - raw[selected, 1]))),
                          'calibration_radius_absolute_discrepancy_m': float(abs(radius - summary['radius_m']))}

    return {'passed': True, 'input_and_output_hashes_checked': True,
            'all_held_out_windows_checked': len(rows), 'target_interpolation_and_energy_subset': len(selected),
            'paired_deltas_checked': n_paired, 'equal_aircraft_weighted_deltas_checked': equal_weighted_checks,
            'maximum_absolute_discrepancies_by_arm': check}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, default=DEFAULT_RESULTS)
    parser.add_argument('--source', type=Path, default=DEFAULT_SOURCE)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--draws', type=Path, help='Path to endpoint draws for this run.')
    mode.add_argument('--scores-only', action='store_true', help='Recalculate from the included per-window scores.')
    args = parser.parse_args()
    result = audit(args.directory, args.source, draws=args.draws, scores_only=args.scores_only)
    payload = json.dumps(result, indent=2, allow_nan=False)
    if args.scores_only:
        print(payload)
    else:
        destination = args.directory / 'audit.json'
        destination.write_text(payload + '\n')
        print(destination)


if __name__ == '__main__':
    main()
