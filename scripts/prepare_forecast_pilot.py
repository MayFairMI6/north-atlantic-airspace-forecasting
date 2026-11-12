"""Download a pinned, day-separated JFK pilot; no results-based source selection."""
import json,urllib.request,hashlib,datetime,csv,collections
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'outputs/forecast_pilot';DATA=ROOT/'data/private/forecast_pilot';DATA.mkdir(parents=True,exist_ok=True)
def main():
 info=json.load(urllib.request.urlopen('https://huggingface.co/api/datasets/AmeliaCMU/Amelia-10'));rev=info['sha'];files=json.loads((OUT/'jfk_remote_files.json').read_text());selected=[]
 for date,split in [('2023-04-02','train'),('2023-04-09','train'),('2023-04-16','validation'),('2023-04-23','test')]:
  epoch=int(datetime.datetime.fromisoformat(date+'T16:00:00+00:00').timestamp());f=min(files,key=lambda x:abs(int(Path(x['path']).stem.split('_')[-1])-epoch));assert abs(int(Path(f['path']).stem.split('_')[-1])-epoch)<3600
  url='https://huggingface.co/datasets/AmeliaCMU/Amelia-10/resolve/'+rev+'/'+f['path'];dest=DATA/Path(f['path']).name
  if not dest.exists():urllib.request.urlretrieve(url,dest)
  sha=hashlib.sha256(dest.read_bytes()).hexdigest();assert sha==f['lfs']['oid'];selected.append(dict(split=split,date=date,file=str(dest.relative_to(ROOT)),sha256=sha,url=url))
  print(split,dest.name,dest.stat().st_size,flush=True)
 (OUT/'source_manifest.json').write_text(json.dumps(dict(dataset='AmeliaCMU/Amelia-10',revision=rev,license='Dataset card BSD-2-Clause; research use only',selection='Four preselected days at16:00 UTC; chronological day split; JFK',files=selected),indent=2)+'\n')
if __name__=='__main__':main()
