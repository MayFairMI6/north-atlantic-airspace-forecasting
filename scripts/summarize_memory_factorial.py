"""Aggregate offline, assistant-reviewed answers and machine-checked citations."""
import json,collections
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/dataset_v2/video_memory_v5/memory_factorial/run_583917'
def main():
 global OUT
 if len(sys.argv)>1:OUT=Path(sys.argv[1]).resolve()
 metrics=json.loads((OUT/'offline_metrics.json').read_text());review=json.loads((OUT/'semantic_review.json').read_text());order=review['condition_order'];summary=[]
 for m in metrics:
  ep,turn=m['id'].rsplit('_turn',1)
  if ep not in review['grades']:continue
  m['semantic_grade']=review['grades'][ep][int(turn)-1][order.index(m['condition'])]
  m['grounded_complete']=bool(m['semantic_grade']==1 and m['schema_valid'] and not m['truncated'] and m['citations_all_supplied'] and m['dialogue_citations_all_supplied'] and m['complete_reviewed_visual_citations'] is not False and m['complete_dialogue_citations'] and m['predicted_status']==m['expected_status'])
 for split in ['validation','test']:
  for category in ['all','current_or_short_temporal','historical_up_to_60s','historical_over_60s','unobservable','dialogue_and_delayed_visual','visual_history_up_to_60s','visual_history_over_60s']:
   for condition in order:
    rows=[m for m in metrics if m['split']==split and m['condition']==condition and 'semantic_grade' in m and (category=='all' or m['category']==category or m['family']==category or (category=='visual_history_up_to_60s' and m['family'] in ['delayed_visual','delayed_order'] and m['delay_seconds']<=60) or (category=='visual_history_over_60s' and m['family'] in ['delayed_visual','delayed_order'] and m['delay_seconds']>60))]
    if not rows:continue
    summary.append(dict(split=split,category=category,condition=condition,n=len(rows),complete_answers=sum(r['semantic_grade']==1 for r in rows),partial_answers=sum(r['semantic_grade']==.5 for r in rows),grounded_complete=sum(r['grounded_complete'] for r in rows),schema_valid=sum(r['schema_valid'] for r in rows),truncated=sum(r['truncated'] for r in rows),reviewed_groups_in_images=sum(r['image_evidence_groups_available'] is True for r in rows),reference_ids_available=sum(r['reference_ids_available_via_image_or_caption'] is True for r in rows),visual_reference_questions=sum(r['image_evidence_groups_available'] is not None for r in rows)))
 (OUT/'scored_predictions.json').write_text(json.dumps(metrics,indent=2)+'\n')
 report=dict(review_method=review['reviewer'],rubric=review['rubric'],summary=summary,limits=['Semantic scores require independent review; partial credit reported separately, not included in complete-answer count.','Grounded-complete uses only reviewed evidence alternatives; other valid frames may exist but were not adjudicated.','Reference-ID availability in captions is not proof caption facts are correct.','Delay groups differ in question/source composition; no causal conclusion about decay with time.','Test contains six episodes from two recordings, so questions are not independent.'])
 (OUT/'summary.json').write_text(json.dumps(report,indent=2)+'\n')
 for r in summary:
  if r['split']=='test':print(r['category'],r['condition'],str(r['complete_answers'])+'/'+str(r['n']),'partial',r['partial_answers'],'grounded',r['grounded_complete'])
if __name__=='__main__':main()
