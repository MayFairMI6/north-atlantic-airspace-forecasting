"""SUBSTANTIVE: compare two endpoint prompts and frozen forecasts as reports age.

Run without --live to prepare inputs and score locally. Live mode reuses saved
responses and counts an interrupted network attempt against the six-call budget.
"""
import argparse
import json
import math
import os
from pathlib import Path
import tempfile
import urllib.request
import urllib.error

import numpy as np
import torch
from score_oceanic_twin_cadence import (
    ROOT, SOURCE_DIR, align_to_heading, digest, east_north, freeze_model,
    load_protocol, predict, prepare_relative, write_json,
)

ARCHIVE = ROOT / 'outputs/forecast_pilot/oceanic_twin_cadence_v1'
OUT = ROOT / 'outputs/forecast_pilot/openai_report_age_pilot_v1'
AGES = (0, 5, 10)
MODEL = 'gpt-6-luna'
FIELDS = ('along_km', 'left_km', 'radius80_km')
INSTRUCTIONS = (
    'Forecast the horizontal aircraft position at the target time. The input '
    'uses minutes and kilometres east and north relative to the latest report. '
    'Give an along-heading (positive forward) and cross-heading (positive left) '
    'correction to the supplied two-report constant-velocity extrapolation. '
    'Use the heading between the latest two observations. Also estimate a '
    'nonnegative circular radius about your corrected center intended to cover '
    '80 percent of comparable endpoints. Use only information in the request.'
)


def features(minutes, xy, issue, target):
    velocity = (xy[-1] - xy[-2]) / (minutes[-1] - minutes[-2])
    forward = velocity / np.linalg.norm(velocity)
    basis = np.column_stack((forward, [-forward[1], forward[0]]))
    center = xy[-1] + velocity * (target - minutes[-1])
    data = dict(report_minutes=minutes.round(5).tolist(), positions_east_north_km=xy.round(5).tolist(),
                issue_minute=issue, target_minute=target, constant_velocity_east_north_km=center.round(5).tolist())
    return data, center, basis


def examples():
    # First two development records in archive order; no target-case selection.
    rows = []
    with np.load(SOURCE_DIR / 'development_positions.npz') as a:
        for i in (0, 1):
            data, center, basis = features(a['history_time_s'][i]/60, a['positions_m'][i,:,:2]/1000,
                                           0, float(a['horizon_s'][i]/60))
            delta = (a['target_m'][i,:2]/1000 - center) @ basis
            rows.append(dict(inputs=data, observed_correction_along_left_km=delta.round(5).tolist()))
    return rows


def request_body(inputs, demos):
    instructions = INSTRUCTIONS
    if demos:
        instructions += ' Two development examples illustrate endpoint corrections: ' + json.dumps(demos)
    schema = dict(type='object', properties={k: {'type':'number'} for k in FIELDS},
                  required=list(FIELDS), additionalProperties=False)
    return dict(model=MODEL, instructions=instructions, input=json.dumps(inputs), store=False,
                reasoning={'effort':'low'}, max_output_tokens=512,
                text={'format':dict(type='json_schema', name='forecast', strict=True, schema=schema)})


def live_request(body, prefix, directory):
    path = directory / (prefix + '.response.json')
    if path.exists():
        return json.loads(path.read_text())
    if not os.environ.get('OPENAI_API_KEY') or not os.environ.get('OPENAI_ORG_ID'):
        raise ValueError('A credential and verified billing organization are required.')
    # The key only travels to the official endpoint. Bind to the verified credit organization.
    req = urllib.request.Request('https://api.openai.com/v1/responses', data=json.dumps(body).encode(),
        headers={'Authorization':'Bearer '+os.environ['OPENAI_API_KEY'], 'Content-Type':'application/json',
                 'OpenAI-Organization':os.environ['OPENAI_ORG_ID']})
    with (directory / (prefix+'.attempt')).open('x') as record:
        record.write('One attempt reserved. No automatic retry.\n')
    try:
        with urllib.request.urlopen(req, timeout=90) as response:
            result = json.load(response)
    except urllib.error.HTTPError as err:
        result = {'status':'error','http_status':err.code,'error_code':json.loads(err.read())['error'].get('code')}
    write_json(path, result)
    return result


def local_predictions(minutes, xy, target_min, fitted):
    # Source expects offsets about the newest available position and the lead
    # from that position. A zero target placeholder keeps truth out of inference.
    with tempfile.TemporaryDirectory() as folder:
        p = Path(folder) / 'prefix.npz'
        np.savez(p, history_time_s=[60*(minutes-minutes[-1])], positions_m=[xy*1000],
                 horizon_s=[60*(target_min-minutes[-1])], cutoff=[int(60*minutes[-1])], side=[0],
                 target_m=np.zeros((1,2)))
        aligned = align_to_heading(prepare_relative(p, False))
    return predict(aligned, fitted)


def main(live, output_limit=512):
    reliability_run = output_limit == 2048
    directory = OUT.with_name('openai_report_age_2048_v1') if reliability_run else OUT
    directory.mkdir(exist_ok=True)
    config = load_protocol()
    manifest = json.loads((ARCHIVE/'source_manifest.json').read_text())
    if digest(ARCHIVE/'states.npz') != manifest['states_sha256']:
        raise ValueError('Archived tracks failed hash check')
    torch.set_num_threads(2)
    torch.use_deterministic_algorithms(True)
    fitted, radii, _, _ = freeze_model(config)
    demos = examples()
    rows, calls = [], []
    with np.load(ARCHIVE/'states.npz') as tracks:
        run, = np.flatnonzero((tracks['boundary_id']=='new_york_santa_maria') &
                               (tracks['profile_index']==0) & (tracks['weather']=='gusts'))
        aircraft = tracks['aircraft'].tolist().index('E1')
        times = tracks['time_s']
        states = tracks['states_lat_lon_fl'][run,:,aircraft]
    for age in AGES:
        minutes = np.array([10,15,20]) - age
        indices = np.searchsorted(times, minutes*60)
        np.testing.assert_array_equal(times[indices], minutes*60)
        observed = states[indices]
        xy = east_north(observed, observed[-1])/1000
        inputs, center, basis = features(minutes, xy, 20, 30)
        local = local_predictions(minutes, xy, 30, fitted)
        for variant, illustrations in [('concise', []), ('examples', demos)]:
            body = request_body(inputs, illustrations)
            prefix = f'{variant}_{age}m'
            if reliability_run:
                original = json.loads((OUT / (prefix+'.request.json')).read_text())
                if original != body or original['max_output_tokens'] != 512:
                    raise ValueError('Generated request differs from the original pilot')
                body = {**original, 'max_output_tokens': output_limit}
            file = directory / (prefix+'.request.json')
            if file.exists() and json.loads(file.read_text()) != body:
                raise RuntimeError('Cached inputs differ. Use a new experiment directory.')
            write_json(file, body)
            calls.append((age, variant, prefix, body))
        target_idx = np.flatnonzero(times==1800).item()
        truth = east_north(states[target_idx],observed[-1])/1000 @ basis
        rows.append(dict(age_min=age, reports=inputs, lat_lon=observed[:,:2].tolist(),
                         truth_along_left_km=truth.tolist(), cv_along_left_km=(center @ basis).tolist(),
                         methods={}))
        for name, draws in local.items():
            # Report the replay's fixed seed 17. Each age uses the same noise sequence.
            mean = draws[0,0].mean(axis=0)/1000
            radius = float(np.ravel(radii[name])[0]/1000)
            error = float(np.linalg.norm(mean-truth))
            rows[-1]['methods'][name] = dict(error_km=error, radius_km=radius, covered=error<=radius)
    # Conservative byte bound plus protocol overhead, with the higher cache-write input rate.
    input_upper = max(len(json.dumps(b).encode()) for _,_,_,b in calls) + 1000
    ceiling = len(calls) * (input_upper*.125 + output_limit*.5) / 1e6
    prior_ceiling = (json.loads((OUT/'preflight.json').read_text())['estimated_ceiling_usd']
                     if reliability_run else 0)
    if len(calls)!=6 or ceiling+prior_ceiling>1:
        raise ValueError('Pilot exceeds its preflight budget')
    write_json(directory/'preflight.json',dict(model=MODEL, max_calls=6, input_bound_per_call=input_upper,
                                         max_output_tokens=output_limit, estimated_ceiling_usd=ceiling,
                                         prior_pilot_ceiling_usd=prior_ceiling))
    write_json(directory/'scores.json', rows)
    for age, variant, prefix, body in calls:
        path = directory / (prefix+'.response.json')
        if not live and not path.exists():
            continue
        result = live_request(body,prefix,directory) if live else json.loads(path.read_text())
        row = next(r for r in rows if r['age_min']==age)
        usage = result.get('usage') or {}
        try:
            if result.get('status')!='completed':
                raise ValueError('Incomplete response')
            payload, = [c['text'] for item in result['output'] for c in item.get('content',[])
                        if c['type']=='output_text']
            forecast = json.loads(payload)
            if set(forecast)!=set(FIELDS) or not all(type(v) in (int,float) and math.isfinite(v)
                                                    for v in forecast.values()) or forecast['radius80_km']<0:
                raise ValueError('Invalid forecast')
            point = np.array(row['cv_along_left_km']) + [forecast['along_km'],forecast['left_km']]
            error = float(np.linalg.norm(point-row['truth_along_left_km']))
            scored = dict(error_km=error,radius_km=forecast['radius80_km'],covered=error<=forecast['radius80_km'])
        except (KeyError, ValueError, TypeError):
            scored = {'invalid':True,'status':result.get('status')}
        row['methods'][variant] = dict(**scored,usage=usage)
        write_json(directory/'scores.json', rows)
        if result.get('status')=='error':
            raise RuntimeError(f"Stopped after HTTP {result['http_status']}, {result['error_code']}")
    print('Local scoring complete. Cost ceiling USD:',ceiling)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live',action='store_true')
    parser.add_argument('--output-limit', type=int, choices=(512,2048), default=512)
    args = parser.parse_args()
    main(args.live,args.output_limit)
