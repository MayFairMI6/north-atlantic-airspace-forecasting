"""SUBSTANTIVE: paired Bluebird approach and initial-climb weather stress runs."""

import argparse
import json
import math
from pathlib import Path

import numpy as np
from bluebird_dt.core import Pos3D, WindField
from bluebird_dt.core.wind import WindVector
from bluebird_dt.predictor.simple_predictor import SimplePredictor
from bluebird_dt.scenario_manager import Custom
from pydantic import PrivateAttr

from check_jfk_corridor_bluebird import METRES_PER_FL, make_airspace, to_local

ROOT = Path(__file__).resolve().parents[1]
CORRIDORS = ROOT / 'outputs/forecast_pilot/jfk_corridor_twin_v1/corridor_geometry.json'
SETTINGS = ROOT / 'docs/jfk_weather_scenarios.json'


class TerminalWind(WindField):
    """Project-local horizontal wind, using pressure altitude as a height proxy."""

    _shear: tuple[float, float] = PrivateAttr(default=(0., 0.))
    _gust: tuple[float, float] = PrivateAttr(default=(0., 0.))

    def get_wind_vector(self, flight_level, latitude, longitude):
        base = super().get_wind_vector(flight_level, latitude, longitude)
        # The scripted slope stops increasing above 1.5 km of pressure altitude.
        height_km = min(1.5, max(0., flight_level * METRES_PER_FL / 1000))
        return WindVector(u_comp=base.u_comp + self._shear[0] * height_km + self._gust[0],
                          v_comp=base.v_comp + self._shear[1] * height_km + self._gust[1])


class GustPredictor(SimplePredictor):
    """Superimpose a simple gust velocity on Bluebird's kinematic aircraft model."""

    def __init__(self, fixes, truth_field):
        super().__init__(1.0, 0.2, fixes)
        self.truth_field = truth_field
        self.gust_by_aircraft = {}

    def update_aircraft_state(self, aircraft, time_evolve, wind_field):
        if wind_field is not self.truth_field:
            # A forecast sees the forecast wind field, never the realized gust innovation.
            return super().update_aircraft_state(aircraft, time_evolve, wind_field)
        east, north, up = self.gust_by_aircraft.get(aircraft.callsign, (0., 0., 0.))
        self.truth_field._gust = (east, north)
        try:
            super().update_aircraft_state(aircraft, time_evolve, wind_field)
        finally:
            self.truth_field._gust = (0., 0.)
        # Bluebird has no vertical wind component. This is a point-mass advection proxy.
        aircraft.fl += up * time_evolve / METRES_PER_FL


def wind_field(mean_en, shear):
    east, north = mean_en
    result = TerminalWind.uniform(math.hypot(east, north), math.degrees(math.atan2(-east, -north)) % 360)
    result._shear = tuple(shear)
    return result


def gust_paths(seed, settings, enabled):
    """Generate independent aircraft streams, with temporally correlated components in m/s."""
    rng = np.random.default_rng(seed)
    step = settings['wind_update_seconds']
    shape = (settings['seconds'] // step, len(settings['aircraft']), 3)
    out = np.zeros(shape)
    if enabled:
        sigma = np.asarray(settings['gust_stationary_sd_mps'])
        persistence = math.exp(-step / settings['gust_correlation_seconds'])
        out[0] = rng.normal(size=shape[1:]) * sigma
        innovation_sd = sigma * math.sqrt(1 - persistence ** 2)
        for i in range(1, len(out)):
            out[i] = persistence * out[i - 1] + innovation_sd * rng.normal(size=shape[1:])
    return out


def state(aircraft):
    east, north = to_local([[aircraft.lat, aircraft.lon]])[0]
    return [float(east), float(north), aircraft.fl * METRES_PER_FL]


def run_scenario(settings, centerlines, name, seed):
    bounds = tuple(settings['sector_flight_levels'])
    airspace, routes = make_airspace(centerlines, fl_limits=bounds)
    aircraft_details = settings['aircraft']
    scenario = Custom(num_aircraft=0, airspace=airspace, routes=list(routes.values()),
                      fl_limits=bounds, random_seed=seed)
    for tag, details in aircraft_details.items():
        route = routes[details['route']]
        start, following = (airspace.fixes.places[fix] for fix in route.filed[:2])
        scenario.add_aircraft_with_coordinations(
            aircraft_start_time=0, callsign=tag, pos=Pos3D(start.lat, start.lon, details['start_fl']),
            heading=start.bearing_to(following), speed=details['speed_kt'], route=route,
            entry_fl=details['start_fl'], exit_fl=details['target_fl'], on_route=True,
        )
    shear = (0., 0.) if name == 'steady_wind' else settings['wind_shear_en_mps_per_km']
    truth = wind_field(settings['mean_wind_en_mps'], shear)
    forecast = wind_field(settings['mean_wind_en_mps'], shear)
    predictor = GustPredictor(airspace.fixes, truth)
    manager = scenario.create_env_manager(predictor=predictor)
    manager.environment.wind_field = truth
    manager.environment.forecast_wind_field = forecast
    sim = scenario.to_simulator(env_manager=manager, predictor=predictor, use_wind=True, use_forecast=True,
                                save_log_to_file=False, save_csv=False, autosave_interval=None,
                                attach_context_to_logger=False)
    environment = sim.manager.environment
    for tag, details in aircraft_details.items():
        aircraft = environment.aircraft[tag]
        aircraft.selected_fl = aircraft.cleared_fl = details['target_fl']
        aircraft.selected_instructions.vertical_speed = details['rate_fpm']
        aircraft.cleared_instructions.vertical_speed = details['rate_fpm']

    cutoff = settings['forecast_cutoff_seconds']
    gust = gust_paths(seed, settings, name == 'shear_and_gust')
    step = settings['wind_update_seconds']
    times = range(0, settings['seconds'] + 1, step)
    states = np.empty((len(times), len(aircraft_details), 3))
    estimated = []
    for i, second in enumerate(times):
        environment = sim.manager.environment
        if environment.time != second:
            raise RuntimeError(f'Unexpected simulator time {environment.time}, expected {second}')
        for j, tag in enumerate(aircraft_details):
            aircraft = environment.aircraft[tag]
            states[i, j] = state(aircraft)
            if second == cutoff:
                estimated.append(state(predictor.predict_aircraft(
                    aircraft, 30, environment_time=second, wind_field=environment.forecast_wind_field,
                )))
        if i < len(gust):
            predictor.gust_by_aircraft = dict(zip(aircraft_details, gust[i], strict=True))
            sim.evolve(step)

    if not np.isfinite(states).all() or np.any(states[:, :, 2] < bounds[0] * METRES_PER_FL):
        raise ValueError('Weather scenario left the modeled pressure-altitude floor or produced an invalid state')
    for j, details in enumerate(aircraft_details.values()):
        direction = math.copysign(1, details['target_fl'] - details['start_fl'])
        if direction * (states[-1, j, 2] - states[0, j, 2]) < 100:
            raise ValueError('Scripted climb or descent did not make at least 100 m of vertical progress')
    return states, np.array(estimated)


def summary(values):
    return {k: float(v) for k, v in zip(('median', 'min', 'max'),
                                        (np.median(values), min(values), max(values)), strict=True)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    args = parser.parse_args()
    settings = json.loads(SETTINGS.read_text())
    record = json.loads(CORRIDORS.read_text())
    centerlines = {row['id']: row['centerline_m'] for row in record['corridors'] if row['id'] in
                   {details['route'] for details in settings['aircraft'].values()}}
    centerlines['initial_climb'] = settings['departure_geometry']['centerline_m']
    arms = ('steady_wind', 'wind_shear', 'shear_and_gust')
    seeds = settings['seeds']
    end = settings['forecast_cutoff_seconds'] + 30
    step = settings['wind_update_seconds']
    if any(second % step for second in (settings['seconds'], end, settings['forecast_cutoff_seconds'])) or end > settings['seconds']:
        raise ValueError('Run duration, cutoff and scored endpoint must be on the wind update grid')
    end_index = end // step
    states, forecasts = {}, {}
    for arm in arms:
        paths = [run_scenario(settings, centerlines, arm, seed) for seed in seeds]
        states[arm], forecasts[arm] = (np.stack(parts) for parts in zip(*paths, strict=True))
    for arm in arms[:2]:
        np.testing.assert_array_equal(states[arm], np.broadcast_to(states[arm][0], states[arm].shape))
    for arm in arms[1:]:
        np.testing.assert_array_equal(states[arms[0]][:, 0], states[arm][:, 0])
    if np.array_equal(states[arms[1]], states[arms[2]]) or np.array_equal(states[arms[0]], states[arms[1]]):
        raise RuntimeError('A weather intervention left the trajectories unchanged')
    if not np.all(np.std(states[arms[2]][:, end_index, :, 2], axis=0) > 0):
        raise RuntimeError('The vertical gust failed to influence the aircraft states')

    results = {}
    for j, tag in enumerate(settings['aircraft']):
        row = {}
        for arm in arms:
            error = forecasts[arm][:, j] - states[arm][:, end_index, j]
            row[arm] = {
                'forecast_horizontal_error_m': summary(np.linalg.norm(error[:, :2], axis=1)),
                'forecast_absolute_vertical_error_m': summary(np.abs(error[:, 2])),
                'simulated_vertical_change_to_run_end_m': summary(states[arm][:, -1, j, 2] - states[arm][:, 0, j, 2]),
            }
        for arm, control in zip(arms[1:], arms[:-1], strict=True):
            delta = states[arm][:, end_index, j] - states[control][:, end_index, j]
            row[f'{arm}_minus_{control}'] = {
                'horizontal_endpoint_shift_m': summary(np.linalg.norm(delta[:, :2], axis=1)),
                'absolute_vertical_endpoint_shift_m': summary(np.abs(delta[:, 2])),
            }
        results[tag] = row

    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / 'weather_results.json').write_text(json.dumps({
        'bluebird_forecast_input': 'mean wind and scenario shear from current state at cutoff',
        'model': 'synthetic kinematic weather stress, scenario assumptions in docs/jfk_weather_scenarios.json',
        'seeds': seeds, 'runs': len(seeds) * len(arms), 'aircraft_per_run': len(settings['aircraft']),
        'cutoff_seconds': settings['forecast_cutoff_seconds'], 'endpoint_seconds': end, 'results': results,
    }, indent=2, allow_nan=False) + '\n')
    np.savez_compressed(args.out / 'weather_trajectories.npz', time_s=np.arange(0, settings['seconds'] + 1, step),
                        aircraft=np.array(list(settings['aircraft'])), seeds=np.array(seeds),
                        **{f'{arm}_states_m': states[arm] for arm in arms},
                        **{f'{arm}_forecast_m': forecasts[arm] for arm in arms})
    print(f'Wrote {len(arms) * len(seeds)} scenarios with {len(settings["aircraft"])} aircraft per scenario.')


if __name__ == '__main__':
    main()
