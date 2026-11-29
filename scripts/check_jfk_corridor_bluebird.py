"""SUBSTANTIVE: verify JFK geometry round trips and seeded Bluebird turn scenarios."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np

from bluebird_dt.core import Airspace, Area, Fixes, Route, Sector, Volume
from bluebird_dt.core.pos2d import Pos2D
from bluebird_dt.core.pos3d import Pos3D
from bluebird_dt.scenario_manager import Custom

JFK_LAT, JFK_LON = 40.6398, -73.7789
EARTH_RADIUS_M = 6_371_000
METRES_PER_FL = 30.48
# Standard smoke fixtures verify maneuver support before using the empirical map.
STRAIGHT = [[-6500, -9000], [-6500, -5000], [-6500, -1000], [-6500, 4000]]
TURN = [[-6500, -9000], [-6500, -5000], [-2500, -2500], [2500, -2500], [7000, -2500]]
FIXTURES = {'straight': STRAIGHT, 'turn': TURN}


def to_geo(points):
    east, north = np.asarray(points).T
    return np.column_stack((
        JFK_LAT + np.rad2deg(north / EARTH_RADIUS_M),
        JFK_LON + np.rad2deg(east / (EARTH_RADIUS_M * np.cos(np.deg2rad(JFK_LAT)))),
    ))


def to_local(points):
    latitude, longitude = np.asarray(points).T
    return np.column_stack((
        np.deg2rad(longitude - JFK_LON) * EARTH_RADIUS_M * np.cos(np.deg2rad(JFK_LAT)),
        np.deg2rad(latitude - JFK_LAT) * EARTH_RADIUS_M,
    ))


def make_airspace(centerlines, fl_limits=(30, 150)):
    """Project synthetic/empirical polylines into Bluebird fixes in the JFK frame."""
    locations = {}
    routes = {}
    for key, points in centerlines.items():
        points = np.asarray(points)
        if points.ndim != 2 or points.shape[1] != 2 or len(points) < 2:
            raise ValueError(f'Expected at least two ordered east/north points for {key}')
        if not np.all(np.isfinite(points)) or np.any(np.linalg.norm(np.diff(points, axis=0), axis=1) == 0):
            raise ValueError(f'Invalid or duplicate route point for {key}')
        geo = to_geo(points)
        np.testing.assert_allclose(to_local(geo), points, atol=1e-8, rtol=0)
        names = [f'{key.upper()}{i}' for i in range(len(points))]
        locations.update({name: Pos2D(*coord) for name, coord in zip(names, geo)})
        routes[key] = Route(filed=names)

    all_points = np.concatenate([np.asarray(points) for points in centerlines.values()])
    left, bottom = all_points.min(axis=0) - 15000
    right, top = all_points.max(axis=0) + 15000
    corners = to_geo([[left, bottom], [right, bottom], [right, top], [left, top]])
    area = Area([Pos2D(*coord) for coord in corners])
    return Airspace({'JFKRESEARCH': Sector([Volume(area, *fl_limits)])}, Fixes(locations)), routes


def run_fixture(airspace, route, seed):
    """Clock and turning checks use scripted research traffic, detached from live systems."""
    rng = np.random.default_rng(seed)
    scenario = Custom(num_aircraft=0, airspace=airspace, routes=[route], random_seed=seed,
                      fl_limits=(30, 150))
    start, following = (airspace.fixes.places[name] for name in route.filed[:2])
    flight_level = int(rng.integers(55, 76))
    speed_kt = int(rng.integers(175, 206))
    scenario.add_aircraft_with_coordinations(
        aircraft_start_time=0, callsign='RESEARCH01',
        pos=Pos3D(start.lat, start.lon, flight_level), heading=start.bearing_to(following),
        speed=speed_kt, route=route, entry_fl=flight_level, exit_fl=flight_level, on_route=True,
    )
    sim = scenario.to_simulator(use_wind=False, use_forecast=False, save_log_to_file=False,
                                save_csv=False, autosave_interval=None, attach_context_to_logger=False)
    samples, timestamps = [], []
    for _ in range(31):
        env = sim.manager.environment
        aircraft = env.aircraft.get('RESEARCH01')
        if aircraft is not None:
            east, north = to_local([[aircraft.lat, aircraft.lon]])[0]
            samples.append([east, north, aircraft.fl * METRES_PER_FL])
            timestamps.append(env.time)
        sim.evolve(5)

    states, time = np.array(samples), np.array(timestamps)
    if len(time) < 18:
        raise ValueError(f'Bluebird did not emit a complete window for seed {seed}')
    np.testing.assert_array_equal(np.diff(time), np.full(len(time) - 1, 5))
    np.testing.assert_allclose(states[0, :2], to_local([[start.lat, start.lon]])[0], rtol=0, atol=1e-8)
    initial_progress_m = float(np.linalg.norm(states[6, :2] - states[0, :2]))
    if initial_progress_m <= 100:
        raise ValueError('Expected actual simulator movement after spawn')
    np.testing.assert_allclose(states[:, 2], flight_level * METRES_PER_FL, rtol=0, atol=1e-7)
    velocity = np.diff(states[:, :2], axis=0)
    headings = np.unwrap(np.arctan2(velocity[:, 0], velocity[:, 1]))
    return dict(
        seed=seed, start_speed_kt=speed_kt, flight_level=flight_level,
        samples=len(time), start_s=float(time[0]), initial_progress_m=initial_progress_m,
        heading_range_deg=float(np.rad2deg(np.ptp(headings))),
        state_sha256=hashlib.sha256(states.tobytes()).hexdigest(),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--geometry', type=Path)
    parser.add_argument('--out', type=Path, required=True)
    args = parser.parse_args()
    airspace, routes = make_airspace(FIXTURES)
    outcomes = {name: [run_fixture(airspace, route, seed) for seed in (17, 29, 41)]
                for name, route in routes.items()}
    if max(row['heading_range_deg'] for row in outcomes['straight']) > 3:
        raise ValueError('Straight fixture exceeded expected heading variation')
    if min(row['heading_range_deg'] for row in outcomes['turn']) < 12:
        raise ValueError('Turn fixture did not produce a measured change of heading')
    empirical = {}
    if args.geometry is not None:
        data = json.loads(args.geometry.read_text())
        centerlines = {row['id']: row['centerline_m'] for row in data['corridors']}
        mapped, loaded = make_airspace(centerlines)
        for key, route in loaded.items():
            points = [[mapped.fixes.places[name].lat, mapped.fixes.places[name].lon] for name in route.filed]
            np.testing.assert_allclose(to_local(points), centerlines[key], atol=1e-8, rtol=0)
            empirical[key] = dict(fixes=len(points), coordinate_round_trip='passed',
                                 synthetic_runs=[run_fixture(mapped, route, seed) for seed in (17, 29, 41)])

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(dict(
        bluebird='0.4.0', provenance='seeded synthetic Bluebird research fixtures',
        pressure_altitude='fixed flight level, checked separately from horizontal turn',
        empirical_geometry=empirical, cases=outcomes,
    ), indent=2, allow_nan=False) + '\n')
    print({key: [round(row['heading_range_deg'], 2) for row in rows] for key, rows in outcomes.items()})


if __name__ == '__main__':
    main()
