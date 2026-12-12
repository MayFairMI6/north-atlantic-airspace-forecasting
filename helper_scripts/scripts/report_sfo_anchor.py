"""PROCEDURAL. Render the independent Bay Area benchmark from its audited receipts."""
import hashlib
import json
from pathlib import Path


# Published FlowATC Table 3: horizontal (path, endpoint) error in metres.
PUBLISHED_CV_ERRORS_M = (1343.6, 3480.2)
PUBLISHED_FLOW_ERRORS_M = ((1, (1313.5, 3147.7)), (5, (614.5, 1302.7)), (20, (390.5, 686.1)))
CV_AUDIT_TOLERANCE_M = .02

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/forecast_pilot/sfo_anchor_v1'
SOURCE = OUT.parent / 'sfo_independent_v1/windows.npz'
SCORING = OUT / 'native_time_scoring'


def read(path):
    return json.loads(path.read_text())


def verify(path, expected):
    with path.open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual != expected:
        raise ValueError(f'Input changed since scoring: {path.name}')


def main():
    result = read(SCORING / 'all_heldout_results.json')
    manifest = read(SCORING / 'scoring_manifest.json')
    independent = read(OUT / 'constant_velocity_audit.json')['all']
    if result['scope'] != 'all held-out windows' or result['windows'] != manifest['test_windows']:
        raise ValueError('Full held-out scores required')
    verify(OUT / 'independent.pt', manifest['checkpoint_sha256'])
    verify(SOURCE, manifest['input_sha256'])
    scores = result['horizontal_metrics']
    cv = [scores[k]['mean_m'] for k in ('CV_ADE', 'CV_FDE')]
    for got, key in zip(cv, ('average_displacement_m','final_displacement_m')):
        if abs(got-independent[key]) > CV_AUDIT_TOLERANCE_M:
            raise ValueError('Constant-velocity score disagrees with independent implementation')
    rows = [['Constant velocity', *PUBLISHED_CV_ERRORS_M,*cv]]
    for k, reference in PUBLISHED_FLOW_ERRORS_M:
        measured = [scores[f'{metric}@{k}']['mean_m'] for metric in ('minADE','minFDE')]
        rows.append([f'Flow Tiny, {k} draw' + ('s' if k > 1 else ''),*reference,*measured])
    table = '\n'.join('| ' + row[0] + ' | ' + ' | '.join(f'{v:,.1f}' for v in row[1:]) + ' |' for row in rows)
    text = f"""# FlowATC’s Bay Area benchmark and an independent May evaluation

The May evaluation includes {result['windows']:,} held-out windows across {result['aircraft']:,} distinct aircraft and {len(result['by_utc_date'])} dates. Each forecast uses 43 observations and predicts 43 future reports. The median final lead is {result['native_final_horizon_median_s']:.2f} seconds. The published April evaluation used 63,016 held-out windows.

| Forecast | Published April mean path error (m) | Published April final error (m) | Independent May mean path error (m) | Independent May final error (m) |
|---|---:|---:|---:|---:|
{table}

Each future draw is a complete path. At five and twenty draws, the retrospectively closest path determines each metric, and the path minimizing mean error may differ from the one minimizing final error. Constant velocity uses the last reported velocity and actual elapsed time. Compare methods within each pair of columns. The April and May cohorts differ in cadence, airborne eligibility, splits, and model training budget. The authors’ original April inputs and weights remain unavailable for exact verification.

[Published Table 3](https://arxiv.org/html/2609.16528v1) · [Independent training budget](protocol.md) · [Test dates and grouped uncertainty](native_time_scoring/all_heldout_results.json) · [Constant-velocity cross-check](constant_velocity_audit.json) · [Separate fixed two-minute endpoint experiment](../sfo_matched_v1/REPORT.md)
"""
    (OUT/'REPORT.md').write_text(text)


if __name__ == '__main__':
    main()
