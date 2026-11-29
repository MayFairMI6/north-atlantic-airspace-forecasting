"""SUBSTANTIVE — Annotated reading copy of the live JFK forecaster.

See scripts/forecast_flow_pilot.py for the run entry point.
"""
import argparse,json,time,hashlib
from pathlib import Path
import numpy as np


# SUBSTANTIVE — Choose the retained positions for one observed track.
def indices(x,policy):
 if policy=='uniform':return np.array([0,2,4,6,10,11])
 if policy=='recent':return np.arange(6,12)
 # Past-only change in observed displacement. Reserve final two for matched CV.
 # Each displacement spans 5 s. A change in its direction or size can
 # raise the score. Keep the last two indices for every policy.
 v=np.diff(x,axis=0);score=np.zeros(10);score[1:]=np.linalg.norm(np.diff(v,axis=0)[:9],axis=1)
 return np.sort(np.r_[np.argsort(-score,kind='stable')[:4],10,11])
def prepare_history(observed, policy):
    # Six retained positions each contribute scaled x, y and relative time.
    times = np.arange(-55, 1, 5) / 60
    selected = [indices(history, policy) for history in observed]
    condition = np.stack([np.column_stack((history[keep] / 100, times[keep]))
                          for history, keep in zip(observed, selected)]).reshape(len(observed), -1)
    # The latest observation is the coordinate origin. Multiply its last
    # 5 s displacement by k to get the CV position at horizon k.
    displacement = observed[:, -1] - observed[:, -2]
    cv = displacement[:, None, :] * np.arange(1, 7)[None, :, None]
    return condition.astype('float32'), cv


def prepare(a,policy):
    # Only the observed prefix produces the model inputs and CV path.
    condition, cv = prepare_history(a[:, :12], policy)
    truth = a[:, 12:]
    # The six future labels supply a 12-coordinate training target.
    residual = ((truth - cv) / 100).reshape(len(a), 12).astype('float32')
    return condition, residual, cv, truth

def main():
 # Setup: read paths and initialize the runtime and run metadata.
 p=argparse.ArgumentParser();p.add_argument('--data',type=Path,required=True);p.add_argument('--out',type=Path,required=True);p.add_argument('--steps',type=int,default=1500);a=p.parse_args();a.out.mkdir(parents=True,exist_ok=True)
 import torch
 from torch import nn
 torch.set_num_threads(2);device='cuda' if torch.cuda.is_available() else 'cpu';start=time.time();data=np.load(a.data)
 report=dict(seed=17,device=device,gpu=torch.cuda.get_device_name() if device=='cuda' else None,torch=torch.__version__,steps=a.steps,data_sha256=hashlib.sha256(a.data.read_bytes()).hexdigest(),model='3-layer 128-width conditional MLP, CFM on residual future relative to constant velocity; not FlowATC reproduction',loss='MSE velocity regression on straight Gaussian-to-data interpolation; uniform flow time',sample_count=20,euler_steps=20,policies={},complete=False)
 # SUBSTANTIVE — Fit a separate model per policy with matched settings.
 for policy in ['uniform','recent','event']:
  torch.manual_seed(17);np.random.seed(17)
  c,y,_,_=prepare(data['train'],policy);vc,vy,_,_=prepare(data['validation'],policy)
  c=torch.tensor(c,device=device);y=torch.tensor(y,device=device);vc=torch.tensor(vc,device=device);vy=torch.tensor(vy,device=device)
  # 31 inputs = 12 noisy residual coordinates + 18 history values + flow time.
  model=nn.Sequential(nn.Linear(31,128),nn.SiLU(),nn.Linear(128,128),nn.SiLU(),nn.Linear(128,12)).to(device);opt=torch.optim.AdamW(model.parameters(),lr=.001)
  generator=torch.Generator(device=device).manual_seed(29);vz=torch.randn(vy.shape,generator=generator,device=device);vt=torch.rand((len(vy),1),generator=generator,device=device)
  best=float('inf');logs=[]
  for step in range(1,a.steps+1):
   # The interpolation starts at Gaussian noise and ends at the residual.
   # Its derivative with respect to flow time is target minus noise.
   ids=torch.randint(len(y),(min(128,len(y)),),device=device);target=y[ids];z=torch.randn_like(target);t=torch.rand((len(ids),1),device=device);xt=(1-t)*z+t*target
   loss=((model(torch.cat([xt,c[ids],t],1))-(target-z))**2).mean();opt.zero_grad();loss.backward();nn.utils.clip_grad_norm_(model.parameters(),1);opt.step()
   # Reuse the validation noise and flow times to compare checkpoints.
   if step%100==0:
    with torch.no_grad():val=float(((model(torch.cat([(1-vt)*vz+vt*vy,vc,vt],1))-(vy-vz))**2).mean())
    logs.append(dict(step=step,train=float(loss),validation=val))
    if val<best:best=val;beststep=step;torch.save(model.state_dict(),a.out/(policy+'.pt'))
  # Validation chooses the checkpoint. Test truth is reserved for scoring.
  model.load_state_dict(torch.load(a.out/(policy+'.pt'),weights_only=True));tc,_,cv,truth=prepare(data['test'],policy);outputs=[]
  generator=torch.Generator(device=device).manual_seed(41)
  with torch.no_grad():
   for st in range(0,len(tc),64):
    # Repeat the same conditioning for 20 independent Gaussian draws.
    cond=torch.tensor(tc[st:st+64],device=device).repeat_interleave(20,0);x=torch.randn((len(cond),12),device=device,generator=generator)
    # Integrate over flow time in 20 steps. Each state represents all six
    # physical forecast times at once.
    for j in range(20):x=x+model(torch.cat([x,cond,torch.full((len(x),1),j/20,device=device)],1))/20
    # Convert residuals back to metres and add CV to every sample.
    outputs.append(x.reshape(-1,20,6,2).cpu().numpy()*100+cv[st:st+64,None])
  # Compute point error after averaging the 20 trajectories. The separate
  # sample errors support oracle best-of-20 and the marginal energy score.
  samples=np.concatenate(outputs);err=np.linalg.norm(samples-truth[:,None],axis=-1);meanerr=np.linalg.norm(samples.mean(1)-truth,axis=-1);cverr=np.linalg.norm(cv-truth,axis=-1)
  moving=np.linalg.norm(np.diff(data['test'][:,:12],axis=1),axis=-1).sum(1)>20
  metrics={}
  for name,mask in [('all',np.ones(len(tc),dtype=bool)),('observed_moving',moving)]:
   e=err[mask];m=meanerr[mask];b=cverr[mask];s=samples[mask];pair=np.linalg.norm(s[:,:,None]-s[:,None,:],axis=-1).mean((1,2,3));energy=e.mean((1,2))-.5*pair
   metrics[name]=dict(n=int(mask.sum()),cv_ADE=float(b.mean()),cv_FDE=float(b[:,-1].mean()),flow_mean_ADE=float(m.mean()),flow_mean_FDE=float(m[:,-1].mean()),minADE20=float(e.mean(2).min(1).mean()),minFDE20=float(e[:,:,-1].min(1).mean()),energy_score=float(energy.mean()))
  report['policies'][policy]=dict(parameters=sum(p.numel() for p in model.parameters()),best_step=beststep,validation_loss=best,metrics=metrics,training_trace=logs)
  # Output: save forecasts and metrics for offline replay.
  np.savez(a.out/(policy+'_predictions.npz'),samples=samples,truth=truth,cv=cv,history=data['test'][:,:12]);(a.out/'results.json').write_text(json.dumps(report,indent=2)+'\n');print(policy,metrics,flush=True)
 report['complete']=True;report['elapsed_seconds']=time.time()-start;(a.out/'results.json').write_text(json.dumps(report,indent=2)+'\n')
if __name__=='__main__':main()
