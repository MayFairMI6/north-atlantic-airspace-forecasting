"""SUBSTANTIVE: compare matched six-of-twelve history policies on frozen JFK terminal cohorts."""

import argparse
import json
from pathlib import Path

import numpy as np
import torch
from torch import nn

from forecast_flow_pilot import indices
from forecast_jfk_3d import (
    PRC, PRC_DAYS, ROOT, arrays, build_prc, digest, forecast, make_model, prepare, sample_flow, score,
)
from run_jfk_hybrid import ORIGINAL, predict
from run_jfk_random_history import history_sampler

HYBRID = ROOT / 'outputs/forecast_pilot/jfk_hybrid_v1'
POLICIES = {'recent': 'recent', 'spaced': 'uniform', 'change_selected': 'event'}
STOCHASTIC = ('random', 'motion_random')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    out = parser.parse_args().out
    out.mkdir(parents=True, exist_ok=True)
    coverage_path = ORIGINAL / 'coverage.json'
    protocol_path = HYBRID / 'protocol.json'
    coverage = json.loads(coverage_path.read_text())
    protocol = json.loads(protocol_path.read_text())
    previous = json.loads((HYBRID / 'results.json').read_text())
    source_days = {}
    assert digest(PRC / 'flight_list.csv') == coverage['flight_list_sha256']
    data, rebuilt = build_prc([PRC / f'{day}_columns.parquet' for day in PRC_DAYS], source_days=source_days)
    assert rebuilt == coverage['sources']
    original_ids = {row[2] for records in data.values() for row in records}
    assert len(original_ids) == sum(map(len, data.values()))
    dates = tuple(protocol['fresh_dates'])
    assert min(dates) > max(PRC_DAYS)
    fresh, fresh_coverage = build_prc(
        [PRC / f'{day}_columns.parquet' for day in dates],
        excluded_flights=original_ids, test_only=True, source_days=source_days,
    )
    assert fresh_coverage == previous['fresh_coverage']
    records = {'original': data['test'], 'fresh': fresh['test']}
    checkpoints = {}
    scores = {}
    predictions = {}
    torch.set_num_threads(2)
    for name, policy in (POLICIES | dict.fromkeys(STOCHASTIC, 'recent')).items():
        # The existing recent model is exactly the recent arm of this comparison.
        if name == 'recent':
            checkpoint = ORIGINAL / 'model.pt'
            assert digest(checkpoint) == previous['checkpoint_sha256']
        else:
            arm = out / name
            arm.mkdir(exist_ok=True)
            samplers = None
            if name in STOCHASTIC:
                samplers = tuple(history_sampler(arrays(data[split])[0], name)
                                 for split in ('train', 'validation', 'test'))
            fit = forecast(data, arm, history_policy=policy, history_samplers=samplers)
            print(name, 'validation-selected step', fit['best_step'], flush=True)
            checkpoint = arm / 'model.pt'
            (arm / 'fit.json').write_text(json.dumps(fit, indent=2) + '\n')
        checkpoints[name] = digest(checkpoint)
        model = make_model(nn)
        model.load_state_dict(torch.load(checkpoint, weights_only=True))
        for cohort, rows in records.items():
            windows, phase, track, cutoff, _ = arrays(rows)
            condition, _, cv, truth = prepare(windows, history_policy=policy)
            kept = np.stack([indices(history, policy) for history in windows[:, :12]])
            assert np.all(np.diff(kept, axis=1) > 0) and np.all(kept[:, -2:] == [10, 11])
            if name == 'recent':
                # Verify cohorts and the shared baseline against the prior evaluations.
                bundle = predict(rows, model)
                source_day = np.array([source_days[flight] for flight in track])
                with np.load(HYBRID / f'{cohort}_predictions.npz') as saved:
                    for key, value in dict(truth=truth, phase=phase, track=track, cutoff=cutoff,
                                           source_day=source_day, cv=cv, cv_z_fit=bundle['cv_z_fit'],
                                           full_flow=bundle['samples'].mean(axis=1)).items():
                        np.testing.assert_array_equal(value, saved[key], err_msg=f'{cohort}/{key}')
                predictions[cohort] = dict(cv=cv, cv_z_fit=bundle['cv_z_fit'], recent=bundle['samples'].mean(axis=1))
            else:
                np.testing.assert_array_equal(cv, predictions[cohort]['cv'])
                if name in STOCHASTIC:
                    # Both controls start from the same seeded random keys.
                    # Changing the motion weights is the experimental difference.
                    sampler = history_sampler(windows, name)
                    condition = sampler(np.arange(len(windows)), np.random.default_rng(41))
                predictions[cohort][name] = sample_flow(model, condition, cv).mean(axis=1)

    pairs = [(name, control) for name in (*POLICIES, *STOCHASTIC) for control in ('cv', 'cv_z_fit')]
    pairs += [('recent', policy) for policy in ('spaced', 'change_selected', *STOCHASTIC)]
    pairs.append(('motion_random', 'random'))
    for cohort, rows in records.items():
        windows, phase, track, cutoff, _ = arrays(rows)
        truth = windows[:, 12:]
        source_day = np.array([source_days[flight] for flight in track])
        estimates = predictions[cohort]
        scores[cohort] = dict(
            aggregate=score(truth, phase, track, pairs=pairs, **estimates),
            by_date={day: score(truth[mask], phase[mask], track[mask], pairs=[],
                                **{name: value[mask] for name, value in estimates.items()})
                     for day in np.unique(source_day) for mask in [source_day == day]},
        )
        np.savez_compressed(out / f'{cohort}_predictions.npz', truth=truth, phase=phase,
                            track=track, cutoff=cutoff, source_day=source_day, **estimates)
    result = dict(anchor='https://arxiv.org/abs/2609.16528', history='six of twelve',
                  selection=dict(spaced_indices=[0, 2, 4, 6, 10, 11], fixed_indices=[10, 11],
                                 change_score='norm of second difference in east, north and altitude in metres',
                                 stochastic='four distinct older positions; weight one or one plus mean-normalized change',
                                 selection_rng={'train': 17, 'validation': 29, 'test': 41}),
                  training_seed=17, updates=1500, samples=20, euler_steps=20,
                  torch_version=torch.__version__, original_coverage_sha256=digest(coverage_path),
                  fresh_protocol_sha256=digest(protocol_path), checkpoint_sha256=checkpoints,
                  cohorts=scores)
    (out / 'results.json').write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
