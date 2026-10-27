"""Raw-image scene adaptation and three bounded policies. Never reads offline labels."""
import argparse
import hashlib
import json
import platform
import re
import time
from pathlib import Path

from scene_memory import SceneMemory, adapt_observations, bind_caption, compact, parse_json, render_records
from validate_cabin_probes import causal_turn

EXTRACTOR = ('Describe only the supplied image in at most 24 words. Mention foreground objects, '
             'background terrain/sky and visible lighting when discernible. Say unclear for ambiguous details. '
             'Use plain text, no JSON. Do not infer events between frames or identify an airport.')
ANSWER_SYSTEM = ('Answer the question using the supplied current images and retained memory. '
                 'VLM observations may be wrong; user naming/corrections are explicit dialogue facts; '
                 'assistant reports are unverified. If support is unavailable, say unknown. '
                 'Answer briefly in plain text, citing supporting frames with their exact source IDs '
                 'shown beside images or in memory. Do not invent source IDs. '
                 'Earlier frames are available only through retained images or memory. '
                 'Do not infer touchdown time, speed or operational decisions from sparse images.')
SUMMARY = ('Write a complete factual memory of at most 90 words from only the supplied retained memory and new records. '
           'Preserve original/current user chunk names and explicit corrections, earlier scene features and their frame IDs, '
           'and uncertainty. Label visual claims VLM observations and assistant claims unverified reports. '
           'Do not invent facts or source IDs. No preamble, no headings; stop at a complete sentence.')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--input',type=Path,required=True)
    p.add_argument('--frames',type=Path,required=True)
    p.add_argument('--data',type=Path,required=True)
    p.add_argument('--model',type=Path,required=True)
    p.add_argument('--config',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--preflight-only',action='store_true')
    args=p.parse_args()
    payload=json.loads(args.input.read_text())
    manifest=json.loads(args.frames.read_text())
    config=json.loads(args.config.read_text())
    assert sha(args.input)==config['input_sha256'] and sha(args.frames)==config['frame_manifest_sha256']
    assert args.model.name==config['model_revision']
    for name,expected in config['script_sha256'].items():
        assert sha(Path(__file__).parent/name)==expected, 'Run code changed after settings freeze'
    # Only hashes/frame metadata are checked here: the inference process does not
    # open scoring labels, answers, a ground-truth file or any observation archive.
    for source in manifest:
        for frame in source['frames']:
            assert sha(args.data/frame['model_image'])==frame['sha256']
    from transformers import AutoTokenizer
    tok=AutoTokenizer.from_pretrained(args.model,local_files_only=True)
    count=lambda s:len(tok.encode(s,add_special_tokens=False))
    if args.preflight_only:
        for ep in payload['episodes']:
            for policy in config['policies']:
                state=SceneMemory(policy)
                for n in range(1,7):
                    turn=causal_turn(payload,ep['episode_id'],n)['turn']
                    raw=dict(observations=[dict(frame_id=f['frame_id'],description='Synthetic neutral development marker.',uncertain=True) for f in turn['frames']])
                    state.ingest(turn,adapt_observations(raw,turn),'unknown',count,
                                 summary='VLM observation: synthetic development marker, uncertain.' if policy=='summary' else None)
                    assert count(state.wire())<=512 and count(state.prompt())<=512
                    assert SceneMemory(policy,json.loads(state.wire())).prompt()==state.prompt()
        print('PASS: exact model-tokenizer budgets, state restoration, all frozen input image hashes; no VLM inference')
        return
    import torch
    import transformers
    from PIL import Image
    from transformers import AutoProcessor,Qwen2_5_VLForConditionalGeneration
    torch.manual_seed(config['seed'])
    processor=AutoProcessor.from_pretrained(args.model,local_files_only=True,use_fast=False,
                                             min_pixels=56*56,max_pixels=448*448)
    model=Qwen2_5_VLForConditionalGeneration.from_pretrained(args.model,torch_dtype=torch.float16,
                      attn_implementation='sdpa',local_files_only=True).to('cuda').eval()
    eos=model.generation_config.eos_token_id
    eos={eos} if isinstance(eos,int) else set(eos)
    args.output.mkdir(parents=True,exist_ok=True)
    report=dict(config=config,config_sha256=sha(args.config),python=platform.python_version(),
                torch=torch.__version__,transformers=transformers.__version__,gpu=torch.cuda.get_device_name(),
                perception_mode='frozen_VLM_raw_images',learned_policy=False,episodes={},errors=[],completed=False)

    def save():
        (args.output/'results.json').write_text(json.dumps(report,indent=2)+'\n')

    def generate(system,user,frames=(),limit=128):
        images=[];content=[]
        for f in frames:
            im=Image.open(args.data/f['file']).convert('RGB')
            assert max(im.size)<=448
            images.append(im)
            fid=f.get('frame_id',f.get('id'))
            content += [dict(type='text',text=f"Source frame {fid}; sampled time {f['seconds']:.3f} s."),dict(type='image',image=im)]
        content.append(dict(type='text',text=user))
        messages=[dict(role='system',content=system),dict(role='user',content=content)]
        text=processor.apply_chat_template(messages,tokenize=False,add_generation_prompt=True)
        kw=dict(text=[text],padding=True,return_tensors='pt')
        if images:kw['images']=images
        batch=processor(**kw).to('cuda')
        torch.cuda.synchronize();start=time.perf_counter()
        with torch.inference_mode():out=model.generate(**batch,do_sample=False,max_new_tokens=limit)
        torch.cuda.synchronize()
        ids=out[0,batch.input_ids.shape[1]:]
        finish='eos' if len(ids) and int(ids[-1]) in eos else 'length' if len(ids)>=limit else 'other'
        return dict(text=processor.tokenizer.decode(ids,skip_special_tokens=True),output_tokens=len(ids),
                    finish_reason=finish,elapsed_seconds=time.perf_counter()-start,
                    image_count=len(images),input_tokens=int(batch.input_ids.shape[1]),
                    image_grid_thw=batch.image_grid_thw.tolist() if images else [],
                    peak_cuda_allocated_bytes=torch.cuda.max_memory_allocated())

    save()
    for episode in payload['episodes']:
        states={name:SceneMemory(name) for name in config['policies']}
        disabled=set()
        entry=dict(observations=[],policies={name:[] for name in config['policies']})
        report['episodes'][episode['episode_id']]=entry
        for n in range(1,7):
            packet=causal_turn(payload,episode['episode_id'],n)
            turn=packet['turn']
            observations=[];generations=[];extraction_errors=[]
            for frame in turn['frames']:
                extracted=generate(EXTRACTOR,'Describe this image.',[frame],limit=64)
                generations.append(dict(frame_id=frame['frame_id'],generation=extracted))
                try:
                    observations.append(bind_caption(extracted['text'],frame,turn,extracted['finish_reason']))
                except ValueError as exc:
                    extraction_errors.append(dict(frame_id=frame['frame_id'],error=str(exc)))
                    report['errors'].append(dict(stage='observation_adapter',episode=episode['episode_id'],turn=n,error=str(exc)))
            entry['observations'].append(dict(turn=n,generations=generations,adapted=observations,errors=extraction_errors))
            # One caption per current image, shared by every policy.
            # Neither current nor future task questions enter the extractor prompt.
            for policy,state in states.items():
                if policy in disabled:continue
                state.bound(count,turn['question'])
                before=state.prompt();before_state=state.state()
                memory_images=before_state['images']
                assert len(memory_images)<=4 and count(before)<=512 and count(state.wire())<=512
                images=memory_images+turn['frames']
                user=f"CURRENT TURN {n}; CURRENT CHUNK {n}. First {len(memory_images)} images are retained evidence; last four are current.\n"
                user+='CURRENT VLM OBSERVATIONS (may contain errors):\n'+render_records(observations)
                user+='\nCURRENT QUESTION: '+turn['question']
                answer=generate(ANSWER_SYSTEM+'\nRETAINED MEMORY:\n'+before,user,images,limit=128)
                # Wrapper extraction does not invent/map IDs or infer reference answers.
                parsed=dict(answer=answer['text'],
                            evidence_frame_ids=list(dict.fromkeys(re.findall(r'\b[a-z]+_f\d{2}\b',answer['text']))),
                            evidence_user_turns=[])
                answer_error=None if answer['text'].strip() and answer['finish_reason']=='eos' else 'Empty or incomplete answer'
                compactions=[];update_error=None
                try:
                    if policy=='summary':
                        material=before+'\n'+render_records(observations)+f"\nUSER turn {n}: {turn['question']}\nUNVERIFIED_ASSISTANT_REPORT: {answer['text']}"
                        for attempt in range(2):
                            request=SUMMARY+(' Use at most 55 words.' if attempt else '')
                            candidate=generate(request,material,limit=512)
                            compactions.append(candidate)
                            try:
                                if candidate['finish_reason']!='eos':raise ValueError('Summary did not finish at EOS')
                                known=set(re.findall(r'\b[a-z]+_f\d{2}\b',material))
                                if not set(re.findall(r'\b[a-z]+_f\d{2}\b',candidate['text']))<=known:raise ValueError('Summary invented a source ID')
                                state.ingest(turn,observations,answer['text'],count,summary=candidate['text'])
                                break
                            except ValueError:
                                if attempt:raise
                    else:state.ingest(turn,observations,answer['text'],count)
                except ValueError as exc:
                    update_error=str(exc);disabled.add(policy)
                    report['errors'].append(dict(stage='memory_update',episode=episode['episode_id'],policy=policy,turn=n,error=str(exc)))
                state_path=args.output/(episode['episode_id']+'_'+policy+'_state.json')
                state_path.write_text(json.dumps(state.state(),indent=2)+'\n')
                restored=SceneMemory(policy,json.loads(state_path.read_text()))
                assert restored.prompt()==state.prompt()
                states[policy]=restored
                row=dict(turn=n,question=turn['question'],answer=answer,parsed_answer=parsed,
                         answer_parse_error=answer_error,memory_before=before,memory_before_state=before_state,
                         memory_before_tokens=count(before),state_before_tokens=count(compact(before_state)),
                         memory_after=state.prompt(),memory_after_state=state.state(),
                         memory_after_tokens=count(state.prompt()),state_after_tokens=count(state.wire()),
                         memory_images_before=[f['id'] for f in memory_images],
                         current_frame_ids=[f['frame_id'] for f in turn['frames']],
                         compactions=compactions,update_error=update_error)
                entry['policies'][policy].append(row)
                print(json.dumps(dict(episode=episode['episode_id'],policy=policy,turn=n,
                    answer=answer['text'],state_tokens=count(state.wire()),update_error=update_error)),flush=True)
                save()
        # No state crosses episode boundaries; only diagnostic output is archived.
    report['completed']=True
    save()


if __name__=='__main__':main()
