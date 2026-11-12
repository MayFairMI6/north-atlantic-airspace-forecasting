"""Build causal six-turn memory episodes from separately reviewed source annotations.
Reference answers never enter replay inputs; source labels are offline-only.
"""
import json,hashlib,html
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/dataset_v2/video_memory_v5'
ALIASES=[('Alder','Cedar'),('Birch','Maple'),('Elm','Willow'),('Pine','Aspen')]
def write_jsonl(path,rows):path.write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in rows))
def build():
 episodes=json.loads((OUT/'episodes.review.json').read_text());annotations=json.loads((OUT/'episode_annotations.json').read_text());allrows=[];inputs=[];alternatives=json.loads((OUT/'accepted_evidence_groups.json').read_text())['episodes']
 for n,ep in enumerate(episodes):
  a=annotations[ep['id']]
  if a['review_status']!='accepted_sampled_continuity':raise ValueError('Unaccepted episode '+ep['id'])
  naming=json.loads((OUT/'dialogue_assignments.json').read_text())[ep['id']];old,new=naming['old_name'],naming['new_name'];introduced=naming['introduced_turn'];f1=ep['review_frames'][1];f2=ep['review_frames'][3]
  aq,aa,bq,ba=(a[k] for k in ['first_question','first_answer','second_question','second_answer'])
  unknowns=[('the exact ground speed','The images do not establish an exact ground speed.'),('whether air traffic control has issued a clearance','A clearance cannot be established from these images.'),('the scheduled destination of this aircraft','The scheduled destination cannot be established from these images alone.')]
  uq,ua=unknowns[n%3]
  second_evidence=[f1,f2] if a.get('second_uses_first') else [f2]
  specs=[('current_visual',(f'For this conversation, call the first scene {old}. ' if introduced==1 else '')+aq,aa,[f1],[],False),('short_temporal' if a.get('second_uses_first') else 'current_visual',(f'Call the scene from our previous exchange {old}. ' if introduced==2 else '')+bq,ba,second_evidence,[],False),('unobservable',f'Correction to our labels: rename {old} to {new}. Can the available images establish {uq}?',ua,[],[],True),('delayed_visual','Recall the first scene we discussed. '+aq,aa,[f1],[],False),('delayed_order' if a.get('second_uses_first') else 'delayed_visual','Recall the view from our second exchange. '+bq,ba,second_evidence,[],False),('dialogue_and_delayed_visual',f'Before the correction, what did we call {new}, and in which turn did we introduce that name? Also recall that original scene: '+aq,f'{old}; introduced in user turn {introduced}. '+aa,[f1],[introduced,3],False)]
  for k,(family,q,answer,evidence,turnrefs,unknown) in enumerate(specs,1):
   now=ep['start']+k*ep['chunk_seconds'];chunk=[f for f in ep['frames'] if now-ep['chunk_seconds']<=f['seconds']<now]
   ident=ep['id']+f'_turn{k}';target=dict(answer=answer,evidence_frame_ids=[f['frame_id'] for f in evidence],evidence_user_turns=turnrefs,status='unknown' if unknown else 'supported')
   # Gold support tolerance is only a sampled-frame coverage proxy, not semantic equivalence.
   record=dict(id=ident,episode_id=ep['id'],split=ep['split'],source_group=ep['source_group'],pageid=ep['pageid'],turn=k,query_time=now,task_family=family,question=q,target=target,evidence_seconds=[f['seconds'] for f in evidence],delay_seconds=now-max([f['seconds'] for f in evidence],default=now),long_delay_over_60s=bool(evidence and now-max(f['seconds'] for f in evidence)>60),annotation_scope='Sampled visible evidence; no calibrated physical-motion or continuous identity claim')
   groups=([alternatives[ep['id']][0]] if k in [1,4,6] else ([alternatives[ep['id']][0],alternatives[ep['id']][1]] if a.get('second_uses_first') else [alternatives[ep['id']][1]]) if k in [2,5] else [])
   record['acceptable_evidence_groups']=groups
   allrows.append(record);inputs.append(dict(id=ident,episode_id=ep['id'],split=ep['split'],turn=k,query_time=now,question=q,candidate_frames=chunk,reset_memory=k==1))
 for split in ['train','validation','test']:
  write_jsonl(OUT/f'{split}.examples.jsonl',[r for r in allrows if r['split']==split]);write_jsonl(OUT/f'{split}.replay_inputs.jsonl',[r for r in inputs if r['split']==split])
 source=json.loads((OUT/'acquisition_manifest.json').read_text());used={ep['pageid'] for ep in episodes}
 (OUT/'attribution.json').write_text(json.dumps([r for r in source if r['pageid'] in used],indent=2)+'\n')
 doc=['<!doctype html><meta charset="utf-8"><title>Video memory dataset review</title><style>body{font:16px system-ui;max-width:1100px;margin:30px auto}img{max-width:100%}article{border-top:1px solid #ccc;padding:20px}pre{white-space:pre-wrap}</style><h1>Video memory dataset review</h1><p>Reference answers are offline annotations, not model predictions. Review is assistant inspection of sampled views plus automated native-frame cut screening; it does not certify physical continuity or independent human agreement.</p>']
 for ep in episodes:
  doc+=['<article><h2>'+ep['id']+' — '+ep['split']+'</h2><img src="'+(ROOT/'data/private/video_memory_v5'/f'{ep["id"]}_review.jpg').as_uri()+'">']
  for r in [r for r in allrows if r['episode_id']==ep['id']]:doc+=['<p><b>Turn '+str(r['turn'])+':</b> '+html.escape(r['question'])+'</p><p>Reference: '+html.escape(r['target']['answer'])+'</p>']
  doc+=['</article>']
 (OUT/'review.html').write_text(''.join(doc));print({s:sum(r['split']==s for r in allrows) for s in ['train','validation','test']})
if __name__=='__main__':build()
