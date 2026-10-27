"""CPU-only source integrity and sparse visual sampling; no event labels inferred."""
import argparse
import hashlib
import json
from pathlib import Path
import urllib.request

p=argparse.ArgumentParser()
p.add_argument('--manifest',type=Path,required=True)
p.add_argument('--data',type=Path,required=True)
p.add_argument('--output',type=Path,required=True)
args=p.parse_args()
import av
from PIL import Image,ImageDraw
args.data.mkdir(parents=True,exist_ok=True)
args.output.mkdir(parents=True,exist_ok=True)
results=[]
for item in json.loads(args.manifest.read_text()):
    result=dict(item)
    try:
        dest=args.data/(item['airport']+'.webm')
        if not dest.exists():
            req=urllib.request.Request(item['url'],headers={'User-Agent':'ResearchDatasetAudit/1.0'})
            part=dest.with_suffix('.part')
            with urllib.request.urlopen(req,timeout=90) as response,part.open('wb') as f:
                while True:
                    chunk=response.read(1024*1024)
                    if not chunk:break
                    f.write(chunk)
            part.rename(dest)
        sha=hashlib.sha1()
        with dest.open('rb') as f:
            for chunk in iter(lambda:f.read(1024*1024),b''):sha.update(chunk)
        assert dest.stat().st_size==item['expected_size'],'Size mismatch'
        assert sha.hexdigest()==item['expected_sha1'],'SHA1 mismatch'
        frames=[]
        with av.open(str(dest)) as container:
            stream=container.streams.video[0]
            duration=float(stream.duration*stream.time_base) if stream.duration else container.duration/av.time_base
            result.update(duration_seconds=duration,width=stream.width,height=stream.height,integrity='size and SHA1 verified')
            sheet=Image.new('RGB',(1440,1040),'white');draw=ImageDraw.Draw(sheet)
            for index,fraction in enumerate([.05,.18,.31,.44,.57,.70,.83,.95]):
                target=duration*fraction
                container.seek(int(target*av.time_base),backward=True,any_frame=False)
                selected=None
                for frame in container.decode(video=0):
                    if frame.time is not None and frame.time>=target:
                        selected=frame;break
                if selected is None:raise RuntimeError('No frame after requested timestamp')
                image=selected.to_image().convert('RGB');image.thumbnail((960,960))
                name=f"{item['airport']}_{index:02d}.jpg"
                image.save(args.data/name)
                thumb=image.copy();thumb.thumbnail((355,460))
                x=index%4*360;y=index//4*520
                sheet.paste(thumb,(x,y+30));draw.text((x+4,y+4),f"{item['airport']} {selected.time:.2f}s",fill='black')
                frames.append({'file':name,'requested_seconds':target,'actual_seconds':selected.time})
            sheet.save(args.output/(item['airport']+'_sheet.jpg'))
        result.update(status='downloaded and sampled; event labels pending',samples=frames)
    except Exception as exc:
        result.update(status='audit failed',error=f'{type(exc).__name__}: {exc}')
    results.append(result)
    (args.output/'sample_audit.json').write_text(json.dumps(results,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ['samples','artist_html','description_html']}),flush=True)
