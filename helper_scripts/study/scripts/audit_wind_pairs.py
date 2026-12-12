"""SUBSTANTIVE: independently verify the paired wind endpoint comparisons.

Rebuild points from the frozen cadence draw archive, truth from the simulator
states, and warning shifts from the registered winds. This script does not call
the wind scoring implementation.
"""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from pyproj import Geod


ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / 'outputs' / 'forecast_pilot'
SOURCE = PILOT / 'oceanic_twin_cadence_v1'
PAIRS = PILOT / 'atlantic_wind_pair_v1'
ISSUE_S = 1200
CADENCE_S = 300
HORIZON_S = 600
ARC = np.pi * 6_371_000 / 180
FLOW_KEY = 'source_heading_aligned_flow_draws_m'
CV_KEY = 'two_report_constant_velocity_draws_m'
CELLS = ('correct quiet', 'false alarm', 'missed reversal', 'detected reversal')
WGS84 = Geod(ellps='WGS84')


def read_arrays(path):
    with np.load(path, allow_pickle=False) as archive:
        return dict(archive)


def read_json(path):
    return json.loads(path.read_text())


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def index_at(times, second):
    indices = np.flatnonzero(times == second)
    np.testing.assert_equal(len(indices), 1)
    return indices[0]


def local_scale(origin):
    return ARC * np.stack((np.cos(np.deg2rad(origin[..., 0])), np.ones_like(origin[..., 0])), axis=-1)


def east_north(position, origin, scale):
    return (position[..., [1, 0]] - origin[..., [1, 0]]) * scale


def reconstruct_source(states, archive):
    """Return aligned flight identities and local points for each fitted seed."""
    trajectory = states['states_lat_lon_fl']
    times = states['time_s']
    run, aircraft = np.indices((trajectory.shape[0], trajectory.shape[2])).reshape(2, -1)
    selection = (archive['row_keys'][:, 2] == CADENCE_S) & (archive['row_keys'][:, 3] == HORIZON_S)
    np.testing.assert_array_equal(archive['row_keys'][selection, :2], np.column_stack((run, aircraft)))
    issue = trajectory[run, index_at(times, ISSUE_S), aircraft]
    previous = trajectory[run, index_at(times, ISSUE_S - CADENCE_S), aircraft]
    endpoint = trajectory[run, index_at(times, ISSUE_S + HORIZON_S), aircraft]
    np.testing.assert_array_equal(archive['origin_lat_lon_fl'][selection], issue)
    np.testing.assert_array_equal(archive['endpoint_lat_lon_fl'][selection], endpoint)
    scale = local_scale(issue)

    # The two-report extrapolation determines the along-track axis. Its
    # counterclockwise unit normal is the second axis stored in the archive.
    cv = -east_north(previous, issue, scale) * HORIZON_S / CADENCE_S
    along = cv / np.linalg.norm(cv, axis=-1, keepdims=True)
    cross = along[:, ::-1] * [-1, 1]
    basis = np.stack((along, cross), axis=-1)
    np.testing.assert_allclose(basis, archive['heading_basis_east_north'][selection], atol=1e-12)
    np.testing.assert_allclose(
        np.einsum('nd,ndk->nk', east_north(endpoint, issue, scale), basis),
        archive['truth_heading_m'][selection],
        atol=1e-8,
    )
    archived_cv = np.einsum('sfk,fdk->sfd', archive[CV_KEY][:, selection, 0], basis)
    np.testing.assert_allclose(archived_cv[0], cv, atol=1e-8)
    flow = np.einsum('sfk,fdk->sfd', archive[FLOW_KEY][:, selection].mean(axis=2), basis)
    return run, aircraft, issue, scale, {'flow': flow, 'constant_velocity': cv[None, ...]}


def planar_errors(points, truth):
    # Keep each seed's mean point intact through the Euclidean norm.
    return np.linalg.norm(points[:, None, :, :] - truth[None, :, :, :], axis=-1)


def geodesic_errors(points, endpoint, issue, scale):
    """Use WGS84 distance between the same predicted and realized endpoints."""
    predicted = points / scale + issue[:, [1, 0]]
    seed_count = predicted.shape[0]
    truth_count, flight_count = endpoint.shape[:2]
    prediction_shape = (seed_count, truth_count, flight_count)
    lon = np.broadcast_to(predicted[:, None, :, 0], prediction_shape).copy()
    lat = np.broadcast_to(predicted[:, None, :, 1], prediction_shape).copy()
    true_lon = np.broadcast_to(endpoint[None, :, :, 1], prediction_shape).copy()
    true_lat = np.broadcast_to(endpoint[None, :, :, 0], prediction_shape).copy()
    return WGS84.inv(lon, lat, true_lon, true_lat)[2]


def symmetric_mixture(cell, accuracy):
    """Equal truth prevalence and a common sensitivity and specificity."""
    quiet, false_alarm, missed, detected = cell
    return (accuracy * (quiet + detected) + (1 - accuracy) * (false_alarm + missed)) / 2


def paired_summary(base, warning, boundaries, profiles, bootstrap):
    no_warning = base.copy()
    np.testing.assert_array_equal(no_warning, base)
    # Axis order is (seed, realized truth, issued signal, flight).
    error = np.stack((no_warning, warning), axis=2)
    delta = error - base[:, :, None, :]
    delta = delta.reshape((delta.shape[0], len(CELLS), delta.shape[-1]))
    cell = delta.mean(axis=(0, 2))
    primary_by_flight = symmetric_mixture(delta.mean(axis=0), 0.75)
    rng = np.random.default_rng(bootstrap['seed'])
    draws = []
    groups = {}
    for boundary in np.unique(boundaries):
        within = boundaries == boundary
        means = np.asarray([
            primary_by_flight[within & (profiles == profile)].mean() for profile in np.unique(profiles[within])
        ])
        draws.append(rng.choice(means, size=(bootstrap['bootstrap_draws'], len(means))).mean(axis=1))
        groups[boundary] = float(means.mean())
    boot = np.stack(draws).mean(axis=0)
    mean_base = base.mean(axis=(0, 2))
    at_zero, at_one = (float(symmetric_mixture(cell, p)) for p in (0, 1))
    intercept = at_zero / (at_zero - at_one) if at_zero != at_one else None
    return {
        'cell_persistence_m': dict(zip(CELLS, np.repeat(mean_base, 2).tolist(), strict=True)),
        'cell_error_m': dict(zip(CELLS, error.mean(axis=(0, 3)).ravel().tolist(), strict=True)),
        'cell_delta_m': dict(zip(CELLS, cell.tolist(), strict=True)),
        'primary_delta_by_seed': symmetric_mixture(delta.mean(axis=-1).T, 0.75).tolist(),
        'mixture_persistence_m': float(mean_base.mean()),
        'mixture_issued_m': {str(p): float(symmetric_mixture(error.mean(axis=(0, 3)).ravel(), p))
                             for p in (0.5, 0.75, 1.0)},
        'mixture_delta_m': {str(p): float(symmetric_mixture(cell, p)) for p in (0.5, 0.75, 1.0)},
        'break_even_accuracy': intercept if intercept is not None and 0 <= intercept <= 1 else None,
        'profile_bootstrap_95_m': np.quantile(boot, [.025, .975]).tolist(),
        'boundary_primary_delta_m': groups,
    }


def check_original_hashes(path):
    manifest = read_json(path / 'source_manifest.json')
    hashes = {'source_protocol': sha256(path / 'protocol.json')}
    np.testing.assert_equal(hashes['source_protocol'], manifest['protocol_sha256'])
    for filename in ('states', 'forecasts'):
        hashes[filename] = sha256(path / f'{filename}.npz')
        np.testing.assert_equal(hashes[filename], manifest[filename + '_sha256'])
    return hashes



def reconstruct_gust_means(states, config):
    """Recreate simulator horizontal gust means from the registered seed streams."""
    weather = config['weather']
    step = config['clock']['step_s']
    issue, target = ISSUE_S // step, (ISSUE_S + HORIZON_S) // step
    persistence = np.exp(-step / weather['gust_correlation_seconds'])
    sigma = np.asarray(weather['gust_stationary_sd_mps'])
    gust_means = np.zeros((len(states['profile_index']), len(states['aircraft']), 2))
    for run, profile in enumerate(states['profile_index']):
        if states['weather'][run] != 'gusts':
            continue
        rng = np.random.default_rng(config['profile']['seeds'][profile])
        innovations = rng.normal(size=(target, len(states['aircraft']), len(sigma))) * sigma
        response = innovations[0]
        interval = np.empty_like(innovations[issue:])
        for update in range(1, target):
            response = persistence * response + np.sqrt(1 - persistence**2) * innovations[update]
            if update >= issue:
                interval[update - issue] = response
        gust_means[run] = interval[..., :2].mean(axis=0)
    return gust_means


def compare_scorecard(independent, published):
    for method, stats in independent.items():
        metric = method + '_endpoint_error_m' if method != 'wind_vector' else 'wind_vector_error_mps'
        for cell in CELLS:
            published_cell = published['four_cells'][cell.replace(' ', '_')][metric]
            for label, key in [('persistence_mean', 'cell_persistence_m'),
                               ('issued_mean', 'cell_error_m'),
                               ('issued_minus_persistence', 'cell_delta_m')]:
                np.testing.assert_allclose(published_cell[label], stats[key][cell], rtol=0, atol=1e-8)
        for accuracy, delta in stats['mixture_delta_m'].items():
            published_mixture = published['symmetric_accuracy'][accuracy][metric]
            np.testing.assert_allclose(published_mixture['persistence_mean'], stats['mixture_persistence_m'],
                                       rtol=0, atol=1e-8)
            np.testing.assert_allclose(published_mixture['issued_mean'], stats['mixture_issued_m'][accuracy],
                                       rtol=0, atol=1e-8)
            np.testing.assert_allclose(published_mixture['issued_minus_persistence'], delta, rtol=0, atol=1e-8)
        np.testing.assert_allclose(published['symmetric_accuracy']['0.75'][metric]['paired_profile_bootstrap_95'],
                                   stats['profile_bootstrap_95_m'], rtol=0, atol=1e-8)
        expected = published['break_even'][metric]['symmetric_accuracy']
        np.testing.assert_equal(expected is None, stats['break_even_accuracy'] is None)
        if expected is not None:
            np.testing.assert_allclose(expected, stats['break_even_accuracy'], rtol=0, atol=1e-10)


def audit(source, pairs):
    hashes = check_original_hashes(source)
    source_config = read_json(source / 'protocol.json')
    protocol = read_json(pairs / 'protocol.json')
    targets_path = pairs / 'reversal_targets.npz'
    targets = read_arrays(targets_path)
    states = read_arrays(source / 'states.npz')
    forecasts = read_arrays(source / 'forecasts.npz')
    receipt = read_json(pairs / 'simulation_receipt.json')
    np.testing.assert_equal(receipt['reversal_targets_sha256'], sha256(targets_path))
    np.testing.assert_equal(receipt['registered_protocol_sha256'], sha256(pairs / 'protocol.json'))
    np.testing.assert_equal(receipt['archived_states_sha256'], hashes['states'])
    run, aircraft, issue, scale, points = reconstruct_source(states, forecasts)
    np.testing.assert_equal(len(run), 128)
    for key in ('boundary_id', 'profile_index', 'weather', 'aircraft'):
        np.testing.assert_array_equal(targets[key], states[key])
    np.testing.assert_array_equal(targets['profile_seed'], np.asarray(source_config['profile']['seeds'])[
        states['profile_index']
    ])
    np.testing.assert_equal(targets['issue_s'], ISSUE_S)
    np.testing.assert_equal(targets['target_s'], ISSUE_S + HORIZON_S)
    prior = np.asarray(protocol['prior_wind_east_north_mps'])
    reversal = np.asarray(protocol['reversal_wind_east_north_mps'])
    warning = np.asarray(protocol['issued_warning_wind_east_north_mps'])
    quiet = np.asarray(protocol['no_warning_wind_east_north_mps'])
    np.testing.assert_array_equal(targets['prior_mean_wind_en_mps'], prior)
    np.testing.assert_array_equal(prior, quiet)
    np.testing.assert_array_equal(reversal, -prior)
    correction = (warning - prior) * HORIZON_S
    np.testing.assert_array_equal(correction, [-16200, 3600])

    clock = states['time_s']
    issue_index = index_at(clock, ISSUE_S)
    target_index = index_at(clock, ISSUE_S + HORIZON_S)
    np.testing.assert_array_equal(targets['no_reversal_target_lat_lon_fl'],
                                  states['states_lat_lon_fl'][:, target_index])
    np.testing.assert_equal(receipt['baseline_bytewise_full_path_frames_per_aircraft'], len(clock))
    np.testing.assert_equal(receipt['reversal_bytewise_prefix_frames_per_aircraft_including_issue'], issue_index + 1)
    np.testing.assert_equal(receipt['bytewise_identical_gust_updates_per_aircraft'], len(clock) - 1)
    np.testing.assert_equal(receipt['observed_horizontal_position_change_first_postissue_step_aircraft_count'], len(run))
    np.testing.assert_equal(receipt['checked_postissue_wind_updates_through_target_per_aircraft'],
                            target_index - issue_index)
    prefix_hash = hashlib.sha256(states['states_lat_lon_fl'][:, :issue_index + 1].tobytes()).hexdigest()
    for arm in ('baseline', 'reversal'):
        np.testing.assert_equal(receipt[arm + '_position_prefix_sha256'], prefix_hash)

    endpoints = np.stack([targets[arm + '_target_lat_lon_fl'][run, aircraft]
                          for arm in ('no_reversal', 'reversal')])
    actual = east_north(endpoints, issue, scale)
    displacement = actual[1] - actual[0]
    np.testing.assert_array_less(displacement[:, 0], 0)
    # A northward forcing shift need not give every route a northward endpoint
    # shift, because the paired tracks may turn at different times.
    np.testing.assert_array_less(0, displacement[:, 1].mean())
    np.testing.assert_array_equal(endpoints[0, :, 2], endpoints[1, :, 2])
    bearings = {row['id']: row['bearing_deg'] for row in source_config['aircraft']}
    directions = np.array([{90: 'eastbound', 270: 'westbound'}[bearings[name]]
                           for name in states['aircraft'][aircraft]])
    heading_sign = np.where(directions == 'eastbound', 1, -1)
    np.testing.assert_array_less(0, heading_sign * points['constant_velocity'][0, :, 0])
    np.testing.assert_array_less(0, heading_sign * actual[:, :, 0])

    gust_means = reconstruct_gust_means(states, source_config)[run, aircraft]
    realized = np.stack([targets[arm + '_mean_wind_en_mps'][run, aircraft]
                         for arm in ('no_reversal', 'reversal')])
    np.testing.assert_allclose(realized, np.stack((prior + gust_means, reversal + gust_means)), atol=1e-12, rtol=0)
    baselines = {method: planar_errors(estimates, actual) for method, estimates in points.items()}
    warnings = {method: planar_errors(estimates + correction, actual) for method, estimates in points.items()}
    baselines['wind_vector'] = np.linalg.norm(realized - prior, axis=-1)[None]
    warnings['wind_vector'] = np.linalg.norm(realized - warning, axis=-1)[None]
    for method, estimates in points.items():
        np.testing.assert_array_equal(estimates + (quiet - prior) * HORIZON_S, estimates)
    labels = {key: states[key][run] for key in ('boundary_id', 'profile_index', 'weather')}
    bootstrap = source_config['paired_uncertainty']

    def summaries(mask):
        return {method: paired_summary(base[..., mask], warnings[method][..., mask],
                                      labels['boundary_id'][mask], labels['profile_index'][mask], bootstrap)
                for method, base in baselines.items()}

    all_stats = summaries(np.ones(len(run), dtype=bool))
    reported = read_json(pairs / 'results.json')
    np.testing.assert_equal(reported['input_sha256'], {
        'states': hashes['states'], 'forecasts': hashes['forecasts'],
        'protocol': sha256(pairs / 'protocol.json'), 'targets': sha256(targets_path),
        'simulation_receipt': sha256(pairs / 'simulation_receipt.json'),
    })
    np.testing.assert_array_equal(reported['warning_displacement_east_north_m'], correction)
    compare_scorecard(all_stats, reported['overall'])
    for axis, groups in {'boundary': labels['boundary_id'], 'direction': directions,
                         'wind_regime': labels['weather']}.items():
        for group in np.unique(groups):
            compare_scorecard(summaries(groups == group), reported['subgroups'][axis][group])

    methods = {}
    for method, estimates in points.items():
        methods[method] = {
            'planar': all_stats[method],
            'wgs84_endpoint_distance': paired_summary(
                geodesic_errors(estimates, endpoints, issue, scale),
                geodesic_errors(estimates + correction, endpoints, issue, scale),
                labels['boundary_id'], labels['profile_index'], bootstrap,
            ),
        }
    return {
        'status': 'passed',
        'cases': len(run),
        'inputs_sha256': {**hashes, 'targets': sha256(targets_path), 'results': sha256(pairs / 'results.json')},
        'exact_archived_no_reversal_endpoints': True,
        'exact_quiet_forecast_identity': True,
        'baseline_and_reversal_receipt_prefix_sha256_matches_archived_positions': True,
        'archived_prefix_sha256': prefix_hash,
        'simulation_receipt_prefix_frames_per_aircraft_including_issue': int(issue_index + 1),
        'frozen_forecast_seed_order': source_config['source_model']['seeds'],
        'issued_correction_east_north_m': correction.tolist(),
        'reversal_displacement_east_bounds_m': [float(displacement[:, 0].min()), float(displacement[:, 0].max())],
        'reversal_displacement_north_bounds_m': [float(displacement[:, 1].min()), float(displacement[:, 1].max())],
        'reversals_with_northward_truth_endpoint_shift': int(np.count_nonzero(displacement[:, 1] > 0)),
        'direction_average_truth_displacement_east_north_m': {
            group: displacement[directions == group].mean(axis=0).tolist() for group in np.unique(directions)
        },
        'published_checks': 'All overall and subgroup cell means, three mixtures, break-even estimates, and primary bootstrap intervals agree.',
        'methods': methods,
        'wind_vector_error_mps': {key.removesuffix('_m') + '_mps' if key.endswith('_m') else key: value
                                  for key, value in all_stats['wind_vector'].items()},
    }

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pairs', type=Path, nargs='?', default=PAIRS)
    parser.add_argument('--source', type=Path, default=SOURCE)
    args = parser.parse_args()
    result = audit(args.source, args.pairs)
    (args.pairs / 'audit.json').write_text(json.dumps(result, indent=2, allow_nan=False) + '\n')
    print(json.dumps({method: row['planar']['mixture_delta_m']['0.75']
                      for method, row in result['methods'].items()}))


if __name__ == '__main__':
    main()
