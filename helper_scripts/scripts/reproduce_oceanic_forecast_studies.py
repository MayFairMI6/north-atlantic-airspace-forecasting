"""PROCEDURAL: reproduce the archived boundary and altitude studies offline."""

import argparse
from hashlib import file_digest
import json
from pathlib import Path
from shutil import copyfile
import subprocess
import sys
from tempfile import TemporaryDirectory


ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / 'outputs/forecast_pilot'
BOUNDARY_ARCHIVE = ARCHIVE / 'boundary_age_v1'
ALTITUDE_NAME = 'altitude_next_report_v1'


def run(script, *arguments):
    subprocess.run([sys.executable, str(ROOT / 'scripts' / script), *map(str, arguments)],
                   cwd=ROOT, check=True)


def checksum(path):
    with path.open('rb') as handle:
        return file_digest(handle, 'sha256').hexdigest()


def verify_preparation(archive):
    with TemporaryDirectory(prefix='oceanic-age-') as temporary:
        rebuilt = Path(temporary)
        run('prepare_boundary_age.py', '--out', rebuilt)
        paths = [Path('cases.json'), Path('tracks.json')]
        paths.extend(path.relative_to(rebuilt) for path in sorted((rebuilt / 'requests').glob('*.json')))
        for path in paths:
            if checksum(rebuilt / path) != checksum(archive / path):
                raise ValueError(f'Rebuilt result differs from the frozen archive: {path}')
    print(f'Verified {len(paths)} prepared files against the frozen archive.', flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=ARCHIVE,
                        help='Parent directory for regenerated study outputs')
    parser.add_argument('--verify-preparation', action='store_true',
                        help='Also refit the frozen source models and verify the regenerated inputs byte for byte')
    args = parser.parse_args()
    output = args.out.resolve()
    boundary_out = output / BOUNDARY_ARCHIVE.name
    altitude_out = output / ALTITUDE_NAME
    archive_data = json.loads((BOUNDARY_ARCHIVE / 'cases.json').read_bytes())
    if checksum(BOUNDARY_ARCHIVE / 'tracks.json') != archive_data['provenance']['tracks_sha256']:
        raise ValueError('Archived tracks differ from the frozen case provenance')
    if args.verify_preparation:
        verify_preparation(BOUNDARY_ARCHIVE)

    run('score_boundary_age.py', '--directory', BOUNDARY_ARCHIVE, '--output-directory', boundary_out)
    run('score_oceanic_altitude.py', '--output', altitude_out)
    run('plot_boundary_age_case.py', '--directory', BOUNDARY_ARCHIVE, '--output', boundary_out,
        '--scores', boundary_out / 'scores.json')

    ledger = BOUNDARY_ARCHIVE / 'dispatch_ledger.json'
    if ledger.exists() and boundary_out != BOUNDARY_ARCHIVE:
        copyfile(ledger, boundary_out / ledger.name)

    print(f'Reproduced boundary scores and figure in {boundary_out}')
    print(f'Reproduced altitude scores in {altitude_out}')


if __name__ == '__main__':
    main()
