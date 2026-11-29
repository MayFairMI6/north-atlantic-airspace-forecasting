"""SUBSTANTIVE: exercise a shared Gander–Shanwick sector boundary in Bluebird."""

import argparse
import json
from pathlib import Path

import numpy as np
from bluebird_dt.core import Airspace, Area, Fixes, Pos2D, Pos3D, Route, Sector, Volume
from bluebird_dt.scenario_manager import Custom

from run_jfk_weather_scenarios import GustPredictor, gust_paths, wind_field

MERIDIAN = -30.
LEVELS = (285, 420)
STEP = 2
DURATION = 900
SEEDS = (17, 29, 41)
ROUTES = {
    'E51': ((51., -31.3), (51.1, -30.), (51.2, -26.5), 350, 'CZQX'),
    'E54': ((54., -31.5), (54.1, -30.), (54.2, -26.5), 370, 'CZQX'),
    'W52': ((52., -28.9), (52.1, -30.), (52.2, -33.5), 360, 'EGGX'),
    'W55': ((55., -28.6), (55.1, -30.), (55.2, -33.5), 380, 'EGGX'),
}
WIND = (18., -4.)


def sector(west, east):
    area = Area([Pos2D(lat, lon) for lat, lon in [(48,west),(48,east),(57,east),(57,west)]])
    return Sector([Volume(area, *LEVELS)])


def run(seed, disturbance):
    sectors = {'CZQX': sector(-35, MERIDIAN), 'EGGX': sector(MERIDIAN, -25)}
    points = {f'{callsign}{i}': Pos2D(*point) for callsign, details in ROUTES.items() for i, point in enumerate(details[:3])}
    airspace = Airspace(sectors, Fixes(points))
    routes = {name: Route(filed=[f'{name}{i}' for i in range(3)]) for name in ROUTES}
    scenario = Custom(num_aircraft=0, airspace=airspace, routes=list(routes.values()), random_seed=seed, fl_limits=LEVELS)
    for label, (start, fix, _finish, level, origin) in ROUTES.items():
        scenario.add_aircraft_with_coordinations(
            0, label, Pos3D(*start, level), Pos2D(*start).bearing_to(Pos2D(*fix)), 460,
            routes[label], level, level, on_route=True, sector_name=origin)
    truth = wind_field(WIND, (0., 0.))
    predictor = GustPredictor(airspace.fixes, truth)
    manager = scenario.create_env_manager(predictor=predictor)
    manager.environment.wind_field = truth
    manager.environment.forecast_wind_field = wind_field(WIND, (0., 0.))
    sim = scenario.to_simulator(predictor=predictor, env_manager=manager, use_wind=True, use_forecast=True,
                                save_log_to_file=False, save_csv=False, autosave_interval=None,
                                attach_context_to_logger=False)
    schedule = {'wind_update_seconds': STEP, 'seconds': DURATION, 'aircraft': ROUTES, 'gust_stationary_sd_mps': [2, 2, 1],
                'gust_correlation_seconds': 6}
    winds = gust_paths(seed, schedule, disturbance)
    samples, times = [], []
    for time in range(0, DURATION + 1, STEP):
        env = sim.manager.environment
        if env.time != time or not all(name in env.aircraft for name in ROUTES):
            raise RuntimeError('Simulation did not preserve the shared clock and traffic set')
        samples.append([[a.lat, a.lon, a.fl] for a in (env.aircraft[name] for name in ROUTES)])
        times.append(time)
        if time < DURATION:
            predictor.gust_by_aircraft = dict(zip(ROUTES, winds[time // STEP], strict=True))
            sim.evolve(STEP)
    states = np.asarray(samples)
    direction = np.array([1 if v[-1] == 'CZQX' else -1 for v in ROUTES.values()])
    side = np.sign(states[..., 1] - MERIDIAN)
    if np.any(side[0] == direction) or not np.all(side[-1] == direction):
        raise ValueError('A synthetic aircraft did not traverse both sides as intended')
    if np.any((states[..., 2] < LEVELS[0]) | (states[..., 2] > LEVELS[1])):
        raise ValueError('Aircraft left the modeled flight levels')
    crossings = []
    for sign, path in zip(direction, states[..., 1].T, strict=True):
        signed = (path - MERIDIAN) * sign
        i = np.flatnonzero(signed >= 0)[0]
        crossings.append(times[i - 1] - STEP * signed[i - 1] / (signed[i] - signed[i - 1]))
    return states, np.asarray(crossings)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('directory', type=Path)
    args = p.parse_args()
    arms = ('mean_wind', 'mean_wind_with_gusts')
    results = {name: [run(seed, name == arms[1]) for seed in SEEDS] for name in arms}
    crossing = {name: np.stack([row[1] for row in r]) for name, r in results.items()}
    delta = crossing[arms[1]] - crossing[arms[0]]
    if np.all(delta == 0):
        raise ValueError('Gusts had no geometric crossing effect in the paired scenarios')
    output = {'boundary_meridian': MERIDIAN, 'flight_levels':LEVELS, 'seeds': SEEDS, 'routes': ROUTES,
              'prescribed_background_wind_mps_east_north': WIND, 'runs': len(arms) * len(SEEDS), 'aircraft_per_run': len(ROUTES),
              'crossing_seconds_by_arm': {name: values.tolist() for name, values in crossing.items()},
              'paired_median_absolute_crossing_shift_s': float(np.median(np.abs(delta))),
              'model_scope': 'Geometric boundary crossings through adjacent scripted Bluebird sectors.'}
    (args.directory / 'bluebird_border_checks.json').write_text(json.dumps(output, indent=2) + '\n')
    np.savez_compressed(args.directory / 'bluebird_border_states.npz', time_s=np.arange(0, DURATION+1, STEP), aircraft=list(ROUTES),
                        **{name: np.stack([row[0] for row in r]) for name, r in results.items()})
    print(f"{output['runs']} verified scenarios. Median absolute crossing shift {output['paired_median_absolute_crossing_shift_s']:.2f} s.")


if __name__ == '__main__':
    main()
