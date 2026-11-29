"""SUBSTANTIVE: fit and confirm a mean-preserving occupancy spread correction."""

import argparse
import json
from pathlib import Path

import numpy as np
import torch

from audit_jfk_occupancy import cell_metrics, occupancy_cells, path_energy
from evaluate_occupancy_holdout import blocked_flights, cohort, load_models, train_reference
from forecast_jfk_3d import HORIZONS, PHASES, PRC, ROOT, digest, prepare, sample_flow

BASE = ROOT / 'outputs/forecast_pilot/occupancy_holdout_v1'
METRICS = ('brier', 'coverage', 'area_m2')


def read_json(path):
    return json.loads(path.read_text())


def path_energies(paths, truth):
    return np.array([path_energy(ensemble[..., :2], observed[..., :2])
                     for ensemble, observed in zip(paths, truth)])


def scale_spread(paths, scale):
    if scale == 1:
        return paths
    # One multiplier per flight phase applies to all east/north deviations
    # from the corresponding time's mean; no altitude is changed.
    widened = paths.copy()
    horizontal = paths[..., :2]
    centre = horizontal.mean(axis=1, keepdims=True)
    widened[..., :2] = centre + scale * (horizontal - centre)
    np.testing.assert_allclose(widened.mean(axis=1), paths.mean(axis=1), rtol=0, atol=1e-8)
    np.testing.assert_array_equal(widened[..., 2], paths[..., 2])
    return widened


def fit(paths, truth, phase, candidates):
    fits = {}
    for label in PHASES:
        mask = phase == label
        source, observed = paths[mask], truth[mask]
        if not len(source):
            raise ValueError(f'Missing calibration phase: {label}')
        scores = {str(scale): float(path_energies(scale_spread(source, scale), observed).mean())
                  for scale in candidates}
        selected = min(candidates, key=lambda scale: (scores[str(scale)], scale))
        fits[label] = dict(flights=int(mask.sum()), scale=selected, validation_energy_m=scores)
    return fits


def metric_array(paths, truth, width):
    return np.array([
        [cell_metrics(draws[:, step, :2], observed[step, :2], width) for step in range(len(HORIZONS))]
        for draws, observed in zip(paths, truth)
    ])


def endpoint_cell_diagnostics(paths, truth, width):
    """Explain Brier changes and how many draw ties enter the endpoint region."""
    observed_probability, concentration, region_mass = [], [], []
    for draws, observed in zip(paths[:, :, -1, :2], truth[:, -1, :2]):
        cells, counts = occupancy_cells(draws, width)
        probabilities = counts / len(draws)
        hit = np.all(cells == np.floor(observed / width + 0.5), axis=1)
        ranked = np.sort(counts)[::-1]
        bound = ranked[np.searchsorted(np.cumsum(ranked), 0.8 * len(draws))]
        observed_probability.append(probabilities[hit].sum())
        concentration.append(np.square(probabilities).sum())
        region_mass.append(probabilities[counts >= bound].sum())
    return dict(
        mean_observed_cell_probability=float(np.mean(observed_probability)),
        mean_probability_concentration=float(np.mean(concentration)),
        mean_region_mass=float(np.mean(region_mass)),
        fraction_regions_including_all_draws=float(np.isclose(region_mass, 1).mean()),
    )


def date_interval(values, dates):
    """Paired descriptive interval from resampling whole source dates."""
    _, group = np.unique(dates, return_inverse=True)
    counts = np.bincount(group)
    sums = np.bincount(group, weights=values)
    sample = np.random.default_rng(41).integers(len(counts), size=(4000, len(counts)))
    intervals = np.quantile(sums[sample].sum(axis=1) / counts[sample].sum(axis=1), [.025, .975])
    return dict(mean=float(values.mean()), date_bootstrap95=intervals.tolist())


def summarize(raw, residual, cv, truth, phase, dates, fits, plan):
    rows = {}
    for label in np.unique(phase):
        mask = phase == label
        original, observed, date = raw[mask], truth[mask], dates[mask]
        adjusted = scale_spread(original, fits[label]['scale'])
        forecasts = dict(raw=original, spread=adjusted, cv_residual=residual[mask])
        energy = {key: path_energies(paths, observed) for key, paths in forecasts.items()}
        point = {key: np.linalg.norm(paths.mean(axis=1) - observed, axis=-1)
                 for key, paths in forecasts.items()}
        point['constant_velocity'] = np.linalg.norm(cv[mask] - observed, axis=-1)
        grids = {}
        for width in plan['grids_m']:
            maps = {key: metric_array(paths, observed, width) for key, paths in forecasts.items()}
            grids[str(width)] = dict(
                pooled={key: {str(int(seconds)): dict(zip(METRICS, row.tolist()))
                              for seconds, row in zip(HORIZONS, values.mean(axis=0))}
                        for key, values in maps.items()},
                endpoint_diagnostics={key: endpoint_cell_diagnostics(paths, observed, width)
                                      for key, paths in forecasts.items()},
                endpoint_by_date={str(day): {key: dict(zip(METRICS, values[date == day, -1].mean(axis=0).tolist()))
                                            for key, values in maps.items()} for day in np.unique(date)},
                spread_minus_raw_30s={
                    key: date_interval(maps['spread'][:, -1, i] - maps['raw'][:, -1, i], date)
                    for i, key in enumerate(METRICS)
                },
            )
        rows[str(label)] = dict(
            flights=int(mask.sum()), date_count=len(np.unique(date)), scale=fits[label]['scale'],
            horizontal_path_energy_m={key: float(arr.mean()) for key, arr in energy.items()},
            delta_energy_m=date_interval(energy['spread'] - energy['raw'], date),
            point_errors_3d_m={key: dict(ade=float(arr.mean()), fde=float(arr[:, -1].mean()))
                               for key, arr in point.items()},
            grids=grids,
        )
    return rows


def generate(data, recent):
    condition, _, cv, truth = prepare(data['windows'])
    return sample_flow(recent, condition, cv), cv, truth


def compare_saved(path, fits, plan):
    with np.load(path, allow_pickle=False) as data:
        return summarize(data['recent'], data['cv_residual'], data['cv'], data['truth'],
                         data['phase'], data['dates'], fits, plan)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    parser.add_argument('--stage', required=True, choices=('fit', 'confirm'))
    args = parser.parse_args()
    torch.set_num_threads(2)
    protocol = args.out / 'protocol.json'
    plan = read_json(protocol)
    base_protocol = read_json(BASE / 'protocol.json')
    base_results = read_json(BASE / 'results.json')
    if digest(BASE / 'protocol.json') != base_results['protocol_sha256']:
        raise ValueError('Baseline protocol changed')
    models, model_hashes = load_models()
    if model_hashes != base_results['checkpoint_sha256']:
        raise ValueError('Baseline checkpoint provenance changed')
    recent = models[plan['policy']]
    fit_path = args.out / 'fit.json'
    validation_path = BASE / 'jfk_validation_inputs.npz'
    provenance = dict(protocol_sha256=digest(protocol), validation_sha256=digest(validation_path),
                      checkpoint_sha256=model_hashes[plan['policy']])
    if args.stage == 'fit':
        with np.load(validation_path, allow_pickle=False) as validation:
            if set(validation['dates']) != set(base_protocol['jfk_validation_dates']):
                raise ValueError('Unexpected validation source dates')
            paths, _, truth = generate(validation, recent)
            fits = fit(paths, truth, validation['phase'], plan['scale_candidates'])
        fit_path.write_text(json.dumps(provenance | dict(fits=fits), indent=2) + '\n')
        print(json.dumps(fits, indent=2), flush=True)
        diagnostic = {airport: compare_saved(BASE / f'{airport}_predictions.npz', fits, plan)
                      for airport in ('jfk', 'heathrow')}
        (args.out / 'inspected_dates_results.json').write_text(json.dumps(diagnostic, indent=2) + '\n')
        return

    saved_fit = read_json(fit_path)
    if any(saved_fit[key] != value for key, value in provenance.items()):
        raise ValueError('Calibration inputs changed after the fit')
    dates = plan['confirmation_dates']
    if dates != sorted(set(dates)) or min(dates) <= max(base_protocol['heathrow_test_dates']):
        raise ValueError('Confirmation dates must be later and unique')
    blocks = dict(
        KJFK=[*base_protocol['previously_used_dates']['KJFK'], *base_protocol['jfk_validation_dates'],
              *base_protocol['jfk_test_dates']],
        EGLL=[*base_protocol['previously_used_dates']['EGLL'], *base_protocol['heathrow_test_dates']],
    )
    excluded = blocked_flights(blocks)
    for name in ('jfk_validation_inputs', 'jfk_predictions', 'heathrow_predictions'):
        with np.load(BASE / f'{name}.npz', allow_pickle=False) as data:
            excluded.update(data['ids'])
    residuals = train_reference(excluded)
    results = {}
    for label, airport, options in (
        ('jfk', 'KJFK', {}),
        ('heathrow', 'EGLL', {'reference': base_protocol['heathrow_reference_deg']}),
    ):
        data, coverage = cohort(dates, excluded, airport, **options)
        excluded.update(data['ids'])
        paths, cv, truth = generate(data, recent)
        residual = cv[:, None] + np.stack([residuals[phase] for phase in data['phase']])
        results[label] = dict(
            source_coverage=coverage,
            phases=summarize(paths, residual, cv, truth, data['phase'], data['dates'], saved_fit['fits'], plan),
        )
        print(label, len(data['ids']), flush=True)
    (args.out / 'confirmation_results.json').write_text(json.dumps(
        dict(fit_sha256=digest(fit_path), protocol_sha256=digest(protocol),
             sources={day: digest(PRC / f'{day}_columns.parquet') for day in dates}, airports=results),
        indent=2,
    ) + '\n')


if __name__ == '__main__':
    main()
