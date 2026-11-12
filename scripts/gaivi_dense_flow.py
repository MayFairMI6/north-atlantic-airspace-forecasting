"""Frozen pretrained RAFT-Large diagnostic. No API calls or training."""
import argparse,json,time,math
from pathlib import Path
import torch
import torchvision
import numpy as np
from PIL import Image
from torchvision.models.optical_flow import raft_large,Raft_Large_Weights
from torchvision.transforms.functional import pil_to_tensor,resize,pad

def main():
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--output',type=Path,required=True);a=p.parse_args()
 if not torch.cuda.is_available():raise RuntimeError('GPU allocation required')
 weights=Raft_Large_Weights.C_T_SKHT_V2;model=raft_large(weights=weights,progress=False).eval().cuda();transform=weights.transforms()
 episodes=json.loads((a.root/'outputs/dataset_v2/video_memory_v5/episodes.review.json').read_text());result=[];start=time.perf_counter()
 def tensor(frame):
  im=Image.open(a.root/frame['file']).convert('RGB');t=pil_to_tensor(im);h,w=t.shape[-2:]
  # Pad, do not distort the geometry; exclude padding from scored flow.
  hh=max(128,math.ceil(h/8)*8);ww=max(128,math.ceil(w/8)*8)
  return pad(t,[0,0,ww-w,hh-h]).unsqueeze(0).cuda(),h,w
 for ep in episodes:
  rows=[];previous=None;previous_f=None;elapsed=0
  for f in ep['frames']:
   current,h,w=tensor(f)
   if previous is None:r=dict(frame_id=f['frame_id'],seconds=f['seconds'],score=0,global_motion=0,residual_motion=0)
   else:
    x,y=transform(previous,current);torch.cuda.synchronize();tick=time.perf_counter()
    with torch.inference_mode():flow=model(x,y,num_flow_updates=12)[-1][0,:,:h,:w]
    torch.cuda.synchronize();elapsed+=time.perf_counter()-tick
    vec=flow.permute(1,2,0).reshape(-1,2);median=vec.median(dim=0).values;den=math.hypot(h,w)*(f['seconds']-previous_f['seconds']);global_motion=float(torch.linalg.vector_norm(median)/den);residual=float(torch.quantile(torch.linalg.vector_norm(vec-median,dim=1),.9)/den)
    r=dict(frame_id=f['frame_id'],seconds=f['seconds'],score=max(global_motion,residual),global_motion=global_motion,residual_motion=residual)
   rows.append(r);previous=current;previous_f=f
  result.append(dict(episode_id=ep['id'],rows=rows,gpu_inference_seconds=elapsed));print(ep['id'],len(rows),round(elapsed,2),flush=True)
  a.output.parent.mkdir(parents=True,exist_ok=True);a.output.write_text(json.dumps(dict(model='torchvision RAFT-Large',weights='C_T_SKHT_V2',torch=torch.__version__,torchvision=torchvision.__version__,gpu=torch.cuda.get_device_name(),trained=False,new_paid_calls=0,elapsed_seconds=time.perf_counter()-start,episodes=result),indent=2)+'\n')
if __name__=='__main__':main()
