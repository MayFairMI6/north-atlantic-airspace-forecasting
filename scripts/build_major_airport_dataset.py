"""Build reviewed image-grounding dataset with a separately identified video subset."""
import hashlib,html,json,collections
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/dataset_v2/major_airport_v4'
SYSTEM='Answer only from the supplied images. Use image-plane directions, not geographic headings. Do not infer motion, clearance, speed or destination from a still. Return JSON with answer, evidence_frame_ids, and status (supported or unknown). Cite the image IDs supporting visible claims. For information the images cannot establish, explain briefly, use status unknown and an empty evidence list.'

def build():
 sources=json.loads((OUT/'source_manifest.json').read_text()); annotations=json.loads((OUT/'visual_annotations.json').read_text()); datasets={s:[] for s in ['train','validation','test']}; manifests=[]
 for src in sources:
  pid=str(src['pageid'])
  if pid not in annotations:raise ValueError('Unreviewed source '+pid)
  a=annotations[pid];fid='img_'+src['sha256'][:16]
  questions=[('orientation',a.get("primary_question",f"Which direction does {a['subject']} face in the image?"),a.get("primary_answer",a['orientation'].capitalize()+'.'),False),('visible_detail',a['detail_question'],a['detail_answer'],False),('additional_evidence',a['third_question'],a['third_answer'],a.get('third_unknown',False))]
  for kind,q,answer,unknown in questions:
   ident=f"commons_{pid}_{kind}";target=dict(answer=answer,evidence_frame_ids=[] if unknown else [fid],status='unknown' if unknown else 'supported')
   image=dict(frame_id=fid,file=src['file'],sha256=src['sha256'])
   record=dict(id=ident,split=src['split'],task_family='single_image_grounding',source_groups=[src['source_group']],images=[image],question=q,target=target)
   datasets[src['split']].append(record);manifests.append(dict(id=ident,pageid=src['pageid'],airport=src['airport'],split=src['split'],task_family='single_image_grounding'))
 # Video sources already developed: eligible only for training, never unseen test.
 rows=[json.loads(x) for x in (OUT.parent/'major_airport_v3/temporal_qa.candidates.jsonl').read_text().splitlines()]
 chosen=[r for r in rows if r['airport']=='RCTP' or r['id'] in ['toronto_temporal_13','toronto_temporal_16']]
 if len(chosen)!=6:raise ValueError('Video subset changed')
 for r in chosen:
  record=dict(id=r['id'],split='train',task_family='video_supplied_evidence',source_groups=[r['source_group']],images=r['images'],question=r['question'],target=r['target'])
  datasets['train'].append(record);manifests.append(dict(id=r['id'],airport=r['airport'],split='train',task_family='video_supplied_evidence'))
 for split,rows in datasets.items():
  (OUT/(split+'.examples.jsonl')).write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in rows))
  provider=[]
  for r in rows:
   parts=[]
   for f in r['images']:
    parts += [{'text':'Source '+f['frame_id']+(f" at {f['seconds']} video seconds" if 'seconds' in f else '')},{'fileData':{'mimeType':'image/jpeg','fileUri':'local://'+f['file']}}]
   parts.append({'text':r['question']})
   provider.append({'systemInstruction':{'parts':[{'text':SYSTEM}]},'contents':[{'role':'user','parts':parts},{'role':'model','parts':[{'text':json.dumps(r['target'],ensure_ascii=False)}]}]})
  (OUT/(split+'.local.jsonl')).write_text(''.join(json.dumps(r,ensure_ascii=False)+'\n' for r in provider))
 (OUT/'example_manifest.json').write_text(json.dumps(manifests,indent=2)+'\n')
 # Auditable attribution is kept out of model-facing prompt fields.
 credits=[{k:s[k] for k in ['pageid','airport','source_page','creator','license','license_url','source_sha1','file']} for s in sources]
 for name in ['taoyuan','toronto']:
  v=json.loads((OUT.parent/'major_airport_v3'/f'{name}_source.json').read_text())
  credits.append(dict(airport=name,source_page=v['source'],creator=v['creator'],license=v['license'],source_sha1=v['source_sha1'],modifications='Timestamped JPEG frames extracted from original video'))
 (OUT/'attribution.json').write_text(json.dumps(credits,indent=2,ensure_ascii=False)+'\n')
 doc=['<!doctype html><meta charset="utf-8"><title>Major airport dataset review</title><style>body{font:16px system-ui;max-width:1100px;margin:30px auto}img{max-width:480px;max-height:300px}article{border-top:1px solid #ccc;padding:15px}code{overflow-wrap:anywhere}</style><h1>Major airport dataset review</h1><p>108 training / 24 validation / 36 test examples. Image-grounded answering with a six-example supplied-video-evidence training subset. Not a continuous-video retention benchmark. Assistant annotations, not independent human review. Provider files use unresolved local URIs; training is blocked.</p>']
 for split,rows in datasets.items():
  doc.append('<h2>'+split+'</h2>')
  for r in rows:
   doc.append('<article><h3>'+html.escape(r['id'])+'</h3><p>'+html.escape(r['question'])+'</p>')
   for f in r['images']:doc.append('<img src="'+(ROOT/f['file']).as_uri()+'">')
   doc.append('<p>Reference: '+html.escape(r['target']['answer'])+'</p><p>Status: '+r['target']['status']+'</p></article>')
 (OUT/'review.html').write_text(''.join(doc))
 print(json.dumps({s:len(r) for s,r in datasets.items()}))

if __name__=='__main__':build()
