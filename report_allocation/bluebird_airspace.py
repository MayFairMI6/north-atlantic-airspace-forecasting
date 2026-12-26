"""SUBSTANTIVE: one shared simulated airspace per scenario, flown in Bluebird.

Recorded snapshots stack flights from different days.  Here about 24 aircraft
share one clock and airspace, so encounters arise from the traffic and the
simulator's position is known at every step.

Drawn from recorded windows of a site: position, level, track, speed, and the
timing of the reports (all from the same window, so their joint pattern is
kept).  Start positions are shifted at random so scenarios are not copies.
Invented: where the turns happen.  Each aircraft flies legs of ``LEG_MIN``
minutes; at each fix its course and speed change by an amount drawn from the
recorded changes between reports, course changes scaled by ``turn_scale``.
That scale, one per site, is the only fitted number (see ``bluebird_check``).

Not modelled: controllers, weather fields (recorded ground speeds already
include wind), level changes and equipment differences.

    .venv/bin/python -m report_allocation.bluebird_airspace --study STUDY \
        --scenarios 20 --out OUT

Writes ``SITE_positions.npz`` in the recorded cohorts' schema (rows grouped by
scenario) plus ``SITE_tracks.npz``: ``xy`` (rows, steps, 2) simulated site-frame
metres and ``time_s`` (steps,) from the decision to the last report.
"""
import argparse
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import time

import numpy as np

from .snapshots import hour_distance
from .windows import EARTH_RADIUS_M, SITES, load_site

STEP_S = 10
HISTORY_S = 2400          # simulated time before the decision
LOOKAHEAD_S = 1500        # simulated time after the decision
LEG_MIN = 10.0
AIRCRAFT = 24
ALONG_SHIFT_M, ACROSS_SHIFT_M = 150e3, 40e3
ENTRY_SPACING_M = 50 * 1852.0  # same-level aircraft enter at least this far apart
KNOT = 1852 / 3600


def course(velocity):
    return np.degrees(np.arctan2(velocity[:, 0], velocity[:, 1])) % 360


def recorded_changes(windows):
    """Signed course (deg) and speed (m/s) change from the last interval to the next."""
    before = (windows.report_xy[:, 2] - windows.report_xy[:, 1]) / -windows.report_t[:, 1, None]
    after = (windows.truth_xy - windows.report_xy[:, 2]) / windows.horizon_s[:, None]
    turn = (course(after) - course(before) + 180) % 360 - 180
    return turn, np.linalg.norm(after, axis=1) - np.linalg.norm(before, axis=1)


def usable(windows):
    """Windows whose report timing fits the simulated span and gives stable changes."""
    return np.flatnonzero((windows.report_t[:, 0] >= -HISTORY_S) & (windows.report_t[:, 1] <= -60)
                          & (windows.report_t[:, 1] - windows.report_t[:, 0] >= 60)
                          & (windows.horizon_s >= 60) & (windows.horizon_s <= LOOKAHEAD_S))


def unit(degrees):
    return np.stack([np.sin(np.radians(degrees)), np.cos(np.radians(degrees))], axis=-1)


def plan(windows, changes, turn_scale, rng):
    """Rows of recorded windows plus fixes (n, legs+1, 2) and leg speeds (n, legs)."""
    hours = windows.hour_of_day
    near = np.flatnonzero(hour_distance(hours, hours[rng.integers(len(windows))]) <= 1.0)
    rng.shuffle(near)
    velocity = (windows.report_xy[:, 2] - windows.report_xy[:, 1]) / -windows.report_t[:, 1, None]
    speed, track = np.linalg.norm(velocity, axis=1), course(velocity)
    legs = int(np.ceil((HISTORY_S + LOOKAHEAD_S) / (LEG_MIN * 60))) + 2
    rows, fixes, speeds = [], [], []
    for row in near:
        if len(rows) == AIRCRAFT:
            break
        pick = rng.integers(len(changes[0]), size=(2, legs))
        turns = turn_scale * changes[0][pick[0]]
        # A random phase puts the first fix part-way through a leg.
        minutes = np.full(legs, LEG_MIN)
        minutes[0] *= rng.uniform(0.1, 1.0)
        # Undo the turns expected before the decision so the site's flow direction is kept.
        past = int(HISTORY_S / (LEG_MIN * 60))
        courses = track[row] + np.cumsum(turns) - np.sum(turns[:past])
        # Speeds vary around the aircraft's own recorded speed; they do not accumulate.
        leg_speed = np.maximum(speed[row] + changes[1][pick[1]] - np.median(changes[1]), 180.0)
        steps = unit(courses) * (leg_speed * minutes * 60)[:, None]
        path = np.concatenate([np.zeros((1, 2)), np.cumsum(steps, axis=0)])
        shift = (unit(track[row]) * rng.uniform(-ALONG_SHIFT_M, ALONG_SHIFT_M)
                 + unit(track[row] + 90) * rng.uniform(-ACROSS_SHIFT_M, ACROSS_SHIFT_M))
        start = windows.report_xy[row, 2] + shift - unit(track[row]) * speed[row] * HISTORY_S
        if any(abs(windows.altitude_ft[row] - windows.altitude_ft[other]) < 1000
               and np.linalg.norm(start - fixes[k][0]) < ENTRY_SPACING_M for k, other in enumerate(rows)):
            continue
        rows.append(row)
        fixes.append(start + path)
        speeds.append(leg_speed)
    return np.array(rows), np.array(fixes), np.array(speeds)


def fly(fixes, speeds, flight_levels, lat0):
    """Fly every aircraft together in Bluebird; site-frame metres (steps, n, 2)."""
    from bluebird_dt.core import Airspace, Area, Fixes, Pos2D, Pos3D, Route, Sector, Volume
    from bluebird_dt.predictor.simple_predictor import SimplePredictor
    from bluebird_dt.scenario_manager import Custom

    k = np.cos(np.radians(lat0))

    def lat_lon(xy):
        return float(np.degrees(xy[1] / EARTH_RADIUS_M)), float(np.degrees(xy[0] / EARTH_RADIUS_M / k))

    corners = np.array([lat_lon(p) for p in fixes.reshape(-1, 2)])
    (south, west), (north, east) = corners.min(axis=0) - 3, corners.max(axis=0) + 3
    area = Area([Pos2D(*c) for c in ((south, west), (south, east), (north, east), (north, west))])
    names = [f"A{i:02d}" for i in range(len(fixes))]
    points = {f"{name}F{j}": Pos2D(*lat_lon(p)) for name, path in zip(names, fixes) for j, p in enumerate(path)}
    airspace = Airspace({"OCEANIC": Sector([Volume(area, 250, 450)])}, Fixes(points))
    routes = {name: Route(filed=[f"{name}F{j}" for j in range(fixes.shape[1])]) for name in names}
    scenario = Custom(num_aircraft=0, airspace=airspace, routes=list(routes.values()), random_seed=0,
                      fl_limits=(250, 450))
    for i, name in enumerate(names):
        start, following = (Pos2D(*lat_lon(fixes[i, j])) for j in (0, 1))
        level = float(flight_levels[i])
        scenario.add_aircraft_with_coordinations(0, name, Pos3D(start.lat, start.lon, level), start.bearing_to(following),
                                                 speeds[i, 0] / KNOT, routes[name], level, level, on_route=True)
    predictor = SimplePredictor(STEP_S / 2, 1.5, airspace.fixes)
    manager = scenario.create_env_manager(predictor=predictor)
    sim = scenario.to_simulator(predictor=predictor, env_manager=manager, save_log_to_file=False, save_csv=False,
                                autosave_interval=None, attach_context_to_logger=False)
    count = (HISTORY_S + LOOKAHEAD_S) // STEP_S + 1
    out = np.empty((count, len(names), 2))
    # Leg changes follow the planned clock.
    ends = np.cumsum(np.linalg.norm(np.diff(fixes, axis=1), axis=-1) / speeds, axis=1)
    for s in range(count):
        aircraft = sim.manager.environment.aircraft
        if len(aircraft) != len(names):
            raise RuntimeError(f"Roster changed at {s * STEP_S} s")
        for i, name in enumerate(names):
            a = aircraft[name]
            out[s, i] = (np.radians(a.lon) * EARTH_RADIUS_M * k, np.radians(a.lat) * EARTH_RADIUS_M)
            leg = min(np.searchsorted(ends[i], s * STEP_S, side="right"), speeds.shape[1] - 1)
            a.selected_instructions.cas = speeds[i, leg] / KNOT
        if s < count - 1:
            sim.evolve(STEP_S)
    return out


def scenario(task):
    study, site, turn_scale, seed, number, days = task
    windows = load_site(study, site)
    raw = dict(np.load(Path(study) / SITES[site]))
    lat0 = float(raw["origin_lat_lon_ft"][:, 0].mean())  # the frame load_site uses
    windows = windows.subset(usable(windows))
    half = windows.subset(np.flatnonzero(windows.utc_day % 2 == days))
    rng = np.random.default_rng([seed, number, list(SITES).index(site)])
    rows, fixes, speeds = plan(windows, recorded_changes(half), turn_scale, rng)
    w = windows.subset(rows)
    started = time.time()
    path = fly(fixes, speeds, np.round(w.altitude_ft / 100), lat0)
    seconds = time.time() - started
    clock = np.arange(len(path)) * STEP_S - HISTORY_S

    def at(t):  # position of each aircraft at its own time t (n,), linear between steps
        return np.stack([[np.interp(t[i], clock, path[:, i, d]) for d in (0, 1)] for i in range(len(w))])

    cutoff = at(np.zeros(len(w)))
    lat = np.degrees(cutoff[:, 1] / EARTH_RADIUS_M)
    lon = np.degrees(cutoff[:, 0] / EARTH_RADIUS_M / np.cos(np.radians(lat0)))
    # Site frame back to local metres about each cutoff report, as in the cohorts.
    scale = np.stack([np.cos(np.radians(lat0)) / np.cos(np.radians(lat)), np.ones(len(w))], axis=-1)
    reports = np.stack([(at(w.report_t[:, r]) - cutoff) / scale for r in range(3)], axis=1)
    target = (at(w.horizon_s) - cutoff) / scale
    pad = lambda a: np.concatenate([a, np.zeros(a.shape[:-1] + (1,))], axis=-1)
    return {"cutoff": np.full(len(w), 86400.0 * number), "side": raw["side"][w.index],
            "history_time_s": w.report_t, "positions_m": pad(reports), "horizon_s": w.horizon_s,
            "target_m": pad(target), "origin_lat_lon_ft": np.column_stack([lat, lon, w.altitude_ft]),
            "scenario": np.full(len(w), number)}, path[clock >= 0].transpose(1, 0, 2), lat0, seconds


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--study", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--scenarios", type=int, default=20)
    parser.add_argument("--turn-scale", type=float, nargs=2, default=(1.1, 1.3),
                        help="one per site, fitted on odd recorded days")
    parser.add_argument("--fit-days", type=int, choices=(0, 1), default=1, help="parity of days supplying changes")
    parser.add_argument("--seed", type=int, default=20261226)
    parser.add_argument("--workers", type=int, default=6)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    tasks = [(args.study, site, scale, args.seed, n, args.fit_days)
             for site, scale in zip(SITES, args.turn_scale, strict=True) for n in range(args.scenarios)]
    started = time.time()
    with ProcessPoolExecutor(args.workers) as pool:
        done = list(pool.map(scenario, tasks))
    meta = {"scenarios": args.scenarios, "turn_scale": args.turn_scale, "seed": args.seed, "fit_days": args.fit_days,
            "sites": {}}
    for s, site in enumerate(SITES):
        part = done[s * args.scenarios:(s + 1) * args.scenarios]
        rows = {key: np.concatenate([p[0][key] for p in part]) for key in part[0][0]}
        np.savez_compressed(args.out / f"{site}_positions.npz", **rows)
        np.savez_compressed(args.out / f"{site}_tracks.npz", time_s=np.arange(part[0][1].shape[1]) * STEP_S,
                            xy=np.concatenate([p[1] for p in part]).astype(np.float32))
        meta["sites"][site] = {"lat0_deg": float(part[0][2]), "aircraft": len(rows["cutoff"]),
                               "seconds_per_scenario": round(float(np.mean([p[3] for p in part])), 2)}
    (args.out / "manifest.json").write_text(json.dumps(meta, indent=1) + "\n")
    print(json.dumps(meta["sites"]), f"wall {time.time() - started:.1f} s")


if __name__ == "__main__":
    main()
