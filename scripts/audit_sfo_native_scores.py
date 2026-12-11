"""SUBSTANTIVE. Independently replay selected Bay Area forecasts and verify paired scores."""
import argparse
import json
from pathlib import Path

import numpy as np
import torch

from benchmark_sfo_flow_tiny import OUT, SOURCE
from score_sfo_flow_tiny import METRICS, digest, load_data, load_model, score_batch

SCORING = OUT / 'native_time_scoring'


def archived_scores(early=False):
    # The panel is explicitly requested. A missing full table must never be treated as complete.
    phases = ['early_chunks'] if early else ['early_chunks', 'remaining_chunks']
    report_path = SCORING / ('early_panel_results.json' if early else 'all_heldout_results.json')
    report = json.loads(report_path.read_text())
    manifest = json.loads((SCORING / 'scoring_manifest.json').read_text())
    assert tuple(manifest['metric_column_order']) == METRICS
    assert report['full_test_windows'] == manifest['test_windows']
    if not early:
        integrity = json.loads((SCORING / 'integrity_audit.json').read_text())
        assert digest(report_path) == integrity['full_result_sha256']
    blocks, rows = [], []
    for phase in phases:
        for path in sorted((SCORING / phase).glob('chunk_*.npz')):
            with np.load(path) as z:
                blocks.append(z['scores_m'])
                rows.append(z['test_row_ids'])
    scores, ids = np.vstack(blocks), np.concatenate(rows)
    assert len(set(ids)) == len(ids) == report['windows']
    assert scores.shape == (len(ids), len(METRICS)) and np.isfinite(scores).all()
    if not early:
        np.testing.assert_array_equal(np.sort(ids), np.arange(manifest['test_windows']))
    observed_means = [report['horizontal_metrics'][k]['mean_m'] for k in METRICS]
    np.testing.assert_allclose(scores.mean(0), observed_means, atol=1e-6, rtol=0)
    return report, manifest, scores, ids


def audit(early):
    report, manifest, scores, ids = archived_scores(early)
    checkpoint = OUT / 'independent.pt'
    assert digest(SOURCE) == manifest['input_sha256']
    assert digest(checkpoint) == manifest['checkpoint_sha256']
    assert digest(Path(__file__).with_name('score_sfo_flow_tiny.py')) == manifest['scorer_sha256']
    assert digest(Path(__file__).with_name('benchmark_sfo_flow_tiny.py')) == manifest['model_implementation_sha256']
    data = load_data(SOURCE)
    assert len(data['id']) == manifest['test_windows']
    expected = np.linalg.norm(data['constant'][ids] - data['truth'][ids], axis=-1)
    np.testing.assert_allclose(scores[:, -2], expected.mean(1), atol=1e-5, rtol=0)
    np.testing.assert_allclose(scores[:, -1], expected[:, -1], atol=1e-5, rtol=0)
    # Select one row per day by its stable identifier, before examining its errors.
    dates = data['day'][ids]
    chosen = []
    for day in np.unique(dates):
        candidates = np.flatnonzero(dates == day)
        chosen.append(min(candidates, key=lambda row: data['id'][ids[row]]))
    torch.set_num_threads(2)
    model, mean, scale = load_model(checkpoint, 'cpu', manifest['checkpoint_step'])
    repeated = score_batch(model, data, ids[chosen], mean, scale, 'cpu')
    discrepancy = abs(repeated - scores[chosen])
    # Decimetre tolerance accounts for float32 backend differences on kilometre-scale coordinates.
    np.testing.assert_allclose(repeated, scores[chosen], rtol=0, atol=.1)
    paired = {}
    for offset, label in [(0,'one'),(2,'five'),(4,'twenty')]:
        delta = scores[:,offset:offset+2] - scores[:,-2:]
        paired[label] = dict(mean_difference_m=delta.mean(0).tolist(),
                             fraction_of_windows_lower_than_constant_velocity=(delta<0).mean(0).tolist(),
                             both_errors_lower_fraction=float((delta<0).all(1).mean()))
    return dict(scope=report['scope'],windows=len(ids),independent_cpu_replays=len(chosen),
                maximum_replay_difference_m=float(discrepancy.max()),column_order=['average_path','final_position'],
                sampled_forecast_minus_constant_velocity=paired)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--early', action='store_true')
    args=parser.parse_args()
    result=audit(args.early)
    path=SCORING / ('early_audit.json' if args.early else 'full_audit.json')
    path.write_text(json.dumps(result,indent=2)+'\n')
    print(result)
