"""SUBSTANTIVE: matched JFK corridor forecasts, validation disks, and held-out scoring."""

import argparse
from dataclasses import dataclass
import hashlib
import json
import math
from pathlib import Path
import platform

import numpy as np
import torch
from torch import nn


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DIR = ROOT / 'outputs/forecast_pilot/jfk_corridor_twin_v1'
SPLITS = ('development', 'calibration', 'test')
HORIZONS = np.arange(5, 31, 5)
RETAINED_TIMES = np.arange(-25, 1, 5)
DETERMINISTIC = ('constant_velocity', 'along_corridor')
LEARNED = ('track_only_flow', 'corridor_flow')
METADATA = ('corridor', 'phase', 'track', 'date', 'cutoff')


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def read_json(path):
    return json.loads(path.read_text())


def write_json(path, value):
    # Readers see a complete receipt even if result writing is interrupted.
    temp = path.with_suffix('.json.tmp')
    temp.write_text(json.dumps(value, indent=2, allow_nan=False) + '\n')
    temp.replace(path)


def load_cohort(path):
    with np.load(path, allow_pickle=False) as archive:
        data = {key: archive[key] for key in ('history', 'truth', 'origin_m', *METADATA)}
    n = len(data['history'])
    shapes = dict(history=(n, 12, 3), truth=(n, 6, 3), origin_m=(n, 3))
    shapes.update({key: (n,) for key in METADATA})
    for key, expected in shapes.items():
        if data[key].shape != expected:
            raise ValueError(f'{path.name}: {key} shape {data[key].shape} differs from {expected}')
    for key in ('history', 'truth', 'origin_m', 'cutoff'):
        if not np.isfinite(data[key]).all():
            raise ValueError(f'{path.name}: invalid {key}')
    if not np.allclose(data['history'][:, -1], 0, rtol=0, atol=1e-4):
        raise ValueError(f'{path.name}: history must use the cutoff as its origin')
    keys = set(zip(data['date'], data['track'], data['cutoff']))
    if len(keys) != n:
        raise ValueError(f'{path.name}: duplicate flight cutoffs')
    return data


@dataclass(frozen=True)
class Corridor:
    starts: np.ndarray
    tangent: np.ndarray
    length: np.ndarray
    arc: np.ndarray

    @classmethod
    def from_centerline(cls, points):
        points = np.asarray(points, dtype=float)
        if points.ndim != 2 or points.shape[1] != 2 or not np.isfinite(points).all():
            raise ValueError('A corridor centerline must contain finite east/north pairs')
        differences = np.diff(points, axis=0)
        lengths = np.linalg.norm(differences, axis=1)
        keep = lengths > 1e-6
        if not keep.any():
            raise ValueError('A corridor centerline must have positive length')
        tangents = differences[keep] / lengths[keep, None]
        return cls(points[:-1][keep], tangents, lengths[keep], np.r_[0., lengths[keep].cumsum()])

    def project(self, points):
        # Evaluate all line segments in static development geometry. Return arc
        # length and local tangent at the closest point, using the segment order
        # to break exact ties. Points and distances are in horizontal metres.
        delta = points[:, None] - self.starts
        local = np.clip(np.einsum('nsc,sc->ns', delta, self.tangent), 0, self.length)
        offset = delta - local[..., None] * self.tangent
        segment = np.square(offset).sum(axis=-1).argmin(axis=1)
        row = np.arange(len(points))
        return self.arc[segment] + local[row, segment], offset[row, segment], self.tangent[segment]

    def at(self, distance):
        # Extrapolate along the edge tangent outside the represented route so
        # the deterministic baseline can keep moving past the end of coverage.
        segment = np.searchsorted(self.arc[1:-1], distance, side='right')
        return self.starts[segment] + (distance - self.arc[segment])[..., None] * self.tangent[segment]


def cross_2d(left, right):
    return left[..., 0] * right[..., 1] - left[..., 1] * right[..., 0]


def prepare(data, corridors, scale):
    # Both flows use the same six recent states, flown at fixed 5 s spacing.
    # Reconstruction and features use only their prefix and static geometry.
    history = data['history'][:, -6:]
    origin = data['origin_m']
    n = len(history)
    position = history[:, -1]
    step = position - history[:, -2]
    cv = position[:, None] + step[:, None] * (HORIZONS / 5)[None, :, None]
    along = cv.copy()
    features = np.empty((n, 3), dtype=np.float32)
    for name in np.unique(data['corridor']):
        keep = data['corridor'] == name
        route = corridors[name]
        last = origin[keep, :2] + position[keep, :2]
        previous = origin[keep, :2] + history[keep, -2, :2]
        s_last, offset, tangent = route.project(last)
        s_previous, _, _ = route.project(previous)
        # Use signed arc-length change over the preceding 5 s, then anchor
        # the displacement at the last measured horizontal position.
        s_future = s_last[:, None] + (s_last - s_previous)[:, None] * (HORIZONS / 5)
        along[keep, :, :2] = position[keep, None, :2] + route.at(s_future) - route.at(s_last)[:, None]
        observed_step = step[keep, :2]
        relative_heading = np.arctan2(
            cross_2d(tangent, observed_step), np.einsum('nc,nc->n', tangent, observed_step)
        )
        features[keep] = np.column_stack((
            s_last / route.arc[-1], cross_2d(tangent, offset) / scale, relative_heading / np.pi
        ))
    time = np.broadcast_to(RETAINED_TIMES[None, :, None] / 60, (n, 6, 1))
    base = np.concatenate((history / scale, time), axis=-1).reshape(n, 24)
    context = {
        'track_only_flow': np.concatenate((base, np.zeros_like(features)), axis=1).astype(np.float32),
        'corridor_flow': np.concatenate((base, features), axis=1).astype(np.float32),
    }
    return dict(history=history, reference=cv, along=along, contexts=context)


def model_for(seed, protocol):
    torch.manual_seed(seed)
    width = protocol['width']
    # 18 current flow coordinates + 24 history values + 3 context slots + flow time.
    return nn.Sequential(
        nn.Linear(46, width), nn.SiLU(), nn.Linear(width, width), nn.SiLU(), nn.Linear(width, 18)
    )


def fit(model, contexts, data, reference, keep, seed, protocol):
    context = torch.as_tensor(contexts[keep], dtype=torch.float32)
    target = torch.as_tensor((data['truth'][keep] - reference[keep]) / protocol['position_scale_m'],
                             dtype=torch.float32).reshape(-1, 18)
    if not len(target):
        raise ValueError('An empty development split cannot fit a forecast')
    rng = torch.Generator().manual_seed(seed)
    optimizer = torch.optim.AdamW(model.parameters(), lr=protocol['learning_rate'])
    for _ in range(protocol['updates']):
        rows = torch.randint(len(target), (protocol['batch_size'],), generator=rng)
        labels = target[rows]
        noise = torch.randn(labels.shape, generator=rng)
        time = torch.rand((len(rows), 1), generator=rng)
        # The supervised flow derivative is for the straight standard-Gaussian
        # to observed future-residual interpolation. No calibration labels enter.
        current = torch.lerp(noise, labels, time)
        velocity = model(torch.cat((current, context[rows], time), dim=1))
        loss = (velocity - (labels - noise)).square().mean()
        optimizer.zero_grad()
        loss.backward()
        nn.utils.clip_grad_norm_(model.parameters(), protocol['gradient_clip'])
        optimizer.step()
    final_loss = float(loss.detach())
    if not math.isfinite(final_loss):
        raise ValueError(f'Non-finite training loss for seed {seed}')
    return dict(final_batch_mse=final_loss, parameters=sum(p.numel() for p in model.parameters()))


@torch.no_grad()
def generate(model, context, reference, protocol):
    model.eval()
    rng = torch.Generator().manual_seed(protocol['sampler_seed'])
    draws = protocol['draws']
    steps = protocol['euler_steps']
    noise = torch.randn((len(reference), draws, 18), generator=rng)
    outputs = []
    for start in range(0, len(noise), 64):
        context_batch = torch.as_tensor(context[start:start + 64]).repeat_interleave(draws, dim=0)
        current = noise[start:start + 64].reshape(-1, 18).clone()
        for step in range(steps):
            time = torch.full((len(current), 1), step / steps)
            current += model(torch.cat((current, context_batch, time), dim=1)) / steps
        outputs.append(current.numpy().reshape(-1, draws, 6, 3))
    residuals = np.concatenate(outputs) * protocol['position_scale_m']
    paths = (residuals + reference[:, None]).astype(np.float32)
    if not np.isfinite(paths).all():
        raise ValueError('Non-finite generated path')
    return paths


def path_energy(paths, truth):
    # Score the distribution of a complete horizontal trajectory, using the
    # 12-coordinate Euclidean norm. Include diagonal pairs for the empirical
    # distribution, matching the original benchmark's energy definition.
    flat = paths[..., :2].reshape(len(paths), paths.shape[1], 12).astype(np.float64)
    target = truth[..., :2].reshape(len(paths), 1, 12)
    distance = np.linalg.norm(flat - target, axis=-1).mean(axis=1)
    if paths.shape[1] == 1:
        return distance
    squared_norm = np.square(flat).sum(axis=-1)
    dot = flat @ flat.transpose(0, 2, 1)
    squared_pair = squared_norm[:, :, None] + squared_norm[:, None, :] - 2 * dot
    diagonal = np.arange(paths.shape[1])
    squared_pair[:, diagonal, diagonal] = 0
    return distance - 0.5 * np.sqrt(np.maximum(squared_pair, 0)).mean(axis=(1, 2))


def summarize(paths, truth, calibration, calibration_truth, level):
    center = paths[..., :2].mean(axis=1, dtype=np.float64)
    cal_center = calibration[..., :2].mean(axis=1, dtype=np.float64)
    cal_errors = np.linalg.norm(cal_center - calibration_truth[..., :2], axis=-1)
    rank = math.ceil((len(cal_errors) + 1) * level)
    if not 1 <= rank <= len(cal_errors):
        raise ValueError(f'{len(cal_errors)} calibration flights cannot give finite {level:.0%} disks')
    radii = np.partition(cal_errors, rank - 1, axis=0)[rank - 1]
    errors = np.linalg.norm(center - truth[..., :2], axis=-1)
    return dict(
        ade_m=errors.mean(axis=1), fde_m=errors[:, -1], path_energy_m=path_energy(paths, truth),
        displacement_m=errors, inside_disk=errors <= radii,
        radius_m=radii, disk_area_m2=np.pi * radii ** 2, calibration_rank=rank,
    )


def average_metrics(values, keep):
    result = {key: float(values[key][keep].mean()) for key in ('ade_m', 'fde_m', 'path_energy_m')}
    result['by_horizon'] = {
        str(int(horizon)): dict(
            displacement_m=float(values['displacement_m'][keep, i].mean()),
            coverage=float(values['inside_disk'][keep, i].mean()),
            radius_m=float(values['radius_m'][i]), disk_area_m2=float(values['disk_area_m2'][i]),
        ) for i, horizon in enumerate(HORIZONS)
    }
    return result


def mean_receipts(records):
    def aggregate(items):
        first = items[0]
        if isinstance(first, dict):
            return {key: aggregate([item[key] for item in items]) for key in first}
        return float(np.mean(items))

    return aggregate(list(records))


def score_run(predictions, calibration, data, cal_truth, protocol):
    truth, corridor = data['truth'], data['corridor']
    groups = sorted(np.unique(corridor))
    output = {}
    for arm, test_predictions in predictions.items():
        seeds = ('deterministic',) if arm in DETERMINISTIC else map(str, protocol['training_seeds'])
        seed_results = {}
        for seed, paths, cal_paths in zip(seeds, test_predictions, calibration[arm], strict=True):
            values = summarize(paths, truth, cal_paths, cal_truth, protocol['disk_level'])
            per_corridor = {name: average_metrics(values, corridor == name) for name in groups}
            seed_results[seed] = dict(
                calibration_rank=values['calibration_rank'],
                per_corridor=per_corridor, equal_corridor=mean_receipts(per_corridor.values()),
            )
        aggregated = mean_receipts(
            {key: value for key, value in receipt.items() if key != 'calibration_rank'}
            for receipt in seed_results.values()
        )
        output[arm] = dict(**aggregated, per_seed=seed_results)
    return output


def run_fold(name, train_keep, cal_keep, test_keep, data, prepared, protocol, out):
    blocks = {'calibration': cal_keep, 'test': test_keep}
    forecasts = {}
    for split, keep in blocks.items():
        block = prepared[split]
        forecasts[split] = {
            'constant_velocity': block['reference'][None, keep, None],
            'along_corridor': block['along'][None, keep, None],
        }
    fits = {}
    for arm in LEARNED:
        fits[arm] = {}
        draws = {split: [] for split in blocks}
        for seed in protocol['training_seeds']:
            model = model_for(seed, protocol)
            settings = fit(model, prepared['development']['contexts'][arm], data['development'],
                           prepared['development']['reference'], train_keep, seed, protocol)
            fits[arm][str(seed)] = settings
            for split, keep in blocks.items():
                block = prepared[split]
                draws[split].append(generate(model, block['contexts'][arm][keep],
                                             block['reference'][keep], protocol))
            print(name, arm, seed, settings, flush=True)
        for split in blocks:
            forecasts[split][arm] = np.stack(draws[split])

    test = {key: value[test_keep] for key, value in data['test'].items()}
    scores = score_run(forecasts['test'], forecasts['calibration'], test,
                       data['calibration']['truth'][cal_keep], protocol)
    path = out / ('test_forecasts.npz' if name == 'pooled' else f'test_forecasts_loo_{name}.npz')
    temp = path.with_suffix('.tmp.npz')
    radii = {
        f'{arm}_disk_radius_m': np.array([
            [seed['equal_corridor']['by_horizon'][str(horizon)]['radius_m'] for horizon in HORIZONS]
            for seed in result['per_seed'].values()
        ])
        for arm, result in scores.items()
    }
    np.savez_compressed(
        temp, **{key: test[key] for key in (*METADATA, 'truth', 'origin_m')},
        history=prepared['test']['history'][test_keep],
        horizons_s=HORIZONS, history_times_s=RETAINED_TIMES,
        training_seeds=protocol['training_seeds'],
        **forecasts['test'],
        **radii,
    )
    temp.replace(path)
    masks = dict(development=train_keep, calibration=cal_keep, test=test_keep)
    counts = {
        split: dict(total=int(keep.sum()), per_corridor={
            str(key): int((data[split]['corridor'][keep] == key).sum())
            for key in np.unique(data[split]['corridor'][keep])
        })
        for split, keep in masks.items()
    }
    return dict(counts=counts, fits=fits, scores=scores,
                predictions=dict(path=path.name, sha256=digest(path)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cohort', type=Path, default=DEFAULT_DIR)
    parser.add_argument('--out', type=Path, default=DEFAULT_DIR)
    parser.add_argument('--protocol', type=Path, default=DEFAULT_DIR / 'forecast_protocol.json')
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    protocol = read_json(args.protocol)
    if protocol['forecast_horizons_s'] != HORIZONS.tolist() or protocol['retained_timestamps_s'] != RETAINED_TIMES.tolist():
        raise ValueError('Protocol timing does not match the frozen cohort windows')
    torch.set_num_threads(protocol['cpu_threads'])
    torch.use_deterministic_algorithms(True)
    inputs = {split: args.cohort / f'{split}.npz' for split in SPLITS}
    geometry_path = args.cohort / 'corridor_geometry.json'
    manifest_path = args.cohort / 'cohort_manifest.json'
    manifest = read_json(manifest_path)
    if manifest['stage'] != 'test':
        raise ValueError('Forecasting requires the final frozen test manifest')
    hashes = {path.name: digest(path) for path in (*inputs.values(), geometry_path, manifest_path)}
    if hashes[geometry_path.name] != manifest['geometry_sha256']:
        raise ValueError('Corridor geometry differs from the frozen manifest')
    for split, path in inputs.items():
        if hashes[path.name] != manifest['splits'][split]['sha256']:
            raise ValueError(f'{path.name} differs from the frozen manifest')
    retained = {item['id'] for item in manifest['corridors'] if item['retained']}
    geometry = read_json(geometry_path)
    corridors = {item['id']: Corridor.from_centerline(item['centerline_m'])
                 for item in geometry['corridors'] if item['id'] in retained}
    if not retained:
        raise ValueError('No qualifying corridors in the frozen cohort')
    if set(corridors) != retained:
        raise ValueError('At least one retained corridor has no frozen centerline')
    data = {}
    days = set()
    flights = set()
    for split, path in inputs.items():
        block = load_cohort(path)
        summary = manifest['splits'][split]
        dates = set(summary['dates'])
        if not set(block['date']) <= dates:
            raise ValueError(f'{split} includes a source date outside the manifest')
        if days.intersection(dates):
            raise ValueError(f'{split} shares a source date with another partition')
        days.update(dates)
        if len(set(block['track'])) != len(block['track']) or flights.intersection(block['track']):
            raise ValueError(f'{split} reuses a flight')
        flights.update(block['track'])
        for name in retained:
            count = int((block['corridor'] == name).sum())
            if count != summary['by_corridor'][name]['scoreable'] or not count:
                raise ValueError(f'{split} count for {name} differs from the retained manifest')
        keep = np.isin(block['corridor'], sorted(retained))
        data[split] = {key: value[keep] for key, value in block.items()}
    prepared = {split: prepare(block, corridors, protocol['position_scale_m']) for split, block in data.items()}
    results = dict(
        protocol=protocol,
        protocol_sha256=digest(args.protocol),
        source_sha256=hashes,
        runner_sha256=digest(Path(__file__)),
        runtime=dict(python=platform.python_version(), torch=torch.__version__, numpy=np.__version__,
                     platform=platform.platform()),
    )
    all_rows = {split: np.ones(len(data[split]['track']), dtype=bool) for split in SPLITS}
    results['pooled'] = run_fold('pooled', *[all_rows[split] for split in SPLITS],
                                 data, prepared, protocol, args.out)
    folds = {}
    if len(corridors) >= 3:
        for name in sorted(corridors):
            folds[name] = run_fold(
                name, data['development']['corridor'] != name,
                data['calibration']['corridor'] != name, data['test']['corridor'] == name,
                data, prepared, protocol, args.out,
            )
    results['leave_one_corridor_out'] = dict(
        folds=folds,
        status='completed' if folds else 'fewer than three corridors qualified',
        equal_held_out_corridor={
            arm: mean_receipts(fold['scores'][arm]['equal_corridor'] for fold in folds.values())
            for arm in (*DETERMINISTIC, *LEARNED)
        } if folds else None,
    )
    write_json(args.out / 'forecast_results.json', results)


if __name__ == '__main__':
    main()
