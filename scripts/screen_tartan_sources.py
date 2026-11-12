"""Read public ZIP directories and label members without downloading videos.

This is source screening, not annotation approval or dataset generation.
Never loads pickle files or executes downloaded source code.
"""
import argparse
import concurrent.futures
import csv
import io
import json
from pathlib import Path
import shlex
import struct
import urllib.request
import zipfile
import zlib

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'outputs/dataset_v2/source_review'
BASE = 'https://airlab-cloud.andrew.cmu.edu:8080/swift/v1/AUTH_ac8533a83cff4d48bc8c608ad222d330/tartanaviation-vision/'

def fetch(url, start, end):
    request = urllib.request.Request(url, headers={'Range': f'bytes={start}-{end}'})
    with urllib.request.urlopen(request, timeout=30) as response:
        if response.status != 206:
            raise ValueError('Server must honor bounded range request')
        data = response.read(end-start+2)
    if len(data) != end-start+1:
        raise ValueError('Unexpected range size')
    return data

def directory(name, size):
    url = BASE + name
    tail = fetch(url, max(0, size-65536), size-1)
    position = tail.rfind(b'PK\x05\x06')
    if position < 0:
        raise ValueError('No ZIP end record')
    end = struct.unpack_from('<4s4H2LH', tail, position)
    count, length, offset = end[4:7]
    if offset == 0xffffffff or length == 0xffffffff or count == 0xffff:
        locator = position-20
        if locator < 0 or tail[locator:locator+4] != b'PK\x06\x07':
            raise ValueError('ZIP64 locator missing')
        _, disk, record_offset, disks = struct.unpack_from('<4sLQL', tail, locator)
        if disk or disks != 1:
            raise ValueError('Multi-disk ZIP not supported')
        record = fetch(url, record_offset, record_offset+55)
        values = struct.unpack('<4sQ2H2L4Q', record)
        if values[0] != b'PK\x06\x06':
            raise ValueError('ZIP64 record missing')
        count, length, offset = values[-3:]
    if length > 2_000_000:
        raise ValueError('Large directory requires separate review')
    raw = fetch(url, offset, offset+length-1)
    members, position = [], 0
    while position < len(raw):
        value = struct.unpack_from('<4s6H3L5H2L', raw, position)
        if value[0] != b'PK\x01\x02':
            raise ValueError('Malformed central directory')
        n, x, c = value[10:13]
        item = dict(name=raw[position+46:position+46+n].decode(),
            method=value[4], crc=value[7], compressed=value[8], size=value[9], offset=value[16])
        extra = raw[position+46+n:position+46+n+x]
        ep = 0
        while ep+4 <= len(extra):
            kind, size = struct.unpack_from('<HH', extra, ep)
            payload = extra[ep+4:ep+4+size]
            if kind == 1:
                zp = 0
                for field in ('size', 'compressed', 'offset'):
                    if item[field] == 0xffffffff:
                        item[field] = struct.unpack_from('<Q', payload, zp)[0]
                        zp += 8
            ep += 4+size
        members.append(item)
        position += 46+n+x+c
    if len(members) != count:
        raise ValueError('Member count mismatch')
    return members

def member(url, item):
    if item['compressed'] > 20_000_000 or item['size'] > 40_000_000:
        raise ValueError('Metadata member exceeds screening limit')
    offset = item['offset']
    header = struct.unpack('<4s5H3L2H', fetch(url, offset, offset+29))
    if header[0] != b'PK\x03\x04':
        raise ValueError('Invalid local header')
    start = offset+30+header[-2]+header[-1]
    raw = fetch(url, start, start+item['compressed']-1)
    if item['method'] == 8:
        decompressor = zlib.decompressobj(-15)
        raw = decompressor.decompress(raw, item['size']+1)
        if not decompressor.eof:
            raise ValueError('Invalid or oversized compressed member')
    elif item['method'] != 0:
        raise ValueError('Unsupported compression')
    if len(raw) != item['size'] or zlib.crc32(raw) != item['crc']:
        raise ValueError('Member integrity mismatch')
    return raw

def inspect(item):
    name = item['name']
    try:
        members = directory(name, item['bytes'])
        label = next(m for m in members if m['name'].endswith('_labels.zip'))
        payload = member(BASE+name, label)
        boxes, frames = [], {}
        with zipfile.ZipFile(io.BytesIO(payload)) as archive:
            if sum(i.file_size for i in archive.infolist()) > 40_000_000:
                raise ValueError('Nested label archive exceeds limit')
            for entry in archive.infolist():
                if not entry.filename.endswith('.label'):
                    continue
                for line in archive.read(entry).decode().splitlines():
                    fields = shlex.split(line)
                    if len(fields) < 4:
                        continue
                    x, y, right, bottom = map(int, fields[:4])
                    width, height = right-x, bottom-y
                    boxes.append(max(width, height))
                    if min(width, height) >= 40 and max(width, height) >= 100:
                        frames[entry.filename] = frames.get(entry.filename, 0)+1
        save = ROOT / 'data/private/tartan_screening'
        save.mkdir(parents=True, exist_ok=True)
        (save/(name[:-4]+'_labels.zip')).write_bytes(payload)
        return dict(video=name[:-4], date=name[2:12], status='screened',
            max_box_dimension=max(boxes, default=0), total_boxes=len(boxes),
            candidate_visible_frames=len(frames), visibility_threshold='min side 40px, max side 100px in original; model-size visual review still required',
            candidate_frames=sorted(frames), archive_members=members,
            identity_disjoint_verified=False, visual_review_complete=False)
    except Exception as error:
        return dict(video=name[:-4], status='failed', error=str(error))

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--limit', type=int, default=28)
    parser.add_argument('--all-recordings', action='store_true')
    args = parser.parse_args()
    inventory = json.loads((OUT/'tartan_object_inventory.json').read_text())
    weather = {r['video_name']: r for r in csv.DictReader((OUT/'tartan_vision_weather_stats.csv').open())}
    # One smallest archive per date: acquisition convenience, not a random or representative sample.
    dates = {}
    for item in sorted(inventory, key=lambda x: x['bytes']):
        name = item['name'][:-4]
        if name in weather and int(weather[name]['aircraft']) > 0:
            dates.setdefault(name[2:12], item)
    selected = (sorted(inventory, key=lambda x: x['bytes']) if args.all_recordings else list(dates.values()))[:args.limit]
    with concurrent.futures.ThreadPoolExecutor(max_workers=4) as pool:
        results = list(pool.map(inspect, selected))
    (OUT/'tartan_screening.json').write_text(json.dumps(dict(selection='archive size order; all recordings' if args.all_recordings else 'smallest archive per date; convenience sample', results=results), indent=2)+'\n')
    print(json.dumps([dict(video=r['video'], status=r['status'], visible_frames=r.get('candidate_visible_frames'), max_box=r.get('max_box_dimension')) for r in results], indent=2))

if __name__ == '__main__':
    main()
