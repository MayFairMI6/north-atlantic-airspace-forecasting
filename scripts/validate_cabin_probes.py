"""Validate frozen cabin packets, evidence age, image identity and causal turn loading."""
import argparse
import copy
import hashlib
import json
import re
import struct
from pathlib import Path


def causal_turn(inputs, episode_id, number):
    """Return only current images/question, never labels, future turns or full input file."""
    episode = next(x for x in inputs['episodes'] if x['episode_id'] == episode_id)
    turn = next(x for x in episode['turns'] if x['turn'] == number)
    return copy.deepcopy({'episode_id': episode_id,
                          'system_instruction': inputs['system_instruction'],
                          'memory_budget': inputs['memory_budget'],
                          'turn': {k: turn[k] for k in ('turn', 'chunk', 'frames', 'question')}})


def validate(inputs, labels, frame_manifest, image_root=None):
    errors = []
    banned = {'reference_answer', 'answer_components', 'approved_evidence',
              'required_evidence_any_of', 'required_ordered_evidence_groups'}

    def scan(value):
        if isinstance(value, dict):
            if set(value) & banned:
                errors.append('offline reference fields leaked into inference inputs')
            for child in value.values():
                scan(child)
        elif isinstance(value, list):
            for child in value:
                scan(child)
    scan(inputs)
    label_by_episode = {x['episode_id']: x for x in labels['episodes']}
    for episode in inputs['episodes']:
        sid = episode['source_sha1']
        source = next(x for x in frame_manifest if x['source_sha1'] == sid)
        frames = {x['frame_id']: x for x in source['frames']}
        if len(frames) != 24 or len(episode['turns']) != 6:
            errors.append('episode does not have 24 unique samples/six turns')
        previous = -1
        for index, frame in enumerate(source['frames']):
            if frame['chunk'] != index//4+1 or frame['actual_seconds'] <= previous:
                errors.append('frame ordering/chunk plan changed')
            if not 0 <= frame['actual_seconds']-frame['requested_seconds'] < .1:
                errors.append('decoded frame is not near/after prescribed target')
            previous = frame['actual_seconds']
            if image_root is not None:
                path = image_root / frame['model_image']
                raw = path.read_bytes()
                if hashlib.sha256(raw).hexdigest() != frame['sha256']:
                    errors.append(f'{path}: image identity changed')
                size = struct.unpack('>II', raw[16:24])
                if raw[:8] != b'\x89PNG\r\n\x1a\n' or list(size) != frame['image_size'] or max(size) > 448:
                    errors.append(f'{path}: invalid model image size/type')
        reference = label_by_episode[episode['episode_id']]['turns']
        if len(reference) != 6:
            errors.append('reference packet does not contain six question labels')
        for number, (turn, label) in enumerate(zip(episode['turns'], reference), 1):
            if turn['turn'] != number or turn['chunk'] != number or label['turn'] != number:
                errors.append('turn/label ordering mismatch')
            expected = {fid for fid, f in frames.items() if f['chunk'] == number}
            if {f['frame_id'] for f in turn['frames']} != expected or len(turn['frames']) != 4:
                errors.append('current input must contain exactly its four current frames')
            for f in turn['frames']:
                original = frames[f['frame_id']]
                if f['file'] != original['model_image'] or f['seconds'] != original['actual_seconds']:
                    errors.append('input frame metadata differs from extraction manifest')
            for fid in re.findall(r'\b[a-z]+_f\d{2}\b', turn['question']):
                if fid not in frames or frames[fid]['chunk'] > number:
                    errors.append('question exposes an unobserved frame reference')
            for evidence in label['approved_evidence']:
                fid = evidence['frame_id']
                if fid not in frames:
                    errors.append('unknown evidence frame')
                    continue
                original = frames[fid]
                if evidence['chunk'] != original['chunk'] or evidence['seconds'] != original['actual_seconds']:
                    errors.append('offline evidence metadata differs from extraction manifest')
                age = number-original['chunk']
                if age < 0:
                    errors.append('label requires future visual evidence')
                if label['delayed_visual_probe'] and age < 2:
                    errors.append('delayed probe lacks two-chunk-old visual evidence')
            if not label['approved_evidence']:
                errors.append('question lacks source evidence')
            approved_ids = {e['frame_id'] for e in label['approved_evidence']}
            if 'required_ordered_evidence_groups' in label:
                required_ids = {fid for group in label['required_ordered_evidence_groups'] for fid in group}
            else:
                required_ids = set(label['required_evidence_any_of'])
            if required_ids != approved_ids:
                errors.append('scoring evidence differs from approved evidence set')
            if any(t > number or t < 1 for t in label['evidence_user_turns']):
                errors.append('invalid/future user-turn evidence')
            if label['minimum_visual_chunk_delay'] != min(number-frames[e['frame_id']]['chunk'] for e in label['approved_evidence']):
                errors.append('recorded visual delay is incorrect')
    return errors


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--packet', type=Path, default=Path('outputs/audit/cabin_probes_v1'))
    parser.add_argument('--images', type=Path, default=Path('data/private/cabin_probes_v1'))
    args = parser.parse_args()
    read = lambda name: json.loads((args.packet/name).read_text())
    errors = validate(read('inference_inputs.json'), read('reference_labels_offline.json'),
                      read('frame_manifest.json'), args.images)
    for name, expected in read('annotation_freeze.json')['sha256'].items():
        if hashlib.sha256((args.packet/name).read_bytes()).hexdigest() != expected:
            errors.append(f'{name}: annotation freeze changed')
    print(json.dumps({'valid': not errors, 'errors': errors,
                      'scope': 'packet integrity/causality; not independent semantic label review'}, indent=2))
    raise SystemExit(1 if errors else 0)
