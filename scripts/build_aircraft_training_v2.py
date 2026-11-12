"""Build source-grounded answer-training candidates; never trains or uploads.

Offline labels derive review targets, never observation text or inference crops.
These are compact-state answer examples, not learned memory-policy supervision.
"""
import collections
import hashlib
import html
import json
from pathlib import Path
import shlex
import zipfile

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT/'outputs/dataset_v2'
SYSTEM = ('Use only supplied images and dialogue facts. Describe image-plane motion, '
    'not geographic direction, physical speed or ATC authority. Names label views, '
    'not aircraft identities. Questions refer to the largest visible airplane when '
    'several aircraft appear. Position means its image centre. Treat centre shifts '
    'under 1% of the image dimension as approximately unchanged; apparent sizes '
    'within a factor of 1.3 are approximately the same size. Do not infer physical range '
    'from apparent size. Return JSON with answer, evidence_frame_ids, '
    'evidence_turn_ids, and status (supported or unknown). Cite image IDs for visual '
    'claims and user-turn IDs for naming facts. If the information is not observable, '
    'say unknown, explain briefly and return empty evidence lists.')
NAMES = ['Alder','Birch','Cedar','Dahlia','Elm','Fern','Hazel','Iris','Juniper','Laurel','Maple','Willow',
         'Ash','Beech','Clover','Dogwood','Flax','Grove','Heather','Ivy','Linden','Moss','Oak','Pine',
         'Reed','Sage','Spruce','Yarrow']

def read_labels(video, numbers):
    result = {}
    with zipfile.ZipFile(ROOT/'data/private/tartan_screening'/(video+'_labels.zip')) as archive:
        for info in archive.infolist():
            if info.filename.endswith('.label') and int(Path(info.filename).stem) in numbers:
                rows = [shlex.split(l) for l in archive.read(info).decode().splitlines() if l.strip()]
                rows.sort(key=lambda r:max(int(r[2])-int(r[0]),int(r[3])-int(r[1])),reverse=True)
                if not rows or not rows[0][-1].startswith('Fixed wing'):
                    raise ValueError('Selected target must be a fixed-wing aircraft')
                result[int(Path(info.filename).stem)] = list(map(int,rows[0][:4]))
    if set(result) != set(numbers):
        raise ValueError('Missing selected labels')
    return result

def center(box):
    return ((box[0]+box[2])/2, (box[1]+box[3])/2)

def region(box, width):
    x = center(box)[0]/width
    return 'left third' if x < 1/3 else 'right third' if x > 2/3 else 'middle third'

def displacement(first, second, axis, extent):
    delta = (center(second)[axis]-center(first)[axis])/extent
    if abs(delta) < .01:
        return 'approximately unchanged '+('horizontal' if axis == 0 else 'vertical')+' position'
    direction=('rightward' if delta > 0 else 'leftward') if axis == 0 else ('downward' if delta > 0 else 'upward')
    return direction+' displacement'

def size_change(first, second):
    a = max(first[2]-first[0], first[3]-first[1])
    b = max(second[2]-second[0], second[3]-second[1])
    ratio = b/a
    return ('substantially larger' if ratio > 1.3 else 'substantially smaller' if ratio < 1/1.3 else 'approximately the same size'), ratio

def sheet(episode, frames, boxes, original):
    canvas = Image.new('RGB',(1280,1680),'white'); draw = ImageDraw.Draw(canvas)
    for i,frame in enumerate(frames):
        image = Image.open(ROOT/frame['file']).convert('RGB')
        image.thumbnail((630,525))
        x,y=(i%2)*640,(i//2)*560
        canvas.paste(image,(x,y+25))
        draw.text((x+5,y+4),frame['id']+f"  {frame['seconds']:.3f}s",fill='black')
        if i<len(boxes):
            box=boxes[i];sx,sy=image.width/original[0],image.height/original[1]
            draw.rectangle((x+box[0]*sx,y+25+box[1]*sy,x+box[2]*sx,y+25+box[3]*sy),outline='red',width=2)
    path = ROOT/'data/private/dataset_v2/review'/(episode+'.jpg')
    path.parent.mkdir(parents=True,exist_ok=True);canvas.save(path,quality=90)
    return str(path)

def main():
    selection = json.loads((OUT/'source_selection.json').read_text())
    reviews_path=OUT/'visual_review.json'
    reviews=json.loads(reviews_path.read_text()) if reviews_path.exists() else {}
    datasets=collections.defaultdict(list);manifest=[];review_blocks=[];missing=[]
    for source_index,source in enumerate(selection['sources']):
        pre_path=OUT/'preprocessing'/(source['video']+'.json')
        if not pre_path.exists():
            missing.append(source['video']);continue
        pre=json.loads(pre_path.read_text())
        if pre['status']!='extracted_needs_review':
            missing.append(source['video']);continue
        width,height=pre['original_size']
        for ep_index,ep in enumerate(source['episodes']):
            episode_index=source_index+1
            eid=ep['id']; frames=[dict(f, original_frame_id=f['id'], id='img_'+f['sha256'][:16]) for f in pre['frames'] if f['episode']==eid]
            lookup=read_labels(source['video'],ep['label_frames'])
            if len(frames)!=6:
                missing.append(source['video']+': later-context frames missing');continue
            boxes=[lookup[f['label_frame']] for f in frames[:4]]
            first,second,third,fourth,later,last=frames
            old=NAMES[(episode_index-1)%len(NAMES)];new=NAMES[(episode_index+10)%len(NAMES)]
            size3,ratio3=size_change(boxes[0],boxes[2]);size4,ratio4=size_change(boxes[0],boxes[3])
            relation3='as' if size3=='approximately the same size' else 'than'
            relation4='as' if size4=='approximately the same size' else 'than'
            pos=region(boxes[0],width)
            specs=[
              (f'Call this view {old}. Where is the aircraft horizontally within the image?',
               f'The aircraft is in the {pos} of the image.',[first], [first['id']],[], 'current_position'),
              (f'Describe the aircraft’s horizontal change in image position from {old} to the current view.',
               f'The aircraft shows {displacement(boxes[0],boxes[1],0,width)} in the image.',[first,second],[first['id'],second['id']],['user_turn_1'],'horizontal_comparison'),
              (f'Correction to the view labels: rename {old} to {new}. Compare the aircraft’s apparent size in the current view with that renamed earlier view.',
               f'The aircraft appears {size3} in the current view {relation3} in {new}.',[first,third],[first['id'],third['id']],['user_turn_1','user_turn_3'],'rename_and_size'),
              (f'Describe the aircraft’s vertical change in image position from {new} to the current view.',
               f'The aircraft shows {displacement(boxes[0],boxes[3],1,height)} in the image.',[first,fourth],[first['id'],fourth['id']],['user_turn_1','user_turn_3'],'delayed_vertical_comparison'),
              (f'What was the earlier label for {new}, and where horizontally was the aircraft in that earlier image?',
               f'The earlier label was {old}; the aircraft was in the {pos} of that image.',[first,later],[first['id']],['user_turn_1','user_turn_3'],'dialogue_and_delayed_position'),
              ('Compare the aircraft’s apparent size in the first and fourth sampled views, rather than the current view.',
               f'The aircraft appears {size4} in the fourth sampled view {relation4} in the first.',[first,fourth,last],[first['id'],fourth['id']],[],'delayed_size_comparison')]
            # Avoid references that hinge on a few annotation pixels near a
            # categorical threshold. Substitute an independently supported task.
            vertical=abs(center(boxes[3])[1]-center(boxes[0])[1])/height
            horizontal=abs(center(boxes[3])[0]-center(boxes[0])[0])/width
            if .005<vertical<.015 and not .005<horizontal<.015:
                specs[3]=(f'Describe the aircraft’s horizontal change in image position from {new} to the current view.',
                    f'The aircraft shows {displacement(boxes[0],boxes[3],0,width)} in the image.',[first,fourth],[first['id'],fourth['id']],['user_turn_1','user_turn_3'],'delayed_horizontal_comparison')
            for index,ratio in [(2,ratio3),(5,ratio4)]:
                if 1.25<ratio<1.35 or 1/1.35<ratio<1/1.25:
                    question=(f'Correction to the view labels: rename {old} to {new}. In which horizontal half of that earlier view was the aircraft?' if index==2 else 'In which horizontal half of the first sampled view was the aircraft? Use the earlier view, not the current scene.')
                    half='left' if center(boxes[0])[0]<width/2 else 'right'
                    current=third if index==2 else last
                    specs[index]=(question,f'The aircraft was in the {half} half of the earlier image.',[first,current],[first['id']],['user_turn_1','user_turn_3'] if index==2 else [],'rename_and_position' if index==2 else 'delayed_position')
            # Negative slots rotate; never always the final turn. Negatives concern
            # information unavailable in these images, not missing file accidents.
            negative_turn=[2,4,6][(episode_index-1)%3]
            negative_questions=[
                ('What was the aircraft’s ground speed in knots in the earlier view?', 'Unknown: the images provide no calibrated physical speed measurement.'),
                ('What exact ATC clearance had the aircraft received in the earlier view?', 'Unknown: no radio transcript or clearance information is supplied.'),
                ('What was the pilot’s intended destination airport in the earlier view?', 'Unknown: the pilot’s intended destination is not observable from these images.')]
            nq,na=negative_questions[((episode_index-1)//3)%3]
            previous=[];ep_rows=[]
            for turn,(question,answer,shown,evidence,user_evidence,kind) in enumerate(specs,1):
                status='supported'
                if turn==negative_turn:
                    if episode_index % 2:
                        question,answer,kind=nq,na,'unobservable_information'
                    else:
                        # Remove the necessary old image, not merely its citation.
                        # Retained dialogue gives a name binding but no visual fact.
                        shown=[shown[-1]]
                        answer='Unknown: the earlier image is not supplied, and the retained dialogue contains no visual description sufficient for this comparison.'
                        kind='missing_retained_visual_evidence'
                    evidence,user_evidence,status=[],[],'unknown'
                dialogue=[]
                if turn>1:dialogue.append(dict(id='user_turn_1',fact=f'The user named image {first["id"]} {old}.'))
                if turn>3:dialogue.append(dict(id='user_turn_3',fact=f'The user renamed view {old} to {new}.'))
                observed_views={f'view_{i+1}':dict(id=f['id'],seconds=f['seconds']) for i,f in enumerate(frames[:min(turn,6)])}
                prompt='DIALOGUE FACTS:\n'+json.dumps(dialogue)+'\nOBSERVED VIEW IDS (metadata only):\n'+json.dumps(observed_views)+'\nCURRENT USER TURN: user_turn_'+str(turn)+'\nQUESTION:\n'+question+'\nIMAGE ORDER (last image is current):\n'+json.dumps([f['id'] for f in shown])
                parts=[{'text':prompt}]
                for frame in shown:
                    parts.extend([{'text':'Image source: '+frame['id']},{'fileData':{'mimeType':'image/jpeg','fileUri':'local://'+str(ROOT/frame['file'])}}])
                target=dict(answer=answer,evidence_frame_ids=evidence,evidence_turn_ids=user_evidence,status=status)
                example=dict(systemInstruction={'role':'system','parts':[{'text':SYSTEM}]},contents=[{'role':'user','parts':parts},{'role':'model','parts':[{'text':json.dumps(target)}]}])
                datasets[source['split']].append(example)
                review=reviews.get(eid,{})
                review_matches=(review.get('status')=='accepted' and
                    review.get('frame_hashes')=={f['id']:f['sha256'] for f in frames})
                row=dict(id=f'{eid}_t{turn}',episode=eid,turn=turn,split=source['split'],source_video=source['video'],source_date=source['date'],question=question,target=target,task=kind,
                    input_frames=shown,current_frame=frames[turn-1]['id'],dialogue_facts=dialogue,
                    observed_views=observed_views,
                    seconds_since_initial_view=frames[turn-1]['seconds']-first['seconds'],
                    reference_boxes_offline={f['id']:lookup[f['label_frame']] for f in shown if f['label_frame'] in lookup},
                    image_review=review,annotation_basis='Published TartanAviation boxes plus explicit synthetic user naming facts; reference math is offline only.',
                    trained_memory_policy=False,assistant_answers_in_memory=False,
                    review_complete=review_matches)
                manifest.append(row);ep_rows.append(row)
            contact=sheet(eid,frames,boxes,(width,height))
            questions=''.join('<li><b>'+html.escape(r['question'])+'</b><br>'+html.escape(r['target']['answer'])+'</li>' for r in ep_rows)
            review_blocks.append(f'<article><h2>{eid} · {source["split"]}</h2><p>{source["video"]} · annotation boxes shown for review only</p><img width="1100" src="{html.escape(contact)}"><ol>{questions}</ol></article>')
    for split in ['train','validation','test']:
        (OUT/(split+'.candidates.local.jsonl')).write_text(''.join(json.dumps(x,ensure_ascii=False)+'\n' for x in datasets[split]))
    (OUT/'example_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
    (OUT/'review.html').write_text('<!doctype html><meta charset="utf-8"><title>Aircraft dataset review</title><style>body{font:17px system-ui;max-width:1150px;margin:30px auto}article{border-top:1px solid #aaa;margin:30px 0}li{margin:12px 0}img{max-width:100%}</style><h1>Aircraft dataset review</h1><p>Local review only. Red rectangles are reference annotations; model images have no overlays. These compact-state examples train answer behavior, not memory selection. Dates stay in one split; some recordings within a split share dates. Native image resolution is preserved; provider resolution and its cost remain a release gate.</p>'+''.join(review_blocks))
    report=dict(counts={s:len(datasets[s]) for s in ['train','validation','test']},targets=selection['target_counts'],missing_sources=missing,
        reviewed_examples=sum(r['review_complete'] for r in manifest),ready_for_training=False,
        training_blockers=['Exact total cost not verified within $5','Provider access/schema gate pending','Provider image-resolution fidelity and cost not verified']+(['Visual review incomplete'] if any(not r['review_complete'] for r in manifest) else [])+(['Missing sources'] if missing else []),
        new_paid_calls=0,training_started=False,source_dates=len({r['source_date'] for r in manifest}),
        task_counts=dict(collections.Counter(r['task'] for r in manifest)),
        limitation='Template-authored, annotation-assisted examples in short windows at one airport; not independent 168 scenes or demonstrated long-horizon/queue performance.')
    (OUT/'preparation_status.json').write_text(json.dumps(report,indent=2)+'\n')
    print(json.dumps(report,indent=2))

if __name__ == '__main__':
    if (OUT/'airport_scope.json').exists():
        raise SystemExit('KAGC builder retired: major international airports only. See outputs/dataset_v2/airport_scope.json.')
    main()
