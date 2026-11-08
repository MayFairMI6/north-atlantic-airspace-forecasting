"""Frozen-observation, matched-image retention comparison. No scoring-label reads."""
import argparse
import hashlib
import json
import platform
import time
from pathlib import Path

from answer_contract import answer_question
from fair_memory import FairMemory
from validate_cabin_probes import causal_turn


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--input', type=Path, required=True)
    p.add_argument('--frames', type=Path, required=True)
    p.add_argument('--cache', type=Path, required=True)
    p.add_argument('--config', type=Path, required=True)
    p.add_argument('--data', type=Path, required=True)
    p.add_argument('--model', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--preflight-only', action='store_true')
    args = p.parse_args()
    cfg = json.loads(args.config.read_text())
    for field, path in [('input', args.input), ('frames', args.frames), ('cache', args.cache)]:
        assert sha(path) == cfg[field+'_sha256'], field+' changed after freeze'
    for name, expected in cfg['script_sha256'].items():
        assert sha(Path(__file__).parent/name) == expected, 'Code changed after freeze: '+name
    assert cfg['policies'] == ['fifo', 'structured'] and cfg['memory_tokens'] == 512
    assert cfg['model_revision'] == args.model.name
    inputs = json.loads(args.input.read_text())
    cache = json.loads(args.cache.read_text())
    assert cache['not_reference_labels'] is True
    manifest = json.loads(args.frames.read_text())
    for source in manifest:
        for frame in source['frames']:
            assert sha(args.data/frame['model_image']) == frame['sha256']
    from tokenizers import Tokenizer
    tok = Tokenizer.from_file(str(args.model/'tokenizer.json'))
    assert sha(args.model/'tokenizer.json') == cfg['tokenizer_sha256']
    count = lambda s: len(tok.encode(s, add_special_tokens=False).ids)
    report = dict(config=cfg, config_sha256=sha(args.config), python=platform.python_version(),
                  perception_mode='cached_unverified_VLM_observations', learned_policy=False,
                  replay_only=args.preflight_only, completed=False, episodes={})
    args.output.mkdir(parents=True, exist_ok=True)

    def save():
        (args.output/'results.json').write_text(json.dumps(report, indent=2)+'\n')

    if not args.preflight_only:
        import torch
        import transformers
        from PIL import Image
        from transformers import AutoProcessor, Qwen2_5_VLForConditionalGeneration
        torch.manual_seed(cfg['seed'])
        processor = AutoProcessor.from_pretrained(args.model, local_files_only=True, use_fast=False,
                                                  min_pixels=56*56, max_pixels=448*448)
        # Assert local replay and actual model use identical token counting.
        for probe in ['VLM_OBSERVATION uncertain=true: cloud.', 'USER renamed Lark to Robin.']:
            assert count(probe) == len(processor.tokenizer.encode(probe, add_special_tokens=False))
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
            finish = 'eos' if len(ids) and int(ids[-1]) in eos else 'length'
            return dict(text=processor.tokenizer.decode(ids, skip_special_tokens=True),
                        finish_reason=finish, output_tokens=len(ids), input_tokens=int(batch.input_ids.shape[1]),
                        image_count=len(images), elapsed_seconds=time.perf_counter()-start)
    else:
        def generate(system, prompt, frames, limit):
            raise AssertionError('CPU replay must not call a language model')

    save()
    for ep in inputs['episodes']:
        eid = ep['episode_id']
        states = {name: FairMemory(name) for name in cfg['policies']}
        entry = {name: [] for name in cfg['policies']}
        report['episodes'][eid] = entry
        for number in range(1, len(ep['turns'])+1):
            turn = causal_turn(inputs, eid, number)['turn']
            observations = cache['episodes'][eid][str(number)]
            matched_images = None
            for name, memory in states.items():
                memory.bound(count, turn['question'])
                before = memory.state()
                image_ids = [f['id'] for f in before['images']]+[f['frame_id'] for f in turn['frames']]
                assert all(r['turn'] < number for r in before['records'])
                assert all(f['chunk'] < number for f in before['images'])
                assert len(image_ids) <= 8
                if matched_images is None:
                    matched_images = image_ids
                assert matched_images == image_ids, 'Image input differs by policy'
                answer = None if args.preflight_only else answer_question(memory, turn, observations, generate)
                memory.ingest(turn, observations, count)
                restored = FairMemory(name, json.loads(memory.wire()))
                assert restored.prompt() == memory.prompt()
                assert count(memory.wire()) <= 512 and count(memory.prompt()) <= 512
                entry[name].append(dict(turn=number, question=turn['question'], answer=answer,
                                        before=before, after=memory.state(), matched_image_ids=image_ids,
                                        before_tokens=dict(serialized=count(json.dumps(before, separators=(',', ':'), ensure_ascii=False)),
                                                           rendered=count(FairMemory(name, before).prompt())),
                                        after_tokens=dict(serialized=count(memory.wire()), rendered=count(memory.prompt()))))
                states[name] = restored
                save()
    report['completed'] = True
    save()
    print(json.dumps(dict(completed=True, replay_only=args.preflight_only,
                          episodes=len(report['episodes']), output=str(args.output))))


if __name__ == '__main__':
    main()
