"""Post-inference checks and evidence metrics. Opens labels only for offline review."""
import argparse
import hashlib
import json
from pathlib import Path

from answer_contract import question_fields
from fair_memory import FairMemory, catalog
from scene_memory import compact


def reference_match(ids, ref):
    groups = ref.get('required_ordered_evidence_groups')
    if groups:
        return len(ids) == len(groups) and all(fid in group for fid, group in zip(ids, groups))
    return len(ids) == 1 and ids[0] in ref['required_evidence_any_of']


def review(results, labels, inputs, cache, count):
    errors, rows = [], []
    references = {e['episode_id']: {t['turn']: t for t in e['turns']} for e in labels['episodes']}
    episodes = {e['episode_id']: e for e in inputs['episodes']}
    for eid, policies in results['episodes'].items():
        ep = episodes[eid]
        if set(policies) != {'fifo', 'structured'}:
            errors.append('Missing comparison policy')
        for policy, turns in policies.items():
            previous = None
            if len(turns) != len(ep['turns']):
                errors.append('Incomplete episode')
            for row, turn in zip(turns, ep['turns']):
                n = row['turn']
                if n != turn['turn'] or row['question'] != turn['question']:
                    errors.append('Turn/question differs from input')
                before, after = row['before'], row['after']
                if n == 1 and before != FairMemory(policy).state():
                    errors.append('Episode did not reset')
                for label, state in [('before', before), ('after', after)]:
                    m = FairMemory(policy, state)
                    actual = dict(serialized=count(m.wire()), rendered=count(m.prompt()))
                    if actual != row[label+'_tokens'] or max(actual.values()) > 512:
                        errors.append('Token budget/count differs')
                    if len(state['images']) > 4:
                        errors.append('Image budget exceeded')
                    if any(r['turn'] > n-(label == 'before') for r in state['records']):
                        errors.append('Future record present')
                if previous is not None:
                    if not {compact(r) for r in before['records']} <= {compact(r) for r in previous['records']}:
                        errors.append('Evicted record recovered')
                    if before['images'] != previous['images']:
                        errors.append('Retained image pool changed before answer')
                # Build the common candidate pool without applying a budget.
                candidate = FairMemory(policy, before)
                candidate.ingest(turn, cache['episodes'][eid][str(n)], lambda _: 0)
                if not {compact(r) for r in after['records']} <= {compact(r) for r in candidate.data['records']}:
                    errors.append('After-state record outside causal candidate pool')
                if after['images'] != candidate.data['images']:
                    errors.append('Incorrect common recent-image policy')
                expected_images = [f['id'] for f in before['images']]+[f['frame_id'] for f in turn['frames']]
                other = next(r for r in policies['structured' if policy == 'fifo' else 'fifo'] if r['turn'] == n)
                if row['matched_image_ids'] != expected_images or other['matched_image_ids'] != expected_images:
                    errors.append('Image inputs do not match')
                answer, ref = row['answer'], references[eid][n]
                ids = answer['evidence_frame_ids']
                eligible = {r['frame'] for r in answer['eligible_sources']}
                if not set(ids) <= eligible:
                    errors.append('Unavailable source accepted')
                spec = question_fields(turn['question'])
                expected_fields = {k for k, _ in spec['visual']} | set(spec['names'])
                if set(answer['fields']) != expected_fields:
                    errors.append('Requested answer field missing')
                for g in answer['generations']:
                    limit = 32 if g['field'] == 'source_choices' else 128
                    if g['output_tokens'] > limit or g['image_count'] != len(expected_images):
                        errors.append('Generation/image limits differ')
                groups = ref.get('required_ordered_evidence_groups', [ref.get('required_evidence_any_of', [])])
                available = all(set(group) & eligible for group in groups)
                components = ref['answer_components']
                alias_correct = (answer['fields'].get('old_name') == components.get('old_alias') and
                                 answer['fields'].get('current_name') == components.get('current_alias')) if n == 6 else None
                rows.append(dict(episode=eid, policy=policy, turn=n, delayed=ref['delayed_visual_probe'],
                                 category=ref['category'], fields=answer['fields'], evidence_frame_ids=ids,
                                 approved_source_ids_available=available,
                                 reference_citations_valid=reference_match(ids, ref),
                                 structurally_complete=answer['structurally_complete'],
                                 alias_pair_correct=alias_correct,
                                 content_correct=None, complete_supported_correct=None,
                                 semantic_review='pending; availability is not truth'))
                previous = after
    totals = {}
    for policy in ['fifo', 'structured']:
        pr = [r for r in rows if r['policy'] == policy]
        delayed = [r for r in pr if r['delayed']]
        totals[policy] = dict(cases=len(pr), delayed_cases=len(delayed),
                              valid_reference_citations=sum(r['reference_citations_valid'] for r in pr),
                              delayed_valid_reference_citations=sum(r['reference_citations_valid'] for r in delayed),
                              delayed_approved_source_ids_available=sum(r['approved_source_ids_available'] for r in delayed),
                              exact_alias_pairs=sum(r['alias_pair_correct'] is True for r in pr), alias_pair_cases=2)
    return dict(integrity_errors=errors, totals=totals, rows=rows,
                scope='Development evidence availability and citation checks; semantic content adjudication separate')


if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run', type=Path, required=True)
    p.add_argument('--tokenizer', type=Path, required=True)
    args = p.parse_args()
    root = Path(__file__).resolve().parents[1]
    read = lambda p: json.loads(p.read_text())
    from tokenizers import Tokenizer
    tok = Tokenizer.from_file(str(args.tokenizer))
    result = review(read(args.run/'results.json'), read(root/'outputs/audit/cabin_probes_v1/reference_labels_offline.json'),
                    read(root/'outputs/audit/cabin_probes_v1/inference_inputs.json'),
                    read(root/'outputs/nov13/observation_cache.json'),
                    lambda s: len(tok.encode(s, add_special_tokens=False).ids))
    (args.run/'checked_metrics.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps(dict(integrity_errors=result['integrity_errors'], totals=result['totals']), indent=2))
    raise SystemExit(bool(result['integrity_errors']))
