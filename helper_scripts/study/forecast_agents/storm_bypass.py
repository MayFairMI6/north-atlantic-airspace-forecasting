"""SUBSTANTIVE. Separate knowledge of a synthetic obstruction from its selected bypass."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

import numpy as np
from pyproj import Transformer

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/forecast_pilot/storm_detour_v1'
NORTH, SOUTH = 'upper', 'lower'


def read(name):
    return json.loads((OUT/name).read_text())


def save(name, data):
    p = OUT/name
    body = json.dumps(data, indent=2, allow_nan=False)+'\n'
    if p.exists() and p.read_text()!=body:
        raise ValueError(f'Existing receipt differs: {name}')
    if not p.exists():
        p.write_text(body)


def coordinates(design):
    lon,lat = design['centre_lon_lat']
    projection = f'+proj=aeqd +datum=WGS84 +lon_0={lon} +lat_0={lat} +units=m'
    return (Transformer.from_crs('EPSG:4326',projection,always_xy=True),
            Transformer.from_crs(projection,'EPSG:4326',always_xy=True))


def fixes_xy(design):
    return dict(start=design['start_east_north_km'], seam=[0,0], end=design['filed_east_north_km'][-1],
                u1=design['upper_bypass_east_north_km'][0],u2=design['upper_bypass_east_north_km'][1],
                l1=design['lower_bypass_east_north_km'][0],l2=design['lower_bypass_east_north_km'][1],
                rejoin=design['upper_bypass_east_north_km'][2])


def routes():
    return {'filed':['seam','end'], NORTH:['u1','u2','rejoin','end'], SOUTH:['l1','l2','rejoin','end']}


def simulate(design, weather, choice=None):
    from bluebird_dt.core import Airspace, Area, Fixes, Pos2D, Pos3D, Route, Sector, Volume
    from bluebird_dt.scenario_manager import Custom
    from shapely.geometry import LineString, box
    sys.path.insert(0,str(ROOT/'scripts'))
    from run_jfk_weather_scenarios import wind_field,GustPredictor,gust_paths
    from simulate_oceanic_twin_cadence import load_protocol, LEVELS
    base=load_protocol()
    xy, inverse=coordinates(design)
    def as_fix(point):
        lon,lat=inverse.transform(*(1000*np.asarray(point)))
        return Pos2D(lat,lon)
    places=Fixes({name:as_fix(point) for name,point in fixes_xy(design).items()})
    centre_lon, centre_lat = design["centre_lon_lat"]
    # Preserve the original 16° × 22° box, centered on each study boundary.
    region=Sector([Volume(Area([Pos2D(centre_lat+dy, centre_lon+dx)
                                for dy,dx in ((-8,-11),(-8,11),(8,11),(8,-11))]),*LEVELS)])
    sky=Airspace({'AREA':region},places)
    route=Route(filed=['start',*routes()['filed']])
    model=Custom(num_aircraft=0,airspace=sky,routes=[route],random_seed=design['gust_seed'],fl_limits=LEVELS)
    start=places.places['start']; level=design['flight_level']; aircraft='A1'
    model.add_aircraft_with_coordinations(0,aircraft,Pos3D(start.lat,start.lon,level),
        start.bearing_to(places.places['seam']),design['speed_kt'],route,level,level,on_route=True,sector_name='AREA')
    mean=base['weather']['background_east_north_mps']
    truth=wind_field(mean,(0.,0.))
    predictor=GustPredictor(places,truth)
    manager=model.create_env_manager(predictor=predictor)
    manager.environment.wind_field=truth
    manager.environment.forecast_wind_field=wind_field(mean,(0.,0.))
    sim=model.to_simulator(predictor=predictor,env_manager=manager,use_wind=True,use_forecast=True,
                           save_log_to_file=False,save_csv=False,autosave_interval=None,attach_context_to_logger=False)
    issue=design['issue_s'];dt=design['step_s']; stop=issue if choice is None else design['duration_s']
    gust=gust_paths(design['gust_seed'],{**base['weather'],'wind_update_seconds':dt,
                   'seconds':design['duration_s'],'aircraft':[aircraft]},weather=='gusts')
    clock=[];track=[]
    for t in range(0,stop+1,dt):
        env=sim.manager.environment
        assert env.time==t
        if aircraft not in env.aircraft:
            if choice is None or t<=issue+design['horizon_s']:raise ValueError('Unexpected early exit')
            break
        plane=env.aircraft[aircraft]
        clock.append(t);track.append([plane.lat,plane.lon])
        if t==stop:break
        if t==issue and choice!='filed':
            accepted=sim.action([dict(callsign=aircraft,kind='route_direct_to',value=routes()[choice],agent='study')])
            if not accepted:raise ValueError('Bypass rejected')
        predictor.gust_by_aircraft={aircraft:gust[t//dt,0]}
        sim.evolve(dt)
        if t==issue and choice!='filed':
            actual=env.aircraft[aircraft].selected_instructions.lateral_action
            if actual is None or actual.kind!='route_direct_to' or list(actual.value)!=routes()[choice]:
                raise ValueError('Bypass instruction missing from selected aircraft state')
    track=np.array(track);clock=np.array(clock)
    pre=track[clock<=issue]
    observed=dict(reports=pre[[900//dt,1200//dt,issue//dt]].tolist(), prefix_sha256=sha256(pre.tobytes()).hexdigest())
    if choice is None:return observed
    east,north=xy.transform(track[:,1],track[:,0])
    segments=np.column_stack((east,north))/1000
    post=LineString(segments[clock>=issue]);hazard=box(*design['polygon_bounds_east_north_km'])
    margin=post.distance(hazard)
    if choice!='filed' and (post.intersects(hazard) or margin<=0):raise ValueError('Bypass penetrated polygon')
    if choice=='filed' and not post.crosses(hazard):raise ValueError('Filed path failed obstruction check')
    if segments[-1,0]<=hazard.bounds[2]:raise ValueError('Track did not clear far edge')
    return dict(**observed,target=track[clock==issue+design['horizon_s']][0].tolist(),
                min_clearance_km=margin,intersects=post.intersects(hazard),last_s=int(clock[-1]),
                segments_checked=int(sum(clock>issue)))


def predict(design, obs):
    from .intent_forecasts import Position,Track,legacy_model,local_scale,east_north,bare_forecast,position_from_offset
    fitted,arc,_=legacy_model()
    _,inverse=coordinates(design)
    pts={key:Position(*reversed(inverse.transform(*(1000*np.asarray(value))))) for key,value in fixes_xy(design).items()}
    output={}
    for weather,record in obs.items():
        track=Track(tuple(Position(*p) for p in record['reports']))
        scale=local_scale(track.origin,arc);base,_=bare_forecast(track,fitted,scale)
        bearing,speed = track.latest_velocity()
        travel_m = speed * design['horizon_s']
        baseline=east_north(track.origin.forward(bearing, travel_m),track.origin,scale)
        output[weather]={}
        for method,point in base.items():
            candidates={}
            for label,ids in routes().items():
                # Issue-time polygon plans are explicit polylines. Walk their
                # geodesic legs at observed speed; full simulator turns are scored separately.
                remaining = travel_m
                prescribed = track.origin
                for fix_id in ids:
                    fix = pts[fix_id]
                    azimuth,_,length = prescribed.inverse(fix)
                    if remaining < length:
                        prescribed = prescribed.forward(azimuth, remaining)
                        break
                    remaining -= length
                    prescribed = fix
                corrected=position_from_offset(point+east_north(prescribed,track.origin,scale)-baseline,track.origin,scale)
                candidates[label]=[corrected.lat_deg,corrected.lon_deg]
            output[weather][method]=candidates
    return output


def score(data, predictions, design):
    from pyproj import Geod
    geod=Geod(ellps='WGS84')
    def dist(a,b):
        return geod.inv(a[1],a[0],b[1],b[0])[2]
    rows=[]
    for weather,branches in data.items():
        for side in (NORTH,SOUTH):
            target=branches[side]['target']
            for method,points in predictions[weather].items():
                a,b=points[NORTH],points[SOUTH]
                # A 50:50 distribution is the issue forecast when the obstruction
                # is known but the permitted bypass side has not been disclosed.
                energy=(dist(a,target)+dist(b,target))/2-dist(a,b)/4
                line=geod.inv(a[1],a[0],b[1],b[0])
                lon,lat,_=geod.fwd(a[1],a[0],line[0],line[2]/2)
                rows.append(dict(weather=weather,side=side,method=method,
                    filed_point_m=dist(points['filed'],target),hazard_only_point_m=dist((lat,lon),target),
                    hazard_only_energy_m=energy,known_side_point_m=dist(points[side],target),
                    verified_clearance_km=branches[side]['min_clearance_km']))
    return rows


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',choices=['prefix','forecast','targets','score'])
    args=parser.parse_args();design=read('protocol.json')
    if args.action=='prefix':
        save('prefix.json',{w:simulate(design,w) for w in design['winds']})
    elif args.action=='forecast':
        save('predictions.json',predict(design,read('prefix.json')))
    elif args.action=='targets':
        pred=read('predictions.json');obs=read('prefix.json');targets={}
        for w in design['winds']:
            targets[w]={k:simulate(design,w,k) for k in design['continuations']}
            assert all(v['prefix_sha256']==obs[w]['prefix_sha256'] for v in targets[w].values())
        save('targets.json',targets)
    else:
        rows=score(read('targets.json'),read('predictions.json'),design)
        save('results.json',dict(rows=rows))
        for m in {r['method'] for r in rows}:
            print(m,{k:np.mean([r[k] for r in rows if r['method']==m]) for k in
                     ['filed_point_m','hazard_only_point_m','known_side_point_m','hazard_only_energy_m']})
