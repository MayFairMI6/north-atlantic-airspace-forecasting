"""SUBSTANTIVE: prepare and verify the fixed-clock boundary report-age comparison offline."""

import argparse
import hashlib
from itertools import product
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
import torch

from boundary_age_geometry import (
    ARC_KM_PER_DEGREE,
    correction_center_to_east_north,
    east_north_to_boundary_xy,
    heading_to_east_north,
    lat_lon_to_boundary_xy,
    signed_distance,
)
import pilot_openai_report_age as pilot
from score_oceanic_twin_cadence import digest, east_north, freeze_model, load_protocol


OUT = pilot.ARCHIVE.with_name('boundary_age_v1')
RELIABILITY = pilot.ARCHIVE.with_name('openai_report_age_2048_v1')
SELECTION_PATH = RELIABILITY / 'next_profiles.json'
VARIANTS = ('concise', 'examples')
TRACK_STRIDE_SECONDS = 10


def load_json(path):
    return json.loads(path.read_text())


def write_frozen_json(path, value):
    """Publish complete bytes atomically and preserve an existing frozen result."""
    payload = (json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + '\n').encode()
    if path.exists():
        if path.read_bytes() != payload:
            raise ValueError(f'Existing result differs from prepared data: {path}')
    else:
        with NamedTemporaryFile(dir=path.parent, delete=False) as file:
            file.write(payload)
        Path(file.name).replace(path)
    return hashlib.sha256(payload).hexdigest()


def check_selection(selection, config):
    if (
        selection['issue_min'] != config['clock']['cutoff_s'] / 60
        or selection['target_min'] != 30
        or tuple(selection['report_ages_min']) != pilot.AGES
        or tuple(selection['prompt_versions']) != VARIANTS
        or selection['model'] != pilot.MODEL
        or selection['reasoning_effort'] != 'low'
        or selection['max_output_tokens'] != 2048
    ):
        raise ValueError('Saved design differs from the report-age protocol')
    seeds = config['profile']['seeds']
    available = set(range(1, len(seeds)))
    for group, boundary in zip(selection['groups'], config['boundaries'], strict=True):
        boundary_id = boundary['id']
        profile = min(available, key=lambda i: hashlib.sha256(f'openai-age-next-v1|{boundary_id}|{i}'.encode()).digest())
        if (
            group['boundary'] != boundary_id
            or group['profile_index'] != profile
            or group['profile_seed'] != seeds[profile]
            or set(group['weather']) != set(config['weather']['arms'])
            or group['aircraft'] != [a['id'] for a in config['aircraft']]
        ):
            raise ValueError('Saved whole-profile selection failed its reproducibility check')
        available.remove(profile)


def exact_indices(clock_s, seconds):
    indices = np.searchsorted(clock_s, seconds)
    if np.any(indices >= len(clock_s)):
        raise ValueError('Requested report is outside the simulator clock')
    np.testing.assert_array_equal(clock_s[indices], seconds)
    return indices


def report_forecasts(clock_s, prefix, issue_min, target_min, age_min, fitted):
    """Build request features and controls using a prefix censored at the latest report."""
    minutes = issue_min - age_min - np.array([10, 5, 0])
    if clock_s[-1] != minutes[-1] * 60 or len(prefix) != len(clock_s) or minutes[-1] > issue_min:
        raise ValueError('Forecast construction requires observations capped at the latest report')
    reports = prefix[exact_indices(clock_s, minutes * 60)]
    if not np.isfinite(reports).all():
        raise ValueError('A requested report is nonfinite')
    local_xy = east_north(reports, reports[-1]) / 1000
    inputs, cv, basis = pilot.features(minutes, local_xy, issue_min, target_min)
    local = pilot.local_predictions(minutes, local_xy, target_min, fitted)
    return reports, inputs, cv, basis, local


def forecast_with_poisoning_check(clock_s, states, issue_min, target_min, age_min, fitted):
    allowed = clock_s <= (issue_min - age_min) * 60
    baseline = report_forecasts(clock_s[allowed], states[allowed], issue_min, target_min, age_min, fitted)
    poisoned = states.copy()
    poisoned[~allowed] = np.nan
    checked = report_forecasts(clock_s[allowed], poisoned[allowed], issue_min, target_min, age_min, fitted)
    for i in (0, 2, 3):
        np.testing.assert_array_equal(baseline[i], checked[i])
    if baseline[1] != checked[1]:
        raise ValueError('Changing unobserved states changed request features')
    for name, draws in baseline[4].items():
        np.testing.assert_array_equal(draws, checked[4][name])
    return baseline


def checked_body(inputs, demos, variant, age, output_limit):
    body = pilot.request_body(inputs, demos if variant == 'examples' else [])
    body['max_output_tokens'] = output_limit
    pilot_request = load_json(RELIABILITY / f'{variant}_{age}m.request.json')
    shape = {key: value for key, value in body.items() if key != 'input'}
    pilot_shape = {key: value for key, value in pilot_request.items() if key != 'input'}
    if shape != pilot_shape or json.loads(pilot_request['input']).keys() != inputs.keys():
        raise ValueError('Request shape or frozen prompt differs from the pilot')
    return body


def frozen_baselines(case, local, radii, seeds):
    estimates = {}
    for method, draws in local.items():
        if draws.shape[1] != 1 or not np.isfinite(draws).all():
            raise ValueError(f'Invalid local forecasts for {method}')
        forecasts = []
        for seed, mean, radius in zip(seeds[method], draws[:, 0].mean(axis=1) / 1000,
                                      np.ravel(radii[method]) / 1000, strict=True):
            center = heading_to_east_north(case, mean)
            boundary_xy = east_north_to_boundary_xy(case, center)
            if not np.isfinite(radius) or radius < 0:
                raise ValueError(f'Invalid frozen calibration radius for {method}')
            forecasts.append(dict(seed=seed, center_along_left_km=mean.tolist(), center_east_north_km=center,
                                  center_boundary_xy_km=boundary_xy, signed_distance_km=signed_distance(case, boundary_xy),
                                  radius80_km=float(radius)))
        estimates[method] = forecasts
    return estimates


def prepare(selection, config, manifest, output):
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    fitted, radii, source_hashes, calibration_diff = freeze_model(config)
    source_model = config['source_model']
    seeds = dict(two_report_constant_velocity=[None], source_residual_resampling=[source_model['sample_seed']],
                 source_heading_aligned_flow=source_model['seeds'])
    demos = pilot.examples()
    request_bodies, cases, plot_tracks = {}, [], []
    issue, target = selection['issue_min'], selection['target_min']
    with np.load(pilot.ARCHIVE / 'states.npz') as archive:
        times, all_states = archive['time_s'], archive['states_lat_lon_fl']
        clock = config['clock']
        np.testing.assert_array_equal(times, np.arange(0, clock['duration_s'] + 1, clock['step_s']))
        if all_states.shape != (manifest['expected_run_count'], len(times), len(config['aircraft']), 3):
            raise ValueError('Archived position shape differs from the simulator design')
        issue_i, target_i = exact_indices(times, [issue * 60, target * 60])
        tick = times % TRACK_STRIDE_SECONDS == 0
        roster = archive['aircraft'].tolist()
        for boundary, group in zip(config['boundaries'], selection['groups'], strict=True):
            for weather, aircraft in product(group['weather'], group['aircraft']):
                run, = np.flatnonzero((archive['boundary_id'] == boundary['id']) &
                                      (archive['profile_index'] == group['profile_index']) &
                                      (archive['weather'] == weather))
                plane = roster.index(aircraft)
                states = all_states[run, :, plane]
                crossing_s = float(archive['crossing_s'][run, plane])
                direction = next(a['bearing_deg'] for a in config['aircraft'] if a['id'] == aircraft)
                if direction not in (90, 270):
                    raise ValueError('An aircraft has no configured side of approach')
                key = f"{boundary['id']}__p{group['profile_index']}__{weather}__{aircraft}"
                geometry = dict(flight_id=key, boundary_id=boundary['id'], profile_index=group['profile_index'],
                                profile_seed=group['profile_seed'], weather=weather, aircraft=aircraft,
                                direction='eastbound' if direction == 90 else 'westbound',
                                destination_sign=1 if direction == 90 else -1,
                                boundary_lat_deg=boundary['latitude_deg'], boundary_lon_deg=boundary['longitude_deg'])
                truth = states[target_i]
                projected = lat_lon_to_boundary_xy(geometry, truth[:2])
                signed = signed_distance(geometry, projected)
                if not (signed_distance(geometry, lat_lon_to_boundary_xy(geometry, states[issue_i, :2])) < 0
                        and np.sign(signed) == np.sign(target * 60 - crossing_s)):
                    raise ValueError('Meridian sign disagrees with the archived approach or crossing time')
                plot_tracks.append(dict(**geometry, crossing_s=crossing_s, states_lat_lon_fl=states[tick].tolist()))
                for age in selection['report_ages_min']:
                    observed, inputs, cv, basis, local = forecast_with_poisoning_check(times, states, issue, target, age, fitted)
                    _, _, request_basis = pilot.features(np.array(inputs['report_minutes']),
                                                         np.array(inputs['positions_east_north_km']), issue, target)
                    case_id = f'{key}__age{age:02d}'
                    origin = observed[-1]
                    truth_local = east_north(truth, origin) / 1000
                    case = dict(**geometry, case_id=case_id, age_min=age, issue_min=issue, target_min=target,
                                report_minutes=inputs['report_minutes'], report_lat_lon=observed[:, :2].tolist(),
                                origin_lat_lon=origin[:2].tolist(), heading_basis_east_north=basis.tolist(),
                                request_heading_basis_east_north=request_basis.tolist(), cv_east_north_km=cv.tolist(),
                                request_cv_east_north_km=inputs['constant_velocity_east_north_km'],
                                truth_lat_lon=truth[:2].tolist(), truth_east_north_km=truth_local.tolist(),
                                truth_boundary_xy_km=projected, truth_signed_distance_km=signed, crossing_s=crossing_s)
                    np.testing.assert_allclose(basis.T @ basis, np.eye(2), rtol=0, atol=1e-12)
                    np.testing.assert_allclose(east_north_to_boundary_xy(case, truth_local), projected, rtol=0, atol=1e-9)
                    np.testing.assert_allclose(correction_center_to_east_north(case, 0., 0.),
                                               case['request_cv_east_north_km'], rtol=0, atol=1e-12)
                    case['baselines'] = frozen_baselines(case, local, radii, seeds)
                    np.testing.assert_allclose(case['baselines']['two_report_constant_velocity'][0]['center_east_north_km'],
                                               cv, rtol=0, atol=1e-9)
                    case['request_ids'] = {variant: f'{case_id}__{variant}' for variant in VARIANTS}
                    for variant, request_id in case['request_ids'].items():
                        request_bodies[request_id] = checked_body(inputs, demos, variant, age, selection['max_output_tokens'])
                    cases.append(case)

    if len(request_bodies) != selection['requests'] or len(cases) * len(VARIANTS) != len(request_bodies):
        raise ValueError('Prepared experiment does not cover the saved sample exactly once')
    output.mkdir(parents=True, exist_ok=True)
    request_dir = output / 'requests'
    request_dir.mkdir(exist_ok=True)
    request_hashes = {request_id: write_frozen_json(request_dir / f'{request_id}.json', body)
                      for request_id, body in request_bodies.items()}
    tracks_hash = write_frozen_json(output / 'tracks.json', dict(schema_version=1, time_s=times[tick].tolist(),
                                                                tracks=plot_tracks))
    write_frozen_json(output / 'cases.json', dict(
        schema_version=1, selection=selection,
        geometry=dict(projection='Local east/north equirectangular about the protocol boundary coordinates',
                      arc_km_per_degree=ARC_KM_PER_DEGREE, boundary='Meridian at boundary_lon_deg',
                      signed_distance='Projected east distance, positive toward each aircraft destination',
                      forecast_frame='Latest-report latitude and longitude, with heading columns forward and left',
                      forecast_radius_frame='Circular disk in the latest-report east/north frame',
                      request_rounding='Coordinates in kilometres rounded to 5 decimals by the pilot',
                      track_stride_s=TRACK_STRIDE_SECONDS),
        provenance=dict(selection_sha256=digest(SELECTION_PATH), states_sha256=manifest['states_sha256'],
                        cadence_protocol_sha256=manifest['protocol_sha256'], tracks_sha256=tracks_hash,
                        source_forecasts_sha256=config['source_forecasts_sha256'], source_arrays_sha256=source_hashes,
                        maximum_source_calibration_difference_m=calibration_diff, future_state_poisoning_passed=True,
                        calibration='Frozen source-only 80% disks from the archived comparison',
                        calibration_radius80_km={method: (np.ravel(value) / 1000).tolist() for method, value in radii.items()},
                        calibration_seed_order=seeds),
        request_sha256=request_hashes, cases=cases,
    ))
    print(f'Prepared {len(cases)} windows, {len(plot_tracks)} tracks and {len(request_hashes)} immutable requests.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=OUT)
    args = parser.parse_args()
    selection = load_json(SELECTION_PATH)
    config = load_protocol()
    manifest = load_json(pilot.ARCHIVE / 'source_manifest.json')
    for key, file in [('states_sha256', 'states.npz'), ('protocol_sha256', 'protocol.json')]:
        if digest(pilot.ARCHIVE / file) != manifest[key]:
            raise ValueError(f'Archive failed hash check for {file}')
    check_selection(selection, config)
    prepare(selection, config, manifest, args.out)


if __name__ == '__main__':
    main()
