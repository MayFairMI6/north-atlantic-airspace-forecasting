"""SUBSTANTIVE. Generate matched Bluebird route-clearance simulations and cutoff-safe evidence."""

import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import asdict
from hashlib import sha256
from importlib.metadata import version
from itertools import product
import json
from pathlib import Path
import subprocess
from tempfile import NamedTemporaryFile

import numpy as np

from .budget_profiles import GRID, IDS, frozen
from simulate_oceanic_twin_cadence import GEOD, LEVELS, PROTOCOL, route_points


ROOT = frozen.lab.ROOT
OUT = ROOT / "outputs/forecast_pilot/route_intent_v1"
ISSUE_S, REJOIN_S, TARGET_S = 1500, 1800, 2100
REPORT_S = (900, 1200, ISSUE_S)
WINDS = frozen.lab.WEATHERS
VARIANTS = ("filed", "direct", "vector_rejoin")
PILOT_PROFILES = ("budget_gander_01", "budget_santa_maria_01")
BLUEBIRD_CHECKOUT = Path.home() / "Downloads/BluebirdATC-v0.4.0"
DIRECT, HEADING = "route_direct_to", "change_heading_to"
INBOUND_KM, BEND_BACK_KM, BEND_NORTH_KM, REJOIN_KM = 38, 12, 22, 120
VECTOR_DEG = 20
RESPONSE_DEG, RESPONSE_M = 1., 100.
SETTLED_DIRECTION_DEG, MIN_ENDPOINT_DIVERGENCE_M = 3., 1000.
FINAL_TRACK_WINDOW_S = 60
TRACK_FIELDS = ("lat_deg", "lon_deg", "flight_level", "true_heading_deg")


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def write_records(path, content, *, jsonl=False):
    """Publish complete artifacts and reject disagreements on a rerun."""
    if jsonl:
        data = "".join(json.dumps(row, allow_nan=False, sort_keys=True) + "\n" for row in content)
    else:
        data = json.dumps(content, allow_nan=False, indent=2, sort_keys=True) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        if path.read_bytes() != data.encode():
            raise ValueError(f"Existing artifact differs: {path}")
        return
    with NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", delete=False, mode="w") as temp:
        temp.write(data)
    Path(temp.name).replace(path)


def write_tracks(path, clock, tracks):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_file():
        with np.load(path) as archive:
            np.testing.assert_array_equal(archive["time_s"], clock)
            np.testing.assert_array_equal(archive["states"], tracks)
            np.testing.assert_array_equal(archive["aircraft_id"], IDS)
            np.testing.assert_array_equal(archive["state_fields"], TRACK_FIELDS)
        return
    with NamedTemporaryFile(dir=path.parent, prefix=f".{path.name}.", suffix=".npz", delete=False) as temp:
        np.savez_compressed(temp, time_s=clock, states=tracks, aircraft_id=IDS, state_fields=TRACK_FIELDS)
    Path(temp.name).replace(path)


def waypoint(ident, point):
    return {"ident": ident, "lat_deg": float(point[0]), "lon_deg": float(point[1])}


def offset(point, bearing_deg, km):
    lon, lat, _ = GEOD.fwd(point[1], point[0], bearing_deg, km * 1000)
    return lat, lon


def roster_geometry(profile, boundary, design):
    """Insert a northward dogleg into each original route, retaining start, boundary fix and end."""
    profile_settings = (profile.start_distance_km, profile.speed_kt, 0, profile.simulation_seed)
    plans = {}
    for aircraft in profile.aircraft():
        name, bearing = aircraft["id"], aircraft["bearing_deg"]
        start, crossing, end = route_points(boundary, aircraft, profile_settings, design["route_finish_km_after_fix"])
        entry = offset(crossing, bearing + 180, INBOUND_KM)
        bend = offset(offset(crossing, bearing + 180, BEND_BACK_KM), 0, BEND_NORTH_KM)
        rejoin = offset(crossing, bearing, REJOIN_KM)
        suffixes = ("0", "IN", "BEND", "1", "RE", "2")
        plans[name] = [waypoint(name + suffix, point) for suffix, point in
                       zip(suffixes, (start, entry, bend, crossing, rejoin, end), strict=True)]
    return plans


def make_simulator(profile, boundary, config, plans):
    from bluebird_dt.core import Airspace, Area, Fixes, Pos2D, Pos3D, Route, Sector, Volume
    from bluebird_dt.scenario_manager import Custom
    from run_jfk_weather_scenarios import GustPredictor, wind_field

    center_lat, split_lon = boundary["latitude_deg"], boundary["longitude_deg"]
    half_height, half_width = (config["profile"][f"sector_half_{axis}_deg"] for axis in ("height", "width"))

    def sector(west, east):
        vertices = ((center_lat - half_height, west), (center_lat - half_height, east),
                    (center_lat + half_height, east), (center_lat + half_height, west))
        return Sector([Volume(Area([Pos2D(lat, lon) for lat, lon in vertices]), *LEVELS)])

    sectors = {"WEST": sector(split_lon - half_width, split_lon),
               "EAST": sector(split_lon, split_lon + half_width)}
    fixes = Fixes({point["ident"]: Pos2D(point["lat_deg"], point["lon_deg"])
                  for route in plans.values() for point in route})
    airspace = Airspace(sectors, fixes)
    routes = {name: Route(filed=[point["ident"] for point in plans[name]]) for name in IDS}
    scenario = Custom(num_aircraft=0, airspace=airspace, routes=list(routes.values()),
                      random_seed=profile.simulation_seed, fl_limits=LEVELS)
    for plane in profile.aircraft():
        name, level = plane["id"], plane["flight_level"]
        start, inbound = (fixes.places[ident] for ident in routes[name].filed[:2])
        scenario.add_aircraft_with_coordinations(
            0, name, Pos3D(start.lat, start.lon, level), start.bearing_to(inbound), profile.speed_kt,
            routes[name], level, level, on_route=True, sector_name="WEST" if start.lon < split_lon else "EAST",
        )
    mean = config["weather"]["background_east_north_mps"]
    truth_field = wind_field(mean, (0., 0.))
    predictor = GustPredictor(airspace.fixes, truth_field)
    manager = scenario.create_env_manager(predictor=predictor)
    manager.environment.wind_field = truth_field
    manager.environment.forecast_wind_field = wind_field(mean, (0., 0.))
    simulator = scenario.to_simulator(
        predictor=predictor, env_manager=manager, use_wind=True, use_forecast=True,
        save_log_to_file=False, save_csv=False, autosave_interval=None, attach_context_to_logger=False,
    )
    return simulator, predictor


def angular_error(a, b):
    return np.abs((a - b + 180) % 360 - 180)


def aircraft_state(plane):
    return [plane.lat, plane.lon, plane.fl, plane.heading]


def current_waypoint(plane):
    return plane.flight_plan.route.current[plane.next_fix_index] if plane.on_route else None


def clearances(profile, tracks, plans):
    # Clearances are derived from immutable issue-time states. Off-route headings turn
    # south for both traffic directions and are rounded to the standard 5-degree increment.
    commands = {}
    for info, state in zip(profile.aircraft(), tracks[-1], strict=True):
        name = info["id"]
        turn = VECTOR_DEG if info["bearing_deg"] == 90 else -VECTOR_DEG
        heading = int(round((state[3] + turn) / 5) * 5) % 360
        target = plans[name][-2]
        commands[name] = {
            "direct": {
                "kind": "direct", "issue_s": ISSUE_S, "available_s": ISSUE_S,
                "waypoint": target, "text": f"Proceed direct {target['ident']}.",
            },
            "vector_rejoin": {
                "kind": "vector_rejoin", "issue_s": ISSUE_S, "available_s": ISSUE_S,
                "heading_deg": heading, "heading_reference": "true", "duration_s": REJOIN_S - ISSUE_S,
                "rejoin_waypoint": target,
                "text": f"Fly heading {heading:03d} degrees true for 5 minutes, then proceed direct {target['ident']}.",
            },
            "filed": None,
        }
    return commands


def apply_commands(simulator, time_s, kind, values):
    """Send real Bluebird actions through the simulator's public clearance queue."""
    actions = [{"callsign": name, "kind": kind, "value": value, "agent": "route_intent_script"}
               for name, value in values.items()]
    if not simulator.action(actions):
        raise ValueError(f"Bluebird rejected {kind} at {time_s}s")


def verify_applied(simulator, time_s, observed_s, kind, values):
    environment = simulator.manager.environment
    logged = [row for row in simulator.manager.event_logger.clearances_log
              if row["datetime"] == environment.datetime and row["kind"] == kind]
    if len(logged) != len(IDS) or {row["callsign"] for row in logged} != set(IDS):
        raise ValueError(f"Bluebird clearance log incomplete at {time_s}s: {kind}")
    events = {}
    for row in logged:
        name = row["callsign"]
        plane = environment.aircraft[name]
        action = plane.selected_instructions.lateral_action
        target = values[name]
        if (action is None or action.kind != kind or action.value != target or row["value"] != target
                or plane.on_route != (kind == DIRECT)):
            raise ValueError(f"{name}: Bluebird did not apply {kind} at {time_s}s")
        if kind == DIRECT and current_waypoint(plane) != target:
            raise ValueError(f"{name}: Bluebird did not sequence direct to {target}")
        if kind == HEADING and plane.selected_instructions.heading != target:
            raise ValueError(f"{name}: Bluebird did not select heading {target}")
        events[name] = {
            "action_kind": kind, "action_value": target, "accepted": True,
            "simulator_issue_s": time_s, "available_s": ISSUE_S, "action_log_s": observed_s,
            "first_command_state_observed_s": observed_s,
            "native_clearance_text": row["text_clearance"],
            "native_pilot_response": row["text_pilot_response"],
            "next_waypoint_after_application": current_waypoint(plane),
            "current_route_after_application": list(plane.flight_plan.route.current),
        }
    return events


def simulate(profile_id, weather, variant, *, stop_s, commands=None):
    from run_jfk_weather_scenarios import gust_paths

    profile = GRID[profile_id]
    config = frozen.lab._protocol()
    boundary = next(row for row in config["boundaries"] if row["id"] == profile.boundary)
    plans = roster_geometry(profile, boundary, config["profile"])
    simulator, predictor = make_simulator(profile, boundary, config, plans)
    step = config["clock"]["step_s"]
    clock = np.arange(0, stop_s + 1, step)
    gusts = gust_paths(profile.simulation_seed, {
        **config["weather"], "wind_update_seconds": step, "seconds": stop_s, "aircraft": IDS,
    }, weather == "gusts")
    states = np.empty((len(clock), len(IDS), len(TRACK_FIELDS)))
    events = {name: [] for name in IDS}
    waypoint_sequence = {name: [] for name in IDS}
    issue_types, issue_waypoints = None, None
    for index, second in enumerate(clock):
        env = simulator.manager.environment
        if env.time != second or set(env.aircraft) != set(IDS):
            raise ValueError(f"Invalid Bluebird clock or roster at {second}s")
        states[index] = [aircraft_state(env.aircraft[name]) for name in IDS]
        for name in IDS:
            waypoint_sequence[name].append(current_waypoint(env.aircraft[name]))
        if second == ISSUE_S:
            issue_types = {name: env.aircraft[name].aircraft_type for name in IDS}
            issue_waypoints = {name: waypoint_sequence[name][-1] for name in IDS}
        if index == len(gusts):
            break

        kind, values = None, None
        if variant == "direct" and second == ISSUE_S:
            kind = DIRECT
            values = {name: commands[name][variant]["waypoint"]["ident"] for name in IDS}
        elif variant == "vector_rejoin" and second == ISSUE_S:
            kind = HEADING
            values = {name: commands[name][variant]["heading_deg"] for name in IDS}
        elif variant == "vector_rejoin" and second == REJOIN_S:
            kind = DIRECT
            values = {name: commands[name][variant]["rejoin_waypoint"]["ident"] for name in IDS}
        if kind:
            apply_commands(simulator, int(second), kind, values)
        predictor.gust_by_aircraft = dict(zip(IDS, gusts[index], strict=True))
        simulator.evolve(step)
        if kind:
            applied = verify_applied(simulator, int(second), int(second + step), kind, values)
            for name in IDS:
                events[name].append(applied[name])

    if not np.isfinite(states).all() or not ((LEVELS[0] <= states[..., 2]) & (states[..., 2] <= LEVELS[1])).all():
        raise ValueError("Bluebird state is non-finite or outside the registered pressure levels")
    relative_lon = states[clock <= ISSUE_S, :, 1] - boundary["longitude_deg"]
    direction = np.asarray([1 if row["bearing_deg"] == 90 else -1 for row in profile.aircraft()])
    if np.any(relative_lon * direction >= 0):
        raise ValueError("An aircraft crossed the study meridian before the issue observation")
    return clock, states, plans, issue_types, issue_waypoints, events, waypoint_sequence


def position(state):
    return {field: float(value) for field, value in zip(TRACK_FIELDS[:3], state[:3], strict=True)}


def scenario_row(profile_id, weather, name, variant, boundary, plan, aircraft_type, issue_fix, reports, clearance):
    return {
        "scenario_id": f"{profile_id}__{weather}__{name}__{variant}",
        "profile_id": profile_id, "weather_id": weather, "aircraft_id": name, "variant": variant,
        "boundary_id": boundary["id"], "boundary_lon_deg": boundary["longitude_deg"],
        "aircraft_type": aircraft_type, "true_airspeed_kt": GRID[profile_id].speed_kt,
        "issue_s": ISSUE_S, "target_s": TARGET_S, "filed_route": plan, "filed_route_available_s": 0,
        "next_filed_waypoint_ident_at_issue": issue_fix, "route_status_available_s": ISSUE_S,
        "reports": reports, "clearance": clearance,
    }


def prefix_job(job):
    profile_id, weather = job
    clock, states, plans, aircraft_types, issue_fixes, _, _ = simulate(
        profile_id, weather, "filed", stop_s=ISSUE_S,
    )
    boundary = next(row for row in frozen.lab._protocol()["boundaries"] if row["id"] == GRID[profile_id].boundary)
    commands = clearances(GRID[profile_id], states, plans)
    rows = []
    report_indices = np.searchsorted(clock, REPORT_S)
    for index, name in enumerate(IDS):
        if issue_fixes[name] != f"{name}IN":
            raise ValueError(f"{name}: aircraft had passed inbound waypoint by issue")
        reports = [{"time_s": time_s, "available_s": time_s, **position(states[report_index, index])}
                   for time_s, report_index in zip(REPORT_S, report_indices, strict=True)]
        for variant in VARIANTS:
            row = scenario_row(profile_id, weather, name, variant, boundary, plans[name], aircraft_types[name],
                               issue_fixes[name], reports, commands[name][variant])
            row["prefix_tracks_file"] = str(prefix_file(profile_id, weather))
            rows.append(row)
    return rows, clock, states, commands


def geodetic_to_fix(states, fix):
    target_lat = np.full(len(states), fix["lat_deg"])
    target_lon = np.full(len(states), fix["lon_deg"])
    bearing, _, distance = GEOD.inv(states[:, 1], states[:, 0], target_lon, target_lat)
    return bearing, distance


def first_response(clock, condition, start_s, explanation):
    observed = clock[(clock > start_s) & condition]
    if not len(observed):
        raise ValueError(f"No observable {explanation} after {start_s}s")
    return int(observed[0])


def confirm_event_sequences(clock, filed, direct, vector, commands, index, name):
    """Confirm motion using sampled true heading and WGS84 position after native action acceptance."""
    nominal, short, vectored = (result[1][:, index] for result in (filed, direct, vector))
    direct_event, = direct[5][name]
    vector_event, rejoin_event = vector[5][name]
    command = commands[name]["vector_rejoin"]
    target = command["rejoin_waypoint"]
    incoming_index = int(np.searchsorted(clock, ISSUE_S))
    rejoin_index = int(np.searchsorted(clock, REJOIN_S))
    final_track_start = int(np.searchsorted(clock, TARGET_S - FINAL_TRACK_WINDOW_S))
    _, _, direct_departure = GEOD.inv(nominal[:, 1], nominal[:, 0], short[:, 1], short[:, 0])
    _, _, vector_departure = GEOD.inv(nominal[:, 1], nominal[:, 0], vectored[:, 1], vectored[:, 0])
    direct_bearing, direct_distance = geodetic_to_fix(short, target)
    rejoin_bearing, rejoin_distance = geodetic_to_fix(vectored, target)
    vector_error = angular_error(vectored[:, 3], command["heading_deg"])
    vector_initial_error = float(vector_error[incoming_index])
    rejoin_error = angular_error(vectored[:, 3], rejoin_bearing)

    def ground_error(states, bearing):
        # Use the observed leg over the last minute to assess progress toward
        # a waypoint. Wind correction can put the aircraft nose off that leg.
        begin, end = states[final_track_start], states[-1]
        observed, _, _ = GEOD.inv(begin[1], begin[0], end[1], end[0])
        return float(angular_error(observed, bearing[final_track_start]))

    direct_ground_error = ground_error(short, direct_bearing)
    rejoin_ground_error = ground_error(vectored, rejoin_bearing)

    if (f"{name}BEND" not in filed[6][name] or f"{name}BEND" in direct[6][name]
            or direct_event["current_route_after_application"][:2] != [f"{name}RE", f"{name}2"]):
        raise ValueError(f"{name}: direct branch did not bypass the active filed bend")
    _, filed_fix_distance = geodetic_to_fix(nominal, target)
    issue_plan = filed[2][name]
    route_from_issue = [position(nominal[incoming_index]), *issue_plan[1:-1]]
    _, _, filed_legs = GEOD.inv(
        [row["lon_deg"] for row in route_from_issue[:-1]], [row["lat_deg"] for row in route_from_issue[:-1]],
        [row["lon_deg"] for row in route_from_issue[1:]], [row["lat_deg"] for row in route_from_issue[1:]],
    )
    shortening = float(np.sum(filed_legs) - filed_fix_distance[incoming_index])
    if shortening <= MIN_ENDPOINT_DIVERGENCE_M:
        raise ValueError(f"{name}: filed/direct route difference too small")
    if (direct_departure[-1] < MIN_ENDPOINT_DIVERGENCE_M or vector_departure[-1] < MIN_ENDPOINT_DIVERGENCE_M
            or direct_distance[-1] >= direct_distance[incoming_index] or direct_ground_error > SETTLED_DIRECTION_DEG):
        raise ValueError(f"{name}: weak endpoint separation or missing direct progress")
    if (not all(point is None for point in vector[6][name][incoming_index + 1:rejoin_index + 1])
            or vector_error[rejoin_index] > SETTLED_DIRECTION_DEG or vector_initial_error <= RESPONSE_DEG):
        raise ValueError(f"{name}: vector did not leave the route and settle on commanded heading")
    if (rejoin_error[rejoin_index] <= RESPONSE_DEG or rejoin_ground_error > SETTLED_DIRECTION_DEG
            or rejoin_distance[-1] >= rejoin_distance[rejoin_index]
            or rejoin_event["current_route_after_application"][:2] != [f"{name}RE", f"{name}2"]):
        raise ValueError(f"{name}: heading branch did not turn back toward the route")

    direct_event["first_kinematic_response_s"] = first_response(
        clock, direct_departure >= RESPONSE_M, ISSUE_S, "direct track divergence of 100 m",
    )
    direct_event["response_observation"] = "Horizontal separation from the filed continuation reaches 100 m."
    vector_event["first_kinematic_response_s"] = first_response(
        clock, (clock <= REJOIN_S) & (vector_error <= vector_initial_error - RESPONSE_DEG),
        ISSUE_S, "heading movement toward the vector",
    )
    vector_event["response_observation"] = "True heading moves at least 1 degree toward the commanded vector."
    rejoin_event["first_kinematic_response_s"] = first_response(
        clock, rejoin_error <= rejoin_error[rejoin_index] - RESPONSE_DEG,
        REJOIN_S, "heading movement toward rejoin fix",
    )
    rejoin_event["response_observation"] = "True heading error to the rejoin fix decreases by at least 1 degree."
    return {
        "filed_minus_direct_waypoint_polyline_m": shortening,
        "direct_divergence_from_filed_at_target_m": float(direct_departure[-1]),
        "vector_divergence_from_filed_at_target_m": float(vector_departure[-1]),
        "vector_heading_error_at_rejoin_issue_deg": float(vector_error[rejoin_index]),
        "absolute_change_from_issue_to_commanded_heading_deg": vector_initial_error,
        "absolute_change_from_issue_to_achieved_heading_at_rejoin_issue_deg":
            float(angular_error(vectored[rejoin_index, 3], vectored[incoming_index, 3])),
        "direct_distance_to_rejoin_fix_at_target_m": float(direct_distance[-1]),
        "rejoin_distance_to_rejoin_fix_at_target_m": float(rejoin_distance[-1]),
        "rejoin_turn_error_before_and_after_deg": [float(rejoin_error[rejoin_index]), float(rejoin_error[-1])],
        "direct_heading_error_to_fix_at_target_deg": float(angular_error(short[-1, 3], direct_bearing[-1])),
        "direct_ground_track_error_final_minute_deg": direct_ground_error,
        "rejoin_ground_track_error_final_minute_deg": rejoin_ground_error,
        "rejoin_fix_reached_by_target": f"{name}RE" in vector[6][name] and vector[6][name][-1] != f"{name}RE",
    }


def outcome_job(job):
    profile_id, weather = job
    rows, prefix_clock, prefix_states, commands = prefix_job(job)
    runs = tuple(simulate(profile_id, weather, variant, stop_s=TARGET_S, commands=commands)
                 for variant in VARIANTS)
    clock = runs[0][0]
    for run in runs:
        np.testing.assert_array_equal(run[0], clock)
        np.testing.assert_array_equal(run[0][:len(prefix_clock)], prefix_clock)
        np.testing.assert_array_equal(run[1][:len(prefix_clock)], prefix_states)
        if (run[2:5] != runs[0][2:5] or any(run[6][name][:len(prefix_clock)] != runs[0][6][name][:len(prefix_clock)]
                                             for name in IDS)):
            raise ValueError(f"Matched filed route or waypoint sequence differs at issue for {profile_id} / {weather}")
    targets = []
    for index, name in enumerate(IDS):
        confirmation = confirm_event_sequences(clock, *runs, commands, index, name)
        for row, run in zip(rows[index * len(VARIANTS):(index + 1) * len(VARIANTS)], runs, strict=True):
            _, states, plan, _, _, events, _ = run
            targets.append({
                **{key: row[key] for key in ("scenario_id", "profile_id", "boundary_id", "boundary_lon_deg",
                                            "weather_id", "aircraft_id", "variant", "issue_s", "target_s")},
                "issue_position": position(prefix_states[-1, index]),
                "target_position": position(states[-1, index]),
                "filed_heading_deg_at_issue": float(prefix_states[-1, index, 3]),
                "next_filed_waypoint_at_issue": next(fix for fix in plan[name]
                                                    if fix["ident"] == row["next_filed_waypoint_ident_at_issue"]),
                "clearance_events": events[name], "dynamics_confirmation": confirmation,
                "prefix_tracks_file": row["prefix_tracks_file"],
                "full_tracks_file": str(full_file(profile_id, weather, row["variant"])),
            })
    return rows, prefix_clock, prefix_states, targets, clock, tuple(run[1] for run in runs)


def prefix_file(profile_id, weather):
    return Path("evidence/prefix_tracks") / f"{profile_id}__{weather}.npz"


def full_file(profile_id, weather, variant):
    return Path("verification/full_tracks") / f"{profile_id}__{weather}__{variant}.npz"


def map_job(job_and_stage):
    job, stage = job_and_stage
    try:
        result = prefix_job(job) if stage == "prepare" else outcome_job(job)
    except (AssertionError, ValueError, RuntimeError) as exc:
        raise ValueError(f"{stage} gate failed for {job[0]} / {job[1]}: {exc}") from exc
    return job, result


def batches(profile_ids, stage, workers):
    jobs = [(job, stage) for job in product(profile_ids, WINDS)]
    if workers == 1:
        yield from map(map_job, jobs)
    else:
        with ProcessPoolExecutor(max_workers=workers) as pool:
            yield from pool.map(map_job, jobs)


def source_registration():
    import bluebird_dt

    checkout = BLUEBIRD_CHECKOUT
    commit = subprocess.check_output(["git", "-C", str(checkout), "rev-parse", "HEAD"], text=True).strip()
    modified = subprocess.check_output(["git", "-C", str(checkout), "status", "--porcelain", "--untracked-files=no"],
                                       text=True).strip()
    checkout_package = checkout / "bluebird-dt/bluebird_dt"
    installed = Path(bluebird_dt.__file__).parent
    python_sources = [path.relative_to(checkout_package) for path in sorted(checkout_package.rglob("*.py"))]
    if (version("bluebird-dt") != "0.4.0" or commit != frozen.lab.BLUEBIRD_COMMIT or modified or not python_sources
            or any((installed / path).read_bytes() != (checkout_package / path).read_bytes()
                   for path in python_sources)):
        raise ValueError("Use Bluebird 0.4.0 with Python source matching the pinned checkout")
    return {
        "source_type": "simulated",
        "bluebird_version": version("bluebird-dt"), "bluebird_commit": commit,
        "verified_bluebird_python_sources": len(python_sources),
        "profiles": {key: {**asdict(value), "aircraft": value.aircraft()} for key, value in GRID.items()},
        "profile_order": list(GRID), "weather": frozen.lab._protocol()["weather"],
        "clock_s": {"step": frozen.lab._protocol()["clock"]["step_s"], "report": list(REPORT_S),
                    "issue": ISSUE_S, "vector_rejoin_execution": REJOIN_S, "target": TARGET_S},
        "design": {
            "variants": list(VARIANTS), "pilot_profiles": list(PILOT_PROFILES),
            "geom": {"inbound_fix_km_before_meridian": INBOUND_KM, "bend_km_before_meridian": BEND_BACK_KM,
                     "bend_km_north_of_inbound_geodesic": BEND_NORTH_KM, "rejoin_km_beyond_meridian": REJOIN_KM},
            "vector_deg_south_from_issue_heading_before_rounding_to_5_deg": VECTOR_DEG,
            "limitation": "Scripted lateral options in a kinematic simulator with uniform prevailing wind and "
                          "optional synthetic aircraft-specific gust streams. Simulated reports are exact position "
                          "fixes. The default pilot accepts without a behavioral delay. Clearances are applied "
                          "independently and simultaneously in a roster. No traffic-controller response or conflict "
                          "avoidance is simulated. Rejoin denotes clearance onto a leg to a downstream filed fix.",
        },
        "source_sha256": {str(path.relative_to(ROOT)): digest(path) for path in [
            Path(__file__), ROOT / "forecast_agents/budget_profiles.py",
            ROOT / "scripts/simulate_oceanic_twin_cadence.py", ROOT / "scripts/run_jfk_weather_scenarios.py", PROTOCOL,
        ]},
    }


def pilot(out, workers):
    source_registration()
    passed = []
    for (profile_id, weather), result in batches(PILOT_PROFILES, "pilot", workers):
        passed.append({"profile_id": profile_id, "weather_id": weather, "flight_branches": len(result[3]),
                       "matched_prefix": True, "clearance_acceptance_and_kinematics": True})
        print(f"Pilot passed: {profile_id} / {weather}", flush=True)
    write_records(out / "audit/simulator_pilot.json", {
        "simulator_sha256": digest(Path(__file__)),
        "gates": passed, "results_released": False, "target_rows_retained": 0,
        "development_history": [
            "Initial 25-degree trial exceeded a 3-degree true-heading-to-fix check under gusts.",
            "Final pilot uses the approved 20-degree relative offset, rounded to the nearest 5 degrees. "
            "Direct and rejoin use last-minute ground-track-to-fix alignment because a "
            "wind-corrected heading can differ from the observed ground track.",
        ],
    })
    return len(passed)


def prepare(out, workers):
    audit = out / "audit/simulator_pilot.json"
    if not audit.is_file() or json.loads(audit.read_text())["simulator_sha256"] != digest(Path(__file__)):
        raise ValueError("Run the two-boundary simulator pilot on this source before preparing evidence")
    write_records(out / "audit/simulation_registration.json", source_registration())
    rows, assets = [], {}
    for (profile_id, weather), (case_rows, clock, states, _) in batches(GRID, "prepare", workers):
        asset = prefix_file(profile_id, weather)
        write_tracks(out / asset, clock, states)
        assets[str(asset)] = digest(out / asset)
        rows.extend(case_rows)
    visible = Path("evidence/route_visible_inputs.jsonl")
    write_records(out / visible, rows, jsonl=True)
    assets[str(visible)] = digest(out / visible)
    write_records(out / "audit/evidence_manifest.json", {
        "profile_order": list(GRID), "scenario_count": len(rows), "cutoff_s": ISSUE_S,
        "source_registration_sha256": digest(out / "audit/simulation_registration.json"), "assets_sha256": assets,
    })
    return len(rows)


def release(out, workers, seal_path, seal_sha256):
    if digest(seal_path) != seal_sha256:
        raise ValueError("Forecast seal sha256 differs")
    registration = out / "audit/simulation_registration.json"
    if json.loads(registration.read_text()) != source_registration():
        raise ValueError("Registered simulator or source files differ")
    evidence_manifest = json.loads((out / "audit/evidence_manifest.json").read_text())
    evidence_digests = evidence_manifest["assets_sha256"]
    seal = json.loads(seal_path.read_text())
    predictions = seal_path.parent / "frozen_predictions.jsonl"
    if (seal["issue_evidence_sha256"] != evidence_digests["evidence/route_visible_inputs.jsonl"]
            or seal["predictions_sha256"] != digest(predictions)
            or seal["scenario_count"] != evidence_manifest["scenario_count"]
            or seal["prediction_row_count"] != 8 * evidence_manifest["scenario_count"]
            or seal["forecast_target_data_read"] is not False or seal["withheld_command_first_available_s"] != REJOIN_S):
        raise ValueError("The forecast seal does not cover all rows of the frozen issue evidence")
    if any(digest(out / path) != expected for path, expected in evidence_digests.items()):
        raise ValueError("Prefix evidence differs from the frozen manifest")
    visible = [json.loads(line) for line in (out / "evidence/route_visible_inputs.jsonl").read_text().splitlines()]
    rows, targets, full_tracks = [], [], []
    for (profile_id, weather), result in batches(GRID, "release", workers):
        case_rows, prefix_clock, prefix_states, case_targets, clock, states = result
        with np.load(out / prefix_file(profile_id, weather)) as archive:
            np.testing.assert_array_equal(archive["time_s"], prefix_clock)
            np.testing.assert_array_equal(archive["states"], prefix_states)
        rows.extend(case_rows)
        targets.extend(case_targets)
        full_tracks.extend((full_file(profile_id, weather, variant), clock, track)
                           for variant, track in zip(VARIANTS, states, strict=True))
    if visible != rows or len(rows) != len(targets) or digest(seal_path) != seal_sha256:
        raise ValueError("The regenerated issue evidence, scenario coverage or forecast seal differs")
    paths = {}
    for path, clock, tracks in full_tracks:
        write_tracks(out / path, clock, tracks)
        paths[str(path)] = digest(out / path)
    target_path = Path("verification/route_targets.jsonl")
    write_records(out / target_path, targets, jsonl=True)
    paths[str(target_path)] = digest(out / target_path)
    write_records(out / "audit/outcome_manifest.json", {
        "forecast_seal_sha256": seal_sha256, "evidence_manifest_sha256": digest(out / "audit/evidence_manifest.json"),
        "profile_order": list(GRID), "scenario_count": len(targets), "full_roster_branch_triplets": len(GRID) * len(WINDS),
        "native_clearance_events": sum(len(row["clearance_events"]) for row in targets),
        "failed_scenarios": [], "assets_sha256": paths,
    })
    return len(targets)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=("pilot", "prepare", "release"))
    parser.add_argument("--out", type=Path, default=OUT)
    parser.add_argument("--workers", type=int, choices=range(1, 9), default=4)
    parser.add_argument("--forecast-seal", type=Path)
    parser.add_argument("--forecast-seal-sha256")
    args = parser.parse_args()
    if args.stage == "pilot":
        count = pilot(args.out, args.workers)
    elif args.stage == "prepare":
        count = prepare(args.out, args.workers)
    else:
        if args.forecast_seal is None or args.forecast_seal_sha256 is None:
            parser.error("release requires the forecast seal and its verified sha256")
        count = release(args.out, args.workers, args.forecast_seal, args.forecast_seal_sha256)
    print(f"{args.stage}: {count} rows verified", flush=True)


if __name__ == "__main__":
    main()
