"""Select source/date-separated review candidates before generating questions."""
import hashlib
import json
from pathlib import Path
import shlex
import zipfile

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'outputs/dataset_v2'

def windows(video):
    path = ROOT/'data/private/tartan_screening'/(video+'_labels.zip')
    qualifying = []
    with zipfile.ZipFile(path) as archive:
        for info in archive.infolist():
            if not info.filename.endswith('.label'):
                continue
            rows = [shlex.split(line) for line in archive.read(info).decode().splitlines() if line.strip()]
            if len(rows) != 1:
                continue
            x, y, right, bottom = map(int, rows[0][:4])
            if min(right-x, bottom-y) >= 40 and max(right-x, bottom-y) >= 140:
                qualifying.append(int(Path(info.filename).stem))
    runs = []
    for number in sorted(qualifying):
        if not runs or number != runs[-1][-1]+1:
            runs.append([])
        runs[-1].append(number)
    # Two nonoverlapping three-second windows; each source contributes two episodes.
    run = next(iter(sorted((r for r in runs if len(r) >= 169), key=len, reverse=True)), None)
    if run is None:
        return None
    start = (len(run)-169)//2
    return [[run[start+offset+i*24] for i in range(4)] for offset in (0, 96)]

def main():
    assignment = json.loads((OUT/'date_split.json').read_text())['assignment']
    screen = json.loads((OUT/'source_review/tartan_screening.json').read_text())['results']
    fixed = {r['video']:r for r in json.loads((OUT/'source_review/fixed_wing_candidates_80px.json').read_text()) if r['length']>=73}
    candidates = []
    for item in screen:
        if item['status'] != 'screened' or item['video'] not in fixed:
            continue
        run=fixed[item['video']]['run']
        start=(len(run)-73)//2
        chosen=[[run[start+i*24] for i in range(4)]]
        if chosen:
            member = next(x for x in item['archive_members'] if x['name'].endswith('.mp4'))
            candidates.append(dict(video=item['video'], date=item['date'], split=assignment[item['date']],
                video_member=member, windows=chosen))
    selected = []
    for split, needed in [('train', 18), ('validation', 4), ('test', 6)]:
        dates = set()
        picked = []
        # Prefer smaller transfer sizes among sources passing the same visibility gate.
        for item in sorted((x for x in candidates if x['split'] == split), key=lambda x:x['video_member']['compressed']):
            if item['date'] in dates:
                continue
            dates.add(item['date'])
            picked.append(item)
            if len(picked) == needed:
                break
        # Additional recordings may share a date inside the same split. They are
        # not independent date groups and must not be counted as such.
        for item in sorted((x for x in candidates if x['split'] == split), key=lambda x:x['video_member']['compressed']):
            if len(picked) == needed:
                break
            if item not in picked:
                picked.append(item)
        if len(picked) != needed:
            raise ValueError(f'{split}: only {len(picked)} suitable recordings, need {needed}; do not lower quality silently')
        selected.extend(picked)
    for index, item in enumerate(selected, 1):
        item['episodes'] = [dict(id=f'av2f_{index:02d}', label_frames=w) for w in item.pop('windows')]
    result = dict(schema='tartan_selection_v1', sources=selected, total_episodes=28,
        target_counts={'train':108, 'validation':24, 'test':36}, source_dates=len({s['date'] for s in selected}),
        total_video_bytes=sum(x['video_member']['size'] for x in selected),
        selection='Fixed-wing aircraft only. One three-second window per recording; prefer distinct dates then additional recordings within existing split. Largest annotated aircraft is unambiguous (other boxes at most 60% of its long side). Minimum original long side 80px, short side 8px, area 600px; spatial comparisons only, no fine identification. Full-frame visual review is mandatory.',
        caveats=['Not a representative airport sample.', 'Not identity-disjoint.', 'KAGC only; not cross-airport validation.',
                 'Short sampled windows, not evidence of long-duration deployment.', 'Annotation-assisted curation; no annotation-derived crop or label enters inference.'],
        license='CC BY 4.0', attribution='Patrikar et al., TartanAviation: Image, Speech, and ADS-B Trajectory Datasets for Terminal Airspace Operations.',
        source='https://github.com/castacks/TartanAviation', questions_generated=False,
        selection_sha256=hashlib.sha256(json.dumps(selected,sort_keys=True).encode()).hexdigest())
    (OUT/'source_selection.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({'source_dates':result['source_dates'],'episodes':28,'download_GB':result['total_video_bytes']/1e9,'sources':[(s['video'],s['split']) for s in selected]},indent=2))

if __name__ == '__main__':
    main()
