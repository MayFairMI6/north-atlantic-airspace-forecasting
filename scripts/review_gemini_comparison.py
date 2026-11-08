"""Offline transfer-comparison audit. Never opens credentials or dispatches API calls."""
import argparse
import json
from pathlib import Path
from review_fair_comparison import reference_match


def review(result, baseline, labels, manifest, replay_manifest):
    errors, rows = [], []
    refs={(e['episode_id'],t['turn']):t for e in labels['episodes'] for t in e['turns']}
    if result.get('completed') is not True or result.get('dry_run') is not False:
        errors.append('Run is incomplete or is a dry run')
    if set(result['episodes']) != set(baseline['episodes']):
        errors.append('Episode set differs')
    for eid, policies in baseline['episodes'].items():
        for policy, original in policies.items():
            actual=result.get('episodes',{}).get(eid,{}).get(policy,[])
            if len(actual)!=len(original):
                errors.append('Case count differs: '+eid+'/'+policy)
            for row,old in zip(actual,original):
                for key in ('turn','question','before','after','matched_image_ids','before_tokens','after_tokens'):
                    if row[key]!=old[key]:
                        errors.append('Matched input/state differs: '+key)
                answer=row['answer']
                if answer['eligible_sources']!=old['answer']['eligible_sources']:
                    errors.append('Eligible source menu differs')
                if set(answer['fields'])!=set(old['answer']['fields']):
                    errors.append('Requested answer fields differ')
                if not set(answer['evidence_frame_ids']) <= {v['frame'] for v in answer['eligible_sources']}:
                    errors.append('Unavailable source accepted')
                for g in answer['generations']:
                    u=g['gemini_usage']
                    combined=u['totalTokenCount']-u['promptTokenCount']
                    if not 0<=combined<=2048 or g['output_tokens']>2048 or u['promptTokenCount']>12000:
                        errors.append('Gemini token envelope exceeded')
                    if combined!=u['candidatesTokenCount']+u.get('thoughtsTokenCount',0):
                        errors.append('Usage counters do not reconcile')
                    if g['image_count']!=len(row['matched_image_ids']):
                        errors.append('Generation image count differs')
                ref=refs[eid,row['turn']]
                rows.append(dict(episode=eid,policy=policy,turn=row['turn'],
                    delayed=ref['delayed_visual_probe'],fields=answer['fields'],
                    evidence_frame_ids=answer['evidence_frame_ids'],
                    reference_citations_valid=reference_match(answer['evidence_frame_ids'],ref),
                    content_correct=None,complete_supported_correct=None))
    if [(r['context'],r['request_sha256'],r['image_ids']) for r in manifest] != [(r['context'],r['request_sha256'],r['image_ids']) for r in replay_manifest]:
        errors.append('Request payloads differ from offline replay with recorded answer fields')
    totals={}
    for policy in ('fifo','structured'):
        selected=[r for r in rows if r['policy']==policy]
        totals[policy]=dict(cases=len(selected),citation_valid=sum(r['reference_citations_valid'] for r in selected),
            delayed_citation_valid=sum(r['reference_citations_valid'] for r in selected if r['delayed']))
    return dict(integrity_errors=errors,totals=totals,rows=rows,
                scope='Development-only solver transfer; matched retained inputs, different backbone and decoding. Semantic review separate.')


def replay_requests(result, cfg):
    # Source-selection prompts include the actual generated answer fields.
    # Replay with recorded generations, rather than the dry run's unknowns.
    # Backend(execute=False) only hashes requests; no key or network access.
    from answer_contract import answer_question
    from fair_memory import FairMemory
    from gemini_comparison import Backend, ROOT
    from validate_cabin_probes import causal_turn
    inputs=json.loads((ROOT/cfg['input']).read_text())
    cache=json.loads((ROOT/cfg['cache']).read_text())
    frames={f['frame_id']:f for src in json.loads((ROOT/cfg['frames']).read_text()) for f in src['frames']}
    backend=Backend(cfg,ROOT/cfg['data'],frames)
    for episode in inputs['episodes']:
        eid=episode['episode_id']
        for number in range(1,len(episode['turns'])+1):
            turn=causal_turn(inputs,eid,number)['turn']
            for policy in ('fifo','structured'):
                row=next(r for r in result['episodes'][eid][policy] if r['turn']==number)
                backend.context=[eid,number,policy]
                generations=iter(row['answer']['generations'])
                def recorded(system,prompt,images,limit):
                    backend.generate(system,prompt,images,limit)
                    return {k:v for k,v in next(generations).items() if k!='field'}
                answer=answer_question(FairMemory(policy,row['before']),turn,cache['episodes'][eid][str(number)],recorded)
                if answer!=row['answer'] or next(generations,None) is not None:
                    raise ValueError('Recorded answer does not reproduce shared answer contract')
    return backend.planned


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',type=Path,required=True)
    args=parser.parse_args()
    root=Path(__file__).resolve().parents[1]
    read=lambda p:json.loads(p.read_text())
    result=read(args.run/'results.json')
    replay=replay_requests(result,read(args.run/'frozen_config.json'))
    report=review(result,read(root/'outputs/nov13/run_581676/results.json'),
        read(root/'outputs/audit/cabin_probes_v1/reference_labels_offline.json'),
        read(args.run/'request_manifest.json'),replay)
    (args.run/'offline_review.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(dict(integrity_errors=report['integrity_errors'],totals=report['totals']),indent=2))
    raise SystemExit(bool(report['integrity_errors']))
