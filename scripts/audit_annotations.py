"""CPU-only annotation audit; GT stays separate from inference inputs."""
import argparse
import collections
import hashlib
import json
import os
from pathlib import Path
import platform

parser = argparse.ArgumentParser()
parser.add_argument('--data', type=Path, required=True)
parser.add_argument('--inventory', type=Path, required=True)
parser.add_argument('--output', type=Path, required=True)
args = parser.parse_args()
inventory = json.loads(args.inventory.read_text())
results = []
for path in sorted(args.data.glob('*/gt/gt.txt')):
    sequence = path.parts[-3]
    rows = [list(map(float, line.split(','))) for line in path.read_text().splitlines() if line.strip()]
    frames = {int(Path(e['name']).stem) for e in inventory
              if e['name'].startswith(sequence+'/img/') and e['name'].endswith('.jpg')}
    seen = {int(row[0]) for row in rows}
    pairs = collections.Counter((int(row[0]), int(row[1])) for row in rows)
    invalid = [row for row in rows if row[4] <= 0 or row[5] <= 0]
    results.append(dict(sequence=sequence, frames=len(frames), rows=len(rows),
                        field_counts=sorted({len(row) for row in rows}),
                        tracks=len({int(row[1]) for row in rows}),
                        nonpositive_area_rows=len(invalid),
                        frames_without_annotations=len(frames-seen),
                        annotation_frames_missing_images=sorted(seen-frames),
                        duplicate_frame_track_pairs=sum(v-1 for v in pairs.values()),
                        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                        timeline_group='unresolved', split='unassigned'))
if len(results) != 12:
    raise ValueError('Expected twelve annotation files')
report = dict(host=platform.node(), python=platform.python_version(),
              slurm_job_id=os.environ.get('SLURM_JOB_ID'),
              requested_gpu_count=0, sequences=results,
              total_frames=sum(row['frames'] for row in results),
              total_annotation_rows=sum(row['rows'] for row in results),
              nonpositive_area_rows=sum(row['nonpositive_area_rows'] for row in results),
              note='No model inference; frame availability is based on ZIP directory, not full content decode.')
args.output.parent.mkdir(parents=True, exist_ok=True)
args.output.write_text(json.dumps(report, indent=2)+'\n')
print(json.dumps({k:v for k,v in report.items() if k != 'sequences'}, indent=2))
