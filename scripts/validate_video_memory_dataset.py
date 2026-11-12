"""Validate video QA, source isolation, chronology and absence of labels in replay."""
import json,hashlib,collections
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/dataset_v2/video_memory_v5'
def validate(folder=OUT):
 episodes=json.loads((folder/'episodes.review.json').read_text());annotations=json.loads((folder/'episode_annotations.json').read_text());by={e['id']:e for e in episodes};errors=[]
 def check(v,msg):
  if not v:errors.append(msg)
 groups={};creators={};frames={};windows=collections.defaultdict(list);allrows=[];inputs=[];counts={};long=collections.Counter();families=collections.Counter()
 for e in episodes:
  check(e['pageid']!=93989509,'Excluded Kuala Lumpur source');check(not e['cut_candidates'],'Episode crosses detected cut');check(e['id'] in annotations,'Missing visual review')
  for mapping,key in [(groups,e['source_group']),(creators,e['creator'].strip().casefold())]:
   check(key not in mapping or mapping[key]==e['split'],'Source/creator crosses split');mapping[key]=e['split']
  windows[e['source_group']].append((e['start'],e['end']))
  for f in e['frames']:
   check(e['start']<=f['seconds']<e['end'],'Frame outside episode');check(f['sha256']==hashlib.sha256((ROOT/f['file']).read_bytes()).hexdigest(),'Frame integrity')
   check(f['sha256'] not in frames or frames[f['sha256']]==e['split'],'Exact frame crosses split');frames[f['sha256']]=e['split']
 for w in windows.values():
  w.sort();check(all(a[1]<=b[0] for a,b in zip(w,w[1:])),'Overlapping source windows')
 for split,expected in [('train',108),('validation',24),('test',36)]:
  rows=[json.loads(x) for x in (folder/f'{split}.examples.jsonl').read_text().splitlines()];replay=[json.loads(x) for x in (folder/f'{split}.replay_inputs.jsonl').read_text().splitlines()];counts[split]=len(rows)
  check(len(rows)==expected and len(replay)==expected,'Wrong counts');allrows+=rows;inputs+=replay
  for row,r in zip(rows,replay):
   ep=by[row['episode_id']];catalog={f['frame_id']:f for f in ep['frames']};refs=row['target']['evidence_frame_ids'];check(row['id']==r['id'],'Replay mismatch');check(row['split']==ep['split']==split,'Split mismatch')
   check(set(refs)<=set(catalog),'Missing evidence');
   for group in row['acceptable_evidence_groups']:
    check(bool(group) and set(group)<=set(catalog),'Missing alternative evidence')
    check(all(catalog[f]['seconds']<row['query_time'] for f in group if f in catalog),'Future alternative evidence')
   check(all(catalog[f]['seconds']<row['query_time'] for f in refs if f in catalog),'Future evidence')
   check(all(f['seconds']<r['query_time'] for f in r['candidate_frames']),'Future input');check(not any(k in r for k in ['target','answer','evidence_seconds']),'Reference leaked')
   check(r['question']==row['question'],'Question mismatch');check(bool(refs or row['target']['evidence_user_turns'])==(row['target']['status']=='supported'),'Status evidence mismatch')
   check(all(0<t<row['turn'] for t in row['target']['evidence_user_turns']),'Future dialogue evidence')
   if row['task_family'].startswith('delayed') or row['task_family']=='dialogue_and_delayed_visual':
    check(not set(refs)&{f['frame_id'] for f in r['candidate_frames']},'Old evidence still in current chunk')
    check(row['delay_seconds']>=2*ep['chunk_seconds'],'Insufficient chunk delay')
   long[split]+=row['long_delay_over_60s'];families[row['task_family']]+=1
 check(len({r['id'] for r in allrows})==len(allrows),'Duplicate row ID')
 for ep in episodes:check([r['turn'] for r in allrows if r['episode_id']==ep['id']]==list(range(1,7)),'Invalid episode turns')
 report=dict(valid=not errors,errors=errors,counts=counts,episodes=len(episodes),recordings=len(groups),creator_groups=len(creators),task_counts=dict(families),long_delay_question_counts=dict(long),review='Assistant review of twelve sampled views per episode plus native-frame scene-cut screen. Not exhaustive human continuity certification.',limits=['28 episodes are not 28 independent recordings or creators','Cabin-view approach/taxi context dominates; not a queue-management benchmark','Historical evidence is outside current chunk; some visible attributes persist and may be answerable without memory','Long delay flag means >60s to reference frame, not verified >5s event duration plus >60s after event end as in StreamBench','References are assistant-authored, without independent human agreement','Airport-disjoint split not claimed: Frankfurt has distinct validation/test creators'],training_started=False,new_paid_calls=0)
 (folder/'validation_report.json').write_text(json.dumps(report,indent=2)+'\n')
 if errors:raise ValueError(errors)
 print(json.dumps(report,indent=2));return report
if __name__=='__main__':validate()
