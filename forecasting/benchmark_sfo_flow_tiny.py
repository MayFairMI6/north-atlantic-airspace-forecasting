"""SUBSTANTIVE. Independent Bay Area implementation of FlowATC Table 3."""
import argparse
import copy
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import torch
from torch import nn

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'outputs/forecast_pilot/sfo_independent_v1/windows.npz'
OUT = ROOT / 'outputs/forecast_pilot/sfo_anchor_v1'


# Each native-time example carries one observed block and one future block.
# FlowATC Table 3 conditions on 43 reports and evaluates the next 43. Matching report counts
# preserves its task even when elapsed seconds differ.
REPORTS_PER_BLOCK = 43
TOTAL_WINDOW_REPORTS = 86
STATE_COMPONENTS = 6  # Three projected positions (m) and three velocities (m/s).
HORIZONTAL_COMPONENTS = 2  # East and north, in that order.
HORIZONTAL_VELOCITY_START = 3  # State layout is [x, y, z, vx, vy, vz].
HORIZONTAL_VELOCITY_STOP = 5

# Flow Tiny architecture and sinusoidal conditioning.
EMBEDDING_FREQUENCIES = 64  # Sine and cosine for each frequency.
EMBEDDING_BASE = 10000  # Base of the geometric frequency schedule.
FLOW_TIME_EMBEDDING_SCALE = 1000  # Scale unit-interval flow time before embedding.
MODEL_WIDTH = 128
FEEDFORWARD_WIDTH = 512
MODULATION_WIDTH = 512  # Two gains and two biases, each of model width.
MODULATION_PARTS = 4
ATTENTION_HEADS = 4
TRANSFORMER_BLOCKS = 5
DROPOUT_PROBABILITY = .1

# Training recipe shared with the seeded runner. Counts are optimizer updates,
# windows per batch, or windows in the fixed validation panel.
DEFAULT_TRAIN_SEED = 42
# The independent May fit used a fixed 2,000-update compute budget. It is a single-fit
# comparison; the study did not tune this value against the April scores.
DEFAULT_TRAIN_STEPS = 2000
DEFAULT_TRAIN_BATCH = 32
BASE_LEARNING_RATE = .0001
WEIGHT_DECAY = .01
WARMUP_STEPS = 100
EMA_DECAY = .995
FLOW_TIME_LOGIT_MEAN = 1  # Add to standard normal draws before the sigmoid.
# Keep validation windows and noise fixed across checks so changes in validation loss reflect
# the fit. The seed value identifies the fixture.
VALIDATION_SEED = 17
VALIDATION_WINDOWS = 256
VALIDATION_BATCHES = 8
VALIDATION_INTERVAL_STEPS = 100


def embed(times):
    frequencies = torch.exp(
        torch.arange(EMBEDDING_FREQUENCIES, device=times.device)
        * (-math.log(EMBEDDING_BASE) / EMBEDDING_FREQUENCIES)
    )
    phase = times[..., None] * frequencies
    return torch.cat((phase.sin(), phase.cos()), dim=-1)


class Block(nn.Module):
    def __init__(self):
        super().__init__()
        self.modulate = nn.Sequential(nn.SiLU(), nn.Linear(MODEL_WIDTH, MODULATION_WIDTH))
        self.norm = nn.LayerNorm(MODEL_WIDTH, elementwise_affine=False)
        self.attn = nn.MultiheadAttention(MODEL_WIDTH, ATTENTION_HEADS, dropout=DROPOUT_PROBABILITY, batch_first=True)
        self.ff = nn.Sequential(nn.Linear(MODEL_WIDTH, FEEDFORWARD_WIDTH), nn.GELU(),
                                nn.Dropout(DROPOUT_PROBABILITY), nn.Linear(FEEDFORWARD_WIDTH, MODEL_WIDTH))

    def forward(self, x, cond, mask):
        gain, bias, gain2, bias2 = self.modulate(cond).unsqueeze(1).chunk(MODULATION_PARTS, -1)
        q = self.norm(x) * (1 + gain) + bias
        x = x + self.attn(q, q, q, attn_mask=mask, need_weights=False)[0]
        return x + self.ff(self.norm(x) * (1 + gain2) + bias2)


class FlowTiny(nn.Module):
    def __init__(self):
        super().__init__()
        self.project = nn.Linear(STATE_COMPONENTS, MODEL_WIDTH)
        self.date = nn.Sequential(nn.Linear(MODEL_WIDTH, MODEL_WIDTH), nn.SiLU(), nn.Linear(MODEL_WIDTH, MODEL_WIDTH))
        self.time = nn.Sequential(nn.Linear(MODEL_WIDTH, MODEL_WIDTH), nn.SiLU(), nn.Linear(MODEL_WIDTH, MODEL_WIDTH))
        self.blocks = nn.ModuleList(Block() for _ in range(TRANSFORMER_BLOCKS))
        self.head = nn.Sequential(nn.LayerNorm(MODEL_WIDTH), nn.Linear(MODEL_WIDTH, STATE_COMPONENTS))
        mask = torch.zeros(TOTAL_WINDOW_REPORTS, TOTAL_WINDOW_REPORTS, dtype=torch.bool)
        mask[:REPORTS_PER_BLOCK, REPORTS_PER_BLOCK:] = True
        self.register_buffer('mask', mask)

    def forward(self, obs, future_noise, elapsed, time):
        x = self.project(torch.cat((obs, future_noise), 1)) + self.date(embed(elapsed))
        cond = self.time(embed(time * FLOW_TIME_EMBEDDING_SCALE))
        for block in self.blocks:
            x = block(x, cond, self.mask)
        return self.head(x[:, REPORTS_PER_BLOCK:])


def state(data, part):
    angle = np.deg2rad(data[part + '_track_deg'])
    speed = data[part + '_speed_mps']
    velocity = np.stack((speed * np.sin(angle), speed * np.cos(angle), data[part + '_vrate_mps']), axis=-1)
    return np.concatenate((data[part + '_xyz_m'], velocity), axis=-1).astype('f')


def save_json(name, value):
    path = OUT / name
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, indent=2) + '\n')
    tmp.replace(path)


def run():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--steps', type=int, default=DEFAULT_TRAIN_STEPS)
    parser.add_argument('--batch', type=int, default=DEFAULT_TRAIN_BATCH)
    parser.add_argument('--device', default='mps')
    parser.add_argument('--mode', choices=['baseline','train'], required=True)
    args = parser.parse_args()
    torch.manual_seed(DEFAULT_TRAIN_SEED)
    rng = np.random.default_rng(DEFAULT_TRAIN_SEED)
    with np.load(SOURCE) as data:
        split = data['split'].astype(str)
        test = np.flatnonzero(split == 'test')
        obs = state(data,'history')
        future_xyz = data['future_xyz_m']
        future_t = data['future_t_s']
        history_t = data['history_t_s']
        if args.mode == 'baseline':
            prediction = (
                obs[test, -1:, :HORIZONTAL_COMPONENTS]
                + obs[test, -1:, HORIZONTAL_VELOCITY_START:HORIZONTAL_VELOCITY_STOP] * future_t[test, :, None]
            )
            d = np.linalg.norm(prediction - future_xyz[test,:,:HORIZONTAL_COMPONENTS], axis=-1)
            save_json('constant_velocity.json',dict(windows=len(test),average_displacement_m=float(d.mean()),final_displacement_m=float(d[:,-1].mean()),dates=sorted(set(data['source_utc_date'][test].astype(str))),source_sha256=hashlib.file_digest(SOURCE.open('rb'),'sha256').hexdigest(),scope='Independent native-time May Bay Area archive'))
            return
        future = state(data,'future')
        elapsed = torch.from_numpy((np.concatenate((history_t,future_t),1)-history_t[:,:1]).astype('f'))
        train = np.flatnonzero(split == 'train')
        val = np.flatnonzero(np.isin(split,['val','validation']))
        # Fit one mean and deviation per state component across development windows and report times.
        centers = np.concatenate((obs[train],future[train]),1)
        mean = centers.mean((0,1),dtype=np.float64).astype('f')
        scale = centers.std((0,1),dtype=np.float64).astype('f')
        del centers
        assert np.isfinite(mean).all() and np.all(scale > 0)
        observed = torch.from_numpy((obs-mean)/scale)
        target = torch.from_numpy((future-mean)/scale)
        del obs,future
    model = FlowTiny().to(args.device)
    ema = copy.deepcopy(model).eval()
    optimizer = torch.optim.AdamW(model.parameters(), lr=BASE_LEARNING_RATE, weight_decay=WEIGHT_DECAY)
    # A fixed validation fixture lets changes in loss reflect model changes.
    val_ids = np.random.default_rng(VALIDATION_SEED).choice(val, VALIDATION_WINDOWS, replace=False)
    def loss(ids, random):
        truth = target[ids].to(args.device)
        noise = torch.randn(truth.shape,generator=random).to(args.device)
        time = (FLOW_TIME_LOGIT_MEAN + torch.randn((len(ids),),generator=random)).sigmoid().to(args.device)
        noisy = torch.lerp(noise,truth,time[:,None,None])
        pred = model(observed[ids].to(args.device),noisy,elapsed[ids].to(args.device),time)
        return (pred-(truth-noise)).square().mean()
    random = torch.Generator().manual_seed(DEFAULT_TRAIN_SEED)
    for step in range(1,args.steps+1):
        model.train()
        optimizer.zero_grad()
        l=loss(rng.choice(train,args.batch,replace=False),random)
        l.backward()
        optimizer.param_groups[0]['lr']=BASE_LEARNING_RATE * min(1, step / WARMUP_STEPS)
        optimizer.step()
        with torch.no_grad():
            for p,q in zip(ema.parameters(),model.parameters()):
                p.lerp_(q,1 - EMA_DECAY)
        if step % VALIDATION_INTERVAL_STEPS == 0 or step == args.steps:
            model.eval()
            vg=torch.Generator().manual_seed(VALIDATION_SEED)
            with torch.no_grad():
                valid=np.mean([float(loss(ids,vg)) for ids in np.array_split(val_ids, VALIDATION_BATCHES)])
            tmp=OUT/'independent.tmp'
            torch.save(dict(weights=ema.state_dict(),mean=torch.from_numpy(mean),scale=torch.from_numpy(scale),step=step),tmp)
            tmp.replace(OUT/'independent.pt')
            save_json('training_status.json', dict(
                step=step, target=args.steps, validation_loss=float(valid), batch=args.batch, ema_decay=EMA_DECAY,
                parameters=sum(p.numel() for p in model.parameters()), warmup=WARMUP_STEPS, device=args.device,
            ))
            print(step,valid,flush=True)

if __name__ == '__main__':
    run()
