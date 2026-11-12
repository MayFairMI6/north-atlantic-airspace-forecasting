"""Cost-free frame-gate diagnostics on development clips, not answer accuracy."""
import json,time,collections
from pathlib import Path
import cv2
from optical_frame_selector import OpticalFrameSelector,FlowConfig
ROOT=Path(__file__).resolve().parents[1];out=ROOT/'outputs/dataset_v2/video_memory_v5';reports=[]
for name in ['taoyuan','toronto']:
 timeline=json.loads((ROOT/f'outputs/dataset_v2/major_airport_v3/{name}_timeline.json').read_text())['frames']
 selectors=[OpticalFrameSelector(FlowConfig(threshold=t)) for t in [.003,.01,.03,.1]];runs=[[] for s in selectors];start=time.perf_counter()
 for frame in timeline:
  rgb=cv2.cvtColor(cv2.imread(str(ROOT/frame['file'])),cv2.COLOR_BGR2RGB)
  for selector,rows in zip(selectors,runs):rows.append(dict(frame_id=frame['frame_id'],**selector.observe(rgb,frame['seconds'])))
 for selector,rows in zip(selectors,runs):
  selected=[r for r in rows if r['selected']];gaps=[b['seconds']-a['seconds'] for a,b in zip(selected,selected[1:])]
  reports.append(dict(source=name,threshold=selector.config.threshold,input_frames=len(rows),selected_frames=len(selected),reason_counts=dict(collections.Counter(r['reason'] for r in rows)),max_selected_gap_seconds=max(gaps,default=0),trace=rows))
 print(name,len(timeline),'processed',round(time.perf_counter()-start,2),'seconds',flush=True)
(out/'optical_selection_diagnostic.json').write_text(json.dumps(dict(status='development_diagnostic_only',units='fraction of resized image diagonal per second',candidate_sampling_hz=1,cap='four selected frames per ten-second chunk',accuracy_measured=False,training_started=False,new_paid_calls=0,reports=reports),indent=2)+'\n')
for r in reports:print({k:v for k,v in r.items() if k!='trace'})
