"""SUBSTANTIVE. Choose mixed Bluebird panels using issue-time forecast geometry."""

import argparse
from dataclasses import asdict
from functools import lru_cache
from importlib.metadata import version
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import numpy as np

from . import geometry_fresh_profiles as frozen_sources
from . import visual_decisions_lab as frozen


# Distances are shifted back from the earlier all-separate profiles so that
# some westbound forecasts can approach the line by the common target clock.
# Each row has fresh initial conditions and independent forcing/schedule seeds.
GRID = {
    "mixed_gander_00": frozen.Trial(frozen.GANDER, 415.625, 442.875, 4091, 26141),
    "mixed_gander_01": frozen.Trial(frozen.GANDER, 417.125, 443.125, 4001, 26003),
    "mixed_gander_02": frozen.Trial(frozen.GANDER, 420.375, 445.375, 4003, 26017),
    "mixed_gander_03": frozen.Trial(frozen.GANDER, 423.625, 447.625, 4007, 26021),
    "mixed_gander_04": frozen.Trial(frozen.GANDER, 426.875, 449.875, 4013, 26029),
    "mixed_gander_05": frozen.Trial(frozen.GANDER, 430.125, 452.125, 4019, 26041),
    "mixed_gander_06": frozen.Trial(frozen.GANDER, 433.375, 454.375, 4021, 26053),
    "mixed_santa_maria_00": frozen.Trial(frozen.SANTA_MARIA, 416.375, 443.375, 4093, 26153),
    "mixed_santa_maria_01": frozen.Trial(frozen.SANTA_MARIA, 417.625, 443.625, 4027, 26083),
    "mixed_santa_maria_02": frozen.Trial(frozen.SANTA_MARIA, 420.875, 445.875, 4049, 26099),
    "mixed_santa_maria_03": frozen.Trial(frozen.SANTA_MARIA, 424.125, 448.125, 4051, 26107),
    "mixed_santa_maria_04": frozen.Trial(frozen.SANTA_MARIA, 427.375, 450.375, 4057, 26111),
    "mixed_santa_maria_05": frozen.Trial(frozen.SANTA_MARIA, 430.625, 452.625, 4073, 26113),
    "mixed_santa_maria_06": frozen.Trial(frozen.SANTA_MARIA, 433.875, 454.875, 4079, 26119),
}
SITES = (frozen.GANDER, frozen.SANTA_MARIA)


def specification():
    return {case_id: asdict(trial) for case_id, trial in GRID.items()}


@lru_cache(maxsize=1)
def stage_two():
    from .map_reading import digest

    source = Path(frozen.__file__)
    if digest(source) != frozen_sources.FROZEN_LAB_SHA256:
        raise ValueError("The frozen Stage 2 geometry and scorer changed")
    spec = spec_from_file_location(f"{__package__}._mixed_panel_lab", source)
    lab = module_from_spec(spec)
    spec.loader.exec_module(lab)
    lab.TRIALS = GRID
    lab._tracks = tracks
    return lab


@lru_cache(maxsize=len(GRID) * len(frozen.lab.WEATHERS) * 2)
def tracks(case_id, wind, prefix_only):
    mode = "prefix" if prefix_only else "full"
    with TemporaryDirectory() as directory:
        output = Path(directory) / "tracks.npz"
        result = subprocess.run(
            [str(frozen.benchmark._bluebird_python()), "-m", "forecast_agents.mixed_panel_profiles",
             case_id, wind, mode, str(output)],
            cwd=frozen.lab.ROOT, capture_output=True, text=True, timeout=120, check=False,
        )
        if result.returncode:
            raise RuntimeError(f"Bluebird {mode} failed for {case_id} ({wind}): {result.stderr[-1800:]}")
        with np.load(output) as archive:
            clock, positions = archive["time_s"], archive["states"]
    design = frozen.lab._protocol()
    stop = frozen.lab.ISSUE_S if prefix_only else frozen.lab.TARGET_S
    np.testing.assert_array_equal(clock, np.arange(0, stop + 1, design["clock"]["step_s"]))
    expected_shape = (len(clock), len(design["aircraft"]), 3)
    if not prefix_only:
        expected_shape = (len(frozen.lab.TURNS), *expected_shape)
    if positions.shape != expected_shape or not np.isfinite(positions).all():
        raise ValueError("Unexpected Bluebird positions")
    if not prefix_only:
        prefix_clock, prefix = tracks(case_id, wind, True)
        np.testing.assert_array_equal(clock[:len(prefix_clock)], prefix_clock)
        for maneuver in positions:
            np.testing.assert_array_equal(maneuver[:len(prefix_clock)], prefix)
    clock.flags.writeable = positions.flags.writeable = False
    return clock, positions


def simulate_prefix(case_id, wind, output):
    """Use the pinned Bluebird startup, but end integration at the issue clock."""
    from bluebird_dt.core import Airspace, Area, Fixes, Pos2D, Pos3D, Route, Sector, Volume
    from bluebird_dt.scenario_manager import Custom
    from run_jfk_weather_scenarios import GustPredictor, gust_paths, wind_field
    from simulate_oceanic_twin_cadence import LEVELS, route_points

    if version("bluebird-dt") != "0.4.0":
        raise ValueError("Mixed panels require Bluebird 0.4.0")
    trial = GRID[case_id]
    config = frozen.lab._protocol()
    boundary, = (row for row in config["boundaries"] if row["id"] == trial.boundary)
    center_lat, split_lon = boundary["latitude_deg"], boundary["longitude_deg"]
    design = config["profile"]
    lat_width, lon_width = design["sector_half_height_deg"], design["sector_half_width_deg"]

    def sector(west, east):
        vertices = ((center_lat - lat_width, west), (center_lat - lat_width, east),
                    (center_lat + lat_width, east), (center_lat + lat_width, west))
        return Sector([Volume(Area([Pos2D(lat, lon) for lat, lon in vertices]), *LEVELS)])

    sectors = {"WEST": sector(split_lon - lon_width, split_lon),
               "EAST": sector(split_lon, split_lon + lon_width)}
    roster = config["aircraft"]
    ids = [plane["id"] for plane in roster]
    condition = (trial.start_distance_km, trial.speed_kt, frozen.lab.TURNS["straight"], trial.simulation_seed)
    coordinates = {plane["id"]: route_points(boundary, plane, condition, design["route_finish_km_after_fix"])
                   for plane in roster}
    fixes = Fixes({f"{name}{i}": Pos2D(*point) for name, points in coordinates.items()
                   for i, point in enumerate(points)})
    airspace = Airspace(sectors, fixes)
    routes = {name: Route(filed=[f"{name}{i}" for i in range(3)]) for name in ids}
    scenario = Custom(num_aircraft=0, airspace=airspace, routes=list(routes.values()),
                      random_seed=trial.simulation_seed, fl_limits=LEVELS)
    for plane in roster:
        name, level = plane["id"], plane["flight_level"]
        start, fix, _ = coordinates[name]
        scenario.add_aircraft_with_coordinations(
            0, name, Pos3D(*start, level), Pos2D(*start).bearing_to(Pos2D(*fix)), trial.speed_kt,
            routes[name], level, level, on_route=True, sector_name="WEST" if start[1] < split_lon else "EAST",
        )
    mean = config["weather"]["background_east_north_mps"]
    truth_wind = wind_field(mean, (0., 0.))
    predictor = GustPredictor(airspace.fixes, truth_wind)
    manager = scenario.create_env_manager(predictor=predictor)
    manager.environment.wind_field = truth_wind
    manager.environment.forecast_wind_field = wind_field(mean, (0., 0.))
    sim = scenario.to_simulator(predictor=predictor, env_manager=manager, use_wind=True, use_forecast=True,
                                save_log_to_file=False, save_csv=False, autosave_interval=None,
                                attach_context_to_logger=False)
    step = config["clock"]["step_s"]
    issue = frozen.lab.ISSUE_S
    gust = gust_paths(trial.simulation_seed, {**config["weather"], "wind_update_seconds": step,
                      "seconds": issue, "aircraft": ids}, wind == "gusts")
    clock = np.arange(0, issue + 1, step)
    positions = np.empty((len(clock), len(ids), 3))
    for index, second in enumerate(clock):
        env = sim.manager.environment
        if env.time != second or set(env.aircraft) != set(ids):
            raise ValueError(f"Bluebird prefix clock or roster differs at second {second}")
        positions[index] = [[plane.lat, plane.lon, plane.fl] for plane in (env.aircraft[name] for name in ids)]
        if index < len(gust):
            predictor.gust_by_aircraft = dict(zip(ids, gust[index], strict=True))
            sim.evolve(step)
    direction = np.array([1 if plane["bearing_deg"] == 90 else -1 for plane in roster])
    if np.any((positions[:, :, 1] - split_lon) * direction >= 0):
        raise ValueError("Issue prefix contains a meridian passage")
    if not ((LEVELS[0] <= positions[..., 2]) & (positions[..., 2] <= LEVELS[1])).all():
        raise ValueError("Issue prefix left the simulated pressure levels")
    np.savez(output, time_s=clock, states=positions)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case_id", choices=GRID)
    parser.add_argument("wind", choices=frozen.lab.WEATHERS)
    parser.add_argument("mode", choices=("prefix", "full"))
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    if args.mode == "prefix":
        simulate_prefix(args.case_id, args.wind, args.output)
    else:
        stage_two()._simulate(args.case_id, args.wind, args.output, False)
