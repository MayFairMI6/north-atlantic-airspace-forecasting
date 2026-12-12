"""PROCEDURAL: download and verify the optional raw PRC reconstruction inputs."""

import argparse
import hashlib
import json
import shutil
import tempfile
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]

DOWNLOAD_TIMEOUT_SECONDS = 120
COPY_BUFFER_BYTES = 1024 * 1024

DEFAULT_OUT = ROOT / 'data/private/international_surface_transfer_v1/raw'


def validate(path, record):
    with path.open('rb') as stream:
        actual = hashlib.file_digest(stream, 'sha256').hexdigest()
    if actual != record['sha256']:
        raise ValueError(f'{path.name} SHA-256 mismatch. Expected {record["sha256"]}; received {actual}.')


def fetch(record, root, columns):
    destination = root / record['filename']
    if destination.is_file():
        validate(destination, record)
        print(f'Verified {destination.name}', flush=True)
        return
    with tempfile.TemporaryDirectory(dir=root) as work:
        download = Path(work) / 'original'
        request = Request(record['url'], headers={'User-Agent': 'FlowATC-reproducibility/1.0'})
        with urlopen(request, timeout=DOWNLOAD_TIMEOUT_SECONDS) as response, download.open('wb') as target:
            shutil.copyfileobj(response, target, length=COPY_BUFFER_BYTES)
        if destination.suffix == '.parquet':
            import pyarrow.parquet as pq

            projected = Path(work) / 'projected.parquet'
            table = pq.ParquetFile(download).read(columns=columns)
            pq.write_table(table, projected, compression='zstd')
        else:
            projected = download
        validate(projected, record)
        projected.replace(destination)
    print(f'Downloaded and verified {destination.name}', flush=True)


def main():
    manifest = json.loads((ROOT / 'docs/prc_sources.json').read_text())
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=DEFAULT_OUT)
    parser.add_argument('--date', choices=tuple(manifest['dates']), action='append')
    parser.add_argument('--verify-only', action='store_true', help='Skip downloads and verify existing files')
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    dates = args.date or tuple(manifest['dates'])
    for record in (manifest['flight_list'], *(manifest['dates'][day] for day in dates)):
        if args.verify_only:
            validate(args.out / record['filename'], record)
            print(f'Verified {record["filename"]}', flush=True)
        else:
            fetch(record, args.out, manifest['columns'])


if __name__ == '__main__':
    main()
