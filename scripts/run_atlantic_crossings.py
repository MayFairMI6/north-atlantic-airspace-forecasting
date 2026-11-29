"""SUBSTANTIVE: fit and score matched Atlantic FlowATC-inspired forecasts."""

import argparse
import json
from pathlib import Path

import numpy as np
import torch

from run_jfk_corridor_forecasts import digest, fit, generate, model_for, summarize, write_json

HISTORY = np.arange(-50, 1, 10)
HORIZONS = np.arange(30, 181, 30)
SEEDS = (17, 29, 41)
PROTOCOL = {'width': 128, 'batch_size': 128, 'updates': 1500, 'learning_rate': .001, 'gradient_clip': 1.,
            'draws': 20, 'sampler_seed': 41, 'euler_steps': 20, 'position_scale_m': 1000., 'coverage_target': .8}
ARMS = ('two_point_constant_velocity', 'six_point_constant_velocity', 'bluebird_mean_wind',
        'track_only_flow', 'wind_conditioned_flow')
SUMMARY_FIELDS = ('ade_m', 'fde_m', 'coverage_180', 'disk_area_180_km2', 'path_energy_m',
                  'capped_crossing_mae_s', 'crossing_mae_on_hit_s', 'missed_observed_crossings')


def read(path):
    with np.load(path) as bundle:
        return dict(bundle)


def prepare(data, wind):
    history = data['history']
    centered = HISTORY - HISTORY.mean()
    velocity = np.einsum('t,ntd->nd', centered, history) / (centered @ centered)
    two_point = (history[:, -1] - history[:, -2]) / 10
    reference = velocity[:, None] * HORIZONS[None, :, None]
    time = np.broadcast_to(HISTORY[None, :, None] / 60, (len(history), 6, 1))
    context = np.concatenate((history / 10000, time), axis=-1).reshape(len(history), 24)
    return {'two_point_reference': two_point[:, None] * HORIZONS[None, :, None], 'reference': reference,
            'track_context': np.concatenate((context, np.zeros_like(wind)), axis=1).astype('float32'),
            'wind_context': np.concatenate((context, wind), axis=1).astype('float32')}


def predicted_crossing(paths, east_boundary, direction):
    east_paths = np.pad(paths[..., 0], ((0, 0), (1, 0)))
    distance_after_boundary = (east_paths - east_boundary[:, None]) * direction[:, None]
    reached = distance_after_boundary >= 0
    if reached[:, 0].any():
        raise ValueError('Forecast triggers must precede the crossing')
    hits = reached.any(axis=1)
    right = reached[hits].argmax(axis=1)
    before = distance_after_boundary[hits][np.arange(len(right)), right - 1]
    after = distance_after_boundary[hits][np.arange(len(right)), right]
    predicted = np.full(len(paths), -1.)
    predicted[hits] = (right - 1 - before / (after - before)) * HORIZONS[0]
    return predicted


def evaluate(paths, calibration, test, cal):
    score = summarize(paths, test['truth'], calibration, cal['truth'], PROTOCOL['coverage_target'])
    actual = test['crossing_s']
    predicted = predicted_crossing(paths.mean(axis=1), test['meridian_east_m'], test['direction'])
    capped = np.abs(np.where(actual >= 0, actual, HORIZONS[-1]) - np.where(predicted >= 0, predicted, HORIZONS[-1]))
    return score, actual, predicted, capped


def aggregate(result, keep):
    score, actual, predicted, capped = result
    common_hits = keep & (predicted >= 0) & (actual >= 0)
    return dict(flights=int(keep.sum()), ade_m=float(score['ade_m'][keep].mean()),
                fde_m=float(score['fde_m'][keep].mean()), coverage_180=float(score['inside_disk'][keep, -1].mean()),
                disk_area_180_km2=float(score['disk_area_m2'][-1] / 1e6),
                path_energy_m=float(score['path_energy_m'][keep].mean()), capped_crossing_mae_s=float(capped[keep].mean()),
                crossing_mae_on_hit_s=float(capped[common_hits].mean()) if common_hits.any() else None,
                missed_observed_crossings=int(np.sum(keep & (predicted < 0) & (actual >= 0))))


def date_bootstrap(delta, dates):
    # Each draw resamples source days, keeping all paired windows within a day together.
    all_days = np.unique(dates)
    groups = [delta[dates == day] for day in all_days]
    sums = np.array([group.sum() for group in groups])
    counts = np.array([len(group) for group in groups])
    bootstrap = np.random.default_rng(2022).integers(len(all_days), size=(4000, len(all_days)))
    estimates = sums[bootstrap].sum(axis=1) / counts[bootstrap].sum(axis=1)
    return dict(delta=float(delta.mean()), percentile_95_interval=np.quantile(estimates, [.025, .975]).tolist(),
                by_date={day: float(group.mean()) for day, group in zip(all_days, groups, strict=True)})


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    args = p.parse_args()
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    root = args.directory
    names = ('development', 'calibration', 'test')
    dev, cal, test = (read(root / f'{name}.npz') for name in names)
    if len(set(np.concatenate([d['flight'] for d in (dev, cal, test)]))) != sum(len(d['flight']) for d in (dev, cal, test)):
        raise ValueError('A flight overlaps cohorts')
    weather = read(root / 'bluebird.npz')
    features = {name: prepare(data, weather[f'{name}_weather']) for name, data in zip(names, (dev, cal, test), strict=True)}
    paths = dict((key, {}) for key in ARMS)
    fitting = {}
    for name in ('calibration', 'test'):
        paths[ARMS[0]][name] = features[name]['two_point_reference'][None, :, None]
        paths[ARMS[1]][name] = features[name]['reference'][None, :, None]
        paths[ARMS[2]][name] = weather[f'{name}_paths'][None, :, None]
    for arm, mode in zip(ARMS[3:], ('track_context', 'wind_context'), strict=True):
        fitting[arm] = []
        draws = {'calibration': [], 'test': []}
        for seed in SEEDS:
            model = model_for(seed, PROTOCOL)
            train = features['development']
            fitting[arm].append(fit(model, train[mode], dev, train['reference'], np.ones(len(dev['truth']), bool), seed, PROTOCOL))
            for name in draws:
                draws[name].append(generate(model, features[name][mode], features[name]['reference'], PROTOCOL))
        paths[arm] = {name: np.stack(values) for name, values in draws.items()}
    groups = {'all': np.ones(len(test['truth']), dtype=bool), 'eastbound': test['direction'] == 1,
              'westbound': test['direction'] == -1}
    scores, contrast, ribbons, all_results = {}, {}, {}, {}
    for arm, predictions in paths.items():
        results = [evaluate(t, c, test, cal) for t, c in zip(predictions['test'], predictions['calibration'], strict=True)]
        all_results[arm] = results
        scores[arm] = {}
        ribbons[arm] = np.stack([r[0]['radius_m'] for r in results])
        for group, keep in groups.items():
            rows = [aggregate(r, keep) for r in results]
            scores[arm][group] = {key: float(np.mean([x[key] for x in rows])) if all(x[key] is not None for x in rows) else None
                                  for key in SUMMARY_FIELDS}
            scores[arm][group]['per_seed'] = rows
    for a, b in ((ARMS[4], ARMS[3]), (ARMS[3], ARMS[1]), (ARMS[2], ARMS[1])):
        measures = {'fde_m': lambda r: r[0]['fde_m'], 'capped_crossing_mae_s': lambda r: r[3]}
        contrast[f'{a}_minus_{b}'] = {
            key: date_bootstrap(np.mean([extract(r) for r in all_results[a]], axis=0) -
                                np.mean([extract(r) for r in all_results[b]], axis=0), test['source_date'])
            for key, extract in measures.items()
        }
    paths_out = {arm: values['test'] for arm, values in paths.items()}
    np.savez_compressed(root / 'scored_paths.npz', **paths_out, **{f'{arm}_radius_m': value for arm, value in ribbons.items()})
    files = (*[f'{name}.npz' for name in names], 'weather.npz', 'bluebird.npz', 'scored_paths.npz')
    write_json(root / 'results.json', {'cohort': json.loads((root / 'cohort.json').read_text()), 'protocol': PROTOCOL,
               'seeds': list(SEEDS), 'fitting': fitting, 'comparisons': scores, 'paired_contrasts': contrast,
               'sha256': {name: digest(root / name) for name in files}})
    for method, row in scores.items():
        print(method, {key: round(row['all'][key], 3) for key in ('ade_m', 'fde_m', 'capped_crossing_mae_s', 'coverage_180')})


if __name__ == '__main__':
    main()
