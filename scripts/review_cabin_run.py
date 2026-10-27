"""Post-inference integrity/citation review. Offline labels are used only here."""
import argparse
import json
import re
from pathlib import Path


def review(results, labels):
    errors=[];rows=[]
    ref={e['episode_id']:{t['turn']:t for t in e['turns']} for e in labels['episodes']}
    for episode,entry in results['episodes'].items():
        for obs in entry['observations']:
            for r in obs['adapted']:
                if r['kind']!='scene' or r['turn']!=obs['turn']:
                    errors.append('Invalid observation source role/turn')
        for policy,turns in entry['policies'].items():
            previous=None
            for row in turns:
                n=row['turn'];reference=ref[episode][n]
                before=row['memory_before_state'];after=row['memory_after_state']
                if any(row[k]>512 for k in ['memory_before_tokens','memory_after_tokens','state_before_tokens','state_after_tokens']):
                    errors.append(f'{episode}/{policy}/{n}: token budget exceeded')
                if len(before['images'])>4 or len(after['images'])>4 or row['answer']['image_count']>8:
                    errors.append(f'{episode}/{policy}/{n}: image budget exceeded')
                if any(f['chunk']>=n for f in before['images']) or any(f['chunk']>n for f in after['images']):
                    errors.append(f'{episode}/{policy}/{n}: future image pointer')
                if n==1 and (before['records'] or before['images'] or before['summary']):
                    errors.append('Episode state was not reset')
                if previous is not None:
                    previous_records={json.dumps(r,sort_keys=True) for r in previous['records']}
                    if any(json.dumps(r,sort_keys=True) not in previous_records for r in before['records']):
                        errors.append('Pre-answer state recovered an evicted record')
                    if before['images']!=previous['images']:
                        errors.append('Pre-answer state recovered/replaced an image outside the retained pool')
                    if before['summary']!=previous['summary']:
                        errors.append('Pre-answer summary changed outside compaction')
                prior_images={f['id'] for f in before['images']}
                for f in after['images']:
                    if f['id'] not in prior_images|set(row['current_frame_ids']):
                        errors.append('Post-answer state retrieved an image from outside retained/current pool')
                previous=after
                parsed=row['parsed_answer']
                citations=parsed.get('evidence_frame_ids',[]) if parsed else []
                valid_type=isinstance(citations,list) and all(isinstance(x,str) for x in citations)
                user_citations=parsed.get('evidence_user_turns',[]) if parsed else []
                user_citations_valid=(isinstance(user_citations,list) and
                                      all(type(x) is int and 1<=x<=n for x in user_citations))
                citations=citations if valid_type else []
                allowed={e['frame_id'] for e in reference['approved_evidence']}
                groups=reference.get('required_ordered_evidence_groups')
                if groups:
                    valid_citation=(valid_type and bool(citations) and set(citations)<=allowed and
                                    all(any(x in group for x in citations) for group in groups) and
                                    min(citations.index(x) for x in citations if x in groups[0]) <
                                    min(citations.index(x) for x in citations if x in groups[1]))
                else:
                    valid_citation=valid_type and bool(citations) and set(citations)<=allowed and bool(set(citations)&allowed)
                direct=prior_images|set(row['current_frame_ids'])
                source_records={r['frame'] for r in before['records'] if r['kind']=='scene'}
                # Summary references alone need semantic review: a frame ID in a
                # summary/report/question does not prove a retained observation.
                available=direct|source_records
                rows.append(dict(episode=episode,policy=policy,turn=n,delayed=n>=4,
                    answer=parsed.get('answer') if parsed else row['answer']['text'],
                    answer_schema_valid=parsed is not None and row['answer_parse_error'] is None and valid_type and user_citations_valid,
                    answer_eos=row['answer']['finish_reason']=='eos',
                    citations=citations,reference_citations_valid=valid_citation,
                    citations_have_direct_or_scene_record_support=bool(citations) and set(citations)<=available,
                    direct_image_support=sorted(set(citations)&direct),
                    scene_record_support=sorted(set(citations)&source_records),
                    summary_reference_only=sorted(set(citations)-available) if policy=='summary' else [],
                    memory_before=row['memory_before'],reference_answer=reference['reference_answer'],
                    content_correct=None,semantic_memory_support=None,review_note='Assistant adjudication pending'))
    return dict(integrity_errors=errors,rows=rows)


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--results',type=Path,required=True)
    p.add_argument('--labels',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    args=p.parse_args()
    result=review(json.loads(args.results.read_text()),json.loads(args.labels.read_text()))
    args.output.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'integrity_errors':result['integrity_errors'],'cases':len(result['rows'])}))
