"""SUBSTANTIVE: run the original forecasters on the preserved chronological windows."""

import numpy as np
import torch
from torch import nn

from . import INPUTS, PILOT
from .results import load, read, verify_splits
from audit_jfk_occupancy import cell_metrics
from forecast_jfk_3d import HORIZONS, make_model, prepare, sample_flow
from run_jfk_flowatc_benchmark import TerminalTransformer, fit, generate
from run_jfk_random_history import history_sampler
from run_jfk_terminal_history import POLICIES, STOCHASTIC

BENCHMARK = PILOT / 'jfk_flowatc_benchmark_v1'


def records(data, limit=None):
    # The archived fitter consumes a list of cutoff-centered windows. Absolute
    # origins are outside its feature set and are unused in this code path.
    return [(window, phase, track, cutoff, np.zeros(3)) for window, phase, track, cutoff in
            zip(data['windows'][:limit], data['phase'][:limit], data['ids'][:limit], data['cutoff'][:limit])]


def make_benchmark_model(arm, config):
    if arm.startswith('transformer'):
        return TerminalTransformer(config['transformer_width'], config['transformer_heads'],
                                   config['transformer_depth'])
    return make_model(nn)


def recent_cohort(windows):
    context, _, cv, outcome = prepare(windows)
    return {'condition': context, 'reference': cv, 'truth': outcome}


def restore(model, path):
    model.load_state_dict(torch.load(path, map_location='cpu', weights_only=True))
    return model


def compare_paths(actual, expected):
    # Backend kernels can differ in the final floating-point digits across CPUs.
    np.testing.assert_allclose(actual, expected, rtol=0, atol=0.005)


def smoke(seed):
    verify_splits()
    torch.set_num_threads(2)
    config = read(BENCHMARK / 'protocol.json') | {'updates': 100, 'batch_size': 8}
    train = records(load(INPUTS / 'terminal_train_windows.npz'), 16)
    validation = records(load(INPUTS / 'terminal_validation_windows.npz'), 8)
    test = load(INPUTS / 'terminal_later_windows.npz')['windows'][:8]
    cohort = recent_cohort(test)
    altered = test.copy()
    altered[:, 12:] += 10_000
    causal = recent_cohort(altered)
    for key in ('condition', 'reference'):
        np.testing.assert_array_equal(cohort[key], causal[key])
    output = {}
    for arm in ('compact_residual', 'transformer_direct'):
        torch.manual_seed(seed)
        model = make_benchmark_model(arm, config)
        residual = arm.endswith('residual')
        result = fit(model, train, validation, seed, config, residual)
        paths = generate(model, cohort, residual, config)
        np.testing.assert_array_equal(paths.shape, (len(test), 20, 6, 3))
        distance = np.linalg.norm(paths.mean(axis=1) - cohort['truth'], axis=-1)
        brier, hit, area = cell_metrics(paths[0, :, -1, :2], cohort['truth'][0, -1, :2], 100)
        if not np.isfinite(paths).all() or not np.isfinite(result['validation_loss']):
            raise ValueError(f'Non-finite training or output in {arm}')
        output[arm] = {'validation_step': result['best_step'], 'ade_m': float(distance.mean()),
                       'fde_m': float(distance[:, -1].mean()), 'example_30s_cell_brier': brier,
                       'example_30s_cell_hit': hit, 'example_30s_grid_area_m2': area}
    return {'seed': seed, 'train': len(train), 'validation': len(validation), 'test': len(test),
            'horizons_s': HORIZONS.tolist(), 'fits': output}


def replay():
    """Verify that original checkpoints recreate the archived sample trajectories."""
    verify_splits()
    torch.set_num_threads(2)
    config = read(BENCHMARK / 'protocol.json')
    terminal = PILOT / 'jfk_terminal_history_v1'
    recent_path = PILOT / 'jfk_3d_v1/model.pt'
    recent = restore(make_model(nn), recent_path)
    for cohort in ('original', 'later'):
        windows = load(INPUTS / f'terminal_{cohort}_windows.npz')['windows']
        data = recent_cohort(windows)
        archive_name = 'fresh' if cohort == 'later' else 'original'
        archived = load(terminal / f'{archive_name}_predictions.npz')
        for arm in (*POLICIES, *STOCHASTIC):
            if arm == 'recent':
                model = recent
            else:
                model = restore(make_model(nn), terminal / arm / 'model.pt')
            condition, _, cv, _ = prepare(windows, history_policy=POLICIES.get(arm, 'recent'))
            if arm in STOCHASTIC:
                condition = history_sampler(windows, arm)(np.arange(len(windows)), np.random.default_rng(41))
            compare_paths(sample_flow(model, condition, cv).mean(axis=1), archived[arm])
        benchmark = load(BENCHMARK / f'{cohort}_draws.npz')
        for arm in config['arms'][1:]:
            for index, seed in enumerate(config['training_seeds']):
                model = restore(make_benchmark_model(arm, config), BENCHMARK / f'{arm}_{seed}.pt')
                compare_paths(generate(model, data, arm.endswith('residual'), config), benchmark[arm][index])
    august = PILOT / 'occupancy_holdout_v1'
    validation = load(august / 'jfk_validation_inputs.npz')
    calibration_archive = load(INPUTS / 'jfk_calibration_replayed.npz')
    for data, expected in (
        (validation, calibration_archive['raw']),
        (load(august / 'heathrow_predictions.npz'), None),
        (load(INPUTS / 'september_jfk_replayed.npz'), None),
        (load(INPUTS / 'september_heathrow_replayed.npz'), None),
    ):
        cohort = recent_cohort(data['windows'])
        archived = expected if expected is not None else data['raw'] if 'raw' in data else data['recent']
        compare_paths(sample_flow(recent, cohort['condition'], cohort['reference']), archived)
    return {'terminal_policy_cohorts': 10, 'architecture_seed_cohorts': 24, 'occupancy_cohorts': 4,
            'sample_path_tolerance_m': 0.005}


def refit_benchmark(out):
    """Train the original twelve matched architecture fits on packaged windows."""
    torch.set_num_threads(2)
    out.mkdir(parents=True, exist_ok=True)
    config = read(BENCHMARK / 'protocol.json')
    train = records(load(INPUTS / 'terminal_train_windows.npz'))
    validation = records(load(INPUTS / 'terminal_validation_windows.npz'))
    cohorts = {name: recent_cohort(load(INPUTS / f'terminal_{name}_windows.npz')['windows'])
               for name in ('original', 'later')}
    forecasts = {name: {} for name in cohorts}
    summaries = {}
    for arm in config['arms'][1:]:
        summaries[arm] = {}
        for seed in config['training_seeds']:
            torch.manual_seed(seed)
            model = make_benchmark_model(arm, config)
            residual = arm.endswith('residual')
            summaries[arm][str(seed)] = fit(model, train, validation, seed, config, residual)
            torch.save(model.state_dict(), out / f'{arm}_{seed}.pt')
            for name, cohort in cohorts.items():
                forecasts[name][f'{arm}_{seed}'] = generate(model, cohort, residual, config)
            print(f'{arm} seed {seed} checkpoint step {summaries[arm][str(seed)]["best_step"]}', flush=True)
    for name, paths in forecasts.items():
        np.savez_compressed(out / f'{name}_draws.npz', **paths)
    return summaries
