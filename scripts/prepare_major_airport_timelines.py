"""Prepare causal, source-timestamped 1 Hz streams; no labels or model calls."""
import hashlib
import json
import re
import subprocess
from pathlib import Path
import imageio_ffmpeg

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data/private/major_airport_v3'
OUT = ROOT / 'outputs/dataset_v2/major_airport_v3'

def main():
    ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
    result = []
    for name in ('taoyuan', 'toronto'):
        source = json.loads((OUT / f'{name}_source.json').read_text())
        folder = DATA / f'{name}_stream'
        folder.mkdir(exist_ok=True)
        video = DATA / f'{name}.webm'
        if hashlib.sha1(video.read_bytes()).hexdigest() != source['source_sha1']:
            raise ValueError('Source identity changed')
        # select preserves source timestamps, unlike fps which invents a regular time base.
        proc = subprocess.run([ffmpeg, '-hide_banner', '-i', str(video), '-an',
            '-vf', r"select='isnan(prev_selected_t)+gte(t-prev_selected_t,1)',showinfo",
            '-fps_mode', 'vfr', '-q:v', '3', '-y', str(folder / '%05d.jpg')],
            capture_output=True, text=True, check=True)
        times = re.findall(r' n:\s*(\d+)\s+pts:\s*(-?\d+)\s+pts_time:([\d.]+)', proc.stderr)
        records = []
        for idx, pts, seconds in times:
            path = folder / f'{int(idx)+1:05d}.jpg'
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            records.append(dict(frame_id='img_'+digest[:16], file=str(path.relative_to(ROOT)),
                seconds=float(seconds), pts=int(pts), sha256=digest))
        if not records or any(a['seconds'] >= b['seconds'] for a,b in zip(records, records[1:])):
            raise ValueError('Invalid causal timeline')
        item = dict(source=name, source_group=source['source_sha1'], split='development_only',
            sampling='First decoded frame and first subsequent frame at least 1 second after previous selected frame',
            frames=records, continuous_event_verified=False,
            scope='Complete sampled input stream. Sampling is not full-frame video ingestion; no reference labels or future questions in records.')
        (OUT / f'{name}_timeline.json').write_text(json.dumps(item, indent=2)+'\n')
        result.append(dict(source=name, frames=len(records), start=records[0]['seconds'], end=records[-1]['seconds']))
        print(json.dumps(result[-1]), flush=True)
    (OUT / 'timeline_preparation.json').write_text(json.dumps(result, indent=2)+'\n')

if __name__ == '__main__':
    main()
