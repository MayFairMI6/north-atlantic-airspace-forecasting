"""SUBSTANTIVE: reconstruct report scores from paths, outcomes and held-out flights."""

import hashlib
import json
from collections import Counter

import numpy as np
from pyproj import Geod, Proj

from . import INPUTS, PILOT, ROOT
from audit_jfk_occupancy import cell_metrics, path_energy
from evaluate_occupancy_prediction_regions import fit_block, summarize
from forecast_jfk_3d import HORIZONS, PHASES, prepare, score
from run_jfk_flowatc_benchmark import ensemble_metrics
from run_jfk_terminal_history import POLICIES, STOCHASTIC

TERMINAL_ARMS = ('cv', *POLICIES, *STOCHASTIC)


def read(path):
    return json.loads(path.read_text())


def load(path):
    with np.load(path, allow_pickle=False) as data:
        return {key: data[key] for key in data.files}


def verify_artifacts():
    for row in read(INPUTS / 'manifest.json'):
        path = ROOT / row['path']
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != row['sha256']:
            raise ValueError(f'Archive hash mismatch for {row["path"]}')


def check(actual, expected):
    """Compare matching result trees, allowing roundoff across CPU builds."""
    if isinstance(expected, dict):
        if actual.keys() != expected.keys():
            raise ValueError(f'Mismatched result fields: {actual.keys()} and {expected.keys()}')
        for key in expected:
            check(actual[key], expected[key])
    else:
        np.testing.assert_allclose(actual, expected, atol=1e-9, rtol=1e-8)


def verify_splits():
    seen = set()
    last = ''
    for name in ('train', 'validation', 'original', 'later'):
        data = load(INPUTS / f'terminal_{name}_windows.npz')
        ids, dates = set(data['ids']), sorted(set(data['dates']))
        if len(ids) != len(data['ids']) or seen & ids or dates[0] <= last:
            raise ValueError(f'Flight or chronological split overlap at {name}')
        if name in ('original', 'later'):
            label = 'fresh' if name == 'later' else 'original'
            reference = load(PILOT / f'jfk_terminal_history_v1/{label}_predictions.npz')
            _, _, cv, truth = prepare(data['windows'])
            for incoming, archived in (
                (data['ids'], 'track'), (data['dates'], 'source_day'), (data['phase'], 'phase'),
                (data['cutoff'], 'cutoff'), (cv, 'cv'), (truth, 'truth'),
            ):
                np.testing.assert_array_equal(incoming, reference[archived])
        seen.update(ids)
        last = dates[-1]

    for name in ('jfk_validation_inputs', 'jfk_predictions', 'heathrow_predictions'):
        ids = load(PILOT / f'occupancy_holdout_v1/{name}.npz')['ids']
        if len(set(ids)) != len(ids) or seen.intersection(ids):
            raise ValueError(f'Flight overlap at {name}')
        seen.update(ids)
    for airport in ('jfk', 'heathrow'):
        ids = load(INPUTS / f'september_{airport}_replayed.npz')['ids']
        if len(set(ids)) != len(ids) or seen.intersection(ids):
            raise ValueError(f'Flight overlap at September {airport}')
        seen.update(ids)


def terminal_scores():
    directory = PILOT / 'jfk_terminal_history_v1'
    reference = read(directory / 'results.json')['cohorts']
    scored = {}
    learned = (*POLICIES, *STOCHASTIC)
    pairs = [(name, control) for name in learned for control in ('cv', 'cv_z_fit')]
    pairs += [('recent', name) for name in learned[1:]] + [('motion_random', 'random')]
    for cohort in ('original', 'fresh'):
        data = load(directory / f'{cohort}_predictions.npz')
        result = score(data['truth'], data['phase'], data['track'], pairs=pairs,
                       **{name: data[name] for name in (*TERMINAL_ARMS, 'cv_z_fit')})
        check(result, reference[cohort]['aggregate'])
        scored['later' if cohort == 'fresh' else cohort] = result
    return scored


def benchmark_scores():
    directory = PILOT / 'jfk_flowatc_benchmark_v1'
    protocol = read(directory / 'protocol.json')
    reference = read(directory / 'results.json')['cohorts']
    scored = {}
    for cohort in ('original', 'later'):
        data = load(directory / f'{cohort}_draws.npz')
        truth, phase, track, cv = (data[key] for key in ('truth', 'phase', 'track', 'constant_velocity'))
        points = {name: data[name].mean(axis=2) for name in protocol['arms'][1:]}
        seed_scores = {
            str(seed): score(truth, phase, track, pairs=[], constant_velocity=cv,
                             **{name: point[index] for name, point in points.items()})
            for index, seed in enumerate(protocol['training_seeds'])
        }
        check(seed_scores, reference[cohort]['per_seed'])
        phases = {}
        for label in PHASES:
            mask = phase == label
            rows = {}
            per_flight = {'constant_velocity': np.linalg.norm(cv[mask] - truth[mask], axis=-1).mean(axis=1)}
            for arm in protocol['arms']:
                by_seed = [row[label]['errors_m'][arm]['three_d'] for row in seed_scores.values()]
                rows[arm] = {
                    'ade': float(np.mean([row['ade'] for row in by_seed])),
                    'fde': float(np.mean([row['fde'] for row in by_seed])),
                    'ade_sd_across_seeds': float(np.std([row['ade'] for row in by_seed], ddof=1)),
                }
                if arm == 'constant_velocity':
                    continue
                per_flight[arm] = np.linalg.norm(points[arm][:, mask] - truth[mask], axis=-1).mean(axis=(0, 2))
                ensemble = [ensemble_metrics(paths[mask], truth[mask]) for paths in data[arm]]
                rows[arm]['ensemble'] = {metric: float(np.mean([rank[metric] for rank in ensemble]))
                                         for metric in ensemble[0]}
                check(rows[arm]['ensemble'], reference[cohort]['comparison'][label]['ensemble'][arm])
            bootstrap = np.random.default_rng(42).integers(mask.sum(), size=(2000, mask.sum()))
            comparison = reference[cohort]['comparison'][label]['paired_three_d_mean']
            paired = {}
            for pair in comparison:
                arm, control = pair.split('_minus_')
                delta = per_flight[arm] - per_flight[control]
                paired[pair] = {'mean': float(delta.mean()), 'ci95': np.quantile(
                    delta[bootstrap].mean(axis=1), [0.025, 0.975]).tolist()}
            check(paired, comparison)
            phases[label] = {'flights': int(mask.sum()), 'arms': rows, 'paired_ade_delta_m': paired}
        scored[cohort] = phases
    return scored


def heathrow_scores():
    directory = PILOT / 'occupancy_holdout_v1'
    data = load(directory / 'heathrow_predictions.npz')
    truth, phase, keys = (data[key] for key in ('truth', 'phase', 'ids'))
    ensembles = {name: data[name] for name in ('cv_residual', *POLICIES)}
    points = {name: paths.mean(axis=1) for name, paths in ensembles.items()}
    result = score(truth, phase, keys, pairs=[(arm, 'cv') for arm in points],
                   cv=data['cv'], **points)['departure_proxy']
    archived = read(directory / 'results.json')['heathrow']
    check(result, archived['point']['departure_proxy'])
    endpoint = {}
    for name, draws in ensembles.items():
        metrics = [cell_metrics(paths[:, -1, :2], observed[-1, :2], 100)
                   for paths, observed in zip(draws, truth)]
        energy = float(np.mean([path_energy(paths, observed) for paths, observed in zip(draws, truth)]))
        endpoint[name] = dict(zip(('brier', 'coverage', 'area_m2'), np.mean(metrics, axis=0).tolist()))
        expected = archived['occupancy'][name]['100']['departure_proxy/all']
        check(endpoint[name], expected['horizons']['30'])
        endpoint[name]['energy_m'] = energy
        check(energy, expected['energy_m'])
    return {'point': result, 'endpoint': endpoint}


def september_scores():
    directory = PILOT / 'occupancy_regions_v1'
    protocol = read(directory / 'protocol.json')
    archived_fits = read(directory / 'fit.json')
    archived = read(directory / 'test_results.json')['airports']
    calibration = load(INPUTS / 'jfk_calibration_replayed.npz')
    august = load(PILOT / 'occupancy_holdout_v1/heathrow_predictions.npz')
    jfk_fit = fit_block(calibration['raw'].mean(axis=1), calibration['cv'],
                        calibration['truth'], calibration['phase'], protocol['target'])
    heathrow_fit = fit_block(august['recent'].mean(axis=1), august['cv'],
                             august['truth'], august['phase'], protocol['target'])
    check(jfk_fit, archived_fits['jfk'])
    check(heathrow_fit, archived_fits['heathrow'])
    scores = {}
    for airport in ('jfk', 'heathrow'):
        data = load(INPUTS / f'september_{airport}_replayed.npz')
        if sorted(set(data['dates'])) != protocol['test_dates']:
            raise ValueError(f'September archive dates changed for {airport}')
        scores[airport] = summarize(data['raw'], data['cv'], data['truth'], data['phase'], data['dates'],
                                    jfk_fit, heathrow_fit if airport == 'heathrow' else None)
        check(scores[airport], archived[airport]['phases'])
    return {'radii_m': {'jfk': jfk_fit, 'heathrow': heathrow_fit}, 'airports': scores}


def bluebird_scores():
    audit = read(PILOT / 'bluebird_variation_v1/audit.json')
    states = load(INPUTS / 'bluebird_states.npz')
    time = states['time']
    cadence = audit['cadence_seconds']
    np.testing.assert_array_equal(time, np.arange(0, 1201, cadence))
    project = Proj(proj='aeqd', lat_0=0, lon_0=0, datum='WGS84')
    geodesic = Geod(ellps='WGS84')
    max_horizontal = max_vertical = 0.0
    crossing_levels = []
    cases = {}
    for case in audit['cases']:
        name = f'{case["requested_scenario"]}_{case["seed"]}'
        raw = states[name]
        digest = hashlib.sha256(time.astype('<f8').tobytes() + raw.astype('<f8').tobytes()).hexdigest()
        if digest != case['track_sha256']:
            raise ValueError(f'Bluebird state mismatch for {name}')
        lon, lat, level = raw.transpose(2, 0, 1)
        np.testing.assert_array_equal(level, np.broadcast_to(level[0], level.shape))
        east, north = project(lon, lat)
        altitude = level * 30.48
        position = np.stack((east, north, altitude), axis=-1)
        horizontal = np.linalg.norm(position[:, 0, :2] - position[:, 1, :2], axis=-1)
        vertical = np.abs(altitude[:, 0] - altitude[:, 1])
        horizontal_geodesic = geodesic.inv(lon[:, 0], lat[:, 0], lon[:, 1], lat[:, 1])[2]
        vertical_formula = np.abs(level[:, 0] - level[:, 1]) * 100 * 0.3048
        max_horizontal = max(max_horizontal, float(np.abs(horizontal - horizontal_geodesic).max()))
        max_vertical = max(max_vertical, float(np.abs(vertical - vertical_formula).max()))
        nearest = int(np.argmin(horizontal))
        np.testing.assert_allclose([horizontal[nearest], time[nearest]], [0, 600], atol=1e-8, rtol=0)
        crossing_levels.append(float(np.abs(level[nearest, 0] - level[nearest, 1]) * 100))
        cases[name] = []
        for row in case['windows']:
            cutoff = row['cutoff_seconds']
            start = int(np.searchsorted(time, cutoff))
            history = position[start - 11:start + 1]
            target = position[start + 1:start + 7]
            np.testing.assert_array_equal(time[start - 11:start + 1], row['history_timestamps_seconds'])
            np.testing.assert_array_equal(time[start + 1:start + 7], row['forecast_timestamps_seconds'])
            origin = history[-1]
            relative = (history - origin).transpose(1, 0, 2)
            windows = np.concatenate((relative, np.zeros((2, 6, 3))), axis=1)
            _, _, cv, _ = prepare(windows)
            point = cv.transpose(1, 0, 2) + origin
            check(float(np.linalg.norm(point - target, axis=-1).mean()), row['mean_position_error_m'])
            check(horizontal[start + 1:start + 7], row['horizontal_separation_m'])
            check(vertical[start + 1:start + 7], row['vertical_separation_m'])
            cases[name].append(cutoff)
    np.testing.assert_allclose(max_horizontal, max(row['max_projected_geodesic_difference_m']
                                                   for row in audit['cases']), atol=1e-8, rtol=0)
    np.testing.assert_allclose(max_vertical, max(row['max_pressure_altitude_conversion_residual_m']
                                                 for row in audit['cases']), atol=1e-8, rtol=0)
    random_types = Counter(case['realized_scenario'] for case in audit['cases']
                           if case['requested_scenario'] == 'random')
    return {
        'simulations': len(cases), 'forecast_windows': sum(map(len, cases.values())),
        'paired_samples': len(time) * len(cases), 'cutoffs_s': audit['cutoff_seconds'],
        'random_mode_types': dict(random_types), 'crossing_vertical_separation_ft_range':
            [min(crossing_levels), max(crossing_levels)], 'crossing_s': 600,
        'max_horizontal_projection_error_m': max_horizontal,
        'max_pressure_altitude_conversion_residual_m': max_vertical,
    }


def reproduce():
    verify_artifacts()
    verify_splits()
    return {'terminal': terminal_scores(), 'benchmark': benchmark_scores(), 'august_heathrow': heathrow_scores(),
            'september_regions': september_scores(), 'bluebird': bluebird_scores()}
