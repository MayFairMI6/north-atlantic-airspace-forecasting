"""Generate optical-flow-assisted cockpit-point annotation candidates for visual review."""
import cv2,json,numpy as np
from pathlib import Path
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/visual_forecast_pilot'
seeds={'taoyuan':[330,208],'dubai':[414,168],'toronto':[448,209],'heathrow':[331,155]}
def main():
 clips=json.loads((OUT/'sources.json').read_text());labels=[]
 for c in clips:
  point=np.array(seeds[c['name']],dtype=np.float32);prev=None;row=[];quality=[]
  sheet=Image.new('RGB',(1920,540),'white');draw=ImageDraw.Draw(sheet)
  for i,r in enumerate(c['frames']):
   image=cv2.imread(str(ROOT/r['file']));gray=cv2.cvtColor(image,cv2.COLOR_BGR2GRAY)
   if prev is not None:
    mask=np.zeros_like(prev);x,y=map(int,point);mask[max(0,y-15):y+16,max(0,x-24):x+25]=255
    p=cv2.goodFeaturesToTrack(prev,maxCorners=30,qualityLevel=.01,minDistance=3,mask=mask)
    assert p is not None and len(p)>=3
    q,st,err=cv2.calcOpticalFlowPyrLK(prev,gray,p,None,winSize=(31,31),maxLevel=3)
    back,st2,_=cv2.calcOpticalFlowPyrLK(gray,prev,q,None,winSize=(31,31),maxLevel=3)
    good=(st[:,0]>0)&(st2[:,0]>0)&(np.linalg.norm(back-p,axis=2)[:,0]<1.5)
    assert good.sum()>=3,(c['name'],i,int(good.sum()))
    delta=np.median((q-p)[good,0],axis=0);point=point+delta;quality.append({'index':i,'valid_features':int(good.sum()),'delta':delta.tolist()})
   row.append(point.tolist());prev=gray
   im=Image.fromarray(cv2.cvtColor(image,cv2.COLOR_BGR2RGB));dd=ImageDraw.Draw(im);x,y=point;dd.ellipse((x-6,y-6,x+6,y+6),outline='red',width=2);im=im.resize((240,135));X=i%8*240;Y=i//8*180;sheet.paste(im,(X,Y+20));draw.text((X+4,Y+3),f'{c["name"]} {i:02d} ({x:.0f},{y:.0f})',fill='black')
  sheet.save(OUT/f'{c["name"]}_label_review.jpg')
  labels.append(dict(name=c['name'],split=c['split'],points=row,point_definition='Approximate cockpit-region centre, not calibrated physical position',method='Manual first-frame seed; forward/backward-checked local pyramidal LK candidates; all sampled points require visual review',reviewed=False,tracking_quality=quality))
 (OUT/'annotation_candidates.json').write_text(json.dumps(labels,indent=2)+'\n');print([(r['name'],len(r['points'])) for r in labels])
if __name__=='__main__':main()
