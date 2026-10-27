"""Causal model-scene adapter and bounded untrained retention; no label/file reads."""
import copy
import hashlib
import json
import re


def compact(value):
    return json.dumps(value, separators=(',', ':'), ensure_ascii=False)


def parse_json(text):
    text = text.strip()
    if text.startswith('```'):
        text = re.sub(r'^```(?:json)?\s*', '', text)
        text = re.sub(r'\s*```$', '', text)
    return json.loads(text)


def adapt_observations(raw, turn):
    """Validate provenance, not the truth of VLM descriptions. Reject atomically."""
    if set(raw) != {'observations'} or not isinstance(raw['observations'], list):
        raise ValueError('Expected observations array only')
    allowed = {f['frame_id'] for f in turn['frames']}
    output, seen = [], set()
    for row in raw['observations']:
        if set(row) != {'frame_id', 'description', 'uncertain'}:
            raise ValueError('Unexpected observation fields')
        fid, description = row['frame_id'], row['description']
        if fid not in allowed or fid in seen:
            raise ValueError('Unobserved/duplicate source frame')
        if not isinstance(description, str) or not description.strip() or len(description) > 240:
            raise ValueError('Invalid/overlong description')
        if type(row['uncertain']) is not bool:
            raise ValueError('Uncertainty must be explicit boolean')
        seen.add(fid)
        output.append(dict(kind='scene', turn=turn['turn'], frame=fid,
                           text=description.strip(), uncertain=row['uncertain']))
    if seen != allowed:
        raise ValueError('Need exactly one observation per current frame')
    return output


def bind_caption(text, frame, turn, finish_reason):
    """Bind a single-image model caption to its caller-owned source identity.

    The model never supplies the ID, timestamp or source role. All descriptions
    remain uncertain VLM claims, irrespective of fluent wording.
    """
    current = {f['frame_id']: f for f in turn['frames']}
    if frame['frame_id'] not in current or frame != current[frame['frame_id']]:
        raise ValueError('Caption frame is not the actual current input')
    if finish_reason != 'eos' or not isinstance(text,str) or not text.strip() or len(text.strip())>240:
        raise ValueError('Caption incomplete, empty or overlong')
    return dict(kind='scene',turn=turn['turn'],frame=frame['frame_id'],
                text=text.strip(),uncertain=True)


def image_record(frame, chunk):
    return dict(id=frame['frame_id'], file=frame['file'], seconds=frame['seconds'], chunk=chunk)


def aliases(records, name):
    targets = set()
    for r in records:
        if r['kind'] == 'name' and r['name'].lower() == name.lower():
            targets.add(r['chunk'])
        if r['kind'] == 'rename' and name.lower() in (r['old'].lower(), r['new'].lower()):
            targets.add(r['chunk'])
    return targets


def user_records(turn, records):
    q, number = turn['question'], turn['turn']
    declaration = re.match(r'^Call the (first|second) sampled chunk ([A-Za-z][\w-]{0,63})\.', q)
    rename = re.match(r'^Correction to our labels: rename ([A-Za-z][\w-]{0,63}) to ([A-Za-z][\w-]{0,63})\.', q)
    result = []
    if declaration:
        ordinal, name = declaration.groups()
        chunk = {'first': 1, 'second': 2}[ordinal]
        if chunk > turn['chunk']:
            raise ValueError('Cannot name an unobserved chunk')
        collision = aliases(records, name)-{chunk}
        result.append(dict(kind='conflict', turn=number, text='Alias collision: '+name) if collision
                      else dict(kind='name', turn=number, chunk=chunk, name=name))
    if rename:
        old, new = rename.groups()
        targets = aliases(records, old)
        if len(targets) != 1 or aliases(records, new)-targets:
            result.append(dict(kind='conflict', turn=number, text='Unresolved rename '+old+' to '+new))
        else:
            result.append(dict(kind='rename', turn=number, chunk=next(iter(targets)), old=old, new=new))
    return result


def render_records(records):
    lines = []
    for r in records:
        k = r['kind']
        if k == 'scene':
            lines.append(f"VLM_OBSERVATION turn {r['turn']}, frame {r['frame']}, uncertain={r['uncertain']}: {r['text']}")
        elif k == 'name':
            lines.append(f"USER turn {r['turn']}: named sampled chunk {r['chunk']} {r['name']}.")
        elif k == 'rename':
            lines.append(f"USER turn {r['turn']}: chunk {r['chunk']}, old name {r['old']}, current name {r['new']}.")
        elif k == 'dialogue':
            lines.append(f"USER turn {r['turn']}: {r['text']}")
        elif k == 'report':
            lines.append(f"UNVERIFIED_ASSISTANT_REPORT turn {r['turn']}: {r['text']}")
        else:
            lines.append(f"UNRESOLVED_USER_CONFLICT turn {r['turn']}: {r['text']}")
    return '\n'.join(lines)


STOP = set('the a an in on of and or to is it was were what which that this for with from one give source frame id sampled view previously discussed earlier current before correction first second'.split())


def words(text):
    return set(re.findall(r'[a-z]{3,}', text.lower()))-STOP


class SceneMemory:
    def __init__(self, policy='structured', state=None):
        if policy not in {'structured', 'fifo', 'summary'}:
            raise ValueError('Unknown policy')
        self.policy = policy
        self.data = copy.deepcopy(state) if state is not None else dict(records=[], images=[], summary='')

    def state(self):
        return copy.deepcopy(self.data)

    def wire(self):
        return compact(self.data)

    def prompt(self):
        text = ('MODEL_COMPACTED_MEMORY (may contain errors):\n'+self.data['summary']
                if self.policy == 'summary' else render_records(self.data['records']))
        image_ids = ', '.join(f"{f['id']} at {f['seconds']:.3f}s" for f in self.data['images'])
        return text+'\nRETAINED_IMAGE_POINTERS: '+image_ids

    def priority(self, record, query, records):
        kind = record['kind']
        base = {'conflict': 200, 'rename': 180, 'name': 170, 'scene': 60, 'dialogue': 30, 'report': 10}[kind]
        if kind == 'scene':
            if record['frame'] in query:
                base += 40
            base += min(30, 5*len(words(query) & words(record['text'])))
            for name in re.findall(r'\b[A-Z][a-z]+\b', query):
                if record['turn'] in aliases(records, name):
                    base += 25
            if record['uncertain']:
                base -= 10
        return base

    def bound(self, count, query='', cap=512):
        if self.policy == 'summary':
            if count(self.wire()) > cap or count(self.prompt()) > cap:
                raise ValueError('Complete summary/state exceeds budget')
            return
        records = self.data['records']
        if self.policy == 'fifo':
            order = list(reversed(range(len(records))))
        else:
            order = sorted(range(len(records)), key=lambda i:(-self.priority(records[i], query, records), -records[i]['turn'], i))
        selected = []
        for index in order:
            candidate = sorted(selected+[index])
            trial = dict(records=[records[i] for i in candidate], images=self.data['images'], summary='')
            test = SceneMemory(self.policy, trial)
            if count(test.wire()) <= cap and count(test.prompt()) <= cap:
                selected = candidate
            elif self.policy == 'fifo':
                # Preserve a true recent suffix; do not skip a large recent record
                # and fetch older records from outside the retained state.
                break
        self.data['records'] = [records[i] for i in sorted(selected)]
        if count(self.wire()) > cap or count(self.prompt()) > cap:
            raise ValueError('Image metadata alone exceeds budget')

    def ingest(self, turn, observations, answer, count, summary=None, cap=512):
        """Only previous bounded state + this chunk; persisted archives are never read."""
        allowed = {f['frame_id'] for f in turn['frames']}
        if any(r['kind'] != 'scene' or r['turn'] != turn['turn'] or r['frame'] not in allowed for r in observations):
            raise ValueError('Observation provenance mismatch')
        candidate = SceneMemory(self.policy, self.data)
        records = candidate.data['records']
        if self.policy == 'structured':
            records += user_records(turn, records)+copy.deepcopy(observations)
        elif self.policy == 'fifo':
            records += copy.deepcopy(observations)+[dict(kind='dialogue',turn=turn['turn'],text=turn['question'])]
        records.append(dict(kind='report', turn=turn['turn'], text=answer))
        pool = {x['id']:x for x in candidate.data['images']}
        pool.update({f['frame_id']:image_record(f, turn['chunk']) for f in turn['frames']})
        if self.policy == 'fifo':
            chosen = sorted(pool.values(), key=lambda x:(x['chunk'],x['id']))[-4:]
        elif self.policy == 'summary':
            # Deterministic streaming reservoir; only prior four and current four.
            chosen = sorted(pool.values(), key=lambda x:hashlib.sha256(x['id'].encode()).hexdigest())[:4]
        else:
            scene_priority = {r['frame']:candidate.priority(r, turn['question'], records)
                              for r in records if r['kind']=='scene'}
            chosen = sorted(pool.values(), key=lambda x:(-scene_priority.get(x['id'],0), -x['chunk'],x['id']))[:4]
        candidate.data['images'] = sorted(chosen, key=lambda x:(x['chunk'],x['id']))
        if self.policy == 'summary':
            if summary is None or not summary.strip():
                raise ValueError('Need a complete generated summary')
            candidate.data['records'] = []
            candidate.data['summary'] = summary
        candidate.bound(count, turn['question'], cap)
        self.data = candidate.state()
