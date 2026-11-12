"""Extract small real-airport video streams for assistant-reviewed image-plane labels."""
import json,hashlib,cv2
from pathlib import Path
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/visual_forecast_pilot';DATA=ROOT/'data/private/visual_forecast';DATA.mkdir(exist_ok=True)
def main():
 configs=[('taoyuan','train',30,24),('dubai','train',0,16),('toronto','validation',0,24),('heathrow','test',3,24)]
 old={n:json.loads((ROOT/f'outputs/dataset_v2/major_airport_v3/{n}_source.json').read_text()) for n in ['taoyuan','toronto']}
 acq={r['pageid']:r for r in json.loads((ROOT/'tmp/visual_forecast/acquired.json').read_text())}
 clips=[]
 for name,split,start,count in configs:
  if name in old:
   s=old[name];path=ROOT/f'data/private/major_airport_v3/{name}.webm';meta=dict(source_page=s['source'],creator=s['creator'],license=s['license']);assert hashlib.sha1(path.read_bytes()).hexdigest()==s['source_sha1']
  else:
   r=acq[66097986 if name=='dubai' else 31621607];path=ROOT/r['file'];ii=r['source']['imageinfo'][0];e=ii['extmetadata'];meta=dict(source_page=ii['descriptionurl'],creator=e['Artist']['value'],license=e['LicenseShortName']['value'])
  cap=cv2.VideoCapture(str(path));fps=cap.get(5);W=int(cap.get(3));H=int(cap.get(4));rec=[]
  sheet=Image.new('RGB',(1920,540),'white');draw=ImageDraw.Draw(sheet)
  for i in range(count):
   index=round((start+i)*fps);cap.set(cv2.CAP_PROP_POS_FRAMES,index);ok,frame=cap.read();assert ok
   scale=min(640/W,360/H);w,h=round(W*scale),round(H*scale);im=Image.fromarray(cv2.cvtColor(frame,cv2.COLOR_BGR2RGB)).resize((w,h));canvas=Image.new('RGB',(640,360));canvas.paste(im,((640-w)//2,(360-h)//2));dest=DATA/f'{name}_{i:02d}.png';canvas.save(dest)
   rec.append(dict(index=i,source_frame=index,seconds=index/fps,file=str(dest.relative_to(ROOT)),sha256=hashlib.sha256(dest.read_bytes()).hexdigest()))
   thumb=canvas.resize((240,135));x=(i%8)*240;y=(i//8)*180;sheet.paste(thumb,(x,y+20));draw.text((x+5,y+3),f'{name} {i:02d} t={index/fps:.2f}',fill='black')
  sheet.save(OUT/f'{name}_unlabelled.jpg')
  clips.append(dict(name=name,split=split,source_file=str(path.relative_to(ROOT)),source_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),source_group=hashlib.sha1(path.read_bytes()).hexdigest(),fps=fps,source_dimensions=[W,H],frames=rec,**meta))
 (OUT/'sources.json').write_text(json.dumps(clips,indent=2)+'\n');print([(c['name'],len(c['frames'])) for c in clips])
if __name__=='__main__':main()
