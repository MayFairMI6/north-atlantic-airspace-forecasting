"""SUBSTANTIVE: rerun the archived cadence cohort with paired wind after issue."""

import hashlib
from importlib.metadata import version
from itertools import product
import json
from pathlib import Path
from tempfile import NamedTemporaryFile
from unittest.mock import patch

import numpy as np
from bluebird_dt.simulator import Simulator

from run_jfk_weather_scenarios import wind_field
from simulate_oceanic_twin_cadence import OUTPUT as CADENCE, load_protocol, profiles, simulate_run

OUTPUT = CADENCE.with_name('atlantic_wind_pair_v1')
REGISTERED_PROTOCOL_SHA256 = '8946a92d0cda8f4cad9ef4a6f1efea709033737694cd4fb6989bfdd20e8f160e'
ARCHIVED_STATES_SHA256 = '57d73a99a5d9f68697a4186f518184d13b75c04f4498facf34227b405d2efcfc'
ISSUE_S = 1200
TARGET_S = 1800


def verified_bytes(path, digest):
    payload = path.read_bytes()
    if hashlib.sha256(payload).hexdigest() != digest:
        raise ValueError(f'Unexpected source digest for {path}')
    return payload


def require_same_bytes(actual, expected, description):
    if (actual.shape != expected.shape or actual.dtype != expected.dtype
            or actual.tobytes() != expected.tobytes()):
        raise ValueError(f'{description} differs bytewise')


def run_branch(config, boundary, profile, weather, aircraft_ids, reversal_wind=None):
    original_evolve = Simulator.evolve
    interval_gusts, interval_winds = [], []
    step = config['clock']['step_s']
    update_count = config['clock']['duration_s'] // step
    aircraft_ids = aircraft_ids.tolist()

    def evolve(sim, delta):
        env = sim.manager.environment
        second = env.time
        predictor = sim.predictor
        forecast_field = env.forecast_wind_field
        if predictor is not sim.manager.predictor or predictor.truth_field is not env.wind_field:
            raise ValueError('Bluebird simulator and gust predictor must share the truth wind')
        if second != len(interval_gusts) * step or delta != step:
            raise ValueError(f'Unexpected forcing interval at second {second}')

        if reversal_wind is not None and second == ISSUE_S:
            # The cadence runner has already recorded the issue position. The new
            # field first drives [1200, 1202) and is kept through the target.
            env.wind_field = wind_field(reversal_wind, (0., 0.))
            predictor.truth_field = env.wind_field

        gust = np.array([predictor.gust_by_aircraft[callsign] for callsign in aircraft_ids])
        # The horizontal truth field is spatially uniform and this gust is held
        # over both one-second Bluebird integrations inside a two-second update.
        base_vectors = [
            env.wind_field.get_wind_vector(a.fl, a.lat, a.lon)
            for a in (env.aircraft[callsign] for callsign in aircraft_ids)
        ]
        base_en = np.array([(v.u_comp, v.v_comp) for v in base_vectors])
        interval_gusts.append(gust)
        interval_winds.append(base_en + gust[:, :2])
        result = original_evolve(sim, delta)
        if sim.manager.environment.forecast_wind_field is not forecast_field:
            raise ValueError('Bluebird forecast wind field changed during a truth update')
        return result

    # Scope the forcing hook to a single simulator run. Reuse the archived
    # simulator's design, spawn logic, forecast wind model, and gust generator.
    with patch.object(Simulator, 'evolve', evolve):
        times, states, crossings = simulate_run(config, boundary, profile, weather)
    if len(interval_winds) != update_count:
        raise ValueError('Missing modeled wind intervals')
    return times, states, crossings, np.stack(interval_gusts), np.stack(interval_winds)


def main():
    if version('bluebird-dt') != '0.4.0':
        raise ValueError('This receipt requires Bluebird DT 0.4.0')
    registered = json.loads(verified_bytes(OUTPUT / 'protocol.json', REGISTERED_PROTOCOL_SHA256))
    config = load_protocol()
    states_path = CADENCE / 'states.npz'
    verified_bytes(states_path, ARCHIVED_STATES_SHA256)
    prior_wind = np.asarray(registered['prior_wind_east_north_mps'], dtype=float)
    reversal_wind = np.asarray(registered['reversal_wind_east_north_mps'], dtype=float)
    np.testing.assert_array_equal(prior_wind, config['weather']['background_east_north_mps'])
    np.testing.assert_array_equal(reversal_wind, -prior_wind)
    if config['clock']['cutoff_s'] != ISSUE_S:
        raise ValueError('Cadence issue does not match the registered issue')

    with np.load(states_path, allow_pickle=False) as archive:
        metadata = {key: archive[key] for key in ('boundary_id', 'profile_index', 'weather', 'aircraft')}
        np.testing.assert_array_equal(metadata['aircraft'], [a['id'] for a in config['aircraft']])
        time_s = archive['time_s']
        states = archive['states_lat_lon_fl']
        crossings = archive['crossing_s']
    boundaries = {boundary['id']: boundary for boundary in config['boundaries']}
    scenario_profiles = profiles(config)
    case_keys = list(zip(metadata['boundary_id'], metadata['profile_index'], metadata['weather'], strict=True))
    expected_keys = list(product(boundaries, range(len(scenario_profiles)), config['weather']['arms']))
    if case_keys != expected_keys or states.shape != (32, len(time_s), 4, 3):
        raise ValueError('Archived cohort or run order differs from the registered design')
    step = config['clock']['step_s']
    issue, target = np.searchsorted(time_s, [ISSUE_S, TARGET_S])
    np.testing.assert_array_equal(time_s[issue:target + 1], np.arange(ISSUE_S, TARGET_S + 1, step))

    reversal_targets, baseline_mean, reversal_mean, seeds = [], [], [], []
    baseline_prefix_digest = hashlib.sha256()
    reversal_prefix_digest = hashlib.sha256()
    first_step_count = 0
    for run, (boundary_id, profile_index, weather) in enumerate(case_keys):
        boundary = boundaries[boundary_id]
        profile = scenario_profiles[profile_index]
        seeds.append(profile[-1])
        context = f'{boundary_id}/{profile_index}/{weather}'
        baseline_clock, baseline, baseline_crossings, baseline_gust, baseline_wind = run_branch(
            config, boundary, profile, weather, metadata['aircraft'])
        reversal_clock, reversal, _, reversal_gust, changed_wind = run_branch(
            config, boundary, profile, weather, metadata['aircraft'], reversal_wind)

        require_same_bytes(baseline_clock, time_s, f'{context} baseline clock')
        require_same_bytes(reversal_clock, time_s, f'{context} reversal clock')
        require_same_bytes(baseline, states[run], f'{context} baseline full path')
        require_same_bytes(baseline_crossings, crossings[run], f'{context} baseline crossings')
        require_same_bytes(reversal[:issue + 1], states[run, :issue + 1], f'{context} reversal prefix')
        require_same_bytes(reversal[..., 2], baseline[..., 2], f'{context} pressure altitude path')
        baseline_prefix_digest.update(baseline[:issue + 1].tobytes())
        reversal_prefix_digest.update(reversal[:issue + 1].tobytes())
        require_same_bytes(reversal_gust, baseline_gust, f'{context} full gust realization')
        require_same_bytes(changed_wind[:issue], baseline_wind[:issue], f'{context} pre-issue wind')
        np.testing.assert_allclose(
            changed_wind[issue:target] - baseline_wind[issue:target],
            np.broadcast_to(reversal_wind - prior_wind, changed_wind[issue:target].shape),
            atol=1e-12, rtol=0,
            err_msg=f'{context} interval wind shift',
        )
        first_step_changed = np.any(reversal[issue + 1, :, :2] != baseline[issue + 1, :, :2], axis=-1)
        if not np.all(first_step_changed):
            raise ValueError(f'{context} did not change every postissue aircraft position')
        first_step_count += np.count_nonzero(first_step_changed)

        reversal_targets.append(reversal[target])
        # Equal-width samples are the time-weighted wind over [issue, target).
        baseline_mean.append(np.mean(baseline_wind[issue:target], axis=0))
        reversal_mean.append(np.mean(changed_wind[issue:target], axis=0))
        print(f'{context}: full baseline, issue prefix, and paired winds verified', flush=True)

    target_path = OUTPUT / 'reversal_targets.npz'
    with NamedTemporaryFile(dir=OUTPUT, suffix='.npz', delete=False) as temp:
        np.savez_compressed(
            temp, **metadata, profile_seed=seeds,
            issue_s=ISSUE_S, target_s=TARGET_S,
            prior_mean_wind_en_mps=prior_wind,
            no_reversal_target_lat_lon_fl=states[:, target],
            reversal_target_lat_lon_fl=np.stack(reversal_targets),
            no_reversal_mean_wind_en_mps=np.stack(baseline_mean),
            reversal_mean_wind_en_mps=np.stack(reversal_mean),
        )
    Path(temp.name).replace(target_path)

    receipt = {
        'bluebird_dt_version': version('bluebird-dt'),
        'reference_install_commit': 'd25de6ced993f0e3e1b0a9e07d3b57d9fdd38959',
        'numpy_version': np.__version__,
        'pyproj_version': version('pyproj'),
        'registered_protocol_sha256': REGISTERED_PROTOCOL_SHA256,
        'archived_states_sha256': ARCHIVED_STATES_SHA256,
        'reversal_targets_sha256': hashlib.sha256(target_path.read_bytes()).hexdigest(),
        'issue_s': ISSUE_S,
        'target_s': TARGET_S,
        'forcing_step_s': step,
        'run_count': len(case_keys),
        'aircraft_count': len(case_keys) * len(metadata['aircraft']),
        'baseline_bytewise_full_path_frames_per_aircraft': len(time_s),
        'baseline_bytewise_crossings': True,
        'reversal_bytewise_prefix_frames_per_aircraft_including_issue': int(issue + 1),
        'baseline_position_prefix_sha256': baseline_prefix_digest.hexdigest(),
        'reversal_position_prefix_sha256': reversal_prefix_digest.hexdigest(),
        'position_prefix_sha256_encoding': 'Raw C-order archived float64 array bytes, through issue inclusive.',
        'identical_bytewise_pressure_altitude_frames_per_aircraft': len(time_s),
        'bytewise_identical_gust_updates_per_aircraft': len(time_s) - 1,
        'checked_postissue_wind_updates_through_target_per_aircraft': int(target - issue),
        'observed_horizontal_position_change_first_postissue_step_aircraft_count': int(first_step_count),
        'interval_mean_wind': 'Arithmetic mean of 2 s total horizontal winds on [1200 s, 1800 s).',
        'array_axes': 'Archived run order, archived aircraft order, then component (where applicable).',
        'position_components': ['latitude degrees', 'longitude degrees', 'pressure flight level'],
        'wind_components': ['east m/s', 'north m/s'],
    }
    receipt_path = OUTPUT / 'simulation_receipt.json'
    with NamedTemporaryFile(dir=OUTPUT, mode='w', suffix='.json', delete=False) as temp:
        json.dump(receipt, temp, indent=2, allow_nan=False)
        temp.write('\n')
    Path(temp.name).replace(receipt_path)


if __name__ == '__main__':
    main()
