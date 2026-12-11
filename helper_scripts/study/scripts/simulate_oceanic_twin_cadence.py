"""SUBSTANTIVE: generate paired, fixed-clock North Atlantic Bluebird tracks."""

import argparse
import hashlib
from itertools import product
import json
from pathlib import Path
from tempfile import NamedTemporaryFile

import numpy as np
from pyproj import Geod

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'outputs/forecast_pilot/oceanic_twin_cadence_v1'
PROTOCOL = OUTPUT / 'protocol.json'
PROTOCOL_SHA256 = '0769ccb55f0195552c21631cc746fb6db2f442cda46a37689b42516a65ba9145'
GEOD = Geod(ellps='WGS84')
LEVELS = (285, 420)


def load_protocol():
    contents = PROTOCOL.read_bytes()
    if hashlib.sha256(contents).hexdigest() != PROTOCOL_SHA256:
        raise ValueError('Protocol differs from the pre-scoring freeze')
    return json.loads(contents)


def profiles(config):
    design = config['profile']
    levels = product(design['start_distances_km'], design['speed_kt'], design['boundary_turn_deg'])
    return [(distance, speed, turn, seed) for (distance, speed, turn), seed
            in zip(levels, design['seeds'], strict=True)]


def route_points(boundary, aircraft, profile, finish_km):
    distance, _, turn, _ = profile
    latitude = boundary['latitude_deg'] + aircraft['latitude_offset_deg']
    longitude = boundary['longitude_deg']
    bearing = aircraft['bearing_deg']
    start_lon, start_lat, _ = GEOD.fwd(longitude, latitude, bearing + 180, distance * 1000)
    end_lon, end_lat, _ = GEOD.fwd(longitude, latitude, bearing + turn, finish_km * 1000)
    return ((start_lat, start_lon), (latitude, longitude), (end_lat, end_lon))


def simulate_run(config, boundary, profile, weather):
    from bluebird_dt.core import Airspace, Area, Fixes, Pos2D, Pos3D, Route, Sector, Volume
    from bluebird_dt.scenario_manager import Custom

    from run_jfk_weather_scenarios import GustPredictor, gust_paths, wind_field

    center_lat, split_lon = boundary['latitude_deg'], boundary['longitude_deg']
    profile_config = config['profile']
    lat_width, lon_width = profile_config['sector_half_height_deg'], profile_config['sector_half_width_deg']

    def sector(west, east):
        area = Area([Pos2D(lat, lon) for lat, lon in ((center_lat-lat_width, west),
                    (center_lat-lat_width, east), (center_lat+lat_width, east), (center_lat+lat_width, west))])
        return Sector([Volume(area, *LEVELS)])

    sectors = {'WEST': sector(split_lon-lon_width, split_lon), 'EAST': sector(split_lon, split_lon+lon_width)}
    roster = config['aircraft']
    ids = [aircraft['id'] for aircraft in roster]
    coordinates = {a['id']: route_points(boundary, a, profile, profile_config['route_finish_km_after_fix'])
                   for a in roster}
    fixes = {f'{name}{i}': Pos2D(*point) for name, points in coordinates.items() for i, point in enumerate(points)}
    airspace = Airspace(sectors, Fixes(fixes))
    routes = {name: Route(filed=[f'{name}{i}' for i in range(3)]) for name in ids}
    _, speed, _, seed = profile
    scenario = Custom(num_aircraft=0, airspace=airspace, routes=list(routes.values()), random_seed=seed, fl_limits=LEVELS)
    for aircraft in roster:
        name, level = aircraft['id'], aircraft['flight_level']
        start, fix, _ = coordinates[name]
        scenario.add_aircraft_with_coordinations(
            0, name, Pos3D(*start, level), Pos2D(*start).bearing_to(Pos2D(*fix)), speed,
            routes[name], level, level, on_route=True, sector_name='WEST' if start[1] < split_lon else 'EAST')
    mean = config['weather']['background_east_north_mps']
    truth_wind = wind_field(mean, (0., 0.))
    predictor = GustPredictor(airspace.fixes, truth_wind)
    manager = scenario.create_env_manager(predictor=predictor)
    manager.environment.wind_field = truth_wind
    manager.environment.forecast_wind_field = wind_field(mean, (0., 0.))
    sim = scenario.to_simulator(predictor=predictor, env_manager=manager, use_wind=True, use_forecast=True,
                                save_log_to_file=False, save_csv=False, autosave_interval=None,
                                attach_context_to_logger=False)
    step, duration = (config['clock'][label] for label in ('step_s', 'duration_s'))
    gust = gust_paths(seed, {**config['weather'], 'wind_update_seconds': step, 'seconds': duration,
                             'aircraft': ids}, weather == 'gusts')
    times = np.arange(0, duration + 1, step)
    states = np.empty((len(times), len(ids), 3))
    for index, second in enumerate(times):
        env = sim.manager.environment
        if env.time != second or set(env.aircraft) != set(ids):
            raise ValueError(f'Invalid clock or roster at second {second}')
        states[index] = [[a.lat, a.lon, a.fl] for a in (env.aircraft[name] for name in ids)]
        if index < len(gust):
            predictor.gust_by_aircraft = dict(zip(ids, gust[index], strict=True))
            sim.evolve(step)
    if not np.isfinite(states).all() or not ((LEVELS[0] <= states[..., 2]) & (states[..., 2] <= LEVELS[1])).all():
        raise ValueError('Invalid simulator position or pressure altitude')
    issue_index = np.searchsorted(times, config['clock']['cutoff_s'])
    signed = (states[:, :, 1] - split_lon) * np.array([1 if a['bearing_deg'] == 90 else -1 for a in roster])
    # Require every retained scenario to cross after issue and within the simulation.
    if np.any(signed[:issue_index + 1] >= 0) or np.any(signed[-1] <= 0):
        raise ValueError(f'Boundary timing failed at {boundary["id"]}, profile {profile}, {weather}: '
                         f'{signed[issue_index].tolist()} at issue, {signed[-1].tolist()} at end')
    crosses = np.argmax(signed >= 0, axis=0)
    aircraft_indices = np.arange(len(ids))
    before, after = signed[crosses - 1, aircraft_indices], signed[crosses, aircraft_indices]
    crossings = times[crosses - 1] - step * before / (after - before)
    return times, states, crossings


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('out', type=Path)
    p.add_argument('--smoke', action='store_true', help='Use only the first Gander–Shanwick profile and steady wind')
    args = p.parse_args()
    config = load_protocol()
    weather = config['weather']['arms'][:1] if args.smoke else config['weather']['arms']
    boundaries = config['boundaries'][:1] if args.smoke else config['boundaries']
    chosen_profiles = profiles(config)[:1] if args.smoke else profiles(config)
    data, crossings, keys = [], [], []
    for boundary, (index, profile), arm in product(boundaries, enumerate(chosen_profiles), weather):
        key = (boundary['id'], index, arm)
        times, states, crossing = simulate_run(config, boundary, profile, arm)
        data.append(states)
        crossings.append(crossing)
        keys.append(key)
        print(f'{key}: geometric crossing in {crossing.min():.1f}–{crossing.max():.1f} s', flush=True)
    if not args.smoke:
        if not np.array_equal(np.asarray(data)[::2, 0], np.asarray(data)[1::2, 0]):
            raise ValueError('A paired run began from a different initial state')
    args.out.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=args.out, suffix='.npz', delete=False) as temp:
        np.savez_compressed(temp, time_s=times, states_lat_lon_fl=np.stack(data), crossing_s=np.stack(crossings),
                            boundary_id=[row[0] for row in keys], profile_index=[row[1] for row in keys],
                            weather=[row[2] for row in keys], aircraft=[a['id'] for a in config['aircraft']])
    Path(temp.name).replace(args.out / 'states.npz')


if __name__ == '__main__':
    main()
