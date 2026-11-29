"""SUBSTANTIVE: native Bluebird wind-aware baseline and synthetic traffic checks."""

import argparse
import json
from pathlib import Path

import numpy as np
from bluebird_dt.core import Aircraft, Airspace, Area, Fixes, Pos2D, Pos3D, Route, Sector, Volume, WindField
from bluebird_dt.predictor.simple_predictor import SimplePredictor
from bluebird_dt.scenario_manager import Custom

from run_jfk_weather_scenarios import GustPredictor, TerminalWind, gust_paths

METRES_PER_DEGREE = np.pi * 6_371_000 / 180
MPS_PER_KNOT = 1852 / 3600
HISTORY = np.arange(-50, 1, 10)


def speed(history):
    # Least squares over all six observations with a free intercept. Forecasts
    # anchor the resulting velocity at the measured cutoff, not the fitted intercept.
    centered = HISTORY - HISTORY.mean()
    return np.einsum('t,...td->...d', centered, history) / (centered @ centered)


def fields(directory, field_type=WindField):
    with np.load(directory / 'weather.npz') as w:
        return {int(t): field_type(u_comp=u, v_comp=v, pressure_array=w['pressure_pa'],
                                   lat_array=w['latitude'], lon_array=w['longitude'], interpolation_method='trilinear')
                for t, u, v in zip(w['time_s'], w['u'], w['v'], strict=True)}


def frame_at(cutoff, weather):
    return weather[(int(cutoff) // 21600 - 1) * 21600]


def bluebird(data, weather):
    paths, context = [], []
    rollout = SimplePredictor(5., 2.)
    for index, origin in enumerate(data['origin_lat_lon_ft']):
        latitude, longitude, elevation = origin
        east_scale = METRES_PER_DEGREE * np.cos(np.deg2rad(latitude))
        fld = frame_at(data['cutoff'][index], weather)
        observed_velocity = speed(data['history'][index])
        # Use the concurrent local wind to decompose the *observed* ground
        # velocity. Updating wind through rollout then tests its spatial gradient.
        v = fld.get_wind_vector(elevation / 100, latitude, longitude)
        ground = observed_velocity[:2]
        relative_air = ground - [v.u_comp, v.v_comp]
        heading = np.degrees(np.arctan2(*relative_air)) % 360
        a = Aircraft(lat=latitude, lon=longitude, fl=elevation / 100, heading=heading,
                     selected_fl=elevation / 100, callsign='REPLAY', flight_plan=None)
        a.on_route = False
        a.selected_instructions.cas = np.linalg.norm(relative_air) / MPS_PER_KNOT
        p = rollout.predict_trajectory(a, 180, wind_field=fld)
        sampled = p[5::6]
        paths.append([[(x.lon - longitude) * east_scale, (x.lat - latitude) * METRES_PER_DEGREE,
                       (x.fl * 100 - elevation) * .3048] for x in sampled])
        gradient_at = fld.get_wind_vector(elevation / 100, latitude + 120 * ground[1] / METRES_PER_DEGREE,
                                            longitude + 120 * ground[0] / east_scale)
        gradient = np.array((gradient_at.u_comp - v.u_comp, gradient_at.v_comp - v.v_comp))
        context.append([v.u_comp / 30, v.v_comp / 30, np.dot(gradient, ground) / np.linalg.norm(ground) / 3])
    return np.asarray(paths), np.asarray(context)


def simulate(directory, first_cutoff):
    # A common research clock and four scripted routes. This is synthetic traffic,
    # even though the wind field is taken from the matched environmental archive.
    cases = {
        'EAST1': ((49., -15.8), (50., -12.), (50.6, -7.5), 350),
        'EAST2': ((51., -16.8), (51.7, -12.), (52.2, -7.5), 390),
        'WEST1': ((50.5, -8.4), (51., -12.), (51.3, -16.9), 360),
        'WEST2': ((52.1, -8.2), (52.5, -12.), (53., -17.0), 380),
    }
    area = Area([Pos2D(lat, lon) for lat, lon in ((45,-20),(45,-5),(56,-5),(56,-20))])
    seconds = 1800
    settings = {'seconds': seconds, 'wind_update_seconds': 2, 'aircraft': cases, 'gust_stationary_sd_mps': [2, 2, 1],
                'gust_correlation_seconds': 6}
    winds = fields(directory, field_type=TerminalWind)
    fixed = frame_at(first_cutoff, winds)
    traces = {}
    for regime in ('mean_wind', 'mean_wind_and_gusts'):
        results = []
        for seed in (17, 29, 41):
            fixes = {f'{tag}{i}': Pos2D(*point) for tag, params in cases.items() for i, point in enumerate(params[:3])}
            airspace = Airspace({'ATLANTIC': Sector([Volume(area, 270, 430)])}, Fixes(fixes))
            routes = {tag: Route(filed=[f'{tag}{i}' for i in range(3)]) for tag in cases}
            sc = Custom(num_aircraft=0, airspace=airspace, routes=list(routes.values()), random_seed=seed,
                        fl_limits=(270, 430))
            for tag, (start, next_fix, _end, flight_level) in cases.items():
                heading = Pos2D(*start).bearing_to(Pos2D(*next_fix))
                sc.add_aircraft_with_coordinations(0, tag, Pos3D(*start, flight_level), heading, 455,
                                                  routes[tag], flight_level, flight_level, on_route=True)
            truth, forecast = fixed.model_copy(deep=True), fixed.model_copy(deep=True)
            predictor = GustPredictor(airspace.fixes, truth)
            manager = sc.create_env_manager(predictor=predictor)
            manager.environment.wind_field = truth
            manager.environment.forecast_wind_field = forecast
            sim = sc.to_simulator(predictor=predictor, env_manager=manager, use_wind=True, use_forecast=True,
                                 save_log_to_file=False, save_csv=False, autosave_interval=None, attach_context_to_logger=False)
            gusts = gust_paths(seed, settings, regime == 'mean_wind_and_gusts')
            result = []
            for second in range(0, settings['seconds'] + 1, 2):
                env = sim.manager.environment
                if env.time != second:
                    raise ValueError('Bluebird scenario clock drifted')
                result.append([[env.aircraft[k].lat, env.aircraft[k].lon, env.aircraft[k].fl] for k in cases])
                if second < settings['seconds']:
                    predictor.gust_by_aircraft = dict(zip(cases, gusts[second // 2], strict=True))
                    sim.evolve(2)
            results.append(result)
        traces[regime] = np.array(results)
    np.testing.assert_array_equal(traces['mean_wind'][:, 0], traces['mean_wind_and_gusts'][:, 0])
    if not np.isfinite(traces['mean_wind_and_gusts']).all():
        raise ValueError('Simulation generated a non-finite state')
    if np.allclose(traces['mean_wind'][:, -1], traces['mean_wind_and_gusts'][:, -1]):
        raise ValueError('Synthetic gusts failed to affect the result')
    times = np.arange(0, seconds + 1, 2)
    direction = np.array([1, 1, -1, -1])
    crossing_time = {}
    for regime, trace in traces.items():
        signed_lon = (trace[..., 1] + 11) * direction
        if np.any(signed_lon[:, 0] >= 0) or not np.all(signed_lon[:, -1] >= 0):
            raise ValueError('The synthetic scenario must bracket the 11°W crossing for every aircraft')
        crossing_time[regime] = np.empty((len(trace), len(cases)))
        for i, seed in enumerate(signed_lon):
            for j, path in enumerate(seed.T):
                right = np.flatnonzero(path >= 0)[0]
                crossing_time[regime][i, j] = times[right - 1] - 2 * path[right - 1] / (path[right] - path[right - 1])
    np.savez_compressed(directory / 'bluebird_synthetic.npz', time_s=times,
                        aircraft=list(cases), **traces)
    delta = traces['mean_wind_and_gusts'][:, -1] - traces['mean_wind'][:, -1]
    lat = traces['mean_wind'][:, -1, :, 0]
    horizontal = np.hypot(delta[..., 0], delta[..., 1] * np.cos(np.deg2rad(lat))) * METRES_PER_DEGREE
    print('Twelve aircraft per condition over three runs. Median endpoint shift:', float(np.median(horizontal)))
    (directory / 'bluebird_synthetic.json').write_text(json.dumps({'regimes': list(traces), 'seeds': [17, 29, 41],
        'observed_wind_time_utc': int((first_cutoff // 21600 - 1) * 21600), 'simulated_seconds': seconds,
        'aircraft_per_run': len(cases), 'median_horizontal_shift_m': float(np.median(horizontal)),
        'median_absolute_crossing_shift_s': float(np.median(np.abs(
            crossing_time['mean_wind_and_gusts'] - crossing_time['mean_wind']))),
        'median_absolute_vertical_shift_m': float(np.median(np.abs(delta[..., -1])) * 30.48),
        'aircraft': cases}, indent=2) + '\n')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    args = p.parse_args()
    weather = fields(args.directory)
    output = {}
    first_cutoff = None
    for name in ('development', 'calibration', 'test'):
        with np.load(args.directory / f'{name}.npz') as data:
            paths, context = bluebird(data, weather)
            output[f'{name}_paths'] = paths
            output[f'{name}_weather'] = context
            if first_cutoff is None:
                first_cutoff = int(data['cutoff'][0])
    if not all(np.isfinite(data).all() for data in output.values()):
        raise ValueError('A Bluebird forecast or weather vector is invalid')
    np.savez_compressed(args.directory / 'bluebird.npz', **output)
    simulate(args.directory, first_cutoff)


if __name__ == '__main__':
    main()
