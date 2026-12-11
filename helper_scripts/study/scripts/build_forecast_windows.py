"""Construct disjoint-day, non-overlapping 60s-history/30s-future pilot windows."""
import csv,json,collections,hashlib
from pathlib import Path
import numpy as np
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/forecast_pilot';DATA=ROOT/'data/private/forecast_pilot'
def main():
 manifest=json.loads((OUT/'source_manifest.json').read_text());arrays={};records=[];counts=collections.Counter();ids={s:set() for s in ['train','validation','test']}
 for entry in manifest['files']:
  groups=collections.defaultdict(list)
  for r in csv.DictReader((ROOT/entry['file']).open()):
   counts['raw_rows']+=1
   if float(r['Type'])!=0:continue
   groups[r['ID']].append(r)
  for ident,rows in groups.items():
   rows.sort(key=lambda r:int(r['Frame']));ts=np.array([int(r['Frame']) for r in rows]);cuts=np.r_[0,np.where(np.diff(ts)!=1)[0]+1,len(rows)]
   for lo,hi in zip(cuts[:-1],cuts[1:]):
    for start in range(lo,hi-89,90):
     chunk=rows[start:start+90];a=np.array([[float(r[k]) for k in ['x','y','Altitude','Speed']] for r in chunk]);original=np.array([r['Interp']=='[ORG]' for r in chunk])
     if not np.isfinite(a).all():counts['nonfinite']+=1;continue
     if (a[:,2]>50).any() or (a[:,2]<-50).any() or (a[:,3]>40).any():counts['not_low_altitude_low_speed']+=1;continue
     if original.mean()<.9:counts['interpolated']+=1;continue
     xy=a[:,:2]*1000
     if (np.linalg.norm(np.diff(xy,axis=0),axis=1)>30).any():counts['position_jump']+=1;continue
     obs=xy[np.arange(4,60,5)];future=xy[np.arange(64,90,5)];origin=obs[-1].copy();obs-=origin;future-=origin
     key=entry['split'];arrays.setdefault(key,[]).append(np.concatenate([obs,future]));ids[key].add(ident)
     records.append(dict(split=key,file=entry['file'],id=ident,start_frame=int(chunk[0]['Frame']),end_frame=int(chunk[-1]['Frame']),original_fraction=float(original.mean())))
 for s in ids:
  for t in ids:
   if s!=t:assert not ids[s]&ids[t], 'Cross-split agent ID collision'
 assert all(len(arrays.get(s,[]))>=20 for s in ids), {s:len(v) for s,v in arrays.items()}
 np.savez(DATA/'windows.npz',**{s:np.array(v,dtype=np.float32) for s,v in arrays.items()})
 report=dict(counts={s:len(v) for s,v in arrays.items()},unique_agents={s:len(v) for s,v in ids.items()},filters=dict(counts),definition='Low-altitude <=50ft MSL and speed <=40kt aircraft-labelled records; surface proxy, not map-certified taxiing',history_seconds=60,future_seconds=30,spacing_seconds=5,history_points=12,prediction_points=6,overlap=False,normalization='Local x/y kilometres converted to metres; subtract final observed position only',limits=['Four one-hour files, two training days, one validation day, one test day','Interpolation filter applies to full window for offline dataset quality; not an online availability feature','No map matching, aircraft interaction, queue labels or operational claims'])
 (OUT/'windows_manifest.json').write_text(json.dumps(records,indent=2)+'\n');(OUT/'data_audit.json').write_text(json.dumps(report,indent=2)+'\n');print(json.dumps(report,indent=2))
if __name__=='__main__':main()
