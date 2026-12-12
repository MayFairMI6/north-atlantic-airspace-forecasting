"""SUBSTANTIVE. Generate fresh issue evidence and sealed Bluebird review outcomes."""
import argparse
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from hashlib import sha256
from itertools import product
import json
from pathlib import Path

import numpy as np

from . import intent_dynamics as route
from . import storm_bypass as storm
from .budget_profiles import GRID

OUT = route.ROOT / "outputs/forecast_pilot/clearance_review_v1"
DOMAINS = ("route", "storm")
WINDS = ("steady", "gusts")
METER = 1000
ISSUE = 1500


def registry():
    panels = {}
    for index, (name, old) in enumerate(GRID.items()):
        for domain in DOMAINS:
            panel = f"{domain}_{name.removeprefix('budget_')}"
            panels[panel] = {
                "domain": domain, "site": old.boundary,
                "profile": dict(boundary=old.boundary,
                                start_distance_km=old.start_distance_km + 4.13 + .037 * index,
                                speed_kt=old.speed_kt + .68, direction_order=old.direction_order,
                                level_rotation=(old.level_rotation+1)%len(route.IDS),
                                simulation_seed=84001 + 41*index,
                                schedule_seed=44009 + 37*index),
                "bend_km": 12 + 3*(index%6),
                "entry_km": 36 + 3*(index%4),
                "storm_design_index": index,
            }
    return panels


def save(path, value):
    payload = json.dumps(value, indent=2, allow_nan=False)+"\n"
    if path.exists() and path.read_text()!=payload:
        raise ValueError(f"Sealed artifact differs: {path}")
    if not path.exists():
        temp = path.with_suffix(".tmp")
        temp.write_text(payload)
        temp.replace(path)


def read(path):
    return json.loads(path.read_text())


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def background(site):
    boundary, = [b for b in route.frozen.lab._protocol()["boundaries"] if b["id"]==site]
    return boundary["longitude_deg"],boundary["latitude_deg"]


def storm_design(spec, lane):
    # Shift the obstacle relative to the aircraft and vary bypass separation.
    # All lengths are in the scenario's local east/north projection.
    n = spec["storm_design_index"]
    lon,lat = background(spec["site"])
    left = 4 + 16*((n+2*lane)%6)
    width = 44 + 5*((n+lane)%4)
    half = 8 + 2*((n+lane)%4)
    lateral = half + 14 + 3*((n+3*lane)%5)
    right = left + width
    rejoin = right + 105
    finish = max(rejoin + 70, 320)
    return {
        "centre_lon_lat":[lon,lat+(.23*(lane-1.5))], "issue_s":ISSUE,"horizon_s":600,
        "duration_s":3000,"step_s":2,
        "start_east_north_km":[-spec["profile"]["start_distance_km"]-1.7*lane,0],
        "filed_east_north_km":[[0,0],[finish,0]],
        "polygon_bounds_east_north_km":[left,-half,right,half],
        "upper_bypass_east_north_km":[[left-14,lateral],[right+24,lateral],[rejoin,0],[finish,0]],
        "lower_bypass_east_north_km":[[left-14,-lateral],[right+24,-lateral],[rejoin,0],[finish,0]],
        "speed_kt":spec["profile"]["speed_kt"]+lane,
        "flight_level":350+10*lane,
        "gust_seed":94009+53*n+lane,
    }


def case_id(lane, weather):
    return f"A{lane+1}_{weather}"


def route_panel(panel, spec, full):
    from .budget_profiles import Profile
    # Each worker processes one panel at a time. These settings only affect
    # the existing native action simulator within this worker.
    route.GRID[panel] = Profile(**spec['profile'])
    route.BEND_NORTH_KM = spec["bend_km"]
    route.INBOUND_KM = spec["entry_km"]
    answer = {}
    for weather in WINDS:
        if full:
            rows,_,_,targets,_,_ = route.outcome_job((panel,weather))
        else:
            rows,*_ = route.prefix_job((panel,weather))
        for lane in range(len(route.IDS)):
            key=case_id(lane,weather)
            start=lane*len(route.VARIANTS)
            group=rows[start:start+len(route.VARIANTS)]
            if full:
                wanted=targets[start:start+len(route.VARIANTS)]
                answer[key] = {
                    "branches": {r["variant"]:r["target_position"] for r in wanted},
                    "verified_reports":group[0]["reports"],
                }
            else:
                answer[key]=dict(weather=weather,route_branches=group)
    return answer


def storm_panel(spec, full):
    answer={}
    for lane,weather in product(range(len(route.IDS)),WINDS):
        key=case_id(lane,weather)
        d=storm_design(spec,lane)
        prefix=storm.simulate(d,weather)
        if full:
            variants={name:storm.simulate(d,weather,name) for name in ("filed","upper","lower")}
            if any(v["prefix_sha256"]!=prefix["prefix_sha256"] for v in variants.values()):
                raise ValueError("Storm continuation changed pre-issue states")
            answer[key]={k:v for k,v in variants.items() if k!="filed"}
        else:
            answer[key]=dict(weather=weather,design=d,prefix=prefix)
    return answer


def job(item):
    panel,spec,full=item
    try:
        cases=(route_panel(panel,spec,full) if spec["domain"]=="route" else storm_panel(spec,full))
        print(panel, "verified",flush=True)
        return panel,cases,None
    except (ValueError, AssertionError) as exc:
        print(panel, "failed",str(exc),flush=True)
        return panel,None,str(exc)


def batch(stage,workers):
    registered=read(OUT/'registry.json')
    if stage=="targets":
        sealed=read(OUT/'decision_seal.json')
        for name,checksum in sealed["inputs"].items():
            if digest(OUT/name)!=checksum:
                raise ValueError(f"Frozen review input differs: {name}")
        registered={k:v for k,v in registered.items() if k in read(OUT/'issue.json')["panels"]}
    jobs=[(k,v,stage in ("pilot","targets")) for k,v in registered.items()
          if stage!="pilot" or k.endswith("_01")]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        output=list(pool.map(job,jobs))
    if stage=="targets":
        issued=read(OUT/"issue.json")["panels"]
        for panel,cases,error in output:
            if error is not None:
                continue
            for case, result in cases.items():
                original=issued[panel][case]
                if registered[panel]["domain"]=="route":
                    if result["verified_reports"]!=original["route_branches"][0]["reports"]:
                        raise ValueError(f"Issue reports changed: {panel}/{case}")
                else:
                    if any(v["prefix_sha256"]!=original["prefix"]["prefix_sha256"] for v in result.values()):
                        raise ValueError(f"Storm issue prefix changed: {panel}/{case}")
    result={"panels":{k:v for k,v,e in output if e is None},
            "failures":{k:e for k,v,e in output if e is not None}}
    if stage=="pilot":
        result["panels"]={k:len(v) for k,v in result["panels"].items()}
    save(OUT/(stage+".json"),result)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage",choices=["register","pilot","issue","targets"])
    parser.add_argument("--workers",type=int,default=6)
    args=parser.parse_args()
    if args.stage=="register":
        OUT.mkdir(exist_ok=True,parents=True)
        save(OUT/'registry.json',registry())
    else:
        batch(args.stage,args.workers)
