"""Frozen Qwen memory-component ablation; inference inputs only, no target access."""
import argparse, json, hashlib, time, re
from pathlib import Path
CONDITIONS=['current_only','visual_only','dialogue_only','combined']
def compact(x): return json.dumps(x,separators=(',',':'),ensure_ascii=False)
def choose(frames):
    return [frames[min(len(frames)-1,int(i*len(frames)/min(4,len(frames))))] for i in range(min(4,len(frames)))]
def bound(rows,count,cap):
    rows=list(rows)
    while rows and count(compact(rows))>cap: rows.pop(0)
    return rows

def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--model',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 import torch,transformers
 from PIL import Image
 from transformers import AutoProcessor,Qwen2_5_VLForConditionalGeneration
 torch.manual_seed(17)
 proc=AutoProcessor.from_pretrained(a.model,local_files_only=True,use_fast=False,min_pixels=56*56,max_pixels=448*448)
 model=Qwen2_5_VLForConditionalGeneration.from_pretrained(a.model,torch_dtype=torch.float16,attn_implementation='sdpa',local_files_only=True).to('cuda').eval()
 count=lambda s:len(proc.tokenizer.encode(s,add_special_tokens=False))
 a.output.mkdir(parents=True,exist_ok=True)
 meta=dict(model=str(a.model),gpu=torch.cuda.get_device_name(),torch=torch.__version__,transformers=transformers.__version__,conditions=CONDITIONS,training=False,paid_calls=0,text_budget=dict(visual=256,dialogue=256,total=512),image_budget=dict(current=4,retained=4),retention='FIFO chunk descriptions; deterministic hash reservoir images; explicit user instructions plus FIFO questions; identical component states across conditions',limits=['Component ablation, not trained proposal scorer','Dialogue contains previous user turns only, not generated answers','Visual and dialogue capacities reserved equally; unused capacity not reassigned','Different image counts across component ablations are intentional; compare visual_only versus combined for matched image input'],completed=False)
 (a.output/'run.json').write_text(json.dumps(meta,indent=2))
 def generate(prompt,frames,limit):
  ims=[Image.open(a.root/f['file']).convert('RGB') for f in frames];content=[]
  for f,im in zip(frames,ims):content.extend([{'type':'text','text':f"FRAME {f['frame_id']} at {f['seconds']:.3f}s"},{'type':'image','image':im}])
  content.append({'type':'text','text':prompt})
  msg=[{'role':'system','content':'Answer only from supplied evidence. Historical model observations may be wrong. Never infer clearance, speed, or destination without evidence. If unavailable say unknown.'},{'role':'user','content':content}]
  txt=proc.apply_chat_template(msg,tokenize=False,add_generation_prompt=True);batch=proc(text=[txt],images=ims,padding=True,return_tensors='pt').to('cuda');start=time.time()
  with torch.inference_mode():out=model.generate(**batch,do_sample=False,max_new_tokens=limit)
  ids=out[0,batch.input_ids.shape[1]:];eos=model.generation_config.eos_token_id;eos=[eos] if isinstance(eos,int) else eos
  return dict(text=proc.tokenizer.decode(ids,skip_special_tokens=True),seconds=time.time()-start,input_tokens=int(batch.input_ids.shape[1]),output_tokens=len(ids),truncated=bool(len(ids) and int(ids[-1]) not in eos))
 for split in ['validation','test']:
  path=a.root/'outputs/dataset_v2/video_memory_v5'/f'{split}.replay_inputs.jsonl';meta[split+'_sha256']=hashlib.sha256(path.read_bytes()).hexdigest()
  for line in path.read_text().splitlines():
   row=json.loads(line)
   assert not {'target','acceptable_evidence_groups','evidence_seconds'} & row.keys()
   if row['reset_memory']:visual=[];dialogue=[];retained=[];previous_time=None
   cur=choose(row['candidate_frames']);assert all(f['seconds']<row['query_time'] for f in cur)
   assert all(f['seconds']<min(x['seconds'] for x in cur) for f in retained)
   for condition in CONDITIONS:
    v=visual if condition in ['visual_only','combined'] else [];d=dialogue if condition in ['dialogue_only','combined'] else [];old=retained if condition in ['visual_only','combined'] else []
    memory=compact({'visual':v,'dialogue':d});assert count(memory)<=512
    prompt=f"Current user turn {row['turn']}, video time {row['query_time']:.3f}s.\nHistorical memory: {memory}\nQuestion: {row['question']}\nReturn JSON with answer (brief), evidence_frame_ids (only supplied image IDs or IDs explicitly in memory), evidence_user_turns (integer list), status (supported or unknown). Earlier images precede current images. User questions are not evidence of visual facts."
    answer=generate(prompt,old+cur,160)
    result=dict(id=row['id'],split=split,condition=condition,turn=row['turn'],question=row['question'],memory=v,dialogue=d,memory_tokens=count(memory),retained_frame_ids=[f['frame_id'] for f in old],current_frame_ids=[f['frame_id'] for f in cur],answer=answer)
    with (a.output/'predictions.jsonl').open('a') as stream:stream.write(json.dumps(result)+'\n')
   caption=generate('Describe these current frames in chronological order, mentioning only visible features and changes. Associate claims with the displayed frame IDs. Use at most 70 words. Do not answer any user question.',cur,130)
   if not caption['truncated']:visual=bound(visual+[dict(turn=row['turn'],observation=caption['text'],uncertain=True)],count,230)
   # Preserve explicit naming/correction clauses before optional question history.
   q=row['question'];match=re.match(r'^(For this conversation, call the first scene \w+\.|Call the scene from our previous exchange \w+\.|Correction to our labels: rename \w+ to \w+\.)',q)
   dialogue=bound(dialogue+[dict(turn=row['turn'],text=match[0] if match else q)],count,230)
   pool={f['frame_id']:f for f in retained+cur};retained=sorted(pool.values(),key=lambda f:hashlib.sha256(f['frame_id'].encode()).hexdigest())[:4];retained.sort(key=lambda f:f['seconds'])
   with (a.output/'observations.jsonl').open('a') as stream:stream.write(json.dumps(dict(id=row['id'],caption=caption))+'\n')
   print(row['id'],flush=True)
 meta['completed']=True;(a.output/'run.json').write_text(json.dumps(meta,indent=2))
if __name__=='__main__':main()
