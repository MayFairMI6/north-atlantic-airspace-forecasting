"""SUBSTANTIVE: test the track forecast contract on a seeded Bluebird encounter."""

import argparse
import json
from pathlib import Path

import numpy as np
from pyproj import Geod, Proj

from bluebird_dt.airspace_generator import SectorI
from bluebird_dt.scenario_manager import TwoAircraft

from forecast_flow_pilot import prepare_history

STEP = 5
HORIZONS = np.arange(STEP, 31, STEP)
# A simulator flight level is hundreds of feet of pressure altitude.
METRES_PER_FL = 30.48
SECTOR_PROJECTION = Proj(proj='aeqd', lat_0=0, lon_0=0, datum='WGS84')


def collect(scenario_type):
    airspace, routes = SectorI(width=20, height=60, fl_limits=(200, 300)).generate_airspace()
    scenario = TwoAircraft(airspace, routes, total_time=1200, fl_limits=(200, 300),
                           scenario_type=scenario_type, random_seed=41)
    sim = scenario.to_simulator(save_log_to_file=False, save_csv=False, autosave_interval=None,
                                attach_context_to_logger=False)
    times, records = [], []
    for _ in range(241):
        env = sim.manager.environment
        if {'AIR0', 'AIR1'} <= env.aircraft.keys():
            times.append(env.time)
            records.append([[env.aircraft[key].lon, env.aircraft[key].lat, env.aircraft[key].fl]
                            for key in ('AIR0', 'AIR1')])
        sim.evolve(STEP)
    timestamps = np.array(times)
    np.testing.assert_array_equal(np.diff(timestamps), STEP)
    volume = airspace.sectors['sector_i'].volumes[0]
    # Shapely gives longitude/latitude vertices. Project the sector and
    # aircraft with the same origin so the replay can overlay them.
    lon, lat = volume.area.boundary.exterior.coords.xy
    east, north = SECTOR_PROJECTION(lon, lat)
    sector = dict(boundary_xy_m=np.column_stack((east, north)).tolist(),
                  flight_levels=[volume.min_fl, volume.max_fl])
    return timestamps, np.array(records), sector


def constant_velocity(history):
    """Forecast two aircraft in common east/north/altitude metres."""
    # JFK uses one history per aircraft, in metres relative to its cutoff.
    origin = history[-1]
    relative = (history - origin).transpose(1, 0, 2)
    _, forecast = prepare_history(relative, 'recent')
    return forecast.transpose(1, 0, 2) + origin


def replay(scenario_type):
    time, raw, sector = collect(scenario_type)
    lon, lat, flight_level = raw.transpose(2, 0, 1)
    east, north = SECTOR_PROJECTION(lon, lat)
    positions = np.stack((east, north, flight_level * METRES_PER_FL), axis=-1)
    distances_m = np.linalg.norm(positions[:, 0, :2] - positions[:, 1, :2], axis=1)
    candidates = np.arange(14, len(time) - 3)
    nearest = int(candidates[np.argmin(distances_m[candidates])])
    # Select a useful scripted replay around the encounter. This choice is only
    # for presentation. The extrapolator below receives only the 12 past states.
    cutoff = nearest - 3
    np.testing.assert_array_equal(time[cutoff - 11:cutoff + 7] - time[cutoff],
                                  np.arange(-55, 31, STEP))
    history = positions[cutoff - 11:cutoff + 1]
    truth = positions[cutoff + 1:cutoff + 7]
    forecast = constant_velocity(history)
    horizontal_m = distances_m[cutoff + 1:cutoff + 7]
    geodesic_m = Geod(ellps='WGS84').inv(lon[:, 0], lat[:, 0], lon[:, 1], lat[:, 1])[2]
    np.testing.assert_allclose(horizontal_m, geodesic_m[cutoff + 1:cutoff + 7], rtol=0, atol=2)
    vertical_m = np.abs(truth[:, 0, 2] - truth[:, 1, 2])
    closest = int(np.argmin(horizontal_m))
    return dict(
        scenario=scenario_type, seed=41, aircraft=['AIR0', 'AIR1'], truth_source='Bluebird simulation',
        sector=sector,
        coordinates='WGS84 azimuthal equidistant east/north; pressure altitude, all in metres',
        cutoff_seconds=float(time[cutoff]), history_seconds=list(range(-55, 1, STEP)),
        horizons_seconds=HORIZONS.tolist(), history_m=history.tolist(), truth_m=truth.tolist(),
        constant_velocity_m=forecast.tolist(), horizontal_separation_m=horizontal_m.tolist(),
        vertical_separation_m=vertical_m.tolist(), closest_horizon_s=int(HORIZONS[closest]),
        closest_horizontal_m=float(horizontal_m[closest]), closest_vertical_m=float(vertical_m[closest]),
        mean_position_error_m=float(np.linalg.norm(forecast - truth, axis=-1).mean()),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', required=True, type=Path)
    output = parser.parse_args().out
    cases = [replay(name) for name in ('overflier', 'climber')]
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(cases, indent=2) + '\n')
    for case in cases:
        print(case['scenario'], case['closest_horizon_s'], case['closest_horizontal_m'],
              case['closest_vertical_m'], case['mean_position_error_m'])


if __name__ == '__main__':
    main()
