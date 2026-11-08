"""Label-selected evidence diagnostic, NOT a retention or end-to-end benchmark.

Offline labels supply source IDs only. Prior canonical user naming facts also
receive oracle availability; original current VLM captions remain a confound.
"""
import argparse
import copy
import hashlib
import json
import platform
import time
from pathlib import Path

from answer_contract import answer_question, evidence_menu, question_fields
from fair_memory import FairMemory
from scene_memory import image_record, user_records
from validate_cabin_probes import causal_turn

SCOPE = ('Oracle source-image selection plus complete causal canonical user naming history; '
         'not end-to-end accuracy or retention. Current cached uncertain VLM captions remain '
         'unchanged and may affect answers. This does not isolate perception alone; oracle '
         'dialogue history also helps naming. No old VLM captions or reference answer text supplied.')


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def source_plan(labels):
    """Deliberately discard every label field except evidence source groups."""
    result = {}
    for ep in labels['episodes']:
        rows = {}
        for ref in ep['turns']:
            groups = ref.get('required_ordered_evidence_groups')
            if groups is None:
                groups = [ref['required_evidence_any_of']]
            if not 1 <= len(groups) <= 2 or any(not g for g in groups):
                raise ValueError('Need one or two nonempty approved groups')
            selected = [g[0] for g in groups]
            if len(set(selected)) != len(selected):
                raise ValueError('Duplicate selected source')
            rows[ref['turn']] = selected
        result[ep['episode_id']] = rows
    return result


def validate_observations(turn, observations):
    allowed = {f['frame_id'] for f in turn['frames']}
    if (not observations or len({r.get('frame') for r in observations}) != len(observations) or
        not {r.get('frame') for r in observations} <= allowed or
        any(set(r) != {'kind', 'turn', 'frame', 'text', 'uncertain'} or
            r['kind'] != 'scene' or r['turn'] != turn['turn'] or
            r['uncertain'] is not True or not isinstance(r['text'], str) or
            not r['text'].strip() for r in observations)):
        raise ValueError('Expected unique current uncertain VLM observations')


def build_case(inputs, eid, number, selected, observations, count):
    """Only causal prefix questions/frames and source IDs enter a fresh state."""
    prefix = causal_turn(inputs, eid, number)
    turn = prefix['turn']
    validate_observations(turn, observations)  # Before any backend invocation.
    ep = next(e for e in inputs['episodes'] if e['episode_id'] == eid)
    prior = [t for t in ep['turns'] if t['turn'] < number]
    index = {f['frame_id']: (t, f) for t in prior+[turn] for f in t['frames']}
    if len(selected) != question_fields(turn['question'])['sources'] or len(selected) > 2:
        raise ValueError('Wrong number of oracle sources')
    if len(set(selected)) != len(selected) or any(fid not in index for fid in selected):
        raise ValueError('Source unavailable in causal prefix')
    records = []
    for t in prior:
        records.extend(user_records(t, records))
    assert all(r['turn'] < number and r['kind'] in {'name', 'rename', 'conflict'} for r in records)
    current_ids = {f['frame_id'] for f in turn['frames']}
    retained = [image_record(index[fid][1], index[fid][0]['chunk'])
                for fid in selected if fid not in current_ids]
    assert all(f['chunk'] < number for f in retained)
    assert len(retained) <= 4 and len(turn['frames']) <= 4
    assert not {f['id'] for f in retained} & current_ids
    # No bound()/priority selection: every canonical naming fact must fit as-is.
    memory = FairMemory('structured', dict(records=records, images=retained, summary=''))
    menu, _ = evidence_menu(memory, turn, observations)
    if not set(selected) <= {r['frame'] for r in menu.values()}:
        raise ValueError('Oracle source not eligible under frozen answer contract')
    tokens = dict(serialized=count(memory.wire()), rendered=count(memory.prompt()))
    if max(tokens.values()) > 512:
        raise ValueError('Oracle memory exceeds actual tokenizer budget')
    return turn, memory, tokens


def citation_match(ids, groups):
    return len(ids) == len(groups) and all(fid in group for fid, group in zip(ids, groups))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    for key in ['input', 'frames', 'cache', 'labels', 'config', 'data', 'model', 'output']:
        p.add_argument('--'+key, type=Path, required=True)
    p.add_argument('--preflight-only', action='store_true')
    args = p.parse_args()
    cfg = json.loads(args.config.read_text())
    for key in ['input', 'frames', 'cache', 'labels']:
        assert sha(getattr(args, key)) == cfg[key+'_sha256'], key+' changed after freeze'
    for name, expected in cfg['script_sha256'].items():
        assert sha(Path(__file__).parent/name) == expected, 'Code changed after freeze: '+name
    assert cfg['memory_tokens'] == 512 and cfg['retained_images'] == cfg['current_images'] == 4
    assert cfg['model_revision'] == args.model.name
    assert sha(args.model/'tokenizer.json') == cfg['tokenizer_sha256']
    for name, expected in cfg['model_file_sha256'].items():
        assert sha(args.model/name) == expected, 'Model changed: '+name
    inputs = json.loads(args.input.read_text())
    labels = json.loads(args.labels.read_text())
    plan = source_plan(labels)
    del labels  # Only source IDs may reach case construction/readout.
    cache = json.loads(args.cache.read_text())
    assert cache['not_reference_labels'] is True
    manifest = json.loads(args.frames.read_text())
    image_hashes = {}
    for source in manifest:
        for frame in source['frames']:
            actual = sha(args.data/frame['model_image'])
            assert actual == frame['sha256']
            image_hashes[frame['frame_id']] = actual
    from tokenizers import Tokenizer
    tok = Tokenizer.from_file(str(args.model/'tokenizer.json'))
    count = lambda s: len(tok.encode(s, add_special_tokens=False).ids)
    # Prepare and validate ALL cases before loading or calling the model.
    cases = []
    for ep in inputs['episodes']:
        eid = ep['episode_id']
        for t in ep['turns']:
            n = t['turn']
            obs = cache['episodes'][eid][str(n)]
            turn, memory, tokens = build_case(inputs, eid, n, plan[eid][n], obs, count)
            assert all(fid in image_hashes for fid in plan[eid][n])
            cases.append((eid, turn, memory, tokens, copy.deepcopy(obs), plan[eid][n]))
    assert len(cases) == 12
    args.output.mkdir(parents=True, exist_ok=True)
    report = dict(scope=SCOPE, config=cfg, config_sha256=sha(args.config),
                  python=platform.python_version(), replay_only=args.preflight_only, completed=False,
                  slurm_job_id=__import__('os').environ.get('SLURM_JOB_ID'),
                  image_sha256=image_hashes, cases=[])
    save = lambda: (args.output/'results.json').write_text(json.dumps(report, indent=2)+'\n')
    save()
    if not args.preflight_only:
        import torch
        import transformers
        from PIL import Image
        from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration
        torch.manual_seed(cfg['seed'])
        processor = AutoProcessor.from_pretrained(args.model, local_files_only=True, use_fast=False,
                                                  min_pixels=56*56, max_pixels=448*448)
        for _, _, m, _, _, _ in cases:
            assert count(m.wire()) == len(processor.tokenizer.encode(m.wire(), add_special_tokens=False))
            assert count(m.prompt()) == len(processor.tokenizer.encode(m.prompt(), add_special_tokens=False))
        model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
            args.model, torch_dtype=torch.float16, attn_implementation='sdpa', local_files_only=True
        ).to('cuda').eval()
        eos = model.generation_config.eos_token_id
        eos = {eos} if isinstance(eos, int) else set(eos)
        report.update(torch=torch.__version__, transformers=transformers.__version__,
                      gpu=torch.cuda.get_device_name(), backend='CUDA fp16 SDPA')

        def generate(system, prompt, frames, limit):
            content, images = [], []
            for f in frames:
                im = Image.open(args.data/f['file']).convert('RGB')
                assert max(im.size) <= 448
                images.append(im)
                fid = f.get('frame_id', f.get('id'))
                content.extend([dict(type='text', text=f"Source {fid}; sampled {f['seconds']:.3f}s."),
                                dict(type='image', image=im)])
            content.append(dict(type='text', text=prompt))
            messages = [dict(role='system', content=system), dict(role='user', content=content)]
            text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
            batch = processor(text=[text], images=images, padding=True, return_tensors='pt').to('cuda')
            torch.cuda.synchronize()
            start = time.perf_counter()
            with torch.inference_mode():
                out = model.generate(**batch, do_sample=False, max_new_tokens=limit)
            torch.cuda.synchronize()
            ids = out[0, batch.input_ids.shape[1]:]
            return dict(text=processor.tokenizer.decode(ids, skip_special_tokens=True),
                        finish_reason='eos' if len(ids) and int(ids[-1]) in eos else 'length',
                        output_tokens=len(ids), input_tokens=int(batch.input_ids.shape[1]),
                        image_count=len(images), elapsed_seconds=time.perf_counter()-start,
                        prompt_sha256=hashlib.sha256(prompt.encode()).hexdigest())
    else:
        def generate(*unused):
            raise AssertionError('Preflight must not invoke model')
    for eid, turn, memory, tokens, obs, selected in cases:
        answer = None if args.preflight_only else answer_question(memory, turn, obs, generate)
        report['cases'].append(dict(episode_id=eid, turn=turn['turn'], question=turn['question'],
                                   selected_oracle_source_ids=selected, before=memory.state(),
                                   before_tokens=tokens, current_observations=obs,
                                   input_image_ids=[f['id'] for f in memory.data['images']]+
                                                   [f['frame_id'] for f in turn['frames']], answer=answer))
        save()
    report['completed'] = True
    save()
    if not args.preflight_only:
        # Labels reopened only AFTER inference, for offline citation scoring.
        labels = json.loads(args.labels.read_text())
        refs = {(ep['episode_id'], t['turn']): t for ep in labels['episodes'] for t in ep['turns']}
        metrics = []
        for row in report['cases']:
            ref = refs[row['episode_id'], row['turn']]
            groups = ref.get('required_ordered_evidence_groups', [ref.get('required_evidence_any_of', [])])
            metrics.append(dict(episode_id=row['episode_id'], turn=row['turn'],
                                delayed=ref['delayed_visual_probe'],
                                reference_citations_valid=citation_match(row['answer']['evidence_frame_ids'], groups),
                                fields=row['answer']['fields'], evidence_frame_ids=row['answer']['evidence_frame_ids'],
                                content_correct=None, complete_supported_correct=None))
        (args.output/'offline_citation_metrics.json').write_text(json.dumps(dict(scope=SCOPE, rows=metrics,
            valid_reference_citations=sum(r['reference_citations_valid'] for r in metrics),
            delayed_valid_reference_citations=sum(r['reference_citations_valid'] for r in metrics if r['delayed']),
            semantic_review='pending'), indent=2)+'\n')
    print(json.dumps(dict(completed=True, replay_only=args.preflight_only, cases=len(cases))))


if __name__ == '__main__':
    main()
