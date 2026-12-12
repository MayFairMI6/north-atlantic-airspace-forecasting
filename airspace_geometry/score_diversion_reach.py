"""SUBSTANTIVE. Measure diversion coverage on archived Bluebird tracks and forecast draws."""
import json
import hashlib
from pathlib import Path
import numpy as np
from pyproj import Geod

ROOT = Path(__file__).resolve().parents[1] / 'outputs/forecast_pilot'
DATA = ROOT / 'oceanic_twin_cadence_v1'
OUT = ROOT / 'atlantic_diversion_diagnostic'
# Use ellipsoidal surface distance between a simulated position and an airport. The separate
# spherical scale below only undoes the saved forecasting projection.
ELLIPSOID = Geod(ellps='WGS84')
METRES_PER_NAUTICAL_MILE = 1852
MINUTES_PER_HOUR = 60
# The saved flow draws use this local projection. Invert it before WGS84 distances.
SOURCE_METRES_PER_DEGREE = np.pi * 6_371_000 / 180
METHODS = ('two_report_constant_velocity','source_residual_resampling','source_heading_aligned_flow')


def nearest(latlon, sites):
    lat, lon = np.moveaxis(latlon, -1, 0)
    distances = [ELLIPSOID.inv(lon, lat, np.full_like(lon,s['lon']),np.full_like(lat,s['lat']))[2] for s in sites]
    return np.min(distances,axis=0)


def inverse(origin, basis, heading_xy):
    east_north = np.einsum('nij,sndj->sndi',basis,heading_xy)
    lat = origin[None,:,None,0] + east_north[...,1]/SOURCE_METRES_PER_DEGREE
    lon = origin[None,:,None,1] + east_north[...,0]/(SOURCE_METRES_PER_DEGREE*np.cos(np.deg2rad(origin[None,:,None,0])))
    return np.stack((lat,lon),axis=-1)


def track_bounds(positions, sites):
    distance = nearest(positions,sites)
    lat,lon = np.moveaxis(positions,-1,0)
    step = ELLIPSOID.inv(lon[:,:-1],lat[:,:-1],lon[:,1:],lat[:,1:])[2]
    # Nearest-site distance changes by at most distance travelled. Along each
    # shortest geodesic segment some endpoint is at most half a segment away.
    upper = np.maximum(distance[:,:-1],distance[:,1:]) + step/2
    return distance.max(axis=1), upper.max(axis=1)


def evaluate():
    config=json.loads((OUT/'protocol.json').read_text())
    sites=config['sites']
    metres_per_minute=config['speed_kt']*METRES_PER_NAUTICAL_MILE/MINUTES_PER_HOUR
    receipt=json.loads((DATA/'source_manifest.json').read_text())
    for name in ['states','forecasts']:
        with (DATA/(name+'.npz')).open('rb') as f:
            assert hashlib.file_digest(f,'sha256').hexdigest()==receipt[name+'_sha256']
    with np.load(DATA/'states.npz') as states, np.load(DATA/'forecasts.npz') as forecast:
        lower,upper=track_bounds(states['states_lat_lon_fl'][...,:2],sites)
        rows=forecast['row_keys']
        mask=(rows[:,2]==config['report_interval_s']) & (rows[:,3]==config['horizon_s'])
        run,aircraft=rows[mask,:2].T
        assert len(set(zip(run,aircraft)))==lower.size==len(run)
        origin=forecast['origin_lat_lon_fl'][mask]
        basis=forecast['heading_basis_east_north'][mask]
        target=forecast['endpoint_lat_lon_fl'][mask,:2]
        issue=json.loads((DATA/'protocol.json').read_text())['clock']['cutoff_s']
        target_index,=np.flatnonzero(states['time_s']==issue+config['horizon_s'])
        np.testing.assert_allclose(states['states_lat_lon_fl'][run,target_index,aircraft,:2],target,rtol=0,atol=1e-9)
        reconstructed=inverse(origin,basis,forecast['truth_heading_m'][mask][None,:,None,:])[0,:,0]
        np.testing.assert_allclose(reconstructed,target,rtol=0,atol=1e-6)
        actual=nearest(target,sites)
        predicted={m:nearest(inverse(origin,basis,forecast[m+'_draws_m'][:,mask]),sites) for m in METHODS}
        results={}
        for boundary in np.unique(states['boundary_id']):
            subset=states['boundary_id']==boundary
            ix=subset[run]
            site_result={}
            for minutes in config['sensitivity_minutes']:
                radius=minutes*metres_per_minute
                hi=upper[subset];lo=lower[subset]
                bands={'certified_covered_segments':int((hi<=radius).sum()),
                       'tracks_with_outside_state':int((lo>radius).sum()),
                       'tracks_unresolved':int(((lo<=radius)&(hi>radius)).sum()),
                       'tracks':int(lo.size),'actual_endpoints_outside':int((actual[ix]>radius).sum()),
                       'mean_forecast_fraction_outside':{m:float((dist[:,ix,:]>radius).mean()) for m,dist in predicted.items()},
                       'max_observed_overrun_minutes':float(max(0,lo.max()/metres_per_minute-minutes))}
                assert sum(bands[k] for k in ('certified_covered_segments','tracks_with_outside_state','tracks_unresolved'))==lo.size
                site_result[str(minutes)]=bands
            results[str(boundary)]=site_result
    return results


def evaluate_single_outages():
    """Post hoc: remove each site for the full track, retaining the primary time limit."""
    config = json.loads((OUT/'protocol.json').read_text())
    baseline = json.loads((OUT/'results.json').read_text())
    expected = json.loads((DATA/'source_manifest.json').read_text())['states_sha256']
    states = DATA/'states.npz'
    with states.open('rb') as stream:
        assert hashlib.file_digest(stream,'sha256').hexdigest() == expected
    with np.load(states) as src:
        positions = src['states_lat_lon_fl'][...,:2]
        boundary = src['boundary_id']
    speed = config['speed_kt']*METRES_PER_NAUTICAL_MILE/MINUTES_PER_HOUR
    # Keep the original 420 kt still-air speed and 120-minute primary limit for every outage.
    # Only airport availability changes; these illustrative values do not establish an
    # operational authorization.
    limit = config['primary_minutes']
    radius = speed*limit
    sites = config['sites']
    rows = []
    for closed in [None, *(s['icao'] for s in sites)]:
        remaining = [s for s in sites if s['icao']!=closed]
        lower,upper = track_bounds(positions,remaining)
        if closed is None:
            full_low,full_high = lower,upper
        else:
            # Removing a site cannot improve any track's nearest-site distance.
            assert np.all(lower>=full_low) and np.all(upper>=full_high)
        for name in sorted(set(boundary)):
            selected = boundary==name
            lo,hi = lower[selected],upper[selected]
            complete=int((hi<=radius).sum())
            outside=int((lo>radius).sum())
            unresolved=int(lo.size)-complete-outside
            if closed is None:
                assert complete==baseline[name][str(limit)]['certified_covered_segments']
            rows.append(dict(closed=closed,boundary=str(name),tracks=int(lo.size),covered=complete,
                             observed_excursion=outside,unresolved=unresolved,
                             largest_observed_excess_minutes=max(0.,float(lo.max()/speed-limit))))
    return dict(time_limit_minutes=limit, speed_knots=config['speed_kt'], states_sha256=expected,
                protocol='Same tracks, still-air speed and listed candidates; remove one site for the entire track.',
                results=rows)



if __name__=='__main__':
    print(json.dumps(evaluate(),indent=2))
