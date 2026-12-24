"""SUBSTANTIVE. Refit one Table 1 flow seed from the bundled inputs and compare it with the archived fit.

The full Table 1 rebuild (``scripts/score_oceanic_center_factorial.py``) refits all
three seeds at both velocity centers. This script is the quick version: it refits a
single seed of both flow forecasts on CPU, recomputes the velocity and resampling
rows, and reports how far every number lands from the archived draws, the archived
per-seed scores and the three-seed values printed in Table 1.

Run from the study directory:

    python scripts/refit_atlantic_one_seed.py                 # seed 17, compare only
    python scripts/refit_atlantic_one_seed.py --seed 29 --output local-results/refit-29

With the pinned environment (requirements.txt: torch 2.10.0, numpy 2.5.4) the archived
draws should reproduce within the protocol tolerance of 0.02 m. A different torch or
numpy build can change the flow draws slightly; the script then reports the size of
the differences instead of failing, and says whether each refit score falls inside the
spread of the three archived fits.
"""

import argparse
import json
import platform
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).resolve().parent))

import torch  # noqa: E402

from run_oceanic_report_forecasts import SEEDS, errors, flow_model, sample  # noqa: E402
from run_oceanic_transfer import heading_basis  # noqa: E402
from score_oceanic_center_factorial import (  # noqa: E402
    PLAN_PATH, PLAN_SHA256, checked_file, empirical_pairs, load_frozen_inputs,
)

ARCHIVE = ROOT / 'outputs/forecast_pilot/oceanic_center_factorial_v1'
# Table 1 as printed in the paper (km, km, %, km^2), three seeds pooled for flow.
TABLE_1 = {
    'two_velocity': (5.62, 5.62, 95.9, 1845), 'two_empirical': (5.35, 4.30, 95.2, 1498),
    'two_flow': (5.97, 4.78, 95.6, 1700), 'three_velocity': (8.01, 8.01, 94.7, 2444),
    'three_empirical': (7.53, 5.81, 94.4, 2391), 'three_flow': (7.08, 5.56, 94.6, 1832),
}


def score(cal_draws, test_draws, calibration, target):
    """Score one fit exactly as Table 1 does: mean point error, energy, 80% disk hit rate and area."""
    rank = int(np.ceil((len(calibration['truth']) + 1) * .8))
    cal_dist, _ = errors(cal_draws, calibration['truth'])
    point, energy = errors(test_draws, target['truth'])
    radius = float(np.partition(cal_dist, rank - 1)[rank - 1])
    return {'point_km': float(point.mean()) / 1000, 'energy_km': float(energy.mean()) / 1000,
            'coverage_pct': 100 * float((point <= radius).mean()), 'area_km2': float(np.pi * radius ** 2 / 1e6),
            'radius_m': radius}


def archived_seed_scores(archive, arm, calibration, target):
    return [score(archive[f'{arm}_calibration_m'][index], archive[f'{arm}_target_m'][index], calibration, target)
            for index in range(archive[f'{arm}_target_m'].shape[0])]


def refit_flow(center, seed, train, calibration, target):
    # Same slot substitution as the Table 1 scorer: labels and reconstruction use
    # the chosen center while history and elapsed-time features stay fixed.
    data = [{**part, 'three': part[center]} for part in (train, calibration, target)]
    labels = data[0]['truth'] - data[0]['three']
    scale = max(100., float(np.quantile(np.linalg.norm(labels, axis=-1), .75)))
    model = flow_model(data[0]['x'], labels / scale, seed)
    return sample(model, data[1], scale), sample(model, data[2], scale)


def compare(seed, plan):
    recipe = plan['flow_recipe']
    torch.set_num_threads(recipe['torch_threads'])
    torch.use_deterministic_algorithms(recipe['deterministic_algorithms'])
    train, calibration, target, _, _, _ = load_frozen_inputs(plan)
    bases = tuple(heading_basis(data) for data in (train, calibration, target))
    tolerance = plan['archive_reproduction']['draw_and_radius_absolute_tolerance_m']
    rows = {}
    with np.load(ARCHIVE / 'forecasts.npz') as archive:
        archive = {key: archive[key] for key in archive.files}
    for center in ('two', 'three'):
        fresh = {
            'velocity': (calibration[center][:, None], target[center][:, None]),
            'empirical': empirical_pairs(center, train, calibration, target, bases, plan['empirical_recipe'])[0],
        }
        started = time.perf_counter()
        fresh['flow'] = refit_flow(center, seed, train, calibration, target)
        fit_seconds = time.perf_counter() - started
        for method, (cal_draws, test_draws) in fresh.items():
            arm = f'{center}_{method}'
            index = SEEDS.index(seed) if method == 'flow' and seed in SEEDS else 0
            comparable = method != 'flow' or seed in SEEDS
            refit = score(cal_draws, test_draws, calibration, target)
            archived = archived_seed_scores(archive, arm, calibration, target)
            row = {'refit': refit, 'archived_per_seed': archived,
                   'table_1': dict(zip(('point_km', 'energy_km', 'coverage_pct', 'area_km2'), TABLE_1[arm]))}
            if comparable:
                difference = max(float(np.max(np.abs(test_draws - archive[f'{arm}_target_m'][index]))),
                                 float(np.max(np.abs(cal_draws - archive[f'{arm}_calibration_m'][index]))))
                row['max_draw_difference_m'] = difference
                row['matches_archive'] = difference <= tolerance
                row['score_difference_vs_archived_seed'] = {
                    key: refit[key] - archived[index][key] for key in ('point_km', 'energy_km', 'coverage_pct',
                                                                        'area_km2')}
            if method == 'flow':
                row['fit_seconds'] = fit_seconds
                row['inside_archived_seed_range'] = {
                    key: min(seed_row[key] for seed_row in archived) - 1e-9 <= refit[key]
                    <= max(seed_row[key] for seed_row in archived) + 1e-9
                    for key in ('point_km', 'energy_km')}
            row['difference_vs_table_1'] = {key: refit[key] - row['table_1'][key] for key in row['table_1']}
            rows[arm] = row
    return {
        'seed': seed, 'tolerance_m': tolerance,
        'runtime': {'python': platform.python_version(), 'numpy': np.__version__, 'torch': torch.__version__,
                    'torch_threads': torch.get_num_threads()},
        'archived_runtime': json.loads((ARCHIVE / 'results.json').read_text())['runtime'],
        'arms': rows,
        'all_comparable_arms_match_archive': all(row.get('matches_archive', True) for row in rows.values()),
    }


def render(result):
    lines = [f"# One-seed refit of Table 1 (seed {result['seed']})", "",
             f"Runtime: Python {result['runtime']['python']}, numpy {result['runtime']['numpy']}, "
             f"torch {result['runtime']['torch']}. Archived fit: Python {result['archived_runtime']['python']}, "
             f"numpy {result['archived_runtime']['numpy']}, torch {result['archived_runtime']['torch']}.", "",
             "Flow rows are one seed; Table 1 pools three. Velocity and resampling rows have no training seed.", "",
             "| Row | Error (km) | Table 1 | Energy (km) | Table 1 | Covered (%) | Area (km²) | Max draw diff. (m) |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for arm, row in result['arms'].items():
        refit, table = row['refit'], row['table_1']
        diff = row.get('max_draw_difference_m')
        lines.append(f"| {arm.replace('_', ' ')} | {refit['point_km']:.3f} | {table['point_km']:.2f} | "
                     f"{refit['energy_km']:.3f} | {table['energy_km']:.2f} | {refit['coverage_pct']:.1f} | "
                     f"{refit['area_km2']:,.0f} | {'n/a' if diff is None else f'{diff:.3g}'} |")
    verdict = ('All comparable rows reproduce the archived draws within '
               f"{result['tolerance_m']} m." if result['all_comparable_arms_match_archive'] else
               'Some rows differ from the archived draws by more than the protocol tolerance; see the differences above.')
    lines.extend(["", verdict, ""])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--seed', type=int, default=SEEDS[0], help='Training seed; 17, 29 or 41 compare draw by draw')
    parser.add_argument('--output', type=Path, help='Optional directory for results.json and REPORT.md')
    args = parser.parse_args()
    plan = json.loads(checked_file(PLAN_PATH, PLAN_SHA256).read_text())
    result = compare(args.seed, plan)
    if args.output:
        args.output.mkdir(parents=True, exist_ok=True)
        (args.output / 'results.json').write_text(json.dumps(result, indent=2) + "\n")
        (args.output / 'REPORT.md').write_text(render(result))
    print(render(result))
    return 0 if result['all_comparable_arms_match_archive'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
