"""Causal text-memory diagnostic. Never opens reference labels or GT files."""
import argparse
import hashlib
import json
import time
from pathlib import Path


def validate(payload, data):
    previous = 0
    for index, turn in enumerate(payload['turns'], 1):
        assert turn['turn'] == index and len(turn['frames']) == 4
        numbers = [int(Path(name).stem) for name in turn['frames']]
        assert numbers == sorted(set(numbers)) and min(numbers) > previous
        previous = max(numbers)
        for name in turn['frames']:
            assert (data / name).is_file(), name


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--input', type=Path, required=True)
    parser.add_argument('--data', type=Path, required=True)
    parser.add_argument('--model', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--validate-only', action='store_true')
    args = parser.parse_args()
    payload = json.loads(args.input.read_text())
    validate(payload, args.data)
    if args.validate_only:
        print('PASS: six causal chunks; four present raw frames per chunk')
        return
    import torch
    import transformers
    from PIL import Image
    from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration

    assert torch.cuda.is_available(), 'This smoke test requires its allocated CUDA GPU'
    torch.manual_seed(17)
    processor = AutoProcessor.from_pretrained(args.model, local_files_only=True)
    tokenizer = processor.tokenizer
    model = Qwen2_5_VLForConditionalGeneration.from_pretrained(
        args.model, torch_dtype=torch.float16, attn_implementation='sdpa',
        local_files_only=True).to('cuda').eval()
    args.output.mkdir(parents=True, exist_ok=True)
    report = dict(episode_id=payload['episode_id'], diagnostic_only=True,
                  learned_policy=False, retained_evidence_images=0,
                  current_images=4, memory_cap_tokens=512, answer_cap_tokens=64,
                  summary_generation_cap=128, seed=17,
                  torch=torch.__version__, transformers=transformers.__version__,
                  model_revision=args.model.name, gpu=torch.cuda.get_device_name(),
                  input_sha256=hashlib.sha256(args.input.read_bytes()).hexdigest(),
                  note='Text-memory harness smoke test; not the proposed four-image memory experiment.',
                  policies={})

    def capped(text):
        ids = tokenizer.encode(text, add_special_tokens=False)
        return tokenizer.decode(ids[-512:], skip_special_tokens=True)

    def generate(messages, images=None, limit=64):
        text = processor.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
        kwargs = dict(text=[text], return_tensors='pt', padding=True)
        if images:
            kwargs['images'] = images
        batch = processor(**kwargs).to('cuda')
        torch.cuda.synchronize()
        start = time.perf_counter()
        with torch.inference_mode():
            ids = model.generate(**batch, do_sample=False, max_new_tokens=limit)
        torch.cuda.synchronize()
        answer = processor.batch_decode(ids[:, batch.input_ids.shape[1]:], skip_special_tokens=True)[0]
        return answer, time.perf_counter()-start

    for policy in ['fifo', 'summary']:
        memory = ''
        turns = []
        for turn in payload['turns']:
            images = []
            content = []
            for name in turn['frames']:
                image = Image.open(args.data/name).convert('RGB')
                image.thumbnail((448, 448))
                images.append(image)
                content.extend([dict(type='text', text='Frame '+Path(name).stem),
                                dict(type='image', image=image)])
            content.append(dict(type='text', text='Current question: '+turn['question']))
            before = memory
            messages = [dict(role='system', content='Answer briefly from the observed frames and retained memory. '
                        'Distinguish reported answers from observations. Say unknown if evidence is insufficient. '
                        'Frame numbers are original indices, not seconds.\nRetained memory:\n'+before),
                        dict(role='user', content=content)]
            answer, seconds = generate(messages, images)
            record = f"\nTurn {turn['turn']}; observed frames {', '.join(Path(x).stem for x in turn['frames'])}; "
            record += f"USER: {turn['question']}\nASSISTANT_REPORTED: {answer}\n"
            summary_seconds = 0.0
            if policy == 'summary':
                memory, summary_seconds = generate([
                    dict(role='system', content='Compact the supplied past dialogue into memory. Preserve aliases, '
                         'explicit corrections, frame references, uncertainty and reported-answer provenance. '
                         'Do not invent observations.'),
                    dict(role='user', content=before+record)], limit=128)
                memory = capped(memory)
            else:
                memory = capped(before+record)
            state = dict(episode_id=payload['episode_id'], policy=policy, completed_turn=turn['turn'], memory=memory)
            state_path = args.output / (policy+'_state.json')
            state_path.write_text(json.dumps(state, indent=2)+'\n')
            # Force a state round-trip at each boundary rather than retaining hidden model state.
            memory = json.loads(state_path.read_text())['memory']
            assert memory == state['memory']
            memory_tokens = len(tokenizer.encode(memory, add_special_tokens=False))
            assert memory_tokens <= 512
            turns.append(dict(turn=turn['turn'], frames=turn['frames'], question=turn['question'],
                              answer=answer, memory_before=before, memory_after=memory,
                              memory_tokens=memory_tokens, answer_seconds=seconds,
                              compaction_seconds=summary_seconds,
                              peak_cuda_allocated_bytes=torch.cuda.max_memory_allocated()))
            report['policies'][policy] = turns
            (args.output/'results.json').write_text(json.dumps(report, indent=2)+'\n')
            print(json.dumps(dict(policy=policy, turn=turn['turn'], answer=answer,
                                  answer_seconds=seconds, compaction_seconds=summary_seconds)), flush=True)


if __name__ == '__main__':
    main()
