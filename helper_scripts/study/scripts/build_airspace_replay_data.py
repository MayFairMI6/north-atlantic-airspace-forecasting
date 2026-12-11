"""SUBSTANTIVE: package verified track histories and occupancy cells for the local replay."""

import argparse
import json
from pathlib import Path

import numpy as np

from audit_jfk_occupancy import POLICIES, occupancy_cells
from forecast_flow_pilot import indices
from forecast_jfk_3d import HISTORY, HORIZONS, PHASES, ROOT

PILOT = ROOT / 'outputs/forecast_pilot'
COHORTS = {'original': 'original', 'later': 'fresh'}


def jfk_examples(directory, audit):
    width = audit['primary_grid_m']
    for label, source in COHORTS.items():
        with np.load(directory / f'{source}_replay.npz', allow_pickle=False) as data:
            # Choose a typical case by baseline endpoint error, independent of
            # the learned history policies and their relative performance.
            baseline_error = np.linalg.norm(data['cv'][:, -1] - data['truth'][:, -1], axis=-1)
            for phase in PHASES:
                subset = np.flatnonzero(data['phase'] == phase)
                rank = subset[np.argsort(baseline_error[subset], kind='stable')]
                index = rank[(len(rank) - 1) // 2]
                history = data['history'][index]
                forecasts = {}
                for name in (*POLICIES, 'cv_residual'):
                    paths = data[name][index]
                    occupancy = []
                    for step in range(len(HORIZONS)):
                        cells, counts = occupancy_cells(paths[:, step, :2], width)
                        if counts.sum() != audit['draws']:
                            raise ValueError(f'Unexpected draw count for {source}/{phase}/{name}')
                        occupancy.append(np.column_stack((cells, counts)).tolist())
                    forecasts[name] = dict(
                        paths_m=paths.tolist(),
                        kept_indices=indices(history, POLICIES[name]).tolist() if name in POLICIES else [10, 11],
                        occupancy=occupancy,
                        cohort_metrics=audit['results'][source][name][str(width)][f'{phase}/all'],
                    )
                yield dict(
                    id=f'{label}-{phase.removesuffix("_proxy")}', cohort=label, phase=phase.removesuffix('_proxy'),
                    status=audit['status'], history_m=history.tolist(), truth_m=data['truth'][index].tolist(),
                    constant_velocity_m=data['cv'][index].tolist(), cutoff_altitude_m=float(data['origin_m'][index, 2]),
                    forecasts=forecasts,
                )


def confirmation_context():
    # Keep fresh audit statistics separate from the illustrated flight and its
    # original cohort metrics. The optional fields preserve earlier exports.
    path = PILOT / 'occupancy_regions_v1/test_results.json'
    if not path.exists():
        return {}
    audit = json.loads(path.read_text())
    return {
        phase.removesuffix('_proxy'): dict(
            flights=metrics['flights'], coverage_30s=metrics['methods']['raw_grid']['coverage'][-1],
        )
        for phase, metrics in audit['airports']['jfk']['phases'].items()
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    directory = PILOT / 'jfk_occupancy_v1'
    audit = json.loads((directory / 'results.json').read_text())
    bluebird = json.loads((PILOT / 'bluebird_replay_v1/replay.json').read_text())
    for case in bluebird:
        if case['history_seconds'] != HISTORY.tolist() or case['horizons_seconds'] != HORIZONS.tolist():
            raise ValueError(f'Bluebird time grid does not match the forecast protocol in {case["scenario"]}')
    payload = dict(
        schema_version=1, anchor=audit['anchor'],
        history_seconds=HISTORY.tolist(), horizons_seconds=HORIZONS.tolist(),
        cell_width_m=audit['primary_grid_m'], draw_count=audit['draws'],
        bluebird=bluebird, jfk=list(jfk_examples(directory, audit)),
        jfk_confirmation=confirmation_context(),
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, separators=(',', ':'), allow_nan=False) + '\n')


if __name__ == '__main__':
    main()
