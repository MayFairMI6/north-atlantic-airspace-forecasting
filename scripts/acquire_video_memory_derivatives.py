"""Acquire official Commons playback transcodes, retaining original-file provenance."""
import json,subprocess,hashlib
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1];out=ROOT/'outputs/dataset_v2/video_memory_v5';data=ROOT/'data/private/video_memory_v5'
meta=json.loads((out/'additional_video_derivatives.json').read_text());rows=json.loads((out/'acquisition_manifest.json').read_text());by={r['pageid']:r for r in rows}
for p in meta['query']['pages']:
 r=by[p['pageid']]
 if r['acquisition']=='original_checksum_verified':continue
 derivatives=p['videoinfo'][0].get('derivatives',[])
 choices=[x for x in derivatives if x.get('transcodekey') in ['720p.vp9.webm','480p.vp9.webm','360p.vp9.webm']]
 if not choices:continue
 choices.sort(key=lambda x:-int(x['transcodekey'].split('p')[0]));d=choices[0];path=data/(str(p['pageid'])+'_playback.webm');tmp=path.with_suffix('.part')
 run=subprocess.run(['curl','-fLsS','--max-time','120','-A','AirportResearchDatasetReview/1.0','-o',str(tmp),d['src']],capture_output=True,text=True)
 if run.returncode:print(p['pageid'],run.stderr,flush=True);continue
 tmp.replace(path);r.update(acquisition='official_commons_transcode',file=str(path.relative_to(ROOT)),download_url=d['src'],transcode=d['transcodekey'],download_sha256=hashlib.sha256(path.read_bytes()).hexdigest());r.pop('error',None)
 (out/'acquisition_manifest.json').write_text(json.dumps(rows,indent=2)+'\n');print(p['pageid'],d['transcodekey'],path.stat().st_size,flush=True)
