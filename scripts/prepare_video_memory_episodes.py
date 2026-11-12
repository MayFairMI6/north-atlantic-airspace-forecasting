"""Freeze source-group splits and extract timestamped streams for causal review."""
import json,subprocess,re,hashlib,concurrent.futures
from pathlib import Path
import imageio_ffmpeg
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/dataset_v2/video_memory_v5';DATA=ROOT/'data/private/video_memory_v5';FF=imageio_ffmpeg.get_ffmpeg_exe()
# Non-overlapping source windows, frozen before question annotation.
PLAN={25699378:('train',[(0,120),(120,180),(180,240),(240,300),(300,360),(360,420)]),25701181:('train',[(0,84)]),116865152:('train',[(0,78),(78,138),(138,198)]),123459856:('train',[(0,54)]),131862221:('train',[(0,60),(60,120)]),140098459:('train',[(0,60),(60,120)]),131971708:('train',[(0,66),(66,132)]),132167341:('train',[(0,54)]),91246422:('validation',[(0,84)]),97519607:('validation',[(0,54)]),100449803:('validation',[(0,30)]),182284362:('validation',[(0,72)]),50309240:('test',[(20,140),(140,224),(224,308),(308,392),(392,446)]),132250726:('test',[(0,42)])}
def prepare(source):
 pid=source['pageid'];folder=DATA/str(pid);folder.mkdir(exist_ok=True);manifest=OUT/f'{pid}_timeline.json';p=ROOT/source['file']
 if not manifest.exists():
  run=subprocess.run([FF,'-hide_banner','-i',str(p),'-an','-vf',"select='isnan(prev_selected_t)+gte(t-prev_selected_t,1)',scale='if(gte(iw,ih),448,-2)':'if(gte(iw,ih),-2,448)',showinfo",'-fps_mode','vfr','-q:v','2','-y',str(folder/'%05d.jpg')],capture_output=True,text=True,check=True)
  pts=re.findall(r' n:\s*(\d+)\s+pts:\s*(-?\d+)\s+pts_time:([\d.]+)',run.stderr);frames=[]
  for idx,stamp,t in pts:
   f=folder/f'{int(idx)+1:05d}.jpg';digest=hashlib.sha256(f.read_bytes()).hexdigest();frames.append(dict(frame_id='img_'+digest[:16],seconds=float(t),pts=int(stamp),file=str(f.relative_to(ROOT)),sha256=digest))
  # Native-frame histogram scene score is a screen, not proof of continuity.
  cut=subprocess.run([FF,'-hide_banner','-i',str(p),'-an','-vf',"scale=160:-2,select='gt(scene,0.35)',showinfo",'-f','null','-'],capture_output=True,text=True,check=True)
  cuts=[float(x) for x in re.findall(r'pts_time:([\d.]+)',cut.stderr)]
  manifest.write_text(json.dumps(dict(pageid=pid,source_sha1=source['sha1'],frames=frames,cut_screen_threshold=.35,cut_candidates=cuts,continuity='Pending visual review; automated screen cannot prove absence of cuts'),indent=2)+'\n')
 timeline=json.loads(manifest.read_text());print(pid,len(timeline['frames']),timeline['cut_candidates'],flush=True);return pid,timeline

def main():
 sources={s['pageid']:s for s in json.loads((OUT/'probed_sources.json').read_text())};episodes=[]
 for pid,(split,windows) in PLAN.items():
  for n,(start,end) in enumerate(windows):
   assert end<=sources[pid]['duration_seconds'];episodes.append(dict(id=f'video_{pid}_{n+1}',pageid=pid,split=split,source_group=sources[pid]['sha1'],creator=sources[pid]['creator'],start=start,end=end,chunk_seconds=(end-start)/6,turns=6))
 (OUT/'episode_split_freeze.json').write_text(json.dumps(dict(status='Before question authoring',episodes=episodes,counts={s:sum(x['split']==s for x in episodes) for s in ['train','validation','test']},excluded=[93989509]),indent=2)+'\n')
 with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:timelines=dict(ex.map(prepare,[sources[p] for p in PLAN]))
 for ep in episodes:
  frames=[f for f in timelines[ep['pageid']]['frames'] if ep['start']<=f['seconds']<ep['end']];ep['frames']=frames
  # Two evenly spaced views per chunk plus query evidence views before turns 1/2.
  requested=[ep['start']+(k+.5)*(ep['end']-ep['start'])/12 for k in range(12)]
  selected=[min(frames,key=lambda f:abs(f['seconds']-t)) for t in requested]
  sheet=Image.new('RGB',(1200,1040),'white');draw=ImageDraw.Draw(sheet)
  for j,f in enumerate(selected):
   im=Image.open(ROOT/f['file']);im.thumbnail((390,225));x=j%3*400;y=j//3*260;sheet.paste(im,(x,y+28));draw.text((x+5,y+5),f"{ep['id']} {f['seconds']:.2f}s",fill='black')
  sheet.save(DATA/(ep['id']+'_review.jpg'));ep['review_frames']=selected;ep['cut_candidates']=[t for t in timelines[ep['pageid']]['cut_candidates'] if ep['start']<t<ep['end']]
 (OUT/'episodes.review.json').write_text(json.dumps(episodes,indent=2)+'\n')
if __name__=='__main__':main()
