"""SUBSTANTIVE. Construct issue-time review menus from frozen FlowATC-derived forecasts."""
from hashlib import sha256
from itertools import combinations
import json
import random
from statistics import fmean

import numpy as np

from . import intent_forecasts as forecast
from . import intent_forecasts_flyby as flyby
from . import storm_bypass as storm
from .review_panels import OUT, read, save

ASSIGNMENT_SEED = 68241
REVIEW_BUDGET = 2


def coords(position):
    return [position.lat_deg, position.lon_deg]


def route_paths(case):
    rows = case["route_branches"]
    track, filing = forecast.track_and_filing(rows[0])
    paths = {}
    for row in rows:
        command = forecast.visible_command(row["clearance"], filing, forecast.ISSUE_S)
        fixes = flyby.remaining_fixes(filing, command.target_fix if command else None)
        trajectory = flyby.navigate(track, fixes, command.vector_heading_deg if command else None)
        flyby.check_path(trajectory, fixes, track, row["scenario_id"])
        paths[row["variant"]] = trajectory.endpoint
    routes = {"filed_waypoints":[[fix.ident,*coords(fix.position)] for fix in filing.fixes],
              "next_filed_waypoint":filing.next_fix_ident,
              "possible_clearances":[row["clearance"]["text"] for row in rows if row["clearance"]]}
    return track, paths, flyby.navigate(track).endpoint, routes


def storm_paths(case):
    spec = case["design"]
    track = forecast.Track(tuple(forecast.Position(*p) for p in case["prefix"]["reports"]))
    _,inverse = storm.coordinates(spec)
    fixes = {k:forecast.Position(*reversed(inverse.transform(*(np.asarray(v)*1000))))
             for k,v in storm.fixes_xy(spec).items()}
    bearing,speed=track.latest_velocity()
    length=speed*spec["horizon_s"]
    def walk(names):
        remaining=length
        point=track.origin
        for name in names:
            target=fixes[name]
            bearing,_,distance=point.inverse(target)
            if remaining<distance:
                return point.forward(bearing,remaining)
            point=target
            remaining-=distance
        return point
    # Geometry enters through the prescribed alternatives; no realized bypass or future state enters.
    alternatives={k:v for k,v in storm.routes().items() if k!="filed"}
    geometry={"polygon_bounds_east_north_km":spec["polygon_bounds_east_north_km"],
              "projection_centre_lon_lat":spec["centre_lon_lat"],
              "filed_waypoints":spec["filed_east_north_km"],
              "upper_waypoints":spec["upper_bypass_east_north_km"],
              "lower_waypoints":spec["lower_bypass_east_north_km"],
              "coordinates":"Route waypoints and polygon bounds use the same local projection in km."}
    return track,{k:walk(v) for k,v in alternatives.items()},track.origin.forward(bearing,length),geometry


def prepare():
    issue=read(OUT/"issue.json")
    if (OUT/"targets.json").exists():
        raise ValueError("Prepare menus before publishing targets")
    meta=read(OUT/"registry.json")
    models,arc,cal=forecast.legacy_model()
    menus,points,assign={},{},{}
    failures=dict(issue["failures"])
    generator=random.Random(ASSIGNMENT_SEED)
    for panel,cases in issue["panels"].items():
        domain=meta[panel]["domain"]
        menu={}; by_case={}
        try:
            for identifier,case in cases.items():
                track,paths,straight,geometry=route_paths(case) if domain=="route" else storm_paths(case)
                scale=forecast.local_scale(track.origin,arc)
                base,draws=forecast.bare_forecast(track,models,scale)
                offsets={label:forecast.east_north(p,track.origin,scale)-forecast.east_north(straight,track.origin,scale)
                         for label,p in paths.items()}
                conditional={}
                for method,position in base.items():
                    conditional[method]={label:coords(forecast.position_from_offset(position+off,track.origin,scale))
                                         for label,off in offsets.items()}
                centers=conditional[forecast.METHODS[1]]
                positions=[forecast.Position(*p) for p in centers.values()]
                spread=fmean(a.inverse(b)[2] for a,b in combinations(positions,2))
                menu[identifier]=dict(weather=case["weather"],reports_lat_lon_deg=[coords(p) for p in track.positions],
                                      route_geometry=geometry, possible_flow_endpoints_lat_lon_deg=centers,
                                      endpoint_spread_m=spread)
                by_case[identifier]=dict(origin=coords(track.origin),scale_m_per_degree=scale.tolist(),
                                         branches={k:v.tolist() for k,v in offsets.items()},points=conditional,
                                         bare_velocity_en_m=base[forecast.METHODS[0]].tolist(),
                                         bare_flow_en_m=draws.reshape(-1,2).tolist())
        except ValueError as exc:
            failures[panel]=str(exc)
            continue
        menus[panel]=dict(domain=domain,site=meta[panel]["site"],review_budget=REVIEW_BUDGET,cases=menu)
        points[panel]=by_case
        assign[panel]={key:generator.choice(sorted(row["branches"])) for key,row in sorted(by_case.items())}
    if not menus:
        raise ValueError("No valid review menus")
    save(OUT/"menus.json",dict(panels=menus,failures=failures))
    save(OUT/"forecasts.json",dict(panels=points,source_calibration_differences_m=cal))
    save(OUT/"assigned_log.json",dict(seed=ASSIGNMENT_SEED,panels=assign))
    print(f"Published {len(menus)} menus and {len(failures)} issue/forecast gate failures")


if __name__=="__main__":
    prepare()
