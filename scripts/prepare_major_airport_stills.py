"""Acquire preselected real Commons images; freeze airport-level partitions before QA."""
import hashlib,html,json,re,subprocess,time
from pathlib import Path
from PIL import Image,ImageDraw
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/dataset_v2/major_airport_v4';DATA=ROOT/'data/private/major_airport_v4';DATA.mkdir(exist_ok=True)
SELECTION={
'heathrow':('train',[152009225,155257561,54802098,13204289,81932482,53863,81897383,81900681,431911,50342114]),
'sydney':('train',[178753776,147621009,147619000,147618535,95817981,94876728,95659403,77196187,95823301,95823306]),
'haneda':('train',[182548861,58065958,58067108,58065953,58067187,58067185,47856663]),
'schiphol':('train',[52734531,52711566,52719551,52734484,52711517,52719517,52719496]),
'changi':('validation',[63805070,30098828,161904516,2191930]),
'hongkong':('validation',[27710722,72655281,72560341,29380923]),
'jfk':('test',[79752736,85612354,79752735,93001535,79819655,79819656]),
'cdg':('test',[7937860,45560838,192971153,124648275,192907054,193032198])}
def plain(s):return html.unescape(re.sub('<[^>]*>','',s)).strip()
manifest=[]
for airport,(split,ids) in SELECTION.items():
 pages=json.loads((OUT/(airport+'_search.json')).read_text())['query']['pages']
 for pid in ids:
  row=pages[str(pid)];ii=row['imageinfo'][0];meta=ii['extmetadata'];license=meta.get('LicenseShortName',{}).get('value','')
  if not (license.startswith('CC BY') or license in ['CC0','Public domain']):raise ValueError(license)
  path=DATA/(str(pid)+'.jpg')
  acquisition='original' if path.exists() and hashlib.sha1(path.read_bytes()).hexdigest()==ii['sha1'] else 'commons_900px_full_frame_transcode'
  if not path.exists():
   tmp=path.with_suffix('.part')
   result=subprocess.run(['curl','--silent','--show-error','--fail','--location','--user-agent','AirportResearchDatasetReview/1.0','--output',str(tmp),ii['thumburl'].split('?')[0]],capture_output=True,text=True)
   if result.returncode:raise RuntimeError(result.stderr)
   with Image.open(tmp) as im: im.verify()
   tmp.replace(path)
   time.sleep(1)
  with Image.open(path) as im: size=list(im.size)
  artist=plain(meta.get('Artist',{}).get('value',''))
  manifest.append(dict(pageid=pid,airport=airport,split=split,source_group=str(pid),source_page=ii['descriptionurl'],title=row['title'],creator=artist,license=license,license_url=meta.get('LicenseUrl',{}).get('value',''),description=plain(meta.get('ImageDescription',{}).get('value','')),date=plain(meta.get('DateTimeOriginal',{}).get('value','')),source_sha1=ii['sha1'],sha256=hashlib.sha256(path.read_bytes()).hexdigest(),file=str(path.relative_to(ROOT)),size=size,acquisition=acquisition,acquisition_url=ii['url'] if acquisition=='original' else ii['thumburl'],visual_review=False))
 print(airport,len(ids),'verified',flush=True)
 for offset in range(0,len(ids),4):
  sheet=Image.new('RGB',(1100,740),'white');draw=ImageDraw.Draw(sheet)
  for j,pid in enumerate(ids[offset:offset+4]):
   with Image.open(DATA/(str(pid)+'.jpg')) as im:
    im=im.convert('RGB');im.thumbnail((540,335));x=(j%2)*550;y=(j//2)*370;sheet.paste(im,(x,y+25));draw.text((x+5,y+5),f'{airport} {pid}',fill='black')
  sheet.save(DATA/(airport+'_review_'+str(offset//4+1)+'.jpg'))
(OUT/'source_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
(OUT/'split_freeze.json').write_text(json.dumps(dict(method='Airports assigned before question authoring; whole source and photographer overlap audited before release.',selection=SELECTION,source_count=len(manifest)),indent=2)+'\n')
print('Total',len(manifest),flush=True)
