import subprocess,re,json
from pathlib import Path
import imageio_ffmpeg
r=Path(__file__).resolve().parents[1]; ff=imageio_ffmpeg.get_ffmpeg_exe();o=r/'outputs/dataset_v2/major_airport_v3'
for name in ['taoyuan','toronto']:
 p=o/(name+'_source.json'); d=json.loads(p.read_text());v=r/'data/private/major_airport_v3'/(name+'.webm')
 for f in d['frames']:
  q=subprocess.run([ff,'-hide_banner','-copyts','-ss',str(f['requested_seconds']),'-i',str(v),'-vf','showinfo','-frames:v','1','-f','null','-'],capture_output=True,text=True,check=True)
  m=re.search(r' n:\s*0\s+pts:\s*(-?\d+)\s+pts_time:([\d.]+)',q.stderr)
  if not m:raise ValueError(q.stderr[-1000:])
  f['decoded_seconds']=float(m.group(2));f['decoded_pts']=int(m.group(1))
 d['timestamps']='Source timestamps verified with FFmpeg copyts/showinfo; saved JPEGs extracted using same seek positions'
 d['visual_review']='12 timestamped sampled views inspected by assistant; not independent human review or complete continuity audit'
 d['status']='accepted_for_question_authoring; continuity not fully verified'
 p.write_text(json.dumps(d,indent=2)+'\n')
 print(name+' exact timestamps verified',flush=True)
