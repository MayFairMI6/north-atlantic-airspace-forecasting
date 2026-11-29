"""SUBSTANTIVE: export selected JFK corridor flights, paths and coverage for offline replay."""

import argparse
import json
from pathlib import Path

import numpy as np

from audit_jfk_occupancy import occupancy_cells
from forecast_jfk_3d import HISTORY, HORIZONS, prepare

INPUT_ARMS = {
    'track_only': 'track_only_flow', 'corridor_conditioned': 'corridor_flow',
    'cv': 'constant_velocity', 'corridor_baseline': 'along_corridor',
}


def sample_indices(velocity, truth, subset):
    """Use two CV-error quantiles so examples do not favor a learned arm."""
    error = np.linalg.norm(velocity[subset, -1, :2] - truth[subset, -1, :2], axis=-1)
    ranked = subset[np.argsort(error, kind='stable')]
    indexes = [ranked[(len(ranked) - 1) // 2], ranked[int(.9 * (len(ranked) - 1))]]
    return list(dict.fromkeys(indexes))


def forecast_arm(paths, radii, truth, indices):
    """Summarize test coverage separately from the illustrative flight."""
    if not len(indices):
        return dict(flights=0, horizons={})
    mean = paths[indices].mean(axis=1)
    error = np.linalg.norm(mean[..., :2] - truth[indices, :, :2], axis=-1)
    coverage = (error <= radii).mean(axis=0)
    return dict(
        flights=len(indices),
        horizons={str(int(time)): dict(coverage=float(covered), area_m2=float(np.pi * radius**2))
                  for time, covered, radius in zip(HORIZONS, coverage, radii, strict=True)},
    )


def case_forecasts(index, arm_data, arm_metrics, width):
    forecasts = {}
    for name, paths in arm_data.items():
        sample = paths[index]
        if len(sample) == 1:
            occupancy = [[] for _ in HORIZONS]
        else:
            occupancy = []
            for step in range(len(HORIZONS)):
                grid, counts = occupancy_cells(sample[:, step, :2], width)
                if counts.sum() != len(sample):
                    raise ValueError(f'Lost forecast mass in {name}')
                occupancy.append(np.column_stack((grid, counts)).tolist())
        forecasts[name] = dict(
            paths_m=sample.tolist(),
            kept_indices=list(range(6, 12)) if name in ('track_only', 'corridor_conditioned') else [10, 11],
            occupancy=occupancy, cohort_metrics=arm_metrics[name],
        )
    return forecasts


def load_forecasts(source, flights):
    path = source / 'test_forecasts.npz'
    if not path.exists():
        windows = np.concatenate((flights['history'], flights['truth']), axis=1)
        _, _, velocity, _ = prepare(windows)
        return {'cv': velocity[:, None]}, {}, None

    with np.load(path, allow_pickle=False) as preds:
        ids = dict(zip(flights['track'], range(len(flights['track'])), strict=True))
        order = np.array([ids[flight] for flight in preds['track']])
        if len(set(order)) != len(order):
            raise ValueError('Duplicate forecast flight')
        for key in ('corridor', 'date', 'origin_m', 'truth'):
            np.testing.assert_array_equal(flights[key][order], preds[key])
        np.testing.assert_array_equal(flights['history'][order, -6:], preds['history'])
        np.testing.assert_array_equal(preds['horizons_s'], HORIZONS)
        np.testing.assert_array_equal(preds['history_times_s'], HISTORY[-6:])
        data = {display: preds[key][0] for display, key in INPUT_ARMS.items()}
        radii = {display: preds[f'{key}_disk_radius_m'][0] for display, key in INPUT_ARMS.items()}
        return data, radii, order


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--base', type=Path, required=True, help='Original verified offline replay JSON')
    parser.add_argument('--source', type=Path, required=True, help='Corridor experiment directory')
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()

    viewer = json.loads(args.base.read_text())
    geometry = json.loads((args.source / 'corridor_geometry.json').read_text())['corridors']
    with np.load(args.source / 'test.npz', allow_pickle=False) as archive:
        flights = dict(archive)
    arm_data, radii, order = load_forecasts(args.source, flights)
    if order is not None:
        flights = {key: arr[order] for key, arr in flights.items()}
    truth = flights['truth']
    velocity = arm_data['cv'][:, 0]
    width = viewer['cell_width_m']
    corridors = []
    for corridor in geometry:
        subset = np.flatnonzero(flights['corridor'] == corridor['id'])
        if not len(subset):
            continue
        arm_metrics = {
            name: forecast_arm(paths, radii[name], truth, subset) if name in radii
            else dict(flights=0, horizons={})
            for name, paths in arm_data.items()
        }
        cases = []
        for index, label in zip(sample_indices(velocity, truth, subset), ('Median baseline error', 'High baseline error')):
            cases.append(dict(
                label=label, phase='arrival', history_m=flights['history'][index].tolist(),
                origin_xy_m=flights['origin_m'][index, :2].tolist(), truth_m=truth[index].tolist(),
                constant_velocity_m=velocity[index].tolist(),
                forecasts=case_forecasts(index, arm_data, arm_metrics, width),
            ))
        corridors.append(dict(
            id=corridor['id'], label=corridor['label'], centerline_m=corridor['centerline_m'],
            provenance='Recorded-track corridor estimated from development flights', cases=cases,
        ))
    viewer['twin'] = dict(corridors=corridors, forecast_seed=17 if radii else None)
    args.out.write_text(json.dumps(viewer, separators=(',', ':'), allow_nan=False) + '\n')
    print(f'Exported {len(corridors)} corridors and {sum(len(row["cases"]) for row in corridors)} cases.')


if __name__ == '__main__':
    main()
