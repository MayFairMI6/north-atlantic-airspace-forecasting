"""SUBSTANTIVE: reproduce the frozen 2025 Santa Maria–Shanwick transfer benchmark."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PROTOCOL = ROOT / 'outputs/forecast_pilot/oceanic_confirmation_2025/protocol.json'
FROZEN_COMMIT = '08cf743c8ad62d69bb76407c1fd0f49c017a25aa'
FROZEN_PROTOCOL_SHA256 = '850055a75f8908fa2bb2368fad12804809603e3c02065f26ed6e3902cb8683c6'
SOURCE_ARRAYS = {
    'development_positions.npz': '5712a19b873814c2c7c808cd4e559146a9583d2ce9f8fe273ba342a1e8705a19',
    'calibration_positions.npz': 'f7dff1ca61f58fa0fee13b1897f3a9ba4cd88f057cb5878ab82d7d4670a20870',
}
COHORT_FILES = ('target_positions.npz', 'target_intervals.npz', 'cohort.json')
METHOD_LABELS = {
    'two_report_constant_velocity': 'Two-report constant velocity',
    'source_residual_resampling': 'Transferred residual resampling',
    'source_heading_aligned_flow': 'Transferred heading-aligned flow',
}


def digest(path, algorithm='sha256'):
    with path.open('rb') as file:
        return hashlib.file_digest(file, algorithm).hexdigest()


def load_protocol(path):
    if digest(path) != FROZEN_PROTOCOL_SHA256:
        raise ValueError(f'Protocol differs from frozen commit {FROZEN_COMMIT}')
    return json.loads(path.read_text())


def write_json(path, content):
    path.write_text(json.dumps(content, indent=2, ensure_ascii=False, allow_nan=False) + '\n')


def date_string(timestamp):
    return datetime.fromtimestamp(float(timestamp), timezone.utc).isoformat()


def matches_gate(cohort, protocol):
    gate = protocol['evaluation_gate']
    return (cohort['matched_position_windows'] >= gate['min_matched_position_windows']
            and cohort['utc_issue_days'] >= gate['min_utc_issue_days'])


def source_hashes(directory):
    hashes = {name: digest(directory / name) for name in SOURCE_ARRAYS}
    if hashes != SOURCE_ARRAYS:
        raise ValueError('Reference fit or calibration arrays differ from the original Gander–Shanwick inputs')
    return hashes


def build_cohort(protocol, archive, geometry, output):
    from shapely.geometry import shape
    from shapely.prepared import prep
    from audit_oceanic_transfer_coverage import PAIRS, issue_one, sessions, summarize, table, unix, verify_shared_segments

    archive_hash = digest(archive, 'md5')
    geo_hash = digest(geometry)
    if archive_hash != protocol['target_archive_md5'] or geo_hash != protocol['control_geometry_sha256']:
        raise ValueError('Target archive or control areas do not match the frozen protocol')
    area_data = json.loads(geometry.read_text())
    regions = {row['properties']['code']: prep(shape(row['geometry'])) for row in area_data['features']
               if row['properties']['layer'] == 'high_level_research_context'}
    verify_shared_segments(regions)
    pair = next(pair for pair in PAIRS if pair.key == protocol['target_pair'])
    if pair.axis != 1 or pair.limit != protocol['axis_latitude_deg'] or list(pair.along) != protocol['longitude_range_deg']:
        raise ValueError('The shared boundary definition changed')
    if [pair.negative_area, pair.positive_area] != protocol['target_regions']:
        raise ValueError('The frozen authority ordering changed')
    start, end = map(unix, protocol['target_dates_utc'])
    reports = table(archive, start, end)
    triggered, position_rows = [], []
    target_airframes = set()
    issue_airframes = set()
    for aircraft, rows in reports.items():
        for track in sessions(rows, pair, regions):
            issued = issue_one(track, pair)
            if issued is None:
                continue
            crossing, position = issued
            triggered.append(crossing)
            issue_airframes.add(aircraft)
            if position is not None:
                position_rows.append(position)
                target_airframes.add(aircraft)

    # The sort keeps the benchmark and seeded ensemble draws aligned on every run.
    ordered = sorted(position_rows, key=lambda row: (row[0], row[1], *row[3].ravel()))
    fields = ('cutoff', 'side', 'history_time_s', 'positions_m', 'horizon_s', 'target_m', 'origin_lat_lon_ft')
    if ordered:
        position_arrays = dict(zip(fields, map(np.asarray, zip(*ordered, strict=True)), strict=True))
    else:
        shapes = (0, 0, (0, 3), (0, 3, 3), 0, (0, 3), (0, 3))
        position_arrays = {name: np.empty(size) for name, size in zip(fields, shapes, strict=True)}
    np.savez_compressed(output / 'target_positions.npz', **position_arrays)
    np.savez_compressed(output / 'target_intervals.npz', values=np.asarray(sorted(triggered)).reshape(-1, 7),
                        columns=['issue_utc_s', 'side', 'distance_km', 'crossing_lower_s', 'crossing_upper_s',
                                 'two_report_s', 'three_report_s'])
    time = position_arrays['cutoff'].astype('int64').astype('datetime64[s]')
    bounds = [np.min(values[:, 0]) for values in reports.values()] + [np.max(values[:, 0]) for values in reports.values()]
    cohort = {'archive_unique_valid_timestamps_in_block': sum(map(len, reports.values())),
              'archive_airframes_in_block': len(reports), 'archive_report_start_utc': date_string(min(bounds)) if bounds else None,
              'archive_report_end_utc': date_string(max(bounds)) if bounds else None,
              'triggering_airframes': len(issue_airframes), 'matched_position_airframes': len(target_airframes),
              'matched_position_windows': len(time), 'utc_issue_days': len(np.unique(time.astype('datetime64[D]'))),
              'by_origin': {area: int(np.sum(position_arrays['side'] == sign))
                            for sign, area in zip((-1, 1), protocol['target_regions'], strict=True)},
              'crossing_intervals': summarize(triggered)}
    cohort['passes_position_gate'] = matches_gate(cohort, protocol)
    write_json(output / 'cohort.json', cohort)
    write_json(output / 'source_manifest.json', {
        'protocol_commit': FROZEN_COMMIT, 'protocol_sha256': FROZEN_PROTOCOL_SHA256,
        'raw_archive': {'doi': protocol['target_archive_doi'], 'file': 'adsc_decoded.txt', 'version': '1.5',
                        'license': 'CC BY 4.0', 'bytes': archive.stat().st_size, 'md5': archive_hash, 'sha256': digest(archive),
                        'direct_download': 'https://zenodo.org/api/records/15272131/files/adsc_decoded.txt/content'},
        'control_geojson_sha256': geo_hash, 'fit_and_calibration_sha256': source_hashes(ROOT / protocol['source_reference']),
        'target_artifacts_sha256': {name: digest(output / name) for name in COHORT_FILES},
    })
    print(json.dumps(cohort, indent=2))


def verify_input_manifest(protocol, output):
    manifest = json.loads((output / 'source_manifest.json').read_text())
    if (manifest['protocol_sha256'] != FROZEN_PROTOCOL_SHA256 or
            manifest['raw_archive']['md5'] != protocol['target_archive_md5'] or
            manifest['control_geojson_sha256'] != protocol['control_geometry_sha256']):
        raise ValueError('Source manifest differs from the frozen protocol')
    if manifest['target_artifacts_sha256'] != {name: digest(output / name) for name in COHORT_FILES}:
        raise ValueError('A saved target cohort artifact failed its hash check')
    source_dir = ROOT / protocol['source_reference']
    if manifest['fit_and_calibration_sha256'] != source_hashes(source_dir):
        raise ValueError('Manifest does not match the reference arrays')
    return manifest


def score(protocol, output):
    from datetime import date
    import torch
    from run_atlantic_crossings import date_bootstrap
    from run_oceanic_report_forecasts import FIT_STEPS, FLOW_STEPS, SAMPLES, SEEDS
    from run_oceanic_transfer import align_to_heading, empirical, flow_ensembles, prepare_relative, radii_and_score, residual_archive

    manifest = verify_input_manifest(protocol, output)
    cohort = json.loads((output / 'cohort.json').read_text())
    result = {'position_gate_passed': matches_gate(cohort, protocol), 'cohort': cohort,
              'source_manifest_sha256': digest(output / 'source_manifest.json')}
    if not result['position_gate_passed']:
        if (output / 'forecasts.npz').exists():
            raise ValueError('An existing forecast file does not belong to this gated build')
        write_json(output / 'results.json', result)
        return
    expected = protocol['source_fit']
    if (list(SEEDS), SAMPLES, FLOW_STEPS, FIT_STEPS) != (expected['flow_seed_order'], expected['draws'],
                                                                      expected['euler_steps'], expected['updates']):
        raise ValueError('The shared flow implementation differs from the frozen recipe')
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    ref = ROOT / protocol['source_reference']
    train, cal = (prepare_relative(ref / name, False) for name in manifest['fit_and_calibration_sha256'])
    held_out_path = output / 'target_positions.npz'
    target = prepare_relative(held_out_path, False)
    early, late = [date.fromisoformat(stamp).toordinal() - date(1970, 1, 1).toordinal()
                   for stamp in protocol['target_dates_utc']]
    with np.load(held_out_path) as data:
        cutoffs = data['cutoff']
        if np.any(cutoffs + data['history_time_s'][:, 0] < early * 86400) or np.any(cutoffs + data['horizon_s'] >= late * 86400):
            raise ValueError('A historical or target report crosses the frozen date boundary')
        if not np.all(np.diff(data['history_time_s'], axis=1) > 0) or not np.all(data['horizon_s'] > 0):
            raise ValueError('Non-increasing timestamps reached scoring')
    if max(train['days']) >= min(target['days']) or max(cal['days']) >= min(target['days']):
        raise ValueError('Target dates overlap fit or calibration dates')

    # Convert every arm's outputs to the same observed-heading coordinates.
    # Residual resampling estimates its residual distribution in that frame.
    aligned_train, aligned_cal, aligned_target = (align_to_heading(d) for d in (train, cal, target))
    empir = residual_archive(aligned_train)
    methods = {
        'two_report_constant_velocity': [(aligned_cal['two'][:, None], aligned_target['two'][:, None])],
        'source_residual_resampling': [(empirical(aligned_cal, empir), empirical(aligned_target, empir))],
        'source_heading_aligned_flow': flow_ensembles(aligned_train, aligned_cal, aligned_target),
    }
    if list(methods) != protocol['methods']:
        raise ValueError('The comparison arms differ from the frozen protocol')
    scores, per_row, saved = {}, {}, {}
    saved['target_cutoffs_utc_s'] = cutoffs
    saved['target_query_s'] = target['horizon']
    saved['target_truth_heading_m'] = aligned_target['truth']
    saved['calibration_truth_heading_m'] = aligned_cal['truth']
    for name, pairs in methods.items():
        summary, point, energy, radius = radii_and_score(pairs, aligned_cal, aligned_target)
        scores[name] = summary
        per_row[name] = (point, energy)
        saved[name + '_target_m'] = np.stack([test for _, test in pairs])
        saved[name + '_calibration_m'] = np.stack([calibration for calibration, _ in pairs])
        saved[name + '_radius_m'] = radius
    contrasts = {}
    for comparison in protocol['methods'][:2]:
        contrasts['flow_minus_' + comparison] = {
            key: date_bootstrap(model - baseline, target['days'])
            for key, model, baseline in zip(('point_m', 'energy_m'), per_row['source_heading_aligned_flow'],
                                           per_row[comparison], strict=True)
        }
    np.savez_compressed(output / 'forecasts.npz', **saved)
    result.update({'source_fit_dates_utc': [str(min(train['days'])), str(max(train['days']))],
                   'source_calibration_dates_utc': [str(min(cal['days'])), str(max(cal['days']))],
                   'source_fit_windows': len(train['truth']), 'source_calibration_windows': len(cal['truth']),
                   'target_issue_dates_utc': [str(min(target['days'])), str(max(target['days']))],
                   'target_query_minutes_p10_p50_p90': np.quantile(target['horizon'] / 60, [.1,.5,.9]).tolist(),
                   'scores': scores, 'paired_source_day_bootstrap': contrasts,
                   'forecast_arrays_sha256': digest(output / 'forecasts.npz')})
    write_json(output / 'results.json', result)
    print(json.dumps({name: info['groups']['all'] for name, info in scores.items()}, indent=2))


def report(protocol, output):
    verify_input_manifest(protocol, output)
    results = json.loads((output / 'results.json').read_text())
    if results['source_manifest_sha256'] != digest(output / 'source_manifest.json'):
        raise ValueError('The result was generated with a different source manifest')
    cohort = json.loads((output / 'cohort.json').read_text())
    crossings = cohort['crossing_intervals']
    first, end = protocol['target_dates_utc']
    text = f'''# Heading-aligned flow on fresh 2025 North Atlantic reports

This confirmation extends the [2024 transfer study](../oceanic_transfer_v1/REPORT.md). [FlowATC](https://arxiv.org/abs/2609.16528) anchors the learned forecast. The model tested here is the compact residual adaptation used in the prior study. The [protocol](protocol.json) was committed as `{FROZEN_COMMIT[:7]}` before extracting or scoring target reports.

## Test cohort and inputs

The target is Santa Maria–Shanwick at 45°N, 29°W to 14°W, from **{first} inclusive to {end} exclusive**. We screened [OpenSky satellite-report archive version 1.5](https://doi.org/10.5281/zenodo.15272131), which matches its published checksum. The block supplied {cohort['archive_unique_valid_timestamps_in_block']:,} deduplicated airframe timestamps globally. **{cohort['matched_position_windows']}** eligible target windows on **{cohort['utc_issue_days']}** UTC dates matched the next-recorded-position task. Of these, {cohort['by_origin']['LPPO']} start in Santa Maria and {cohort['by_origin']['EGGX']} in Shanwick. These are windows drawn from {cohort['matched_position_airframes']} aircraft identifiers. The aircraft identifiers can recur and the split is by date and site rather than by aircraft. [Cohort audit](cohort.json) · [Source manifest](source_manifest.json)

All arms receive the same three measured positions with their actual timestamps and the same retrospective query time of the next report. Two-report constant velocity uses the last two positions. For flow, the along-heading axis is defined by the last observed displacement, the cross-heading axis is perpendicular and the boundary-side input is zero. Fit and calibration use only the original Gander–Shanwick source blocks. Target observations supply scores after the models, samplers and region-calibration rules are fixed.
'''
    if results['position_gate_passed']:
        if results['forecast_arrays_sha256'] != digest(output / 'forecasts.npz'):
            raise ValueError('Forecast arrays differ from the scoring receipt')
        text += f'''
## Forecast accuracy and uncertainty

The test’s median query time was {results['target_query_minutes_p10_p50_p90'][1]:.2f} minutes. Point predictions use the mean of the forecast draws. Lower energy score is better. Coverage is measured inside each source-calibrated disk, whose nominal target was 80%. Flow results average the three frozen seeds.

| Forecast | Mean horizontal position error | Energy score | Region coverage | Mean region area |
| --- | ---: | ---: | ---: | ---: |
'''
        for name, value in results['scores'].items():
            row = value['groups']['all']
            text += (f"| {METHOD_LABELS[name]} | {row['point_m']/1000:.2f} km | {row['energy_m']/1000:.2f} km | "
                     f"{row['coverage']:.1%} | {value['region_area_km2']:,.0f} km² |\n")
        text += '\nPositive values mean higher error for flow. The 95% intervals resample paired windows by UTC issue day.\n\n'
        for method in protocol['methods'][:2]:
            delta = results['paired_source_day_bootstrap']['flow_minus_' + method]
            for key, label in (('point_m', 'mean position error'), ('energy_m', 'energy score')):
                v = delta[key]
                low, high = v['percentile_95_interval']
                text += (f"- Against {METHOD_LABELS[method].lower()}, flow’s {label} difference was {v['delta']/1000:+.2f} km "
                         f"with interval {low/1000:+.2f} to {high/1000:+.2f} km.\n")
        point_best = min(results['scores'], key=lambda name: results['scores'][name]['groups']['all']['point_m'])
        energy_best = min(results['scores'], key=lambda name: results['scores'][name]['groups']['all']['energy_m'])
        text += (f"\n{METHOD_LABELS[point_best]} had the lowest pooled position error. "
                 f"{METHOD_LABELS[energy_best]} had the lowest pooled energy score. The figures describe the frozen tests on this "
                 'boundary and date block. Calibration remained on the source region. Read coverage alongside area and the nominal 80% target.\n')
    else:
        floor = protocol['evaluation_gate']
        text += (f"\n## Coverage stop\n\nThe frozen rule requires at least {floor['min_matched_position_windows']} matched windows "
                 f"on at least {floor['min_utc_issue_days']} days. The archive supplied {cohort['matched_position_windows']} on "
                 f"{cohort['utc_issue_days']} days. Forecast scoring was skipped. The missing evidence is a denser set of "
                 'eligible satellite reports on the frozen Santa Maria–Shanwick segment during the fixed date block.\n')
    text += '\n## Interval crossing-time check\n\n'
    if crossings['bracketed']:
        width = crossings['bracket_width_p10_p50_p90_min'][1]
        two = crossings['two_report_constant_velocity']['within_observed_bracket']
        three = crossings['three_report_constant_velocity']['within_observed_bracket']
        low, high = crossings['three_minus_two_error_bounds_s']
        text += (f"Of {crossings['triggers']} triggers, {crossings['bracketed']} were bracketed within 45 minutes. Median width was "
                 f"{width:.2f} minutes. The two-report and three-report crossing controls landed inside {two} and {three} brackets, "
                 f"respectively. The possible mean absolute-error difference (three minus two) is {low:+.2f} to {high:+.2f} seconds. "
                 f"The other {crossings['unverified_or_after_horizon']} triggers remain unscored for crossing time. Each interval runs "
                 'from the last observed same-side report to the first observed opposite-side report. The error bounds range over crossing times permitted by the observations. '
                 'These are geometric crossings. The archive contains no controller handoff timestamps.\n')
    else:
        text += f"None of the {crossings['triggers']} triggers had reports bracketing a crossing within 45 minutes.\n"
    text += '''
## Reproduction

From the repository root, use the GIS environment to rebuild the saved target cohort from the decoded archive and the control-area GeoJSON. The result and this report reproduce from the shipped target arrays and source manifest with the original reference arrays. Use a fresh copy of the output directory for verification.

```sh
python scripts/confirm_oceanic_transfer_2025.py build <decoded-archive> <control-areas-geojson> <output-directory>
python scripts/confirm_oceanic_transfer_2025.py score <output-directory>
python scripts/confirm_oceanic_transfer_2025.py report <output-directory>
```

[Machine-readable results](results.json) · [Source manifest and checksums](source_manifest.json)
'''
    (output / 'REPORT.md').write_text(text)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--protocol', default=DEFAULT_PROTOCOL, type=Path)
    commands = p.add_subparsers(dest='action', required=True)
    build = commands.add_parser('build')
    build.add_argument('archive', type=Path)
    build.add_argument('geometry', type=Path)
    build.add_argument('output', type=Path)
    for action in ('score', 'report'):
        commands.add_parser(action).add_argument('output', type=Path)
    args = p.parse_args()
    config = load_protocol(args.protocol)
    if args.action == 'build':
        args.output.mkdir(parents=True, exist_ok=True)
        build_cohort(config, args.archive, args.geometry, args.output)
    elif args.action == 'score':
        score(config, args.output)
    else:
        report(config, args.output)


if __name__ == '__main__':
    main()
