"""SUBSTANTIVE: matched fixed-budget stochastic history selection on the frozen JFK split."""

import argparse
import copy
import json
from pathlib import Path

import numpy as np
import torch
from torch import nn

from forecast_flow_pilot import prepare
from forecast_jfk_3d import ROOT, digest

POLICIES = ('recent', 'uniform', 'event', 'random', 'motion_random')
REPEATS = 8


def history_sampler(windows, policy):
    history = windows[:, :12]
    scores = np.zeros((len(history), 10))
    scores[:, 1:] = np.linalg.norm(np.diff(history, n=2, axis=1)[:, :9], axis=-1)
    scale = scores.mean(axis=1, keepdims=True)
    # Equal probability if all changes are zero. Otherwise give every slot
    # positive weight and use the same changes as the deterministic selector.
    weights = np.ones_like(scores)
    if policy == 'motion_random':
        weights += np.divide(scores, scale, out=np.zeros_like(scores), where=scale > 0)
    times = np.broadcast_to(np.arange(-55, 1, 5) / 60, history.shape[:2])
    features = np.concatenate((history / 100, times[..., None]), axis=-1)

    def sample(rows, rng):
        # Exponential races implement weighted sampling without replacement.
        keys = rng.exponential(size=(len(rows), 10)) / weights[rows]
        early = np.sort(np.argpartition(keys, 3, axis=1)[:, :4], axis=1)
        keep = np.column_stack((early, np.full(len(rows), 10), np.full(len(rows), 11)))
        return torch.as_tensor(features[rows[:, None], keep].reshape(len(rows), -1), dtype=torch.float32)

    return sample


def errors(path, truth):
    distance = np.linalg.norm(path - truth, axis=-1)
    return dict(average=float(distance.mean()), final=float(distance[:, -1].mean()))


def fit_and_score(data, seed, policy):
    torch.manual_seed(seed)
    train_c, train_y, _, _ = prepare(data['train'], 'recent' if policy.endswith('random') else policy)
    val_c, val_y, _, _ = prepare(data['validation'], 'recent' if policy.endswith('random') else policy)
    test_c, _, cv, truth = prepare(data['test'], 'recent' if policy.endswith('random') else policy)
    train_c, train_y, val_c, val_y, test_c = map(torch.tensor, (train_c, train_y, val_c, val_y, test_c))
    stochastic = policy.endswith('random')
    if stochastic:
        train_sampler = history_sampler(data['train'], policy)
        val_sampler = history_sampler(data['validation'], policy)
        test_sampler = history_sampler(data['test'], policy)
        train_rng = np.random.default_rng(seed + 100)
        val_rng = np.random.default_rng(129)
        val_rows = np.arange(len(val_y))
        val_c = torch.stack([val_sampler(val_rows, val_rng) for _ in range(REPEATS)])

    model = nn.Sequential(nn.Linear(31, 128), nn.SiLU(), nn.Linear(128, 128), nn.SiLU(), nn.Linear(128, 12))
    optimizer = torch.optim.AdamW(model.parameters(), lr=.001)
    validation_rng = torch.Generator().manual_seed(29)
    val_noise = torch.randn(val_y.shape, generator=validation_rng)
    val_time = torch.rand((len(val_y), 1), generator=validation_rng)

    def loss(condition, target, noise, time):
        state = (1 - time) * noise + time * target
        return (model(torch.cat((state, condition, time), dim=1)) - (target - noise)).square().mean()

    best = float('inf')
    for step in range(1, 1501):
        rows = torch.randint(len(train_y), (128,))
        context = train_sampler(rows.numpy(), train_rng) if stochastic else train_c[rows]
        target = train_y[rows]
        value = loss(context, target, torch.randn_like(target), torch.rand((128, 1)))
        optimizer.zero_grad()
        value.backward()
        nn.utils.clip_grad_norm_(model.parameters(), 1)
        optimizer.step()
        if step % 100 == 0:
            with torch.no_grad():
                val = (torch.stack([loss(c, val_y, val_noise, val_time) for c in val_c]).mean()
                       if stochastic else loss(val_c, val_y, val_noise, val_time)).item()
            if val < best:
                best, best_step, checkpoint = val, step, copy.deepcopy(model.state_dict())
    model.load_state_dict(checkpoint)
    model.eval()
    test_rng = np.random.default_rng(141)
    noise_rng = torch.Generator().manual_seed(41)
    noise = torch.randn((len(truth), 20, 12), generator=noise_rng)
    test_rows = np.arange(len(truth))
    forecasts = []
    # Reuse the same per-window flow noise for each selector draw so the
    # repeat-to-repeat variation isolates observation selection.
    with torch.no_grad():
        for _ in range(REPEATS if stochastic else 1):
            condition = test_sampler(test_rows, test_rng) if stochastic else test_c
            state = noise.flatten(0, 1).clone()
            condition = condition.repeat_interleave(20, dim=0)
            for step in range(20):
                time = torch.full((len(state), 1), step / 20)
                state = state + model(torch.cat((state, condition, time), dim=1)) / 20
            forecasts.append(state.reshape(-1, 20, 6, 2).numpy().mean(axis=1) * 100 + cv)
    return dict(seed=seed, policy=policy, best_step=best_step,
                repeat_metrics=[errors(p, truth) for p in forecasts],
                averaged_histories=errors(np.mean(forecasts, axis=0), truth))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    torch.set_num_threads(2)
    source = ROOT / 'data/private/forecast_pilot/windows.npz'
    original = json.loads((ROOT / 'outputs/forecast_pilot/run_584141/results.json').read_text())
    if digest(source) != original['data_sha256']:
        raise ValueError('Frozen JFK split hash mismatch')
    with np.load(source) as archive:
        data = dict(archive)
    _, _, cv, truth = prepare(data['test'], 'recent')
    for policy in ('uniform', 'event'):
        np.testing.assert_array_equal(prepare(data['test'], policy)[2], cv)
    result = dict(anchor='https://arxiv.org/abs/2609.16528', source_sha256=digest(source),
                  splits={k: len(v) for k, v in data.items()}, seeds=list(range(1, 11)),
                  optimizer_steps=1500, flow_draws_per_history=20, euler_steps=20,
                  stochastic_history_repeats=REPEATS, constant_velocity=errors(cv, truth), runs=[])
    for seed in result['seeds']:
        for policy in POLICIES:
            row = fit_and_score(data, seed, policy)
            result['runs'].append(row)
            print(seed, policy, row['averaged_histories'], flush=True)
    args.out.write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
