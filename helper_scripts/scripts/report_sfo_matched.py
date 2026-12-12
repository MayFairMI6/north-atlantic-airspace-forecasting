"""PROCEDURAL: render the archived Bay Area endpoint scores as a Markdown report."""

import argparse
import json
from os.path import relpath
from pathlib import Path

from score_sfo_matched import ARM_LABELS, DEFAULT_OUT



METRES_PER_KILOMETRE = 1000
KILOMETRES_PER_METRE = .001
PERCENTAGE_POINTS_PER_FRACTION = 100

LABELS = {
    'three_velocity_minus_two_velocity': 'Three vs two reports, velocity',
    'three_historical_minus_two_historical': 'Three vs two reports, historical residuals',
    'three_flow_minus_two_flow': 'Three vs two reports, compact flow',
    'two_historical_minus_two_velocity': 'Historical residuals vs velocity, two reports',
    'three_historical_minus_three_velocity': 'Historical residuals vs velocity, three reports',
    'two_flow_minus_two_velocity': 'Compact flow vs velocity, two reports',
    'three_flow_minus_three_velocity': 'Compact flow vs velocity, three reports',
    'two_flow_minus_two_historical': 'Compact flow vs historical residuals, two reports',
    'three_flow_minus_three_historical': 'Compact flow vs historical residuals, three reports',
    'center_by_residual_interaction': 'Interaction, three vs two reports on the flow–historical difference',
}


def paired_cell(metric, scale, digits, cluster='issue_day'):
    delta = metric['delta'] * scale
    interval = metric[f'paired_95_by_{cluster}']
    if interval is None:
        return f'{delta:+.{digits}f} [—]'
    low, high = (v * scale for v in interval)
    return f'{delta:+.{digits}f} [{low:+.{digits}f}, {high:+.{digits}f}]'


def score_table(result, group):
    header = ('| Method | Mean-position error (km) | Energy score (km) | Coverage |'
              + (' Disk area (km²) |' if group == 'all' else ''))
    divider = '|---|---:|---:|---:|' + ('---:|' if group == 'all' else '')
    rows = [header, divider]
    for arm, label in ARM_LABELS.items():
        data = result['scores'][arm]
        scores = data['strata'][group]
        area = f" {data['area_km2']:.2f} |" if group == 'all' else ''
        rows.append(f"| {label} | {scores['endpoint_m']/METRES_PER_KILOMETRE:.3f} | {scores['energy_m']/METRES_PER_KILOMETRE:.3f} "
                    f"| {scores['coverage']:.1%} |" + area)
    return '\n'.join(rows)


def area_cell(stats):
    interval = stats['paired_95_calibration_flights_km2']
    interval_text = '—' if interval is None else ', '.join(f'{v:+.2f}' for v in interval)
    return f"{stats['delta_km2']:+.2f} [{interval_text}]"


def contrast_table(result, group, names):
    rows = [
        '| Comparison | Mean-position error (km) | Energy score (km) | Coverage (percentage points) |'
        + (' Disk area (km²) |' if group == 'all' else ''),
        '|---|---:|---:|---:|' + ('---:|' if group == 'all' else ''),
    ]
    for name in names:
        values = result['paired_contrasts'][group][name]
        endpoint = paired_cell(values['endpoint_m'], KILOMETRES_PER_METRE, 4)
        energy = paired_cell(values['energy_m'], KILOMETRES_PER_METRE, 4)
        coverage = paired_cell(values['coverage'], PERCENTAGE_POINTS_PER_FRACTION, 2)
        area = (' ' + area_cell(result['paired_calibration_area_contrasts'][name]) + ' |'
                if group == 'all' else '')
        rows.append(f'| {LABELS[name]} | {endpoint} | {energy} | {coverage} |' + area)
    return '\n'.join(rows)


def key_findings(result):
    paired = result['paired_contrasts']['all']
    bare_change = paired['three_velocity_minus_two_velocity']['endpoint_m']['delta']
    flow_change = paired['three_flow_minus_two_flow']['endpoint_m']['delta']
    three_residual = paired['three_flow_minus_three_historical']
    three_area = result['paired_calibration_area_contrasts']['three_flow_minus_three_historical']['delta_km2']
    scores = result['scores']
    straight = scores['two_velocity']['strata']['straight']['endpoint_m'] / METRES_PER_KILOMETRE
    straight_flow = scores['three_flow']['strata']['straight']['endpoint_m'] / METRES_PER_KILOMETRE
    turning = scores['three_velocity']['strata']['turning']['endpoint_m'] / METRES_PER_KILOMETRE
    turning_flow = scores['three_flow']['strata']['turning']['endpoint_m'] / METRES_PER_KILOMETRE
    turning_coverages = [values['strata']['turning']['coverage'] for values in scores.values()]
    return f"""Using a three-report slope changed pooled mean-position error by {bare_change:+.0f} m for bare velocity and by {flow_change:+.0f} m with compact flow. At the three-report center, compact flow changed mean-position error by {three_residual['endpoint_m']['delta']:+.0f} m and energy score by {three_residual['energy_m']['delta']:+.0f} m relative to historical resampling. Its disk was {abs(three_area):.2f} km² smaller, with coverage differing by {100 * three_residual['coverage']['delta']:+.2f} percentage points.

For straight windows, two-report velocity averaged {straight:.3f} km of mean-position error and three-report compact flow averaged {straight_flow:.3f} km. For turning windows, three-report compact flow averaged {turning_flow:.3f} km compared with {turning:.3f} km for the matching velocity forecast. Turning coverage ranged from {min(turning_coverages):.1%} to {max(turning_coverages):.1%} under the pooled 80% calibration."""


def aircraft_table(sensitivity):
    rows = ['| Comparison | Mean-position error (km) | Energy score (km) | Coverage (percentage points) |',
            '|---|---:|---:|---:|']
    for name, values in sensitivity['contrasts'].items():
        endpoint = paired_cell(values['endpoint_m'], KILOMETRES_PER_METRE, 4, 'aircraft')
        energy = paired_cell(values['energy_m'], KILOMETRES_PER_METRE, 4, 'aircraft')
        coverage = paired_cell(values['coverage'], PERCENTAGE_POINTS_PER_FRACTION, 2, 'aircraft')
        rows.append(f'| {LABELS[name]} | {endpoint} | {energy} | {coverage} |')
    return '\n'.join(rows)


def render(result, sensitivity, directory=DEFAULT_OUT):
    test = result['cohorts']['test']
    train = result['cohorts']['train']
    val = result['cohorts']['val']
    score = result['scores']
    best_point = min(score, key=lambda arm: score[arm]['strata']['all']['endpoint_m'])
    best_energy = min(score, key=lambda arm: score[arm]['strata']['all']['energy_m'])
    point = score[best_point]['strata']['all']['endpoint_m'] / METRES_PER_KILOMETRE
    energy = score[best_energy]['strata']['all']['energy_m'] / METRES_PER_KILOMETRE
    if best_point == best_energy:
        leaders = (f'{ARM_LABELS[best_point]} had the lowest mean-position error ({point:.3f} km) '
                   f'and energy score ({energy:.3f} km).')
    else:
        leaders = (f'{ARM_LABELS[best_point]} had the lowest mean-position error ({point:.3f} km). '
                   f'{ARM_LABELS[best_energy]} had the lowest energy score ({energy:.3f} km).')
    n_days = len(test['windows_by_issue_day_utc'])
    n_cal_days = len(val['windows_by_issue_day_utc'])
    gap_p50, gap_p90, gap_max = test['interpolation_gap_p50_p90_max_s'] or (0, 0, 0)
    group_sections = []
    selected_comparisons = ('three_velocity_minus_two_velocity', 'three_flow_minus_three_velocity',
                            'two_flow_minus_two_historical',
                            'three_flow_minus_three_historical')
    for group in ('straight', 'turning', 'intermediate', 'unclassified'):
        count = result['stratum_counts'][group]
        if not count['n']:
            continue
        section = f"""### {group.capitalize()} motion

{count['n']:,} windows across {count['flights']:,} observed flight segments.

{score_table(result, group)}
"""
        if group in ('straight', 'turning'):
            section += f"""
Selected paired contrasts with UTC issue-day intervals.

{contrast_table(result, group, selected_comparisons)}
"""
        group_sections.append(section)
    by_issue_day = ', '.join(f"{date} ({n:,})" for date, n in test['windows_by_issue_day_utc'].items())
    audit_diff = max(result['velocity_independent_check_max_abs_change_m'].values())
    scripts = relpath(DEFAULT_OUT.parents[2] / 'scripts', directory)
    archive = relpath(DEFAULT_OUT.parent / 'sfo_independent_v1', directory)
    protocol = relpath(DEFAULT_OUT / 'protocol.json', directory)
    draws = ' · [Endpoint draws](endpoint_draws.npz)' if (directory / 'endpoint_draws.npz').is_file() else ''
    return f"""# Bay Area matched 120-second forecast comparison

Six methods forecast the same horizontal position 120 seconds after the last report. The test covers {test['verified_windows']:,} windows from {test['flights']:,} observed flight segments and {test['aircraft']:,} aircraft over {n_days} UTC dates. {leaders}

{key_findings(result)}

## Held-out endpoint results

{score_table(result, 'all')}

Each method uses a fixed disk radius calibrated to 80% coverage. Test coverage ranged from {min(s['strata']['all']['coverage'] for s in score.values()):.1%} to {max(s['strata']['all']['coverage'] for s in score.values()):.1%}.

## Paired differences

Each row subtracts the second method from the first on the same windows. Negative error and energy deltas favor the first method. Coverage reports percentage points. Brackets give 95% percentile intervals. For error, energy and coverage, resampling draws whole held-out UTC issue days and keeps the radius fixed. For area, it draws whole calibration flight segments and refits radii for both arms together. Area is constant across test windows. Calibration has {n_cal_days} UTC issue day{'s' if n_cal_days != 1 else ''}. The results file also includes calibration-day area intervals when available.

{contrast_table(result, 'all', LABELS)}

The issue-day intervals summarize variation across {n_days} dates. The machine-readable results also include paired flight-segment and aircraft resampling intervals and all individual UTC issue-day differences. Several windows can share observations, and a physical flight can be represented by more than one archive segment. The mean and uncertainty here use a window-weighted statistic. [Paired results and run receipt](results.json)

### Equal weight per aircraft

Average the matched window differences within each of the {sensitivity['aircraft']:,} aircraft, then give each aircraft one equal vote. The bootstrap resamples whole aircraft and keeps the calibrated radii fixed. Under this weighting, compact flow retained the error and energy advantage over historical resampling, while its disks covered a smaller share of the endpoints. [Equal-aircraft estimates and intervals](aircraft_weighted_sensitivity.json)

{aircraft_table(sensitivity)}

## Straight and turning motion

On observed motion after issue, measure the sum of the two absolute heading changes between the 0–40, 40–80 and 80–120 second chords. Straight means at most 10° and turning means at least 30°. Shorter than 100 m chords or gaps that prevent verification at 40 or 80 seconds leave the window unclassified. These strata are retrospective diagnostics. The fit, forecast and disk radius use no stratum labels.

{chr(10).join(group_sections)}

## Data and scoring

The public ADS-B archive provided 43 observed reports and 43 subsequent reports per source window in the Bay Area geofence. The shared forecast prefix consists of the final three observed reports, with the last two used by the two-report slope. Development retained {train['verified_windows']:,} of {train['source_windows']:,} archive windows, calibration retained {val['verified_windows']:,} of {val['source_windows']:,}, and test retained {test['verified_windows']:,} of {test['source_windows']:,}. The complete timestamp spans, aircraft addresses and observed flight segments are disjoint by partition. Held-out windows by UTC date were {by_issue_day}. [Archive protocol]({archive}/data_protocol.md) · [Data manifest]({archive}/data_manifest.json)

An exact native report supplied {test['exact_endpoints']:,} test endpoints. Linear interpolation between consecutive post-issue reports supplied {test['interpolated_endpoints']:,}, with a maximum permitted bracket of 12 seconds. The observed median, 90th percentile and maximum interpolation brackets were {gap_p50:.2f}, {gap_p90:.2f} and {gap_max:.2f} seconds. Verification depends on later report availability, so all estimates describe the verified subset of the archived windows. The source cohort covers airspace near SFO and does not identify airport arrivals or departures.

The two-report center extends the last horizontal displacement divided by elapsed time. The three-report center extends the least-squares slope from the last three timed positions. Both slopes start at the last observed position. A common along-heading and cross-heading frame is defined by the last observed segment. An independent projected-coordinate slope calculation agreed to {audit_diff:.2e} m across the checked real windows. [Scorer]({scripts}/score_sfo_matched.py)

Historical residuals sample development offsets around the chosen velocity center in the common frame. Compact flow fits the same development offsets as a function of two elapsed times and three horizontal displacements from the common prefix. Its two hidden layers have width 64. Each velocity center has three locally fitted networks, with 900 updates and 32 endpoint draws per seed using 20 Euler steps. Both probabilistic methods have 96 draws per forecast. The same archive indices and Gaussian base noise are reused across the respective two- and three-report arms. The conditional flow uses the small network employed in the Atlantic comparison and was fitted from scratch on Bay Area data. The published FlowATC benchmark uses a separate architecture and full-path scoring. [Compact flow implementation]({scripts}/run_oceanic_report_forecasts.py) · [FlowATC paper](https://arxiv.org/html/2609.16528v1)

Mean-position error is the distance from the average of the forecast draws to the verified endpoint. The energy score subtracts half of the mean pairwise draw distance from the mean distance to the endpoint. The pairwise mean includes the diagonal, as in the empirical-distribution score. The bare velocity arms are point forecasts, so both quantities coincide. The 80% region is a disk centered on the forecast mean. Its radius is the {result['calibration_rank']:,}th smallest of {val['verified_windows']:,} calibration mean-position errors, and its area is π times radius squared. Observed flight and day dependence limits the interpretation of nominal coverage. [Energy score](https://doi.org/10.1198/016214506000001437) · [Protocol]({protocol})

## Reproduce

Run these commands from the project root after installing `requirements.txt`. Check the saved per-window scores and paired differences offline.

```sh
python scripts/audit_sfo_matched.py --scores-only
```

Rebuild the windows from the included ADS-B extracts, refit the compact flow and generate the endpoint draws locally. The full audit recalculates scores from those draws and checks a subset of the interpolated targets against the rebuilt windows.

```sh
python scripts/prepare_sfo_independent_windows.py
python scripts/score_sfo_matched.py --output local-results/bay-area-matched
python scripts/score_sfo_aircraft_sensitivity.py --directory local-results/bay-area-matched
python scripts/audit_sfo_matched.py --directory local-results/bay-area-matched
python scripts/report_sfo_matched.py --directory local-results/bay-area-matched
```

[Run receipt and input hashes](results.json){draws} · [Per-window scores](test_window_scores.csv) · [Fitted flow weights](flow_weights.pt) · [Independent score audit](audit.json)
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    result = json.loads((args.directory / 'results.json').read_text())
    sensitivity = json.loads((args.directory / 'aircraft_weighted_sensitivity.json').read_text())
    (args.directory / 'REPORT.md').write_text(render(result, sensitivity, args.directory))


if __name__ == '__main__':
    main()
