"""Recompute headline metrics from saved predictions and render a diagnostic figure."""
import json,hashlib
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/forecast_pilot';RUN=OUT/'run_584141'
r=json.loads((RUN/'results.json').read_text());assert r['complete'];metrics=[]
for policy in ['uniform','recent','event']:
 a=np.load(RUN/(policy+'_predictions.npz'));e=np.linalg.norm(a['samples'].mean(1)-a['truth'],axis=-1);cv=np.linalg.norm(a['cv']-a['truth'],axis=-1);m=r['policies'][policy]['metrics']['all'];assert np.isclose(e.mean(),m['flow_mean_ADE']);assert np.isclose(cv.mean(),m['cv_ADE']);metrics.append(e.mean())
a=np.load(RUN/'uniform_predictions.npz');e=np.linalg.norm(a['samples'].mean(1)-a['truth'],axis=-1).mean(1);cv=np.linalg.norm(a['cv']-a['truth'],axis=-1).mean(1)
chosen=[int(np.random.default_rng(17).integers(len(e))),int(np.argmax(e-cv))];fig,ax=plt.subplots(1,3,figsize=(14,4.3));vals=[cv.mean()]+metrics
ax[0].bar(['Constant\nvelocity','Flow\nuniform','Flow\nrecent','Flow\nchange'],vals,color=['#333333','#3c78a8','#43956a','#bc7042']);ax[0].set_ylabel('Mean trajectory ADE (metres; lower is better)');ax[0].set_title('JFK pilot: 667 test windows')
for i,v in enumerate(vals):ax[0].text(i,v+.3,f'{v:.2f}',ha='center')
ax[0].set_ylim(0,max(vals)*1.2)
for panel,idx,title in zip(ax[1:],chosen,['Seeded example','Largest flow-minus-CV error']):
 panel.plot(*a['history'][idx].T,'k.-',label='Observed history')
 for sample in a['samples'][idx]:panel.plot(*np.vstack([np.zeros(2),sample]).T,color='#78a6c8',alpha=.2)
 panel.plot(*np.vstack([np.zeros(2),a['truth'][idx]]).T,'g.-',label='Observed future');panel.plot(*np.vstack([np.zeros(2),a['cv'][idx]]).T,'--',color='#444',label='Constant velocity');panel.plot(*np.vstack([np.zeros(2),a['samples'][idx].mean(0)]).T,color='#bc7042',label='Flow mean');panel.set_title(f'{title}: window {idx}');panel.set_xlabel('Relative x (m)');panel.set_ylabel('Relative y (m)');panel.axis('equal')
ax[1].legend(fontsize=8);fig.suptitle('Single-seed feasibility experiment; not a calibrated or operational system',fontsize=12);fig.tight_layout();fig.savefig(OUT/'pilot_results.png',dpi=170);fig.savefig(OUT/'pilot_results.svg');plt.close(fig)
(OUT/'metric_verification.json').write_text(json.dumps(dict(passed=True,examples=chosen,selection=['seed17 random','maximum flow mean ADE minus CV ADE'],all_headline_metrics_recomputed=True),indent=2)+'\n')
