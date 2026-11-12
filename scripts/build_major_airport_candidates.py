import json,hashlib,html
from pathlib import Path
root=Path(__file__).resolve().parents[1];o=root/'outputs/dataset_v2/major_airport_v3'
sources={n:json.loads((o/(n+'_source.json')).read_text()) for n in ['taoyuan','toronto']}
rows=[]
def add(n,kind,times,q,a,evidence,unknown=False):
 fs=[next(x for x in sources[n]['frames'] if x['requested_seconds']==t) for t in times]
 ids={t:'img_'+next(x for x in sources[n]['frames'] if x['requested_seconds']==t)['sha256'][:16] for t in times}
 rows.append(dict(id=f'{n}_{kind}_{len(rows)+1:02d}',source_group=sources[n]['source_sha1'],airport='RCTP' if n=='taoyuan' else 'CYYZ',split='development_only',task_family=kind,question=q,images=[dict(frame_id=ids[t],file=f['file'],seconds=f.get('decoded_seconds',t),sha256=f['sha256']) for t,f in zip(times,fs)],target=dict(answer=a,evidence_frame_ids=[] if unknown else [ids[t] for t in evidence],status='unknown' if unknown else 'supported'),review='Assistant visual review; not independently human reviewed',presentation='Images in chronological order; final image is current. Supplied-evidence QA only, not a memory-policy result.'))
add('taoyuan','image',[5],'Describe the marking on the large tail partly visible at the right edge.','A pink flower emblem on a pale tail.',[5])
add('taoyuan','image',[40],'How many engine intakes are visible on the prominent front-facing aircraft?','Four engine intakes are visible.',[40])
add('taoyuan','image',[180],'Which side of the image does the prominent aircraft nose point toward?','The right side.',[180])
add('taoyuan','image',[90],'Has the prominent aircraft received takeoff clearance?','Unknown; a still image does not establish ATC clearance.',[],True)
add('taoyuan','temporal',[5,120],'Recall the marking on the partially visible tail at the right edge of the earlier image. Cite that earlier image.','A pink flower emblem on a pale tail.',[5])
add('taoyuan','temporal',[40,180],'Describe how the prominent aircraft is oriented in the earlier and later images.','It is approximately front-facing in the earlier image; in the later image it is seen from the side with its nose pointing right.',[40,180])
add('taoyuan','temporal',[5,180],'What came first in these sampled views: the partly visible flower-marked tail or the side view of the cargo aircraft?','The partly visible flower-marked tail appears in the earlier sampled view.',[5,180])
add('taoyuan','temporal',[120,180],'What is the aircraft’s ground speed in kilometres per hour?','Unknown; these views lack calibrated distance and camera-motion information.',[],True)
add('toronto','image',[4],'How many engine intakes can be seen on the prominent aircraft?','Four engine intakes.',[4])
add('toronto','image',[16],'Describe the aircraft’s position relative to the runway surface.','The aircraft is airborne above the runway, with landing gear still extended.',[16])
add('toronto','image',[28],'Describe the visible landing gear position beneath the aircraft.','Landing gear is still visibly extended beneath the aircraft.',[28])
add('toronto','image',[7],'What is the aircraft’s destination airport?','Unknown; the destination is not established by this image.',[],True)
add('toronto','temporal',[4,16],'Compare the aircraft’s relationship to the runway surface in the earlier and later images.','In the earlier image it is on the runway; in the later image it is airborne.',[4,16])
add('toronto','temporal',[4,28],'In the earlier view, how many engine intakes were visible? Cite the earlier image.','Four engine intakes were visible.',[4])
add('toronto','temporal',[16,28],'Are landing wheels visible beneath the aircraft in both sampled views?','Yes, landing wheels are visible beneath the aircraft in both views.',[16,28])
add('toronto','temporal',[10,13],'At exactly what instant did the last wheel leave the runway?','Unknown; two sampled views do not establish the exact intervening liftoff instant.',[],True)
for kind in ['image','temporal']:
 (o/(kind+'_qa.candidates.jsonl')).write_text(''.join(json.dumps(x)+'\n' for x in rows if x['task_family']==kind))
errors=[]
for row in rows:
 for f in row['images']:
  if hashlib.sha256((root/f['file']).read_bytes()).hexdigest()!=f['sha256']:errors.append(row['id']+' hash')
 if not set(row['target']['evidence_frame_ids']) <= {f['frame_id'] for f in row['images']}:errors.append(row['id']+' citation')
 if row['target']['status']=='unknown' and row['target']['evidence_frame_ids']:errors.append(row['id']+' unknown citation')
assert not errors,errors
status=dict(source_recordings=2,review_frames=24,image_questions=8,temporal_questions=8,unknown_questions=4,valid=True,errors=errors,training_allowed=False,paid_calls=0,model_runs=0,scope='Development-only question candidates. All questions from each recording stay together. No new held-out test. Temporal questions currently supplied-evidence controls; causal memory-runner integration and dense intervening frame processing remain pending.',training_target_108_fulfilled=False,continuity='Sampled views reviewed only. Taoyuan contains later shot/view changes; no full-video physical continuity claim. All temporal targets concern observed states or presentation order.')
(o/'validation_report.json').write_text(json.dumps(status,indent=2)+'\n')
parts=['<!doctype html><meta charset="utf-8"><title>Taoyuan and Toronto question review</title><style>body{font:17px system-ui;max-width:1000px;margin:32px auto}img{max-width:440px}article{border-top:1px solid #ccc;padding:18px 0}</style><h1>Taoyuan and Toronto question review</h1><p>16 development candidates: 8 image questions and 8 temporal questions. Source images are real, unoverlaid video frames. No training or model evaluation has run. Temporal pairs supply old evidence directly; they do not demonstrate retention.</p>']
for row in rows:
 parts.append('<article><h2>'+html.escape(row['id'])+'</h2><p>'+html.escape(row['question'])+'</p>')
 for f in row['images']:parts.append('<img src="'+(root/f['file']).as_uri()+'"><p>'+str(f['seconds'])+' seconds</p>')
 parts.append('<p>Reference: '+html.escape(row['target']['answer'])+'</p></article>')
(o/'review.html').write_text(''.join(parts))
f=root/'outputs/dataset_v2/decision_log.json';d=json.loads(f.read_text());d['decisions']=[x for x in d['decisions'] if x['id']!='D020'];d['decisions'].append(dict(id='D020',status='Prepared development candidates',decision='Acquired checksum-verified Taoyuan and Toronto real footage, reviewed 24 sampled views and authored 8 image plus 8 supplied-evidence temporal questions. Separate image grounding from memory evaluation; no claim 108 training examples, independent test, full continuity, or learned retention.',sources=['major_airport_v3/validation_report.json'],revisit_when='Independent label review and causal runner integration complete.'));f.write_text(json.dumps(d,indent=2)+'\n')
print(json.dumps(status,indent=2))
