"""Controlled memory stress + separate raw-vision calibration. No scoring-label reads."""
import argparse
import json
import time
from pathlib import Path


def pack_fifo(records, count, cap=512):
    kept = list(records)
    while kept and count('\n'.join(r['text'] for r in kept)) > cap:
        kept.pop(0)
    return kept


def summary_valid(text, finish_reason, count, cap=512):
    return bool(text.strip()) and finish_reason == 'eos' and count(text) <= cap


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--input', type=Path, required=True)
    p.add_argument('--data', type=Path, required=True)
    p.add_argument('--model', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--preflight-only', action='store_true')
    p.add_argument('--skip-calibration', action='store_true')
    p.add_argument('--include-structured', action='store_true')
    args = p.parse_args()
    payload = json.loads(args.input.read_text())
    assert payload['perception_mode'] == 'oracle_perception'
    from pilot_runner import validate
    validate(payload, args.data)
    if args.preflight_only:
        from transformers import AutoTokenizer
        tok = AutoTokenizer.from_pretrained(args.model, local_files_only=True)
        size = lambda text: len(tok.encode(text, add_special_tokens=False))
        prior = []
        metrics = []
        for turn in payload['turns']:
            records = [json.dumps(r, sort_keys=True) for r in turn['observations']['records']]
            assert all(size(r)+40 < 512 for r in records)
            metrics.append(dict(turn=turn['turn'], prior_observation_tokens=size(' '.join(prior))))
            prior += records
        assert metrics[4]['prior_observation_tokens'] > 512
        print(json.dumps(dict(preflight='PASS', checked_source_records_fit=True, pressure=metrics), indent=2))
        return
    import torch
    import transformers
    from PIL import Image
    from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration

    torch.manual_seed(17)
    processor = AutoProcessor.from_pretrained(args.model, local_files_only=True, use_fast=False)
    tokenizer = processor.tokenizer
    count = lambda s: len(tokenizer.encode(s, add_special_tokens=False))
    model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
        args.model, torch_dtype=torch.float16, attn_implementation='sdpa',
        local_files_only=True).to('cuda').eval()
    eos = model.generation_config.eos_token_id
    eos = {eos} if isinstance(eos, int) else set(eos)
    args.output.mkdir(parents=True, exist_ok=True)
    report = dict(diagnostic_only=True, learned_policy=False,
                  model_revision=args.model.name, torch=torch.__version__,
                  transformers=transformers.__version__, seed=17,
                  image_memory_count=0, memory_cap_tokens=512,
                  summary_generation_limit=768, answer_generation_limit=96,
                  calibration=[], policies={}, exceptions=[])

    def save():
        (args.output/'results.json').write_text(json.dumps(report, indent=2)+'\n')

    def generate(messages, images=None, limit=96):
        text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        kw = dict(text=[text], return_tensors='pt', padding=True)
        if images:
            kw['images'] = images
        batch = processor(**kw).to('cuda')
        torch.cuda.synchronize()
        start = time.perf_counter()
        with torch.inference_mode():
            out = model.generate(**batch, do_sample=False, max_new_tokens=limit)
        torch.cuda.synchronize()
        generated = out[0, batch.input_ids.shape[1]:]
        finish = 'eos' if len(generated) and int(generated[-1]) in eos else 'length' if len(generated) >= limit else 'other'
        answer = tokenizer.decode(generated, skip_special_tokens=True)
        return dict(text=answer, output_tokens=len(generated), finish_reason=finish,
                    elapsed_seconds=time.perf_counter()-start,
                    peak_cuda_allocated_bytes=torch.cuda.max_memory_allocated())

    # Independent visual questions: no memory, labels, checked coordinates, or earlier answers.
    calibration = [
        ([1, 7, 13, 19], 'Consider the large aircraft immediately to the right of the control tower, beside the terminal stands. Does its nose point toward screen-left or screen-right?'),
        ([23, 29, 35, 41], 'Track the large aircraft immediately to the right of the control tower, beside the terminal stands. Between the first and last frames, does its image-center shift toward screen-left or screen-right? Answer about image coordinates only.')]
    for edge in ([] if args.skip_calibration else [448, 1088]):
        for frames, question in calibration:
            images, content = [], []
            for frame in frames:
                im = Image.open(args.data/f'SEQ01/img/{frame:06d}.jpg').convert('RGB')
                im.thumbnail((edge, edge))
                images.append(im)
                content += [dict(type='text', text=f'Frame {frame}'), dict(type='image', image=im)]
            content.append(dict(type='text', text=question))
            result = generate([dict(role='system', content='Answer briefly from the supplied raw frames. Say unknown if ambiguous.'),
                               dict(role='user', content=content)], images)
            report['calibration'].append(dict(long_edge=edge, frames=frames, question=question, result=result))
            print(json.dumps(dict(stage='visual_calibration', edge=edge, frames=frames, result=result)), flush=True)
            save()

    from structured_memory import StructuredMemory
    policies = ['fifo', 'summary', 'full_history_diagnostic']
    if args.include_structured:
        policies.append('structured')
    for policy in policies:
        structured = StructuredMemory()
        history, kept, memory, turns, cumulative_tokens = [], [], '', [], 0
        for turn in payload['turns']:
            observation = json.dumps(turn['observations'], sort_keys=True)
            source_records = [dict(turn=turn['turn'], text=f"CHECKED_OBSERVATION chunk {turn['chunk']}; subject terminal-side aircraft: {json.dumps(record, sort_keys=True)}") for record in turn['observations']['records']]
            if 'derived_event' in turn['observations']:
                source_records.append(dict(turn=turn['turn'], text=f"CHECKED_EVENT chunk {turn['chunk']}: {json.dumps(turn['observations']['derived_event'], sort_keys=True)}"))
            # Memory is packed before answering; current checked observations are a separate shared input.
            if policy == 'structured':
                structured.bound(count, query=turn['question'])
                before = structured.prompt()
                kept_turns = sorted({r['turn'] for r in structured.records})
            elif policy == 'fifo':
                before = '\n'.join(r['text'] for r in kept)
                kept_turns = sorted({r['turn'] for r in kept})
            elif policy == 'summary':
                before = memory
                kept_turns = None
            else:
                before = '\n'.join(r['text'] for r in history)
                kept_turns = sorted({r['turn'] for r in history})
            if policy != 'full_history_diagnostic':
                assert count(before) <= 512
            if turn['turn'] in [5, 6]:
                assert count('\n'.join(r['text'] for r in history)) > 512, 'No actual memory pressure'
                if policy == 'fifo':
                    assert 'CHECKED_OBSERVATION chunk 2;' not in before and 'CHECKED_EVENT chunk 2:' not in before, 'Old evidence not yet evicted'
            answer = generate([
                dict(role='system', content='This is an ORACLE-PERCEPTION memory diagnostic. Checked observations are supplied. '
                     'Use only retained memory and the current observations. Report unknown when earlier facts are unavailable; '
                     'do not infer a past event from current coordinates. Positive screen x means right. '
                     'Distinguish user corrections and source observations from reported assistant answers.\nMEMORY:\n'+before),
                dict(role='user', content=f"CURRENT TURN {turn['turn']}; CURRENT CHUNK {turn['chunk']}\nCURRENT CHECKED OBSERVATIONS:\n"+observation+'\nCURRENT QUESTION:\n'+turn['question'])])
            dialogue = dict(turn=turn['turn'], text=f"DIALOGUE turn {turn['turn']}: USER {turn['question']} ASSISTANT_REPORTED {answer['text']}")
            # Complete source/dialogue records are the FIFO eviction units.
            history += source_records+[dialogue]
            compactions = []
            if policy == 'structured':
                structured.ingest(turn, answer['text'])
                structured.bound(count, query=turn['question'])
                memory = structured.prompt()
            elif policy == 'fifo':
                kept = pack_fifo(history, count)
                memory = '\n'.join(r['text'] for r in kept)
            elif policy == 'summary':
                material = before+'\n'+'\n'.join(r['text'] for r in source_records)+'\n'+dialogue['text']
                for attempt in range(2):
                    request = ('Write a complete compact factual memory, at most 180 words. Preserve initial and current '
                               'aircraft aliases, explicit corrections, earlier movement direction and its source-frame endpoints, '
                               'and uncertainty. Mark assistant answers as reported. Compress repetitive coordinate records; '
                               'do not invent missing facts. No headings or commentary. Stop at a complete sentence.')
                    if attempt:
                        request += ' The previous attempt exceeded a bound; use at most 100 words.'
                    candidate = generate([dict(role='system', content=request),
                                          dict(role='user', content=material)], limit=768)
                    compactions.append(candidate)
                    if summary_valid(candidate['text'], candidate['finish_reason'], count):
                        memory = candidate['text']
                        break
                else:
                    report['exceptions'].append(dict(policy=policy, turn=turn['turn'], failure='No complete bounded summary'))
                    save()
                    raise RuntimeError('Summary failed EOS/token checks; no silent clipping or FIFO substitution')
            else:
                memory = '\n'.join(r['text'] for r in history)
            state = dict(policy=policy, completed_turn=turn['turn'], memory=memory, kept=kept)
            if policy == 'structured':
                state['structured'] = structured.state()
            state_path = args.output/(policy+'_state.json')
            state_path.write_text(json.dumps(state, indent=2)+'\n')
            reloaded = json.loads(state_path.read_text())
            assert reloaded['memory'] == memory
            memory, kept = reloaded['memory'], reloaded['kept']
            if policy == 'structured':
                structured = StructuredMemory(reloaded['structured'])
                assert structured.prompt() == memory
                assert count(structured.render()) <= 512
            if policy != 'full_history_diagnostic':
                assert count(memory) <= 512
            prior_tokens = count('\n'.join(r['text'] for r in history[:-(len(source_records)+1)]))
            row = dict(turn=turn['turn'], question=turn['question'], answer=answer,
                       memory_before=before, memory_after=memory, memory_before_tokens=count(before),
                       memory_after_tokens=count(memory), unbounded_prior_tokens=prior_tokens,
                       retained_prior_turns=kept_turns,
                       fifo_retained_prior_turns=kept_turns if policy=='fifo' else None,
                       fifo_evicted_prior_turns=sorted(set(range(1,turn['turn']))-set(kept_turns)) if policy=='fifo' else None,
                       compactions=compactions,
                       pressure_exceeds_cap=prior_tokens>512)
            turns.append(row)
            report['policies'][policy] = turns
            print(json.dumps(dict(stage='memory', policy=policy, turn=turn['turn'], answer=answer,
                                  prior_tokens=prior_tokens, kept_prior_turns=kept_turns)), flush=True)
            save()


if __name__ == '__main__':
    main()
