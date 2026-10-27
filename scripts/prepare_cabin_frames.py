"""Extract the predeclared 24-frame cabin probe plan on CPU; never infer labels."""
import argparse
import hashlib
import json
from pathlib import Path

import av
from PIL import Image, ImageDraw


def digest(path, algorithm):
    result = hashlib.new(algorithm)
    with path.open('rb') as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b''):
            result.update(block)
    return result.hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--data', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    results = []
    for item in json.loads(args.manifest.read_text()):
        airport = item['airport']
        if airport not in {'Schiphol', 'Zurich'}:
            continue
        path = args.data / (airport + '.webm')
        assert path.stat().st_size == item['expected_size'], 'Source size changed'
        assert digest(path, 'sha1') == item['expected_sha1'], 'Source SHA1 changed'
        frames = []
        dest = args.output / airport
        dest.mkdir(exist_ok=True)
        with av.open(str(path)) as container:
            stream = container.streams.video[0]
            duration = (float(stream.duration * stream.time_base) if stream.duration
                        else float(container.duration / av.time_base))
            for j in range(24):
                target = (j + .5) * duration / 24
                container.seek(int(target * av.time_base), backward=True, any_frame=False)
                selected = next((frame for frame in container.decode(video=0)
                                 if frame.time is not None and frame.time >= target), None)
                assert selected is not None, f'No frame for {airport} sample {j+1}'
                image = selected.to_image().convert('RGB')
                image.thumbnail((448, 448), Image.Resampling.LANCZOS)
                fid = f'{airport.lower()}_f{j+1:02d}'
                output = dest / (fid + '.png')
                image.save(output)
                frames.append(dict(frame_id=fid, chunk=j//4+1,
                                   requested_seconds=target, actual_seconds=float(selected.time),
                                   pts=selected.pts, time_base=str(selected.time_base),
                                   model_image=str(Path(airport)/output.name),
                                   image_size=list(image.size), sha256=digest(output, 'sha256')))
            for page in range(2):
                # Four frames across, three chunks down, at actual model pixel size.
                sheet = Image.new('RGB', (4 * 456, 3 * 480), 'white')
                draw = ImageDraw.Draw(sheet)
                for k, record in enumerate(frames[page*12:(page+1)*12]):
                    image = Image.open(args.output / record['model_image'])
                    x, y = (k%4)*456, (k//4)*480
                    sheet.paste(image, (x, y+28))
                    draw.text((x+2,y+4), f"{record['frame_id']} c{record['chunk']} {record['actual_seconds']:.3f}s", fill='black')
                sheet.save(args.output/f'{airport}_sheet_{page+1}.jpg', quality=95)
        results.append(dict(airport=airport, source_sha1=item['expected_sha1'],
                            source_page=item['page_url'], source_duration_seconds=duration,
                            frame_plan='(j+0.5)*duration/24, j=0..23; first decoded frame at/after target',
                            frames=frames, label_status='pending visual annotation',
                            model_inference_run=False))
        print(f'{airport}: 24 source frames, six causal chunks, no labels/model inference', flush=True)
    (args.output/'frame_manifest.json').write_text(json.dumps(results, indent=2)+'\n')


if __name__ == '__main__':
    main()
