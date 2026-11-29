"""Offline audit of the frozen pilot; does not train, tune or change predictions."""
import collections
import csv
import hashlib
import json
import runpy
from pathlib import Path
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/forecast_pilot'
RUN = OUT / 'run_584141'
FROZEN_FORECAST = RUN / 'code_snapshot/forecast_flow_pilot.py'

def main():
    checks = []
    def check(name, ok):
        checks.append({'check': name, 'passed': bool(ok)})
        if not ok:
            raise AssertionError(name)
    source = json.loads((OUT/'source_manifest.json').read_text())
    records = json.loads((OUT/'windows_manifest.json').read_text())
    protocol = json.loads((OUT/'protocol.json').read_text())
    result = json.loads((RUN/'results.json').read_text())
    data_path = ROOT/'data/private/forecast_pilot/windows.npz'
    data = np.load(data_path)
    check('Completed result and frozen window hash', result['complete'] and hashlib.sha256(data_path.read_bytes()).hexdigest() == result['data_sha256'])
    for name, digest in protocol['script_sha256'].items():
        path = FROZEN_FORECAST if name == FROZEN_FORECAST.name else ROOT/'scripts'/name
        check('Frozen script hash: '+name, hashlib.sha256(path.read_bytes()).hexdigest() == digest)
    frozen = runpy.run_path(str(FROZEN_FORECAST))
    indices, prepare = frozen['indices'], frozen['prepare']
    rows_by_file = {}
    for entry in source['files']:
        p = ROOT/entry['file']
        check('Source checksum: '+p.name, hashlib.sha256(p.read_bytes()).hexdigest() == entry['sha256'])
        rows_by_file[entry['file']] = {(r['ID'], int(r['Frame'])): r for r in csv.DictReader(p.open())}
    split_days = {s: {r['date'] for r in source['files'] if r['split'] == s} for s in data.files}
    for s in split_days:
        for t in split_days:
            if s < t:
                check('Disjoint days: '+s+'/'+t, not split_days[s] & split_days[t])
    counter = collections.Counter()
    grouped = collections.defaultdict(list)
    for r in records:
        s, ident, file, start = r['split'], r['id'], r['file'], r['start_frame']
        chunk = [rows_by_file[file][(ident, t)] for t in range(start, start+90)]
        check_name = 'Raw reconstruction of all windows'
        xy = np.array([[float(v['x'])*1000, float(v['y'])*1000] for v in chunk])
        expected = xy[np.arange(4,90,5)] - xy[59]
        if not np.allclose(data[s][counter[s]], expected, atol=0.0002):
            raise AssertionError(check_name)
        if not all(float(v['Type']) == 0 and -50 <= float(v['Altitude']) <= 50 and float(v['Speed']) <= 40 for v in chunk):
            raise AssertionError('Whole-window quality filters')
        counter[s] += 1
        grouped[(file,ident)].append((start,r['end_frame']))
    check('Raw reconstruction of all windows', True)
    check('Whole-window quality filters', True)
    check('Window counts match manifest', all(counter[s] == len(data[s]) for s in data.files))
    check('No overlapping windows within source/agent', all(all(b < c for (_,b),(c,_) in zip(sorted(v),sorted(v)[1:])) for v in grouped.values()))
    summaries = {}
    for policy in ('uniform','recent','event'):
        a = np.load(RUN/(policy+'_predictions.npz'))
        c,y,cv,truth = prepare(data['test'],policy)
        check(policy+': truth, history and baseline match frozen test', np.array_equal(a['truth'],truth) and np.array_equal(a['history'],data['test'][:,:12]) and np.array_equal(a['cv'],cv))
        check(policy+': finite samples and exact shape', a['samples'].shape == (len(truth),20,6,2) and np.isfinite(a['samples']).all())
        altered = data['test'].copy(); altered[:,12:] += 12345
        check(policy+': future perturbation cannot alter conditioning or CV', np.array_equal(c,prepare(altered,policy)[0]) and np.array_equal(cv,prepare(altered,policy)[2]))
        check(policy+': six unique observed states, last two shared', all(len(set(indices(x,policy))) == 6 and np.all(indices(x,policy)<12) and {10,11} <= set(indices(x,policy)) for x in data['test'][:,:12]))
        samples = a['samples'].astype(np.float64)
        errors = np.linalg.norm(samples - truth[:,None],axis=-1)
        mean_errors = np.linalg.norm(samples.mean(1)-truth,axis=-1)
        baseline_errors = np.linalg.norm(cv-truth,axis=-1)
        pair = np.linalg.norm(samples[:,:,None]-samples[:,None,:],axis=-1).mean(axis=(1,2,3))
        metrics = dict(cv_ADE=baseline_errors.mean(),cv_FDE=baseline_errors[:,-1].mean(),flow_mean_ADE=mean_errors.mean(),flow_mean_FDE=mean_errors[:,-1].mean(),minADE20=errors.mean(2).min(1).mean(),minFDE20=errors[:,:,-1].min(1).mean(),energy_score=(errors.mean((1,2))-.5*pair).mean())
        old = result['policies'][policy]['metrics']['all']
        check(policy+': independent float64 recomputation of all seven metrics', all(np.isclose(v,old[k],rtol=1e-6,atol=1e-5) for k,v in metrics.items()))
        summaries[policy] = {k:float(v) for k,v in metrics.items()}
    audit = dict(passed=True,checks=checks,scope='Automated consistency checks plus same-agent source review; not an independent human audit',metrics=summaries,source_windows=sum(counter.values()),frozen_forecaster=str(FROZEN_FORECAST.relative_to(ROOT)),limitations=[
        'Whole-window altitude/speed/interpolation/jump filters condition cohort inclusion on the future; forecast inputs remain causal, but evaluation is conditional on a clean low-speed future.',
        'energy_score is a time-average of marginal 2D empirical energy scores (V-statistic), not a joint 12D trajectory score or calibration proof.',
        'Change-focused policy ranks scores at candidate indices 0..9; changes use two following displacements within the observed prefix. It is retrospective, not a streaming instantaneous detector.',
        'Uniform policy is a fixed spaced schedule with the final two states forced in; it is not perfectly equidistant.',
        'Disjoint numeric IDs do not prove distinct physical aircraft across days; no aircraft-identity generalization claim.',
        'One contributing hour per split at one airport, one seed and correlated within-aircraft windows limit inference. No significance claim.',
        'No new run or paid call performed.'
    ])
    (OUT/'code_data_audit.json').write_text(json.dumps(audit,indent=2)+'\n')
    print(json.dumps({'passed':True,'checks':len(checks),'windows':sum(counter.values()),'metrics':summaries},indent=2))

if __name__ == '__main__':
    main()
