"""Download only raw video ZIP members; extract reviewed-source candidate frames.

No provider calls, tuning, annotation overlays, or pickle deserialization.
Selection must be frozen in source_selection.json before this script runs.
"""
import concurrent.futures
import hashlib
import json
import math
import os
import re
from pathlib import Path
import struct
import subprocess
import urllib.request
import zlib

import imageio_ffmpeg
from screen_tartan_sources import BASE, fetch

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'outputs/dataset_v2'
PRIVATE = ROOT/'data/private/dataset_v2'

def download_video(video, item):
    cache=Path(os.environ.get('AIRCRAFT_VIDEO_CACHE',str(PRIVATE/'videos')))
    destination = cache/(video+'.mp4')
    destination.parent.mkdir(parents=True, exist_ok=True)
    checksum = destination.with_suffix('.sha256')
    if destination.exists() and checksum.exists():
        return destination, checksum.read_text().strip()
    url = BASE+video+'.zip'
    offset = item['offset']
    header = struct.unpack('<4s5H3L2H', fetch(url, offset, offset+29))
    if header[0] != b'PK\x03\x04' or item['method'] not in (0, 8):
        raise ValueError('Unsupported video ZIP member')
    start = offset+30+header[-2]+header[-1]
    digest, crc, size, received = hashlib.sha256(), 0, 0, 0
    decompressor = zlib.decompressobj(-15) if item['method'] == 8 else None
    partial = destination.with_suffix('.mp4.part')
    ranges=[(offset,min(offset+(8<<20)-1,start+item['compressed']-1)) for offset in range(start,start+item['compressed'],8<<20)]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as workers, partial.open('wb') as output:
        # Bounded batches preserve deflate order without buffering whole videos.
        for batch in range(0,len(ranges),4):
            chunks=workers.map(lambda bounds:fetch(url,*bounds),ranges[batch:batch+4])
            for compressed in chunks:
                received += len(compressed)
                chunk = decompressor.decompress(compressed) if decompressor else compressed
                size += len(chunk)
                if size > item['size']:
                    raise ValueError('Decompressed member exceeds expected size')
                output.write(chunk); digest.update(chunk); crc = zlib.crc32(chunk, crc)
        if decompressor and not decompressor.eof:
            raise ValueError('Truncated compressed video')
    if received != item['compressed'] or size != item['size'] or crc != item['crc']:
        raise ValueError('Video integrity mismatch')
    partial.replace(destination)
    checksum.write_text(digest.hexdigest()+'\n')
    return destination, digest.hexdigest()

def prepare(source):
    print('Starting '+source['video'],flush=True)
    try:
        video, sha = download_video(source['video'], source['video_member'])
        ffmpeg = imageio_ffmpeg.get_ffmpeg_exe()
        metadata = subprocess.run([ffmpeg, '-hide_banner', '-i', str(video)], capture_output=True, text=True)
        shape = re.search(r'Video:.*?\b(\d{3,5})x(\d{3,5})\b', metadata.stderr)
        if not shape or not re.search(r'\b24 fps\b', metadata.stderr):
            raise ValueError('Expected dimensions and 24 fps not verified')
        original_size = list(map(int, shape.groups()))
        duration_match=re.search(r'Duration: (\d+):(\d+):(\d+\.\d+)',metadata.stderr)
        if not duration_match:
            raise ValueError('Video duration not verified')
        hours,minutes,seconds=map(float,duration_match.groups())
        duration=hours*3600+minutes*60+seconds
        frames = []
        for episode in source['episodes']:
            initial=(episode['label_frames'][0]-2)/24
            last_safe=math.floor((duration-.25)*24)+2
            numbers=episode['label_frames']+[min(last_safe,math.floor((initial+delay)*24)+2) for delay in (35,65)]
            if numbers[-2]<numbers[3] or numbers[-1]<numbers[-2]:
                raise ValueError('Later context would precede selected evidence')
            for index, number in enumerate(numbers, 1):
                fid = episode['id']+f'_f{index:02d}'
                path = PRIVATE/'frames'/(fid+'.jpg')
                path.parent.mkdir(parents=True, exist_ok=True)
                # Upstream loader starts frame labels at 2 for timestamp zero, 24 fps.
                # Preserve the full native frame. Model resolution is a later
                # fidelity/cost gate, not a reason to discard visual information.
                subprocess.run([ffmpeg, '-v', 'error', '-ss', str((number-2)/24),
                    '-threads', '1', '-i', str(video), '-frames:v', '1', '-threads', '1',
                    '-q:v', '2', '-y', str(path)], check=True, capture_output=True)
                frames.append(dict(id=fid, episode=episode['id'], label_frame=number,
                    seconds=(number-2)/24, file=str(path.relative_to(ROOT)),
                    role='target_view' if index<=4 else 'later_context',
                    sha256=hashlib.sha256(path.read_bytes()).hexdigest()))
        result = dict(video=source['video'], split=source['split'], status='extracted_needs_review',
            video_sha256=sha, frames=frames, model_input_width=original_size[0],
            original_size=original_size,
            duration_seconds=duration,
            visual_review_complete=False, ground_truth_crop=False)
        if os.environ.get('AIRCRAFT_VIDEO_CACHE'):
            # Job-local raw cache is disposable after verified frames are saved.
            video.unlink()
            video.with_suffix('.sha256').unlink()
    except Exception as error:
        result = dict(video=source['video'], status='failed', error=str(error))
        print(source['video']+' failed: '+str(error),flush=True)
        if os.environ.get('AIRCRAFT_VIDEO_CACHE'):
            partial=Path(os.environ['AIRCRAFT_VIDEO_CACHE'])/(source['video']+'.mp4.part')
            partial.unlink(missing_ok=True)
    path = OUT/'preprocessing'/f'{source["video"]}.json'
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(result, indent=2)+'\n')
    print(source['video'], result['status'], flush=True)
    return result

def main():
    selection = json.loads((OUT/'source_selection.json').read_text())
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        results = list(pool.map(prepare, selection['sources']))
    (OUT/'preprocessing_report.json').write_text(json.dumps(results, indent=2)+'\n')

if __name__ == '__main__':
    main()
