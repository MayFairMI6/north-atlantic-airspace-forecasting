"""SUBSTANTIVE. Fit an independent Bay Area Flow Tiny run with a recorded training seed."""
import argparse
import copy
import json
from pathlib import Path

import numpy as np
import torch
from torch import nn

from benchmark_sfo_flow_tiny import (
    BASE_LEARNING_RATE, DEFAULT_TRAIN_BATCH, DEFAULT_TRAIN_SEED, DEFAULT_TRAIN_STEPS, EMA_DECAY, FLOW_TIME_LOGIT_MEAN,
    ROOT, SOURCE, VALIDATION_BATCHES, VALIDATION_INTERVAL_STEPS, VALIDATION_SEED, VALIDATION_WINDOWS,
    WARMUP_STEPS, WEIGHT_DECAY, FlowTiny, state,
)

# The submitted runner accepts seeds in the unsigned 64-bit range.
# The imported training defaults reproduce the independently fitted May model. Vary the
# training seed to study fit variability; keep the validation seed fixed for paired
# comparisons.
SEED_UPPER_BOUND = 2**64  # Exclusive upper bound for an unsigned 64-bit seed.


def train(source, output, seed, steps, batch, device):
    # A run owns its output directory. Never replace a published or concurrent fit.
    if steps < 1 or batch < 1 or not 0 <= seed < SEED_UPPER_BOUND:
        raise ValueError("steps and batch must be positive; seed must be an unsigned 64-bit integer")
    torch.manual_seed(seed)
    batches = np.random.default_rng(seed)
    training_noise = torch.Generator().manual_seed(seed)
    with np.load(source) as data:
        split = data['split'].astype(str)
        train_ids = np.flatnonzero(split == 'train')
        validation_ids = np.flatnonzero(np.isin(split, ['val', 'validation']))
        if len(train_ids) < batch or len(validation_ids) < VALIDATION_WINDOWS:
            raise ValueError(f"Need at least one full training batch and {VALIDATION_WINDOWS} validation windows")
        history = state(data, 'history')
        future = state(data, 'future')
        times = np.concatenate((data['history_t_s'], data['future_t_s']), axis=1)
        elapsed = torch.from_numpy((times - times[:, :1]).astype('f'))
    # Match the archived training-only normalization across all 86 reports.
    reference = np.concatenate((history[train_ids], future[train_ids]), axis=1)
    mean = reference.mean((0, 1), dtype=np.float64).astype('f')
    scale = reference.std((0, 1), dtype=np.float64).astype('f')
    if not (np.isfinite(mean).all() and np.isfinite(scale).all() and (scale > 0).all()):
        raise ValueError("Invalid training feature statistics")
    del reference
    observed = torch.from_numpy((history - mean) / scale)
    target = torch.from_numpy((future - mean) / scale)
    del history, future

    model = FlowTiny().to(device)
    ema = copy.deepcopy(model).eval()
    optimizer = torch.optim.AdamW(model.parameters(), lr=BASE_LEARNING_RATE, weight_decay=WEIGHT_DECAY)
    val = np.random.default_rng(VALIDATION_SEED).choice(validation_ids, VALIDATION_WINDOWS, replace=False)
    output.mkdir(parents=True, exist_ok=False)
    config = dict(seed=seed, validation_seed=VALIDATION_SEED, target=steps, batch=batch,
                  device=str(device), warmup=WARMUP_STEPS, ema_decay=EMA_DECAY,
                  parameters=sum(p.numel() for p in model.parameters()))
    (output / 'run_config.json').write_text(json.dumps(config, indent=2) + '\n')

    def loss(ids, generator):
        truth = target[ids].to(device)
        noise = torch.randn(truth.shape, generator=generator).to(device)
        time = (FLOW_TIME_LOGIT_MEAN + torch.randn((len(ids),), generator=generator)).sigmoid().to(device)
        noisy = torch.lerp(noise, truth, time[:, None, None])
        prediction = model(observed[ids].to(device), noisy, elapsed[ids].to(device), time)
        return (prediction - (truth - noise)).square().mean()

    for step in range(1, steps + 1):
        model.train()
        optimizer.zero_grad()
        loss(batches.choice(train_ids, batch, replace=False), training_noise).backward()
        optimizer.param_groups[0]['lr'] = BASE_LEARNING_RATE * min(1, step / WARMUP_STEPS)
        optimizer.step()
        with torch.no_grad():
            for averaged, current in zip(ema.parameters(), model.parameters()):
                averaged.lerp_(current, 1 - config['ema_decay'])
        if step % VALIDATION_INTERVAL_STEPS == 0 or step == steps:
            model.eval()
            # Reset validation noise at every check so loss comparisons share a fixture.
            validation_noise = torch.Generator().manual_seed(VALIDATION_SEED)
            with torch.no_grad():
                valid = float(np.mean([float(loss(ids, validation_noise)) for ids in np.array_split(val, VALIDATION_BATCHES)]))
            checkpoint = dict(weights=ema.state_dict(), mean=torch.from_numpy(mean), scale=torch.from_numpy(scale),
                              step=step, seed=seed, validation_seed=VALIDATION_SEED)
            temporary = output / 'independent.tmp'
            torch.save(checkpoint, temporary)
            temporary.replace(output / 'independent.pt')
            status = output / 'training_status.tmp'
            status.write_text(json.dumps(dict(config, step=step, validation_loss=valid), indent=2) + '\n')
            status.replace(output / 'training_status.json')
            print(f'seed={seed} step={step} validation_loss={valid:.6f}', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--seed', type=int, default=DEFAULT_TRAIN_SEED, help='Training seed (default: 42)')
    parser.add_argument('--steps', type=int, default=DEFAULT_TRAIN_STEPS)
    parser.add_argument('--batch', type=int, default=DEFAULT_TRAIN_BATCH)
    parser.add_argument('--device', default='mps')
    parser.add_argument('--input', type=Path, default=SOURCE)
    parser.add_argument('--output', type=Path, help='New output directory (must not already exist)')
    args = parser.parse_args()
    output = args.output or ROOT / 'local-results' / f'sfo-flow-tiny-seed-{args.seed}'
    try:
        train(args.input, output, args.seed, args.steps, args.batch, args.device)
    except (ValueError, FileExistsError) as error:
        parser.exit(2, f'{parser.prog}: {error}\n')
