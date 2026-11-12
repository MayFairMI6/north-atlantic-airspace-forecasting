"""Validate split isolation, reviewed evidence, provider export and local file integrity."""
import collections,hashlib,json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/dataset_v2/major_airport_v4'

def validate(folder=OUT):
 errors=[];sources=json.loads((folder/'source_manifest.json').read_text());annotations=json.loads((folder/'visual_annotations.json').read_text())
 def require(ok,msg):
  if not ok:errors.append(msg)
 groups={};creators={};airports={};hashes={};seen=set();counts={};tasks=collections.Counter();negative=collections.Counter()
 for s in sources:
  split=s['split'];require(str(s['pageid']) in annotations,'Unreviewed '+str(s['pageid']))
  require(s['license'].startswith('CC BY') or s['license'] in ['CC0','Public domain'],'License '+str(s['pageid']))
  for mapping,key,label in [(groups,s['source_group'],'source'),(creators,s['creator'].strip().casefold(),'creator'),(airports,s['airport'],'airport'),(hashes,s['sha256'],'content')]:
   require(key not in mapping or mapping[key]==split,f'{label} crosses splits: {key}');mapping[key]=split
 for split,count in [('train',108),('validation',24),('test',36)]:
  examples=[json.loads(l) for l in (folder/(split+'.examples.jsonl')).read_text().splitlines()]
  exported=[json.loads(l) for l in (folder/(split+'.local.jsonl')).read_text().splitlines()]
  counts[split]=len(examples);require(len(examples)==count,f'{split} count');require(len(exported)==len(examples),'export length')
  for row,export in zip(examples,exported):
   require(row['id'] not in seen,'Duplicate ID');seen.add(row['id']);require(row['split']==split,'Wrong split')
   for group in row['source_groups']:
    require(group not in groups or groups[group]==split,'Recording crosses splits');groups[group]=split
   ids={f['frame_id'] for f in row['images']}
   require(set(row['target']['evidence_frame_ids'])<=ids,'Missing evidence')
   require(row['target']['status'] in ['supported','unknown'],'Invalid status')
   require(bool(row['target']['evidence_frame_ids'])==(row['target']['status']=='supported'),'Evidence/status mismatch')
   for f in row['images']:
    actual=hashlib.sha256((ROOT/f['file']).read_bytes()).hexdigest();require(actual==f['sha256'],'Frame hash changed')
    require(actual not in hashes or hashes[actual]==split,'Image content crosses split');hashes[actual]=split
   parts=export['contents'][0]['parts'];uris=[x['fileData']['fileUri'] for x in parts if 'fileData' in x]
   require(uris==['local://'+f['file'] for f in row['images']],'Export image mismatch')
   require(parts[-1]['text']==row['question'],'Export question mismatch')
   require(json.loads(export['contents'][1]['parts'][0]['text'])==row['target'],'Export target mismatch')
   require(not any(k in json.dumps(export['contents'][0]) for k in ['reference_answer','source_page','creator','detail_answer']),'Offline fields leaked')
   if row['task_family']=='video_supplied_evidence':
    ts=[f['seconds'] for f in row['images']];require(ts==sorted(ts),'Noncausal supplied views')
   tasks[row['task_family']]+=1;negative[split]+=row['target']['status']=='unknown'
 report=dict(valid=not errors,errors=errors,counts=counts,source_photographs=len(sources),source_videos=2,task_counts=dict(tasks),unknown_counts=dict(negative),split_isolation='New still airports, creator strings, source IDs and exact image hashes checked; source metadata not independent geographic verification',review='Assistant visual annotation only; independent human review not performed',training_allowed=False,training_started=False,new_paid_calls=0,limits=['102 image and 6 supplied-video-evidence training rows; validation/test are image grounding only','No unseen temporal-video test or memory-retention results','Source photos may share sessions within a split; 168 questions are not 168 independent scenes','Some images are Commons 900px full-frame transcodes; actual bytes and source metadata recorded','local:// URIs are deliberately not provider-ready; exact supported tuning model, token count and cumulative cost remain release gates'])
 (folder/'validation_report.json').write_text(json.dumps(report,indent=2)+'\n')
 if errors:raise ValueError(errors)
 print(json.dumps(report,indent=2))
 return report

if __name__=='__main__':validate()
