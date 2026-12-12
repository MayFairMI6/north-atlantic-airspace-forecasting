"""PROCEDURAL: export the audited scenario and table for the offline Unity playback."""

import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np

from confirm_oceanic_transfer_2025 import digest, write_json
from score_oceanic_twin_cadence import METHOD_LABELS, east_north
from simulate_oceanic_twin_cadence import OUTPUT, load_protocol



METRES_PER_FLIGHT_LEVEL = 30.48  # One flight level represents 100 feet.
METRES_PER_KILOMETRE = 1000
SECONDS_PER_MINUTE = 60
COMPARISON_HORIZON_SECONDS = 600
SHORT_CADENCE_SECONDS = 60
LONG_CADENCE_SECONDS = 600

def world_points(states, origin):
    xy = east_north(states, origin)
    # Bluebird stores flight levels in hundreds of feet of pressure altitude.
    return np.concatenate((xy, states[..., 2:3] * METRES_PER_FLIGHT_LEVEL), axis=-1)


def point(values):
    return dict(zip(('eastM', 'northM', 'pressureAltitudeM'), np.round(values, 6).tolist(), strict=True))


def export(out, config):
    manifest = json.loads((out / 'source_manifest.json').read_text())
    for name in ('states', 'forecasts'):
        if digest(out / f'{name}.npz') != manifest[name + '_sha256']:
            raise ValueError(f'{name} failed the replay manifest check')
    replay = config['replay']
    boundary = next(item for item in config['boundaries'] if item['id'] == replay['boundary_id'])
    origin = np.array([boundary['latitude_deg'], boundary['longitude_deg'], 0.])
    cutoff = config['clock']['cutoff_s']
    with np.load(out / 'states.npz') as states, np.load(out / 'forecasts.npz') as forecasts:
        mask = ((states['boundary_id'] == boundary['id']) & (states['profile_index'] == replay['profile_index'])
                & (states['weather'] == replay['weather']))
        run, = np.flatnonzero(mask)
        ids = states['aircraft'].tolist()
        time_grid = states['time_s']
        points = world_points(states['states_lat_lon_fl'][run], origin)
        reports = cutoff + np.arange(-2, 1) * replay['cadence_s']
        report_indices = np.searchsorted(time_grid, reports)
        np.testing.assert_array_equal(time_grid[report_indices], reports)
        cases = forecasts['row_keys']
        rows = np.flatnonzero((cases[:, 0] == run) & (cases[:, 2] == replay['cadence_s']))
        horizons = config['clock']['horizons_s']
        if len(rows) != len(ids) * len(horizons):
            raise ValueError('Replay is missing matched forecast windows')
        displayed = []
        for arm in config['comparators']:
            seed_index = config['source_model']['seeds'].index(replay['flow_seed']) if arm.endswith('_flow') else 0
            radius = float(forecasts[arm + '_radii_m'][seed_index])
            means = forecasts[arm + '_draws_m'][seed_index, rows].mean(axis=1)
            bases = forecasts['heading_basis_east_north'][rows]
            local_origins = forecasts['origin_lat_lon_fl'][rows]
            east_ratio = np.cos(np.deg2rad(origin[0])) / np.cos(np.deg2rad(local_origins[:, 0]))
            displacements = np.einsum('ndk,nk->nd', bases, means)
            displacements[:, 0] *= east_ratio
            centers = world_points(local_origins, origin)
            centers[:, :2] += displacements
            for row, center, ratio in zip(rows, centers, east_ratio, strict=True):
                horizon = int(cases[row, 3])
                aid = int(cases[row, 1])
                np.testing.assert_allclose(world_points(forecasts['endpoint_lat_lon_fl'][row], origin),
                                           points[np.searchsorted(time_grid, cutoff + horizon), aid], atol=1e-8)
                displayed.append({'aircraftId': ids[aid], 'method': arm, 'horizonS': horizon,
                                  'targetS': cutoff + horizon, 'centre': point(center),
                                  'radiusM': radius, 'eastRadiusM': float(radius * ratio)})
        half = config['profile']['sector_half_height_deg']
        line = np.column_stack((np.array([-half, half]) + origin[0], np.full(2, origin[1]), np.zeros(2)))
        data = {
            'schemaVersion': 1, 'scenario': f"{boundary['west']}–{boundary['east']}",
            'west': boundary['west'], 'east': boundary['east'], 'provenance': 'Bluebird simulation',
            'profileIndex': replay['profile_index'], 'weather': replay['weather'],
            'cutoffS': cutoff, 'reportCadenceS': replay['cadence_s'], 'flowSeed': replay['flow_seed'],
            'horizonsS': horizons, 'originLatitudeDeg': float(origin[0]), 'originLongitudeDeg': float(origin[1]),
            'clockS': time_grid.tolist(), 'boundary': [point(values) for values in world_points(line, origin)],
            'methods': [{'id': arm, 'name': METHOD_LABELS[arm]} for arm in config['comparators']],
            'aircraft': [{'id': name, 'track': [point(values) for values in track],
                          'reportIndices': report_indices.tolist()} for name, track in zip(ids, points.swapaxes(0, 1), strict=True)],
            'forecasts': displayed,
        }
    write_json(out / 'replay.json', data)


def report(out, config):
    data = json.loads((out / 'results.json').read_text())
    cells = data['cells']
    wins = {metric: Counter(min(cell['methods'], key=lambda arm: cell['methods'][arm][metric]) for cell in cells)
            for metric in ('point_m', 'energy_m')}
    target_example = {c['cadence_s']: c['methods']['source_heading_aligned_flow'] for c in cells
                      if c['boundary'] == 'new_york_santa_maria' and c['horizon_s'] == COMPARISON_HORIZON_SECONDS}
    rows = []
    for boundary in config['boundaries']:
        rows.extend([f"## {boundary['west']}–{boundary['east']}", "",
                     "| Report interval | Forecast time | Method | Position error | Energy score | Coverage | Region area |",
                     "| --- | --- | --- | ---: | ---: | ---: | ---: |"])
        for cell in data['cells']:
            if cell['boundary'] != boundary['id']:
                continue
            for arm, value in cell['methods'].items():
                rows.append(f"| {cell['cadence_s']//SECONDS_PER_MINUTE} min | +{cell['horizon_s']//SECONDS_PER_MINUTE} min | {METHOD_LABELS[arm]} "
                            f"| {value['point_m']/METRES_PER_KILOMETRE:.2f} km | {value['energy_m']/METRES_PER_KILOMETRE:.2f} km "
                            f"| {value['coverage']:.1%} | {value['area_km2']:,.0f} km² |")
        rows.append("")
    changes = ["| Boundary | Forecast time | Method | Change at 5 min | Change at 10 min | 10 min profile range |",
               "| --- | --- | --- | ---: | ---: | ---: |"]
    index = {(c['boundary'], c['cadence_s'], c['horizon_s']): c['methods'] for c in data['cells']}
    for boundary in config['boundaries']:
        for horizon in config['clock']['horizons_s']:
            for arm in config['comparators']:
                mid, long = (index[boundary['id'], cadence, horizon][arm]['paired_change_from_1_minute']['point_m']
                             for cadence in config['clock']['cadences_s'][1:])
                lo, hi = (value / METRES_PER_KILOMETRE for value in long['range_across_profiles'])
                changes.append(f"| {boundary['west']}–{boundary['east']} | +{horizon//SECONDS_PER_MINUTE} min | {METHOD_LABELS[arm]} "
                               f"| {mid['mean']/METRES_PER_KILOMETRE:+.2f} km | {long['mean']/METRES_PER_KILOMETRE:+.2f} km | {lo:+.2f} to {hi:+.2f} km |")
    text = f"""# Fixed-horizon forecasting under simulated oceanic reporting gaps

The study compares three forecasts anchored in [FlowATC](https://arxiv.org/abs/2609.16528) across two simulated North Atlantic boundaries. The [frozen protocol](protocol.json) specifies eight route, speed and starting-distance profiles per boundary, each run under steady wind and paired seeded gusts. This produced **{data['scenario_runs']} Bluebird runs** and **{data['forecast_windows']} matched forecast windows**.

At minute 20, each method received the same three observed states at one-, five- or ten-minute spacing. Scoring used the exact simulator positions at +5, +10 and +15 minutes. Each boundary, cadence and horizon has 64 windows from eight profiles, with four aircraft and two weather runs per profile. The forecast target is horizontal position. Region coverage uses the saved Gander–Shanwick 80% calibration radii from the original irregular-query benchmark. All fitting and calibration used recorded Gander–Shanwick inputs. [Source and checksums](source_manifest.json)

Position error is the distance from the prediction mean to the simulator position. The energy score measures the distribution of endpoint draws against that same position. Both are lower-is-better. Flow metrics average three frozen model seeds. Area is the mean area of the source-calibrated disks. Geographic crossing times fall between {data['min_geometric_crossing_s']:.1f} and {data['max_geometric_crossing_s']:.1f} seconds on the simulation clock. [All metrics and paired intervals](results.json)

Constant velocity led on position error in {wins['point_m']['two_report_constant_velocity']} of {len(cells)} simulated comparisons. Heading-aligned flow led on energy score in {wins['energy_m']['source_heading_aligned_flow']} of {len(cells)}. At New York Oceanic East–Santa Maria and a +10-minute horizon, moving from one- to ten-minute reports raised flow's mean position error from {target_example[SHORT_CADENCE_SECONDS]['point_m']/METRES_PER_KILOMETRE:.2f} km to {target_example[LONG_CADENCE_SECONDS]['point_m']/METRES_PER_KILOMETRE:.2f} km and lowered coverage from {target_example[SHORT_CADENCE_SECONDS]['coverage']:.1%} to {target_example[LONG_CADENCE_SECONDS]['coverage']:.1%} at the same region area. These scenario results complement the [recorded next-report comparison](../oceanic_confirmation_2025/REPORT.md), where transferred residual resampling led on energy score.

{chr(10).join(rows)}
## Effect of reporting cadence

Paired changes in mean horizontal position error are relative to one-minute reporting on the same aircraft and runs. The range shows the smallest and largest profile mean change under ten-minute reporting. The full results also include energy-score and coverage deltas, weather slices, and 95% descriptive intervals from resampling whole scenario profiles. These intervals summarize variation within the scripted scenario design.

{chr(10).join(changes)}

## Reproduction

From the repository root, use the Bluebird environment for simulation and the pinned PyTorch environment for scoring and export. Copy the three saved inputs `states.npz`, `forecasts.npz`, and `source_manifest.json` to a fresh directory for a verification run. The saved-input route rebuilds the table and Unity data without running Bluebird or fitting a model.

```sh
python scripts/simulate_oceanic_twin_cadence.py <out>
python scripts/score_oceanic_twin_cadence.py <out>
python scripts/export_oceanic_twin_replay.py <out>
```

For the saved-input route add `--from-saved` to the scoring command, then run the export command. The [replay data](replay.json) use profile 0 at New York Oceanic East–Santa Maria under gusts and five-minute reporting. The real-data feasibility result is in the [independent-boundary audit](../oceanic_independent_fixed_horizon_v1/REPORT.md).
"""
    (out / 'REPORT.md').write_text(text)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out', type=Path, nargs='?', default=OUTPUT)
    args = p.parse_args()
    config = load_protocol()
    export(args.out, config)
    report(args.out, config)


if __name__ == '__main__':
    main()
