"""SUBSTANTIVE: estimate paired Bay Area residual contrasts with equal aircraft weights."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from score_sfo_matched import DEFAULT_OUT, METRICS, bootstrap_means, sha256, write_json


CONTRASTS = ('two_flow_minus_two_historical', 'three_flow_minus_three_historical',
             'center_by_residual_interaction')
ARMS = ('two_flow', 'two_historical', 'three_flow', 'three_historical')


def run(directory):
    run_path = directory / 'results.json'
    run = json.loads(run_path.read_text())
    scores_path = directory / 'test_window_scores.csv'
    archive_hash = sha256(scores_path)
    if archive_hash != run['outputs_sha256'][scores_path.name]:
        raise ValueError('Per-window scores do not match the run receipt')
    with scores_path.open(newline='') as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != run['cohorts']['test']['verified_windows']:
        raise ValueError('Per-window score count differs from the run receipt')
    addresses, inverse, counts = np.unique(
        [row['icao'] for row in rows], return_inverse=True, return_counts=True,
    )
    if len(addresses) != run['cohorts']['test']['aircraft'] or not np.all(addresses != ''):
        raise ValueError('Aircraft identifiers differ from the run receipt')
    columns = [f'{arm}_{metric}' for arm in ARMS for metric in METRICS]
    value = np.array([[float(row[column]) for column in columns] for row in rows])
    value = value.reshape(len(rows), len(ARMS), len(METRICS))
    two = value[:, 0] - value[:, 1]
    three = value[:, 2] - value[:, 3]
    differences = np.stack((two, three, three - two), axis=1)
    per_aircraft = np.zeros((len(addresses), len(CONTRASTS), len(METRICS)))
    np.add.at(per_aircraft, inverse, differences)
    per_aircraft /= counts[:, None, None]
    # With one paired mean per aircraft, the existing cluster bootstrap
    # produces equal-aircraft weighting in each resample and in the estimand.
    intervals = bootstrap_means(per_aircraft.reshape(len(addresses), -1), addresses, run['protocol'])
    intervals = np.asarray(intervals).reshape(len(CONTRASTS), len(METRICS), 2)
    equal_weighted = per_aircraft.mean(axis=0)
    original = np.array([[run['paired_contrasts']['all'][contrast][metric]['delta'] for metric in METRICS]
                         for contrast in CONTRASTS])
    # Reweight the aircraft means by their window counts as a check that the
    # archived window-weighted statistic is recovered from the same rows.
    np.testing.assert_allclose(np.average(per_aircraft, weights=counts, axis=0), original, rtol=0, atol=1e-9)
    result = {
        'method': 'Mean paired difference within aircraft, followed by an equal-weight average across aircraft',
        'cluster_resampling': 'Resample aircraft with replacement and average their within-aircraft means',
        'aircraft': len(addresses), 'test_windows': len(rows),
        'source_window_scores_sha256': archive_hash, 'source_run_receipt_sha256': sha256(run_path),
        'implementation_sha256': sha256(Path(__file__)),
        'window_weighted_recovery_absolute_tolerance': 1e-9,
        'interval_probability': run['protocol']['interval_probability'],
        'bootstrap_seed': run['protocol']['bootstrap_seed'],
        'bootstrap_replicates': run['protocol']['bootstrap_replicates'],
        'contrasts': {contrast: {metric: {'delta': float(equal_weighted[i, j]),
                                         'paired_95_by_aircraft': intervals[i, j].tolist()}
                                for j, metric in enumerate(METRICS)}
                      for i, contrast in enumerate(CONTRASTS)},
    }
    write_json(directory / 'aircraft_weighted_sensitivity.json', result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    run(args.directory)


if __name__ == '__main__':
    main()
