"""SUBSTANTIVE: replay frozen JFK ensembles and score horizontal occupancy."""

import argparse
from itertools import product
import json
from pathlib import Path

import numpy as np

from forecast_jfk_3d import HORIZONS, PHASES, PRC, PRC_DAYS, ROOT, arrays, build_prc, digest, make_model, prepare, sample_flow

PILOT = ROOT / 'outputs/forecast_pilot'
HISTORY = PILOT / 'jfk_terminal_history_v1'
POLICIES = {'recent': 'recent', 'spaced': 'uniform', 'change_selected': 'event'}


def occupancy_cells(paths_xy, width):
    """Return occupied grid indices and draw counts in a cutoff-centered grid."""
    cells = np.floor(paths_xy / width + 0.5).astype(int)
    return np.unique(cells, axis=0, return_counts=True)


def cell_metrics(paths_xy, observed_xy, width):
    """Score one forecast time in a cutoff-centered square grid, in metres."""
    occupied, counts = occupancy_cells(paths_xy, width)
    observed_cell = np.floor(observed_xy / width + 0.5).astype(int)
    probability = counts / len(paths_xy)
    observed = np.all(occupied == observed_cell, axis=1)
    brier = np.square(probability).sum() + 1 - 2 * probability[observed].sum()
    ranked = np.sort(counts)[::-1]
    boundary = ranked[np.searchsorted(np.cumsum(ranked), 0.8 * len(paths_xy))]
    # Include all ties at the boundary to avoid favoring an arbitrary direction.
    region = counts >= boundary
    return float(brier), bool(np.any(region & observed)), float(region.sum() * width**2)


def path_energy(paths, observed):
    """Score the empirical distribution of entire six-time 3D paths."""
    flat = paths.reshape(len(paths), -1)
    accuracy = np.linalg.norm(flat - observed.ravel(), axis=1).mean()
    spread = np.linalg.norm(flat[:, None] - flat[None, :], axis=2).mean()
    return float(accuracy - spread / 2)


def evaluate(ensembles, truth, phase, dates):
    results = {}
    for name, paths in ensembles.items():
        energy = np.array([path_energy(draws, actual) for draws, actual in zip(paths, truth)])
        summary = {}
        for width in (50, 100, 200):
            metrics = np.array([
                [cell_metrics(draws[:, t, :2], actual[t, :2], width) for t in range(len(HORIZONS))]
                for draws, actual in zip(paths, truth)
            ])
            strata = {}
            for label, date in product(PHASES, ['all', *sorted(set(dates))]):
                mask = (phase == label) & ((dates == date) if date != 'all' else True)
                if mask.any():
                    strata[f'{label}/{date}'] = dict(
                        flights=int(mask.sum()), energy_m=float(energy[mask].mean()),
                        horizons={str(int(t)): dict(brier=float(b), coverage=float(c), area_m2=float(a))
                                  for t, (b, c, a) in zip(HORIZONS, metrics[mask].mean(axis=0))},
                    )
            summary[str(width)] = strata
        results[name] = summary
    return results


def main():
    import torch

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    out = parser.parse_args().out
    torch.set_num_threads(2)
    original = PILOT / 'jfk_3d_v1'
    protocol = json.loads((PILOT / 'jfk_hybrid_v1/protocol.json').read_text())
    history_result = json.loads((HISTORY / 'results.json').read_text())
    coverage = json.loads((original / 'coverage.json').read_text())
    assert digest(PRC / 'flight_list.csv') == coverage['flight_list_sha256']
    source_days = {}
    data, rebuilt = build_prc([PRC / f'{day}_columns.parquet' for day in PRC_DAYS], source_days=source_days)
    assert rebuilt == coverage['sources']
    seen = {row[2] for split in data.values() for row in split}
    later, _ = build_prc([PRC / f'{day}_columns.parquet' for day in protocol['fresh_dates']],
                         excluded_flights=seen, test_only=True, source_days=source_days)

    train, train_phase, *_ = arrays(data['train'])
    _, _, train_cv, train_truth = prepare(train)
    rng = np.random.default_rng(41)
    residuals = {label: rng.choice((train_truth - train_cv)[train_phase == label], size=20, replace=False)
                 for label in PHASES}
    models = {}
    for name in POLICIES:
        checkpoint = (original if name == 'recent' else HISTORY / name) / 'model.pt'
        assert digest(checkpoint) == history_result['checkpoint_sha256'][name]
        model = make_model(torch.nn)
        model.load_state_dict(torch.load(checkpoint, weights_only=True))
        models[name] = model

    out.mkdir(parents=True, exist_ok=True)
    results = {}
    for cohort, records in {'original': data['test'], 'fresh': later['test']}.items():
        windows, phase, track, cutoff, origin = arrays(records)
        dates = np.array([source_days[flight] for flight in track])
        _, _, cv, truth = prepare(windows)
        ensembles = {'cv_residual': cv[:, None] + np.stack([residuals[label] for label in phase])}
        with np.load(HISTORY / f'{cohort}_predictions.npz') as saved:
            for key, value in dict(phase=phase, track=track, cutoff=cutoff, source_day=dates, cv=cv, truth=truth).items():
                np.testing.assert_array_equal(value, saved[key], err_msg=f'{cohort}/{key}')
            for name, policy in POLICIES.items():
                condition, _, reference, _ = prepare(windows, history_policy=policy)
                paths = sample_flow(models[name], condition, reference)
                np.testing.assert_allclose(paths.mean(axis=1), saved[name], rtol=0, atol=0.001,
                                           err_msg=f'{cohort}/{name}')
                ensembles[name] = paths
        results[cohort] = evaluate(ensembles, truth, phase, dates)
        # Repeatedly inspected cohorts remain retrospective. IDs stay local.
        np.savez_compressed(out / f'{cohort}_replay.npz', history=windows[:, :12], origin_m=origin,
                            truth=truth, phase=phase, source_day=dates, cv=cv, **ensembles)
        print(f'{cohort}: verified and scored {len(truth)} flights', flush=True)

    (out / 'results.json').write_text(json.dumps(dict(
        anchor='https://arxiv.org/abs/2609.16528', status='retrospective',
        primary_grid_m=100, cell_tie_policy='include all ties',
        training_residual_seed=41, draws=20, checkpoints=history_result['checkpoint_sha256'],
        results=results,
    ), indent=2) + '\n')


if __name__ == '__main__':
    main()
