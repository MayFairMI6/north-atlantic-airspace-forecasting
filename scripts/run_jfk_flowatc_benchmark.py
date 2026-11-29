"""SUBSTANTIVE: matched JFK benchmark of compact and block-causal flow models."""

import argparse
import copy
import json
import math
from pathlib import Path

import numpy as np
import torch
from torch import nn

from forecast_jfk_3d import PRC, PRC_DAYS, ROOT, arrays, build_prc, digest, make_model, prepare, score

PILOT = ROOT / 'outputs/forecast_pilot/jfk_3d_v1'
HYBRID = ROOT / 'outputs/forecast_pilot/jfk_hybrid_v1'
PHASE_NAMES = ('arrival_proxy', 'departure_proxy')


def time_features(time, width):
    frequency = torch.exp(-math.log(10000) * torch.arange(width // 2, device=time.device) / (width // 2))
    angle = time[..., None] * frequency
    return torch.cat((angle.sin(), angle.cos()), dim=-1)


class FlowBlock(nn.Module):
    def __init__(self, width, heads):
        super().__init__()
        self.attention = nn.MultiheadAttention(width, heads, batch_first=True)
        self.feed_forward = nn.Sequential(nn.Linear(width, 4 * width), nn.GELU(), nn.Linear(4 * width, width))
        self.modulation = nn.Sequential(nn.SiLU(), nn.Linear(width, 4 * width))
        self.norm = nn.LayerNorm(width, elementwise_affine=False)

    def forward(self, tokens, flow, mask):
        sa, ba, sf, bf = self.modulation(flow).unsqueeze(1).chunk(4, dim=-1)
        x = self.norm(tokens) * (1 + sa) + ba
        tokens = tokens + self.attention(x, x, x, attn_mask=mask, need_weights=False)[0]
        return tokens + self.feed_forward(self.norm(tokens) * (1 + sf) + bf)


class TerminalTransformer(nn.Module):
    """FlowATC-style observed/future tokens with adaptive normalization."""

    def __init__(self, width, heads, depth):
        super().__init__()
        self.width = width
        self.project = nn.Linear(3, width)
        self.position = nn.Parameter(torch.zeros(12, width))
        self.blocks = nn.ModuleList(FlowBlock(width, heads) for _ in range(depth))
        self.output = nn.Sequential(nn.LayerNorm(width), nn.Linear(width, 3))
        mask = torch.zeros(12, 12, dtype=torch.bool)
        mask[:6, 6:] = True
        self.register_buffer('mask', mask)
        self.register_buffer('future_time', torch.arange(5, 31, 5))

    def forward(self, inputs):
        future = inputs[:, :18].reshape(-1, 6, 3)
        history = inputs[:, 18:42].reshape(-1, 6, 4)
        elapsed = torch.cat((history[..., 3] * 60, self.future_time.expand(len(inputs), -1)), dim=1)
        tokens = self.project(torch.cat((history[..., :3], future), dim=1))
        tokens = tokens + self.position + time_features(elapsed, self.width)
        flow = time_features(inputs[:, -1], self.width)
        for block in self.blocks:
            tokens = block(tokens, flow, self.mask)
        return self.output(tokens[:, 6:]).reshape(-1, 18)


def load_cohorts():
    coverage = json.loads((PILOT / 'coverage.json').read_text())
    prior = json.loads((HYBRID / 'results.json').read_text())
    protocol_path = HYBRID / 'protocol.json'
    assert digest(protocol_path) == prior['protocol_sha256']
    assert digest(PRC / 'flight_list.csv') == coverage['flight_list_sha256']
    days = {}
    original, sources = build_prc([PRC / f'{day}_columns.parquet' for day in PRC_DAYS], source_days=days)
    assert sources == coverage['sources']
    ids = {record[2] for records in original.values() for record in records}
    assert len(ids) == sum(map(len, original.values()))
    fresh_dates = json.loads(protocol_path.read_text())['fresh_dates']
    fresh, sources = build_prc([PRC / f'{day}_columns.parquet' for day in fresh_dates],
                               excluded_flights=ids, test_only=True, source_days=days)
    assert sources == prior['fresh_coverage']
    cohorts = {}
    for name, records in (('original', original['test']), ('later', fresh['test'])):
        windows, phase, track, cutoff, _ = arrays(records)
        condition, _, reference, truth = prepare(windows)
        key = 'fresh' if name == 'later' else name
        source_day = np.array([days[flight] for flight in track])
        with np.load(HYBRID / f'{key}_predictions.npz') as frozen:
            for label, value in dict(phase=phase, track=track, cutoff=cutoff, truth=truth,
                                     cv=reference, source_day=source_day).items():
                np.testing.assert_array_equal(value, frozen[label])
        cohorts[name] = dict(condition=condition, reference=reference, truth=truth, phase=phase,
                             track=track, source_day=source_day)
    return original, cohorts


def fit(model, train, val, seed, protocol, residual):
    def tensors(records):
        context, correction, _, truth = prepare(arrays(records)[0])
        target = correction if residual else truth.reshape(-1, 18) / 100
        return torch.as_tensor(context), torch.as_tensor(target, dtype=torch.float32)

    def loss(context, target, noise, time):
        current = torch.lerp(noise, target, time)
        update = model(torch.cat((current, context, time), dim=1))
        return (update - (target - noise)).square().mean()

    train_x, train_y = tensors(train)
    val_x, val_y = tensors(val)
    # Dedicated generators hold minibatches and interpolation draws fixed across model arms.
    fit_rng = torch.Generator().manual_seed(seed)
    val_rng = torch.Generator().manual_seed(29)
    val_noise = torch.randn(val_y.shape, generator=val_rng)
    val_time = torch.rand((len(val_y), 1), generator=val_rng)
    optimizer = torch.optim.AdamW(model.parameters(), lr=protocol['learning_rate'])
    best = math.inf
    for step in range(1, protocol['updates'] + 1):
        ids = torch.randint(len(train_y), (protocol['batch_size'],), generator=fit_rng)
        target = train_y[ids]
        noise = torch.randn(target.shape, generator=fit_rng)
        time = torch.rand((len(ids), 1), generator=fit_rng)
        optimizer.zero_grad()
        loss(train_x[ids], target, noise, time).backward()
        nn.utils.clip_grad_norm_(model.parameters(), 1)
        optimizer.step()
        if step % 100 == 0:
            with torch.no_grad():
                value = loss(val_x, val_y, val_noise, val_time).item()
            if value < best:
                best, best_step, checkpoint = value, step, copy.deepcopy(model.state_dict())
    model.load_state_dict(checkpoint)
    return dict(validation_loss=best, best_step=best_step, parameters=sum(p.numel() for p in model.parameters()))


@torch.no_grad()
def generate(model, cohort, residual, protocol):
    model.eval()
    rng = torch.Generator().manual_seed(41)
    output = []
    draws, steps = protocol['draws'], protocol['euler_steps']
    noise = torch.randn((len(cohort['truth']), draws, 18), generator=rng)
    for start in range(0, len(noise), 8):
        context = torch.as_tensor(cohort['condition'][start:start + 8]).repeat_interleave(draws, dim=0)
        current = noise[start:start + 8].reshape(-1, 18).clone()
        for step in range(steps):
            time = torch.full((len(current), 1), step / steps)
            current += model(torch.cat((current, context, time), dim=1)) / steps
        output.append(current.numpy().reshape(-1, draws, 6, 3) * 100)
    paths = np.concatenate(output)
    return paths + cohort['reference'][:, None] if residual else paths


def ensemble_metrics(paths, truth):
    distances = np.linalg.norm(paths - truth[:, None], axis=-1)
    absolute = np.linalg.norm((paths - truth[:, None]).reshape(len(paths), paths.shape[1], -1), axis=-1)
    pair_delta = paths[:, :, None] - paths[:, None, :]
    pair_distance = np.sqrt(np.square(pair_delta).sum(axis=(-2, -1)))
    return dict(best_of_20_mean_m=distances.mean(axis=-1).min(axis=1),
                best_of_20_endpoint_m=distances[:, :, -1].min(axis=1),
                joint_energy_m=absolute.mean(axis=1) - 0.5 * pair_distance.mean(axis=(1, 2)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    out = parser.parse_args().out
    protocol = json.loads((out / 'protocol.json').read_text())
    torch.set_num_threads(2)
    data, cohorts = load_cohorts()
    arms = protocol['arms'][1:]
    forecasts = {name: {arm: [] for arm in arms} for name in cohorts}
    fits = {}
    for arm in arms:
        fits[arm] = {}
        residual = arm.endswith('residual')
        for seed in protocol['training_seeds']:
            torch.manual_seed(seed)
            model = (TerminalTransformer(protocol['transformer_width'], protocol['transformer_heads'],
                                         protocol['transformer_depth'])
                     if arm.startswith('transformer') else make_model(nn))
            fits[arm][str(seed)] = fit(model, data['train'], data['validation'], seed, protocol, residual)
            torch.save(model.state_dict(), out / f'{arm}_{seed}.pt')
            for name, cohort in cohorts.items():
                forecasts[name][arm].append(generate(model, cohort, residual, protocol))
            print(arm, seed, fits[arm][str(seed)], flush=True)
    results = {}
    for name, cohort in cohorts.items():
        truth, phase, track = (cohort[key] for key in ('truth', 'phase', 'track'))
        cv = cohort['reference']
        point = {arm: np.stack(paths).mean(axis=2) for arm, paths in forecasts[name].items()}
        per_seed = {}
        for i, seed in enumerate(protocol['training_seeds']):
            predictions = {arm: values[i] for arm, values in point.items()}
            per_seed[seed] = score(truth, phase, track, pairs=[], constant_velocity=cv, **predictions)
        comparison = {}
        for key in PHASE_NAMES:
            keep = phase == key
            bootstrap = np.random.default_rng(42).integers(keep.sum(), size=(2000, keep.sum()))
            # Average errors over seeds per flight before paired resampling.
            errors = {'constant_velocity': np.linalg.norm(cv[keep] - truth[keep], axis=-1).mean(axis=1)}
            ensembles = {}
            for arm in arms:
                errors[arm] = np.linalg.norm(point[arm][:, keep] - truth[keep], axis=-1).mean(axis=(0, 2))
                metrics = [ensemble_metrics(paths[keep], truth[keep]) for paths in forecasts[name][arm]]
                ensembles[arm] = {metric: float(np.mean([m[metric] for m in metrics])) for metric in metrics[0]}
            pairs = [(arm, 'constant_velocity') for arm in arms]
            pairs += [('transformer_residual', 'compact_residual'), ('transformer_direct', 'compact_direct'),
                      ('transformer_residual', 'transformer_direct'), ('compact_residual', 'compact_direct')]
            deltas = {}
            for arm, control in pairs:
                diff = errors[arm] - errors[control]
                deltas[f'{arm}_minus_{control}'] = dict(mean=float(diff.mean()),
                    ci95=np.quantile(diff[bootstrap].mean(axis=1), [0.025, 0.975]).tolist())
            comparison[key] = dict(n=int(keep.sum()), ensemble=ensembles, paired_three_d_mean=deltas,
                by_date={day: {arm: float(values[cohort['source_day'][keep] == day].mean())
                               for arm, values in errors.items()}
                         for day in np.unique(cohort['source_day'][keep])})
        results[name] = dict(per_seed=per_seed, comparison=comparison)
        np.savez_compressed(out / f'{name}_draws.npz', truth=truth, phase=phase, track=track,
                            source_day=cohort['source_day'], constant_velocity=cv,
                            **{arm: np.stack(paths) for arm, paths in forecasts[name].items()})
    (out / 'results.json').write_text(json.dumps(dict(protocol_sha256=digest(out / 'protocol.json'),
        train=len(data['train']), validation=len(data['validation']), torch=torch.__version__,
        fits=fits, cohorts=results), indent=2) + '\n')


if __name__ == '__main__':
    main()
