"""Matched-input, bounded record selection for the November development study.

Only selection changes between FIFO and structured. No I/O, labels, embeddings,
training, archived retrieval, or model responses enter this module.
"""
import copy
import re

from scene_memory import SceneMemory, compact, image_record, render_records, user_records


REPORT = 'Answer excluded from controlled retention replay; unverified.'


def catalog(records, images):
    """Only retained evidence can enter the menu; questions are not evidence."""
    sources = {}
    for r in records:
        if r['kind'] == 'scene':
            sources[r['frame']] = dict(frame=r['frame'], turn=r['turn'], via='observation')
    for f in images:
        if f['id'] in sources:
            sources[f['id']]['via'] = 'observation+image'
        else:
            sources[f['id']] = dict(frame=f['id'], turn=f['chunk'], via='image')
    return sorted(sources.values(), key=lambda r: (r['turn'], r['frame']))


class FairMemory(SceneMemory):
    def __init__(self, policy='structured', state=None):
        if policy not in {'structured', 'fifo'}:
            raise ValueError('Fair comparison supports structured and fifo only')
        super().__init__(policy, state)

    def prompt(self):
        entries = catalog(self.data['records'], self.data['images'])
        menu = '\n'.join(f"S{i}: {r['frame']} (chunk {r['turn']}; {r['via']})"
                         for i, r in enumerate(entries, 1))
        return render_records(self.data['records'])+'\nRETAINED SOURCE MENU:\n'+menu

    def bound(self, count, query='', cap=512):
        records = self.data['records']
        order = (list(reversed(range(len(records)))) if self.policy == 'fifo' else
                 sorted(range(len(records)), key=lambda i:
                        (-self.priority(records[i], query, records), -records[i]['turn'], i)))
        selected = []
        for i in order:
            trial = sorted(selected+[i])
            state = dict(records=[records[j] for j in trial], images=self.data['images'], summary='')
            candidate = FairMemory(self.policy, state)
            if count(candidate.wire()) <= cap and count(candidate.prompt()) <= cap:
                selected = trial
            elif self.policy == 'fifo':
                break
        self.data['records'] = [records[i] for i in selected]
        if count(self.wire()) > cap or count(self.prompt()) > cap:
            raise ValueError('Image metadata alone exceeds budget')

    def ingest(self, turn, observations, count, cap=512):
        allowed = {f['frame_id'] for f in turn['frames']}
        if (len({r.get('frame') for r in observations}) != len(observations) or
            any(r.get('kind') != 'scene' or r.get('turn') != turn['turn'] or
                r.get('frame') not in allowed or r.get('uncertain') is not True
                for r in observations)):
            raise ValueError('Expected unique, current, uncertain VLM observations')
        candidate = FairMemory(self.policy, self.data)
        records = candidate.data['records']
        facts = user_records(turn, records)
        # Exactly the same candidate encoder and order under either policy.
        records.extend(copy.deepcopy(observations))
        records.append(dict(kind='dialogue', turn=turn['turn'], text=turn['question']))
        records.extend(facts)
        records.append(dict(kind='report', turn=turn['turn'], text=REPORT))
        pool = {f['id']: f for f in candidate.data['images']}
        pool.update({f['frame_id']: image_record(f, turn['chunk']) for f in turn['frames']})
        candidate.data['images'] = sorted(pool.values(), key=lambda f: (f['chunk'], f['id']))[-4:]
        candidate.bound(count, turn['question'], cap)
        self.data = candidate.state()


def user_names(records, turn):
    """Resolve only explicit canonical user facts, never VLM/assistant prose."""
    q = turn['question']
    declaration = re.match(r'^Correction to our labels: rename (\w+) to (\w+)\.', q)
    if declaration:
        # Current explicit user instruction can supply its new name even when
        # an earlier binding was evicted. This does not recover that binding.
        return dict(old_name=declaration[1], current_name=declaration[2], source='current_user')
    target = re.search(r'^Before the correction, what was (\w+) called\?', q)
    if target:
        hits = [r for r in records if r['kind'] == 'rename' and
                r['new'].lower() == target[1].lower()]
        if len(hits) == 1:
            r = hits[0]
            return dict(old_name=r['old'], current_name=r['new'], source=f"user_turn_{r['turn']}")
    return dict(old_name='unknown', current_name='unknown', source='unavailable')
