"""SUBSTANTIVE: fit horizontal prediction regions and verify them on later airport dates."""

import argparse
import json
import math
from pathlib import Path

import numpy as np
import torch

from audit_jfk_occupancy import cell_metrics
from evaluate_occupancy_holdout import blocked_flights, cohort, load_models, train_reference
from fit_occupancy_spread import BASE, date_interval, generate, read_json
from forecast_jfk_3d import HORIZONS, PHASES, PRC, ROOT, digest

SPREAD = ROOT / 'outputs/forecast_pilot/occupancy_spread_v1'


def endpoint_errors(point, truth):
    return np.linalg.norm(point[..., :2] - truth[..., :2], axis=-1)


def fit_radius(error, target):
    # A finite split-conformal order statistic exists only if the rank fits
    # within the calibration sample. Never silently clip to its maximum.
    count = len(error)
    index = math.ceil((count + 1) * target) - 1
    if not 0 <= index < count:
        raise ValueError('Calibration sample cannot support the target coverage')
    return np.partition(error, index, axis=0)[index]


def fit_block(flow, velocity, truth, phase, target):
    errors = {'flow': endpoint_errors(flow, truth), 'cv': endpoint_errors(velocity, truth)}
    return {
        label: dict(
            flights=int((phase == label).sum()),
            radii_m={name: fit_radius(distance[phase == label], target).tolist()
                     for name, distance in errors.items()},
        )
        for label in PHASES if np.any(phase == label)
    }


def summarize(raw, velocity, truth, phase, dates, jfk_fit, heathrow_fit=None):
    points = {'flow': raw.mean(axis=1), 'cv': velocity}
    errors = {name: endpoint_errors(point, truth) for name, point in points.items()}
    result = {}
    for label in np.unique(phase):
        mask = phase == label
        day = dates[mask]
        maps = np.array([
            [cell_metrics(draws[:, step, :2], observed[step, :2], 100)
             for step in range(len(HORIZONS))]
            for draws, observed in zip(raw[mask], truth[mask])
        ])
        hits = {'raw_grid': maps[..., 1].astype(bool)}
        area = {'raw_grid': maps[..., 2]}
        fits = {'jfk': jfk_fit}
        if heathrow_fit is not None:
            fits['heathrow'] = heathrow_fit
        for prefix, fit in fits.items():
            for name, radius in fit[label]['radii_m'].items():
                key = f'{prefix}_{name}_disk'
                hits[key] = errors[name][mask] <= np.asarray(radius)
                area[key] = np.broadcast_to(np.pi * np.square(radius), hits[key].shape)
        by_method = {
            name: dict(
                coverage=values.mean(axis=0).tolist(),
                mean_area_m2=area[name].mean(axis=0).tolist(),
                endpoint_hits=int(values[:, -1].sum()),
                endpoint_coverage_by_date={str(date): float(values[day == date, -1].mean())
                                           for date in np.unique(day)},
            )
            for name, values in hits.items()
        }
        by_method['raw_grid']['cell_brier'] = maps[..., 0].mean(axis=0).tolist()
        result[str(label)] = dict(
            flights=int(mask.sum()), methods=by_method,
            horizontal_mean_error_m={name: values[mask].mean(axis=0).tolist()
                                     for name, values in errors.items()},
            jfk_disk_flow_minus_cv_coverage_30s=date_interval(
                hits['jfk_flow_disk'][:, -1].astype(float) - hits['jfk_cv_disk'][:, -1], day),
        )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--stage', required=True, choices=('fit', 'test'))
    args = parser.parse_args()
    torch.set_num_threads(2)
    protocol = args.out / 'protocol.json'
    plan = read_json(protocol)
    base = read_json(BASE / 'protocol.json')
    previous = read_json(BASE / 'results.json')
    if digest(BASE / 'protocol.json') != previous['protocol_sha256']:
        raise ValueError('Holdout baseline protocol changed')
    models, checkpoint_hashes = load_models()
    if checkpoint_hashes != previous['checkpoint_sha256']:
        raise ValueError('Baseline checkpoint provenance changed')
    recent = models['recent']
    validation_path = BASE / 'jfk_validation_inputs.npz'
    heathrow_path = BASE / 'heathrow_predictions.npz'
    provenance = dict(protocol_sha256=digest(protocol), recent_sha256=checkpoint_hashes['recent'],
                      jfk_calibration_sha256=digest(validation_path), heathrow_calibration_sha256=digest(heathrow_path))
    fit_path = args.out / 'fit.json'
    if args.stage == 'fit':
        with np.load(validation_path, allow_pickle=False) as data:
            if set(data['dates']) != set(base['jfk_validation_dates']):
                raise ValueError('Unexpected JFK calibration dates')
            paths, velocity, truth = generate(data, recent)
            jfk = fit_block(paths.mean(axis=1), velocity, truth, data['phase'], plan['target'])
        with np.load(heathrow_path, allow_pickle=False) as data:
            if set(data['dates']) != set(base['heathrow_test_dates']):
                raise ValueError('Unexpected Heathrow calibration dates')
            heathrow = fit_block(data['recent'].mean(axis=1), data['cv'], data['truth'],
                                data['phase'], plan['target'])
        fit_path.write_text(json.dumps(provenance | dict(jfk=jfk, heathrow=heathrow), indent=2) + '\n')
        return

    fits = read_json(fit_path)
    if any(fits[key] != value for key, value in provenance.items()):
        raise ValueError('Calibration data or protocol changed after the fit')
    earlier = read_json(SPREAD / 'protocol.json')['confirmation_dates']
    dates = plan['test_dates']
    if dates != sorted(set(dates)) or min(dates) <= max(earlier):
        raise ValueError('Test dates are not a later independent block')
    excluded = blocked_flights(dict(
        KJFK=[*base['previously_used_dates']['KJFK'], *base['jfk_validation_dates'], *base['jfk_test_dates'], *earlier],
        EGLL=[*base['previously_used_dates']['EGLL'], *base['heathrow_test_dates'], *earlier],
    ))
    for name in ('jfk_validation_inputs', 'jfk_predictions', 'heathrow_predictions'):
        with np.load(BASE / f'{name}.npz', allow_pickle=False) as data:
            excluded.update(data['ids'])
    train_reference(excluded)
    airports = {}
    for label, code, options in (
        ('jfk', 'KJFK', {}),
        ('heathrow', 'EGLL', {'reference': base['heathrow_reference_deg']}),
    ):
        data, coverage = cohort(dates, excluded, code, **options)
        excluded.update(data['ids'])
        raw, velocity, truth = generate(data, recent)
        phases = summarize(raw, velocity, truth, data['phase'], data['dates'],
                           fits['jfk'], fits['heathrow'] if label == 'heathrow' else None)
        airports[label] = dict(source_coverage=coverage, phases=phases)
        print(label, {phase: metrics['flights'] for phase, metrics in phases.items()}, flush=True)
    results = dict(fit_sha256=digest(fit_path), protocol_sha256=digest(protocol),
                   horizons_seconds=HORIZONS.tolist(),
                   sources={date: digest(PRC / f'{date}_columns.parquet') for date in dates},
                   airports=airports)
    (args.out / 'test_results.json').write_text(json.dumps(results, indent=2) + '\n')


if __name__ == '__main__':
    main()
