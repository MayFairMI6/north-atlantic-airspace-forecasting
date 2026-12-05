"""SUBSTANTIVE: compare recorded next-report pressure-altitude baselines."""

import argparse
import csv
import json
from pathlib import Path

import numpy as np

from confirm_oceanic_transfer_2025 import digest, load_protocol

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'outputs/forecast_pilot/oceanic_confirmation_2025'
DEFAULT_OUTPUT = ROOT / 'outputs/forecast_pilot/altitude_next_report_v1'
METRES_PER_FOOT = 0.3048
CHANGE_THRESHOLD_FT = 500
HORIZON_UPPER_BOUNDS_S = (300, 600, 900, 1800)
BOOTSTRAP_DRAWS = 4000
BOOTSTRAP_SEED = 2022


def score_windows(path):
    with np.load(path, allow_pickle=False) as data:
        issue = data['cutoff']
        history = data['history_time_s']
        height_offset_m = data['positions_m'][:, :, 2]
        latest_ft = data['origin_lat_lon_ft'][:, 2]
        target_offset_m = data['target_m'][:, 2]
        horizon_s = data['horizon_s']

    if any(not np.isfinite(values).all() for values in
           (issue, history, height_offset_m, latest_ft, target_offset_m, horizon_s)):
        raise ValueError('The frozen cohort has nonfinite values')
    if (np.any(history[:, -1] != 0) or np.any(np.diff(history, axis=1) <= 0)
            or np.any(height_offset_m[:, -1] != 0) or np.any(horizon_s <= 0)):
        raise ValueError('Expected ascending history ending at the last measured report')
    if np.any(horizon_s > HORIZON_UPPER_BOUNDS_S[-1]):
        raise ValueError('A report horizon exceeds the frozen session gap')

    # The benchmark stores vertical offsets in metres relative to the final
    # history report. Report time is the common retrospective query input.
    # The observed future altitude is opened for scoring and subgrouping only.
    previous_gap_s = history[:, -1] - history[:, -2]
    rate_ft_s = (height_offset_m[:, -1] - height_offset_m[:, -2]) / METRES_PER_FOOT / previous_gap_s
    target_offset_ft = target_offset_m / METRES_PER_FOOT
    return {
        'issue_day': issue.astype('datetime64[s]').astype('datetime64[D]').astype(str),
        'horizon_s': horizon_s,
        'history_gap_s': previous_gap_s,
        'latest_ft': latest_ft,
        'next_report_ft': latest_ft + target_offset_ft,
        'extrapolated_ft': latest_ft + rate_ft_s * horizon_s,
        'change_ft': target_offset_ft,
        'last_altitude_error_ft': np.abs(target_offset_ft),
        'vertical_rate_error_ft': np.abs(rate_ft_s * horizon_s - target_offset_ft),
    }


def paired_interval(delta_ft, issue_days):
    # Sample UTC issue days with replacement, retaining all matched windows
    # per sampled day and weighting each retained window equally.
    days, group = np.unique(issue_days, return_inverse=True)
    if len(days) < 2:
        return None
    sums = np.bincount(group, weights=delta_ft)
    counts = np.bincount(group)
    draw = np.random.default_rng(BOOTSTRAP_SEED).integers(len(days), size=(BOOTSTRAP_DRAWS, len(days)))
    means = sums[draw].sum(axis=1) / counts[draw].sum(axis=1)
    return np.quantile(means, [0.025, 0.975]).tolist()


def summarize(windows, keep):
    days = windows['issue_day'][keep]
    result = {'windows': int(keep.sum()), 'utc_issue_days': int(len(np.unique(days)))}
    if not result['windows']:
        return result

    last = windows['last_altitude_error_ft'][keep]
    extrapolated = windows['vertical_rate_error_ft'][keep]
    delta = extrapolated - last
    # Treat apparent discrepancies at floating-point precision as ties.
    tied = np.isclose(extrapolated, last, atol=1e-9, rtol=0)
    for name, errors in (('last_altitude', last), ('last_two_report_vertical_rate', extrapolated)):
        median, p90, p95 = np.quantile(errors, [0.5, 0.9, 0.95])
        result[name] = dict(mean_absolute_error_ft=float(np.mean(errors)),
                            median_absolute_error_ft=float(median), p90_absolute_error_ft=float(p90),
                            p95_absolute_error_ft=float(p95), max_absolute_error_ft=float(np.max(errors)))
    result['paired_vertical_rate_minus_last_altitude'] = {
        'mean_absolute_error_difference_ft': float(delta.mean()),
        'percentile_95_interval_ft': paired_interval(delta, days),
        'last_altitude_lower_error_windows': int(np.count_nonzero((delta > 0) & ~tied)),
        'vertical_rate_lower_error_windows': int(np.count_nonzero((delta < 0) & ~tied)),
        'tied_windows': int(tied.sum()),
    }
    return result


def write_summary(path, results):
    by_change = results['by_observed_change']
    groups = [('All', results['overall']),
              ('Observed change >=500 ft', by_change['change_ge_500_ft']),
              ('Observed change <500 ft', by_change['change_lt_500_ft'])]
    for horizon in results['by_horizon']:
        lower = horizon['lower_s_exclusive'] / 60
        upper = horizon['upper_s_inclusive'] / 60
        label = f'At most {upper:g} min' if lower == 0 else f'Over {lower:g} through {upper:g} min'
        groups.append((label, horizon['all']))

    with path.open('w', encoding='utf-8', newline='') as stream:
        writer = csv.writer(stream)
        writer.writerow(('group', 'windows', 'utc_issue_days', 'hold_mae_ft', 'vertical_rate_mae_ft',
                         'vertical_rate_minus_hold_mae_ft', 'ci95_lower_ft', 'ci95_upper_ft'))
        for label, group in groups:
            paired = group['paired_vertical_rate_minus_last_altitude']
            writer.writerow((label, group['windows'], group['utc_issue_days'],
                             group['last_altitude']['mean_absolute_error_ft'],
                             group['last_two_report_vertical_rate']['mean_absolute_error_ft'],
                             paired['mean_absolute_error_difference_ft'],
                             *paired['percentile_95_interval_ft']))



def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=DEFAULT_OUTPUT)
    args = parser.parse_args()
    source_positions = SOURCE / 'target_positions.npz'
    manifest = json.loads((SOURCE / 'source_manifest.json').read_text())
    source_cohort = SOURCE / 'cohort.json'
    hashes = {path.name: digest(path) for path in (source_positions, source_cohort)}
    if any(checksum != manifest['target_artifacts_sha256'][name] for name, checksum in hashes.items()):
        raise ValueError('Position windows or cohort metadata differ from the frozen source manifest')
    protocol = load_protocol(SOURCE / 'protocol.json')

    windows = score_windows(source_positions)
    cohort = json.loads(source_cohort.read_text())
    overall = summarize(windows, np.ones(len(windows['issue_day']), dtype=bool))
    if (overall['windows'], overall['utc_issue_days']) != (cohort['matched_position_windows'], cohort['utc_issue_days']):
        raise ValueError('Recomputed windows or UTC issue days differ from the frozen cohort')

    # Rounding at numerical precision restores exact source-unit boundaries.
    abs_change_ft = np.round(np.abs(windows['change_ft']), 9)
    changed = abs_change_ft >= CHANGE_THRESHOLD_FT
    by_horizon = []
    lower = 0
    for upper in HORIZON_UPPER_BOUNDS_S:
        keep = (windows['horizon_s'] > lower) & (windows['horizon_s'] <= upper)
        by_horizon.append(dict(lower_s_exclusive=lower, upper_s_inclusive=upper,
                               all=summarize(windows, keep), change_ge_500_ft=summarize(windows, keep & changed)))
        lower = upper

    worst = np.argmax(windows['vertical_rate_error_ft'])
    results = {
        'source': {
            'position_windows': str(source_positions.relative_to(ROOT)),
            'position_windows_sha256': hashes[source_positions.name],
            'archive_doi': protocol['target_archive_doi'],
            'boundary': protocol['target_pair'],
            'date_block_utc': protocol['target_dates_utc'],
            'pressure_altitude_filter_ft': protocol['pressure_altitude_ft'],
        },
        'settings': {
            'target': 'Pressure altitude at first subsequent eligible report, conditional on its observed elapsed time.',
            'vertical_rate': 'Extend the last two recorded pressure altitudes using their actual separation in seconds.',
            'subgroup': 'Retrospective absolute next-minus-last reported altitude change of at least 500 ft.',
            'bootstrap': {'unit': 'UTC issue day', 'draws': BOOTSTRAP_DRAWS, 'seed': BOOTSTRAP_SEED,
                          'interval': '95% percentile', 'group_days': 'Dates contributing windows to each group'},
            'horizon_min_percentiles': {
                f'p{p}': float(np.percentile(windows['horizon_s'] / 60, p)) for p in (0, 10, 50, 90, 100)
            },
            'last_two_report_gap_min_percentiles': {
                f'p{p}': float(np.percentile(windows['history_gap_s'] / 60, p)) for p in (0, 10, 50, 90, 100)
            },
        },
        'overall': overall,
        'by_observed_change': {
            'change_ge_500_ft': summarize(windows, changed),
            'change_lt_500_ft': summarize(windows, ~changed),
        },
        'by_horizon': by_horizon,
        'largest_vertical_rate_error_window': {
            key: float(windows[key][worst]) for key in (
                'horizon_s', 'history_gap_s', 'latest_ft', 'next_report_ft', 'extrapolated_ft',
                'last_altitude_error_ft', 'vertical_rate_error_ft'
            )
        },
    }
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / 'results.json').write_text(json.dumps(results, indent=2, allow_nan=False) + '\n')
    write_summary(args.output / 'altitude_summary.csv', results)


if __name__ == '__main__':
    main()
