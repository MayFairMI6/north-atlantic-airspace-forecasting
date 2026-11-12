"""Compare causal selectors using source-frame admission proxies, not answer accuracy.
Thresholds are selected on validation only; uniform phase sensitivity is reported.
"""
import json,time,collections,math
from pathlib import Path
import cv2
from optical_frame_selector import OpticalFrameSelector,FlowConfig
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/dataset_v2/video_memory_v5'
THRESHOLDS=[.003,.01,.03,.1]
def admit(ep,rows,threshold=None,phase=0):
 # Each slot closes before the chunk query. No later slot or future question
 # influences its choice. Threshold fallback retains the last frame in slot.
 buckets=collections.defaultdict(list)
 for r in rows:
  t=r['seconds']-ep['start'];chunk=int(t//ep['chunk_seconds']);slot=min(3,int((t%ep['chunk_seconds'])/(ep['chunk_seconds']/4)))
  buckets[(chunk,slot)].append(r)
 selected=[]
 for (chunk,slot),pool in sorted(buckets.items()):
  if threshold is None:
   desired=ep['start']+(chunk+(slot+phase)/4)*ep['chunk_seconds']
   eligible=[r for r in pool if r['seconds']>=desired]
  else:eligible=[r for r in pool if r.get('valid_tracks',99)<12 or r['score']>threshold]
  selected.append(eligible[0] if eligible else pool[-1])
 return selected

def main():
 episodes=json.loads((OUT/'episodes.review.json').read_text());labels=sum(([json.loads(l) for l in (OUT/f'{s}.examples.jsonl').read_text().splitlines()] for s in ['train','validation','test']),[])
 raft={e['episode_id']:e for e in json.loads((OUT/'raft_diagnostic.json').read_text())['episodes']};lkfile=OUT/'lk_scores.json'
 if lkfile.exists():lk=json.loads(lkfile.read_text())
 else:
  lk={}
  for ep in episodes:
   selector=OpticalFrameSelector(FlowConfig(chunk_seconds=ep['chunk_seconds']));rows=[];tick=time.perf_counter()
   for f in ep['frames']:
    im=cv2.cvtColor(cv2.imread(str(ROOT/f['file'])),cv2.COLOR_BGR2RGB);rows.append(dict(frame_id=f['frame_id'],**selector.observe(im,f['seconds'])))
   lk[ep['id']]=dict(rows=rows,local_decode_and_flow_seconds=time.perf_counter()-tick)
  lkfile.write_text(json.dumps(lk,indent=2)+'\n')
 trials=[];traces={}
 for name in ['uniform','lucas_kanade','raft_large']:
  for param in ([0,.25,.5,.75] if name=='uniform' else THRESHOLDS):
   for split in ['train','validation','test']:
    count=hits=near=total=pairs=pairhits=verified=0
    for ep in [e for e in episodes if e['split']==split]:
     rows=lk[ep['id']]['rows'] if name!='raft_large' else raft[ep['id']]['rows'];chosen=admit(ep,rows,threshold=None if name=='uniform' else param,phase=param if name=='uniform' else 0);traces[f'{name}:{param}:{ep["id"]}']=[r['frame_id'] for r in chosen];count+=len(chosen)
     ids={r['frame_id'] for r in chosen};ts=[r['seconds'] for r in chosen]
     # Unique reference anchors avoid counting the same image repeatedly across follow-ups.
     refs={};verified_groups=set()
     for label in [l for l in labels if l['episode_id']==ep['id']]:
      refs.update(zip(label['target']['evidence_frame_ids'],label['evidence_seconds']))
      verified_groups.update(tuple(g) for g in label['acceptable_evidence_groups'])
      if label['task_family']=='short_temporal':pairs+=1;pairhits+=set(label['target']['evidence_frame_ids'])<=ids
     verified+=sum(bool(set(g)&ids) for g in verified_groups)
     total+=len(refs);hits+=sum(f in ids for f in refs);near+=sum(any(abs(t-s)<=1.01 for s in ts) for t in refs.values())
    trials.append(dict(method=name,parameter=param,split=split,selected_frames=count,reference_anchors=total,exact_anchor_hits=hits,within_one_second_hits=near,verified_group_hits=verified,verified_group_fraction=verified/total,exact_anchor_fraction=hits/total,temporal_pairs=pairs,exact_pair_hits=pairhits))
 # Validation only: maximize exact reference admission, fewer frames on ties.
 chosen={name:max([r for r in trials if r['method']==name and r['split']=='validation'],key=lambda r:(r['verified_group_fraction'],-r['selected_frames'],-r['parameter']))['parameter'] for name in ['lucas_kanade','raft_large']}
 chosen['uniform']=0
 summary=[r for r in trials if r['parameter']==chosen[r['method']]]
 report=dict(status='Frame admission diagnostic completed; no model QA accuracy measured',threshold_selection='Validation reviewed evidence-group admission, then fewer selected frames; provisional due annotation-grid bias',selected_parameters=chosen,summary=summary,all_trials=trials,limits=['Reference anchors were annotated on a regular review grid, which can favor aligned uniform sampling; uniform phase sensitivity included. Do not use this proxy alone to claim a method winner.','Near-time hits are not visually verified alternative evidence and are not semantic coverage.','Admission means evidence entered the observation stage, not that bounded memory retained it until a query.','LK CPU decode+flow timing and RAFT GPU inference timing have different scopes; not a direct speed benchmark.','All methods use the same 1Hz candidates and four slots per causal chunk; threshold selects first crossing in each slot, with last-frame fallback at slot close. This comparison differs from the earlier skip-only/max-gap diagnostic. Raw-native-frame flow remains untested.'],new_paid_calls=0,training_started=False)
 (OUT/'selection_comparison.json').write_text(json.dumps(report,indent=2)+'\n');(OUT/'selection_traces.json').write_text(json.dumps(traces,indent=2)+'\n')
 print(json.dumps(dict(parameters=chosen,summary=summary),indent=2))
if __name__=='__main__':main()
