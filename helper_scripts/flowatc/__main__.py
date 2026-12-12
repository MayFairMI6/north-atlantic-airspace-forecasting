"""PROCEDURAL: command-line entry points for the submission."""

import argparse
import json
from pathlib import Path

from .execution import refit_benchmark, replay, smoke
from .results import TERMINAL_ARMS, reproduce


SQUARE_METRES_PER_SQUARE_KILOMETRE = 1e6
DEFAULT_SMOKE_SEED = 17

PHASES = ('arrival_proxy', 'departure_proxy')
PHASE_LABELS = ('Original arrivals', 'Original departures', 'Later arrivals', 'Later departures')
LABELS = {
    'cv': 'Two-point constant velocity', 'constant_velocity': 'Two-point constant velocity',
    'cv_residual': 'Constant velocity + training residuals', 'recent': 'Recent',
    'spaced': 'Evenly spaced', 'change_selected': 'Change-selected', 'random': 'Uniform random',
    'motion_random': 'Motion-weighted random', 'compact_residual': 'Compact, residual',
    'compact_direct': 'Compact, direct', 'transformer_residual': 'Block-causal Transformer, residual',
    'transformer_direct': 'Block-causal Transformer, direct',
}


def print_table(columns, rows):
    print('| ' + ' | '.join(columns) + ' |')
    print('| ' + ' | '.join('---' for _ in columns) + ' |')
    for row in rows:
        print('| ' + ' | '.join(map(str, row)) + ' |')
    print()


def point_cell(error):
    return f'{error["ade"]:.2f} / {error["fde"]:.2f}'


def markdown(result):
    cohorts = ('original', 'later')
    print('## JFK history policy comparison (3D ADE / FDE, metres)\n')
    print_table(('Forecast', *PHASE_LABELS), [
        (LABELS[arm], *(point_cell(result['terminal'][cohort][phase]['errors_m'][arm]['three_d'])
                        for cohort in cohorts for phase in PHASES))
        for arm in TERMINAL_ARMS
    ])
    print('## JFK matched architecture benchmark (3D ADE / FDE, metres)\n')
    benchmark = result['benchmark']
    arms = benchmark['later']['departure_proxy']['arms']
    print_table(('Forecast', *PHASE_LABELS), [
        (LABELS[arm], *(point_cell(benchmark[cohort][phase]['arms'][arm])
                        for cohort in cohorts for phase in PHASES))
        for arm in arms
    ])
    print('## August Heathrow transfer (363 departures, 100 m grid)\n')
    heathrow = result['august_heathrow']
    print_table(('Forecast', '3D ADE / FDE (m)', '+30 s coverage', '+30 s region area (km²)'), [
        (LABELS[arm], point_cell(row['three_d']),
         f'{heathrow["endpoint"][arm]["coverage"]:.1%}' if arm in heathrow['endpoint'] else '—',
         f'{heathrow["endpoint"][arm]["area_m2"] / SQUARE_METRES_PER_SQUARE_KILOMETRE:.3f}' if arm in heathrow['endpoint'] else '—')
        for arm, row in heathrow['point']['errors_m'].items()
    ])
    print('## September horizontal regions at +30 seconds\n')
    rows = []
    for airport, name in (('jfk', 'JFK'), ('heathrow', 'Heathrow')):
        for phase, details in result['september_regions']['airports'][airport].items():
            cells = []
            for method in ('raw_grid', 'jfk_flow_disk', 'jfk_cv_disk', 'heathrow_flow_disk', 'heathrow_cv_disk'):
                data = details['methods'].get(method)
                cells.append(f'{data["coverage"][-1]:.1%} / {data["mean_area_m2"][-1] / SQUARE_METRES_PER_SQUARE_KILOMETRE:.3f}' if data else '—')
            rows.append((f'{name} {phase.split("_")[0]}s', details['flights'], *cells))
    print_table(('Cohort', 'Flights', 'Raw grid', 'JFK flow disk', 'JFK CV disk', 'Local flow disk', 'Local CV disk'),
                rows)
    print('Cells report observed coverage / mean area (km²).\n')
    bluebird = result['bluebird']
    print('## Bluebird simulator checks\n')
    print(f'{bluebird["simulations"]} simulations, {bluebird["forecast_windows"]} forecast windows and '
          f'{bluebird["paired_samples"]:,} paired states. All crossings occurred at {bluebird["crossing_s"]} s.')


def main():
    parser = argparse.ArgumentParser(description='FlowATC study reproduction')
    commands = parser.add_subparsers(dest='command', required=True)
    headline = commands.add_parser('reproduce', help='Recompute report metrics from individual archived predictions')
    headline.add_argument('--json', action='store_true', help='Write full metrics and intervals as JSON to stdout')
    smoke_parser = commands.add_parser('smoke', help='Train, forecast and score two tiny matched CPU runs')
    smoke_parser.add_argument('--seed', type=int, default=DEFAULT_SMOKE_SEED)
    commands.add_parser('replay', help='Regenerate sampled forecasts from archived checkpoints and inputs')
    refit = commands.add_parser('refit-benchmark', help='Retrain all twelve matched CPU model fits')
    refit.add_argument('--out', type=Path, required=True)
    options = parser.parse_args()
    if options.command == 'reproduce':
        values = reproduce()
        if not options.json:
            markdown(values)
            return
    elif options.command == 'smoke':
        values = smoke(options.seed)
    elif options.command == 'replay':
        values = replay()
    else:
        values = refit_benchmark(options.out)
        (options.out / 'validation_fits.json').write_text(json.dumps(values, indent=2) + '\n')
    print(json.dumps(values, indent=2, allow_nan=False))


if __name__ == '__main__':
    main()
