"""Frozen visual-feature retention + image-plane CFM feasibility pilot, not FlowATC reproduction."""
import argparse,hashlib,json,time
from pathlib import Path
import numpy as np
POLICIES=['numeric_only','spaced','recent','visual_change']

def select(feature,policy):
 assert len(feature)==8
 if policy in ['numeric_only','spaced']:return np.array([0,2,4,7])
 if policy=='recent':return np.array([4,5,6,7])
 scores=np.linalg.norm(np.diff(feature[:7],axis=0),axis=1)
 return np.sort(np.r_[np.argsort(-scores,kind='stable')[:3]+1,7])

def windows(clips,labels,features,split,policy):
 rows=[]
 for c in clips:
  if c['split']!=split:continue
  lab=labels[c['name']];assert lab['reviewed'];points=np.array(lab['points']);seconds=np.array([r['seconds'] for r in c['frames']]);f=features[c['name']]
  for st in range(len(points)-10):
   t=st+7;ix=select(f[st:st+8],policy);sel=f[st:st+8][ix].copy()
   if policy=='numeric_only':sel[:]=0
   vel=(points[t]-points[t-1])/(seconds[t]-seconds[t-1]);dt=seconds[t+1:t+4]-seconds[t];cv=points[t]+dt[:,None]*vel
   numeric=np.r_[points[t]/[640,360],vel/32]
   rows.append(dict(features=sel,times=(seconds[st+ix]-seconds[t])/7,numeric=numeric,target=(points[t+1:t+4]-cv)/32,cv=cv,truth=points[t+1:t+4],history=points[st:st+8],clip=c['name'],start=st,retained=ix.tolist()))
 return rows

def arrays(rows,device):
 import torch
 out={k:torch.tensor(np.array([r[k] for r in rows]),dtype=torch.float32,device=device) for k in ['features','times','numeric','target']}
 out['target']=out['target'].flatten(1);return out

def main():
 import torch
 from torch import nn
 from torchvision.models import resnet18,ResNet18_Weights
 from torchvision.transforms import Compose,Resize,ToTensor,Normalize
 from PIL import Image
 p=argparse.ArgumentParser();p.add_argument('--root',type=Path,required=True);p.add_argument('--out',type=Path,required=True);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 torch.set_num_threads(2);device='cuda' if torch.cuda.is_available() else 'cpu';start=time.time();O=a.root/'outputs/visual_forecast_pilot';clips=json.loads((O/'sources.json').read_text());labels={c['name']:c for c in json.loads((O/'labels.json').read_text())};protocol=json.loads((O/'protocol.json').read_text())
 model=resnet18(weights=ResNet18_Weights.IMAGENET1K_V1);model.fc=nn.Identity();model=model.to(device).eval();transform=Compose([Resize((224,224)),ToTensor(),Normalize([.485,.456,.406],[.229,.224,.225])]);features={}
 with torch.no_grad():
  for c in clips:
   fs=[]
   for st in range(0,len(c['frames']),16):
    rr=c['frames'][st:st+16]
    for r in rr:assert hashlib.sha256((a.root/r['file']).read_bytes()).hexdigest()==r['sha256']
    x=torch.stack([transform(Image.open(a.root/r['file']).convert('RGB')) for r in rr]).to(device);f=model(x);fs.append(nn.functional.normalize(f,dim=1).cpu().numpy())
   features[c['name']]=np.concatenate(fs)
 np.savez(a.out/'frozen_features.npz',**features);del model
 class Forecaster(nn.Module):
  def __init__(self):
   super().__init__();self.project=nn.Linear(512,32);self.net=nn.Sequential(nn.Linear(143,128),nn.SiLU(),nn.Linear(128,128),nn.SiLU(),nn.Linear(128,6))
  def forward(self,x,d,t):
   image=torch.cat([self.project(d['features']),d['times'][...,None]],dim=-1).flatten(1)
   return self.net(torch.cat([x,image,d['numeric'],t],dim=1))
 report=dict(complete=False,job_id=__import__('os').environ.get('SLURM_JOB_ID'),seed=17,device=device,gpu=torch.cuda.get_device_name() if device=='cuda' else None,encoder='torchvision ResNet18 IMAGENET1K_V1, frozen; full frame resized224x224, ImageNet normalization, L2 feature normalization',protocol_sha256=hashlib.sha256((O/'protocol.json').read_bytes()).hexdigest(),labels_sha256=hashlib.sha256((O/'labels.json').read_bytes()).hexdigest(),policies={})
 for policy in POLICIES:
  torch.manual_seed(17);rows={s:windows(clips,labels,features,s,policy) for s in ['train','validation','test']};tr=arrays(rows['train'],device);va=arrays(rows['validation'],device);te=arrays(rows['test'],device);net=Forecaster().to(device);opt=torch.optim.AdamW(net.parameters(),lr=.001)
  rng=torch.Generator(device=device).manual_seed(29);vz=torch.randn(va['target'].shape,device=device,generator=rng);vt=torch.rand((len(vz),1),device=device,generator=rng);best=float('inf');trace=[]
  for step in range(1,1001):
   ix=torch.randint(len(tr['target']),(32,),device=device);d={k:v[ix] for k,v in tr.items()};z=torch.randn_like(d['target']);t=torch.rand((len(ix),1),device=device);x=(1-t)*z+t*d['target'];loss=(net(x,d,t)-(d['target']-z)).square().mean();opt.zero_grad();loss.backward();nn.utils.clip_grad_norm_(net.parameters(),1);opt.step()
   if step%100==0:
    with torch.no_grad():v=float((net((1-vt)*vz+vt*va['target'],va,vt)-(va['target']-vz)).square().mean())
    trace.append(dict(step=step,validation_loss=v))
    if v<best:best=v;beststep=step;torch.save(net.state_dict(),a.out/(policy+'.pt'))
  net.load_state_dict(torch.load(a.out/(policy+'.pt'),weights_only=True));rng=torch.Generator(device=device).manual_seed(41);d={k:v.repeat_interleave(20,0) for k,v in te.items()};x=torch.randn((len(d['numeric']),6),device=device,generator=rng)
  with torch.no_grad():
   for j in range(20):x=x+net(x,d,torch.full((len(x),1),j/20,device=device))/20
  cv=np.array([r['cv'] for r in rows['test']]);truth=np.array([r['truth'] for r in rows['test']]);samples=x.cpu().numpy().reshape(-1,20,3,2)*32+cv[:,None];e=np.linalg.norm(samples.mean(1)-truth,axis=-1);b=np.linalg.norm(cv-truth,axis=-1)
  metrics=dict(n=len(truth),mean_ADE_px=float(e.mean()),mean_FDE_px=float(e[:,-1].mean()),cv_ADE_px=float(b.mean()),cv_FDE_px=float(b[:,-1].mean()),minADE20_px=float(np.linalg.norm(samples-truth[:,None],axis=-1).mean(2).min(1).mean()))
  report['policies'][policy]=dict(parameters=sum(p.numel() for p in net.parameters()),counts={s:len(v) for s,v in rows.items()},best_step=beststep,validation_loss=best,trace=trace,metrics=metrics)
  np.savez(a.out/(policy+'_predictions.npz'),samples=samples,cv=cv,truth=truth,history=np.array([r['history'] for r in rows['test']]),retained=np.array([r['retained'] for r in rows['test']]))
  (a.out/'results.json').write_text(json.dumps(report,indent=2)+'\n');print(policy,metrics,flush=True)
 report.update(complete=True,elapsed_seconds=time.time()-start,paid_calls=0);(a.out/'results.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
