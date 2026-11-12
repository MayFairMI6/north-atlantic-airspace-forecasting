"""Probe acquired videos and create sparse review sheets; not continuity approval."""
import json,subprocess,re,hashlib
from pathlib import Path
import imageio_ffmpeg
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[1];out=ROOT/'outputs/dataset_v2/video_memory_v5';data=ROOT/'data/private/video_memory_v5';ff=imageio_ffmpeg.get_ffmpeg_exe()
rows=json.loads((out/'acquisition_manifest.json').read_text())
for r in rows:
 if r['acquisition'] not in ['original_checksum_verified','official_commons_transcode']:continue
 p=ROOT/r['file'];run=subprocess.run([ff,'-i',str(p)],capture_output=True,text=True);m=re.search(r'Duration: (\d+):(\d+):([\d.]+)',run.stderr)
 if not m:continue
 duration=int(m[1])*3600+int(m[2])*60+float(m[3]);r['duration_seconds']=duration
 times=[round(duration*f,2) for f in [.03,.2,.4,.6,.8,.95]];sheet=Image.new('RGB',(960,780),'white');draw=ImageDraw.Draw(sheet)
 for j,t in enumerate(times):
  f=data/f'{r["pageid"]}_{j}.jpg'
  if not f.exists():subprocess.run([ff,'-v','error','-ss',str(t),'-i',str(p),'-frames:v','1','-vf','scale=480:-2','-y',str(f)],check=True)
  im=Image.open(f);im.thumbnail((470,230));x=j%2*480;y=j//2*260;sheet.paste(im,(x,y+25));draw.text((x+5,y+5),str(t)+'s',fill='black')
 sheet.save(data/f'{r["pageid"]}_review.jpg');r['sparse_review_times']=times;r['review_sheet']=str((data/f'{r["pageid"]}_review.jpg').relative_to(ROOT));r['continuity_verified']=False
 print(r['pageid'],duration,flush=True)
(out/'probed_sources.json').write_text(json.dumps(rows,indent=2)+'\n')
