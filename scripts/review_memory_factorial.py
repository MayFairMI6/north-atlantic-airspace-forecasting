"""Offline scoring only; never imported by the inference runner."""
import json,re,collections,html
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];BASE=ROOT/'outputs/dataset_v2/video_memory_v5';OUT=BASE/'memory_factorial/run_583917'
def parse(text):
 try:
  text=re.sub(r'^```(?:json)?\s*','',text.strip());text=re.sub(r'\s*```$','',text);value=json.loads(text)
  return value if isinstance(value,dict) else {}
 except (ValueError,TypeError):return {}
def main():
 global OUT
 if len(sys.argv)>1:OUT=Path(sys.argv[1]).resolve()
 labels={r['id']:r for s in ['validation','test'] for r in map(json.loads,(BASE/f'{s}.examples.jsonl').read_text().splitlines())}
 preds=[json.loads(l) for l in (OUT/'predictions.jsonl').read_text().splitlines()];results=[];seen=set();matched={}
 for r in preds:
  key=(r['id'],r['condition']);assert key not in seen;seen.add(key)
  assert r['memory_tokens']<=512 and len(r['current_frame_ids'])<=4 and len(r['retained_frame_ids'])<=4
  if r['condition'] in ['current_only','dialogue_only']:assert not r['memory'] and not r['retained_frame_ids']
  if r['condition'] in ['current_only','visual_only']:assert not r['dialogue']
  assert all(v['turn']<r['turn'] for v in r['memory']+r['dialogue'])
  matched.setdefault(r['id'],[]).append(r)
  label=labels[r['id']];p=parse(r['answer']['text']);groups=label['acceptable_evidence_groups'];images=set(r['current_frame_ids']+r['retained_frame_ids']);captionids=set(re.findall(r'img_[a-f0-9]{16}',json.dumps(r['memory'])));available=images|captionids
  citations=p.get('evidence_frame_ids',[]);citations=citations if isinstance(citations,list) and all(isinstance(x,str) for x in citations) else []
  turns=p.get('evidence_user_turns',[]);turns=turns if isinstance(turns,list) else []
  family=label['task_family'];category=('unobservable' if family=='unobservable' else 'current_or_short_temporal' if family in ['current_visual','short_temporal'] else 'historical_over_60s' if label['long_delay_over_60s'] else 'historical_up_to_60s')
  results.append(dict(id=r['id'],split=r['split'],condition=r['condition'],category=category,family=family,delay_seconds=label['delay_seconds'],dialogue_turn_gaps=[label['turn']-t for t in label['target']['evidence_user_turns']],question=label['question'],reference=label['target']['answer'],prediction=p.get('answer',r['answer']['text']),json_valid=bool(p),schema_valid=(set(p)=={'answer','evidence_frame_ids','evidence_user_turns','status'} and isinstance(p.get('answer'),str) and isinstance(p.get('evidence_frame_ids'),list) and all(isinstance(x,str) for x in p.get('evidence_frame_ids',[])) and isinstance(p.get('evidence_user_turns'),list) and all(type(x)==int for x in p.get('evidence_user_turns',[])) and p.get('status') in ['supported','unknown']),truncated=r['answer']['truncated'],image_evidence_groups_available=all(set(g)&images for g in groups) if groups else None,reference_ids_available_via_image_or_caption=all(set(g)&available for g in groups) if groups else None,citations_all_supplied=(isinstance(p.get('evidence_frame_ids'),list) and all(isinstance(x,str) and x in available for x in p.get('evidence_frame_ids',[]))),dialogue_citations_all_supplied=(isinstance(p.get('evidence_user_turns'),list) and all(type(x)==int and x in {r['turn']}|{d['turn'] for d in r['dialogue']} for x in p.get('evidence_user_turns',[]))),complete_reviewed_visual_citations=all(set(g)&set(citations) for g in groups) if groups else None,complete_dialogue_citations=set(label['target']['evidence_user_turns'])<=set(x for x in turns if isinstance(x,int)),predicted_status=p.get('status'),expected_status=label['target']['status']))
 for rows in matched.values():
  assert len({tuple(r['current_frame_ids']) for r in rows})==1
  vm=[r for r in rows if r['condition'] in ['visual_only','combined']]
  if len(vm)==2:assert vm[0]['memory']==vm[1]['memory'] and vm[0]['retained_frame_ids']==vm[1]['retained_frame_ids']
  dm=[r for r in rows if r['condition'] in ['dialogue_only','combined']]
  if len(dm)==2:assert dm[0]['dialogue']==dm[1]['dialogue']
 (OUT/'offline_metrics.json').write_text(json.dumps(results,indent=2)+'\n')
 doc=['<!doctype html><meta charset="utf-8"><title>Memory component comparison review</title><style>body{font:16px system-ui;max-width:1100px;margin:2em auto}td,th{border:1px solid #ccc;padding:8px}table{border-collapse:collapse;width:100%}</style><h1>Frozen Qwen memory component comparison</h1><p>Reference labels enter offline review only. Evidence availability is distinct from answer correctness. Model descriptions are unverified.</p>']
 for ident,rows in matched.items():
  label=labels[ident];doc+=['<h2>'+ident+'</h2><p>'+html.escape(label['question'])+'</p><p>Reference: '+html.escape(label['target']['answer'])+'</p><table><tr><th>Condition</th><th>Model response</th></tr>']
  for r in rows:doc+=['<tr><td>'+r['condition']+'</td><td>'+html.escape(r['answer']['text'])+'</td></tr>']
  doc+=['</table>']
 (OUT/'review.html').write_text('\n'.join(doc))
 print(json.dumps(dict(predictions=len(preds),unique_questions=len(matched),integrity_passed=True,truncated=sum(x['truncated'] for x in results),invalid_json=sum(not x['json_valid'] for x in results))))
if __name__=='__main__':main()
