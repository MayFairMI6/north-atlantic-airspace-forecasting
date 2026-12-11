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


def embed(times):
    frequencies = torch.exp(torch.arange(64, device=times.device) * (-math.log(10000) / 64))
    phase = times[..., None] * frequencies
    return torch.cat((phase.sin(), phase.cos()), dim=-1)


class Block(nn.Module):
    def __init__(self):
        super().__init__()
        self.modulate = nn.Sequential(nn.SiLU(), nn.Linear(128, 512))
        self.norm = nn.LayerNorm(128, elementwise_affine=False)
        self.attn = nn.MultiheadAttention(128, 4, dropout=.1, batch_first=True)
        self.ff = nn.Sequential(nn.Linear(128, 512), nn.GELU(), nn.Dropout(.1), nn.Linear(512, 128))

    def forward(self, x, cond, mask):
        gain, bias, gain2, bias2 = self.modulate(cond).unsqueeze(1).chunk(4, -1)
        q = self.norm(x) * (1 + gain) + bias
        x = x + self.attn(q, q, q, attn_mask=mask, need_weights=False)[0]
        return x + self.ff(self.norm(x) * (1 + gain2) + bias2)


class FlowTiny(nn.Module):
    def __init__(self):
        super().__init__()
        self.project = nn.Linear(6, 128)
        self.date = nn.Sequential(nn.Linear(128, 128), nn.SiLU(), nn.Linear(128, 128))
        self.time = nn.Sequential(nn.Linear(128, 128), nn.SiLU(), nn.Linear(128, 128))
        self.blocks = nn.ModuleList(Block() for _ in range(5))
        self.head = nn.Sequential(nn.LayerNorm(128), nn.Linear(128, 6))
        mask = torch.zeros(86, 86, dtype=torch.bool)
        mask[:43, 43:] = True
        self.register_buffer('mask', mask)

    def forward(self, obs, future_noise, elapsed, time):
        x = self.project(torch.cat((obs, future_noise), 1)) + self.date(embed(elapsed))
        cond = self.time(embed(time * 1000))
        for block in self.blocks:
            x = block(x, cond, self.mask)
        return self.head(x[:, 43:])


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
    parser.add_argument('--steps', type=int, default=2000)
    parser.add_argument('--batch', type=int, default=32)
    parser.add_argument('--device', default='mps')
    parser.add_argument('--mode', choices=['baseline','train'], required=True)
    args = parser.parse_args()
    torch.manual_seed(42)
    rng = np.random.default_rng(42)
    with np.load(SOURCE) as data:
        split = data['split'].astype(str)
        test = np.flatnonzero(split == 'test')
        obs = state(data,'history')
        future_xyz = data['future_xyz_m']
        future_t = data['future_t_s']
        history_t = data['history_t_s']
        if args.mode == 'baseline':
            prediction = obs[test,-1:, :2] + obs[test,-1:,3:5] * future_t[test,:,None]
            d = np.linalg.norm(prediction - future_xyz[test,:,:2], axis=-1)
            save_json('constant_velocity.json',dict(windows=len(test),average_displacement_m=float(d.mean()),final_displacement_m=float(d[:,-1].mean()),dates=sorted(set(data['source_utc_date'][test].astype(str))),source_sha256=hashlib.file_digest(SOURCE.open('rb'),'sha256').hexdigest(),scope='Independent native-time May Bay Area archive'))
            return
        future = state(data,'future')
        elapsed = torch.from_numpy((np.concatenate((history_t,future_t),1)-history_t[:,:1]).astype('f'))
        train = np.flatnonzero(split == 'train')
        val = np.flatnonzero(np.isin(split,['val','validation']))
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
    optimizer = torch.optim.AdamW(model.parameters(), lr=.0001,weight_decay=.01)
    # A fixed validation fixture lets changes in loss reflect model changes.
    val_ids = np.random.default_rng(17).choice(val,256,replace=False)
    def loss(ids, random):
        truth = target[ids].to(args.device)
        noise = torch.randn(truth.shape,generator=random).to(args.device)
        time = (1+torch.randn((len(ids),),generator=random)).sigmoid().to(args.device)
        noisy = torch.lerp(noise,truth,time[:,None,None])
        pred = model(observed[ids].to(args.device),noisy,elapsed[ids].to(args.device),time)
        return (pred-(truth-noise)).square().mean()
    random = torch.Generator().manual_seed(42)
    ema_decay=.995
    for step in range(1,args.steps+1):
        model.train()
        optimizer.zero_grad()
        l=loss(rng.choice(train,args.batch,replace=False),random)
        l.backward()
        optimizer.param_groups[0]['lr']=.0001*min(1,step/100)
        optimizer.step()
        with torch.no_grad():
            for p,q in zip(ema.parameters(),model.parameters()):
                p.lerp_(q,1-ema_decay)
        if step%100==0 or step==args.steps:
            model.eval()
            vg=torch.Generator().manual_seed(17)
            with torch.no_grad():
                valid=np.mean([float(loss(ids,vg)) for ids in np.array_split(val_ids,8)])
            tmp=OUT/'independent.tmp'
            torch.save(dict(weights=ema.state_dict(),mean=torch.from_numpy(mean),scale=torch.from_numpy(scale),step=step),tmp)
            tmp.replace(OUT/'independent.pt')
            save_json('training_status.json',dict(step=step,target=args.steps,validation_loss=float(valid),batch=args.batch,ema_decay=ema_decay,parameters=sum(p.numel() for p in model.parameters()),warmup=100,device=args.device))
            print(step,valid,flush=True)

if __name__ == '__main__':
    run()
