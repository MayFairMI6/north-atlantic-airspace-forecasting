"""SUBSTANTIVE: combine frozen JFK flow with kinematic altitude and replay on fresh dates."""

import argparse
import json
from pathlib import Path

import numpy as np
import torch
from torch import nn

from forecast_jfk_3d import (
    PHASES, PRC, PRC_DAYS, ROOT, SCALE_M, arrays, build_prc, cv_fit, digest, make_model,
    prepare, sample_flow, score,
)

ORIGINAL = ROOT / 'outputs/forecast_pilot/jfk_3d_v1'
BASELINES = ('cv', 'cv_z_fit', 'full_flow')


def hybrid(flow, altitude):
    # Preserve the identical horizontal point predictions and replace only z.
    result = flow.copy()
    result[..., 2] = altitude[..., 2]
    return result


def predict(records, model):
    windows, phase, track, cutoff, origin = arrays(records)
    condition, _, cv, truth = prepare(windows)
    flow = sample_flow(model, condition, cv)
    return dict(history=windows[:, :12], phase=phase, track=track, cutoff=cutoff,
                origin_m=origin, cv=cv, cv_z_fit=hybrid(cv, cv_fit(windows[:, :12])),
                truth=truth, samples=flow)


def predictions(bundle):
    return dict(cv=bundle['cv'], cv_z_fit=bundle['cv_z_fit'], full_flow=bundle['samples'].mean(axis=1))


def validate_route(validation):
    candidates = predictions(validation)
    scores = {}
    for phase in PHASES:
        subset = validation['phase'] == phase
        truth = validation['truth'][subset, :, 2]
        scores[phase] = {name: float(np.abs(value[subset, :, 2] - truth).mean())
                         for name, value in candidates.items()}
    return {phase: min(losses, key=losses.get) for phase, losses in scores.items()}, scores


def evaluate(bundle, dates, route, extra=None):
    forecast = predictions(bundle)
    forecast['hybrid'] = hybrid(forecast['full_flow'], forecast['cv_z_fit'])
    forecast['hybrid_two_point'] = hybrid(forecast['full_flow'], forecast['cv'])
    routed = forecast['full_flow'].copy()
    for phase, method in route.items():
        subset = bundle['phase'] == phase
        routed[subset, :, 2] = forecast[method][subset, :, 2]
    forecast['hybrid_validation_route'] = routed
    if extra is not None:
        forecast['dedicated_horizontal_hybrid'] = extra
    pairs = [(name, baseline) for name in forecast if name not in BASELINES
             for baseline in BASELINES]
    if extra is not None:
        pairs.append(('dedicated_horizontal_hybrid', 'hybrid'))

    truth, phase, track = (bundle[key] for key in ('truth', 'phase', 'track'))
    aggregate = score(truth, phase, track, pairs=pairs, **forecast)
    by_day = {}
    for day in np.unique(dates):
        subset = dates == day
        by_day[day] = score(truth[subset], phase[subset], track[subset], pairs=[],
                            **{name: value[subset] for name, value in forecast.items()})
    horizons = {}
    for seconds in (5, 15, 30):
        step = slice(seconds // 5 - 1, seconds // 5)
        horizons[str(seconds)] = score(truth[:, step], phase, track, pairs=[],
                                       **{name: value[:, step] for name, value in forecast.items()})
    return dict(aggregate=aggregate, by_date=by_day, by_horizon=horizons), forecast


def horizontal_model(data, out):
    """Train a 12-component flow field while retaining the full observed conditioning."""
    torch.manual_seed(17)
    # The capacity stays close to the original and the budget stays identical.
    model = nn.Sequential(nn.Linear(37, 128), nn.SiLU(), nn.Linear(128, 128), nn.SiLU(), nn.Linear(128, 12))
    optimizer = torch.optim.AdamW(model.parameters(), lr=0.001)

    def tensors(split):
        condition, residual, _, _ = prepare(arrays(data[split])[0])
        horizontal = residual.reshape(-1, 6, 3)[..., :2].reshape(-1, 12)
        return torch.as_tensor(condition), torch.as_tensor(horizontal, dtype=torch.float32)

    def loss(condition, target, noise, time):
        velocity = model(torch.cat((torch.lerp(noise, target, time), condition, time), dim=1))
        return (velocity - (target - noise)).square().mean()

    train_x, train_y = tensors('train')
    val_x, val_y = tensors('validation')
    rng = torch.Generator().manual_seed(29)
    val_noise = torch.randn(val_y.shape, generator=rng)
    val_time = torch.rand((len(val_y), 1), generator=rng)
    best_loss = float('inf')
    trace = []
    for step in range(1, 1501):
        ids = torch.randint(len(train_y), (min(128, len(train_y)),))
        target = train_y[ids]
        optimizer.zero_grad()
        loss(train_x[ids], target, torch.randn_like(target), torch.rand((len(ids), 1))).backward()
        nn.utils.clip_grad_norm_(model.parameters(), 1)
        optimizer.step()
        if step % 100 == 0:
            with torch.no_grad():
                value = float(loss(val_x, val_y, val_noise, val_time))
            trace.append(dict(step=step, loss=value))
            if value < best_loss:
                best_loss, best_step = value, step
                torch.save(model.state_dict(), out / 'horizontal_model.pt')
    model.load_state_dict(torch.load(out / 'horizontal_model.pt', weights_only=True))
    return model, dict(best_step=best_step, trace=trace, parameters=sum(p.numel() for p in model.parameters()))


def predict_horizontal(model, records, bundle):
    condition, _, _, _ = prepare(arrays(records)[0])
    rng = torch.Generator().manual_seed(41)
    means = []
    model.eval()
    with torch.no_grad():
        for start in range(0, len(condition), 64):
            batch = torch.as_tensor(condition[start:start + 64]).repeat_interleave(20, dim=0)
            residual = torch.randn((len(batch), 12), generator=rng)
            for step in range(20):
                time = torch.full((len(batch), 1), step / 20)
                residual += model(torch.cat((residual, batch, time), dim=1)) / 20
            means.append((residual.numpy().reshape(-1, 20, 6, 2) * SCALE_M).mean(axis=1))
    result = bundle['cv_z_fit'].copy()
    result[..., :2] += np.concatenate(means)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    out = args.out
    protocol = json.loads((out / 'protocol.json').read_text())
    coverage = json.loads((ORIGINAL / 'coverage.json').read_text())
    assert digest(PRC / 'flight_list.csv') == coverage['flight_list_sha256']
    source_days = {}
    data, rebuilt = build_prc([PRC / f'{day}_columns.parquet' for day in PRC_DAYS], source_days=source_days)
    assert rebuilt == coverage['sources']
    checkpoint = ORIGINAL / 'model.pt'
    torch.set_num_threads(2)
    model = make_model(nn)
    model.load_state_dict(torch.load(checkpoint, weights_only=True))
    original = predict(data['test'], model)
    with np.load(ORIGINAL / 'test_predictions.npz') as saved:
        for key, value in original.items():
            np.testing.assert_array_equal(value, saved[key], err_msg=key)

    route, validation_scores = validate_route(predict(data['validation'], model))
    dates = tuple(protocol['fresh_dates'])
    if min(dates) <= max(PRC_DAYS):
        raise ValueError('Fresh dates must follow all original dates')
    original_flights = {row[2] for split in data.values() for row in split}
    fresh, fresh_coverage = build_prc([PRC / f'{day}_columns.parquet' for day in dates],
                                      excluded_flights=original_flights, test_only=True, source_days=source_days)
    fresh_records = fresh['test']
    fresh_ids = {row[2] for row in fresh_records}
    assert len(fresh_ids) == len(fresh_records) and not fresh_ids & original_flights
    bundles = {'original': original, 'fresh': predict(fresh_records, model)}
    records = {'original': data['test'], 'fresh': fresh_records}
    results = {}
    forecasts = {}
    cohort_dates = {key: np.array([source_days[flight] for flight in bundle['track']])
                    for key, bundle in bundles.items()}
    for key, bundle in bundles.items():
        results[key], forecasts[key] = evaluate(bundle, cohort_dates[key], route)

    dedicated = None
    fresh_scores = results['fresh']['aggregate']
    if any(fresh_scores[p]['errors_m']['hybrid']['three_d']['ade']
           < fresh_scores[p]['errors_m']['full_flow']['three_d']['ade'] for p in PHASES):
        horizontal, dedicated = horizontal_model(data, out)
        for key, bundle in bundles.items():
            extra = predict_horizontal(horizontal, records[key], bundle)
            results[key], forecasts[key] = evaluate(bundle, cohort_dates[key], route, extra)

    for key, bundle in bundles.items():
        np.savez_compressed(out / f'{key}_predictions.npz', truth=bundle['truth'], phase=bundle['phase'],
                            track=bundle['track'], cutoff=bundle['cutoff'], source_day=cohort_dates[key], **forecasts[key])
    result = dict(checkpoint_sha256=digest(checkpoint), protocol_sha256=digest(out / 'protocol.json'),
                  validation_vertical_ade_m=validation_scores, frozen_route=route,
                  fresh_coverage=fresh_coverage, dedicated_horizontal=dedicated, cohorts=results)
    (out / 'results.json').write_text(json.dumps(result, indent=2) + '\n')


if __name__ == '__main__':
    main()
