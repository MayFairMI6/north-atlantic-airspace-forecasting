"""Validate source separation, causal inputs, citation support and review gates."""
import collections
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'outputs/dataset_v2'

def validate(rows, expected, verify_files=True):
    errors=[]; dates={}; videos={}; hashes={}; identifiers=set(); counts=collections.Counter()
    for row in rows:
        rid=row['id'];split=row['split'];counts[split]+=1
        if rid in identifiers:errors.append(rid+': duplicate example ID')
        identifiers.add(rid)
        for groups,value,kind in [(dates,row['source_date'],'date'),(videos,row['source_video'],'recording')]:
            if value in groups and groups[value]!=split:errors.append(rid+': cross-split '+kind)
            groups[value]=split
        current=next((f for f in row['input_frames'] if f['id']==row['current_frame']),None)
        if current is None:errors.append(rid+': current frame absent')
        if current and any(v['seconds']>current['seconds'] for v in row.get('observed_views',{}).values()):
            errors.append(rid+': future view metadata')
        available={f['id'] for f in row['input_frames']}
        for frame in row['input_frames']:
            if current and frame['seconds']>current['seconds']:errors.append(rid+': future image')
            if frame['sha256'] in hashes and hashes[frame['sha256']]!=split:errors.append(rid+': cross-split identical image')
            hashes[frame['sha256']]=split
            if verify_files:
                path=ROOT/frame['file']
                if not path.is_file() or hashlib.sha256(path.read_bytes()).hexdigest()!=frame['sha256']:
                    errors.append(rid+': image missing or modified')
        if not set(row['target']['evidence_frame_ids'])<=available:errors.append(rid+': absent cited image')
        allowed_user={f['id'] for f in row['dialogue_facts']}|{f'user_turn_{row["turn"]}'}
        if not set(row['target']['evidence_turn_ids'])<=allowed_user:errors.append(rid+': absent user citation')
        if row['target']['status']=='supported' and not row['target']['evidence_frame_ids']:
            errors.append(rid+': visual target has no source')
        if row['target']['status']=='unknown' and (row['target']['evidence_frame_ids'] or row['target']['evidence_turn_ids']):
            errors.append(rid+': abstention should not cite purported support')
        if any(int(f['id'].rsplit('_',1)[-1])>=row['turn'] for f in row['dialogue_facts']):
            errors.append(rid+': noncausal retained dialogue')
    if dict(counts)!=expected:errors.append('Counts do not meet approved targets: '+str(dict(counts)))
    return errors

def main():
    rows=json.loads((OUT/'example_manifest.json').read_text())
    expected={'train':108,'validation':24,'test':36}
    errors=validate(rows,expected)
    for split in expected:
        examples=[json.loads(line) for line in (OUT/(split+'.candidates.local.jsonl')).read_text().splitlines()]
        subset=[r for r in rows if r['split']==split]
        if len(examples)!=len(subset):errors.append(split+': JSONL/manifest count mismatch')
        for row,example in zip(subset,examples):
            target=json.loads(example['contents'][-1]['parts'][0]['text'])
            if target!=row['target']:errors.append(row['id']+': exported target mismatch')
            prompt=example['contents'][0]['parts'][0]['text']
            if any(x in prompt for x in ['reference_boxes_offline','_labels.zip','reference_answer']):
                errors.append(row['id']+': offline reference field leaked')
    controls=[dict(example_id=r['id'],split=r['split'],conditions=['question_only','dialogue_without_images','full_supplied_evidence'],
        expected_check='Without images, do not assert a visual position, motion or size; known dialogue facts may still be answered. Unobservable questions remain unknown.',
        oracle_image_selection=True,notes='These examples supply selected evidence. Evaluate memory retention separately with identical visual observations and backbone.') for r in rows if r['split']!='train']
    (OUT/'evaluation_controls.json').write_text(json.dumps(controls,indent=2)+'\n')
    report=dict(structural_checks_passed=not errors,errors=errors,
        reviewed_examples=sum(r['review_complete'] for r in rows),
        total_examples=len(rows),all_visually_reviewed=bool(rows) and all(r['review_complete'] for r in rows),
        source_dates_by_split={s:len({r['source_date'] for r in rows if r['split']==s}) for s in expected},
        independent_human_review=False,training_authorized=False,
        note='Structural checks do not establish visual truth; agent review is separately recorded. Cost gate remains mandatory.')
    (OUT/'validation_report.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))
    if errors:raise SystemExit(1)

if __name__=='__main__':main()
