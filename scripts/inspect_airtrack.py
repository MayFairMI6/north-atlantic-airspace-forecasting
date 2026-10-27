"""Inspect/download selected ZIP members using HTTP ranges; no full extraction."""
import argparse
import io
import json
import struct
import subprocess
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / 'data/private/AirTrackSim25'
URL = 'https://zenodo.org/records/17287924/files/AirTrackSim25_dataset.zip?download=1'


def byte_range(start, end):
    result = subprocess.run(['curl', '-sSL', '--fail', '--max-time', '90',
                             '--range', f'{start}-{end}', URL], capture_output=True, check=True)
    if len(result.stdout) != end-start+1:
        raise ValueError('Server returned an unexpected range length')
    return result.stdout


def directory():
    data = (DATA / 'zip_directory.bin').read_bytes()
    entries = []
    pos = 0
    while data[pos:pos+4] == b'PK\x01\x02':
        values = struct.unpack_from('<4s6H3L5H2L', data, pos)
        _, made, needed, flags, method, tm, dt, crc, compressed, size, nl, el, cl, disk, internal, external, offset = values
        name = data[pos+46:pos+46+nl].decode('utf-8' if flags & 0x800 else 'cp437')
        entries.append(dict(name=name, size=size, compressed_size=compressed,
                            crc32=crc, offset=offset, method=method))
        pos += 46+nl+el+cl
    if len(entries) != 23594:
        raise ValueError(f'Unexpected directory count: {len(entries)}')
    return entries


def retrieve(entry):
    # Fetch one contiguous region including the local header and member body.
    start = entry['offset']
    header = byte_range(start, start+29)
    fields = struct.unpack('<4s5H3L2H', header)
    if fields[0] != b'PK\x03\x04':
        raise ValueError('Invalid local header')
    name_len, extra_len = fields[-2:]
    body_start = start+30+name_len+extra_len
    body = byte_range(body_start, body_start+entry['compressed_size']-1)
    raw = zlib.decompress(body, -15) if entry['method'] == 8 else body
    if len(raw) != entry['size'] or zlib.crc32(raw) & 0xffffffff != entry['crc32']:
        raise ValueError('Member integrity check failed')
    dest = DATA / 'selected' / entry['name']
    if not dest.resolve().is_relative_to((DATA / 'selected').resolve()):
        raise ValueError('Unsafe archive member path')
    dest.parent.mkdir(parents=True, exist_ok=True)
    dest.write_bytes(raw)
    return dest


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--annotations', action='store_true')
    parser.add_argument('--member')
    args = parser.parse_args()
    entries = directory()
    (ROOT / 'outputs/audit/archive_inventory.json').write_text(json.dumps(entries, indent=2))
    targets = [e for e in entries if not e['name'].startswith('__MACOSX/')
               and ((args.annotations and e['name'].endswith('gt.txt'))
                    or (args.member and e['name'] == args.member))]
    for entry in targets:
        path = retrieve(entry)
        print(f'CRC verified: {path.relative_to(ROOT)}', flush=True)
    if not targets:
        print(json.dumps({'members': len(entries), 'total_uncompressed': sum(e['size'] for e in entries),
                          'first_names': [e['name'] for e in entries[:15]]}, indent=2))
