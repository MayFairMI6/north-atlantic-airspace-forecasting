import urllib.request,urllib.parse,json,hashlib,subprocess
from pathlib import Path
import imageio_ffmpeg
from PIL import Image,ImageDraw
root=Path(__file__).resolve().parents[1]; dest=root/'data/private/major_airport_v3'; out=root/'outputs/dataset_v2/major_airport_v3'
items=[('taoyuan','Plane Spotting Nippon Cargo Boeing 747-8 Runway at RCTP with ATC 桃園機場起降.webm','small Jia','CC BY 3.0',[5,20,40,60,90,120,150,180,210,240,270,295]),('toronto','A380 Taking off from YYZ.webm','LeoTor','CC BY 4.0',[1,4,7,10,13,16,19,22,25,28,31,33])]
ff=imageio_ffmpeg.get_ffmpeg_exe()
for name,title,author,license,times in items:
 url='https://commons.wikimedia.org/w/api.php?'+urllib.parse.urlencode(dict(action='query',format='json',prop='imageinfo',iiprop='url|size|sha1|extmetadata',titles='File:'+title))
 req=urllib.request.Request(url,headers={'User-Agent':'AirportResearchDatasetReview/1.0'})
 meta=json.load(urllib.request.urlopen(req,timeout=60)); info=next(iter(meta['query']['pages'].values()))['imageinfo'][0]
 (out/(name+'_commons_metadata.json')).write_text(json.dumps(meta,indent=2))
 path=dest/(name+'.webm')
 if not path.exists():
  subprocess.run(['curl','--fail','--location','--retry','2','--user-agent','AirportResearchDatasetReview/1.0','--output',str(path),info['url']],check=True)
 assert path.stat().st_size==info['size']
 assert hashlib.sha1(path.read_bytes()).hexdigest()==info['sha1']
 records=[]; sheet=Image.new('RGB',(1200,768),'white'); draw=ImageDraw.Draw(sheet)
 for j,t in enumerate(times):
  p=dest/(name+'_'+str(t)+'.jpg')
  subprocess.run([ff,'-v','error','-ss',str(t),'-i',str(path),'-frames:v','1','-q:v','2','-y',str(p)],check=True)
  records.append(dict(file=str(p.relative_to(root)),requested_seconds=t,sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
  im=Image.open(p);im.thumbnail((400,225));x=(j%3)*400;y=(j//3)*192;im.thumbnail((400,168));sheet.paste(im,(x,y+24));draw.text((x+5,y+5),f'{name} {t}s',fill='black')
 sheet.save(dest/(name+'_review.jpg'))
 (out/(name+'_source.json')).write_text(json.dumps(dict(source=info['descriptionurl'],creator=author,license=license,source_sha1=info['sha1'],frames=records,status='pending_visual_review',split='unassigned_source_group',timestamps='Requested seek positions; exact decoded PTS pending before temporal benchmark'),indent=2))
 print(name+' downloaded, checksum verified, review sheet ready',flush=True)
