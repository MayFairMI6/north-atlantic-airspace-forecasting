"""Audit saved visual-pilot predictions and make a reproducible report figure."""
import hashlib,json,re,html
from pathlib import Path
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from visual_forecast_pilot import windows
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/visual_forecast_pilot';RUN=OUT/'run_584634'
def main():
 r=json.loads((RUN/'results.json').read_text());assert r['complete'];assert r['labels_sha256']==hashlib.sha256((OUT/'labels.json').read_bytes()).hexdigest();assert r['protocol_sha256']==hashlib.sha256((OUT/'protocol.json').read_bytes()).hexdigest()
 clips=json.loads((OUT/'sources.json').read_text());labels={c['name']:c for c in json.loads((OUT/'labels.json').read_text())};features=dict(np.load(RUN/'frozen_features.npz'));checks=[];vals=[]
 for policy,item in r['policies'].items():
  p=np.load(RUN/(policy+'_predictions.npz'));rows=windows(clips,labels,features,'test',policy);assert p['samples'].shape==(14,20,3,2) and np.isfinite(p['samples']).all();assert np.allclose(p['truth'],[z['truth'] for z in rows]);assert np.allclose(p['cv'],[z['cv'] for z in rows]);assert np.array_equal(p['retained'],[z['retained'] for z in rows])
  error=np.linalg.norm(p['samples'].astype(float).mean(1)-p['truth'],axis=-1);b=np.linalg.norm(p['cv']-p['truth'],axis=-1);minimum=np.linalg.norm(p['samples']-p['truth'][:,None],axis=-1).mean(2).min(1).mean();metrics=dict(mean_ADE_px=error.mean(),mean_FDE_px=error[:,-1].mean(),cv_ADE_px=b.mean(),cv_FDE_px=b[:,-1].mean(),minADE20_px=minimum)
  assert all(np.isclose(v,item['metrics'][k]) for k,v in metrics.items());checks.append({'policy':policy,'all_metrics_verified':True,'saved_inputs_match_frozen_test':True});vals.append(float(error.mean()))
 p=np.load(RUN/'spaced_predictions.npz');idx=6;fig,ax=plt.subplots(1,2,figsize=(11,4.5));ax[0].bar(['CV','CFM\nnumeric','CFM\nspaced','CFM\nrecent','CFM\nchange'],[float(b.mean())]+vals,color=['#374151','#6c7790','#367ba7','#4f9675','#b77749']);ax[0].set_ylabel('Mean forecast ADE (pixels at 640×360; lower is better)');ax[0].set_title('14 overlapping Heathrow development-evaluation windows')
 for i,v in enumerate([float(b.mean())]+vals):ax[0].text(i,v+.15,f'{v:.2f}',ha='center')
 ax[0].set_ylim(0,13)
 ax[1].plot(*p['history'][idx].T,'k.-',label='Observed reference points')
 for s in p['samples'][idx]:ax[1].plot(*s.T,color='#7aa6c2',alpha=.18)
 ax[1].plot(*p['truth'][idx].T,'g.-',label='Approximate reference future');ax[1].plot(*p['cv'][idx].T,'x--',color='#374151',label='CV');ax[1].plot(*p['samples'][idx].mean(0).T,'o-',color='#b77749',label='Spaced visual mean');ax[1].invert_yaxis();ax[1].set_xlabel('Image x (pixels)');ax[1].set_ylabel('Image y (pixels)');ax[1].set_title('Fixed example: window 6');ax[1].legend(fontsize=8)
 fig.suptitle('Feasibility only: four clips, approximate LK-assisted labels, camera motion confounded');fig.tight_layout();fig.savefig(OUT/'results.png',dpi=170);fig.savefig(OUT/'results.svg');plt.close(fig)
 (OUT/'metric_verification.json').write_text(json.dumps({'passed':True,'checks':checks,'example_index':idx,'script_sha256':hashlib.sha256((ROOT/'scripts/visual_forecast_pilot.py').read_bytes()).hexdigest()},indent=2)+'\n')
 credits=['# Source credits and reuse terms\n','All source clips depict real major international airports. These sampled streams are development material; this pilot does not supply calibrated ground tracks. Source-derived review images/frames retain the applicable source terms and attribution. Raw media stay in private data storage.\n']
 for c in clips:
  artist=html.unescape(re.sub('<[^>]+>','',c['creator']));credits.append(f"- **{c['name']}**: {artist}; {c['license']}. [Source]({c['source_page']}). SHA-256: `{c['source_sha256']}`. Sampled {len(c['frames'])} frames beginning at {c['frames'][0]['seconds']:.2f}s.\n")
 (OUT/'CREDITS.md').write_text('\n'.join(credits))
 print(json.dumps({'verified':True,'policies':checks},indent=2))
if __name__=='__main__':main()
