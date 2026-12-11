"""SUBSTANTIVE: probabilistic estimation at irregular observed mid-ocean report times."""

import argparse
import json
import math
from pathlib import Path

import numpy as np
import torch
from torch import nn

from run_atlantic_crossings import date_bootstrap
from run_jfk_corridor_forecasts import digest

SEEDS = (17, 29, 41)
SAMPLES = 32
FLOW_STEPS = 20
FIT_STEPS = 900
BATCH = 64
WIDTH = 64


def prepare(path):
    with np.load(path) as data:
        t = data['history_time_s']
        positions = data['positions_m'][:, :, :2]
        horizon = data['horizon_s']
        utc_day = data['cutoff'].astype('int64').astype('datetime64[s]').astype('datetime64[D]').astype(str)
        # Slopes use actual timestamp offsets, and the line is then anchored at
        # the latest measured position (the local origin). Distances in metres.
        centered = t - t.mean(axis=1, keepdims=True)
        three = np.einsum('nt,ntd->nd', centered, positions) / np.sum(centered ** 2, axis=1, keepdims=True)
        two = positions[:, 1] / t[:, 1, None]
        x = np.column_stack((t[:, :2] / 1800, positions[:, :2].reshape(len(t), 4) / 200000,
                             horizon / 1800, data['side']))
        return dict(x=x, two=two * horizon[:, None], three=three * horizon[:, None], truth=data['target_m'][:, :2],
                    days=utc_day, side=data['side'], horizon=horizon)


def flow_model(x, labels, seed):
    torch.manual_seed(seed)
    net = nn.Sequential(nn.Linear(x.shape[1] + 3, WIDTH), nn.SiLU(), nn.Linear(WIDTH, WIDTH),
                        nn.SiLU(), nn.Linear(WIDTH, 2))
    generator = torch.Generator().manual_seed(seed)
    context = torch.as_tensor(x, dtype=torch.float32)
    labels = torch.as_tensor(labels, dtype=torch.float32)
    fit = torch.optim.AdamW(net.parameters(), lr=.001)
    for _ in range(FIT_STEPS):
        indices = torch.randint(len(context), (BATCH,), generator=generator)
        initial = torch.randn((BATCH, 2), generator=generator)
        time = torch.rand((BATCH, 1), generator=generator)
        target = labels[indices]
        state = torch.lerp(initial, target, time)
        velocity = net(torch.cat((state, time, context[indices]), dim=1))
        loss = torch.mean((velocity - (target - initial)) ** 2)
        fit.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(net.parameters(), 1.)
        fit.step()
    return net


@torch.no_grad()
def sample(net, data, scale):
    context = torch.as_tensor(data['x'], dtype=torch.float32).repeat_interleave(SAMPLES, dim=0)
    generator = torch.Generator().manual_seed(150)
    state = torch.randn((len(context), 2), generator=generator)
    for step in range(FLOW_STEPS):
        time = torch.full((len(context), 1), step / FLOW_STEPS)
        state += net(torch.cat((state, time, context), dim=1)) / FLOW_STEPS
    return state.numpy().reshape(-1, SAMPLES, 2) * scale + data['three'][:, None]


def errors(ensemble, truth):
    distance = np.linalg.norm(ensemble.mean(axis=1) - truth, axis=-1)
    energy = np.linalg.norm(ensemble - truth[:, None], axis=-1).mean(axis=1)
    energy -= .5 * np.linalg.norm(ensemble[:, :, None] - ensemble[:, None], axis=-1).mean(axis=(1, 2))
    return distance, energy


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    args = p.parse_args()
    train, cal, test = (prepare(args.directory / f'{name}_positions.npz') for name in ('development','calibration','held_out'))
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    target = train['truth'] - train['three']
    # Match residual scale for both learned correction baselines. Use robust
    # development-only scale to avoid letting a long-tail turn set the units.
    scale = max(100., float(np.quantile(np.linalg.norm(target, axis=-1), .75)))
    # Linear ridge is a cheap same-feature control for whether generative
    # residual forecasts add anything beyond a learned point correction.
    x = np.pad(train['x'], ((0, 0), (1, 0)), constant_values=1)
    ridge = np.linalg.solve(x.T @ x + np.diag([0., *[1.] * train['x'].shape[1]]), x.T @ (target / scale))
    def residual(data):
        return np.pad(data['x'], ((0, 0), (1, 0)), constant_values=1) @ ridge * scale
    arms = {
        'two_report_constant_velocity': [(cal['two'][:, None], test['two'][:, None])],
        'three_report_constant_velocity': [(cal['three'][:, None], test['three'][:, None])],
        'linear_residual': [((cal['three'] + residual(cal))[:, None], (test['three'] + residual(test))[:, None])],
        'flow_residual': [],
    }
    for seed in SEEDS:
        model = flow_model(train['x'], target / scale, seed)
        arms['flow_residual'].append((sample(model, cal, scale), sample(model, test, scale)))
    report, matched, paths = {}, {}, {}
    mask = {'all': np.ones(len(test['side']), bool), 'gander_origin': test['side'] < 0, 'shanwick_origin': test['side'] > 0}
    rank = math.ceil((len(cal['truth']) + 1) * .8)
    for name, pairs in arms.items():
        matched[name] = []
        rows = {key: [] for key in mask}
        radii = []
        for validated, tested in pairs:
            cal_dist, _ = errors(validated, cal['truth'])
            radius = np.partition(cal_dist, rank - 1)[rank - 1]
            radii.append(radius)
            dist, energy = errors(tested, test['truth'])
            if not np.isfinite(dist).all():
                raise ValueError('Nonfinite report-time forecast')
            matched[name].append(np.stack((dist, energy)))
            for group, keep in mask.items():
                rows[group].append(dict(endpoint_mean_m=float(dist[keep].mean()), endpoint_median_m=float(np.median(dist[keep])),
                                        energy_m=float(energy[keep].mean()), coverage=float(np.mean(dist[keep] <= radius)),
                                        region_area_km2=float(np.pi * radius ** 2 / 1e6)))
        report[name] = {group: {key: float(np.mean([r[key] for r in values])) for key in values[0]}
                        for group, values in rows.items()}
        for group, values in rows.items():
            report[name][group]['per_seed'] = values
        paths[name + '_m'] = np.stack([p[1] for p in pairs])
        paths[name + '_radius_m'] = np.array(radii)
    pairs = (('flow_residual', 'two_report_constant_velocity'), ('flow_residual', 'three_report_constant_velocity'),
             ('linear_residual', 'three_report_constant_velocity'), ('two_report_constant_velocity', 'three_report_constant_velocity'))
    differences = {}
    for treatment, reference in pairs:
        delta = np.mean(matched[treatment], axis=0) - np.mean(matched[reference], axis=0)
        contrasts = {metric: date_bootstrap(values, test['days'])
                     for metric, values in zip(('endpoint_m', 'energy_m'), delta, strict=True)}
        for group, keep in mask.items():
            contrasts[group] = date_bootstrap(delta[0, keep], test['days'][keep])
        differences[f'{treatment}_minus_{reference}'] = contrasts
    inputs = {f'{s}_positions.npz': digest(args.directory / f'{s}_positions.npz') for s in ('development','calibration','held_out')}
    settings = dict(seeds=SEEDS, draws=SAMPLES, euler_steps=FLOW_STEPS, batch=BATCH, hidden_width=WIDTH,
                    updates=FIT_STEPS, residual_scale_m=scale, target_disk_coverage=.8, input_sha256=inputs,
                    target='horizontal position at first subsequent contiguous report, conditional on its elapsed time',
                    report_position_counts=dict(development=len(train['truth']), calibration=len(cal['truth']),
                                                held_out={g: int(c.sum()) for g, c in mask.items()}),
                    horizon_min_p10_p50_p90=np.quantile(test['horizon'] / 60, [.1,.5,.9]).tolist())
    np.savez_compressed(args.directory / 'report_forecasts.npz', **paths)
    (args.directory / 'report_forecast_results.json').write_text(json.dumps(
        {'settings': settings, 'methods': report, 'paired_source_day_bootstrap': differences}, indent=2, allow_nan=False) + '\n')
    for name, detail in report.items():
        print(name, {key: value for key, value in detail['all'].items() if key != 'per_seed'})


if __name__ == '__main__':
    main()
